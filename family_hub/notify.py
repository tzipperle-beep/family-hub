"""Meldungen über Home Assistant. Ohne Zugang erscheinen sie nur im Protokoll."""
import logging
import os

import aiohttp

from .config import clock, minutes
from .hub import slot

log = logging.getLogger(__name__)


def due(hub, now):
    """Fällige Meldungen als (Schlüssel, Titel, Text). Jede Uhrzeit wird nur einmal gemeldet."""
    today, minute = now.date(), now.hour * 60 + now.minute
    found = []
    morning = minutes(hub.cfg["morning_message"])
    if morning <= minute < morning + 60:
        eaters = hub.eaters(today, "lunch")
        names = ", ".join(p["name"] + (f" um {clock(p['arrival'])}" if p["arrival"] is not None else "") for p in eaters)
        key = slot(today, "lunch")
        dish = hub.planned(key)
        if eaters:
            pick = hub.suggestion(key)
            text = f"Es gibt {hub.recipes[dish]['name']}." if dish else "Noch kein Gericht gewählt." + (f" Vorschlag: {hub.recipes[pick]['name']}." if pick else "")
            found.append((f"{today}/morning", "Heute Mittag", f"{names}. {text}"))
    for meal in ("lunch", "dinner"):
        key = slot(today, meal)
        alarm = hub.reminder(key)
        if alarm and not alarm["started"] and alarm["at"] <= minute < alarm["ready"]:
            name = hub.recipes[hub.planned(key)]["name"]
            found.append((f"{key}@{alarm['at']}/{hub.planned(key)}", "Zeit zum Kochen",
                          f"{name} für {len(hub.eaters(today, meal))}, Essen um {clock(alarm['ready'])}."))
    return [f for f in found if f[0] not in hub.state["sent"]]


async def send(hub, title, text):
    """True, wenn mindestens ein Gerät die Meldung bekommen hat oder kein Versand eingerichtet ist."""
    base, token = os.environ.get("HA_URL", "").rstrip("/"), os.environ.get("HA_TOKEN", "")
    if not (base and token and hub.cfg["notify"]):
        log.info("%s: %s", title, text)
        return True
    reached = False
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15), headers={"Authorization": f"Bearer {token}"}) as session:
        for service in hub.cfg["notify"]:
            try:
                async with session.post(f"{base}/api/services/notify/{service.removeprefix('notify.')}", json={"title": title, "message": text}) as response:
                    response.raise_for_status()
                    reached = True
            except (aiohttp.ClientError, TimeoutError) as error:
                log.warning("Meldung an %s fehlgeschlagen (%s).", service, type(error).__name__)
    return reached


async def tick(hub, now):
    for key, title, text in due(hub, now):
        if await send(hub, title, text):
            hub.state["sent"][key] = now.date().isoformat()
            hub.state["sent"] = {k: d for k, d in hub.state["sent"].items() if d >= now.date().isoformat()}
            hub.save()
