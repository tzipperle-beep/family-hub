import asyncio
import base64
from datetime import date, datetime

import pytest

from family_hub import notify
from family_hub.__main__ import make_app
from family_hub.config import clock, load_config, load_recipes
from family_hub.feeds import Feeds
from family_hub.hub import Hub

MON = date(2027, 1, 11)
LUNCH, DINNER = "2027-01-11/lunch", "2027-01-11/dinner"


@pytest.fixture
def hub(tmp_path):
    return Hub(load_config(), load_recipes(), path=tmp_path / "state.json")


def say(hub, text, slot=LUNCH):
    return hub.act({"type": "command", "text": text, "slot": slot}, MON)


def test_presence_follows_school_and_way(hub):
    people = {p["id"]: p for p in hub.presence(MON, "lunch")}
    assert (people["lina"]["present"], people["lina"]["note"]) == (True, "13:30")
    assert not people["kim"]["present"]
    tuesday = {p["id"]: p["present"] for p in hub.presence(date(2027, 1, 12), "lunch")}
    assert not tuesday["lina"]  # Nachmittagsunterricht


def test_reminder_counts_back_from_arrival(hub):
    """Kinder um 13:15, 35 Minuten Kochzeit, 10 Minuten Puffer: 12:30."""
    hub.cfg["people"][3]["way_minutes"] = 10
    hub.act({"type": "set_dish", "slot": LUNCH, "dish": "curry", "force": True}, MON)
    assert clock(hub.meal_time(MON, "lunch")) == "13:15"
    assert clock(hub.reminder(LUNCH)["at"]) == "12:30"
    hub.act({"type": "presence", "slot": LUNCH, "person": "lina", "present": False}, MON)
    assert clock(hub.reminder(LUNCH)["at"]) == "11:45"


def test_snooze_reports_delay(hub):
    say(hub, "Heute gibt es Pasta")
    for _ in range(2):
        hub.act({"type": "snooze", "slot": LUNCH}, MON)
    assert hub.reminder(LUNCH)["late"] == 10


def test_override_disappears_when_set_back(hub):
    for present in (False, True):
        hub.act({"type": "presence", "slot": LUNCH, "person": "lina", "present": present}, MON)
    assert hub.state["overrides"] == {}


def test_swap_trades_places_and_undo_restores(hub):
    say(hub, "Heute Abend gibt es Pasta")
    say(hub, "Freitag Abend gibt es Burger")
    result = say(hub, "Swappe die Pasta mit den Burgern für heute Abend")
    assert result["message"].startswith("Getauscht: Burger heute Abend, Pasta mit Tomatensoße Freitag Abend.")
    assert hub.state["plan"] == {DINNER: "burger", "2027-01-15/dinner": "pasta"}
    say(hub, "Rückgängig")
    assert hub.state["plan"][DINNER] == "pasta"


def test_swap_replaces_when_not_planned(hub):
    say(hub, "Heute Abend gibt es Pasta")
    say(hub, "Ändere Pasta mit den Burgern")  # findet die Pasta ohne Tagesangabe
    assert hub.state["plan"] == {DINNER: "burger"}


def test_swap_needs_the_named_dish(hub):
    say(hub, "Heute Abend gibt es Lachs")
    assert "ist Lachs mit Kartoffeln geplant" in say(hub, "Tausche die Pasta mit Burgern für heute Abend")["message"]
    assert hub.state["plan"] == {DINNER: "lachs"}


def test_unclear_and_tight_commands_ask_back(hub):
    assert len(say(hub, "Heute Abend gibt es Nudeln")["options"]) == 3
    result = say(hub, "Heute Mittag gibt es Lachs")
    assert "Trotzdem" in result["message"] and not hub.state["plan"]
    hub.act(result["options"][0]["action"], MON)
    assert hub.state["plan"] == {LUNCH: "lachs"}


def test_questions_and_absence(hub):
    assert say(hub, "Wer kommt heute zum Mittagessen?")["message"] == "Es kommen heute Mittag: Alex, Mika um 12:30, Lina um 13:30."
    say(hub, "Lina isst heute bei Freunden")
    assert len(hub.eaters(MON, "lunch")) == 2
    assert say(hub, "Blablabla")["message"] == "Das habe ich nicht verstanden."


def test_shopping_scales_and_state_survives_restart(hub):
    say(hub, "Heute Abend gibt es Burger")
    assert {"item": "Burgerbrötchen", "amount": "4 Stück", "done": False} in hub.shopping(MON)
    hub.act({"type": "bought", "week": "2027-01-11", "item": "Hackfleisch", "done": True}, MON)
    again = Hub(hub.cfg, hub.recipes, path=hub.path)
    assert next(r for r in again.shopping(MON) if r["item"] == "Hackfleisch")["done"]


def test_messages_are_due_once(hub):
    say(hub, "Heute Mittag gibt es Pasta")
    now = datetime(2027, 1, 11, 12, 55)
    assert notify.due(hub, now.replace(minute=54)) == []
    assert "Pasta mit Tomatensoße für 3" in notify.due(hub, now)[0][2]
    asyncio.run(notify.tick(hub, now))
    assert notify.due(hub, now) == []
    assert "Es gibt Pasta" in notify.due(hub, now.replace(hour=7, minute=0))[0][2]


ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:test
{}END:VCALENDAR
"""
LESSON = "BEGIN:VEVENT\nUID:{0}\nDTSTAMP:20270101T000000Z\nDTSTART:{1}\nDTEND:{2}\nSUMMARY:{3}\n{4}END:VEVENT\n"


def test_timetable_feed(tmp_path, monkeypatch):
    monkeypatch.setenv("ICAL_LINA", "http://127.0.0.1:9/geheim")
    cfg = load_config()
    feeds = Feeds(cfg, tmp_path)
    hub = Hub(cfg, load_recipes(), feeds)
    source = feeds.sources["lina"]
    assert hub.school_end(cfg["people"][3], MON) == 13 * 60 + 5  # ohne Daten gilt das Wochenmuster
    feeds.accept(source, ICS.format(
        LESSON.format(1, "20270111T070000Z", "20270111T111500Z", "Mathe", "")
        + LESSON.format(2, "20270111T111500Z", "20270111T120500Z", "Sport", "STATUS:CANCELLED\n")).encode())
    assert hub.school_end(cfg["people"][3], MON) == 12 * 60 + 15  # Ortszeit, Ausfall zählt nicht
    assert hub.school_end(cfg["people"][3], date(2027, 1, 12)) is None  # freier Tag
    assert feeds.school_end("lina", date(2027, 1, 20)) == (False, None)  # Woche noch unbekannt
    # Nach Ausfall und Neustart bleibt der letzte Stand.
    asyncio.run(feeds.refresh())
    assert not feeds.status()[0]["ok"]
    assert Feeds(cfg, tmp_path).school_end("lina", MON) == (True, 12 * 60 + 15)


async def test_http(aiohttp_client, hub, monkeypatch, tmp_path):
    hub.feeds = Feeds(hub.cfg, tmp_path)
    client = await aiohttp_client(make_app(hub))
    view = await (await client.get("/api/view?date=2027-01-13&meal=lunch")).json()
    assert view["monday"] == "2027-01-11" and len(view["week"]) == 7
    assert (await client.get("/api/view?date=quatsch")).status == 400
    assert (await client.post("/api/action", data='{"type":"undo"}')).status == 415
    assert (await client.post("/api/action", json={"type": "set_dish", "slot": "x", "dish": "y"})).status == 400
    assert (await client.post("/api/action", json=[])).status == 400
    ok = await client.post("/api/action", json={"type": "accept", "slot": LUNCH})
    assert ok.status == 200 and hub.state["plan"]
    monkeypatch.setenv("HUB_PASSWORD", "geheim")
    assert (await client.get("/api/view")).status == 401

    login = {"Authorization": "Basic " + base64.b64encode("familie:geheim".encode()).decode()}
    assert (await client.get("/api/view", headers=login)).status == 200
