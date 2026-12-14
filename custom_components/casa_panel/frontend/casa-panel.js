/* Casa Panel · panel para usuario e instalador. Sin dependencias ni build.
 * Recibe `hass` de Home Assistant (sin tokens): usa la sesión del usuario.
 * Se autodescubre desde áreas/entidades; el instalador (admin) ajusta lo que haga falta. */

const SUPPORTED = new Set([
  "light", "climate", "water_heater", "cover", "lock", "switch", "fan", "input_boolean",
  "scene", "script", "sensor", "binary_sensor", "media_player",
]);
const CATS = {
  inicio: { label: "Inicio", icon: "🏠" },
  clima: { label: "Clima", icon: "🌡️" },
  luces: { label: "Luces", icon: "💡" },
  persianas: { label: "Persianas", icon: "🪟" },
  accesos: { label: "Accesos", icon: "🔐" },
  energia: { label: "Energía", icon: "⚡" },
  otros: { label: "Otros", icon: "🔌" },
};
const CAT_ORDER = ["clima", "luces", "persianas", "accesos", "energia", "otros"];
const SENSOR_CLIMA = ["temperature", "humidity"];
const SENSOR_ENERGIA = ["power", "energy", "current", "voltage", "apparent_power", "power_factor"];
const BIN_ACCESOS = ["door", "window", "garage_door", "opening", "lock", "smoke", "gas", "moisture", "motion", "occupancy", "tamper", "safety"];
const BIN_LABELS = {
  door: ["Abierta", "Cerrada"], window: ["Abierta", "Cerrada"], garage_door: ["Abierta", "Cerrada"],
  opening: ["Abierto", "Cerrado"], lock: ["Abierta", "Cerrada"], motion: ["Movimiento", "Libre"],
  occupancy: ["Ocupado", "Libre"], smoke: ["¡Humo!", "Sin humo"], gas: ["¡Gas!", "Sin gas"],
  moisture: ["¡Fuga!", "Seco"], tamper: ["¡Manipulado!", "Normal"], safety: ["Inseguro", "Seguro"],
};
const HVAC = {
  off: "Apagado", heat: "Calor", cool: "Frío", auto: "Auto", heat_cool: "Auto",
  dry: "Seco", fan_only: "Ventilar",
};
const ACTION = { heating: "Calentando", cooling: "Enfriando", idle: "En reposo", drying: "Secando", fan: "Ventilando", off: "" };
const DEFAULT_CFG = { title: "Casa", hidden: [], shown: [], names: {}, rooms: {}, energy: { consumo: null, solar: null } };

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 1) => {
  const n = parseFloat(v);
  return Number.isFinite(n) ? n.toLocaleString("es", { maximumFractionDigits: d }) : null;
};

const CSS = `
:host{display:block;height:100%;background:var(--primary-background-color,#fafafa);color:var(--primary-text-color,#212121);
  font-family:var(--paper-font-body1_-_font-family,Roboto,system-ui,sans-serif);--c:var(--primary-color,#03a9f4);--b:var(--divider-color,#e0e0e0);
  --card:var(--card-background-color,#fff);--sec:var(--secondary-text-color,#727272)}
*{box-sizing:border-box}
.root{height:100%;display:flex;flex-direction:column}
header{display:flex;align-items:center;gap:12px;padding:10px 16px;background:var(--card);border-bottom:1px solid var(--b)}
header h1{font-size:20px;margin:0;font-weight:500;flex:0 0 auto}
header .sp{flex:1}
.menu{display:none;border:0;background:none;color:inherit;font-size:22px;cursor:pointer;padding:4px 8px}
:host([narrow]) .menu{display:block}
nav{display:flex;gap:6px;overflow-x:auto;padding:8px 12px;background:var(--card);border-bottom:1px solid var(--b)}
nav button{flex:0 0 auto;display:flex;align-items:center;gap:6px;border:0;background:none;color:var(--sec);font:inherit;
  font-size:14px;padding:8px 14px;border-radius:20px;cursor:pointer;white-space:nowrap}
nav button.on{background:var(--c);color:#fff}
nav button:not(.on):hover{background:var(--b)}
.main{flex:1;overflow:auto;padding:16px}
.wrap{max-width:1100px;margin:0 auto}
h2{font-size:15px;font-weight:500;color:var(--sec);margin:22px 0 10px;text-transform:uppercase;letter-spacing:.5px}
h2:first-child{margin-top:0}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--b);border-radius:14px;padding:14px;position:relative}
.tile{cursor:pointer;text-align:left;font:inherit;color:inherit;display:block;width:100%}
.tile:hover{border-color:var(--c)}
.tile .ico{font-size:26px}.tile .v{font-size:22px;font-weight:500;margin-top:6px}.tile .l{font-size:13px;color:var(--sec)}
.tile .act{margin-top:8px}
.ent .top{display:flex;align-items:center;gap:10px}
.ent .ico{font-size:22px;width:30px;text-align:center}
.ent .nm{flex:1;min-width:0;font-size:15px;line-height:1.25}
.ent .nm small{display:block;color:var(--sec);font-size:12px}
.ent.na{opacity:.5}
.val{font-size:20px;font-weight:500;white-space:nowrap}.val small{font-size:13px;color:var(--sec);font-weight:400}
.sw{width:46px;height:26px;border-radius:13px;border:0;background:var(--b);position:relative;cursor:pointer;flex:0 0 auto;transition:.15s}
.sw::after{content:"";position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 1px 3px #0004;transition:.15s}
.sw.on{background:var(--c)}.sw.on::after{left:23px}
input[type=range]{width:100%;margin:12px 0 2px;accent-color:var(--c)}
.row{display:flex;align-items:center;gap:8px;margin-top:10px}
.row.c{justify-content:center}
.btn{border:1px solid var(--b);background:var(--card);color:inherit;font:inherit;font-size:14px;padding:7px 14px;border-radius:18px;cursor:pointer}
.btn:hover{border-color:var(--c)}.btn.on,.btn.pri{background:var(--c);border-color:var(--c);color:#fff}
.btn.sm{padding:4px 10px;font-size:13px}.btn[disabled]{opacity:.45;cursor:default}
.round{width:38px;height:38px;border-radius:50%;padding:0;font-size:20px;line-height:1}
.set{font-size:26px;font-weight:500;min-width:84px;text-align:center}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.muted{color:var(--sec);font-size:13px}.ok{color:#2e7d32}.warn{color:#e65100}
.room h3{margin:0 0 6px;font-size:17px;font-weight:500}
.room .chipsr{display:flex;flex-wrap:wrap;gap:10px;font-size:13px;color:var(--sec)}
.empty{text-align:center;color:var(--sec);padding:40px 10px}
.back{margin-bottom:12px}
/* instalador */
.inst .bar{position:sticky;top:-16px;z-index:2;background:var(--primary-background-color,#fafafa);padding:10px 0;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.fld{display:flex;flex-direction:column;gap:4px;margin:8px 0;font-size:13px;color:var(--sec)}
.fld input,.fld select,.inst textarea,.tbl input,.tbl select{font:inherit;font-size:14px;padding:7px 9px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:var(--primary-text-color,#212121);min-width:0;width:100%}
.inst textarea{height:110px;font-family:monospace;font-size:12px}
.tbl{display:grid;grid-template-columns:34px minmax(120px,1.2fr) minmax(120px,1.4fr) minmax(110px,1fr);gap:6px 8px;align-items:center;font-size:13px}
.tbl .h{color:var(--sec);font-size:12px;text-transform:uppercase}
.tbl .id{color:var(--sec);font-size:11px;word-break:break-all}
.tbl .nmcell{display:flex;flex-direction:column;gap:2px}
.pill{display:inline-block;font-size:11px;padding:1px 7px;border-radius:9px;background:var(--b);color:var(--sec)}
.toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:#323232;color:#fff;padding:10px 18px;border-radius:8px;font-size:14px;z-index:9}
@media(max-width:700px){.tbl{grid-template-columns:30px 1fr}.tbl .h{display:none}.tbl>*:nth-child(4n+3),.tbl>*:nth-child(4n+4){grid-column:2}}
`;

class CasaPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._cfg = null;
    this._admin = false;
    this._view = "inicio";
    this._room = null;
    this._draft = null;
    this._dirty = false;
    this._q = "";
    this._sig = "";
    this._busy = false;
    this._toast = "";
    this.shadowRoot.addEventListener("click", (e) => this._onClick(e));
    this.shadowRoot.addEventListener("change", (e) => this._onChange(e));
    this.shadowRoot.addEventListener("input", (e) => this._onInput(e));
  }

  /* ---------- ciclo de vida ---------- */
  set hass(h) {
    const first = !this._hass;
    this._hass = h;
    if (first) this._load();
    else this._maybeRender();
  }
  set narrow(v) { this.toggleAttribute("narrow", !!v); }
  set panel(_) {}
  set route(_) {}

  async _load() {
    try {
      const r = await this._hass.callWS({ type: "casa_panel/get_config" });
      this._cfg = { ...DEFAULT_CFG, ...r.config };
      this._admin = !!r.is_admin;
    } catch (e) {
      this._cfg = { ...DEFAULT_CFG };
      this._admin = !!this._hass.user?.is_admin;
      this._error = "No se pudo leer la configuración del panel (¿está cargada la integración?).";
    }
    this._render();
  }

  /* ---------- datos ---------- */
  _area(id) {
    const h = this._hass, reg = h.entities?.[id];
    const forced = this._cfg.rooms[id];
    if (forced) return h.areas?.[forced]?.name || forced;
    let aid = reg?.area_id;
    if (!aid && reg?.device_id) aid = h.devices?.[reg.device_id]?.area_id;
    return aid ? (h.areas?.[aid]?.name || aid) : "";
  }
  _name(id, st) {
    if (this._cfg.names[id]) return this._cfg.names[id];
    const f = st.attributes.friendly_name || id;
    const a = this._area(id);
    return a && f.toLowerCase().startsWith(a.toLowerCase() + " ") && f.length > a.length + 1 ? f.slice(a.length + 1) : f;
  }
  _category(dom, dc) {
    switch (dom) {
      case "light": return "luces";
      case "climate": case "water_heater": return "clima";
      case "cover": return ["garage", "gate", "door"].includes(dc) ? "accesos" : "persianas";
      case "lock": return "accesos";
      case "binary_sensor": return BIN_ACCESOS.includes(dc) ? "accesos" : "otros";
      case "sensor":
        if (SENSOR_CLIMA.includes(dc)) return "clima";
        if (SENSOR_ENERGIA.includes(dc)) return "energia";
        return "otros";
      default: return "otros";
    }
  }
  /** Lista todas las entidades soportadas con su visibilidad calculada. */
  _all() {
    const h = this._hass, c = this._cfg, out = [];
    // Dispositivos que ya tienen termostato: su sensor de temperatura/humedad sería un duplicado.
    const climateDevices = new Set();
    for (const id in h.states) {
      if (id.startsWith("climate.")) { const d = h.entities?.[id]?.device_id; if (d) climateDevices.add(d); }
    }
    for (const id in h.states) {
      const dom = id.slice(0, id.indexOf("."));
      if (!SUPPORTED.has(dom)) continue;
      const st = h.states[id], dc = st.attributes.device_class, reg = h.entities?.[id];
      const cat = this._category(dom, dc);
      const isSensor = dom === "sensor" || dom === "binary_sensor";
      const relevant = !(isSensor && cat === "otros");
      const noData = st.state === "unavailable" || st.state === "unknown";
      const dup = dom === "sensor" && SENSOR_CLIMA.includes(dc) && climateDevices.has(reg?.device_id);
      // Por defecto NO se muestran: ocultas, de diagnóstico/config, sensores sin datos o duplicados.
      // (Luces, termostatos, persianas… sin conexión sí se muestran, como «No disponible».)
      const byDefault = !reg?.hidden && !reg?.entity_category && relevant && !(isSensor && noData) && !dup;
      const visible = c.hidden.includes(id) ? false : c.shown.includes(id) ? true : byDefault;
      out.push({ id, dom, st, cat, byDefault, visible, name: this._name(id, st), area: this._area(id) });
    }
    return out.sort((a, b) => a.name.localeCompare(b.name, "es"));
  }
  _visible() { return this._all().filter((e) => e.visible); }
  _unavailable(e) { return e.st.state === "unavailable" || e.st.state === "unknown"; }

  /* ---------- render ---------- */
  _entitiesForView() {
    const v = this._visible();
    if (this._view === "inicio") return this._room === null ? v : v.filter((e) => (e.area || "Sin asignar") === this._room);
    if (CATS[this._view]) return v.filter((e) => e.cat === this._view);
    return [];
  }
  _signature() {
    if (this._view === "instalador") return null;
    return this._entitiesForView().map((e) => {
      const a = e.st.attributes;
      return `${e.id}|${e.st.state}|${a.brightness}|${a.temperature}|${a.current_temperature}|${a.current_position}|${a.hvac_action}`;
    }).join("~");
  }
  _maybeRender() {
    if (!this._cfg || this._busy) return;
    const s = this._signature();
    if (s === null || s === this._sig) return;
    this._render();
  }
  _render() {
    if (!this._cfg) return;
    const sc = this.shadowRoot.querySelector(".main");
    const top = sc ? sc.scrollTop : 0;
    this._sig = this._signature();
    const all = this._visible();
    const cats = CAT_ORDER.filter((k) => all.some((e) => e.cat === k));
    if (this._view !== "inicio" && this._view !== "instalador" && !cats.includes(this._view)) this._view = "inicio";
    const tabs = ["inicio", ...cats].map((k) =>
      `<button class="${this._view === k ? "on" : ""}" data-act="nav" data-v="${k}">${CATS[k].icon} ${CATS[k].label}</button>`).join("") +
      (this._admin ? `<button class="${this._view === "instalador" ? "on" : ""}" data-act="nav" data-v="instalador">🛠️ Instalador</button>` : "");
    let body;
    if (this._view === "instalador") body = this._renderInstaller();
    else if (this._view === "inicio") body = this._renderHome(all);
    else body = this._renderCategory(all.filter((e) => e.cat === this._view));
    this.shadowRoot.innerHTML = `<style>${CSS}</style><div class="root">
      <header><button class="menu" data-act="menu" aria-label="Menú">☰</button><h1>${esc(this._cfg.title)}</h1><span class="sp"></span>
      <span class="muted">${esc(this._hass.user?.name || "")}</span></header>
      <nav>${tabs}</nav>
      <div class="main"><div class="wrap">${this._error ? `<p class="warn">${esc(this._error)}</p>` : ""}${body}</div></div>
      ${this._toast ? `<div class="toast">${esc(this._toast)}</div>` : ""}</div>`;
    const m = this.shadowRoot.querySelector(".main");
    if (m) m.scrollTop = top;
  }

  /* ---------- inicio ---------- */
  _renderHome(all) {
    if (!all.length) return `<div class="empty">Todavía no hay dispositivos que mostrar.${this._admin ? " Ve a «Instalador» para elegir qué se muestra." : " Pide a tu instalador que lo configure."}</div>`;
    if (this._room !== null) return this._renderRoom(all.filter((e) => (e.area || "Sin asignar") === this._room));
    const by = (k) => all.filter((e) => e.cat === k);
    const tiles = [];
    const luces = by("luces");
    if (luces.length) {
      const on = luces.filter((e) => e.st.state === "on").length;
      tiles.push(this._tile("💡", `${on} / ${luces.length}`, "luces encendidas", "luces",
        `<button class="btn sm" data-act="all" data-d="light" data-s="turn_off" data-ids="${esc(luces.map((e) => e.id).join(","))}">Apagar todas</button>`));
    }
    const clima = by("clima");
    if (clima.length) {
      const temps = clima.map((e) => (e.dom === "sensor" && e.st.attributes.device_class === "temperature" ? parseFloat(e.st.state) : e.dom === "climate" ? parseFloat(e.st.attributes.current_temperature) : NaN)).filter(Number.isFinite);
      tiles.push(this._tile("🌡️", temps.length ? `${num(temps.reduce((a, b) => a + b, 0) / temps.length)}°` : "—", "temperatura media", "clima"));
    }
    const per = by("persianas");
    if (per.length) {
      const ab = per.filter((e) => e.st.state === "open" || e.st.state === "opening").length;
      tiles.push(this._tile("🪟", `${ab} / ${per.length}`, "persianas abiertas", "persianas",
        `<button class="btn sm" data-act="all" data-d="cover" data-s="close_cover" data-ids="${esc(per.map((e) => e.id).join(","))}">Cerrar todas</button>`));
    }
    const acc = by("accesos");
    if (acc.length) {
      const ab = acc.filter((e) => this._isOpen(e)).length;
      tiles.push(this._tile(ab ? "🔓" : "🔐", ab ? `${ab} abierto${ab > 1 ? "s" : ""}` : "Todo cerrado", "accesos", "accesos"));
    }
    if (by("energia").length) {
      const c = this._cfg.energy.consumo && this._hass.states[this._cfg.energy.consumo];
      const p = (c && Number.isFinite(parseFloat(c.state)) ? c : null) ||
        by("energia").find((e) => e.st.attributes.device_class === "power" && Number.isFinite(parseFloat(e.st.state)))?.st;
      tiles.push(this._tile("⚡", p ? this._fmtPower(p) : "—", "consumo actual", "energia"));
    }
    const rooms = {};
    all.forEach((e) => (rooms[e.area || "Sin asignar"] ||= []).push(e));
    const names = Object.keys(rooms).sort((a, b) => (a === "Sin asignar") - (b === "Sin asignar") || a.localeCompare(b, "es"));
    return `<h2>Resumen</h2><div class="tiles">${tiles.join("")}</div>
      <h2>Estancias</h2><div class="grid">${names.map((n) => this._roomCard(n, rooms[n])).join("")}</div>`;
  }
  _tile(icon, value, label, view, extra = "") {
    return `<div class="card tile" data-act="nav" data-v="${view}"><div class="ico">${icon}</div><div class="v">${value}</div><div class="l">${label}</div>${extra ? `<div class="act">${extra}</div>` : ""}</div>`;
  }
  _roomCard(name, ents) {
    const chips = [];
    const l = ents.filter((e) => e.cat === "luces");
    if (l.length) chips.push(`💡 ${l.filter((e) => e.st.state === "on").length}/${l.length}`);
    const t = ents.find((e) => e.cat === "clima" && (e.dom === "climate" ? e.st.attributes.current_temperature != null : e.st.attributes.device_class === "temperature"));
    const tv = t && num(t.dom === "climate" ? t.st.attributes.current_temperature : t.st.state);
    if (tv !== null && tv !== undefined && tv !== false) chips.push(`🌡️ ${tv}°`);
    const p = ents.filter((e) => e.cat === "persianas");
    if (p.length) chips.push(`🪟 ${p.filter((e) => e.st.state === "open").length}/${p.length}`);
    const a = ents.filter((e) => e.cat === "accesos" && this._isOpen(e));
    if (a.length) chips.push(`🔓 ${a.length}`);
    return `<div class="card tile room" data-act="room" data-r="${esc(name)}"><h3>${esc(name)}</h3><div class="chipsr">${chips.join("<span>·</span>") || `<span>${ents.length} dispositivos</span>`}</div></div>`;
  }
  _isOpen(e) {
    const s = e.st.state;
    if (e.dom === "lock") return s === "unlocked" || s === "open";
    if (e.dom === "cover") return s === "open" || s === "opening";
    if (e.dom === "binary_sensor") return s === "on" && ["door", "window", "garage_door", "opening", "lock"].includes(e.st.attributes.device_class);
    return false;
  }
  _renderRoom(ents) {
    return `<button class="btn back" data-act="room" data-r="">← Inicio</button><h2>${esc(this._room)}</h2>
      ${ents.length ? `<div class="grid">${ents.map((e) => this._entity(e)).join("")}</div>` : `<div class="empty">Sin dispositivos.</div>`}`;
  }
  _renderCategory(ents) {
    if (!ents.length) return `<div class="empty">Nada que mostrar aquí.</div>`;
    const rooms = {};
    ents.forEach((e) => (rooms[e.area || "Sin asignar"] ||= []).push(e));
    const names = Object.keys(rooms).sort((a, b) => (a === "Sin asignar") - (b === "Sin asignar") || a.localeCompare(b, "es"));
    return names.map((n) => `<h2>${esc(n)}</h2><div class="grid">${rooms[n].map((e) => this._entity(e)).join("")}</div>`).join("");
  }

  /* ---------- controles por tipo ---------- */
  _fmtPower(st) {
    const n = parseFloat(st.state);
    if (!Number.isFinite(n)) return "—";
    const u = st.attributes.unit_of_measurement || "";
    return u === "W" && Math.abs(n) >= 1000 ? `${num(n / 1000, 2)} kW` : `${num(n, u === "W" ? 0 : 1)} ${u}`;
  }
  _entity(e) {
    const { id, dom, st } = e, a = st.attributes, na = this._unavailable(e);
    const icon = { light: "💡", climate: "🌡️", water_heater: "🚿", cover: "🪟", lock: "🔐", switch: "🔌", fan: "🌀", input_boolean: "🔘", scene: "🎬", script: "▶️", media_player: "🎵", sensor: "📟", binary_sensor: "👁️" }[dom];
    let right = "", body = "";
    const toggle = (on) => `<button class="sw ${on ? "on" : ""}" data-act="toggle" data-id="${esc(id)}" aria-label="Alternar"></button>`;
    if (na) right = `<span class="muted">No disponible</span>`;
    else if (dom === "light") {
      right = toggle(st.state === "on");
      const modes = a.supported_color_modes || [];
      if (st.state === "on" && modes.some((m) => m !== "onoff")) {
        const pct = Math.round(((a.brightness ?? 255) / 255) * 100);
        body = `<input type="range" min="1" max="100" value="${pct}" data-act="bri" data-id="${esc(id)}" aria-label="Brillo">`;
      }
    } else if (dom === "switch" || dom === "fan" || dom === "input_boolean") right = toggle(st.state === "on");
    else if (dom === "scene" || dom === "script") right = `<button class="btn sm pri" data-act="run" data-id="${esc(id)}">Activar</button>`;
    else if (dom === "media_player") right = `<button class="btn sm" data-act="mp" data-id="${esc(id)}">${st.state === "playing" ? "⏸" : "▶"}</button>`;
    else if (dom === "lock") {
      const lk = st.state === "locked";
      right = `<span class="${lk ? "ok" : "warn"}">${lk ? "Cerrada" : st.state === "unlocked" ? "Abierta" : esc(st.state)}</span>`;
      body = `<div class="row"><button class="btn sm" data-act="lock" data-id="${esc(id)}" data-lk="${lk ? 0 : 1}">${lk ? "Abrir" : "Cerrar con llave"}</button></div>`;
    } else if (dom === "cover") {
      const lab = { open: "Abierta", closed: "Cerrada", opening: "Abriendo…", closing: "Cerrando…" }[st.state] || st.state;
      right = `<span class="muted">${lab}${a.current_position != null ? ` · ${a.current_position}%` : ""}</span>`;
      body = `<div class="row c"><button class="btn round" data-act="cover" data-s="open_cover" data-id="${esc(id)}" aria-label="Abrir">▲</button>
        <button class="btn round" data-act="cover" data-s="stop_cover" data-id="${esc(id)}" aria-label="Parar">■</button>
        <button class="btn round" data-act="cover" data-s="close_cover" data-id="${esc(id)}" aria-label="Cerrar">▼</button></div>` +
        (a.current_position != null ? `<input type="range" min="0" max="100" value="${a.current_position}" data-act="pos" data-id="${esc(id)}" aria-label="Posición">` : "");
    } else if (dom === "climate" || dom === "water_heater") {
      const cur = a.current_temperature != null ? `${num(a.current_temperature)}°` : "";
      right = `<span class="val">${cur}</span>`;
      const act = ACTION[a.hvac_action] ?? "";
      if (a.temperature != null) {
        body = `<div class="row c"><button class="btn round" data-act="temp" data-d="-1" data-id="${esc(id)}" aria-label="Bajar">−</button>
          <div class="set">${num(a.temperature)}°</div><button class="btn round" data-act="temp" data-d="1" data-id="${esc(id)}" aria-label="Subir">+</button></div>`;
      }
      if (dom === "climate" && (a.hvac_modes || []).length) {
        body += `<div class="chips">${a.hvac_modes.map((m) => `<button class="btn sm ${st.state === m ? "on" : ""}" data-act="hvac" data-m="${esc(m)}" data-id="${esc(id)}">${HVAC[m] || esc(m)}</button>`).join("")}</div>`;
      }
      if (act) body += `<div class="muted" style="margin-top:8px">${act}</div>`;
    } else if (dom === "sensor") {
      const dc = a.device_class;
      right = `<span class="val">${dc === "power" ? this._fmtPower(st) : `${esc(num(st.state) ?? st.state)} <small>${esc(a.unit_of_measurement || "")}</small>`}</span>`;
    } else if (dom === "binary_sensor") {
      const l = BIN_LABELS[a.device_class] || ["Activo", "Inactivo"];
      right = `<span class="${st.state === "on" && ["smoke", "gas", "moisture", "tamper"].includes(a.device_class) ? "warn" : ""}">${st.state === "on" ? l[0] : l[1]}</span>`;
    }
    return `<div class="card ent ${na ? "na" : ""}"><div class="top"><div class="ico">${icon}</div>
      <div class="nm">${esc(e.name)}${e.area ? `<small>${esc(e.area)}</small>` : ""}</div>${right}</div>${body}</div>`;
  }

  /* ---------- instalador ---------- */
  _renderInstaller() {
    if (!this._draft) { this._draft = JSON.parse(JSON.stringify(this._cfg)); this._dirty = false; }
    const d = this._draft, all = this._allWith(d);
    const q = this._q.toLowerCase();
    const tf = this._tf || "";
    const filt = this._filtered(all);
    // Avisos: solo lo que el usuario vería (o dispositivos reales); los sensores técnicos ocultos sin datos van aparte.
    const na = all.filter((e) => this._unavailable(e) && (e.visible || !(e.dom === "sensor" || e.dom === "binary_sensor")));
    const naHidden = all.filter((e) => this._unavailable(e) && !na.includes(e)).length;
    const power = all.filter((e) => e.dom === "sensor" && ["power"].includes(e.st.attributes.device_class));
    const areas = Object.entries(this._hass.areas || {}).map(([id, a]) => [id, a.name]).sort((a, b) => a[1].localeCompare(b[1], "es"));
    const opt = (list, cur, empty) => `<option value="">${empty}</option>` + list.map(([v, l]) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(l)}</option>`).join("");
    const shown = filt.slice(0, 150);
    const rows = shown.map((e) => `
      <input type="checkbox" data-act="vis" data-id="${esc(e.id)}" ${e.visible ? "checked" : ""} aria-label="Mostrar">
      <div class="nmcell"><input data-act="nm" data-id="${esc(e.id)}" value="${esc(d.names[e.id] || "")}" placeholder="${esc(e.st.attributes.friendly_name || e.id)}"><span class="id">${esc(e.id)}</span></div>
      <select data-act="rm" data-id="${esc(e.id)}">${opt(areas, d.rooms[e.id] || "", e.area && !d.rooms[e.id] ? `Auto (${esc(e.area)})` : "Auto")}</select>
      <div><span class="pill">${CATS[e.cat].label}</span> ${this._unavailable(e) ? `<span class="pill warn">sin datos</span>` : ""}</div>`).join("");
    return `<div class="inst">
      <div class="bar"><button class="btn pri" data-act="save" ${this._dirty ? "" : "disabled"}>Guardar cambios</button>
        <button class="btn" data-act="discard" ${this._dirty ? "" : "disabled"}>Descartar</button>
        <span class="muted">${this._dirty ? "Cambios sin guardar" : "Todo guardado"}</span></div>
      <h2>General</h2>
      <div class="card"><label class="fld">Nombre del panel<input data-act="title" value="${esc(d.title)}" maxlength="60"></label>
        <label class="fld">Sensor de consumo total (W)<select data-act="en" data-k="consumo">${opt(power.map((e) => [e.id, e.name]), d.energy.consumo || "", "Automático")}</select></label>
        <label class="fld">Sensor de producción solar (W)<select data-act="en" data-k="solar">${opt(power.map((e) => [e.id, e.name]), d.energy.solar || "", "Ninguno")}</select></label></div>
      <h2>Estado de la instalación</h2>
      <div class="card"><p style="margin:0">${all.length} entidades detectadas · ${all.filter((e) => e.visible).length} visibles · ${areas.length} estancias definidas en HA.</p>
        ${na.length ? `<p class="warn">${na.length} dispositivo${na.length > 1 ? "s" : ""} sin conexión: ${na.slice(0, 8).map((e) => esc(e.name)).join(", ")}${na.length > 8 ? "…" : ""}</p>` : `<p class="ok">Todos los dispositivos responden.</p>`}
        ${naHidden ? `<p class="muted">${naHidden} sensores técnicos sin datos, ocultos por defecto (filtro «Sin datos» para revisarlos).</p>` : ""}
        ${all.some((e) => e.visible && !e.area) ? `<p class="muted">Hay dispositivos visibles sin estancia: asígnalos abajo o en Ajustes › Áreas de HA.</p>` : ""}</div>
      <h2>Estancias</h2>
      <div class="card">
        <div class="chips" style="margin:0 0 12px">${areas.length ? areas.map(([id, n]) => `<span class="pill" style="font-size:13px;padding:3px 10px">${esc(n)} · ${all.filter((e) => (d.rooms[e.id] || "") === id || (!d.rooms[e.id] && e.area === n)).length}</span>`).join("") : `<span class="muted">Aún no hay estancias.</span>`}</div>
        <div class="row" style="margin:0"><input data-act="newroom" placeholder="Nueva estancia (p. ej. Salón, Cocina…)" maxlength="40" style="flex:1;font:inherit;font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
          <button class="btn pri" data-act="addroom">Crear</button></div>
        <p class="muted" style="margin:10px 0 0">Se crean como áreas de Home Assistant, así que también las verás en sus ajustes. Después asigna dispositivos abajo, uno a uno o en bloque.</p></div>
      <h2>Dispositivos</h2>
      <label class="fld"><input data-act="q" value="${esc(this._q)}" placeholder="Buscar por nombre, entidad o estancia…"></label>
      <div class="row" style="flex-wrap:wrap;margin:0 0 10px">
        <select data-act="tf" style="width:auto;font:inherit;padding:7px 9px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
          ${[["", "Todos"], ["_visible", "Solo visibles"], ["_hidden", "Solo ocultos"], ["_nodata", "Sin datos"], ...CAT_ORDER.map((k) => [k, CATS[k].label])]
            .map(([v, l]) => `<option value="${v}" ${v === tf ? "selected" : ""}>${l}</option>`).join("")}
        </select>
        <span class="muted">${filt.length} en la lista</span><span class="sp"></span>
        <button class="btn sm" data-act="bulk" data-v="0" ${filt.length ? "" : "disabled"}>Ocultar los ${filt.length}</button>
        <button class="btn sm" data-act="bulk" data-v="1" ${filt.length ? "" : "disabled"}>Mostrar los ${filt.length}</button>
        <select data-act="bulkroom" ${filt.length ? "" : "disabled"} style="width:auto;font:inherit;font-size:13px;padding:5px 8px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
          <option value="">Mover los ${filt.length} a…</option>${areas.map(([id, n]) => `<option value="${esc(id)}">${esc(n)}</option>`).join("")}<option value="__none">Quitar estancia asignada</option></select>
      </div>
      <div class="card"><div class="tbl"><div class="h">Ver</div><div class="h">Nombre</div><div class="h">Estancia</div><div class="h">Tipo</div>${rows}</div>
        ${filt.length > shown.length ? `<p class="muted">Mostrando ${shown.length} de ${filt.length}. Afina la búsqueda.</p>` : ""}</div>
      <h2>Copiar configuración a otra instalación</h2>
      <div class="card"><div class="row"><button class="btn" data-act="export">Descargar JSON</button><button class="btn" data-act="import">Aplicar JSON pegado</button></div>
        <textarea data-act="json" placeholder="Pega aquí una configuración exportada…"></textarea>
        <p class="muted">Sirve para dejar una casa igual que otra. Los entity_id que no existan aquí se ignoran.</p></div></div>`;
  }
  _filtered(all) {
    const q = this._q.toLowerCase(), tf = this._tf || "";
    return all.filter((e) =>
      (!q || e.id.includes(q) || e.name.toLowerCase().includes(q) || e.area.toLowerCase().includes(q)) &&
      (!tf || (tf === "_nodata" ? this._unavailable(e) : tf === "_visible" ? e.visible : tf === "_hidden" ? !e.visible : e.cat === tf)));
  }
  async _addRoom(name) {
    name = (name || "").trim();
    if (!name) return this._flash("Escribe el nombre de la estancia");
    const exists = Object.values(this._hass.areas || {}).some((a) => a.name.toLowerCase() === name.toLowerCase());
    if (exists) return this._flash(`Ya existe «${name}»`);
    try {
      await this._hass.callWS({ type: "config/area_registry/create", name });
      this._flash(`Estancia «${name}» creada`);
      // hass.areas se actualiza solo en cuanto HA lo notifica: repinta entonces.
      setTimeout(() => { if (this._view === "instalador") this._render(); }, 700);
    } catch (e) { this._flash("No se pudo crear: " + (e.message || e.code)); }
  }
  _allWith(cfg) {
    const prev = this._cfg; this._cfg = cfg;
    try { return this._all(); } finally { this._cfg = prev; }
  }
  _markDirty() {
    this._dirty = true;
    const s = this.shadowRoot.querySelector('[data-act="save"]'), x = this.shadowRoot.querySelector('[data-act="discard"]');
    if (s) s.disabled = false; if (x) x.disabled = false;
    const m = this.shadowRoot.querySelector(".inst .bar .muted"); if (m) m.textContent = "Cambios sin guardar";
  }
  _setVisible(id, want) { this._setVisibleMany([id], want); }
  _setVisibleMany(ids, want) {
    const d = this._draft, set = new Set(ids);
    const base = new Map(this._allWith({ ...d, hidden: [], shown: [] }).map((x) => [x.id, x.byDefault]));
    d.hidden = d.hidden.filter((x) => !set.has(x)); d.shown = d.shown.filter((x) => !set.has(x));
    for (const id of ids) if (base.has(id) && want !== base.get(id)) (want ? d.shown : d.hidden).push(id);
  }
  async _save() {
    try {
      const r = await this._hass.callWS({ type: "casa_panel/set_config", config: this._draft });
      this._cfg = { ...DEFAULT_CFG, ...r.config }; this._draft = null; this._dirty = false;
      this._flash("Guardado");
    } catch (e) { this._flash("Error al guardar: " + (e.message || e.code)); }
  }
  _flash(msg) {
    this._toast = msg; this._render();
    setTimeout(() => { this._toast = ""; const t = this.shadowRoot.querySelector(".toast"); if (t) t.remove(); }, 2500);
  }
  _export() {
    const blob = new Blob([JSON.stringify(this._draft || this._cfg, null, 2)], { type: "application/json" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "casa-panel-config.json"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  _import() {
    const ta = this.shadowRoot.querySelector('[data-act="json"]');
    try {
      const j = JSON.parse(ta.value), ex = (id) => !!this._hass.states[id];
      const d = this._draft;
      d.title = typeof j.title === "string" ? j.title : d.title;
      d.hidden = (j.hidden || []).filter(ex); d.shown = (j.shown || []).filter(ex);
      d.names = Object.fromEntries(Object.entries(j.names || {}).filter(([k]) => ex(k)));
      d.rooms = Object.fromEntries(Object.entries(j.rooms || {}).filter(([k]) => ex(k)));
      d.energy = { consumo: ex(j.energy?.consumo) ? j.energy.consumo : null, solar: ex(j.energy?.solar) ? j.energy.solar : null };
      this._dirty = true; this._render(); this._flash("Importado: revisa y pulsa Guardar");
    } catch { this._flash("JSON no válido"); }
  }

  /* ---------- eventos ---------- */
  _svc(d, s, data) { return this._hass.callService(d, s, data); }
  _onClick(e) {
    const t = e.target.closest("[data-act]");
    if (!t) return;
    const act = t.dataset.act, id = t.dataset.id, h = this._hass;
    switch (act) {
      case "nav":
        if (t.tagName === "BUTTON" && t.classList.contains("btn")) break;
        this._view = t.dataset.v; this._room = null; if (this._view !== "instalador") this._draft = null; this._render(); break;
      case "room": this._room = t.dataset.r || null; this._view = "inicio"; this._render(); break;
      case "menu": this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })); break;
      case "toggle": this._svc(id.split(".")[0], "toggle", { entity_id: id }); break;
      case "run": this._svc(id.split(".")[0], "turn_on", { entity_id: id }); break;
      case "mp": this._svc("media_player", "media_play_pause", { entity_id: id }); break;
      case "cover": this._svc("cover", t.dataset.s, { entity_id: id }); break;
      case "lock":
        if (t.dataset.lk === "0" && !confirm(`¿Abrir «${h.states[id].attributes.friendly_name || id}»?`)) break;
        this._svc("lock", t.dataset.lk === "0" ? "unlock" : "lock", { entity_id: id }); break;
      case "all": this._svc(t.dataset.d, t.dataset.s, { entity_id: t.dataset.ids.split(",") }); break;
      case "hvac": this._svc("climate", "set_hvac_mode", { entity_id: id, hvac_mode: t.dataset.m }); break;
      case "temp": {
        const a = h.states[id].attributes, dom = id.split(".")[0];
        const step = a.target_temp_step || (h.config?.unit_system?.temperature === "°F" ? 1 : 0.5);
        this._svc(dom, "set_temperature", { entity_id: id, temperature: Math.round((a.temperature + step * +t.dataset.d) * 10) / 10 }); break;
      }
      case "save": this._save(); break;
      case "discard": this._draft = null; this._dirty = false; this._render(); break;
      case "bulk": {
        const ids = this._filtered(this._allWith(this._draft)).map((e) => e.id);
        if (ids.length > 20 && !confirm(`¿${t.dataset.v === "1" ? "Mostrar" : "Ocultar"} ${ids.length} dispositivos?`)) break;
        this._setVisibleMany(ids, t.dataset.v === "1"); this._dirty = true; this._render(); break;
      }
      case "addroom": {
        const i = this.shadowRoot.querySelector('[data-act="newroom"]');
        this._addRoom(i && i.value).then(() => { const j = this.shadowRoot.querySelector('[data-act="newroom"]'); if (j) j.value = ""; });
        break;
      }
      case "export": this._export(); break;
      case "import": this._import(); break;
    }
  }
  _onInput(e) {
    const t = e.target;
    if (t.type === "range") { this._busy = true; return; }
    const d = this._draft;
    switch (t.dataset.act) {
      case "q": this._q = t.value; clearTimeout(this._qt); this._qt = setTimeout(() => { this._render(); const i = this.shadowRoot.querySelector('[data-act="q"]'); if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length); } }, 250); break;
      case "nm": if (t.value.trim()) d.names[t.dataset.id] = t.value.trim(); else delete d.names[t.dataset.id]; this._markDirty(); break;
      case "title": d.title = t.value; this._markDirty(); break;
    }
  }
  _onChange(e) {
    const t = e.target, act = t.dataset.act, id = t.dataset.id;
    if (act === "bri") { this._busy = false; this._svc("light", "turn_on", { entity_id: id, brightness_pct: +t.value }); }
    else if (act === "pos") { this._busy = false; this._svc("cover", "set_cover_position", { entity_id: id, position: +t.value }); }
    else if (act === "tf") { this._tf = t.value; this._render(); }
    else if (act === "bulkroom") {
      if (!t.value) return;
      const ids = this._filtered(this._allWith(this._draft)).map((x) => x.id);
      const label = t.value === "__none" ? "quitar la estancia de" : `mover a «${t.selectedOptions[0].textContent}»`;
      if (!ids.length || (ids.length > 1 && !confirm(`¿${label[0].toUpperCase() + label.slice(1)} ${ids.length} dispositivos?`))) { t.value = ""; return; }
      for (const i of ids) { if (t.value === "__none") delete this._draft.rooms[i]; else this._draft.rooms[i] = t.value; }
      this._dirty = true; this._render();
    }
    else if (act === "vis") { this._setVisible(id, t.checked); this._markDirty(); }
    else if (act === "rm") { if (t.value) this._draft.rooms[id] = t.value; else delete this._draft.rooms[id]; this._markDirty(); }
    else if (act === "en") { this._draft.energy[t.dataset.k] = t.value || null; this._markDirty(); }
  }
}

if (!customElements.get("casa-panel")) customElements.define("casa-panel", CasaPanel);
