/*
 * Lovelace-Karte der Integration Lüftungsknoten (MIT).
 * Zeigt die Lüfterknoten je Stockwerk: Zustand, Stärke, Raumlogik, Abtauen, Wärmerückgewinnung, Warnungen.
 * Struktur (welcher Knoten, welche Entität) kommt per Websocket "lueftungsknoten/subscribe", die Werte direkt
 * aus hass.states. Keine Abhängigkeiten, kein Build-Schritt.
 */

const CARD_VERSION = "0.3.0";

const TEXT = {
  de: {
    title: "Lüftung",
    not_loaded: "Integration Lüftungsknoten ist nicht eingerichtet.",
    no_nodes: "Keine Knoten auf diesem Stockwerk.",
    unassigned: "Ohne Stockwerk",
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
    no_nodes: "No nodes on this floor.",
    unassigned: "No floor",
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
    phase: "Phase",
    // Nur Übersetzung bekannter Namen; alle anderen Stockwerke erscheinen, wie der Knoten sie meldet
    floor: { unten: "Lower floor", oben: "Upper floor" },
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

class LueftungsknotenCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._overview = undefined; // undefined = lädt, null = nicht eingerichtet
    this._unsub = null;
    this._renderQueued = false;
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    this._config = {
      title: undefined,
      floors: undefined, // Namen oder Schlüssel, z. B. ["Oben"]; ohne Angabe alle
      show_room: true,
      show_hrv: true,
      ...config,
    };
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
  }

  disconnectedCallback() {
    if (this._unsub) {
      this._unsub.then((unsub) => unsub()).catch(() => {});
      this._unsub = null;
    }
  }

  getCardSize() {
    const nodes = this._overview ? this._overview.floors.reduce((n, f) => n + f.nodes.length, 0) : 2;
    return 1 + nodes;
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

  _nodeRow(node, t) {
    const e = node.entities || {};
    const online = node.available;
    const state = online ? this._value(e.state) ?? "–" : t.offline;
    const strength = this._fmt(e.strength, 0, "%");
    const logic = this._value(e.room_logic);
    const defrost = this._value(e.defrosting) === "on";
    const frost = this._value(e.frost) === "on";
    const hrvValues = [this._num(e.hrv_1), this._num(e.hrv_2)].filter((v) => v !== undefined);
    const hrv = hrvValues.length ? Math.round(hrvValues.reduce((a, b) => a + b, 0) / hrvValues.length) : undefined;
    const dirs = [this._value(e.direction_1), this._value(e.direction_2)].filter(Boolean);
    const phase = this._fmt(e.phase_duration, 0);
    const room = node.room || null;
    let temp = this._fmt(e.room_temperature, 1);
    let hum = this._fmt(e.room_humidity, 0);
    if (!temp && !hum && room && room.climate_entity) {
      // Raumwerte vom Thermostat des Raums (aus Raumeigenschaften)
      const attrs = this._hass?.states?.[room.climate_entity]?.attributes || {};
      const lang = this._hass.locale?.language;
      if (typeof attrs.current_temperature === "number")
        temp = `${attrs.current_temperature.toLocaleString(lang, { maximumFractionDigits: 1 })} °C`;
      if (typeof attrs.current_humidity === "number")
        hum = `${attrs.current_humidity.toLocaleString(lang, { maximumFractionDigits: 0 })} %`;
    }
    const pct = this._num(e.strength) ?? 0;
    const role = node.role;
    const isCoord = role === "Koordinator" || role === "Allein (Notbetrieb)";

    const chips = [];
    for (const w of node.warnings || []) {
      if (w === "offline") continue; // steht schon als Zustand da
      chips.push(
        `<span class="chip ${INFO_WARNINGS.has(w) ? "info" : "warn"}">${esc(t.warnings[w] || w)}</span>`,
      );
    }
    const openWindows = (room?.windows || []).filter((w) => w.open);
    if (openWindows.length) {
      const tilted = openWindows.every((w) => w.tilted);
      const label = tilted ? t.window_tilted : t.window_open;
      const names = openWindows.map((w) => w.name).filter(Boolean).join(", ");
      chips.push(
        `<span class="chip info" title="${esc(names)}"><ha-icon icon="${tilted ? "mdi:window-open-variant" : "mdi:window-open"}"></ha-icon>${esc(label)}${openWindows.length > 1 ? ` (${openWindows.length})` : ""}</span>`,
      );
    }
    if (defrost) chips.push(`<span class="chip cold"><ha-icon icon="mdi:snowflake-melt"></ha-icon>${esc(t.defrost)}</span>`);
    else if (frost) chips.push(`<span class="chip cold"><ha-icon icon="mdi:snowflake"></ha-icon>${esc(t.frost)}</span>`);

    const details = [];
    if (dirs.length) details.push(esc(dirs.join(" / ")));
    if (phase) details.push(`${esc(t.phase)} ${esc(phase)}`);
    if (logic && logic !== "aus" && logic !== state) details.push(`${esc(t.room_logic)}: ${esc(logic)}`);
    if (this._config.show_hrv && hrv !== undefined) details.push(`${esc(t.hrv)} ${hrv} %`);
    if (this._config.show_room && (temp || hum)) details.push([temp, hum].filter(Boolean).map(esc).join(" · "));

    return `
      <div class="node ${online ? "" : "offline"}" data-entity="${esc(e.fan || e.state || "")}">
        <div class="icon ${online && pct > 0 ? "spin" : ""}" style="--speed:${Math.max(0.6, 3 - pct / 40)}s">
          <ha-icon icon="mdi:fan"></ha-icon>
        </div>
        <div class="main">
          <div class="line1">
            <span class="name">${esc(node.short_name || node.name)}</span>
            ${isCoord ? `<ha-icon class="crown" title="${esc(t.coordinator)}" icon="mdi:crown-outline"></ha-icon>` : ""}
            <span class="state">${esc(state)}</span>
          </div>
          <div class="line2">${details.join('<span class="sep">·</span>')}</div>
          ${chips.length ? `<div class="chips">${chips.join("")}</div>` : ""}
        </div>
        <div class="value">${online && strength ? esc(strength) : ""}
          ${online ? `<div class="bar"><div style="width:${Math.min(100, Math.max(0, pct))}%"></div></div>` : ""}
        </div>
      </div>`;
  }

  _floorBlock(floor, t) {
    const e = floor.entities || {};
    const info = [];
    const coord = floor.nodes.find((n) => n.mac === floor.coordinator);
    if (coord) info.push(`${esc(t.coordinator)} ${esc(coord.short_name || coord.name)}`);
    const parts = this._num(e.participants);
    if (parts !== undefined) info.push(`${esc(t.participants)} ${parts}`);
    const bal = this._num(e.air_balance);
    if (bal !== undefined) info.push(`${esc(t.balance)} ${bal > 0 ? "+" : ""}${Math.round(bal)} %`);
    const str = this._num(e.floor_strength);
    if (str !== undefined) info.push(`${esc(t.strength)} ${Math.round(str)} %`);
    const warn = (floor.warnings || []).map((w) => `<span class="chip warn">${esc(t.warnings[w] || w)}</span>`).join("");
    return `
      <div class="floor">
        <div class="floor-head">
          <span class="floor-name">${esc(t.floor?.[floor.key] || floor.name)}</span>
          <span class="floor-info">${info.join('<span class="sep">·</span>')}</span>
          ${warn}
        </div>
        ${floor.nodes.length ? floor.nodes.map((n) => this._nodeRow(n, t)).join("") : `<div class="empty">${esc(t.no_nodes)}</div>`}
      </div>`;
  }

  _render() {
    if (!this._config || !this._hass) return;
    const t = this._t();
    let body;
    if (this._overview === undefined) {
      body = `<div class="empty">…</div>`;
    } else if (this._overview === null) {
      body = `<div class="empty">${esc(t.not_loaded)}</div>`;
    } else {
      const wanted = this._config.floors;
      const floors = this._overview.floors.filter(
        (f) => (!wanted || wanted.includes(f.key) || wanted.includes(f.name)),
      );
      body = floors.map((f) => this._floorBlock(f, t)).join("");
      if (!wanted && this._overview.unassigned?.length) {
        body += this._floorBlock({ key: "", name: t.unassigned, nodes: this._overview.unassigned, warnings: [] }, t);
      }
      if (!body) body = `<div class="empty">${esc(t.no_nodes)}</div>`;
    }
    const title = this._config.title ?? t.title;
    const html = `
      <style>${LueftungsknotenCard.styles}</style>
      <ha-card>
        ${title ? `<h1 class="card-header">${esc(title)}</h1>` : ""}
        <div class="content">${body}</div>
      </ha-card>`;
    // Nur neu aufbauen, wenn sich die Anzeige ändert (hass ändert sich bei jedem Zustand im Haus)
    if (html === this._lastHtml) return;
    this._lastHtml = html;
    this.shadowRoot.innerHTML = html;
    this.shadowRoot.querySelectorAll(".node").forEach((el) => {
      el.addEventListener("click", () => this._moreInfo(el.dataset.entity));
    });
  }

  static get styles() {
    return `
      ha-card { overflow: hidden; }
      .card-header { margin: 0; padding: 16px 16px 4px; font-size: var(--ha-card-header-font-size, 22px); font-weight: 400; }
      .content { padding: 4px 16px 16px; }
      .floor + .floor { margin-top: 14px; }
      .floor-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 10px; padding: 6px 0;
        border-bottom: 1px solid var(--divider-color); }
      .floor-name { font-weight: 500; font-size: 1.05em; }
      .floor-info { color: var(--secondary-text-color); font-size: 0.9em; }
      .sep { margin: 0 6px; color: var(--disabled-text-color); }
      .node { display: flex; align-items: center; gap: 12px; padding: 8px 0; cursor: pointer;
        border-bottom: 1px solid color-mix(in srgb, var(--divider-color) 50%, transparent); }
      .node:last-child { border-bottom: none; }
      .node.offline { opacity: 0.55; }
      .icon { color: var(--state-fan-active-color, var(--state-active-color, var(--primary-color))); flex: none; }
      .offline .icon { color: var(--disabled-text-color); }
      .icon.spin ha-icon { animation: spin var(--speed) linear infinite; }
      @keyframes spin { to { transform: rotate(360deg); } }
      @media (prefers-reduced-motion: reduce) { .icon.spin ha-icon { animation: none; } }
      .main { flex: 1; min-width: 0; }
      .line1 { display: flex; align-items: center; gap: 6px; }
      .name { font-weight: 500; }
      .crown { --mdc-icon-size: 16px; color: var(--secondary-text-color); }
      .state { margin-left: auto; color: var(--primary-text-color); font-size: 0.95em; text-align: right; }
      .line2 { color: var(--secondary-text-color); font-size: 0.85em; margin-top: 2px; }
      .chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
      .chip { display: inline-flex; align-items: center; gap: 3px; font-size: 0.75em; padding: 1px 8px;
        border-radius: 10px; line-height: 1.6; }
      .chip ha-icon { --mdc-icon-size: 14px; }
      .chip.warn { background: color-mix(in srgb, var(--error-color) 18%, transparent); color: var(--error-color); }
      .chip.info { background: color-mix(in srgb, var(--warning-color) 18%, transparent);
        color: var(--primary-text-color); }
      .chip.cold { background: color-mix(in srgb, var(--info-color, #039be5) 18%, transparent);
        color: var(--primary-text-color); }
      .value { flex: none; width: 56px; text-align: right; font-variant-numeric: tabular-nums; }
      .bar { height: 4px; border-radius: 2px; background: var(--divider-color); margin-top: 4px; overflow: hidden; }
      .bar > div { height: 100%; background: var(--state-fan-active-color, var(--primary-color)); }
      .empty { color: var(--secondary-text-color); padding: 12px 0; }
    `;
  }
}

if (!customElements.get("lueftungsknoten-card")) {
  customElements.define("lueftungsknoten-card", LueftungsknotenCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "lueftungsknoten-card",
    name: "Lüftungsknoten",
    description: "Lüfterknoten je Stockwerk: Zustand, Stärke, Raumlogik, Abtauen, WRG, Warnungen",
    documentationURL: "https://github.com/themicro1/HA-Lueftungsknoten",
  });
  console.info(`%c LUEFTUNGSKNOTEN-CARD %c ${CARD_VERSION} `, "background:#0288d1;color:#fff", "");
}
