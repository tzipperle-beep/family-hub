"""Versteht feste Satzmuster ohne KI. Spracheingabe liefert später denselben Text."""
import re
from datetime import timedelta

from .config import clock
from .hub import DAYS, slot, split

SWAP = re.compile(r"(?:tausch\S*|swap\S*|ersetz\S*|änder\S*|wechs\S*) (.+?) (?:mit|gegen|durch|zu|in|auf) (.+)")
AWAY = re.compile(r"\b(nicht|kein\w*|freund\w*|weg|auswärts|später)\b")


def find_dishes(hub, text):
    exact = [r["id"] for r in hub.recipes.values() if r["name"].lower() in text]
    return exact[:1] or [r["id"] for r in hub.recipes.values() if any(w in text for w in r["words"])]


def find_slot(text, today, current):
    """Liefert Slot und ob Tag oder Mahlzeit genannt wurden."""
    day, meal = split(current)
    named = True
    weekday = next((i for i, n in enumerate(DAYS) if n.lower() in text), None)
    if weekday is not None:
        day = today + timedelta(days=(weekday - today.weekday()) % 7)
    elif "übermorgen" in text:
        day = today + timedelta(days=2)
    elif re.search(r"\bmorgen\b", text):
        day = today + timedelta(days=1)
    elif "heute" in text:
        day = today
    else:
        named = False
    if "abend" in text:
        meal, named = "dinner", True
    elif "mittag" in text:
        meal, named = "lunch", True
    return slot(day, meal), named


def run(hub, raw, today, current=None):
    text = re.sub(r"\s+", " ", re.sub(r"[.,!?„“”\"]", " ", raw.lower())).strip()
    key, named = find_slot(text, today, current or slot(today, "lunch"))
    result = _run(hub, text, today, key, named)
    return {"slot": key, **result}


def _choose(hub, dishes, key, today):
    if len(dishes) == 1:
        return {"slot": key, **hub.set_dish(key, dishes[0], today)}
    return {"slot": key, "message": "Welches Gericht meint ihr?", "options": [
        {"label": hub.recipes[d]["name"], "action": {"type": "set_dish", "slot": key, "dish": d}} for d in dishes]}


def _run(hub, text, today, key, named):
    if "rückgängig" in text:
        return {"message": hub.undo()}
    swap = SWAP.search(text)
    if swap:
        return _swap(hub, swap, today, key, named)
    day, meal = split(key)
    question = re.match(r"(wer|was|wann)\b", text)
    person = next((p for p in hub.cfg["people"] if re.search(rf"\b{re.escape(p['name'].lower())}\b", text)), None)
    if person and not question and re.search(r"\b(isst|ist|kommt|bleibt)\b", text):
        return hub.act({"type": "presence", "slot": key, "person": person["id"], "present": not AWAY.search(text)}, today)
    when, eaters, dish = hub.when(key, today), hub.eaters(day, meal), hub.planned(key)
    if question and question[1] == "wer":
        if not eaters:
            return {"message": f"Es kommt {when} niemand."}
        names = [p["name"] + (f" um {clock(p['arrival'])}" if p["arrival"] is not None else "") for p in eaters]
        return {"message": f"Es kommen {when}: {', '.join(names)}."}
    if question:
        if not dish:
            return {"message": f"Für {when} ist noch nichts geplant."}
        if not eaters:
            return {"message": f"Es isst {when} niemand mit."}
        start = hub.meal_time(day, meal) - hub.recipes[dish]["minutes"]
        return {"message": f"{hub.recipes[dish]['name']} um {clock(hub.meal_time(day, meal))}. Fangt spätestens um {clock(start)} an."}
    dishes = find_dishes(hub, text)
    if dishes and re.search(r"gibt|koch|plan|möchte|will|mach|essen", text):
        return _choose(hub, dishes, key, today)
    return {"message": "Das habe ich nicht verstanden."}


def _swap(hub, match, today, key, named):
    old, new = find_dishes(hub, match[1]), find_dishes(hub, match[2])
    if not old or not new:
        unknown = re.sub(r" (für|am) .*", "", match[2] if old else match[1])
        return {"message": f"Das Gericht „{unknown}“ kenne ich nicht."}
    if hub.planned(key) not in old:
        found = None if named else next(
            (k for k in sorted(hub.state["plan"]) if split(k)[0] >= today and hub.state["plan"][k] in old), None)
        if not found:
            there = hub.planned(key)
            when = hub.when(key, today)
            return {"message": f"Für {when} ist {hub.recipes[there]['name']} geplant." if there else f"Für {when} ist noch nichts geplant."}
        key = found
    new = [d for d in new if d != hub.planned(key)]
    return _choose(hub, new, key, today) if new else {"message": "Das ist dasselbe Gericht."}
