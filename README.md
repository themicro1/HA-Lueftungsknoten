# HA-Lueftungsknoten

Home-Assistant-Integration (Custom Component, HACS) für die
[Lüftungsknoten](https://github.com/themicro1/Lueftungsknoten) – ESPHome-Knoten (ESP32-C6, Thread, RS-485), die
dezentrale inVENTer-Lüfter mit Wärmerückgewinnung steuern.

> **Status: 0.1.0, erste Fassung.** Getestet mit nachgebildeten Knoten (pytest), noch nicht im echten Haus.
> Bis zum Umstieg übernimmt eine Automation die Aufgabe: [`beispiele/uebergang-automation.yaml`](beispiele/uebergang-automation.yaml).

## Aufgabe

Die Knoten regeln selbst (Richtungswechsel, Luftbilanz, Abtauen, Feuchte-Boost, Beschlagschutz) und laufen ohne
Home Assistant weiter. Die Integration ergänzt, was die Knoten nicht selbst können:

1. **Fehlende Werte senden** (API-Aktionen der Knoten, Firmware ≥ 2.10.0):
   - Außentemperatur und -feuchte **nur an den Koordinator jedes Busses** (Busrolle „Koordinator“ oder
     „Allein (Notbetrieb)“) – er verteilt sie über den Bus. Die Rolle wird vor jedem Senden neu gelesen.
   - Raumtemperatur und -feuchte an Knoten **ohne** eigenen Raumsensor.
   - Anwesenheit je Knoten („eine Quelle an = jemand da“).
2. **Informationen bündeln und anzeigen**: Geräte je Stockwerk, Hausübersicht, Lovelace-Karte, Diagnose.

Die Integration baut auf der ESPHome-Integration auf; die Knoten bleiben normale ESPHome-Geräte. Es gibt keine
eigene Verbindung zu den Knoten.

## Installation

1. HACS → Integrationen → ⋮ → Benutzerdefinierte Repositories → `https://github.com/themicro1/HA-Lueftungsknoten`,
   Kategorie „Integration“. Alternativ `custom_components/lueftungsknoten/` nach `/config/custom_components/` kopieren.
2. Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → „Lüftungsknoten“.

## Einrichtung

**Einrichten:** Sensor für Außentemperatur und Außenluftfeuchte wählen (z. B. Wetterstation). Leer = unbekannt.

**Konfigurieren** (Optionen der Integration):

| Menüpunkt | Inhalt |
|---|---|
| Außenluft | Quellen ändern |
| Knoten einstellen | Knoten wählen, dann **Raumwerte** (nur ohne eigenen Raumsensor: Temperatur und Feuchte vom selben Gerät, z. B. Raumthermostat) und **Anwesenheit** (Lichter, Bewegungs-/Präsenzmelder, Personen, Zonen …). Vorschlag aus dem Bereich des Knotens. |
| Speichern und schließen | übernimmt alle Änderungen |

Knoten erkennt die Integration selbst: ESPHome-Geräte mit Hersteller `eigenbau`, Modell `luefterknoten`
(`esphome: project`), ersatzweise mit der Entität „Busrolle“. Entitäten werden über ihre `unique_id` gefunden;
umbenannte Entity-IDs stören nicht. Knoten unter Firmware 2.10.0 werden angezeigt, aber nicht angeschrieben.

## Senden

| Aktion | an | wann |
|---|---|---|
| `aussenluft` | Knoten mit Busrolle Koordinator / Allein (Notbetrieb) | alle 5 min; bei Änderung ≥ 0,2 K bzw. ≥ 1 % rF (höchstens alle 30 s); sofort bei Rollenwechsel oder wenn ein Knoten wieder verbunden ist |
| `raumwerte` | Knoten ohne eigenen Raumsensor mit gewählter Quelle | wie oben |
| `anwesenheit` | Knoten mit gewählten Quellen | sofort bei Änderung, alle 5 min |

- Unbekannter Wert (Quelle nicht verfügbar) → `-999`; der Knoten rechnet dann ohne ihn.
- Anwesenheit: alle Quellen unbekannt → nichts senden; nach 30 min nimmt der Knoten „jemand da“ an.
- Nach einem OTA auf 2.10.0 meldet ESPHome die neuen Aktionen an; der Knoten bekommt sofort alle Werte.

## Entitäten

Eigene Entitäten nur dort, wo sie etwas zusammenfassen; die Werte der Knoten bleiben an den ESPHome-Geräten.

| Gerät | Entität | Inhalt |
|---|---|---|
| Lüftung | Knoten verbunden | Anzahl; Attribute: gesamt, mit Raumlogik, Knotenliste |
| Lüftung | Warnung | Problem im Haus; Attribut `warnungen` |
| Lüftung | Letzte Sendung | Zeitpunkt (Diagnose) |
| Lüftung Unten / Oben | Koordinator | Knotenname des Koordinators |
| Lüftung Unten / Oben | Luftbilanz, Teilnehmer, Stärke | vom Koordinator des Busses |
| Lüftung Unten / Oben | Adresskonflikt | ein Knoten des Stockwerks meldet einen |
| Lüftung Unten / Oben | Busproblem | kein oder mehr als ein Koordinator |

Warnungen: nicht verbunden, Firmware < 2.10.0 (nur Hinweis), nicht eingerichtet (Adresse 0), Lüfterfehler,
Adresskonflikt, Eingänge veraltet („zu alt“ in „Eingänge“), Thread schwach (Linkqualität ≤ 1 oder Signal
< −85 dBm), kein/mehrere Koordinatoren.

## Karte

Die Karte wird automatisch geladen (keine Ressource von Hand nötig):

```yaml
type: custom:lueftungsknoten-card
# title: Lüftung        # optional, "" = ohne Titel
# floors: [oben]        # optional, sonst alle Stockwerke mit Knoten
# show_room: true       # Raumtemperatur/-feuchte
# show_hrv: true        # Wärmerückgewinnung letzte Phase
```

Je Stockwerk: Koordinator, Teilnehmer, Luftbilanz, Stärke; je Knoten: Zustand, Lüfterstärke, Raumlogik,
Wärmerückgewinnung, Frost/Abtauen, Warnungen. Klick öffnet den Lüfter des Knotens.

## Diagnose

Geräte & Dienste → Lüftungsknoten → ⋮ → Diagnose herunterladen: je Knoten Version, Busrolle, Stockwerk, Adresse,
„Eingänge“, Raumlogik, verfügbare Aktionen, Optionen, Warnungen und die zuletzt gesendeten Werte mit Ergebnis.
Bereichsnamen sind nicht enthalten.

## Umstieg von der Übergangs-Automation

1. Integration einrichten, Knoten einstellen.
2. Diagnose prüfen: „gesendet“ zeigt Werte mit `ok: true`; am Knoten zeigt „Eingänge“ die Herkunft „HA“.
3. Übergangs-Automation ausschalten (nicht löschen), ein paar Tage beobachten, dann löschen.

## Entwicklung

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
ruff check . && ruff format --check .
pytest -q
```

Schnittstelle der Knoten: [Lueftungsknoten/docs/home-assistant.md](https://github.com/themicro1/Lueftungsknoten/blob/main/docs/home-assistant.md)
(maßgeblich), Kurzfassung in [docs/schnittstelle.md](docs/schnittstelle.md).

## Lizenz

[MIT](LICENSE)
