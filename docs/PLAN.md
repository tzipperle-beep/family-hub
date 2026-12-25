# Plan

## Gewählter Weg
Ein eigener kleiner Server in Python, der neben Home Assistant auf dem Mac mini läuft.

| Weg | Dafür | Dagegen |
| --- | --- | --- |
| **Eigener Server (gewählt)** | Unabhängig von der Installationsart von Home Assistant, Regeln gut testbar, stört das Smart Home nicht | Ein weiteres Programm auf dem Mac mini |
| Nur Dashboard und Automationen in Home Assistant | Kein zusätzlicher Dienst | Planen, Tauschen und Mengen werden dort schnell unübersichtlich |
| Eigene Integration für Home Assistant | Eng verzahnt | Fehler können das Smart Home treffen, Updates brechen sie leichter |

Python, weil auch die inoffizielle Bibliothek `cookidoo-api` in Python geschrieben ist. Home Assistant bleibt zuständig für Meldungen und später für Sprache.

## Aufbau
- `family_hub/hub.py`: alle Regeln und der gemeinsame Stand
- `family_hub/commands.py`: Sätze verstehen, ohne KI
- `family_hub/feeds.py`: Kalender-Abos mit Zwischenspeicher
- `family_hub/notify.py`: Meldungen über Home Assistant
- `family_hub/__main__.py`: Webserver, `family_hub/web/`: Oberfläche

## Stand
- [x] Regeln, gemeinsamer Stand, Oberfläche für Tablet und Handy
- [x] iCal-Anbindung für Stundenpläne und Kalender (mit Testdaten geprüft)
- [x] Meldungen über Home Assistant (noch nicht mit echter Installation geprüft)
- [ ] Mit echten Kalendern eine Schulwoche lang prüfen, vor allem Ausfälle in WebUntis
- [ ] Cookidoo: Rezepte lesen, Wochenplan und Einkaufsliste schreiben
- [ ] Knöpfe direkt in der Handymeldung
- [ ] Sprache über Home Assistant Assist, nutzt `/api/action` mit `{"type": "command", "text": "…"}`
- [ ] Picnic-Warenkorb mit festen Produktnummern

## Bekannte Grenzen
- Bietet die Schule keinen iCal-Link an, gilt das Wochenmuster aus `config.json`.
- Alle nutzen dasselbe Passwort, es gibt keine einzelnen Konten.
- Beim Abendessen gelten alle als anwesend, bis jemand etwas anderes einträgt.
