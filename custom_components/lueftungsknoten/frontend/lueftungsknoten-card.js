/*
 * Lovelace-Karten der Integration Lüftungsknoten (MIT):
 *   lueftungsknoten-card          kompakte Liste, eine Zeile je Knoten
 *   lueftungsknoten-house-card    Haus im Schnitt mit allen Stockwerken, Klick öffnet den Luftweg des Knotens
 *   lueftungsknoten-airflow-card  Luftweg eines Knotens: Wand, Wärmespeicher, Temperaturen, Verlauf, Bedienung
 *   lueftungsknoten-diagnose-card Livewerte und Diagnosepuffer eines Knotens (nur für Administratoren)
 * Struktur (welcher Knoten, welche Entität) kommt per Websocket "lueftungsknoten/subscribe", die Werte direkt
 * aus hass.states. Keine Abhängigkeiten, kein Build-Schritt.
 */

const CARD_VERSION = "0.10.1";

const TEXT = {
  de: {
    title: "Lüftung",
    not_loaded: "Integration Lüftungsknoten ist nicht eingerichtet.",
    no_nodes: "Keine Knoten gefunden.",
    no_floor: "Ohne Stockwerk",
    no_zone: "Ohne Zone",
    zone: "Zone {n}",
    coordinator: "Koordinator",
    participants: "Teilnehmer",
    balance: "Luftbilanz",
    strength: "Stärke",
    room_logic: "Raumlogik",
    hrv: "WRG",
    window_open: "Fenster offen",
    window_tilted: "Fenster gekippt",
    defrost: "Abtauen",
    frost: "Frost",
    offline: "nicht verbunden",
    direction: { Zuluft: "Zuluft", Abluft: "Abluft" },
    outside: "Draußen",
    room: "Raum",
    humidity: "Feuchte",
    heat_back: "Wärme zurück",
    window_edge: "Fensterrand",
    dew_point: "Taupunkt",
    below_dew: "Fensterrand {k} K unter dem Taupunkt",
    above_dew: "Fensterrand {k} K über dem Taupunkt",
    history: "Luftfeuchte in %, letzte {h} Stunden",
    balance_even: "Luftbilanz ausgeglichen",
    balance_in: "Luftbilanz {p} % mehr Zuluft",
    balance_out: "Luftbilanz {p} % mehr Abluft",
    connected: "{a} von {n} verbunden",
    connected_long: "{a} von {n} Knoten verbunden",
    back: "Zurück zum Haus",
    until: "bis",
    node_missing: "Knoten nicht gefunden: {n}",
    wall_label: "Schnitt durch die Außenwand mit Lüfter und Wärmespeicher",
    history_label: "Verlauf der Luftfeuchte und was die Lüftung dabei getan hat",
    kinds: { normal: "Automatik", fog: "Beschlagschutz", dry: "Boost und Entfeuchten", defrost: "Abtauen", off: "Aus" },
    why: {
      defrost: "Warme Raumluft taut die Außenhaube",
      fault: "Lüfter prüfen",
      wet: "Das Fenster ist vermutlich nass",
      fog: "Das Fenster könnte beschlagen",
      humid: "Feuchte {h} %",
    },
    states: {}, // Texte der Firmware sind deutsch
    modes: { Automatik: "Automatik", Entfeuchten: "Entfeuchten", Aus: "Aus" },
    boost: "Boost",
    form: { node: "Knoten (z. B. D 4), leer = Auswahl", title: "Titel", show_history: "Verlauf zeigen", show_controls: "Bedienung zeigen", hours: "Stunden im Verlauf", show_room: "Raumwerte zeigen", details: "Technische Einzelheiten zeigen" },
    phase: "Phase",
    diag: {
      title: "Diagnose",
      admin: "Diagnosedaten sehen nur Administratoren.",
      firmware: "Diese Firmware hat keine Diagnose auf Abruf (ab 2.11.0).",
      offline: "Der Knoten ist nicht verbunden.",
      loading: "Verlauf wird vom Knoten gelesen …",
      failed: "Der Knoten hat nicht geantwortet, nächster Versuch gleich.",
      empty: "Noch keine Daten in diesem Zeitraum",
      since: "Der Knoten hält höchstens 24 Stunden, nach einem Neustart beginnt der Verlauf neu.",
      range: "Zeitraum",
      band: "Fläche: kleinster bis größter Wert, Linie: Mittel",
      fan: "Lüfter {n}",
      inside: "innen",
      outside: "außen",
      hrv: "Wärmerückgewinnung",
      now: "Jetzt",
      direction: "Richtung",
      airflow: "Luftstrom",
      need: "Wechselbedarf",
      stage: "Richtungswechsel",
      status: "Stand",
      running: "Phase läuft seit",
      last: "Letzte Phase",
      cycle: "Letzter Zyklus",
      signal: "Signal",
      quality: "Linkqualität",
      neighbors: "Router-Nachbarn",
      retries: "Wiederholungen",
      busy: "Kanal belegt",
      strength: "Stärke",
      temperature: "Temperaturen Lüfter {n} in °C",
      power: "Stärke und Luftstrom in %",
      need_chart: "Wechselbedarf in % (ab 100 kann, ab 200 muss die Richtung wechseln)",
      phases: "Dauer der Phasen in s",
      hrv_chart: "Wärmerückgewinnung je Phase in %",
      signal_chart: "Thread-Signal in dBm",
      radio_chart: "Thread: Wiederholungen und Kanalbelegung in %",
      table_show: "Letzte Phasen als Tabelle",
      table_hide: "Tabelle schließen",
      columns: ["Ende", "Lüfter", "Richtung", "Dauer", "WRG", "Zuluft", "Außenluft", "Raum"],
      supply_by: "Zuluft durch",
      supply_note: "Eine Zeile je Phase: der Lüfter mit Zuluft. Der andere läuft in derselben Zeit auf Abluft.",
      stages: {},
      directions: { Zuluft: "Zuluft", Abluft: "Abluft", Aus: "Aus" },
    },
    warnings: {
      offline: "nicht verbunden",
      firmware_old: "Firmware < 2.10.0",
      fan_fault: "Lüfterfehler",
      address_conflict: "Adresskonflikt",
      inputs_stale: "Eingänge veraltet",
      thread_weak: "Thread schwach",
      unconfigured: "nicht eingerichtet",
      no_coordinator: "kein Koordinator",
      multiple_coordinators: "mehrere Koordinatoren",
    },
  },
  en: {
    title: "Ventilation",
    not_loaded: "The Lüftungsknoten integration is not set up.",
    no_nodes: "No nodes found.",
    no_floor: "No floor",
    no_zone: "No zone",
    zone: "Zone {n}",
    coordinator: "Coordinator",
    participants: "Participants",
    balance: "Air balance",
    strength: "Strength",
    room_logic: "Room logic",
    hrv: "HRV",
    window_open: "Window open",
    window_tilted: "Window tilted",
    defrost: "Defrosting",
    frost: "Frost",
    offline: "not connected",
    direction: { Zuluft: "Supply", Abluft: "Exhaust" },
    outside: "Outside",
    room: "Room",
    humidity: "Humidity",
    heat_back: "Heat recovered",
    window_edge: "Window edge",
    dew_point: "Dew point",
    below_dew: "Window edge {k} K below the dew point",
    above_dew: "Window edge {k} K above the dew point",
    history: "Humidity in %, last {h} hours",
    balance_even: "Air balance even",
    balance_in: "Air balance {p} % more supply",
    balance_out: "Air balance {p} % more exhaust",
    connected: "{a} of {n} connected",
    connected_long: "{a} of {n} nodes connected",
    back: "Back to the house",
    until: "to",
    node_missing: "Node not found: {n}",
    wall_label: "Section through the outer wall with fan and heat storage",
    history_label: "Humidity over time and what the ventilation did",
    kinds: { normal: "Automatic", fog: "Fog protection", dry: "Boost and dehumidify", defrost: "Defrosting", off: "Off" },
    why: {
      defrost: "Warm room air thaws the outer hood",
      fault: "Check the fan",
      wet: "The window is probably wet",
      fog: "The window may fog up",
      humid: "Humidity {h} %",
    },
    states: {
      Automatik: "Automatic", Beschlagschutz: "Fog protection", "Fenster trocknen": "Drying the window",
      Entfeuchten: "Dehumidifying", "Turbo entfeuchten": "Turbo dehumidifying", Abtauen: "Defrosting", Aus: "Off",
      Lüfterfehler: "Fan fault", Erkennen: "Identify", Zuluft: "Supply", Abluft: "Exhaust",
      Wechselbetrieb: "Alternating", Mindeststärke: "Minimum strength", Stillstand: "Standstill", Manuell: "Manual",
    },
    modes: { Automatik: "Automatic", Entfeuchten: "Dehumidify", Aus: "Off" },
    boost: "Boost",
    form: { node: "Node (e.g. D 4), empty = selection", title: "Title", show_history: "Show history", show_controls: "Show controls", hours: "Hours of history", show_room: "Show room values", details: "Show technical details" },
    phase: "Phase",
    // Nur die Vorgaben der Firmware; eigene Zonennamen erscheinen, wie der Knoten sie meldet
    zones: { Unten: "Lower", Oben: "Upper" },
    diag: {
      title: "Diagnostics",
      admin: "Only administrators can see diagnostic data.",
      firmware: "This firmware has no diagnostics on demand (2.11.0 or later).",
      offline: "The node is not connected.",
      loading: "Reading the history from the node …",
      failed: "The node did not answer, trying again shortly.",
      empty: "No data in this period yet",
      since: "The node keeps up to 24 hours; the history starts over after a restart.",
      range: "Period",
      band: "Area: lowest to highest value, line: mean",
      fan: "Fan {n}",
      inside: "inside",
      outside: "outside",
      hrv: "Heat recovery",
      now: "Now",
      direction: "Direction",
      airflow: "Airflow",
      need: "Need to switch",
      stage: "Direction change",
      status: "Status",
      running: "Phase running for",
      last: "Last phase",
      cycle: "Last cycle",
      signal: "Signal",
      quality: "Link quality",
      neighbors: "Router neighbors",
      retries: "Retries",
      busy: "Channel busy",
      strength: "Strength",
      temperature: "Temperatures fan {n} in °C",
      power: "Strength and airflow in %",
      need_chart: "Need to switch in % (from 100 the direction may, from 200 it must change)",
      phases: "Length of the phases in s",
      hrv_chart: "Heat recovery per phase in %",
      signal_chart: "Thread signal in dBm",
      radio_chart: "Thread: retries and channel use in %",
      table_show: "Latest phases as a table",
      table_hide: "Close table",
      columns: ["End", "Fan", "Direction", "Length", "HRV", "Supply", "Outdoor", "Room"],
      supply_by: "Supply by",
      supply_note: "One row per phase: the fan on supply. The other one is on exhaust at the same time.",
      stages: { aus: "off", Erkennen: "identify", Abtauen: "defrosting", fest: "fixed", wechselt: "changing", "lange Phase": "long phase", "noch nicht": "not yet", kann: "may", muss: "must" },
      directions: { Zuluft: "Supply", Abluft: "Exhaust", Aus: "Off" },
    },
    warnings: {
      offline: "not connected",
      firmware_old: "firmware < 2.10.0",
      fan_fault: "fan fault",
      address_conflict: "address conflict",
      inputs_stale: "inputs stale",
      thread_weak: "weak Thread link",
      unconfigured: "not configured",
      no_coordinator: "no coordinator",
      multiple_coordinators: "several coordinators",
    },
  },
};

const INFO_WARNINGS = new Set(["firmware_old"]);

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const zoneName = (zone, t) => fill(t.zone, { n: t.zones?.[zone.name] || zone.name });

const configForm = (schema) => ({
  schema,
  computeLabel: (field) => (TEXT[(document.documentElement.lang || "en").slice(0, 2)] || TEXT.en).form[field.name] || field.name,
});

const STYLES = `
  ha-card { overflow: hidden; container-type: inline-size; color: var(--primary-text-color); font-size: 14px; line-height: 1.4;
    --lk-card: var(--ha-card-background, var(--card-background-color, #fff)); --lk-soft: #eef0f2; --lk-cold: #2a78d6;
    --lk-warm: #eb6834; --lk-aqua: #1baf7a; --lk-coldbg: #e3eefb; --lk-warmbg: #fdeadf; --lk-wall: #d5d8db;
    --lk-on: #0b63b0; --lk-onbg: #dcebfa; }
  ha-card.dark { --lk-soft: #292c2f; --lk-cold: #3987e5; --lk-warm: #d95926; --lk-aqua: #199e70; --lk-coldbg: #16283d;
    --lk-warmbg: #3a2218; --lk-wall: #474c51; --lk-on: #9cc9f7; --lk-onbg: #1b3a58; }
  h1 { margin: 0; font-size: 20px; font-weight: 500; line-height: 1.2; }
  h2 { margin: 0; font-size: 16px; font-weight: 500; }
  button { font: inherit; color: inherit; text-align: left; border: 0; background: none; cursor: pointer; }
  button:focus-visible { outline: 2px solid var(--lk-cold); outline-offset: -2px; }
  .fan { flex: none; }
  .main { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: flex-start; }
  .name { font-weight: 500; }
  .sub { color: var(--secondary-text-color); }
  .small { font-size: 12px; color: var(--secondary-text-color); }
  .value { font-size: 18px; font-weight: 500; white-space: nowrap; }
  .empty { color: var(--secondary-text-color); padding: 16px; }
  .chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
  .chip { display: inline-flex; align-items: center; gap: 3px; font-size: 12px; padding: 1px 8px; border-radius: 10px; line-height: 1.6;
    color: var(--primary-text-color); }
  .chip ha-icon { --mdc-icon-size: 14px; }
  .chip.warn { background: color-mix(in srgb, var(--error-color, #db4437) 22%, transparent); }
  .chip.info { background: color-mix(in srgb, var(--warning-color, #ffa600) 22%, transparent); }
  .chip.cold { background: var(--lk-coldbg); }

  .list-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 16px; }
  .list-floor { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; padding: 8px 16px; background: var(--lk-soft); }
  .row { display: flex; align-items: center; gap: 12px; width: 100%; box-sizing: border-box; min-height: 60px; padding: 8px 16px;
    border-top: 1px solid var(--divider-color); }
  .right { display: flex; flex-direction: column; align-items: flex-end; white-space: nowrap; }

  .air-head { display: flex; align-items: center; gap: 14px; width: 100%; box-sizing: border-box; padding: 16px; }
  .big { font-size: 22px; font-weight: 500; line-height: 1.2; }
  .huge { font-size: 28px; font-weight: 500; white-space: nowrap; }
  .wall, .chart { display: block; width: 100%; height: auto; }
  .wall { max-height: 320px; background: linear-gradient(90deg, var(--lk-coldbg) 50%, var(--lk-warmbg) 50%); }
  .wall text { fill: var(--primary-text-color); }
  .axis { font-size: 11px; fill: var(--secondary-text-color); }
  .air-body { display: flex; flex-direction: column; gap: 18px; padding: 16px; }
  .flow { animation: flow 1.4s linear infinite; }
  @keyframes flow { from { stroke-dashoffset: 24; } to { stroke-dashoffset: 0; } }
  @media (prefers-reduced-motion: reduce) { .flow { animation: none; } }
  .scale { position: relative; height: 36px; margin-top: 4px; }
  .scale b { position: absolute; left: 0; right: 0; top: 25px; height: 6px; border-radius: 3px; background: var(--lk-soft); }
  .scale i { position: absolute; top: 20px; width: 3px; height: 15px; margin-left: -1px; background: var(--primary-text-color); }
  .scale span { position: absolute; top: 0; padding: 0 6px; font-size: 12px; white-space: nowrap; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; color: var(--secondary-text-color); }
  .legend span { display: inline-flex; align-items: center; gap: 5px; }
  .legend i { width: 10px; height: 10px; border-radius: 2px; }
  .controls, .tabs { display: flex; flex-wrap: wrap; gap: 8px; }
  .tabs { padding: 12px 16px 0; }
  .mode { min-height: 44px; padding: 0 12px; border: 1px solid var(--divider-color); border-radius: 10px; text-align: center; }
  .controls .mode { flex: 1 1 auto; }
  .mode.active { background: var(--lk-onbg); color: var(--lk-on); border-color: var(--lk-on); font-weight: 500; }
  .mode:disabled { opacity: 0.5; cursor: default; }
  .mode ha-icon { --mdc-icon-size: 18px; margin-right: 6px; }

  .house { display: flex; flex-direction: column; gap: 16px; padding: 16px; }
  .house-head { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 12px 24px; }
  .outside { display: flex; gap: 20px; padding: 8px 14px; border-radius: 10px; background: var(--lk-coldbg); }
  .outside .small { color: var(--primary-text-color); }
  .roof { display: block; width: 100%; height: clamp(40px, 8cqw, 64px); }
  .walls { margin: 0 4%; border: 6px solid var(--lk-wall); border-top: 0; }
  .ground { height: 4px; background: var(--secondary-text-color); }
  .floor { border-top: 6px solid var(--lk-wall); }
  .floor:first-child { border-top: 0; }
  .floor-head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; padding: 10px 14px; background: var(--lk-soft); }
  .floor-head h2 { flex: 1 1 auto; }
  .floor-head .small { color: var(--primary-text-color); }
  .balance { position: relative; width: 96px; height: 8px; border-radius: 4px; background: var(--lk-wall); }
  .balance b { position: absolute; top: 0; height: 8px; background: var(--lk-cold); }
  .balance i { position: absolute; left: 50%; top: -3px; width: 2px; height: 14px; margin-left: -1px; background: var(--primary-text-color); }
  .cells { display: flex; flex-wrap: wrap; gap: 1px; background: var(--divider-color); }
  .cell { flex: 1 1 230px; min-width: 0; box-sizing: border-box; padding: 14px; display: flex; flex-direction: column; gap: 12px;
    background: var(--lk-card); }
  .cell-head { display: flex; align-items: center; gap: 12px; width: 100%; }
  .values { display: flex; flex-wrap: wrap; gap: 8px 22px; }
  .values > span { display: flex; flex-direction: column; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 12px 16px; margin-top: 6px; }
  .tiles > div { min-width: 0; }
  .tiles .value { white-space: normal; font-size: 16px; }
  .bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .bar .mode { min-width: 60px; }
  .charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 20px 24px; }
  .plot { position: relative; touch-action: pan-y; }
  .plot:focus-visible { outline: 2px solid var(--lk-cold); outline-offset: 2px; }
  .legend i.line { height: 3px; }
  .legend i.dash { height: 0; width: 12px; border-top: 3px dashed; background: none; }
  .cross { position: absolute; top: 5%; bottom: 14%; width: 1px; background: var(--secondary-text-color); pointer-events: none; }
  .tip { position: absolute; top: 0; z-index: 1; padding: 6px 10px; border-radius: 8px; font-size: 12px; white-space: nowrap; pointer-events: none;
    background: var(--lk-card); border: 1px solid var(--divider-color); box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25); }
  .tip div { display: flex; align-items: center; gap: 6px; }
  .tip i { width: 10px; height: 3px; }
  .tip b { font-weight: 500; }
  .table { overflow-x: auto; margin-top: 8px; }
  .table table { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
  .table th, .table td { padding: 6px 8px; text-align: right; white-space: nowrap; border-top: 1px solid var(--divider-color); }
  .table th { font-weight: 500; color: var(--secondary-text-color); border-top: 0; }
  .table th:nth-child(-n+2), .table td:nth-child(-n+2), .table table:not(.twin) :is(th, td):nth-child(3) { text-align: left; }
  .note { margin-top: 8px; }
  .tray { gap: 8px; margin-top: 8px; background: none; }
  .tray .cell { flex: 1 1 140px; padding: 10px 12px; border: 1px dashed var(--secondary-text-color); border-radius: 10px; }
`;

const fill = (text, values) => text.replace(/\{(\w+)\}/g, (_, key) => values[key] ?? "");

// Zustände der Firmware -> Farbe im Verlauf
const HISTORY_COLORS = { normal: "var(--lk-wall)", fog: "var(--lk-cold)", dry: "var(--lk-warm)", defrost: "var(--lk-aqua)", off: "var(--lk-soft)" };
const historyKind = (state) => {
  if (!state || state === "unavailable" || state === "unknown") return undefined;
  if (state === "Abtauen") return "defrost";
  if (state === "Aus" || state === "Lüfterfehler") return "off";
  if (state === "Beschlagschutz") return "fog";
  if (/^(Boost|Entfeuchten|Turbo entfeuchten|Fenster trocknen)/.test(state)) return "dry";
  return "normal";
};
const HISTORY_REFRESH = 10 * 60 * 1000;
// Livewerte (Firmware ab 2.11.0) liest die Karte nur, solange sie sichtbar ist
const LIVE_REFRESH = 10 * 1000;
const LIVE_REFRESH_LIST = 30 * 1000;

/** Gemeinsames Gerüst: Abo der Übersicht, Werte lesen, nur bei Änderung neu zeichnen. */
class LueftungsBase extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._overview = undefined; // undefined = lädt, null = nicht eingerichtet
    this._unsub = null;
    this._renderQueued = false;
    this._live = {}; // MAC -> { at, busy, values }
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    this._config = { ...this.constructor.defaults, ...config };
    this._queueRender();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first || (!this._unsub && this.isConnected)) this._subscribe();
    this._queueRender();
  }

  connectedCallback() {
    if (this._hass && !this._unsub) this._subscribe();
    this._liveTimer ??= setInterval(() => this._pollLive(), 2000);
  }

  disconnectedCallback() {
    clearInterval(this._liveTimer);
    this._liveTimer = undefined;
    this._live = {};
    if (this._unsub) {
      this._unsub.then((unsub) => unsub()).catch(() => {});
      this._unsub = null;
    }
  }

  _nodes() {
    if (!this._overview) return [];
    return [...this._overview.zones.flatMap((z) => z.nodes), ...(this._overview.unassigned || [])];
  }

  /**
   * Knoten je Stockwerk aus Home Assistant (Bereich des Geräts), oben zuerst. Hat kein Knoten ein Stockwerk, je Zone
   * am Bus. ``zones``: Zonen der Knoten in der Gruppe; eine Zone kann über mehrere Stockwerke gehen.
   */
  _groups(t, wanted) {
    const matches = (n) => {
      const zone = this._overview.zones.find((z) => z.key === n.zone);
      return !wanted || [n.floor?.id, n.floor?.name, zone?.key, zone?.name].some((v) => v && wanted.includes(v));
    };
    const all = this._nodes();
    const nodes = all.filter(matches);
    const zonesOf = (list) => this._overview.zones.filter((z) => list.some((n) => n.zone === z.key));
    if (!all.some((n) => n.floor)) {
      const groups = zonesOf(nodes).map((z) => ({ name: zoneName(z, t), nodes: nodes.filter((n) => n.zone === z.key), zones: [z] }));
      return { groups, rest: { name: t.no_zone, nodes: nodes.filter((n) => !n.zone), zones: [] }, byZone: true };
    }
    const floors = new Map(nodes.filter((n) => n.floor).map((n) => [n.floor.id, n.floor]));
    const level = (f) => f.level ?? -Infinity;
    const groups = [...floors.values()]
      .sort((a, b) => (level(a) === level(b) ? a.name.localeCompare(b.name) : level(b) > level(a) ? 1 : -1))
      .map((f) => {
        const list = nodes.filter((n) => n.floor?.id === f.id);
        return { name: f.name, nodes: list, zones: zonesOf(list) };
      });
    const rest = nodes.filter((n) => !n.floor);
    return { groups, rest: { name: t.no_floor, nodes: rest, zones: zonesOf(rest) }, byZone: false };
  }

  _zoneWarnings(group, t) {
    return [...new Set(group.zones.flatMap((z) => z.warnings || []))]
      .map((w) => `<span class="chip warn">${esc(t.warnings[w] || w)}</span>`)
      .join("");
  }

  getCardSize() {
    return 1 + (this._overview ? this._nodes().length : 2);
  }

  _t() {
    const lang = (this._hass?.locale?.language || this._hass?.language || "en").slice(0, 2);
    return TEXT[lang] || TEXT.en;
  }

  _subscribe() {
    if (!this._hass?.connection) return;
    this._unsub = this._hass.connection
      .subscribeMessage(
        (data) => {
          this._overview = data;
          this._queueRender();
        },
        { type: "lueftungsknoten/subscribe" },
      )
      .catch(() => {
        this._overview = null;
        this._unsub = null;
        this._queueRender();
        return () => {};
      });
  }

  _queueRender() {
    if (this._renderQueued) return;
    this._renderQueued = true;
    requestAnimationFrame(() => {
      this._renderQueued = false;
      this._render();
    });
  }

  _state(entityId) {
    return entityId ? this._hass.states[entityId] : undefined;
  }

  _value(entityId) {
    const st = this._state(entityId);
    if (!st || st.state === "unavailable" || st.state === "unknown") return undefined;
    return st.state;
  }

  _num(entityId) {
    const v = parseFloat(this._value(entityId));
    return Number.isFinite(v) ? v : undefined;
  }

  _fmt(entityId, digits = 0, unit) {
    const v = this._num(entityId);
    if (v === undefined) return undefined;
    const st = this._state(entityId);
    const u = unit ?? st?.attributes?.unit_of_measurement ?? "";
    return `${v.toLocaleString(this._hass.locale?.language, { maximumFractionDigits: digits })}${u ? " " + u : ""}`;
  }

  _moreInfo(entityId) {
    if (!entityId) return;
    const ev = new Event("hass-more-info", { bubbles: true, composed: true });
    ev.detail = { entityId };
    this.dispatchEvent(ev);
  }

  _number(value, digits = 0) {
    return value.toLocaleString(this._hass.locale?.language, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  _pct(entityId) {
    return Math.min(100, Math.max(0, this._num(entityId) ?? 0));
  }

  _stateText(node, t) {
    if (!node.available) return t.offline;
    const state = this._value(node.entities?.state);
    return state === undefined ? "–" : t.states[state] || state;
  }

  /** Raumtemperatur und -feuchte: eigener Sensor, sonst Thermostat des Raums (aus Raumeigenschaften). */
  _room(node) {
    const e = node.entities || {};
    let temperature = this._num(e.room_temperature);
    let humidity = this._num(e.room_humidity);
    if (temperature === undefined && humidity === undefined && node.room?.climate_entity) {
      const attrs = this._state(node.room.climate_entity)?.attributes || {};
      if (typeof attrs.current_temperature === "number") temperature = attrs.current_temperature;
      if (typeof attrs.current_humidity === "number") humidity = attrs.current_humidity;
    }
    return { temperature, humidity };
  }

  /** Unterklassen: { nodes, every } – welche Knoten gerade Livewerte brauchen und wie oft (ms). */
  _liveWanted() {
    return { nodes: [], every: LIVE_REFRESH };
  }

  /** Livewerte lesen: nur für Administratoren, nur solange die Karte zu sehen ist. */
  _pollLive() {
    if (!this._hass?.callWS || !this._hass.user?.is_admin || document.visibilityState === "hidden") return;
    if (!this.getClientRects().length) return;
    const { nodes, every } = this._liveWanted();
    for (const node of nodes) {
      if (!node.live || !node.available) continue;
      const entry = (this._live[node.mac] ??= { at: 0 });
      if (entry.busy || Date.now() - entry.at < every) continue;
      entry.busy = true;
      this._hass
        .callWS({ type: "lueftungsknoten/live", mac: node.mac })
        .then((values) => {
          entry.values = values;
        })
        .catch(() => {
          entry.values = undefined; // lieber keine als alte Werte
        })
        .finally(() => {
          entry.busy = false;
          entry.at = Date.now();
          this._queueRender();
        });
    }
  }

  /** Livewert: Entität (Firmware bis 2.10.x), sonst der zuletzt gelesene Wert. */
  _liveValue(node, key) {
    return this._value(node.entities?.[key]) ?? this._live[node.mac]?.values?.[key] ?? undefined;
  }

  _liveNum(node, key) {
    const v = parseFloat(this._liveValue(node, key));
    return Number.isFinite(v) ? v : undefined;
  }

  /** Wärmerückgewinnung eines Lüfters: letzte Phase, sonst Mittel über 10 min. */
  _hrvOf(node, index) {
    return this._liveNum(node, `hrv_${index}`) ?? this._num(node.entities?.[`hrv_${index}_mean`]);
  }

  _hrv(node) {
    const values = [this._hrvOf(node, 1), this._hrvOf(node, 2)].filter((v) => v !== undefined);
    return values.length ? values.reduce((a, b) => a + b, 0) / values.length : undefined;
  }

  _chips(node, t) {
    const e = node.entities || {};
    const chips = [];
    for (const w of node.warnings || []) {
      if (w === "offline") continue; // steht schon als Zustand da
      chips.push(`<span class="chip ${INFO_WARNINGS.has(w) ? "info" : "warn"}">${esc(t.warnings[w] || w)}</span>`);
    }
    const open = (node.room?.windows || []).filter((w) => w.open);
    if (open.length) {
      const tilted = open.every((w) => w.tilted);
      const names = open.map((w) => w.name).filter(Boolean).join(", ");
      chips.push(
        `<span class="chip info" title="${esc(names)}"><ha-icon icon="${tilted ? "mdi:window-open-variant" : "mdi:window-open"}"></ha-icon>${esc(tilted ? t.window_tilted : t.window_open)}${open.length > 1 ? ` (${open.length})` : ""}</span>`,
      );
    }
    if (this._value(e.defrosting) === "on")
      chips.push(`<span class="chip cold"><ha-icon icon="mdi:snowflake-melt"></ha-icon>${esc(t.defrost)}</span>`);
    else if (this._value(e.frost) === "on")
      chips.push(`<span class="chip cold"><ha-icon icon="mdi:snowflake"></ha-icon>${esc(t.frost)}</span>`);
    return chips.length ? `<div class="chips">${chips.join("")}</div>` : "";
  }

  /** Lüfter mit Ring für die Stärke. */
  _fan(pct, size, online = true) {
    const length = 2 * Math.PI * 19;
    const color = online && pct > 0 ? "var(--lk-cold)" : "var(--secondary-text-color)";
    const blades = [0, 90, 180, 270]
      .map((a) => `<path d="M22 21c-4-3-4-9 0-10 4 0 5 5 2 9z" fill="${color}" transform="rotate(${a} 22 22)"></path>`)
      .join("");
    const ring =
      online && pct > 0
        ? `<circle cx="22" cy="22" r="19" fill="none" stroke="${color}" stroke-width="4" stroke-linecap="round" stroke-dasharray="${((length * pct) / 100).toFixed(1)} ${length.toFixed(1)}" transform="rotate(-90 22 22)"></circle>`
        : "";
    return `<svg class="fan" width="${size}" height="${size}" viewBox="0 0 44 44" aria-hidden="true"><circle cx="22" cy="22" r="19" fill="none" stroke="var(--divider-color)" stroke-width="4"></circle>${ring}${blades}</svg>`;
  }

  /** Knoten aus der Kartenkonfiguration, sonst Auswahl oben auf der Karte (data-action="select"). */
  _pick(t) {
    const nodes = this._nodes();
    const wanted = this._config.node;
    if (wanted) {
      const key = String(wanted).toLowerCase();
      const node = nodes.find((n) => [n.short_name, n.name, n.mac].some((v) => String(v ?? "").toLowerCase() === key));
      return { node, tabs: "", message: `<div class="empty">${esc(fill(t.node_missing, { n: wanted }))}</div>` };
    }
    const node = nodes.find((n) => n.mac === this._selected) || nodes.find((n) => n.available) || nodes[0];
    const tabs =
      nodes.length > 1
        ? `<div class="tabs">${nodes.map((n) => `<button type="button" class="mode ${n === node ? "active" : ""}" aria-pressed="${n === node}" data-action="select" data-key="tab-${esc(n.mac)}" data-value="${esc(n.mac)}">${esc(n.short_name || n.name)}</button>`).join("")}</div>`
        : "";
    return { node, tabs, message: `<div class="empty">${esc(t.no_nodes)}</div>` };
  }

  // Unterklassen: _body(t) liefert HTML, _action(name, element) reagiert auf data-action
  _title(t) {
    return this._config.title ?? t.title;
  }

  _render() {
    if (!this._config || !this._hass) return;
    const t = this._t();
    let body;
    if (this._overview === undefined) body = `<div class="empty">…</div>`;
    else if (this._overview === null) body = `<div class="empty">${esc(t.not_loaded)}</div>`;
    else body = this._body(t);
    const html = `<style>${STYLES}</style><ha-card class="${this._hass.themes?.darkMode ? "dark" : ""}">${body}</ha-card>`;
    // Nur neu aufbauen, wenn sich die Anzeige ändert (hass ändert sich bei jedem Zustand im Haus)
    if (html === this._lastHtml) return;
    this._lastHtml = html;
    const focus = this.shadowRoot.activeElement?.dataset?.key;
    this.shadowRoot.innerHTML = html;
    this.shadowRoot.querySelectorAll("[data-action]").forEach((el) => {
      el.addEventListener("click", () => this._action(el.dataset.action, el));
    });
    if (focus) this.shadowRoot.querySelector(`[data-key="${CSS.escape(focus)}"]`)?.focus();
    this._rendered();
  }

  /** Nach jedem Neuaufbau; Unterklassen hängen hier eigene Zuhörer an. */
  _rendered() {}

  _action(name, el) {
    if (name === "info") this._moreInfo(el.dataset.entity);
  }
}

/** Kompakte Liste: eine Zeile je Knoten. */
class LueftungsknotenCard extends LueftungsBase {
  static get defaults() {
    // floors: Stockwerke aus Home Assistant oder Zonen, z. B. ["Obergeschoss"]; ohne Angabe alle
    return { title: undefined, floors: undefined, show_room: true, show_hrv: true, details: false };
  }

  static getConfigForm() {
    return configForm([
      { name: "title", selector: { text: {} } },
      { name: "show_room", selector: { boolean: {} } },
      { name: "details", selector: { boolean: {} } },
    ]);
  }

  _liveWanted() {
    return { nodes: this._config?.details ? this._nodes() : [], every: LIVE_REFRESH_LIST };
  }

  _row(node, t) {
    const e = node.entities || {};
    const online = node.available;
    const pct = this._pct(e.strength);
    const room = this._room(node);
    const values = [];
    if (room.temperature !== undefined) values.push(`${this._number(room.temperature, 1)} °C`);
    if (room.humidity !== undefined) values.push(`${this._number(room.humidity)} %`);
    const details = [];
    if (this._config.details && online) {
      const dirs = [this._liveValue(node, "direction_1"), this._liveValue(node, "direction_2")].filter(Boolean);
      if (dirs.length) details.push(dirs.map((d) => t.direction[d] || d).join(" / "));
      const phase = this._liveNum(node, "last_phase") ?? this._num(e.phase_mean);
      if (phase !== undefined) details.push(`${t.phase} ${this._number(phase)} s`);
      const logic = this._value(e.room_logic);
      if (logic && logic !== "aus" && logic !== this._value(e.state)) details.push(`${t.room_logic}: ${logic}`);
      const hrv = this._hrv(node);
      if (this._config.show_hrv && hrv !== undefined) details.push(`${t.hrv} ${this._number(hrv)} %`);
    }
    return `
      <button type="button" class="row ${online ? "" : "offline"}" data-action="info" data-key="${esc(node.mac)}" data-entity="${esc(e.fan || e.state || "")}">
        ${this._fan(pct, 40, online)}
        <span class="main"><span class="name">${esc(node.short_name || node.name)}</span>
          <span class="sub">${esc(this._stateText(node, t))}</span>
          ${details.length ? `<span class="small">${esc(details.join(" · "))}</span>` : ""}
          ${this._chips(node, t)}</span>
        ${online ? `<span class="right"><span class="value">${this._num(e.strength) === undefined ? "–" : `${this._number(pct)} %`}</span>${this._config.show_room && values.length ? `<span class="small">${esc(values.join(", "))}</span>` : ""}</span>` : ""}
      </button>`;
  }

  _zoneInfo(zone, t, named) {
    const e = zone.entities || {};
    const info = named ? [zoneName(zone, t)] : [];
    const coord = zone.nodes.find((n) => n.mac === zone.coordinator);
    if (coord) info.push(`${t.coordinator} ${coord.short_name || coord.name}`);
    const parts = this._num(e.participants);
    if (parts !== undefined) info.push(`${t.participants} ${parts}`);
    const balance = this._num(e.air_balance);
    if (balance !== undefined) info.push(`${t.balance} ${balance > 0 ? "+" : ""}${Math.round(balance)} %`);
    const strength = this._num(e.floor_strength);
    if (strength !== undefined) info.push(`${t.strength} ${Math.round(strength)} %`);
    return info.join(" · ");
  }

  _body(t) {
    const { groups, rest, byZone } = this._groups(t, this._config.floors);
    const nodes = [...groups.flatMap((g) => g.nodes), ...rest.nodes];
    const title = this._title(t);
    const heads = groups.length > 1 || this._config.details;
    const block = (group) => {
      const warnings = this._zoneWarnings(group, t);
      const info = this._config.details ? group.zones.map((z) => this._zoneInfo(z, t, !byZone)) : [];
      const head =
        heads || warnings
          ? `<div class="list-floor"><span class="name">${esc(group.name)}</span>${info.map((text) => `<span class="small">${esc(text)}</span>`).join("")}${warnings}</div>`
          : "";
      return head + group.nodes.map((n) => this._row(n, t)).join("");
    };
    const rows = [...groups, ...(rest.nodes.length ? [rest] : [])].map(block).join("");
    return `${title ? `<div class="list-head"><h1>${esc(title)}</h1><span class="sub">${esc(fill(t.connected, { a: nodes.filter((n) => n.available).length, n: nodes.length }))}</span></div>` : ""}
      ${rows || `<div class="empty">${esc(t.no_nodes)}</div>`}`;
  }
}

/** Luftweg eines Knotens; auch Detailansicht der Hauskarte. */
class LueftungsAirflowBase extends LueftungsBase {
  _liveWanted() {
    return { nodes: this._shown ? [this._shown] : [], every: LIVE_REFRESH };
  }

  _why(node, t) {
    const e = node.entities || {};
    if (!node.available) return "";
    const state = this._value(e.state);
    if (this._value(e.defrosting) === "on") return t.why.defrost;
    if (this._value(e.fan_fault) === "on") return t.why.fault;
    if (state === "Beschlagschutz" || state === "Fenster trocknen")
      return this._value(e.window_wet) === "on" ? t.why.wet : t.why.fog;
    if (historyKind(state) === "dry") {
      const { humidity } = this._room(node);
      return humidity === undefined ? "" : fill(t.why.humid, { h: this._number(humidity) });
    }
    return "";
  }

  /** Richtung je Lüfter; ohne Livewerte (kein Administrator, ältere Firmware) nur, was der Zustand sicher sagt. */
  _direction(node, index) {
    const e = node.entities || {};
    if (!node.available || !this._pct(e.strength)) return "none";
    const direct = this._liveValue(node, `direction_${index}`);
    if (direct === "Zuluft" || direct === "Abluft") return direct;
    if (direct === "Aus") return "none";
    if (this._value(e.defrosting) === "on") return "Abluft";
    const state = this._value(e.state);
    return state === "Zuluft" || state === "Abluft" ? state : "both";
  }

  _duct(node, index, y, t) {
    const e = node.entities || {};
    const dir = this._direction(node, index);
    // Livewert, sonst die Spanne der letzten 10 min
    const temp = (key) => {
      if (!node.available) return "–";
      const v = this._liveNum(node, `${key}_${index}`);
      if (v !== undefined) return `${this._number(v, 1)}°`;
      const low = this._num(e[`${key}_${index}_min`]);
      const high = this._num(e[`${key}_${index}_max`]);
      if (low === undefined || high === undefined) return "–";
      const [a, b] = [this._number(low), this._number(high)];
      return a === b ? `${a}°` : `${a}…${b}°`;
    };
    const arrow = (x1, x2) => {
      if (dir === "none") return "";
      if (dir === "both")
        return `<g fill="none" stroke="var(--secondary-text-color)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M${x1 + 2} ${y}H${x2 - 2}M${x1 + 9} ${y - 7}L${x1 + 2} ${y}L${x1 + 9} ${y + 7}M${x2 - 9} ${y - 7}L${x2 - 2} ${y}L${x2 - 9} ${y + 7}"></path></g>`;
      const inward = dir === "Zuluft";
      const [a, b, s] = inward ? [x1, x2, 1] : [x2, x1, -1];
      return `<g fill="none" stroke="var(${inward ? "--lk-cold" : "--lk-warm"})" stroke-width="4"><line class="flow" x1="${a}" y1="${y}" x2="${b - 6 * s}" y2="${y}" stroke-dasharray="14 10"></line><path d="M${b - 9 * s} ${y - 8}L${b} ${y}L${b - 9 * s} ${y + 8}" stroke-linecap="round" stroke-linejoin="round"></path></g>`;
    };
    const ribs = Array.from({ length: 13 }, (_, i) => `M${156 + i * 8} ${y - 19}V${y + 19}`).join("");
    const hrv = node.available && this._value(e.defrosting) !== "on" ? this._hrvOf(node, index) : undefined;
    return `<rect x="132" y="${y - 23}" width="144" height="46" fill="var(--lk-card)"></rect>
      <rect x="148" y="${y - 19}" width="112" height="38" rx="3" fill="url(#storage)"></rect>
      <path d="${ribs}" stroke="var(--lk-card)" stroke-width="1.5" opacity=".55"></path>
      ${arrow(66, 126)}${arrow(282, 342)}
      ${hrv === undefined ? "" : `<rect x="178" y="${y - 12}" width="52" height="24" rx="12" fill="var(--lk-card)"></rect><text x="204" y="${y + 5}" text-anchor="middle" font-size="14" font-weight="700">${this._number(hrv)} %</text>`}
      <text x="58" y="${y + 5}" text-anchor="end" font-size="14">${temp("outside")}</text>
      <text x="350" y="${y + 5}" font-size="14">${temp("inside")}</text>
      ${dir === "Zuluft" || dir === "Abluft" ? `<text x="312" y="${y - 14}" text-anchor="middle" font-size="12">${esc(t.direction[dir])}</text>` : ""}`;
  }

  _wall(node, t) {
    const e = node.entities || {};
    const twin = Boolean(e.inside_2 || e.inside_2_min || e.hrv_2 || e.hrv_2_day || e.direction_2);
    const height = twin ? 206 : 136;
    const outside = this._num(this._overview.outdoor?.temperature);
    const room = this._room(node).temperature;
    const big = (v) => (v === undefined ? "–" : `${this._number(v, 1)}°`);
    return `<svg class="wall" viewBox="0 0 408 ${height}" role="img" aria-label="${esc(t.wall_label)}">
      <defs><linearGradient id="storage"><stop offset="0" stop-color="var(--lk-cold)"></stop><stop offset=".5" stop-color="#b9a9a6"></stop><stop offset="1" stop-color="var(--lk-warm)"></stop></linearGradient></defs>
      <rect width="132" height="${height}" fill="var(--lk-coldbg)"></rect><rect x="276" width="132" height="${height}" fill="var(--lk-warmbg)"></rect><rect x="132" width="144" height="${height}" fill="var(--lk-wall)"></rect>
      <text x="14" y="24" font-size="12">${esc(t.outside)}</text><text x="14" y="48" font-size="22" font-weight="500">${big(outside)}</text>
      <text x="394" y="24" text-anchor="end" font-size="12">${esc(t.room)}</text><text x="394" y="48" text-anchor="end" font-size="22" font-weight="500">${big(room)}</text>
      ${this._duct(node, 1, 98, t)}${twin ? this._duct(node, 2, 168, t) : ""}</svg>`;
  }

  _window(node, t) {
    const edge = this._num(node.entities?.window_edge);
    const dew = this._num(node.entities?.dew_point);
    if (!node.available || edge === undefined || dew === undefined) return "";
    const low = Math.min(edge, dew);
    const high = Math.max(edge, dew);
    const from = low - 6;
    const x = (v) => ((v - from) / (high + 6 - from)) * 100;
    const mark = (v, label, left) =>
      `<i style="left:${x(v).toFixed(1)}%"></i><span style="${left ? `right:${(100 - x(v)).toFixed(1)}%` : `left:${x(v).toFixed(1)}%`}">${esc(label)} ${this._number(v, 1)}°</span>`;
    return `<div><div class="name">${esc(fill(edge < dew ? t.below_dew : t.above_dew, { k: this._number(Math.abs(edge - dew), 1) }))}</div>
      <div class="scale"><b></b><b style="left:${x(low).toFixed(1)}%;right:${(100 - x(high)).toFixed(1)}%;background:var(${edge < dew ? "--lk-warm" : "--lk-cold"})"></b>
      ${mark(edge, t.window_edge, edge < dew)}${mark(dew, t.dew_point, edge >= dew)}</div></div>`;
  }

  /** Verlauf laden (Recorder); ohne Aufzeichnung entfällt das Bild. */
  _loadHistory(node) {
    const humidity = node.entities?.room_humidity;
    if (!humidity || !this._hass.callWS) return;
    const now = Date.now();
    if (this._historyKey === node.mac && now - this._historyAt < HISTORY_REFRESH) return;
    if (this._historyKey !== node.mac) this._history = undefined;
    this._historyKey = node.mac;
    this._historyAt = now;
    const hours = Math.min(168, Math.max(1, Number(this._config.hours) || 24));
    const start = now - hours * 3600000;
    const ids = [humidity, node.entities.state].filter(Boolean);
    this._hass
      .callWS({
        type: "history/history_during_period",
        start_time: new Date(start).toISOString(),
        end_time: new Date(now).toISOString(),
        entity_ids: ids,
        minimal_response: true,
        no_attributes: true,
        significant_changes_only: false,
      })
      .then((data) => {
        if (this._historyKey !== node.mac) return;
        this._history = { start, end: now, hours, humidity: data[humidity] || [], states: data[node.entities.state] || [] };
        this._queueRender();
      })
      .catch(() => {
        if (this._historyKey === node.mac) this._history = undefined;
      });
  }

  _chart(node, t) {
    if (this._config.show_history === false) return "";
    this._loadHistory(node);
    const h = this._history;
    if (!h) return "";
    const bins = 96;
    const span = h.end - h.start;
    const sums = Array.from({ length: bins }, () => [0, 0]);
    for (const p of h.humidity) {
      const v = parseFloat(p.s);
      const i = Math.min(bins - 1, Math.max(0, Math.floor(((p.lu * 1000 - h.start) / span) * bins)));
      if (Number.isFinite(v)) {
        sums[i][0] += v;
        sums[i][1] += 1;
      }
    }
    const means = sums.map(([sum, n]) => (n ? sum / n : undefined));
    const known = means.filter((v) => v !== undefined);
    if (known.length < 2) return "";
    const low = Math.min(40, Math.floor(Math.min(...known) / 10) * 10);
    const x = (time) => 28 + ((time - h.start) / span) * 380;
    const y = (v) => 96 - ((v - low) / (100 - low)) * 82;
    const locale = this._hass.locale?.language;
    const zone = this._hass.locale?.time_zone === "server" ? this._hass.config?.time_zone : undefined;
    const clock = (time) => new Date(time).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", timeZone: zone });
    const grid = [low, (low + 100) / 2, 100]
      .map((v) => `<path d="M28 ${y(v)}H408" stroke="var(--divider-color)"></path><text class="axis" x="22" y="${y(v) + 4}" text-anchor="end">${v}</text>`)
      .join("");
    const step = span / bins;
    const points = means.map((v, i) => (v === undefined ? "" : `${x(h.start + (i + 0.5) * step).toFixed(1)},${y(v).toFixed(1)}`)).filter(Boolean);
    const hover = means
      .map((v, i) => (v === undefined ? "" : `<rect x="${x(h.start + i * step).toFixed(1)}" y="14" width="${(380 / bins).toFixed(2)}" height="82" fill="transparent"><title>${esc(clock(h.start + i * step))}: ${this._number(v, 1)} %</title></rect>`))
      .join("");
    const segments = [];
    h.states.forEach((p, i) => {
      const from = Math.max(h.start, p.lu * 1000);
      const to = i + 1 < h.states.length ? h.states[i + 1].lu * 1000 : h.end;
      const kind = historyKind(p.s);
      if (!kind || to <= from) return;
      const last = segments[segments.length - 1];
      // Kurze Aussetzer (Neustart) nicht als Lücke zeigen
      if (last && last.kind === kind && from - last.to < 120000) last.to = to;
      else segments.push({ from, to, kind });
    });
    const strip = segments
      .map((s) => `<rect x="${x(s.from).toFixed(1)}" y="106" width="${Math.max(1.5, x(s.to) - x(s.from) - 0.8).toFixed(1)}" height="14" fill="${HISTORY_COLORS[s.kind]}"><title>${esc(`${clock(s.from)} ${t.until} ${clock(s.to)}: ${t.kinds[s.kind]}`)}</title></rect>`)
      .join("");
    const ticks = [0.125, 0.375, 0.625, 0.875]
      .map((f) => `<text class="axis" x="${28 + f * 380}" y="136" text-anchor="middle">${esc(clock(h.start + f * span))}</text>`)
      .join("");
    const used = Object.keys(HISTORY_COLORS).filter((k) => segments.some((s) => s.kind === k));
    return `<div><div class="name">${esc(fill(t.history, { h: h.hours }))}</div>
      <svg class="chart" viewBox="0 0 408 140" role="img" aria-label="${esc(t.history_label)}">${grid}<polyline fill="none" stroke="var(--primary-text-color)" stroke-width="2" stroke-linejoin="round" points="${points.join(" ")}"></polyline>${hover}${strip}${ticks}</svg>
      <div class="legend">${used.map((k) => `<span><i style="background:${HISTORY_COLORS[k]}"></i>${esc(t.kinds[k])}</span>`).join("")}</div></div>`;
  }

  _controls(node, t) {
    const e = node.entities || {};
    const mode = this._value(e.mode);
    if (this._config.show_controls === false || !node.available || mode === undefined) return "";
    const options = this._state(e.mode)?.attributes?.options || [];
    const modes = Object.keys(t.modes).filter((m) => options.includes(m));
    if (!modes.includes(mode)) modes.splice(1, 0, mode); // z. B. Manuell, Turbo entfeuchten
    const button = (action, value, label, active, disabled = false) =>
      `<button type="button" class="mode ${active ? "active" : ""}" aria-pressed="${active}" ${disabled ? "disabled" : ""} data-action="${action}" data-key="${esc(`${action}-${value}`)}" data-value="${esc(value)}">${esc(label)}</button>`;
    const buttons = modes.map((m) => button("mode", m, t.modes[m] || t.states[m] || m, m === mode));
    const boost = this._value(e.boost);
    // Boost überlagert die Betriebsart; bei „Aus“ bleibt der Lüfter trotzdem aus
    if (boost !== undefined) buttons.splice(1, 0, button("boost", boost === "on" ? "off" : "on", t.boost, boost === "on", mode === "Aus"));
    return `<div class="controls">${buttons.join("")}</div>`;
  }

  _airflow(node, t) {
    const e = node.entities || {};
    const why = this._why(node, t);
    const parts = [this._window(node, t), this._chart(node, t), this._controls(node, t)].filter(Boolean).join("");
    this._shown = node;
    return `<button type="button" class="air-head" data-action="info" data-key="head" data-entity="${esc(e.fan || e.state || "")}">
        ${this._fan(this._pct(e.strength), 52, node.available)}
        <span class="main"><span class="sub">${esc(node.short_name || node.name)}</span><span class="big">${esc(this._stateText(node, t))}</span>${why ? `<span class="sub">${esc(why)}</span>` : ""}${this._chips(node, t)}</span>
        ${node.available && this._num(e.strength) !== undefined ? `<span class="huge">${this._number(this._pct(e.strength))} %</span>` : ""}</button>
      ${this._wall(node, t)}${parts ? `<div class="air-body">${parts}</div>` : ""}`;
  }

  _action(name, el) {
    const e = this._shown?.entities || {};
    if (name === "mode") this._hass.callService("select", "select_option", { entity_id: e.mode, option: el.dataset.value });
    else if (name === "boost") this._hass.callService("switch", el.dataset.value === "on" ? "turn_on" : "turn_off", { entity_id: e.boost });
    else super._action(name, el);
  }
}

class LueftungsknotenAirflowCard extends LueftungsAirflowBase {
  static get defaults() {
    return { node: undefined, show_history: true, show_controls: true, hours: 24 };
  }

  static getConfigForm() {
    return configForm([
      { name: "node", selector: { text: {} } },
      { name: "hours", selector: { number: { min: 1, max: 168, mode: "box" } } },
      { name: "show_history", selector: { boolean: {} } },
      { name: "show_controls", selector: { boolean: {} } },
    ]);
  }

  getCardSize() {
    return 9;
  }

  _body(t) {
    const { node, tabs, message } = this._pick(t);
    if (!node) return message;
    return tabs + this._airflow(node, t);
  }

  _action(name, el) {
    if (name === "select") {
      this._selected = el.dataset.value;
      this._queueRender();
    } else super._action(name, el);
  }
}

/** Haus im Schnitt: Stockwerke aus Home Assistant (sonst Zonen), beliebig viele. */
class LueftungsknotenHouseCard extends LueftungsAirflowBase {
  static get defaults() {
    return { title: undefined, show_history: true, show_controls: true, hours: 24 };
  }

  static getConfigForm() {
    return configForm([
      { name: "title", selector: { text: {} } },
      { name: "hours", selector: { number: { min: 1, max: 168, mode: "box" } } },
      { name: "show_history", selector: { boolean: {} } },
      { name: "show_controls", selector: { boolean: {} } },
    ]);
  }

  getCardSize() {
    return 4 + 3 * ((this._overview && this._groups(TEXT.en).groups.length) || 1);
  }

  _cell(node, t) {
    const e = node.entities || {};
    const values = [];
    if (node.available) {
      const room = this._room(node);
      if (room.temperature !== undefined) values.push([t.room, `${this._number(room.temperature, 1)} °C`]);
      if (room.humidity !== undefined) values.push([t.humidity, `${this._number(room.humidity)} %`]);
      const hrv = this._hrv(node);
      if (hrv !== undefined) values.push([t.heat_back, `${this._number(hrv)} %`]);
      const edge = this._num(e.window_edge);
      if (edge !== undefined) values.push([t.window_edge, `${this._number(edge, 1)} °C`]);
    }
    return `<button type="button" class="cell ${node.available ? "" : "offline"}" data-action="open" data-key="${esc(node.mac)}" data-value="${esc(node.mac)}">
      <span class="cell-head">${this._fan(this._pct(e.strength), 44, node.available)}<span class="main"><span class="name">${esc(node.short_name || node.name)}</span><span class="sub">${esc(this._stateText(node, t))}</span></span>
        ${node.available && this._num(e.strength) !== undefined ? `<span class="value">${this._number(this._pct(e.strength))} %</span>` : ""}</span>
      ${values.length ? `<span class="values">${values.map(([k, v]) => `<span><span class="small">${esc(k)}</span><span class="name">${esc(v)}</span></span>`).join("")}</span>` : ""}
      ${this._chips(node, t)}</button>`;
  }

  _balance(zone, t, named) {
    const balance = this._num(zone.entities?.air_balance);
    if (balance === undefined) return "";
    const rounded = Math.round(balance);
    const text = rounded === 0 ? t.balance_even : fill(rounded > 0 ? t.balance_in : t.balance_out, { p: Math.abs(rounded) });
    const end = 50 + Math.max(-100, Math.min(100, rounded)) / 2;
    return `<span class="small">${esc(named ? `${zoneName(zone, t)}: ${text}` : text)}</span><span class="balance" aria-hidden="true"><b style="left:${Math.min(50, end)}%;width:${Math.abs(end - 50)}%"></b><i></i></span>`;
  }

  _floor(group, t, named) {
    const info = group.zones.map((z) => this._balance(z, t, named)).join("");
    return `<div class="floor"><div class="floor-head"><h2>${esc(group.name)}</h2>${this._zoneWarnings(group, t)}${info}</div><div class="cells">${group.nodes.map((n) => this._cell(n, t)).join("")}</div></div>`;
  }

  _body(t) {
    const nodes = this._nodes();
    const open = nodes.find((n) => n.mac === this._open);
    this._shown = open;
    if (open)
      return `<div class="tabs"><button type="button" class="mode" data-action="close" data-key="close"><ha-icon icon="mdi:arrow-left"></ha-icon>${esc(t.back)}</button></div>${this._airflow(open, t)}`;
    const title = this._title(t);
    const out = this._overview.outdoor || {};
    const temperature = this._num(out.temperature);
    const humidity = this._num(out.humidity);
    const outside = [];
    if (temperature !== undefined) outside.push([t.outside, `${this._number(temperature, 1)} °C`]);
    if (humidity !== undefined) outside.push([t.humidity, `${this._number(humidity)} %`]);
    const { groups, rest, byZone } = this._groups(t);
    // Luftbilanz gilt für die Zone am Bus; bei mehreren Zonen steht dabei, für welche
    const floors = groups.map((g) => this._floor(g, t, !byZone && this._overview.zones.length > 1)).join("");
    return `<div class="house">
      <div class="house-head"><div>${title ? `<h1>${esc(title)}</h1>` : ""}<div class="sub">${esc(fill(t.connected_long, { a: nodes.filter((n) => n.available).length, n: nodes.length }))}</div></div>
        ${outside.length ? `<div class="outside">${outside.map(([k, v]) => `<div><div class="small">${esc(k)}</div><div class="value">${esc(v)}</div></div>`).join("")}</div>` : ""}</div>
      ${floors ? `<div><svg class="roof" viewBox="0 0 800 70" preserveAspectRatio="none" aria-hidden="true"><polygon points="0,70 400,4 800,70" fill="var(--lk-wall)"></polygon></svg><div class="walls">${floors}</div><div class="ground"></div></div>` : ""}
      ${rest.nodes.length ? `<div><h2>${esc(rest.name)}</h2>${this._zoneWarnings(rest, t)}<div class="cells tray">${rest.nodes.map((n) => this._cell(n, t)).join("")}</div></div>` : ""}
      ${nodes.length ? "" : `<div class="empty">${esc(t.no_nodes)}</div>`}</div>`;
  }

  _action(name, el) {
    if (name === "open" || name === "close") {
      const last = this._open;
      this._open = name === "open" ? el.dataset.value : undefined;
      this._render();
      // Tastatur: Fokus folgt der Ansicht
      this.shadowRoot.querySelector(`[data-key="${CSS.escape(this._open ? "close" : last || "")}"]`)?.focus();
    } else super._action(name, el);
  }
}

// Diagnosepuffer: so oft nach neuen Sätzen fragen; alle Teile zusammen sind beim ersten Mal rund 60 kB
const BUFFER_REFRESH = 60 * 1000;
const BUFFER_RETRY = 15 * 1000;
const RANGES = [1, 6, 24];
// Lücke im Verlauf (ms), ab der die Linie unterbrochen wird
const GAPS = { verlauf: 120000, phasen: 900000, funk: 900000 };
const PLOT = { width: 408, height: 150, left: 34, right: 404, top: 8, bottom: 128 };

/** Runde Achsenwerte, die alle Werte einschließen. */
const axisTicks = (min, max) => {
  const raw = Math.max(max - min, 1e-6) / 3;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = Math.max([1, 2, 5, 10].find((f) => f * power >= raw) * power, 1);
  const ticks = [];
  for (let v = Math.floor(min / step) * step; ; v += step) {
    ticks.push(v);
    if (v >= max && ticks.length > 1) return ticks;
  }
};

/** Livewerte und Diagnosepuffer eines Knotens; liest nur für Administratoren und nur, solange sie sichtbar ist. */
class LueftungsknotenDiagnoseCard extends LueftungsBase {
  constructor() {
    super();
    this._buffer = {}; // MAC -> Teil -> { stand, columns, rows: [[ms, …]], at, error }
  }

  static get defaults() {
    return { node: undefined, title: undefined, hours: 6 };
  }

  static getConfigForm() {
    return configForm([
      { name: "node", selector: { text: {} } },
      { name: "title", selector: { text: {} } },
      { name: "hours", selector: { number: { min: 1, max: 24, mode: "box" } } },
    ]);
  }

  getCardSize() {
    return 14;
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    this._buffer = {};
    this._hover = undefined;
  }

  get _hours() {
    return this._range ?? Math.min(24, Math.max(1, Number(this._config.hours) || 6));
  }

  _liveWanted() {
    return { nodes: this._shown ? [this._shown] : [], every: LIVE_REFRESH };
  }

  _pollLive() {
    super._pollLive();
    this._pollBuffer();
  }

  /** Fehlende Sätze holen, ein Teil nach dem anderen (der Knoten hängt am Funk). */
  async _pollBuffer() {
    const node = this._shown;
    if (this._reading || !node?.live || !node.available || !this._hass?.user?.is_admin) return;
    if (document.visibilityState === "hidden" || !this.getClientRects().length) return;
    this._reading = true;
    try {
      const parts = (this._buffer[node.mac] ??= {});
      for (const part of Object.keys(GAPS)) {
        const old = (parts[part] ??= { rows: [], at: 0 });
        if (Date.now() - old.at < (old.error ? BUFFER_RETRY : BUFFER_REFRESH)) continue;
        try {
          const last = old.last ? { stand: old.stand, after: old.last } : {};
          const data = await this._hass.callWS({ type: "lueftungsknoten/history", mac: node.mac, part, ...last });
          const added = data.werte.map(([time, ...values]) => [Date.parse(time), ...values]);
          const rows = (data.vollstaendig ? [] : old.rows).concat(added).filter((r) => r[0] >= Date.now() - 86400000);
          parts[part] = { stand: data.stand, columns: data.spalten, rows, last: data.werte.at(-1)?.[0] ?? (data.vollstaendig ? undefined : old.last), at: Date.now() };
        } catch {
          parts[part] = { ...old, error: true, at: Date.now() };
        }
        this._queueRender();
        if (this._shown?.mac !== node.mac || !this.isConnected) break;
      }
    } finally {
      this._reading = false;
    }
  }

  /** Sätze eines Teils als Reihe [Zeit, Wert]; ``filter`` wählt Sätze aus. */
  _series(node, part, column, filter) {
    const data = this._buffer[node.mac]?.[part];
    const index = data?.columns?.indexOf(column) ?? -1;
    if (index < 0) return [];
    return data.rows.filter((r) => typeof r[index] === "number" && (!filter || filter(r, data.columns))).map((r) => [r[0], r[index]]);
  }

  _clock(time, seconds = false) {
    const zone = this._hass.locale?.time_zone === "server" ? this._hass.config?.time_zone : undefined;
    return new Date(time).toLocaleTimeString(this._hass.locale?.language, { hour: "2-digit", minute: "2-digit", ...(seconds ? { second: "2-digit" } : {}), timeZone: zone });
  }

  /**
   * Ein Diagramm. Liegen mehrere Werte auf einem Punkt der Zeitachse, zeigt es ihr Mittel als Linie und die Spanne
   * als Fläche: Bei 24 Stunden wären die Wechsel der Richtung sonst nur ein Balken aus Strichen.
   */
  _plot(id, title, part, series, t, { unit = "", digits = 0, min, max } = {}) {
    const d = t.diag;
    const span = this._hours * 3600000;
    const end = this._now;
    const start = end - span;
    const bins = Math.min(180, Math.max(60, Math.round(span / 60000)));
    const width = span / bins;
    const drawn = series
      .map((s) => {
        const slots = new Map();
        for (const [time, value] of s.data) {
          if (time < start || time > end) continue;
          const slot = Math.min(bins - 1, Math.floor((time - start) / width));
          const b = slots.get(slot);
          if (b) {
            b.sum += value;
            b.n += 1;
            b.time += time;
            b.low = Math.min(b.low, value);
            b.high = Math.max(b.high, value);
          } else slots.set(slot, { sum: value, n: 1, time, low: value, high: value });
        }
        const points = [...slots.entries()].sort((a, b) => a[0] - b[0]).map(([, b]) => ({ time: b.time / b.n, value: b.sum / b.n, low: b.low, high: b.high }));
        return { ...s, points };
      })
      .filter((s) => s.points.length);
    const head = `<div class="name">${esc(title)}</div>`;
    if (!drawn.length) return `<div>${head}<div class="sub">${esc(this._buffer[this._shown.mac]?.[part]?.at ? d.empty : "…")}</div></div>`;
    const all = drawn.flatMap((s) => s.points.flatMap((p) => [p.low, p.high]));
    const ticks = axisTicks(Math.min(min ?? Infinity, ...all), Math.max(max ?? -Infinity, ...all));
    const [low, high] = [ticks[0], ticks.at(-1)];
    const x = (time) => PLOT.left + ((time - start) / span) * (PLOT.right - PLOT.left);
    const y = (v) => PLOT.bottom - ((v - low) / (high - low)) * (PLOT.bottom - PLOT.top);
    const at = (time, v) => `${x(time).toFixed(1)} ${y(v).toFixed(1)}`;
    const grid = ticks
      .map((v) => `<path d="M${PLOT.left} ${y(v).toFixed(1)}H${PLOT.right}" stroke="var(--divider-color)"></path><text class="axis" x="${PLOT.left - 5}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${this._number(v)}</text>`)
      .join("");
    const times = [0.125, 0.375, 0.625, 0.875]
      .map((f) => `<text class="axis" x="${(PLOT.left + f * (PLOT.right - PLOT.left)).toFixed(1)}" y="145" text-anchor="middle">${esc(this._clock(start + f * span))}</text>`)
      .join("");
    const gap = Math.max(GAPS[part], 2.5 * width);
    let band = false;
    const shapes = drawn.map((s) => {
      const runs = [];
      for (const p of s.points) {
        const run = runs.at(-1);
        if (run && p.time - run.at(-1).time <= gap) run.push(p);
        else runs.push([p]);
      }
      const dash = s.dash ? ` stroke-dasharray="6 4"` : "";
      let area = "";
      let line = "";
      for (const run of runs) {
        if (run.length === 1) line += `<circle cx="${x(run[0].time).toFixed(1)}" cy="${y(run[0].value).toFixed(1)}" r="2.5" fill="${s.color}"></circle>`;
        else line += `<polyline fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"${dash} points="${run.map((p) => at(p.time, p.value)).join(" ")}"></polyline>`;
        if (run.length > 1 && run.some((p) => p.high > p.low)) {
          band = true;
          area += `<polygon fill="${s.color}" opacity=".18" points="${[...run.map((p) => at(p.time, p.high)), ...[...run].reverse().map((p) => at(p.time, p.low))].join(" ")}"></polygon>`;
        }
      }
      return [area, line];
    });
    this._plots[id] = { start, span, series: drawn, unit, digits, gap };
    const keys = series.length > 1 ? drawn.map((s) => `<span><i class="${s.dash ? "dash" : "line"}" style="${s.dash ? "border-color" : "background"}:${s.color}"></i>${esc(s.name)}</span>`) : [];
    if (band) keys.push(`<span>${esc(d.band)}</span>`);
    return `<div>${head}<div class="plot" tabindex="0" role="img" aria-label="${esc(title)}" data-plot="${id}" data-key="plot-${id}">
      <svg class="chart" viewBox="0 0 ${PLOT.width} ${PLOT.height}" aria-hidden="true">${grid}${shapes.map((s) => s[0]).join("")}${shapes.map((s) => s[1]).join("")}${times}</svg></div>
      ${keys.length ? `<div class="legend">${keys.join("")}</div>` : ""}</div>`;
  }

  _tiles(title, items) {
    const shown = items.filter(([, value]) => value !== undefined && value !== null);
    if (!shown.length) return "";
    return `<div><div class="name">${esc(title)}</div><div class="tiles">${shown.map(([k, v]) => `<div><div class="small">${esc(k)}</div><div class="value">${esc(v)}</div></div>`).join("")}</div></div>`;
  }

  _current(node, t, fans) {
    const d = t.diag;
    const unit = (key, suffix, digits = 0) => {
      const v = this._liveNum(node, key);
      return v === undefined ? undefined : `${this._number(v, digits)} ${suffix}`.trim();
    };
    const entity = (key, suffix) => {
      const v = this._num(node.entities?.[key]);
      return v === undefined ? undefined : `${this._number(v)} ${suffix}`.trim();
    };
    const stage = this._liveValue(node, "switch_stage");
    return [
      ...fans.map((i) => {
        const direction = this._liveValue(node, `direction_${i}`);
        return this._tiles(fill(d.fan, { n: i }), [
          [d.direction, d.directions[direction] || direction],
          [d.inside, unit(`inside_${i}`, "°C", 1)],
          [d.outside, unit(`outside_${i}`, "°C", 1)],
          [d.hrv, unit(`hrv_${i}`, "%")],
        ]);
      }),
      this._tiles(d.stage, [
        [d.status, d.stages[stage] || stage],
        [d.need, unit("switch_need", "%")],
        [d.running, unit("phase_duration", "s")],
        [d.last, unit("last_phase", "s")],
        [d.cycle, unit("last_cycle", "s")],
        [d.airflow, unit("airflow", "%")],
      ]),
      this._tiles("Thread", [
        [d.signal, entity("thread_signal", "dBm")],
        [d.quality, entity("thread_link_quality", "")],
        [d.neighbors, unit("thread_neighbors", "")],
        [d.retries, unit("thread_retries", "%", 1)],
        [d.busy, unit("thread_channel_busy", "%", 1)],
      ]),
    ].join("");
  }

  _table(node, t, twin) {
    const d = t.diag;
    const rows = this._buffer[node.mac]?.phasen?.rows || [];
    if (!rows.length) return "";
    const button = `<div class="bar"><button type="button" class="mode" aria-expanded="${Boolean(this._open)}" data-action="table" data-key="table">${esc(this._open ? d.table_hide : d.table_show)}</button></div>`;
    if (!this._open) return `<div>${button}</div>`;
    // Zwei Lüfter laufen gegenläufig: Es genügt, welcher Zuluft fördert (ein Satz ohne WRG kann die Abluft nennen)
    const supplyFan = (fan, direction) => (direction === "Abluft" ? 3 - fan : fan);
    const columns = twin ? [d.columns[0], d.supply_by, ...d.columns.slice(3)] : d.columns;
    const cell = (v, digits, unit) => (typeof v === "number" ? `${this._number(v, digits)} ${unit}` : "–");
    const body = rows
      .slice(-30)
      .reverse()
      .map(([time, length, fan, direction, hrv, supply, outdoor, room]) =>
        [this._clock(time, true), ...(twin ? [fill(d.fan, { n: supplyFan(fan, direction) })] : [fan, d.directions[direction] || direction || "–"]), cell(length, 0, "s"), cell(hrv, 0, "%"), cell(supply, 1, "°C"), cell(outdoor, 1, "°C"), cell(room, 1, "°C")]
          .map((v) => `<td>${esc(v)}</td>`)
          .join(""),
      )
      .map((r) => `<tr>${r}</tr>`)
      .join("");
    return `<div>${button}${twin ? `<div class="sub note">${esc(d.supply_note)}</div>` : ""}<div class="table"><table class="${twin ? "twin" : ""}"><thead><tr>${columns.map((c) => `<th scope="col">${esc(c)}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div></div>`;
  }

  _charts(node, t, fans) {
    const d = t.diag;
    const [cold, warm, aqua] = ["var(--lk-cold)", "var(--lk-warm)", "var(--lk-aqua)"];
    const fanColor = { 1: cold, 2: aqua };
    const perFan = (column) =>
      fans.map((i) => ({ name: fill(d.fan, { n: i }), color: fanColor[i], dash: i === 2, data: this._series(node, "phasen", column, (r, c) => r[c.indexOf("luefter")] === i) }));
    return [
      ...fans.map((i) =>
        this._plot(`temp${i}`, fill(d.temperature, { n: i }), "verlauf", [
          { name: d.inside, color: warm, data: this._series(node, "verlauf", `luefter_${i}_innen`) },
          { name: d.outside, color: cold, data: this._series(node, "verlauf", `luefter_${i}_aussen`) },
        ], t, { unit: "°C", digits: 1 }),
      ),
      this._plot("hrv", d.hrv_chart, "phasen", perFan("wrg"), t, { unit: "%", max: 100 }),
      this._plot("phase", d.phases, "phasen", perFan("dauer"), t, { unit: "s", min: 0 }),
      this._plot("power", d.power, "verlauf", [
        { name: d.strength, color: cold, data: this._series(node, "verlauf", "staerke") },
        { name: d.airflow, color: aqua, dash: true, data: this._series(node, "verlauf", "luftstrom") },
      ], t, { unit: "%", min: 0, max: 100 }),
      this._plot("need", d.need_chart, "verlauf", [{ name: d.need, color: cold, data: this._series(node, "verlauf", "wechselbedarf") }], t, { unit: "%", min: 0, max: 200 }),
      this._plot("signal", d.signal_chart, "funk", [{ name: d.signal, color: cold, data: this._series(node, "funk", "signal") }], t, { unit: "dBm" }),
      this._plot("radio", d.radio_chart, "funk", [
        { name: d.retries, color: cold, data: this._series(node, "funk", "wiederholungen") },
        { name: d.busy, color: aqua, dash: true, data: this._series(node, "funk", "kanal_belegt") },
      ], t, { unit: "%", min: 0 }),
    ].join("");
  }

  _body(t) {
    const d = t.diag;
    this._plots = {};
    this._shown = undefined;
    const { node, tabs, message } = this._pick(t);
    if (!node) return message;
    const title = this._config.title ?? d.title;
    const name = node.short_name || node.name;
    const head = `${tabs}<div class="list-head"><h1>${esc([title, name].filter(Boolean).join(" · "))}</h1><span class="sub">${esc(this._stateText(node, t))}</span></div>`;
    const note = (text) => `${head}<div class="empty">${esc(text)}</div>`;
    if (!this._hass.user?.is_admin) return note(d.admin);
    if (!node.available) return note(d.offline);
    if (!node.live) return note(d.firmware);
    this._shown = node;
    const parts = this._buffer[node.mac] || {};
    // Zeitachse steht zwischen zwei Abrufen still, sonst würde jede Änderung im Haus neu zeichnen
    this._now = Math.max(0, ...Object.values(parts).map((p) => p.at)) || Math.floor(Date.now() / 60000) * 60000;
    const e = node.entities || {};
    const twin = Boolean(e.inside_2 || e.inside_2_min || e.hrv_2 || e.hrv_2_day || this._liveValue(node, "direction_2"));
    const fans = twin ? [1, 2] : [1];
    const loaded = Object.values(parts).some((p) => p.rows.length);
    const failed = Object.values(parts).some((p) => p.error);
    const status = failed ? d.failed : loaded ? d.since : d.loading;
    const ranges = RANGES.includes(this._hours) ? RANGES : [...RANGES, this._hours].sort((a, b) => a - b);
    return `${head}<div class="air-body">${this._current(node, t, fans)}
      <div class="bar" role="group" aria-label="${esc(d.range)}">${ranges.map((h) => `<button type="button" class="mode ${h === this._hours ? "active" : ""}" aria-pressed="${h === this._hours}" data-action="range" data-key="range-${h}" data-value="${h}">${h} h</button>`).join("")}<span class="small" role="status">${esc(status)}</span></div>
      ${loaded ? `<div class="charts">${this._charts(node, t, fans)}</div>${this._table(node, t, twin)}` : ""}</div>`;
  }

  _action(name, el) {
    if (name === "select") {
      this._selected = el.dataset.value;
      this._hover = undefined;
    } else if (name === "range") this._range = Number(el.dataset.value);
    else if (name === "table") this._open = !this._open;
    else return super._action(name, el);
    this._render();
    this._pollLive();
  }

  _rendered() {
    for (const el of this.shadowRoot.querySelectorAll("[data-plot]")) {
      const id = el.dataset.plot;
      const point = (ev) => {
        const box = el.getBoundingClientRect();
        const pos = (((ev.clientX - box.left) / box.width) * PLOT.width - PLOT.left) / (PLOT.right - PLOT.left);
        this._showTip(id, Math.min(1, Math.max(0, pos)));
      };
      el.addEventListener("pointermove", point);
      el.addEventListener("pointerdown", point);
      el.addEventListener("pointerleave", () => this._showTip());
      el.addEventListener("blur", () => this._showTip());
      el.addEventListener("keydown", (ev) => {
        const step = { ArrowLeft: -0.02, ArrowRight: 0.02 }[ev.key];
        if (!step) return;
        ev.preventDefault();
        const from = this._hover?.id === id ? this._hover.pos : 1 - step;
        this._showTip(id, Math.min(1, Math.max(0, from + step)));
      });
    }
    if (this._hover) this._showTip(this._hover.id, this._hover.pos);
  }

  /** Werte an einer Stelle der Zeitachse (0 bis 1) zeigen; ohne Angabe ausblenden. */
  _showTip(id, pos) {
    this.shadowRoot.querySelectorAll(".tip, .cross").forEach((el) => el.remove());
    const plot = id && this._plots[id];
    const host = plot && this.shadowRoot.querySelector(`[data-plot="${id}"]`);
    this._hover = host ? { id, pos } : undefined;
    if (!host) return;
    const time = plot.start + pos * plot.span;
    const nearest = (s) => s.points.reduce((a, b) => (Math.abs(b.time - time) < Math.abs(a.time - time) ? b : a));
    const found = plot.series.map((s) => [s, nearest(s)]).filter(([, p]) => Math.abs(p.time - time) <= plot.gap);
    if (!found.length) return;
    const shown = found.reduce((a, b) => (Math.abs(b[1].time - time) < Math.abs(a[1].time - time) ? b : a))[1].time;
    const left = ((PLOT.left + ((shown - plot.start) / plot.span) * (PLOT.right - PLOT.left)) / PLOT.width) * 100;
    const cross = document.createElement("div");
    cross.className = "cross";
    cross.style.left = `${left}%`;
    const tip = document.createElement("div");
    tip.className = "tip";
    tip.style[left > 50 ? "right" : "left"] = `calc(${left > 50 ? 100 - left : left}% + 8px)`;
    const line = (color, strong, text) => {
      const row = document.createElement("div");
      if (color) row.appendChild(document.createElement("i")).style.background = color;
      if (strong) row.appendChild(document.createElement("b")).textContent = strong;
      row.append(text);
      tip.append(row);
    };
    line(undefined, undefined, this._clock(shown));
    for (const [s, p] of found) {
      const value = `${this._number(p.value, plot.digits)} ${plot.unit}`;
      const range = p.high > p.low ? ` (${this._number(p.low, plot.digits)} … ${this._number(p.high, plot.digits)})` : "";
      line(s.color, value, `${s.name}${range}`);
    }
    host.append(cross, tip);
  }
}

const CARDS = [
  ["lueftungsknoten-card", LueftungsknotenCard, "Lüftungsknoten: Liste", "Kompakt, eine Zeile je Knoten"],
  ["lueftungsknoten-house-card", LueftungsknotenHouseCard, "Lüftungsknoten: Haus", "Haus im Schnitt mit allen Stockwerken"],
  ["lueftungsknoten-airflow-card", LueftungsknotenAirflowCard, "Lüftungsknoten: Luftweg", "Luftweg, Verlauf und Bedienung eines Knotens"],
  ["lueftungsknoten-diagnose-card", LueftungsknotenDiagnoseCard, "Lüftungsknoten: Diagnose", "Livewerte und Verlauf der letzten 24 Stunden, nur für Administratoren"],
];

if (!customElements.get("lueftungsknoten-card")) {
  window.customCards = window.customCards || [];
  for (const [type, element, name, description] of CARDS) {
    customElements.define(type, element);
    window.customCards.push({
      type,
      name,
      description,
      preview: true,
      documentationURL: "https://github.com/themicro1/HA-Lueftungsknoten",
    });
  }
  console.info(`%c LUEFTUNGSKNOTEN-CARD %c ${CARD_VERSION} `, "background:#0288d1;color:#fff", "");
}
