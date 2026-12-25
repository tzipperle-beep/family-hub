# Family Hub

Antworte auf Deutsch und erkläre Schritte verständlich.

- `docs/ANFORDERUNGEN.md`: was der Hub können soll. Maßgeblich.
- `docs/PLAN.md`: gewählter Weg, Aufbau und Stand. Nach jedem fertigen Schritt aktualisieren.
- `prototype/index.html`: alte Ideenskizze, wird nicht weiterentwickelt.

## Entwickeln
- Tests: `.venv/bin/pytest`. Starten: `.venv/bin/python -m family_hub`, dann http://localhost:8130
- Regeln gehören in `hub.py`, mit Test. `web/app.js` zeigt nur an.
- Texte aus Kalendern und Eingaben im Browser immer mit `esc()` ausgeben.

## Immer beachten
- Das Repository ist öffentlich: keine echten Namen, Stundenpläne, Kalender-Links, Passwörter oder Tokens in Dateien, Commits oder Chat. Privates gehört in `.env` und `data/`.
- Keine Ports ins Internet öffnen.
- Vor Änderungen am laufenden Home Assistant nachfragen und ein Backup machen.
