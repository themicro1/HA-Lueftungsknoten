/*
 * Lovelace-Karten der Integration Lüftungsknoten (MIT):
 *   lueftungsknoten-card          kompakte Liste, eine Zeile je Knoten
 *   lueftungsknoten-house-card    Haus im Schnitt mit allen Stockwerken, Klick öffnet den Luftweg des Knotens
 *   lueftungsknoten-airflow-card  Luftweg eines Knotens: Wand, Wärmespeicher, Temperaturen, Verlauf, Bedienung
 * Struktur (welcher Knoten, welche Entität) kommt per Websocket "lueftungsknoten/subscribe", die Werte direkt
 * aus hass.states. Keine Abhängigkeiten, kein Build-Schritt.
 */

const CARD_VERSION = "0.7.2";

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
  }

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
    const nodes = this._nodes();
    const wanted = this._config.node;
    if (wanted) {
      const key = String(wanted).toLowerCase();
      const node = nodes.find((n) => [n.short_name, n.name, n.mac].some((v) => String(v ?? "").toLowerCase() === key));
      return node ? this._airflow(node, t) : `<div class="empty">${esc(fill(t.node_missing, { n: wanted }))}</div>`;
    }
    const node = nodes.find((n) => n.mac === this._selected) || nodes.find((n) => n.available) || nodes[0];
    if (!node) return `<div class="empty">${esc(t.no_nodes)}</div>`;
    const tabs =
      nodes.length > 1
        ? `<div class="tabs">${nodes.map((n) => `<button type="button" class="mode ${n === node ? "active" : ""}" aria-pressed="${n === node}" data-action="select" data-key="tab-${esc(n.mac)}" data-value="${esc(n.mac)}">${esc(n.short_name || n.name)}</button>`).join("")}</div>`
        : "";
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

const CARDS = [
  ["lueftungsknoten-card", LueftungsknotenCard, "Lüftungsknoten: Liste", "Kompakt, eine Zeile je Knoten"],
  ["lueftungsknoten-house-card", LueftungsknotenHouseCard, "Lüftungsknoten: Haus", "Haus im Schnitt mit allen Stockwerken"],
  ["lueftungsknoten-airflow-card", LueftungsknotenAirflowCard, "Lüftungsknoten: Luftweg", "Luftweg, Verlauf und Bedienung eines Knotens"],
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
