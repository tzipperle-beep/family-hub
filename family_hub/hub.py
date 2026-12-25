"""Regeln des Family Hub: wer isst mit, was gibt es, wann muss gekocht werden.

Ein "Slot" ist eine Mahlzeit an einem Tag, z. B. "2027-01-11/lunch".
"""
import copy
import json
import math
import os
from datetime import date, timedelta
from pathlib import Path

from .config import MEALS, clock, minutes

DAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MEAL_NAMES = {"lunch": "Mittag", "dinner": "Abend"}
EMPTY = {"overrides": {}, "plan": {}, "skip": {}, "started": {}, "snooze": {}, "sent": {}, "bought": {}}
UNDO_STEPS = 30


class HubError(ValueError):
    """Eingabe passt nicht. Der Text ist für die Familie lesbar."""


def slot(day, meal):
    return f"{day.isoformat()}/{meal}"


def split(key):
    try:
        day, meal = key.split("/")
        if meal not in MEALS:
            raise ValueError
        return date.fromisoformat(day), meal
    except (ValueError, AttributeError):
        raise HubError("Diese Mahlzeit gibt es nicht.") from None


class Hub:
    def __init__(self, cfg, recipes, feeds=None, path=None):
        self.cfg, self.recipes, self.feeds = cfg, recipes, feeds
        self.path = Path(path) if path else None
        self.state, self.history = copy.deepcopy(EMPTY), []
        if self.path and self.path.exists():
            saved = json.loads(self.path.read_text("utf-8"))
            self.state.update(saved["state"])
            self.history = saved.get("history", [])

    # --- Speichern -------------------------------------------------------
    def save(self):
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"state": self.state, "history": self.history}, ensure_ascii=False), "utf-8")
        os.replace(tmp, self.path)

    def remember(self):
        self.history = (self.history + [copy.deepcopy(self.state)])[-UNDO_STEPS:]

    def undo(self):
        if not self.history:
            return "Es gibt nichts zurückzunehmen."
        # Verschickte Meldungen und abgehakte Einkäufe sind keine Planungsschritte.
        keep = {name: self.state[name] for name in ("sent", "bought")}
        self.state = {**self.history.pop(), **keep}
        self.save()
        return "Die letzte Änderung ist zurückgenommen."

    # --- Anwesenheit -----------------------------------------------------
    def person(self, pid):
        for p in self.cfg["people"]:
            if p["id"] == pid:
                return p
        raise HubError("Diese Person kenne ich nicht.")

    def school_end(self, person, day):
        """Schulschluss in Minuten, None = schulfrei. Echter Stundenplan vor Wochenmuster."""
        if self.feeds:
            known, end = self.feeds.school_end(person["id"], day)
            if known:
                return end
        text = person["school_end"][day.weekday()]
        return minutes(text) if text else None

    def presence(self, day, meal):
        result = []
        for p in self.cfg["people"]:
            arrival, note = None, "da"
            if meal == "dinner":
                present = True
            elif p["role"] == "adult":
                present = p["home_lunch"][day.weekday()]
                note = "da" if present else "unterwegs"
            else:
                end = self.school_end(p, day)
                present = True
                if end is not None:
                    arrival = end + p["way_minutes"]
                    present = arrival <= minutes(self.cfg["lunch_latest"])
                    note = clock(arrival)
            wish = self.state["overrides"].get(f"{slot(day, meal)}/{p['id']}")
            manual = wish is not None and wish != present
            if manual:
                present = wish
                note = (clock(arrival) if arrival is not None else "da") if present else "isst nicht mit"
            result.append({"id": p["id"], "name": p["name"], "present": present, "arrival": arrival, "note": note, "manual": manual})
        return result

    def eaters(self, day, meal):
        return [p for p in self.presence(day, meal) if p["present"]]

    def meal_time(self, day, meal):
        if meal == "dinner":
            return minutes(self.cfg["dinner"])
        arrivals = [p["arrival"] for p in self.eaters(day, meal) if p["arrival"] is not None]
        return max([minutes(self.cfg["lunch_earliest"])] + [math.ceil(a / 5) * 5 for a in arrivals])

    # --- Gerichte --------------------------------------------------------
    def recipe(self, rid):
        if rid not in self.recipes:
            raise HubError("Dieses Gericht kenne ich nicht.")
        return self.recipes[rid]

    def planned(self, key):
        rid = self.state["plan"].get(key)
        return rid if rid in self.recipes else None

    def cook_time(self, key):
        day, meal = split(key)
        return self.cfg["cook_minutes"][meal][day.weekday()]

    def candidates(self, key):
        """Passt zur Kochzeit und steht nicht schon eine Woche davor oder danach im Plan."""
        day, _ = split(key)
        used = {r for k, r in self.state["plan"].items() if k != key and abs((split(k)[0] - day).days) <= 7}
        fitting = [r for r in self.recipes.values()
                   if r["minutes"] <= self.cook_time(key) and r["id"] not in used
                   and (r["vegetarian"] or not self.cfg["vegetarian"])]
        return sorted(fitting, key=lambda r: -r["minutes"])

    def suggestion(self, key):
        options = self.candidates(key)
        return options[self.state["skip"].get(key, 0) % len(options)]["id"] if options else None

    def reminder(self, key):
        """Essenszeit minus Kochzeit minus Puffer, plus 10 Minuten je „nochmal“."""
        rid = self.planned(key)
        day, meal = split(key)
        if not rid or not self.eaters(day, meal):
            return None
        cook, target = self.recipes[rid]["minutes"], self.meal_time(day, meal)
        at = target - cook - self.cfg["buffer_minutes"] + 10 * self.state["snooze"].get(key, 0)
        ready = max(target, at + cook)
        return {"at": at, "ready": ready, "late": ready - target, "started": bool(self.state["started"].get(key))}

    def _put(self, key, rid):
        if rid is None:
            self.state["plan"].pop(key, None)
        else:
            self.state["plan"][key] = rid
        for name in ("started", "snooze"):
            self.state[name].pop(key, None)

    def set_dish(self, key, rid, today, force=False):
        """Plant ein Gericht. Steht es bald woanders im Plan, tauschen beide den Platz."""
        new, old = self.recipe(rid), self.planned(key)
        split(key)
        if old == rid:
            return {"message": f"{new['name']} steht dort schon im Plan."}
        other = next((k for k in sorted(self.state["plan"]) if k != key and self.state["plan"][k] == rid
                      and today <= split(k)[0] <= today + timedelta(days=14)), None)
        for target, dish in [(key, rid)] + ([(other, old)] if other and old else []):
            need, have = self.recipes[dish]["minutes"], self.cook_time(target)
            if need > have and not force:
                return {"message": f"{self.recipes[dish]['name']}: {need} Minuten nötig, {self.when(target, today)} habt ihr nur {have}. Trotzdem ändern?",
                        "options": [{"label": "Trotzdem ändern", "action": {"type": "set_dish", "slot": key, "dish": rid, "force": True}}]}
        self.remember()
        self._put(key, rid)
        if other:
            self._put(other, old)
        self.save()
        here = self.when(key, today)
        if other and old:
            text = f"Getauscht: {new['name']} {here}, {self.recipes[old]['name']} {self.when(other, today)}."
        elif other:
            text = f"Verschoben: {new['name']} jetzt {here}."
        elif old:
            text = f"{new['name']} ersetzt {self.recipes[old]['name']}, {here}."
        else:
            text = f"{new['name']} ist eingeplant, {here}."
        alarm = self.reminder(key)
        return {"message": text + (f" Erinnerung um {clock(alarm['at'])}." if alarm else "")}

    def when(self, key, today):
        day, meal = split(key)
        name = {0: "heute", 1: "morgen"}.get((day - today).days)
        if not name:
            name = DAYS[day.weekday()] + ("" if 0 <= (day - today).days < 7 else f", {day.day}.{day.month}.,")
        return f"{name} {MEAL_NAMES[meal]}"

    # --- Aktionen aus der Oberfläche ------------------------------------
    def act(self, action, today):
        kind = action.get("type")
        if kind == "undo":
            return {"message": self.undo()}
        if kind == "command":
            from .commands import run
            return run(self, str(action.get("text", ""))[:300], today, action.get("slot"))
        if kind == "bought":
            week = str(date.fromisoformat(str(action["week"])))
            items = set(self.state["bought"].get(week, []))
            (items.add if action.get("done") else items.discard)(str(action["item"])[:80])
            self.state["bought"][week] = sorted(items)
            self.save()
            return {"message": ""}
        key = action.get("slot")
        day, meal = split(key)
        if kind == "set_dish":
            return self.set_dish(key, action.get("dish"), today, bool(action.get("force")))
        if kind == "accept":
            rid = self.suggestion(key)
            if not rid:
                raise HubError("Kein Gericht passt zur Kochzeit.")
            return self.set_dish(key, rid, today)
        message = ""
        if kind == "faster":
            current = self.planned(key)
            quick = next((r for r in self.candidates(key) if current and r["minutes"] < self.recipes[current]["minutes"]), None)
            if not quick:
                return {"message": "Ein schnelleres freies Gericht gibt es nicht."}
            self.remember()
            self._put(key, quick["id"])
            message = f"Schneller: {quick['name']} in {quick['minutes']} Minuten."
        elif kind == "presence":
            person = self.person(action.get("person"))
            self.remember()
            # Nur echte Abweichungen merken, sonst gilt wieder der Stundenplan.
            self.state["overrides"].pop(f"{key}/{person['id']}", None)
            usual = next(p["present"] for p in self.presence(day, meal) if p["id"] == person["id"])
            if usual != bool(action.get("present")):
                self.state["overrides"][f"{key}/{person['id']}"] = not usual
            verb = "isst mit" if action.get("present") else "isst nicht mit"
            message = f"{person['name']} {verb}, {self.when(key, today)}. Zusammen: {len(self.eaters(day, meal))}."
        elif kind == "remove":
            self.remember()
            self._put(key, None)
        elif kind == "next":
            self.remember()
            self.state["skip"][key] = self.state["skip"].get(key, 0) + 1
        elif kind == "start":
            self.remember()
            self.state["started"][key] = True
        elif kind == "snooze":
            self.remember()
            self.state["snooze"][key] = self.state["snooze"].get(key, 0) + 1
        else:
            raise HubError("Das kann der Hub nicht.")
        self.save()
        return {"message": message}

    # --- Ansicht ---------------------------------------------------------
    def shopping(self, monday):
        total = {}
        for offset in range(7):
            for meal in MEALS:
                day = monday + timedelta(days=offset)
                rid = self.planned(slot(day, meal))
                for name, amount, unit in self.recipes[rid]["ingredients"] if rid else []:
                    total[(name, unit)] = total.get((name, unit), 0) + amount * len(self.eaters(day, meal))
        bought = self.state["bought"].get(monday.isoformat(), [])
        rows = []
        for (name, unit), amount in sorted(total.items()):
            if amount:
                amount = math.ceil(amount) if unit == "Stück" else math.ceil(amount / 10) * 10
                rows.append({"item": name, "amount": f"{amount} {unit}", "done": name in bought})
        return rows

    def view(self, day, meal, today):
        monday = day - timedelta(days=day.weekday())
        week = []
        for offset in range(7):
            d = monday + timedelta(days=offset)
            entry = {"date": d.isoformat(), "name": DAYS[offset], "label": f"{d.day}.{d.month}.",
                     "events": self.feeds.events(d) if self.feeds else [], "meals": {}}
            for m in MEALS:
                key = slot(d, m)
                rid = self.planned(key)
                pick = rid or self.suggestion(key)
                dish = self.recipes.get(pick)
                people = self.presence(d, m)
                alarm = self.reminder(key)
                entry["meals"][m] = {
                    "slot": key, "people": people, "count": sum(p["present"] for p in people),
                    "time": clock(self.meal_time(d, m)), "planned": bool(rid), "cook_minutes": self.cook_time(key),
                    "dish": {"id": pick, "name": dish["name"], "minutes": dish["minutes"]} if dish else None,
                    "reminder": {**alarm, "at": clock(alarm["at"]), "ready": clock(alarm["ready"])} if alarm else None}
            week.append(entry)
        return {"today": today.isoformat(), "date": day.isoformat(), "meal": meal, "monday": monday.isoformat(), "week": week,
                "shopping": self.shopping(monday), "can_undo": bool(self.history), "demo": self.cfg["demo"],
                "sources": self.feeds.status() if self.feeds else []}
