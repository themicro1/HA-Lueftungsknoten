# HA-Lueftungsknoten

Home-Assistant-Integration (Custom Component, HACS) für die
[Lüftungsknoten](https://github.com/themicro1/Lueftungsknoten) – ESPHome-Knoten (ESP32-C6, Thread, RS-485), die
dezentrale inVENTer-Lüfter mit Wärmerückgewinnung steuern.

> **Status: in Entwicklung.** Noch kein installierbarer Stand. Bis dahin übernimmt eine Automation die Aufgabe:
> [`beispiele/uebergang-automation.yaml`](beispiele/uebergang-automation.yaml).

## Aufgabe

Die Knoten regeln selbst (Richtungswechsel, Luftbilanz, Abtauen, Feuchte-Boost, Beschlagschutz) und laufen ohne
Home Assistant weiter. Die Integration ergänzt, was die Knoten nicht selbst können:

1. **Fehlende Werte senden** (API-Aktionen der Knoten, Firmware ≥ 2.10.0):
   - Außentemperatur und -feuchte **nur an den Koordinator jedes Busses** – er verteilt sie über den Bus,
   - Raumtemperatur und -feuchte an Knoten ohne eigenen Raumsensor,
   - Anwesenheit je Raum.
2. **Informationen bündeln und übersichtlich anzeigen**: Knoten je Stockwerk/Bus, Rolle, Zustand, Luftbilanz,
   Raumlogik, Abtauen, Wärmerückgewinnung.

Die Integration baut auf der vorhandenen ESPHome-Integration auf (die Knoten bleiben normale ESPHome-Geräte).

## Schnittstelle der Knoten

Beschrieben im Knoten-Repository: [docs/home-assistant.md](https://github.com/themicro1/Lueftungsknoten/blob/main/docs/home-assistant.md)
(API-Aktionen, Entitäten, Konfiguration), Kurzfassung in [docs/schnittstelle.md](docs/schnittstelle.md).

## Lizenz

Noch nicht festgelegt.
