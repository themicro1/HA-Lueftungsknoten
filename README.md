# HA-Lueftungsknoten

Home-Assistant-Integration (Custom Component, HACS) für die
[Lüftungsknoten](https://github.com/themicro1/Lueftungsknoten) – ESPHome-Knoten (ESP32-C6, Thread, RS-485), die
dezentrale inVENTer-Lüfter mit Wärmerückgewinnung steuern.

> **Status: 0.10.1 (Firmware-Updates).** Senden, Entitäten und Einrichtung laufen mit einem echten Knoten
> (Firmware 2.12.0). Das Hinzufügen über „Entdeckt“ und das Firmware-Update sind mit nachgebildeten Knoten geprüft,
> aber noch nicht an einem echten.
> Bis zum Umstieg übernimmt eine Automation die Aufgabe: [`beispiele/uebergang-automation.yaml`](beispiele/uebergang-automation.yaml).

## Aufgabe

Die Knoten regeln selbst (Richtungswechsel, Luftbilanz, Abtauen, Feuchte-Boost, Beschlagschutz) und laufen ohne
Home Assistant weiter. Die Integration ergänzt, was die Knoten nicht selbst können:

1. **Fehlende Werte senden** (API-Aktionen der Knoten, Firmware ≥ 2.10.0):
   - Außentemperatur und -feuchte **nur an den Koordinator jedes Busses** (Busrolle „Koordinator“ oder
     „Allein (Notbetrieb)“) – er verteilt sie über den Bus. Die Rolle wird vor jedem Senden neu gelesen.
   - Raumtemperatur und -feuchte an jeden Knoten mit bekannter Quelle, auch mit eigenem Raumsensor: Der Knoten
     nimmt seinen eigenen Wert, ab Firmware 2.10.2 den gesendeten als Ersatz, wenn der Sensor ausfällt.
   - Anwesenheit je Knoten („eine Quelle an = jemand da“).
2. **Informationen bündeln und anzeigen**: Geräte je Zone, Hausübersicht, Lovelace-Karte, Diagnose.

Die Integration baut auf der ESPHome-Integration auf; die Knoten bleiben normale ESPHome-Geräte. Es gibt keine
eigene Verbindung zu den Knoten.

## Installation

1. HACS → Integrationen → ⋮ → Benutzerdefinierte Repositories → `https://github.com/themicro1/HA-Lueftungsknoten`,
   Kategorie „Integration“. Alternativ `custom_components/lueftungsknoten/` nach `/config/custom_components/` kopieren.
2. Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → „Lüftungsknoten“.

## Einrichtung

**Haus** (einmal, beim Hinzufügen der Integration): Sensor für Außentemperatur und Außenluftfeuchte wählen
(z. B. Wetterstation). Leer = unbekannt.

**Neuer Knoten:**

1. Der Knoten erscheint in Home Assistant unter „Entdeckt“ für **ESPHome**. Dort hinzufügen (Verbindung, Schlüssel).
2. Kurz danach erscheint er unter „Entdeckt“ für **Lüftungsknoten**. Hinzufügen führt durch Bereich, Name, Zone,
   Adresse, Typ und Sensoren (ab Firmware 2.12.0) und danach durch Raumwerte und Anwesenheit mit Vorschlägen aus
   dem Bereich.

Danach steht der Knoten mit eigenem Eintrag und Gerät unter „Lüftungsknoten“. Bis dahin schreibt die Integration ihn
nicht an. „Ignorieren“ blendet ihn dauerhaft aus; „Integration hinzufügen“ → „Lüftungsknoten“ zeigt alle noch
fehlenden Knoten, auch ignorierte. Den Eintrag löschen nimmt den Knoten nur hier heraus, bei ESPHome bleibt er.

Home Assistant führt seit 2026.8 je Integration ein eigenes Gerät, der Knoten hat also eines bei ESPHome und eines bei
Lüftungsknoten. Die Integration zeigt alle Entitäten des Knotens am Gerät unter „Lüftungsknoten“; Entity-IDs und
Verlauf bleiben, die Verbindung läuft weiter über ESPHome. Beim Start ordnet ESPHome sie kurz seinem Gerät zu, eine
Sekunde später stehen sie wieder hier. Bereich und Name gelten für beide Geräte, egal an welchem du sie änderst.
Löschst oder deaktivierst du den Eintrag, gehen die Entitäten zurück an das ESPHome-Gerät.

**Konfigurieren** gibt es am Eintrag „Lüftungsknoten“ (Haus) und an jedem Knoten:

| Eintrag | Menüpunkt | Inhalt |
|---|---|---|
| Haus | Außenluft | Quellen ändern |
| Haus | Zonen umbenennen | ab Firmware 2.12.0, siehe [unten](#zonen-und-stockwerke) |
| Knoten | Raumwerte und Anwesenheit | **Raumwerte**: Temperatur und Feuchte vom selben Gerät, z. B. Raumthermostat, nicht vom Knoten selbst; bei eigenem Raumsensor als Ersatz. **Anwesenheit**: Lichter, Bewegungs-/Präsenzmelder, Personen, Zonen … |
| Knoten | Name, Zone, Adresse … bis Neustart | ab Firmware 2.12.0, siehe [unten](#knoten-einrichten) |

Jede Seite wird mit „Speichern“ sofort übernommen; das Fenster darf danach jederzeit geschlossen werden.

**Update von 0.7 oder älter:** Beim ersten Start bekommt jeder vorhandene Knoten von selbst seinen eigenen Eintrag mit
den bisherigen Raumwerten und der Anwesenheit. Entitäten, Entity-IDs und Verlauf bleiben.

Knoten erkennt die Integration selbst: ESPHome-Geräte mit Hersteller `eigenbau`, Modell `luefterknoten`
(`esphome: project`), ersatzweise mit der Entität „Busrolle“. Entitäten werden über ihre `unique_id` gefunden;
umbenannte Entity-IDs stören nicht. Knoten unter Firmware 2.10.0 werden angezeigt, aber nicht angeschrieben.

## Knoten einrichten

Ab Firmware 2.12.0 laufen alle Knoten mit derselben ESPHome-Datei. Was sie unterscheidet, stellst du beim
Hinzufügen und später unter „Konfigurieren“ am Knoten ein (nur Administratoren). Jede Seite wird beim Absenden **sofort im Knoten**
gespeichert und gilt auch ohne Home Assistant.

| Seite | Inhalt |
|---|---|
| Name, Zone, Adresse, Typ und Sensoren | Name (so heißt danach auch das Gerät in HA, Entity-IDs bleiben), Zone (vorhandene wählen oder neue eintippen), Adresse (im ganzen Haus eindeutig), Single/Twin, gesteckte Sensoren |
| Fühler abgleichen, Drehrichtung, Abtauen | Abgleich der Temperaturfühler, Richtung je Lüfter tauschen, Abtauen ein/aus |
| Feuchte-Boost und Entfeuchten / Beschlagschutz | Schwellen und Stärken der Raumlogik |
| Erkennen, Neu starten | Lüfter 15 s laufen lassen; Neustart |

- **Typ:** Der Knoten schlägt Single oder Twin nach den angeschlossenen Temperaturfühlern vor. Bis zur Bestätigung
  bleiben die Lüfter aus.
- **Sensoren:** „Automatisch suchen“ schaltet einen gefundenen Sensor dauerhaft ein. Ausgeschaltete erzeugen keine
  Fehlermeldungen und keine Entitäten.
- Nach einer Änderung an Typ oder Sensoren startet der Knoten von selbst neu.
- Die ESPHome-Aktionen dahinter (`esphome.<knoten>_einstellen` …) prüft Home Assistant nicht auf Adminrechte.

## Firmware aktualisieren

Alle Knoten nutzen eine gemeinsame ESPHome-Datei. Ohne Zielangabe spielt der ESPHome Device Builder sie nur auf den
ersten Knoten, den er findet. Die Integration nennt ihm für jeden Knoten das Ziel:

1. Neues Bundle wie bisher in den **ESPHome Device Builder** importieren (Zusatz „ESPHome Device Builder“ mit
   eingeschalteter Home-Assistant-Anbindung, das ist die Vorgabe).
2. Jeder Knoten zeigt unter **Firmware** die installierte und die neue Version, auch unter Einstellungen → Updates. Die
   Integration sieht alle 30 Minuten nach, mit „Nach Updates suchen“ sofort.
3. **Installieren** an einem Knoten oder **Alle Knoten aktualisieren** am Gerät „Lüftung“.

- **Nichts geschieht von selbst.** Gebaut und aufgespielt wird nur, wenn du es startest.
- **Reihenfolge:** Gebaut wird einmal je Durchlauf, danach kommt ein Knoten nach dem anderen dran, der Koordinator
  zuletzt. Das Attribut `schritt` zeigt, was gerade läuft.
- **Kontrolle:** Der nächste Knoten beginnt erst, wenn sich der vorige mit der neuen Version zurückgemeldet hat. Bei einem
  Fehler stoppt der Durchlauf, wartende Knoten bleiben unverändert, und ein Reparatur-Hinweis nennt den Knoten.
- **Abbrechen:** den laufenden Auftrag im Device Builder abbrechen; damit endet der ganze Durchlauf.
- **Schlüssel:** Nichts wird aufgespielt, wenn `thread_tlv` in der `secrets.yaml` des Device Builders noch der Platzhalter
  ist (der Knoten fände sein Netz nicht mehr) oder wenn `api_key` nicht zu dem Schlüssel passt, mit dem Home Assistant
  mit dem Knoten verbunden ist.
- **Welche Datei:** `lueftungsknoten.yaml`; heißt sie anders, die Datei mit dem Projekt `eigenbau.luefterknoten` und MAC im
  Namen.
- **Knoten unter 2.12.0** zeigen die neue Version nur an. Sie brauchen den
  [Umstieg](https://github.com/themicro1/Lueftungsknoten/blob/main/docs/inbetriebnahme.md#umstieg-von-211x) mit ihrer
  bisherigen Datei.
- Verglichen wird die Version der Lüftungsknoten-Firmware. Ein neues ESPHome allein oder eine geänderte Vorgabe in der
  Datei erscheint nicht als Update; dafür im Device Builder mit Zielangabe installieren.

Ohne Device Builder bleibt die neue Version unbekannt, alles andere läuft normal. Während des Neustarts steht der Lüfter
kurz; die übrigen Knoten laufen weiter.

## Zonen und Stockwerke

**Zone** und **Stockwerk** sind zwei verschiedene Dinge:

- Eine **Zone** sind die Knoten an einem Bus: Sie laufen im Takt, haben einen Koordinator und eine gemeinsame
  Luftbilanz. Die Zone steht im Knoten.
- Das **Stockwerk** kommt aus Home Assistant: Gerät des Knotens → Bereich → Etage. Die Karten gruppieren danach. Ist
  dort nichts zugeordnet, gruppieren sie nach Zone.

Namen und Anzahl der Zonen sind frei (Firmware ab 2.12.0, ältere kennt nur Unten und Oben):

- **Anlegen:** unter „Name, Zone, Adresse …“ des Knotens einen neuen Namen eintippen. Dafür müssen alle Knoten verbunden sein, damit
  die Kennung am Bus frei ist.
- **Umbenennen:** „Konfigurieren“ am Haus → „Zonen umbenennen“. Der Name wird sofort in allen Knoten der Zone gespeichert;
  Kennung am Bus, Entity-IDs und Verlauf bleiben.
- **Entfernen:** alle Knoten einer anderen Zone zuordnen, dann das leere Gerät der Zone löschen.

## Senden

| Aktion | an | wann |
|---|---|---|
| `aussenluft` | Knoten mit Busrolle Koordinator / Allein (Notbetrieb) | alle 5 min; bei Änderung ≥ 0,2 K bzw. ≥ 1 % rF (höchstens alle 30 s); sofort bei Rollenwechsel oder wenn ein Knoten wieder verbunden ist |
| `raumwerte` | alle Knoten mit gewählter Quelle oder Thermostat aus Raumeigenschaften (nie der Messwert des Knotens selbst) | wie oben |
| `anwesenheit` | Knoten mit gewählten Quellen | sofort bei Änderung, alle 5 min |

- Unbekannter Wert (Quelle nicht verfügbar) → `-999`; der Knoten rechnet dann ohne ihn.
- Anwesenheit: alle Quellen unbekannt → nichts senden; nach 30 min nimmt der Knoten „jemand da“ an.
- Nach einem OTA auf 2.10.0 meldet ESPHome die neuen Aktionen an; der Knoten bekommt sofort alle Werte.

## Raumeigenschaften

Ist die Integration [Raumeigenschaften](https://github.com/themicro1/HA-Room-Properties) (`ha_room_properties`,
ab 0.4.0) eingerichtet, arbeiten beide zusammen. Ohne sie läuft alles wie bisher.

**Lesen** (je Bereich eines Knotens):

- **Raumwerte:** Ist für einen Knoten nichts gewählt, kommen Temperatur und
  Feuchte vom Thermostat bzw. der Heizungsgruppe des Raums (Element Heizen/Kühlen, Attribute
  `current_temperature`/`current_humidity` desselben Geräts). Eine eigene Auswahl geht immer vor.
- **Fenster:** offen/gekippt aus den Kontakten der Fenster des Raums; die Karte zeigt „Fenster offen/gekippt“,
  die Übersicht (`lueftungsknoten/overview`) je Knoten unter `room` Thermostat, Fenster mit Kontakten und Behang.

**Veröffentlichen:** Jeder Knoten wird Raumeigenschaften als Element **Lüftung** angeboten (Quelle
„Lüftungsknoten“). Ein Knoten mit Bereich, der kein mögliches Doppel ist, wird dort direkt übernommen, solange
„Eindeutiges ohne Nachfrage übernehmen“ an ist (Standard); sonst erscheint er unter „Vorschläge“. Beides und die
Quelle „Lüftungsknoten“ selbst stellst du bei der Integration Raumeigenschaften unter „Konfigurieren“ ein. Danach
steht dort, welche Geräte es im Raum gibt und in welcher Entität ihre wichtigen Eigenschaften stehen:

| Feld | Entität des Knotens |
|---|---|
| `system` / `air_role` / `heat_recovery` | dezentral im Paar / Zu- und Abluft / ja |
| `fan_entity` | Lüfter |
| `mode_entity` | Betriebsart |
| `state_entity` | Zustand |
| `strength_entity` | Lüfterstärke aktuell |
| `temperature_entity`, `humidity_entity` | Raumtemperatur, Luftfeuchte (nur mit eigenem Raumsensor) |
| `co2_entity` | CO₂ (wenn vorhanden) |
| `heat_recovery_entity` | WRG Lüfter 1 Tagesmittel (sonst Mittel 10 min, letzte Phase) |
| `problem_entity` | Lüfterfehler |
| `room_logic_entity` | Raumlogik |

**API-Version:** Raumeigenschaften nennt eine Version „current“ (steigt mit jeder neuen oder geänderten
Funktion) und „compatible“ (steigt nur, wenn etwas wegfällt oder sich anders verhält). Lüftungsknoten ist für
current 5 / compatible 3 gebaut, also Raumeigenschaften ab 0.4.3; 0.4.0 bis 0.4.2 laufen weiter, nur mit
Warnung. Am besten beide zusammen aktualisieren und HA einmal neu starten.

- **current weicht ab:** Warnung im Log und als Reparatur-Hinweis, sonst läuft alles normal.
- **compatible passt nicht:** zusätzlich wird Raumeigenschaften nicht mehr abgefragt und die Knoten werden dort
  nicht mehr angeboten; Raumwerte und Fenster kommen aus den zuletzt gespeicherten Raumdaten. Keine Fehler, kein
  Ausfall.
- Gewarnt wird beim Start und danach einmal täglich, solange die Abweichung besteht.
- Die gelesenen Raumdaten werden gespeichert und gelten auch beim Start (bevor Raumeigenschaften geladen ist)
  und wenn eine Abfrage scheitert.

Der Lüfter wird dabei nicht zusätzlich als „vermutete Lüftung“ vorgeschlagen. Werte, die du in Raumeigenschaften
selbst einträgst, bleiben; ändern sich Entitäten der Knoten, werden leere Felder nachgetragen.

## Entitäten

Eigene Entitäten nur dort, wo sie etwas zusammenfassen; die Werte der Knoten kommen aus ihren ESPHome-Entitäten.

| Gerät | Entität | Inhalt |
|---|---|---|
| Lüftung | Knoten verbunden | Anzahl; Attribute: gesamt, mit Raumlogik, Knotenliste |
| Lüftung | Warnung | Problem im Haus; Attribut `warnungen` |
| Lüftung | Letzte Sendung | Zeitpunkt (Diagnose) |
| Lüftung | Alle Knoten aktualisieren | Taste, nur verfügbar, wenn es [Updates](#firmware-aktualisieren) gibt |
| Knoten | Firmware | installierte und neue Version, Installieren |
| Lüftung Zone *Name* | Koordinator | Knotenname des Koordinators |
| Lüftung Zone *Name* | Luftbilanz, Teilnehmer, Stärke | vom Koordinator des Busses |
| Lüftung Zone *Name* | Adresskonflikt | ein Knoten der Zone meldet einen |
| Lüftung Zone *Name* | Busproblem | kein oder mehr als ein Koordinator |

Für jede [Zone](#zonen-und-stockwerke), in der ein Knoten mit Adresse arbeitet, entsteht ein Gerät. Neue kommen ohne
Neustart dazu. Arbeitet in einer Zone kein Knoten mehr, bleibt ihr Gerät stehen (nicht verfügbar) und lässt sich auf
der Geräteseite löschen.

Warnungen: nicht verbunden, Firmware < 2.10.0 (nur Hinweis), nicht eingerichtet (Adresse 0), Lüfterfehler,
Adresskonflikt, Eingänge veraltet („zu alt“ in „Eingänge“), Thread schwach (Linkqualität ≤ 1 oder Signal
< −85 dBm), kein/mehrere Koordinatoren.

## Karten

Vier Karten, automatisch geladen (keine Ressource von Hand nötig) und in der Kartenauswahl unter „Lüftungsknoten“:

| Karte | zeigt |
|---|---|
| `custom:lueftungsknoten-house-card` | **Haus** im Schnitt: jedes Stockwerk mit seinen Knoten und der Luftbilanz der Zone, Außenluft, Knoten ohne Stockwerk darunter. Klick auf einen Knoten öffnet seinen Luftweg. |
| `custom:lueftungsknoten-airflow-card` | **Luftweg** eines Knotens: Wand mit Lüfter und Wärmespeicher, Temperaturen, Wärmerückgewinnung, Fensterrand gegen Taupunkt, Verlauf der Feuchte, Bedienung |
| `custom:lueftungsknoten-card` | **Liste**: eine Zeile je Knoten; Klick öffnet den Lüfter |
| `custom:lueftungsknoten-diagnose-card` | **Diagnose** eines Knotens, nur für Administratoren: alle Livewerte, dazu 1, 6 oder 24 Stunden Temperaturen, Wärmerückgewinnung, Phasendauer, Stärke, Luftstrom, Wechselbedarf und Thread, letzte Phasen als Tabelle |

```yaml
type: custom:lueftungsknoten-house-card
# title: Lüftung          # "" = ohne Titel
# hours: 24               # Stunden im Verlauf (1–168)
# show_history: true
# show_controls: true     # Automatik, Boost, Entfeuchten, Aus
```

```yaml
type: custom:lueftungsknoten-airflow-card
# node: D 4               # ohne Angabe: Auswahl aller Knoten oben auf der Karte
# hours, show_history, show_controls wie oben
```

```yaml
type: custom:lueftungsknoten-card
# title: Lüftung
# floors: [Obergeschoss]  # Stockwerke aus Home Assistant oder Zonen; sonst alle
# show_room: true         # Raumtemperatur/-feuchte
# details: false          # Koordinator, Teilnehmer, Luftbilanz, letzte Phase, Raumlogik, Wärmerückgewinnung
# show_hrv: true          # Wärmerückgewinnung in den Einzelheiten
```

```yaml
type: custom:lueftungsknoten-diagnose-card
# node: D 4               # ohne Angabe: Auswahl aller Knoten oben auf der Karte
# title: Diagnose
# hours: 6                # Zeitraum beim Öffnen (1–24)
```

- **Livewerte** (Richtung, Temperaturen, Wärmerückgewinnung und Dauer der letzten Phase) liest die Karte ab Firmware
  2.11.0 direkt vom Knoten, nur für Administratoren und nur solange sie sichtbar ist (Luftweg alle 10 s, Liste mit
  `details` alle 30 s). Alle anderen sehen die 10-Minuten-Werte aus Home Assistant: Mittel der Wärmerückgewinnung,
  Temperaturen als Spanne („16…21°“) und Doppelpfeile im Wechselbetrieb; beim Abtauen und bei fester Richtung stimmt
  die Richtung trotzdem. Mit älterer Firmware kommen die Werte wie bisher aus den Entitäten.
- **Diagnosekarte** (Firmware ab 2.11.0): Die Kurven kommen aus dem Arbeitsspeicher des Knotens, nicht aus dem
  Recorder. Beim ersten Öffnen liest die Integration den ganzen Puffer, danach jede Minute nur, was neu ist, und nur
  solange die Karte sichtbar ist. Nach einem Neustart des Knotens beginnen die Kurven neu.
  In der Tabelle steht bei zwei Lüftern je Phase nur der mit Zuluft (nur dort gibt es eine Wärmerückgewinnung);
  der andere läuft in derselben Zeit auf Abluft.
- **Verlauf** (Haus, Luftweg) kommt aus dem Recorder und braucht einen eigenen Feuchtesensor am Knoten; sonst entfällt er.
- **Boost** überlagert die Betriebsart und wird deshalb getrennt geschaltet; bei „Aus“ ist er gesperrt.

## Diagnose

Geräte & Dienste → Lüftungsknoten → ⋮ → Diagnose herunterladen: je Knoten Version, Busrolle, Zone, Adresse,
„Eingänge“, Raumlogik, verfügbare Aktionen, Optionen, Warnungen und die zuletzt gesendeten Werte mit Ergebnis.
Bereichsnamen sind nicht enthalten.

Ab Firmware 2.11.0 liest der Download zusätzlich den Puffer jedes Knotens (`diagnosepuffer`): Livewerte, Verlauf alle
30 s, jede Phase und Thread-Werte alle 5 min, jeweils die letzten 24 h seit dem letzten Neustart des Knotens, und ab 2.12.0 alle Einstellungen. Diese
Werte belasten weder Funk noch Recorder, solange niemand sie abruft.

Dieselben Werte zeigt die Diagnosekarte als Kurven. Karten und Download geben sie nur an Administratoren.
Die ESPHome-Aktion `esphome.<knoten>_diagnose` selbst prüft Home Assistant nicht auf Adminrechte; sie liest nur und ändert nichts.

## Umstieg von der Übergangs-Automation

1. Integration einrichten, Knoten hinzufügen.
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
