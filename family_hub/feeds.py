"""Liest Kalender-Abos (iCal) und behält bei Ausfällen den letzten Stand."""
import asyncio
import hashlib
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import aiohttp
import icalendar
import recurring_ical_events

from .config import env_url

log = logging.getLogger(__name__)
MAX_BYTES = 10_000_000


class Feeds:
    def __init__(self, cfg, cache_dir):
        self.tz = ZoneInfo(cfg["timezone"])
        self.cache = Path(cache_dir)
        self.sources = {}
        for p in cfg["people"]:
            self._add("school", p["id"], f"Stundenplan {p['name']}", p.get("ical_env"))
        for i, c in enumerate(cfg.get("calendars", [])):
            self._add("calendar", f"calendar-{i}", c["name"], c.get("ical_env"))

    def _add(self, kind, key, name, env):
        url = env_url(env)
        if not url:
            return
        # Der Dateiname hängt vom Link ab: Ein neuer Link zeigt nie alte Daten.
        file = self.cache / f"{hashlib.sha256(url.encode()).hexdigest()[:16]}.ics"
        source = {"kind": kind, "name": name, "url": url, "file": file, "calendar": None, "at": None, "ok": False, "days": {}}
        if file.exists():
            try:
                source["calendar"] = icalendar.Calendar.from_ical(file.read_bytes())
                source["at"] = file.stat().st_mtime
            except ValueError:
                log.warning("Zwischenspeicher für %s ist unlesbar.", name)
        self.sources[key] = source

    async def refresh(self):
        if not self.sources:
            return
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30), trust_env=True) as session:
            await asyncio.gather(*(self._load(session, s) for s in self.sources.values()))

    async def _load(self, session, source):
        try:
            async with session.get(source["url"]) as response:
                response.raise_for_status()
                data = await response.content.read(MAX_BYTES)
                while chunk := await response.content.read(MAX_BYTES):
                    data += chunk
                    if len(data) > MAX_BYTES:
                        raise ValueError("Kalender zu groß")
            self.accept(source, data)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, OSError) as error:
            source["ok"] = False
            # Nur die Fehlerart: Die Meldung selbst kann den geheimen Link enthalten.
            log.warning("%s nicht abrufbar (%s), letzter Stand bleibt.", source["name"], type(error).__name__)

    def accept(self, source, data):
        source["calendar"] = icalendar.Calendar.from_ical(data)
        source.update(ok=True, at=time.time(), days={})
        self.cache.mkdir(parents=True, exist_ok=True)
        source["file"].write_bytes(data)
        source["file"].chmod(0o600)

    def _day(self, source, day):
        if day not in source["days"]:
            rows = []
            for e in recurring_ical_events.of(source["calendar"]).at(day):
                if str(e.get("STATUS", "")).upper() == "CANCELLED":
                    continue
                start, end = e["DTSTART"].dt, e.get("DTEND", e["DTSTART"]).dt
                timed = isinstance(start, datetime)
                if timed:
                    start, end = self._local(start), self._local(end)
                rows.append((timed, start, end, str(e.get("SUMMARY", ""))))
            source["days"][day] = rows
        return source["days"][day]

    def _local(self, value):
        return value.astimezone(self.tz) if value.tzinfo else value.replace(tzinfo=self.tz)

    def school_end(self, pid, day):
        """(bekannt, Schulschluss in Minuten oder None)."""
        source = self.sources.get(pid)
        if not source or source["calendar"] is None:
            return False, None
        lessons = [end for timed, start, end, _ in self._day(source, day) if timed and start.date() == day]
        if lessons:
            last = max(lessons)
            return True, last.hour * 60 + last.minute
        # Stundenpläne reichen oft nur wenige Wochen weit. Leere Wochen sind unbekannt, nicht frei.
        monday = day - timedelta(days=day.weekday())
        known = any(self._day(source, monday + timedelta(days=i)) for i in range(7))
        return known, None

    def events(self, day):
        rows = []
        for source in self.sources.values():
            if source["kind"] == "calendar" and source["calendar"] is not None:
                for timed, start, _, title in self._day(source, day):
                    rows.append((timed, f"{start:%H:%M}" if timed and start.date() == day else "", title))
        return [{"time": t, "title": title} for _, t, title in sorted(rows)]

    def status(self):
        return [{"name": s["name"], "ok": s["ok"], "at": s["at"]} for s in self.sources.values()]
