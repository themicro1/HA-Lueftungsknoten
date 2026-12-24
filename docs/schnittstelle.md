# Schnittstelle der Lüftungsknoten (Kurzfassung)

Maßgeblich ist [Lueftungsknoten/docs/home-assistant.md](https://github.com/themicro1/Lueftungsknoten/blob/main/docs/home-assistant.md).
Stand Firmware 2.12.0.

## Knoten erkennen

- ESPHome-Geräte, deren Entitäten zur Komponente `luefterknoten` gehören. Merkmale: Diagnose-Entität „Konfiguration“
  (Text beginnt mit der Firmwareversion, z. B. `2.10.0 · Twin · Spannung 7,5–15,2 V · …`), „Busrolle“, „Gerät“.
- Firmware ≥ 2.10.0 (hat die API-Aktionen): Entität „Raumlogik“ vorhanden, Version in „Konfiguration“ ≥ 2.10.0.
- Gerätetyp (Single/Twin) und Sensorausstattung stehen in „Konfiguration“ bzw. „Sensoren“.
- Zone (Knoten an einem Bus, nicht das Stockwerk): bis 2.11.x Auswahl „Stockwerk“ (Unten/Oben), ab 2.12.0 `zone`
  (Kennung 0–255) und `zone_name` aus `konfiguration`, zur Anzeige Textsensor „Zone“. Die Entitäten der Integration
  hängen an der Kennung (0 = `unten`, 1 = `oben`, sonst `zone_<n>`), der Name ist frei.
- Adresse (1–14, 0 = nicht eingerichtet): bis 2.11.x Entität „Adresse“, ab 2.12.0 nur über `konfiguration`.

## Busrolle

| Wert | Bedeutung | bekommt `aussenluft` |
|---|---|---|
| Koordinator | sendet SYNC für seinen Bus | ja |
| Allein (Notbetrieb) | Koordinator ohne andere Knoten | ja |
| Teilnehmer | folgt dem Koordinator | nein |
| Suche | sucht den Bus | nein |
| Nicht konfiguriert | Adresse 0 | nein |

Je Zone gibt es höchstens einen Koordinator. Die Rolle kann wechseln (Ausfall, neue Knoten) – vor jedem Senden
neu bestimmen.

## API-Aktionen

Dienstname: `esphome.<knotenname>_<aktion>`, Knotenname = ESPHome-`name` mit `_` statt `-` (nicht die Entity-ID:
aus `d-4-lueftung-bb3884` wird `esphome.d_4_lueftung_bb3884_aussenluft`, die Entitäten heißen dagegen
`sensor.d_4_luftung_bb3884_…`). Zuverlässig ist der Knotenname aus dem ESPHome-Gerätenamen bzw. dem
Config-Entry der ESPHome-Integration.

Ändert sich der Knotenname durch einen Flash (z. B. Wechsel auf die gemeinsame ESPHome-Datei), behält Home Assistant die
Aktionen unter dem alten Namen, bis der ESPHome-Eintrag neu geladen oder HA neu gestartet wird. Die Integration findet
sie dann über die letzten sechs Stellen der MAC, auf die alte wie neue Namen enden. Eigene Automationen mit
`esphome.<knoten>_…` brauchen nach dem Neuladen den neuen Namen.

| Aktion | Felder | Ziel |
|---|---|---|
| `aussenluft` | `temperatur: float` (°C), `feuchte: float` (% rF) | Koordinator je Bus |
| `raumwerte` | `temperatur: float`, `feuchte: float` | alle Knoten mit bekannter Quelle; ein eigener SHT45/SCD41 hat im Knoten Vorrang, solange er misst (Ersatz bei Ausfall ab 2.10.2) |
| `anwesenheit` | `anwesend: bool` | Knoten mit Raumlogik |
| `diagnose` (ab 2.11.0, nur mit Antwort) | `teil: string` (`live`, `verlauf`, `phasen`, `funk`), `ab: int` | jeder Knoten, nur bei Bedarf |

- Senden alle 5 min und bei Änderung. Jeder Wert gilt im Knoten 30 min.
- Unbekannt: Wert außerhalb des gültigen Bereichs senden (z. B. `-999`).
- Ob ein Knoten eigene Raumwerte hat, zeigt die Diagnose „Eingänge“ („Raum eigener Sensor“, bei Ausfall ab
  2.10.2 „Raum HA (eigener Sensor ausgefallen)“) bzw. „Sensoren“.
- Entitäten am Gerät des Knotens sind keine Quelle für seine Raumwerte.
- Reicht die Quelle nur den Messwert des Knotens weiter (z. B. ein Thermostat, das dessen Feuchte übernimmt), gehen
  beide Raumwerte als unbekannt raus. Erkannt wird das am ungerundet gleichen Wert; gerundet weitergereichte Werte
  fallen nicht auf. Dann eine andere Quelle wählen.
- „Eingänge“ zeigt nach dem Senden die Herkunft (HA / Bus / eigener Sensor) – zur Kontrolle.

## Einrichtung

`node_config.py`, ab 2.12.0: `konfiguration` (Antwort: `werte`, `grenzen` als [min, max, Schritt], `sensoren`,
`vorschlag_typ`, `neustart_noetig`), `einstellen` (`werte: string`, JSON-Objekt; alles oder nichts; Antwort `ok`,
`fehler`, `neustart_noetig`) und `kommando` (`befehl: string`, `erkennen` oder `neustart`). Die Integration liest die
Einstellungen, sobald sich ein Knoten verbindet, und merkt sie sich für Reihenfolge der Zonen, Adresse und Namen.

## Diagnose auf Abruf

`reader.py` ruft `diagnose` auf. `live` liefert einzelne Werte (Karten, 3 s zwischengespeichert), die übrigen Teile
Sätze fester Länge in Blöcken; gelesen wird, bis `naechster` = `ende`. Feldlisten und Satzformate stehen in der
maßgeblichen Seite. Unbekannte Felder am Satzende werden übergangen. Karten fragen über den Websocket-Befehl
`lueftungsknoten/live` (`mac`), nur für Administratoren; `live: true` in `lueftungsknoten/overview` heißt, dass der
Knoten die Aktion hat.

`lueftungsknoten/history` (`mac`, `part`: `verlauf`, `phasen` oder `funk`, nur für Administratoren) liefert den Puffer
für die Diagnosekarte: `spalten`, `werte`, `stand`, `vollstaendig`. Die Integration merkt sich gelesene Sätze und holt
vom Knoten nur neue. Mit `stand` und `after` (Zeit des letzten Satzes) aus der vorigen Antwort kommt auch zur Karte nur
Neues. Hat der Knoten neu gestartet, wechselt `stand`, und `vollstaendig` ist wahr.

## Wichtige Entitäten für die Anzeige

Zustand, Raumlogik, Lüfterstärke aktuell, Betriebsart, Stärke Stockwerk, Luftbilanz Stockwerk, Busrolle, Teilnehmer
am Bus, Adresskonflikt, Lüfter x innen/außen, Raumtemperatur/Luftfeuchte, Taupunkt, Fenster Taupunktreserve,
Fenster Beschlaggefahr/nass/trocknen, Frost, Abtauen, Luftstrom, Abtaugrund, Letzte Phase, Letzter Zyklus,
Wechselbedarf, WRG Lüfter x letzte Phase/Tagesmittel, Lüfterfehler, Thread Signal/Linkqualität.

Ab 2.11.0 neu: WRG Lüfter x Mittel 10 min, Phasendauer Mittel 10 min, Lüfter x innen/außen Minimum/Maximum 10 min. Dafür entfallen
als Entität: Lüfter x innen/außen, Richtung Lüfter x, Luftstrom, Letzte Phase, Letzter Zyklus, Wechselbedarf und WRG
Lüfter x letzte Phase (alle in `diagnose`, Teil `live`).

## Wie die Integration die Knoten findet

- Gerät: ESPHome-Gerät mit `manufacturer: eigenbau`, `model: luefterknoten` (aus `esphome: project:
  eigenbau.luefterknoten`); ersatzweise ein Gerät mit der Entität „Busrolle“.
- Entitäten: über die `unique_id` der ESPHome-Integration `<MAC>/0/<typ>/<Name>` (z. B.
  `…/0/text_sensor/Busrolle`), ersatzweise über den Originalnamen. Die Entity-IDs werden nie abgeleitet – sie
  können umbenannt sein (z. B. mit Bereichspräfix).
- Knotenname für die Aktionen: `device_name` im Config-Entry der ESPHome-Integration, ersatzweise „Hostname“.
- Ab 2.10.0: Entität „Raumlogik“ vorhanden, Version aus „Konfiguration“ (sonst `sw_version` des Geräts) und die
  Aktion ist in HA registriert.

## Raumeigenschaften

Optional, ab Raumeigenschaften 0.4.0 (`ha_room_properties`, API compatible 3; ohne Warnung ab 0.4.3 mit current 5):

- Gelesen über `custom_components.ha_room_properties.api.query()` (Abfrage nach Namen, `API_VERSION` ≥ 2):
  `query(hass, "climate", ["climate_entity"], area_id=…, include_shared=False)` (Raumwerte aus
  `current_temperature`/`current_humidity` dieser Entität, wenn am Knoten nichts gewählt ist) und
  `query(hass, "window", ["name", "kind", "contacts", "covers", "actuators"], area_id=…)`; neu gelesen bei
  `SIGNAL_UPDATED`. Ältere Raumeigenschaften (typisierte API) werden nicht benutzt.
- API-Versionen: `api.check_version(5, 3)` („ok“, „newer“, „incompatible“), sonst
  `API_VERSION_CURRENT`/`API_VERSION_COMPATIBLE`, früher nur `API_VERSION` (gilt für beide; compatible erst ab 2).
  Erwartet: current 5, compatible 3
  (`room_properties.py`: `EXPECTED_CURRENT`, `EXPECTED_COMPATIBLE`). current anders → Warnung; compatible anders
  → Warnung, keine Aufrufe mehr, gespeicherte Raumdaten (`.storage/lueftungsknoten.room_properties`). Warnung beim
  Start und täglich (Log, Reparatur `room_properties_api`). Übersicht: `room_properties_api` = `ok`,
  `current_differs`, `incompatible` oder `missing`.
- Angeboten über `api.register_source(hass, "lueftungsknoten", …)`: je Knoten ein Element `ventilation`, Schlüssel
  `lueftungsknoten:<mac>`, mit `fan_entity`, `mode_entity`, `state_entity`, `strength_entity`, `temperature_entity`,
  `humidity_entity`, `co2_entity`, `heat_recovery_entity`, `problem_entity`, `room_logic_entity`; alle Entitäten
  des Knotens als `members`. Nach jeder Neuerkennung der Knoten `api.source_changed()`.
  Raumeigenschaften übernimmt eindeutige Elemente (`certain`, genau ein Bereich, kein mögliches Doppel) direkt,
  wenn dort `auto_add` an ist (Standard), sonst als Vorschlag. Nach dem Abmelden der Quelle bleiben übernommene
  Elemente stehen.
