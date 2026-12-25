# Family Hub

Zeigt der Familie, wer wann mitisst, plant das Essen und erinnert rechtzeitig ans Kochen. Läuft zu Hause auf einem eigenen Rechner. Küchentablet und Smartphones öffnen ihn im Browser und sehen denselben Stand.

**Was schon geht:** Wochenübersicht für Mittag und Abend, Ankunft der Kinder aus Schulschluss und Heimweg, Kalender-Abos (iCal), Essensvorschläge, Gerichte tauschen, Rückgängig, Einkaufsliste, Kocherinnerung über Home Assistant und getippte Sätze wie „Tausche die Pasta mit den Burgern für heute Abend“.

**Was noch fehlt:** Cookidoo, Spracheingabe, Picnic. Die Rezepte sind Beispiele. Stand und Reihenfolge: [docs/PLAN.md](docs/PLAN.md).

## Ausprobieren
Mit Docker:

```
docker compose up --build
```

Ohne Docker, ab Python 3.12:

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m family_hub
```

Dann http://localhost:8130 öffnen. Ohne eigene Einstellungen laufen Beispieldaten.

## Für die eigene Familie einrichten
1. `mkdir -p data && cp family_hub/config.example.json data/config.json`, dann Namen, Heimwege und Essenszeiten anpassen. Listen mit sieben Einträgen gehen von Montag bis Sonntag, `null` heißt schulfrei.
2. `cp .env.example .env` und ausfüllen: ein Passwort, die geheimen Kalender-Links und bei Bedarf Home Assistant.
3. Meldungen aufs Handy: In Home Assistant im eigenen Profil unter „Sicherheit“ einen langlebigen Zugangstoken anlegen und als `HA_TOKEN` eintragen. In `data/config.json` die Geräte nennen, z. B. `"notify": ["notify.mobile_app_iphone"]`.
4. Den Hub neu starten. Eigene Rezepte kommen nach dem Muster von `family_hub/recipes.example.json` in `data/recipes.json`, Mengen gelten pro Person.

`.env` wird nur von Docker Compose gelesen. Beim Start ohne Docker die Werte vorher selbst als Umgebungsvariablen setzen. Dort ist der Hub zunächst nur vom selben Rechner erreichbar, für andere Geräte `HUB_HOST=0.0.0.0` setzen.

## Sicherheit
- Dieses Repository ist öffentlich. `.env` und `data/` enthalten private Daten und werden nicht eingecheckt.
- Den Hub nur im Heimnetz oder über VPN nutzen und keinen Port ins Internet öffnen. Die Verbindung ist nicht verschlüsselt.

## Tests
```
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```
