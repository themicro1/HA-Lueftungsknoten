# CLAUDE.md – Arbeitsregeln

Home-Assistant-Custom-Integration für die Lüftungsknoten (Firmware/Doku: `themicro1/Lueftungsknoten`).
Sprache in UI-Texten (Übersetzungen `de` und `en`), Doku und Commits: Deutsch; Code-Bezeichner Englisch.

## Regeln

- Struktur als HACS-fähige Custom Component: `custom_components/lueftungsknoten/` mit `manifest.json`,
  Config Flow, `strings.json`/`translations/`, `hacs.json` im Repo-Wurzelverzeichnis.
- Auf der ESPHome-Integration aufbauen: Knoten über Geräte-/Entitätsregister erkennen, Werte über die ESPHome-
  API-Aktionen senden (`esphome.<knoten>_aussenluft|raumwerte|anwesenheit`). Keine eigene Verbindung zu den Knoten.
- Außenluft **nur an den Koordinator** jedes Busses (Busrolle „Koordinator“ oder „Allein (Notbetrieb)“), Rolle vor
  jedem Senden neu bestimmen.
- Knoten unter Firmware 2.10.0 (keine Entität „Raumlogik“) nicht anschreiben.
- Keine Entity-IDs fest im Code: alles über Config Flow/Options Flow auswählbar.
- **Keine Secrets, keine personenbezogenen Daten** (Namen, Adressen, Raumnamen mit Personen) in Code, Tests, Doku.
- Tests mit `pytest-homeassistant-custom-component`; Lint mit `ruff`.
- Schnittstellenänderungen der Knoten stehen in `Lueftungsknoten/docs/home-assistant.md`; diese Seite ist maßgeblich.
- Lizenz: MIT (`LICENSE`). Fremdcode nur mit passender Lizenz übernehmen.
