"""Lädt Einstellungen. Geheime Links und Tokens kommen nur aus Umgebungsvariablen."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).parent
MEALS = ("lunch", "dinner")


def minutes(text):
    hours, mins = text.split(":")
    return int(hours) * 60 + int(mins)


def clock(value):
    return f"{value // 60}:{value % 60:02d}"


def load_config(path=None):
    """Ohne eigene Datei laufen die Beispieldaten."""
    demo = not (path and Path(path).exists())
    source = ROOT / "config.example.json" if demo else Path(path)
    cfg = json.loads(source.read_text("utf-8"))
    cfg["demo"] = demo
    ids = [p["id"] for p in cfg["people"]]
    if len(set(ids)) != len(ids):
        raise ValueError("Jede Person braucht eine eigene id.")
    for person in cfg["people"]:
        if person["role"] not in ("adult", "child"):
            raise ValueError(f"Unbekannte Rolle bei {person['id']}: {person['role']}")
        key = "school_end" if person["role"] == "child" else "home_lunch"
        if len(person[key]) != 7:
            raise ValueError(f"{person['id']}: {key} braucht sieben Einträge, Montag bis Sonntag.")
    return cfg


def load_recipes(path=None):
    source = Path(path) if path and Path(path).exists() else ROOT / "recipes.example.json"
    return {r["id"]: r for r in json.loads(source.read_text("utf-8"))}


def env_url(name):
    url = os.environ.get(name, "").strip() if name else ""
    return "https://" + url[len("webcal://"):] if url.startswith("webcal://") else url
