/* Casa Panel · panel para usuario e instalador. Sin dependencias ni build.
 * Recibe `hass` de Home Assistant (sin tokens): usa la sesión del usuario.
 * Se autodescubre desde áreas/entidades; el instalador (admin) ajusta lo que haga falta. */

const SUPPORTED = new Set([
  "light", "climate", "water_heater", "cover", "lock", "switch", "fan", "input_boolean",
  "scene", "script", "sensor", "binary_sensor", "media_player",
  // Parámetros de máquinas (aerotermia, PLC…): valores numéricos, selectores y botones.
  "number", "input_number", "select", "input_select", "button", "input_button",
]);
const ICONS = {
  home: '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/>',
  temp: '<path d="M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0z"/>',
  bulb: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
  blind: '<rect x="4" y="3" width="16" height="18" rx="1"/><path d="M4 8h16M4 12h16M4 16h16"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  unlock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 7.5-2"/>',
  bolt: '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
  plug: '<path d="M9 2v5M15 2v5"/><path d="M6 7h12v4a6 6 0 0 1-12 0z"/><path d="M12 17v5"/>',
  grid: '<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>',
  flame: '<path d="M12 22c4 0 7-2.8 7-7 0-3-2-5-3.5-7-.5 2-1.5 3-3 3 0-3-1-6-3.5-8C8 6 5 9 5 15c0 4.2 3 7 7 7z"/>',
  drop: '<path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z"/>',
  fan: '<circle cx="12" cy="12" r="1.5"/><path d="M12 10.5C12 6 10 3 8 3s-2 3 2 6.5M13.5 12c4.5 0 7.5-2 7.5-4s-3-2-6.5 2M12 13.5c0 4.5 2 7.5 4 7.5s2-3-2-6.5M10.5 12C6 12 3 14 3 16s3 2 6.5-2"/>',
  music: '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
  play: '<path d="M7 4l13 8-13 8z"/>',
  pause: '<path d="M8 5v14M16 5v14"/>',
  sensor: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  chart: '<path d="M4 4v16h16"/><path d="M8 15l3-4 3 3 5-7"/>',
  zigbee: '<circle cx="12" cy="12" r="2"/><path d="M12 4v4M12 16v4M4 12h4M16 12h4M6.3 6.3l2.8 2.8M14.9 14.9l2.8 2.8M17.7 6.3l-2.8 2.8M9.1 14.9l-2.8 2.8"/>',
  eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  door: '<path d="M6 21V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17"/><path d="M4 21h16"/><circle cx="15" cy="12" r=".8"/>',
  tool: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.4 2.4-2.6-.6-.6-2.6z"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  up: '<path d="M6 15l6-6 6 6"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="1"/>',
  scene: '<path d="M12 3l2.5 6 6.5.5-5 4.3 1.6 6.4L12 16.8 6.4 20.2 8 13.8 3 9.5 9.5 9z"/>',
  power: '<path d="M12 3v9"/><path d="M6.3 7a8 8 0 1 0 11.4 0"/>',
  snow: '<path d="M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  car: '<path d="M5 16V11l2-5h10l2 5v5"/><path d="M3 16h18v3H3z"/>',
  camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
  wifi: '<path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19" r=".8"/>',
};
/** Iconos que puede elegir el instalador para un tipo propio (clave -> nombre visible). */
const PICKABLE = { grid: "General", flame: "Calefacción", snow: "Frío", drop: "Agua", fan: "Ventilación", bulb: "Luz", bolt: "Energía", plug: "Enchufe",
  door: "Acceso", sun: "Exterior", music: "Audio", car: "Vehículo", camera: "Cámara", wifi: "Red", sensor: "Sensor", temp: "Temperatura", blind: "Persiana", lock: "Seguridad" };
/** Solo se pintan fondos servidos por la propia integración (o una vista previa local): nada de URLs arbitrarias. */
const BG_OK = /^(\/casa_panel_bg\/[0-9a-f]{12}\.jpg(\?v=\d{1,12})?|data:image\/jpeg;base64,[A-Za-z0-9+\/=]+)$/;
const safeBg = (u) => (typeof u === "string" && BG_OK.test(u) ? u : null);
/** Modos de un termostato virtual y cómo se llaman. */
const VT_MODES = { heat: "Calefacción", cool: "Refrigeración", fan_only: "Ventilador" };
/** Tipos de instalación: modos que admiten y valores de partida (cold/hot: tolerancia °, cycle: ciclo mínimo s). */
const VT_KINDS = {
  radiator: { label: "Radiadores", modes: ["heat"], f: { cold: 0.3, hot: 0.3, cycle: 180, min: 7, max: 30, theat: 21, tcool: 24 },
    note: "Calefacción. Respuesta rápida: tolerancia pequeña. La salida es el relé, la válvula o el enchufe que enciende el radiador." },
  floor: { label: "Suelo radiante", modes: ["heat", "cool"], f: { cold: 0.5, hot: 0.5, cycle: 600, min: 10, max: 30, theat: 21, tcool: 24 },
    note: "Calefacción y refrigeración. Mucha inercia: tolerancia y ciclo mínimo grandes (10 min) para no abrir y cerrar la válvula a cada rato." },
  fancoil: { label: "Fancoil", modes: ["heat", "cool", "fan_only"], f: { cold: 0.5, hot: 0.5, cycle: 180, min: 16, max: 30, theat: 22, tcool: 24 },
    note: "Calefacción, refrigeración y ventilador. El ventilador tiene su propia salida: acompaña a la válvula en calor y frío, y funciona solo en el modo ventilador. No gestiona velocidades." },
  ac: { label: "Aire acondicionado", modes: ["heat", "cool"], f: { cold: 0.5, hot: 0.5, cycle: 300, min: 16, max: 30, theat: 21, tcool: 24 },
    note: "Calefacción y refrigeración. Ciclo mínimo de 5 min para proteger el compresor. Solo sirve si el aire se enciende con un interruptor, enchufe o relé; no puede mandar a un aparato que ya sea una entidad de clima." },
};
/** Tipos que ofrece el asistente por ahora. Fancoil y aire siguen soportados por el backend: añadirlos aquí los vuelve a mostrar. */
const VT_ENABLED = ["radiator", "floor"];
/* Termostato mixto: varios equipos con una sola temperatura. Los valores de partida son los mismos que usa el servidor (mixed.EQUIPMENT). */
const MX_KINDS = {
  floor: { label: "Suelo radiante", modes: ["heat", "cool"], tol: 0.5, cycle: 600, fan: false, dew: true },
  radiator: { label: "Radiadores", modes: ["heat"], tol: 0.3, cycle: 180, fan: false },
  fancoil: { label: "Fancoil", modes: ["heat", "cool", "fan_only"], tol: 0.5, cycle: 180, fan: true },
};
const MX_MODES = { heat: "Calefacción", cool: "Refrigeración", fan_only: "Solo ventilador" };
const MX_FANS = [
  ["none", "Sin ventilador"], ["relays", "Un relé por velocidad"], ["switch", "Un solo relé (encendido o apagado)"],
  ["select", "Selector (select o input_select)"], ["number", "Número (number o input_number)"], ["fan", "Entidad de ventilador (fan)"],
  ["climate", "Modos de ventilador de otro climate"],
];
const MX_HELP = {
  relays: "Un relé por cada velocidad. Solo se activa uno a la vez: al cambiar de velocidad suelta el anterior antes de activar el nuevo.",
  switch: "Un único relé: gira o no gira. Cualquier velocidad significa encendido.",
  select: "Una entidad selector. Indica qué opción corresponde a cada velocidad (y al apagado).",
  number: "Una entidad numérica (p. ej. un registro Modbus). Indica qué valor corresponde a cada velocidad (y al apagado).",
  fan: "Una entidad fan. Por porcentaje reparte las velocidades por igual; si prefieres, usa sus modos predefinidos.",
  climate: "Usa los modos de ventilador de un climate existente (fan_mode). Indica cuál corresponde a cada velocidad.",
};
const INSTALL_TABS = {
  resumen: { label: "Resumen", desc: "Estado de la instalación y puesta en marcha" },
  estancias: { label: "Estancias", desc: "Crea estancias y ponles un fondo de pantalla" },
  dispositivos: { label: "Dispositivos", desc: "Qué se muestra, con qué nombre, dónde y de qué tipo" },
  tipos: { label: "Tipos", desc: "Crea tus propios paneles y clasifica en ellos los dispositivos" },
  termostatos: { label: "Termostatos", desc: "Todos los termostatos de la casa en una lista, y un asistente para añadir más" },
  zigbee: { label: "Zigbee", desc: "Red Zigbee2MQTT: emparejar, renombrar, asignar estancia y quitar dispositivos" },
  zwave: { label: "Z-Wave", desc: "Red Z-Wave: instalar Z-Wave JS, emparejar, quitar y reparar dispositivos" },
  calefaccion: { label: "Calefacción", desc: "Cerebro de calefacción en modo sombra: calcula y compara con tu sistema, sin tocar nada" },
  avisos: { label: "Avisos", desc: "Notificación al móvil cuando algo falla: fallo de la máquina, dispositivo sin conexión o calefacción que no coincide" },
  servicios: { label: "Servicios", desc: "Instala Mosquitto, Zigbee2MQTT y Tailscale en esta casa" },
  ajustes: { label: "Ajustes", desc: "Nombre del panel y sensores de energía" },
  copia: { label: "Copia", desc: "Copia esta configuración a otra instalación" },
};
const ALERT_DEFAULTS = { on: false, notify: [], kinds: { fault: true, offline: true, disagree: true, active_stop: true }, offline_min: 15, disagree_min: 60, repeat_hours: 12 };
const ALERT_LIMITS = { offline_min: [1, 1440], disagree_min: [5, 1440], repeat_hours: [1, 168] };
const HRANGES = { "1h": ["1H", 3600e3], "6h": ["6H", 6 * 3600e3], "24h": ["24H", 24 * 3600e3], "7d": ["7D", 7 * 86400e3], "30d": ["1 MES", 30 * 86400e3] };
const Z2M = "zigbee2mqtt";
const ico = (k) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[k] || ICONS.grid}</svg>`;
const CATS = {
  inicio: { label: "Inicio", icon: "home" },
  clima: { label: "Clima", icon: "temp" },
  luces: { label: "Luces", icon: "bulb" },
  persianas: { label: "Persianas", icon: "blind" },
  accesos: { label: "Accesos", icon: "lock" },
  energia: { label: "Energía", icon: "bolt" },
  otros: { label: "Otros", icon: "plug" },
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
const DEFAULT_CFG = { title: "Casa", hidden: [], shown: [], names: {}, rooms: {}, energy: { consumo: null, solar: null }, groups: [], types: [], cats: {}, bg: {} };
const isClimate = (e) => e.dom === "climate" || e.dom === "climate_group" || e.dom === "thermo";
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);
const nums = (a) => a.map(Number).filter((n) => Number.isFinite(n));
const live = (s) => s && s.state !== "unavailable" && s.state !== "unknown";

/*OUTPUTS-START*/
/* Salidas de los termostatos: la misma regla que outputs.decide del servidor (calor: enciende por debajo de consigna − margen y
   apaga por encima de consigna + margen; frío al revés; dentro de la banda no toca nada). */
function ouDecide(mode, actual, setpoint, margin) {
  if (![actual, setpoint, margin].every((v) => typeof v === "number" && Number.isFinite(v))) return null;
  const low = setpoint - margin, high = setpoint + margin;
  if (mode === "cool") return actual > high ? "on" : actual < low ? "off" : null;
  return actual < low ? "on" : actual > high ? "off" : null;
}
/*OUTPUTS-END*/
/*MXGUESS-START*/
/* Propone qué opción de un selector (o modo de ventilador) corresponde a cada velocidad. «Apagado» y «Auto» se reconocen por el nombre;
   las demás se reparten en el orden de la lista, y solo si hay exactamente tantas como velocidades: si no, no se adivina. */
function mxGuess(options, n) {
  const norm = (t) => String(t).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
  const map = {}, rest = [];
  for (const o of options) {
    const k = norm(o);
    if (!("off" in map) && /^(off|apag|stop|parad|0$|ninguna|desactiv)/.test(k)) map.off = o;
    else if (!("auto" in map) && /^auto/.test(k)) map.auto = o;
    else rest.push(o);
  }
  if (rest.length === n) rest.forEach((o, i) => { map[String(i + 1)] = o; });
  return map;
}
/*MXGUESS-END*/
/*ROOMGUESS-START*/
/** Palabras de un texto sin acentos, mayúsculas ni plurales sencillos, para comparar nombres. */
function rgWords(text) {
  return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().split(/[^a-z0-9]+/).filter(Boolean).map((w) => (w.length > 3 && w.endsWith("s") ? w.slice(0, -1) : w));
}
/** Estancia que menciona el nombre de un dispositivo («Luz salón» → Salón). rooms = [[id, nombre]]. Da el id, o null si no hay ninguna o hay dudas. */
function guessRoom(text, rooms) {
  const w = rgWords(text); let best = null, bestLen = 0, tie = false;
  for (const [id, name] of rooms) {
    const r = rgWords(name); if (!r.length) continue;
    let hit = false;
    for (let i = 0; i + r.length <= w.length && !hit; i++) hit = r.every((t, j) => w[i + j] === t);
    if (!hit) continue;
    if (r.length > bestLen) { best = id; bestLen = r.length; tie = false; }
    else if (r.length === bestLen && id !== best) tie = true;
  }
  return tie ? null : best;
}
/*ROOMGUESS-END*/

/*ZWAVE-START*/
/* Estados de nodo del servidor Z-Wave JS: 0 sin datos, 1 dormido, 2 despierto, 3 sin respuesta, 4 en línea. */
const ZW_STATUS = { 0: ["Sin datos", "opt"], 1: ["Dormido", "ok"], 2: ["Despierto", "ok"], 3: ["No responde", "todo"], 4: ["En línea", "ok"] };
/* Clases de seguridad: -1 ninguna, 0 S2 sin autenticar, 1 S2 autenticado, 2 S2 control de acceso, 7 S0 heredado. */
const ZW_CLASSES = {
  2: ["S2 control de acceso", "Cerraduras, puertas de garaje y alarmas"],
  1: ["S2 autenticado", "Sensores y actuadores en general"],
  0: ["S2 sin autenticar", "Dispositivos que no piden más"],
  7: ["S0 heredado", "Dispositivos antiguos"],
};
const ZW_STRATEGIES = [[0, "Automática (recomendado)"], [4, "Solo S2"], [3, "Solo S0"], [2, "Sin seguridad"]];
function zwSecurity(n) {
  const c = n.highest_security_class;
  if (c === -1 || (c == null && !n.is_secure)) return "Sin seguridad";
  if (c != null && ZW_CLASSES[c]) return ZW_CLASSES[c][0];
  return "Con seguridad";
}
/* Filas de la tabla de nodos: une el estado de la red con los dispositivos de Home Assistant (identificador zwave_js «homeId-nodo»). */
function zwNodeRows(nodes, devices, homeId) {
  const byNode = {};
  for (const d of devices || []) {
    for (const [dom, val] of d.identifiers || []) {
      const m = dom === "zwave_js" && String(val).startsWith(homeId + "-") ? /^\d+-(\d+)/.exec(String(val)) : null;
      if (m && !byNode[m[1]]) byNode[m[1]] = d;
    }
  }
  return (nodes || []).map((n) => {
    const d = byNode[String(n.node_id)];
    const [label, tone] = ZW_STATUS[n.status] || ZW_STATUS[0];
    const name = n.is_controller_node ? "Controlador" : (d && (d.name_by_user || d.name)) || `Nodo ${n.node_id}`;
    return {
      id: n.node_id, name, controller: !!n.is_controller_node, deviceId: d ? d.id : null, areaId: d ? d.area_id : null,
      model: d ? [d.manufacturer, d.model].filter(Boolean).join(" ") : "", status: label, tone: n.is_controller_node ? "ok" : tone,
      security: zwSecurity(n), ready: !!n.ready, dead: n.status === 3 && !n.is_controller_node,
    };
  }).sort((a, b) => (b.controller - a.controller) || (a.id - b.id));
}
/* Eventos de «añadir dispositivo» (zwave_js/add_node) -> estado de la pantalla. Una sola fuente de verdad, sin efectos. */
function zwInclusion(st, ev) {
  const s = { ...(st || { phase: "starting" }) };
  switch (ev.event) {
    case "inclusion started": s.phase = "listening"; break;
    case "grant security classes": s.phase = "grant"; s.grant = { classes: (ev.requested_grant && ev.requested_grant.securityClasses) || [], client: !!(ev.requested_grant && ev.requested_grant.clientSideAuth) }; break;
    case "validate dsk and enter pin": s.phase = "pin"; s.dsk = ev.dsk || ""; break;
    case "node found": s.phase = "found"; s.nodeId = ev.node && ev.node.node_id; break;
    case "node added": s.phase = "interview"; s.nodeId = ev.node && ev.node.node_id; s.low = !!(ev.node && ev.node.low_security); s.lowReason = (ev.node && ev.node.low_security_reason) || ""; break;
    case "interview stage completed": s.stage = ev.stage; break;
    case "interview progress": s.stage = ev.stage; s.progress = ev.progress; break;
    case "interview completed": s.interviewed = true; break;
    case "interview failed": s.phase = "failed"; s.msg = "El dispositivo se añadió pero no terminó de configurarse. Despiértalo y reinicia su entrevista desde Home Assistant, o quítalo y vuelve a añadirlo."; break;
    case "device registered": s.phase = "done"; s.device = ev.device || null; break;
    case "inclusion failed": s.phase = "failed"; s.msg = "No se pudo añadir el dispositivo. Acércalo al controlador y repite."; break;
    case "inclusion stopped": if (s.phase !== "done" && s.phase !== "interview" && s.phase !== "failed") s.phase = "stopped"; break;
    default: break;
  }
  return s;
}
/* Eventos de «quitar dispositivo» (zwave_js/remove_node o remove_failed_node). */
function zwExclusion(st, ev) {
  const s = { ...(st || { phase: "starting" }) };
  switch (ev.event) {
    case "exclusion started": s.phase = "listening"; break;
    case "node removed": s.phase = "done"; s.nodeId = ev.node && ev.node.node_id; break;
    case "exclusion failed": s.phase = "failed"; s.msg = "No se pudo quitar el dispositivo. Acércalo al controlador y repite."; break;
    case "exclusion stopped": if (s.phase !== "done" && s.phase !== "failed") s.phase = "stopped"; break;
    default: break;
  }
  return s;
}
/*ZWAVE-END*/
/*MPGEN-START*/
/** Vista de máquina generada desde las entidades de un dispositivo de Home Assistant (función pura, sin acceso a la red).
 *  items: [{ id, name, unit, dc, options, state }] → { panel, skipped, total }. Misma estructura que el bloque `panel` de un perfil. */
function buildMachinePanel(items, deviceName) {
  const slug = (t) => String(t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  const oid = (id) => id.slice(id.indexOf(".") + 1), dom = (id) => id.slice(0, id.indexOf("."));
  const HEAD = ["sensor", "binary_sensor", "number", "select", "switch"], usable = items.filter((i) => HEAD.includes(dom(i.id)));
  const skipped = items.length - usable.length;
  // prefijo común de los ids (el nombre del dispositivo): permite reutilizar la vista en otra instalación con otro nombre
  let prefix = "";
  if (usable.length) {
    const toks = usable.map((i) => oid(i.id).split("_"));
    let n = Math.min(...toks.map((t) => t.length - 1));
    const first = toks[0]; let k = 0;
    while (k < n && toks.every((t) => t[k] === first[k])) k++;
    const cand = first.slice(0, k).join("_");
    if (k >= 1 && /^[a-z0-9_]{2,40}$/.test(cand)) prefix = cand;
    else { const dn = slug(deviceName); if (/^[a-z0-9_]{2,40}$/.test(dn) && usable.every((i) => oid(i.id).startsWith(dn + "_"))) prefix = dn; }
  }
  const key = (i) => (prefix ? `${dom(i.id)}.${oid(i.id).slice(prefix.length + 1)}` : i.id);
  const label = (i) => {
    let n = String(i.name || "").trim(); const dn = String(deviceName || "").trim();
    if (dn && n.toLowerCase().startsWith(dn.toLowerCase())) n = n.slice(dn.length).replace(/^[\s:_-]+/, "");
    if (!n) n = (prefix ? oid(i.id).slice(prefix.length + 1) : oid(i.id)).replace(/_/g, " ");
    n = n.charAt(0).toUpperCase() + n.slice(1);
    return n.slice(0, 60);
  };
  const tone = (n) => (/consigna|set\b|objetivo|target|deseada/i.test(n) ? "accent" : /entrada|retorno|return|inlet|twi|succi|baja/i.test(n) ? "blue" : /salida|impulsi|flow\b|outlet|two|descarga|alta/i.test(n) ? "warm" : "neutral");
  const SEC = { estado: ["Estado", 3], temp: ["Temperaturas", 4], elec: ["Electricidad", 3], hid: ["Circuito hidráulico", 3], otras: ["Otras lecturas", 3], bin: ["Salidas y estados", 4], ctl: ["Control", 3], ops: ["Operación", 2] };
  const buckets = Object.fromEntries(Object.keys(SEC).map((k) => [k, []]));
  let header = {};
  for (const i of usable) {
    const d = dom(i.id), e = key(i), lab = label(i), u = i.unit || "", dc = i.dc || "";
    if (d === "sensor") {
      const num = Number.isFinite(parseFloat(i.state));
      const textual = !num && !["unavailable", "unknown", ""].includes(String(i.state ?? "")) || (Array.isArray(i.options) && i.options.length);
      if (textual) { buckets.estado.push({ type: "text", e, label: lab }); if (!header.mode && /modo|mode|operaci/i.test(lab)) header.mode = e; continue; }
      const it = { type: "metric", e, label: lab, tone: tone(lab), dec: /^(W|Wh|VA|rpm|Hz|%|l\/h|L\/h)$/.test(u) ? 0 : 1 };
      if (/^(°C|°F|K)$/.test(u) || dc === "temperature") buckets.temp.push(it);
      else if (/^(W|kW|Wh|kWh|A|V|VA|Hz)$/.test(u) || ["power", "energy", "current", "voltage", "frequency", "power_factor"].includes(dc)) buckets.elec.push({ ...it, tone: it.tone === "neutral" ? "warm" : it.tone });
      else if (/^(bar|kPa|Pa|mbar|psi|l\/h|L\/h|l\/min|L\/min|m³\/h)$/.test(u) || ["pressure", "volume_flow_rate"].includes(dc)) buckets.hid.push({ ...it, tone: it.tone === "neutral" ? "blue" : it.tone });
      else buckets.otras.push(it);
    } else if (d === "binary_sensor") { buckets.bin.push({ type: "pill", e, label: lab }); if (!header.on && /on.?off|marcha|running|estado real|funcionando/i.test(lab)) header.on = e; }
    else if (d === "switch") buckets.ops.push({ type: "switch", e, label: lab });
    else if (d === "number") buckets.ctl.push({ type: "number", e, label: lab });
    else if (d === "select" && Array.isArray(i.options) && i.options.length) buckets.ctl.push({ type: "choice", e, label: lab, options: Object.fromEntries(i.options.slice(0, 12).map((o) => [String(o), String(o)])) });
    else if (d === "select") continue;
  }
  const sections = [];
  let total = 0;
  for (const [k, [title, cols]] of Object.entries(SEC)) {
    const its = buckets[k].slice(0, 60); if (!its.length) continue;
    sections.push({ title, cols, items: its }); total += its.length;
  }
  const nav = String(deviceName || "Equipo").slice(0, 40) || "Equipo";
  return { panel: { nav, title: nav, prefix, header, metrics: [], sections }, skipped, total };
}
/** Color de un elemento según su valor: el primer tramo de `ranges` cuyo «to» alcanza el valor (el último, sin «to», vale para el resto). */
function mpTone(item, state) {
  const n = parseFloat(state), base = item.tone || "neutral";
  if (!Array.isArray(item.ranges) || state === "" || state == null || !Number.isFinite(n)) return base;
  for (const r of item.ranges) if (r.to === undefined || n <= r.to) return r.tone;
  return base;
}
/*MPGEN-END*/

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 1) => {
  const n = parseFloat(v);
  return Number.isFinite(n) ? n.toLocaleString("es", { maximumFractionDigits: d }) : null;
};

const CSS = `
:host{display:block;height:100%;position:relative;overflow:hidden;color-scheme:dark;
  --glass:rgba(18,22,28,.42);--glass-strong:rgba(12,14,18,.78);--b:rgba(255,255,255,.18);
  --text:#f7f8fa;--dim:rgba(247,248,250,.72);--sec:rgba(247,248,250,.48);
  --c:#5eb4ff;--green:#4fd18b;--warm:#e8a05a;--heat:#e8664a;--danger:#e86a6a;
  --r:28px;--rs:14px;--card:var(--glass);
  --font:"Outfit",system-ui,sans-serif;--display:"Instrument Serif",Georgia,serif;
  font-family:var(--font);color:var(--text);background:#1a1c20;-webkit-font-smoothing:antialiased}
*{box-sizing:border-box}
.i{width:1.15em;height:1.15em;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;flex:0 0 auto;vertical-align:-.2em}
.ni .i{width:18px;height:18px}.iconbtn .i{width:20px;height:20px}
.back .i{width:16px;height:16px;margin-right:4px;vertical-align:-.25em}
.tile .ico .i{width:22px;height:22px;color:var(--dim)}
.ent .ico .i{width:18px;height:18px;color:var(--dim)}
.round .i,.btn.sm .i{width:18px;height:18px}
button,input,select,textarea{font-family:inherit}
.bg.photo{background:linear-gradient(rgba(10,12,16,.55),rgba(10,12,16,.9)),var(--bgimg) center/cover no-repeat!important}
.room.has-bg{background:linear-gradient(rgba(10,12,16,.45),rgba(10,12,16,.78)),var(--bgimg) center/cover no-repeat}
.rrow{display:flex;align-items:center;gap:12px;padding:8px 0;border-top:1px solid var(--b)}.rrow:first-child{border-top:0}
.rrow .thumb{width:72px;height:44px;flex:0 0 auto;border-radius:10px;border:1px solid var(--b);background:rgba(255,255,255,.05) center/cover no-repeat}
.rrow .rn{flex:1;min-width:0;font-size:14px}.rrow .rn small{display:block;color:var(--sec);font-size:12px}
label.btn{display:inline-block}
.bg{position:absolute;inset:0;z-index:0;pointer-events:none;background:
  radial-gradient(ellipse 90% 60% at 15% 10%,rgba(94,180,255,.14),transparent 50%),
  radial-gradient(ellipse 70% 50% at 85% 80%,rgba(79,209,139,.10),transparent 45%),
  linear-gradient(165deg,#1a222c 0%,#12151a 45%,#0c0e12 100%)}
.root{position:relative;z-index:1;height:100%;display:flex}
aside{width:236px;flex:0 0 236px;display:flex;flex-direction:column;gap:2px;padding:12px;background:var(--glass-strong);
  border-right:1px solid var(--b);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);overflow:auto;transition:margin-left .2s,transform .2s}
aside.closed{margin-left:-236px}
aside .top{display:flex;justify-content:flex-end;margin-bottom:6px}
.ni{display:flex;align-items:center;gap:10px;width:100%;text-align:left;border:0;background:none;color:var(--dim);font-size:15px;font-weight:500;
  padding:10px 14px;border-radius:var(--rs);cursor:pointer}
.ni:hover{background:rgba(255,255,255,.07);color:var(--text)}
.ni.on{background:var(--text);color:#12151a}
.ni .ic{width:22px;display:grid;place-items:center}
.sec{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--sec);padding:16px 14px 6px}
.main{flex:1;min-width:0;overflow:auto;padding:14px 20px 28px}
.wrap{max-width:1100px;margin:0 auto}
.bar{display:flex;align-items:center;gap:10px;margin-bottom:22px}
.iconbtn{width:42px;height:42px;border-radius:var(--rs);border:1px solid var(--b);background:var(--glass);color:var(--text);font-size:18px;cursor:pointer;
  backdrop-filter:blur(10px);display:grid;place-items:center}
.iconbtn:hover{border-color:var(--c)}
.clock{font-size:15px;color:var(--dim);font-variant-numeric:tabular-nums}
.who{font-size:13px;color:var(--sec)}
.sp{flex:1}
.hero{margin:0 0 22px}
.hero h1{margin:0;font-family:var(--display);font-size:clamp(2.2rem,5.5vw,3.4rem);font-weight:400;letter-spacing:-.03em;line-height:.95;color:var(--text)}
.hero p{margin:.55rem 0 0;font-size:1rem;color:var(--dim)}
.back{display:inline-flex;align-items:center;margin:0 0 10px;padding:.4rem .15rem;border:0;background:none;font-size:.95rem;font-weight:500;color:var(--dim);cursor:pointer}
.back:hover{color:var(--text)}
h2{display:flex;align-items:center;gap:8px;font-size:16px;font-weight:600;color:var(--text);margin:28px 0 12px;letter-spacing:0}
h2:first-child{margin-top:0}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:14px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:14px}
.card{background:var(--glass);border:1px solid var(--b);border-radius:var(--r);padding:18px 20px;position:relative;
  backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);box-shadow:0 12px 40px rgba(0,0,0,.28)}
.tile{cursor:pointer;text-align:left;font:inherit;color:inherit;display:block;width:100%}
.tile:hover{border-color:rgba(94,180,255,.6)}
.tile .ico{line-height:0}
.tile .v{font-size:34px;font-weight:300;color:var(--c);margin-top:8px;line-height:1.05}
.tile .l{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--sec);margin-top:6px}
.tile .act{margin-top:12px}
.room h3{margin:0;font-size:12px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--dim)}
.rl{display:flex;align-items:baseline;gap:8px;margin-top:12px;font-size:12px;color:var(--sec)}
.rl b{font-size:24px;font-weight:300;color:var(--c);margin-right:6px}.rl b.w{color:var(--text)}
.room .chipsr{display:flex;flex-wrap:wrap;gap:10px;margin-top:10px;font-size:13px;color:var(--sec)}
.ent .top{display:flex;align-items:center;gap:10px}
.ent .ico{width:22px;display:grid;place-items:center;line-height:0}
.ent .nm{flex:1;min-width:0;font-size:12px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--dim);line-height:1.3}
.ent .nm small{display:block;font-size:11px;font-weight:400;letter-spacing:.04em;text-transform:none;color:var(--sec);margin-top:2px}
.ent.na{opacity:.5}
.val{font-size:20px;font-weight:300;white-space:nowrap;color:var(--c)}.val small{font-size:13px;color:var(--sec);font-weight:400}
.badge{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--sec)}.badge.heat{color:var(--heat)}
.big{font-weight:200;font-size:68px;line-height:1;color:var(--c);text-align:center;letter-spacing:-.03em;margin:14px 0 4px}
.big .dec{font-size:.5em}.big .deg{font-size:.42em;vertical-align:top;margin-left:2px;position:relative;top:.15em}
.sub{text-align:center;font-size:14px;color:var(--dim);margin-bottom:12px}
.stepper{display:flex;align-items:center;justify-content:space-between;border:1px solid var(--b);border-radius:var(--rs);background:rgba(255,255,255,.03);padding:4px 10px}
.stepper button{background:none;border:0;color:var(--text);font-size:24px;width:44px;height:44px;cursor:pointer;border-radius:10px}
.stepper button:hover{background:rgba(255,255,255,.08)}
.stepper .set{font-size:24px;font-weight:500}.stepper .set small{font-size:14px;color:var(--sec)}
.sel{width:100%;margin-top:10px;font:inherit;font-size:14px;padding:9px 10px;border:1px solid var(--b);border-radius:var(--rs);background:rgba(255,255,255,.04);color:var(--text)}
.cap{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--sec);text-align:center;margin-top:8px}
.sw{width:46px;height:26px;border-radius:13px;border:1px solid var(--b);background:rgba(255,255,255,.08);position:relative;cursor:pointer;flex:0 0 auto;transition:.15s}
.sw::after{content:"";position:absolute;top:3px;left:3px;width:18px;height:18px;border-radius:50%;background:var(--text);box-shadow:0 1px 3px #0006;transition:.15s}
.sw.on{background:var(--c);border-color:var(--c)}.sw.on::after{left:23px;background:#06121f}
input[type=range]{width:100%;margin:14px 0 2px;accent-color:var(--c)}
.row{display:flex;align-items:center;gap:8px;margin-top:12px}.row.c{justify-content:center}
.btn{border:1px solid var(--b);background:rgba(255,255,255,.04);color:var(--text);font-size:14px;padding:8px 16px;border-radius:999px;cursor:pointer}
.btn:hover{border-color:var(--c)}
.btn.on{background:var(--text);border-color:var(--text);color:#12151a}
.btn.pri{background:var(--c);border-color:var(--c);color:#06121f;font-weight:500}
.btn.sm{padding:5px 12px;font-size:13px}.btn[disabled]{opacity:.4;cursor:default}
.round{width:42px;height:42px;border-radius:50%;padding:0;font-size:18px;line-height:1}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}
.muted{color:var(--sec);font-size:13px}.ok{color:var(--green)}.warn{color:var(--warm)}
.empty{text-align:center;color:var(--sec);padding:40px 10px}
.inst .bar{position:sticky;top:-6px;z-index:2;background:var(--glass-strong);border:1px solid var(--b);border-radius:var(--rs);padding:10px 14px;gap:8px;flex-wrap:wrap;backdrop-filter:blur(14px)}
.fld{display:flex;flex-direction:column;gap:4px;margin:8px 0;font-size:12px;letter-spacing:.06em;color:var(--sec)}
.chk{display:flex;align-items:flex-start;gap:8px;margin:8px 0;font-size:14px;letter-spacing:0;color:inherit;cursor:pointer}.chk input{margin-top:3px}.alnum{width:90px}
.fld input,.fld select,.inst textarea,.tbl input,.tbl select{font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:10px;background:rgba(255,255,255,.05);color:var(--text);min-width:0;width:100%}
.inst textarea{height:110px;font-family:ui-monospace,monospace;font-size:12px}
option{background:#1a1c20;color:#f7f8fa}
.tbl{display:grid;grid-template-columns:34px minmax(120px,1.2fr) minmax(120px,1.4fr) minmax(110px,1fr);gap:6px 8px;align-items:center;font-size:13px}
.tbl .h{color:var(--sec);font-size:11px;letter-spacing:.12em;text-transform:uppercase}
.tbl .id{color:var(--sec);font-size:11px;word-break:break-all}
.tbl .nmcell{display:flex;flex-direction:column;gap:2px}
.itabs{display:flex;gap:2px;margin:18px 0 22px;border-bottom:1px solid var(--b);overflow-x:auto;scrollbar-width:none}
.itab{flex:0 0 auto;border:0;background:none;color:var(--dim);font-size:14px;font-weight:500;padding:11px 16px;cursor:pointer;border-bottom:2px solid transparent;margin-bottom:-1px;white-space:nowrap}
.itab:hover{color:var(--text)}.itab.on{color:var(--text);border-bottom-color:var(--c)}
.itab small{display:inline-block;min-width:18px;padding:1px 6px;margin-left:4px;border-radius:9px;background:rgba(255,255,255,.1);color:var(--dim);font-size:11px;text-align:center}
.itab small.w{background:rgba(232,160,90,.25);color:var(--warm)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px}
.stats .n{font-size:38px;font-weight:300;color:var(--c);line-height:1}.stats .n.warn{color:var(--warm)}
.stats .l{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--sec);margin-top:8px}
.dot{width:10px;height:10px;border-radius:50%;flex:0 0 auto;background:var(--warm)}.dot.ok{background:var(--green)}.dot.opt{background:rgba(255,255,255,.25)}
.inst h2:first-of-type{margin-top:0}
.hback{position:absolute;inset:0;z-index:30;overflow:auto;background:rgba(6,8,11,.72);backdrop-filter:blur(6px);padding:18px 14px}
.mgsec{padding:12px 0;border-top:1px solid var(--b)}.mgit{display:flex;align-items:center;gap:6px;margin:4px 0}.mgit input{flex:1;min-width:0}.mgit input.mgrange{flex:0 0 120px}.mgtype{font-size:11px;width:54px}
.mhead{display:flex;align-items:center;gap:14px;padding:16px 20px;border:1px solid var(--b);border-radius:var(--r);background:var(--glass)}
.mdot{width:14px;height:14px;border-radius:50%;background:#555;flex:none}.mdot.on{background:#4fd18b;box-shadow:0 0 12px #4fd18b99}
.mtitle{font-size:18px;font-weight:500}.mchip{padding:4px 12px;border:1px solid var(--b);border-radius:8px;background:rgba(255,255,255,.05);font-size:13px}
.mgrid{display:grid;gap:10px;grid-template-columns:repeat(var(--c,3),minmax(0,1fr))}
.mpair{display:grid;gap:18px;grid-template-columns:1fr 1fr}
.mtile{padding:14px 18px;border:1px solid var(--b);border-radius:var(--r);background:var(--glass);cursor:pointer}.mtile:hover{background:rgba(255,255,255,.07)}
.mlab{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--sec)}
.mval{font-size:30px;font-weight:300;margin-top:4px}.mval small{font-size:13px;color:var(--sec);margin-left:4px}.mval.txt{font-size:18px;padding-top:6px}
.mval.warm{color:#e8a05a}.mval.blue{color:#5eb4ff}.mval.accent{color:#4fd18b}
.mlabel{font-size:12px;letter-spacing:.2em;text-transform:uppercase;font-weight:600;margin:24px 0 10px;padding-top:14px;border-top:1px solid var(--b)}
.mpill{display:flex;align-items:center;gap:10px;padding:13px 18px;border:1px solid var(--b);border-radius:999px;background:var(--glass);font-size:13px;color:var(--sec)}
.mpill i{width:8px;height:8px;border-radius:50%;background:#555;flex:none}.mpill.on{color:#4fd18b;border-color:#4fd18b55}.mpill.on i{background:#4fd18b}
.mcard{padding:14px 18px;border:1px solid var(--b);border-radius:var(--r);background:var(--glass)}.mwide{margin-bottom:10px}
.mrow{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:5px 0}.mname{font-size:14px}.mv{color:var(--sec)}
.mchips{display:flex;flex-wrap:wrap;gap:6px}.msub{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--sec);margin:10px 0 2px}
.mnum{width:100%;font:inherit;font-size:20px;padding:8px 12px;border:1px solid var(--b);border-radius:var(--rs);background:rgba(255,255,255,.04);color:var(--text)}
.mnote{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--sec);margin-top:10px}
.mfault{display:flex;align-items:center;gap:10px;padding:13px 18px;border:1px solid var(--b);border-radius:var(--r);background:var(--glass)}.mfault i{width:8px;height:8px;border-radius:50%;background:#4fd18b}.mfault.bad i{background:#ff6b6b}.mfault b{margin-left:auto}
@media(max-width:720px){.mgrid{grid-template-columns:repeat(2,minmax(0,1fr))}.mpair{grid-template-columns:1fr}}
.tsmodal{max-width:760px}.oumodal{max-width:640px}
.tl{container-type:inline-size}
.tlhead,.tlrow{display:grid;grid-template-columns:minmax(0,1.6fr) 132px minmax(130px,1fr) minmax(170px,1.3fr);gap:12px;align-items:center}.tlst{display:flex;gap:6px;align-items:center;flex-wrap:wrap}.tlst .btn{width:auto;margin-left:auto;flex:0 0 auto}.tlmore{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;padding:4px 0 14px}.tlmore .opt{display:flex;flex-direction:column;gap:6px;padding:10px 12px;border:1px solid var(--b);border-radius:12px;background:rgba(255,255,255,.03)}.tlmore .opt b{font-weight:500;font-size:13px}.tlmore .opt small{color:var(--sec);font-size:12px}.tlmore .opt .btn{width:auto;align-self:flex-start}.twz{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin:0 0 16px}.twc{display:flex;flex-direction:column;gap:8px;text-align:left;padding:16px;border:1px solid var(--b);border-radius:14px;background:rgba(255,255,255,.03);color:inherit;font:inherit;cursor:pointer}.twc:hover,.twc:focus-visible{border-color:var(--c);outline:0}.twc b{font-weight:500;font-size:15px}.twc small{color:var(--sec);font-size:12.5px;line-height:1.45}
.tlrow .tz2{display:flex;gap:8px;align-items:center;justify-content:flex-start}.tlrow .tz{display:flex;gap:6px;align-items:center;cursor:pointer;white-space:nowrap;font-size:13px}.tlrow .tz input{width:18px;height:18px;margin:0}.tlrow .tz2 .btn{width:auto}
.tlhead{padding:0 0 8px;font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--sec)}
.tlrow{padding:10px 0;border-top:1px solid var(--b)}.tlrow.open{border-bottom:0}
.tlrow .tn{min-width:0}.tlrow .tn b{display:block;font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tlrow .tn small{display:block;color:var(--sec);font-size:12px;margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tlrow .tt{font-size:14px;font-variant-numeric:tabular-nums;white-space:nowrap}.tlrow .tt i{font-style:normal;color:var(--sec);padding:0 4px}
.tlrow select{width:100%;min-width:0}@media(max-width:700px){.tlhead{display:none}.tlrow{grid-template-columns:1fr 1fr}.tlrow .tn,.tlrow .tlst{grid-column:1/-1}}
.tlrow .tv{display:flex;justify-content:center}.tlrow .tv input{width:18px;height:18px;margin:0;cursor:pointer}
.tlrow .btn{width:100%;white-space:nowrap;text-align:center;padding:6px 8px}
.tlnone{color:var(--sec);text-align:center;display:block}
.tlhead .c{text-align:center}.tlhead span{white-space:nowrap}
@container (max-width:880px){
  .tlhead{display:none}
  .tlrow{grid-template-columns:minmax(0,1fr) minmax(0,1fr);grid-template-areas:"n t" "r v" "o h" "z z";gap:8px 12px;padding:12px 0}
  .tlrow .tz2{grid-area:z}
  .tlrow .tn{grid-area:n}.tlrow .tt{grid-area:t;text-align:right}.tlrow .tro{grid-area:r}.tlrow .tv{grid-area:v;justify-content:flex-start}.tlrow .to{grid-area:o}.tlrow .tth{grid-area:h}
}
.ouglobal{display:flex;flex-wrap:wrap;gap:14px 24px;align-items:center;justify-content:space-between}
.ouglobal .oulead{flex:1 1 280px;min-width:0}.ouglobal .oulead b{display:block;font-weight:500}.ouglobal .oulead small{display:block;color:var(--sec);margin-top:3px;font-size:12.5px;line-height:1.45}
.oucontrols{display:flex;gap:18px;align-items:flex-end;flex-wrap:wrap}.oucontrols .fld{margin:0}
.mxeq{border:1px solid var(--b);border-radius:var(--rs);padding:12px;margin-top:10px;background:rgba(255,255,255,.03);text-align:left}
.mxhead{display:flex;align-items:center;gap:10px}.mxhead b{flex:1;font-weight:500;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mxstat{font-size:12.5px;color:var(--sec)}
.mxsw{width:46px;height:26px;border-radius:999px;border:1px solid var(--b);background:rgba(255,255,255,.08);position:relative;cursor:pointer;padding:0;flex:none}
.mxsw::after{content:"";position:absolute;top:2px;left:2px;width:20px;height:20px;border-radius:50%;background:var(--sec);transition:left .15s}
.mxsw.on{background:var(--c);border-color:transparent}.mxsw.on::after{left:22px;background:#fff}
.mxcap{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--dim);margin:12px 0 6px}
.mxseg{display:flex;border:1px solid var(--b);border-radius:10px;overflow:hidden}
.mxseg button{flex:1;border:0;border-right:1px solid var(--b);background:transparent;color:var(--dim);font:inherit;font-size:13px;padding:9px 4px;cursor:pointer}
.mxseg button:last-child{border-right:0}.mxseg button.on{background:rgba(255,255,255,.16);color:var(--text)}
.mxseg button.on.heat{background:rgba(232,102,74,.3)}.mxseg button.on.cool{background:rgba(94,180,255,.3)}
.mxtg{display:flex;gap:8px;margin-top:8px}.mxtg>div{flex:1}.mxtg .stepper button{width:36px}.mxtg .stepper .set{font-size:20px}
.mxw .mxeq{margin-top:12px}.mxw .mxrow{display:flex;flex-wrap:wrap;gap:10px;margin-top:8px}
.ouseg{display:inline-flex;border:1px solid var(--b);border-radius:999px;overflow:hidden}
.ouseg button{border:0;background:transparent;color:var(--dim);font:inherit;font-size:14px;padding:7px 18px;cursor:pointer}
.ouseg button.on{background:rgba(255,255,255,.16);color:var(--text)}.ouseg button.on.heat{background:rgba(232,102,74,.3)}.ouseg button.on.cool{background:rgba(94,180,255,.3)}
.oustep{display:inline-flex;align-items:center;border:1px solid var(--b);border-radius:999px;overflow:hidden}
.oustep button{border:0;background:transparent;color:var(--text);font:inherit;font-size:16px;width:32px;height:34px;cursor:pointer}
.oustep input{width:56px;text-align:center;border:0;background:transparent;color:inherit;font:inherit;font-size:14px;padding:0}
.ouhow{margin-top:10px;font-size:12.5px;color:var(--sec)}.ouhow summary{cursor:pointer;width:max-content}.ouchip{display:inline-flex;align-items:center;gap:6px;font-size:13px;padding:4px 6px 4px 10px;border-radius:9px;background:rgba(255,255,255,.1)}.ouchip button{border:0;background:none;color:inherit;cursor:pointer;font:inherit;opacity:.7;padding:0 4px}.ouchip.pick{cursor:pointer;padding:4px 10px;background:rgba(255,255,255,.06)}.ouchip.pick:hover{background:rgba(255,255,255,.14)}.ouchip.used{opacity:.45;cursor:default}
.tsrow{display:flex;flex-direction:column;align-items:flex-start;gap:2px;width:100%;margin-top:10px;padding:12px 14px;border:1px solid var(--b);border-radius:var(--rs);background:rgba(255,255,255,.03);color:var(--text);font:inherit;font-size:15px;cursor:pointer;text-align:left}
.tsrow:hover{background:rgba(255,255,255,.07)}.tsrow small{color:var(--sec);font-size:12px}
.tsboxes{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.tsbox{border:1px solid var(--b);border-radius:var(--rs);padding:10px 12px;background:rgba(255,255,255,.03)}
.tslab{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--sec);margin-bottom:6px}.tslab.comfort{color:#f0a35e}
.tsstep{display:flex;align-items:center;justify-content:space-between;font-size:22px}
.tsstep button{background:rgba(255,255,255,.06);border:1px solid var(--b);color:var(--text);width:40px;height:40px;border-radius:10px;font-size:20px;cursor:pointer}
.tsstep button:hover{background:rgba(255,255,255,.12)}
.tspill{font-size:12px;letter-spacing:.08em;text-transform:uppercase;padding:4px 12px;border-radius:999px;border:1px solid var(--b);background:rgba(255,255,255,.05)}
.tspill.warm{color:#f0a35e;border-color:#f0a35e66;background:#f0a35e22}
.tslegend{display:flex;gap:16px;font-size:13px;color:var(--sec)}.tslegend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px;background:rgba(255,255,255,.12)}.tslegend i.warm{background:#f0a35e}
.tsaxis{display:grid;grid-template-columns:38px 1fr;font-size:11px;color:var(--sec);margin-bottom:4px}.tsaxis div{display:flex;justify-content:space-between}
.tsgrid{touch-action:none;user-select:none;-webkit-user-select:none}
.tsrowg{display:grid;grid-template-columns:38px 1fr;align-items:center;margin-bottom:4px}.tsday{font-size:12px;color:var(--sec)}
.tscells{display:grid;grid-template-columns:repeat(24,1fr);gap:2px}
.tsc{height:34px;border-radius:3px;background:rgba(255,255,255,.07);cursor:pointer}.tsc.on{background:#f0a35e}
.hmodal{max-width:900px;margin:0 auto;background:var(--glass-strong);border:1px solid var(--b);border-radius:var(--r);padding:20px 22px 24px;box-shadow:0 20px 60px rgba(0,0,0,.5)}
.hhead{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px}
.hhead h3{margin:0;font-size:13px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--dim)}
.hranges{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px}
.hdates{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px;font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--sec)}
.hdates input{font-size:13px;padding:7px 9px;border:1px solid var(--b);border-radius:10px;background:rgba(255,255,255,.05);color:var(--text);color-scheme:dark}
.hsec{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--dim);margin:18px 0 8px}
.chartwrap{position:relative}
.chartwrap svg{display:block;width:100%;height:auto;touch-action:pan-y;cursor:crosshair}
.chartwrap .tip{position:absolute;top:6px;pointer-events:none;background:var(--glass-strong);border:1px solid var(--b);border-radius:10px;padding:6px 10px;font-size:12px;line-height:1.5;white-space:nowrap;display:none;transform:translateX(-50%)}
.chartwrap .tip i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px}
.hstats{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:14px;margin-top:14px;padding-top:14px;border-top:1px solid var(--b)}
.hstats .l{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--sec)}.hstats .v{font-size:22px;font-weight:300;margin-top:2px}.hstats .v.c{color:var(--green)}
.hleg{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--dim);margin-top:8px}.hleg i{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:6px;vertical-align:middle}
.chartbtn{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;margin-top:14px;border-radius:var(--rs);font-size:12px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;padding:12px}
.chartbtn .i{width:16px;height:16px}
.zrow{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;padding:10px 0;border-top:1px solid var(--b);font-size:13px}
.zrow>div:nth-child(1){flex:1 1 190px}.zrow>div:nth-child(2){flex:0 1 auto}.zrow>div:nth-child(3){flex:0 0 125px}.zrow>div:nth-child(4){flex:0 1 160px}.zrow>div:nth-child(5){margin-left:auto}
.zrow:first-child{border-top:0}
.zn{min-width:0}.zn b{font-weight:500;font-size:14px;word-break:break-word}.zn small{display:block;color:var(--sec);font-size:12px;margin-top:2px}
.zn input,.zrow select{width:100%;font-size:13px;padding:7px 9px;border:1px solid var(--b);border-radius:10px;background:rgba(255,255,255,.05);color:var(--text)}
.zi{display:flex;gap:6px;flex-wrap:wrap}.zs{display:flex;align-items:center;gap:8px;color:var(--dim)}.za{display:flex;gap:6px;justify-content:flex-end}
.htgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:10px}.htzrow{display:grid;grid-template-columns:minmax(90px,1fr) 1.2fr 1.2fr 1.6fr;gap:8px;align-items:center;padding:7px 0;border-top:1px solid rgba(255,255,255,.08);font-size:13px}.htzrow.hd{border-top:0;color:var(--mute, #9aa4b2);font-size:12px}@media(max-width:640px){.htzrow{grid-template-columns:1fr 1fr}.htzrow.hd{display:none}.htzrow>:first-child,.htzrow>:last-child{grid-column:1/-1}}.htf{display:flex;flex-direction:column;gap:4px;font-size:13px;color:var(--sec)}.htf input,.htf select{width:100%}
.zframe{width:100%;height:78vh;border:1px solid var(--b);border-radius:var(--rs);background:#fff}
.pill{display:inline-block;font-size:11px;padding:2px 9px;border-radius:9px;background:rgba(255,255,255,.08);color:var(--dim)}
.toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--glass-strong);border:1px solid var(--b);color:var(--text);padding:10px 18px;border-radius:12px;font-size:14px;z-index:9;backdrop-filter:blur(12px)}
@media(max-width:899px){
  aside{position:absolute;left:0;top:0;bottom:0;z-index:6;box-shadow:0 0 40px rgba(0,0,0,.5)}
  aside.closed{margin-left:0;transform:translateX(-105%);box-shadow:none}
  .main{padding:12px 14px 24px}
}
@media(max-width:700px){.tbl{grid-template-columns:30px 1fr}.tbl .h{display:none}.tbl>*:nth-child(4n+3),.tbl>*:nth-child(4n+4){grid-column:2}.big{font-size:56px}}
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
    this._itab = "resumen";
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
  connectedCallback() {
    // Antes del primer pintado el host es «inline» y mide 0: lo fijamos aquí (en el constructor no se pueden añadir atributos).
    this.style.display = "block"; this.style.height = "100dvh"; // el contenedor de HA no da altura: ocupamos la ventana
    // Las tipografías deben declararse en el documento (dentro del shadow DOM los navegadores ignoran @font-face).
    if (!document.getElementById("casa-panel-fonts")) {
      const l = document.createElement("link");
      l.id = "casa-panel-fonts"; l.rel = "stylesheet";
      l.href = "https://fonts.googleapis.com/css2?family=Outfit:wght@200;300;400;500;600;700&family=Instrument+Serif&display=swap";
      document.head.appendChild(l);
    }
    this._esc = (e) => { if (e.key === "Escape") { if (this._ou) this._ouClose(); else if (this._ts) this._tsClose(); else if (this._hist) this._closeHist(); } };
    document.addEventListener("keydown", this._esc);
    this._clk = setInterval(() => { const c = this.shadowRoot.querySelector(".clock"); if (c) c.textContent = this._clock(); }, 20000);
  }
  disconnectedCallback() { this._z2mStop(); this._svcStop(); this._zwStop(); clearInterval(this._clk); document.removeEventListener("keydown", this._esc); }
  _wide() { return (this.getBoundingClientRect().width || window.innerWidth) >= 900; }
  _clock() { return new Date().toLocaleTimeString("es", { hour: "2-digit", minute: "2-digit" }); }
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
    this._loadMachine();
  }
  async _loadMachine() {
    try { const r = await this._hass.callWS({ type: "casa_panel/machine_panel" }); this._mpData = r; this._views = r.views || []; } catch (_) { this._mpData = null; this._views = []; }
    this._mpUse(this._mpCur);
    this._render();
  }
  /** Deja como vista actual la de ese id (la primera si no existe), para que el resto de métodos la lean de this._mp. */
  _mpUse(id) {
    const av = (this._mpData && this._mpData.available) || [], v = (this._views || []).find((x) => x.id === id);
    this._mpCur = v ? v.id : null;
    this._mp = v ? { ...v, available: av } : { panel: null, profile: "", prefix: "", available: av };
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
  /** Categorías = las de serie + los tipos creados por el instalador (cada una es un panel). */
  _catDefs(cfg = this._cfg) {
    const out = { ...CATS };
    for (const t of cfg.types || []) out[t.id] = { label: t.name || "Sin nombre", icon: ICONS[t.icon] ? t.icon : "grid", custom: true };
    return out;
  }
  _catOrder(cfg = this._cfg) { return [...CAT_ORDER, ...(cfg.types || []).map((t) => t.id)]; }
  /** Lista todas las entidades soportadas con su visibilidad calculada. */
  _all() {
    const h = this._hass, c = this._cfg, out = [];
    // Dispositivos que ya tienen termostato: su sensor de temperatura/humedad sería un duplicado.
    const climateDevices = new Set();
    for (const id in h.states) {
      if (id.startsWith("climate.")) { const d = h.entities?.[id]?.device_id; if (d) climateDevices.add(d); }
    }
    const grouped = new Set([...(c.groups || []).flatMap((g) => g.members || []), ...(c.therms || []).flatMap((t) => [t.temp, t.setpoint].filter(Boolean))]);
    const defs = this._catDefs();
    for (const id in h.states) {
      const dom = id.slice(0, id.indexOf("."));
      if (!SUPPORTED.has(dom)) continue;
      const st = h.states[id], dc = st.attributes.device_class, reg = h.entities?.[id];
      const catAuto = this._category(dom, dc);
      const forced = c.cats && c.cats[id] && defs[c.cats[id]] ? c.cats[id] : null;
      const cat = forced || catAuto;
      const isSensor = dom === "sensor" || dom === "binary_sensor";
      const relevant = !!forced || !(isSensor && catAuto === "otros");
      const noData = st.state === "unavailable" || st.state === "unknown";
      const dup = dom === "sensor" && SENSOR_CLIMA.includes(dc) && climateDevices.has(reg?.device_id);
      // Por defecto NO se muestran: ocultas, de diagnóstico/config, sensores sin datos o duplicados.
      // (Luces, termostatos, persianas… sin conexión sí se muestran, como «No disponible».)
      // Los termostatos que forman parte de un grupo se sustituyen por el grupo (si no, saldrían duplicados).
      const byDefault = !reg?.hidden && !reg?.entity_category && relevant && !(isSensor && noData) && !dup && !grouped.has(id);
      const visible = c.hidden.includes(id) ? false : c.shown.includes(id) ? true : byDefault;
      out.push({ id, dom, st, cat, catAuto, byDefault, visible, name: this._name(id, st), area: this._area(id) });
    }
    for (const g of c.groups || []) { const ge = this._groupEntity(g); if (ge) out.push(ge); }
    for (const t of c.therms || []) { const te = this._thermEntity(t); if (te) out.push(te); }
    return out.sort((a, b) => a.name.localeCompare(b.name, "es"));
  }
  /** Termostato «de par»: una temperatura y una consigna que no son un `climate` (Modbus, ESPHome, PLC…) con la misma tarjeta que uno. */
  _thermEntity(t) {
    const h = this._hass, ts = h.states[t.temp], ss = t.setpoint ? h.states[t.setpoint] : null;
    if (!ts) return null;
    const cur = parseFloat(ts.state), tgt = ss ? parseFloat(ss.state) : NaN;
    const live = Number.isFinite(cur), sa = (ss && ss.attributes) || {};
    const id = "therm:" + t.id, cat = this._cfg.cats?.[id] && this._catDefs()[this._cfg.cats[id]] ? this._cfg.cats[id] : "clima";
    return {
      id, dom: "thermo", cat, byDefault: true, visible: true, virtual: true, therm: t, name: t.name || this._name(t.temp, ts),
      area: t.room ? (h.areas?.[t.room]?.name || t.room) : (this._area(t.temp) || (t.setpoint ? this._area(t.setpoint) : "")),
      st: { entity_id: id, state: live ? "on" : "unavailable", attributes: { friendly_name: t.name, current_temperature: live ? cur : undefined,
        temperature: ss && Number.isFinite(tgt) ? tgt : undefined, min_temp: Number.isFinite(+sa.min) ? +sa.min : undefined, max_temp: Number.isFinite(+sa.max) ? +sa.max : undefined,
        target_temp_step: Number.isFinite(+sa.step) && +sa.step > 0 ? +sa.step : 0.5, hvac_modes: [] } },
    };
  }
  /** Termostato agrupado: una entidad «virtual» que resume a sus miembros y los gobierna a la vez. */
  _groupEntity(g) {
    const h = this._hass, ms = (g.members || []).filter((id) => h.states[id]);
    if (!ms.length) return null;
    const on = ms.map((id) => h.states[id]).filter(live);
    const cur = mean(nums(on.map((s) => s.attributes.current_temperature)));
    // Consigna: media de los que están encendidos (si todos apagados, de todos), a pasos de 0,5.
    const calling = on.filter((s) => s.state !== "off");
    let tv = nums(calling.map((s) => s.attributes.temperature));
    if (!tv.length) tv = nums(on.map((s) => s.attributes.temperature));
    const tgt = tv.length ? Math.round(mean(tv) * 2) / 2 : undefined;
    const sets = on.map((s) => s.attributes.hvac_modes || []);
    const modes = sets.length ? sets[0].filter((m) => sets.every((x) => x.includes(m))) : [];
    const states = new Set(on.map((s) => s.state));
    const state = !on.length ? "unavailable" : states.size === 1 ? [...states][0] : "mixed";
    const acts = on.map((s) => s.attributes.hvac_action);
    const action = acts.includes("heating") ? "heating" : acts.includes("cooling") ? "cooling" : acts.includes("idle") ? "idle" : undefined;
    const hum = mean(nums(on.map((s) => s.attributes.current_humidity)));
    const step = Math.max(0.5, ...on.map((s) => Number(s.attributes.target_temp_step) || 0.5));
    const id = "group:" + g.id;
    return {
      id, dom: "climate_group", cat: this._cfg.cats?.["group:" + g.id] && this._catDefs()[this._cfg.cats["group:" + g.id]] ? this._cfg.cats["group:" + g.id] : "clima", byDefault: true, visible: true, virtual: true, group: g,
      name: g.name || "Grupo", area: g.room ? (h.areas?.[g.room]?.name || g.room) : this._area(ms[0]),
      st: { entity_id: id, state, attributes: { friendly_name: g.name, current_temperature: cur ?? undefined, temperature: tgt, hvac_modes: modes,
        hvac_action: action, current_humidity: hum ?? undefined, target_temp_step: step, members: ms.length, members_on: on.length } },
    };
  }
  /** Sube o baja la consigna de un termostato de par escribiendo su `number`; solo cuando alguien pulsa el botón. */
  _thermStep(id, dir) {
    const t = (this._cfg.therms || []).find((x) => "therm:" + x.id === id), h = this._hass;
    const te = t && this._thermEntity(t); if (!te || !t.setpoint || te.st.attributes.temperature == null) return;
    const a = te.st.attributes, fahrenheit = h.config?.unit_system?.temperature === "°F";
    const step = Math.max(fahrenheit ? 1 : 0.5, Number(a.target_temp_step) || 0);
    let next = Math.round((a.temperature + step * dir) * 10) / 10;
    if (Number.isFinite(a.min_temp)) next = Math.max(a.min_temp, next);
    if (Number.isFinite(a.max_temp)) next = Math.min(a.max_temp, next);
    if (next === a.temperature) { this._flash(next === a.max_temp ? `Máximo: ${next}°` : `Mínimo: ${next}°`); return; }
    this._svc(t.setpoint.split(".")[0], "set_value", { entity_id: t.setpoint, value: next });
  }
  /** Miembros de un grupo que ahora mismo responden. */
  _liveMembers(g) { return (g.members || []).filter((id) => live(this._hass.states[id])); }
  _visible() { return this._all().filter((e) => e.visible); }
  // Un botón de Home Assistant está en «unknown» hasta que alguien lo pulsa: es lo normal, no una avería.
  _unavailable(e) { return e.st.state === "unavailable" || (e.st.state === "unknown" && e.dom !== "button" && e.dom !== "input_button"); }

  /* ---------- render ---------- */
  _entitiesForView() {
    const v = this._visible();
    if (this._view === "inicio") return this._room === null ? v : v.filter((e) => (e.area || "Sin asignar") === this._room);
    if (this._catDefs()[this._view]) return v.filter((e) => e.cat === this._view);
    return [];
  }
  _signature() {
    if (this._view === "instalador") return null;
    if (this._view.startsWith("maquina:")) { this._mpUse(this._view.slice(8)); return this._mpSignature(); }
    return this._entitiesForView().map((e) => {
      const a = e.st.attributes;
      // Un termostato mixto cambia por dentro (equipos, modos, velocidades) sin que cambie su estado general: se incluye todo eso.
      const mx = a.casa_mixed ? `|${a.target_heat}|${a.target_cool}|${a.problem || ""}|${(a.equipment || []).map((q) => `${q.id}:${q.on}:${q.mode}:${q.speed}:${q.action}:${q.valve}`).join(",")}` : "";
      const vp = a.engine === "casa_panel" && !a.casa_mixed ? `|${a.problem || ""}` : "";
      return `${e.id}|${e.st.state}|${a.brightness}|${a.temperature}|${a.current_temperature}|${a.current_position}|${a.hvac_action}${mx}${vp}`;
    }).join("~");
  }
  _maybeRender() {
    if (!this._cfg || this._busy || this._hist || this._ts || this._ou) return;
    if (this._view.startsWith("maquina:") && this.shadowRoot.activeElement && this.shadowRoot.activeElement.classList.contains("mnum")) return;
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
    const defs = this._catDefs();
    const cats = this._catOrder().filter((k) => all.some((e) => e.cat === k));
    const mviews = (this._views || []).filter((v) => this._mpActive(v));
    const curView = this._view.startsWith("maquina:") ? mviews.find((v) => v.id === this._view.slice(8)) : null;
    if (curView) this._mpUse(curView.id);
    if (this._view !== "inicio" && this._view !== "instalador" && !curView && !cats.includes(this._view)) this._view = "inicio";
    this._navOpen ??= this._wide();
    const roomNames = [...new Set(all.filter((e) => e.area).map((e) => e.area))].sort((x, y) => x.localeCompare(y, "es"));
    const item = (act, attrs, icon, label, on) => `<button class="ni ${on ? "on" : ""}" data-act="${act}" ${attrs}>${icon ? `<span class="ic">${ico(icon)}</span>` : ""}${label}</button>`;
    const side = item("nav", 'data-v="inicio"', "home", "Inicio", this._view === "inicio" && this._room === null) +
      cats.map((k) => item("nav", `data-v="${k}"`, defs[k].icon, esc(defs[k].label), this._view === k)).join("") +
      mviews.map((v) => item("nav", `data-v="maquina:${esc(v.id)}"`, "temp", esc(v.name || v.panel.nav), this._view === `maquina:${v.id}`)).join("") +
      (roomNames.length ? `<div class="sec">Estancias</div>` + roomNames.map((n) => item("room", `data-r="${esc(n)}"`, "", esc(n), this._view === "inicio" && this._room === n)).join("") : "") +
      (this._admin ? `<div class="sec">Ajustes</div>` + item("nav", 'data-v="instalador"', "tool", "Instalador", this._view === "instalador") : "");
    let body, hero;
    const back = (act, attrs) => `<button class="back" data-act="${act}" ${attrs}>${ico("back")}Inicio</button>`;
    if (this._view === "instalador") {
      body = this._renderInstaller();
      hero = back("nav", 'data-v="inicio"') + `<div class="hero"><h1>Instalador</h1><p>${esc((INSTALL_TABS[this._itab] || INSTALL_TABS.resumen).desc)}</p></div>`;
    } else if (curView) {
      body = this._renderMachine();
      hero = back("nav", 'data-v="inicio"') + `<div class="hero"><h1>${esc(curView.name || curView.panel.nav)}</h1><p>${esc(curView.panel.title)}</p></div>`;
    } else if (this._view === "inicio" && this._room !== null) {
      body = this._renderRoom(all.filter((e) => (e.area || "Sin asignar") === this._room));
      hero = back("room", 'data-r=""') + `<div class="hero"><h1>${esc(this._room)}</h1><p>Estancia</p></div>`;
    } else if (this._view === "inicio") {
      body = this._renderHome(all);
      hero = `<div class="hero"><h1>${esc(this._cfg.title)}</h1><p>${esc(((d) => d.charAt(0).toUpperCase() + d.slice(1))(new Date().toLocaleDateString("es", { weekday: "long", day: "numeric", month: "long" })))}</p></div>`;
    } else {
      body = this._renderCategory(all.filter((e) => e.cat === this._view));
      hero = back("nav", 'data-v="inicio"') + `<div class="hero"><h1>${esc(defs[this._view].label)}</h1><p>Todas las estancias</p></div>`;
    }
    const roomBg = this._view === "inicio" && this._room !== null ? safeBg(this._cfg.bg?.[this._room]) : null;
    this.shadowRoot.innerHTML = `<style>${CSS}</style><div class="bg ${roomBg ? "photo" : ""}" ${roomBg ? `style="--bgimg:url('${esc(roomBg)}')"` : ""}></div><div class="root">
      <aside class="${this._navOpen ? "" : "closed"}"><div class="top"><button class="iconbtn" data-act="side" aria-label="Cerrar menú">${ico("x")}</button></div>${side}</aside>
      <div class="main"><div class="wrap">
        <div class="bar">${this.hasAttribute("narrow") ? `<button class="iconbtn" data-act="menu" aria-label="Menú de Home Assistant">${ico("home")}</button>` : ""}
          <button class="iconbtn" data-act="side" aria-label="Menú">${ico("menu")}</button><span class="clock">${this._clock()}</span><span class="sp"></span><span class="who">${esc(this._hass.user?.name || "")}</span></div>
        ${hero}${this._error ? `<p class="warn">${esc(this._error)}</p>` : ""}${body}</div></div>
      ${this._toast ? `<div class="toast">${esc(this._toast)}</div>` : ""}</div>
      ${this._hist ? `<div class="hback" data-act="hbg">${this._histInner()}</div>` : ""}${this._ts ? `<div class="hback ts" data-act="tsbg">${this._tsInner()}</div>` : ""}${this._ou ? `<div class="hback ou" data-act="oubg">${this._ouInner()}</div>` : ""}`;
    this._bindHist(); this._bindTs();
    this._z2mSync(); this._svcSync(); this._zwSync(); this._vtSync(); this._htSync();
    const m = this.shadowRoot.querySelector(".main");
    if (m) m.scrollTop = top;
  }


  /* ---------- histórico (gráficas de un termostato) ---------- */
  _histIds(id) {
    if (!id.startsWith("group:")) return [id];
    const g = (this._cfg.groups || []).find((x) => "group:" + x.id === id);
    return g ? g.members.filter((m) => this._hass.states[m]) : [];
  }
  _openHist(id) {
    const e = this._all().find((x) => x.id === id);
    this._hist = { id, name: e ? e.name : id, range: "6h", from: "", to: "", loading: true, err: null, model: null, seq: 0 };
    this._render(); this._loadHist();
  }
  _closeHist() { this._hist = null; this._render(); }
  async _loadHist() {
    const H = this._hist; if (!H) return;
    let start, end = Date.now();
    if (H.range === "custom") {
      start = new Date(H.from).getTime(); end = new Date(H.to).getTime();
      if (!(start < end)) { H.err = "Rango de fechas no válido"; H.loading = false; this._refreshHist(); return; }
    } else {
      start = end - HRANGES[H.range][1];
      const loc = (t) => { const d = new Date(t - new Date(t).getTimezoneOffset() * 60000); return d.toISOString().slice(0, 16); };
      H.from = loc(start); H.to = loc(end);
    }
    const seq = ++H.seq;
    H.loading = true; H.err = null; this._refreshHist();
    const ids = this._histIds(H.id);
    try {
      const r = await this._hass.callWS({ type: "history/history_during_period", start_time: new Date(start).toISOString(), end_time: new Date(end).toISOString(),
        entity_ids: ids, include_start_time_state: true, significant_changes_only: false, minimal_response: false, no_attributes: false });
      if (this._hist !== H || seq !== H.seq) return;
      H.model = this._histModel(r, ids, start, end);
    } catch (e) {
      if (this._hist !== H || seq !== H.seq) return;
      H.err = `No se pudo cargar el histórico: ${e.message || e.code || "error"}`;
    }
    H.loading = false; this._refreshHist();
  }
  _histModel(res, ids, start, end) {
    const series = (key, label) => ids.map((id, i) => {
      const pts = [];
      for (const r of res[id] || []) {
        const v = r.a ? parseFloat(r.a[key]) : NaN;
        if (!Number.isFinite(v)) continue;
        const t = Math.max(((r.lu ?? r.lc) || 0) * 1000 || start, start);
        pts.push([t, v]);
      }
      const st = this._hass.states[id];
      return { label: (st && st.attributes.friendly_name) || id, pts, color: i };
    }).filter((x) => x.pts.length);
    const temp = series("current_temperature");
    const set = ids.length === 1 ? series("temperature").map((x) => ({ ...x, label: "Consigna", dashed: true })) : [];
    return { start, end, temp, set, hum: series("current_humidity") };
  }
  _fmtT(t, span) {
    const d = new Date(t), hm = d.toLocaleTimeString("es", { hour: "2-digit", minute: "2-digit" });
    return span <= 36 * 3600e3 ? hm : `${d.toLocaleDateString("es", { day: "2-digit", month: "2-digit" })} ${hm}`;
  }
  _twMean(pts, end) {
    let acc = 0, w = 0;
    for (let i = 0; i < pts.length; i++) { const d = (i + 1 < pts.length ? pts[i + 1][0] : end) - pts[i][0]; acc += pts[i][1] * d; w += d; }
    return w > 0 ? acc / w : pts.length ? pts[pts.length - 1][1] : NaN;
  }
  _chart(key, all, m, unit, dec) {
    const W = 720, Ht = 230, L = 46, R = 14, T = 10, B = 26;
    const vals = all.flatMap((x) => x.pts.map((p) => p[1]));
    let lo = Math.min(...vals), hi = Math.max(...vals);
    const pad = Math.max((hi - lo) * 0.08, dec ? 0.2 : 1); lo -= pad; hi += pad;
    const X = (t) => L + ((t - m.start) / (m.end - m.start)) * (W - L - R), Y = (v) => T + (1 - (v - lo) / (hi - lo)) * (Ht - T - B);
    const colors = ["var(--c)", "var(--green)", "var(--warm)", "var(--heat)", "#b28dff", "#ff8fb1"];
    let g = "";
    for (let i = 0; i <= 4; i++) { const v = lo + ((hi - lo) * i) / 4, y = Y(v); g += `<line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" stroke="rgba(255,255,255,.08)"/><text x="${L - 6}" y="${y + 3}" text-anchor="end" fill="rgba(247,248,250,.5)" font-size="10">${v.toFixed(dec)}</text>`; }
    const span = m.end - m.start;
    for (let i = 0; i <= 4; i++) { const t = m.start + (span * i) / 4, x = X(t); g += `<line x1="${x}" x2="${x}" y1="${T}" y2="${Ht - B}" stroke="rgba(255,255,255,.05)"/><text x="${i === 0 ? x : i === 4 ? x : x}" y="${Ht - 8}" text-anchor="${i === 0 ? "start" : i === 4 ? "end" : "middle"}" fill="rgba(247,248,250,.5)" font-size="10">${this._fmtT(t, span)}</text>`; }
    const path = (pts) => pts.map((p, i) => (i ? `H${X(p[0]).toFixed(1)}V${Y(p[1]).toFixed(1)}` : `M${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`)).join("") + `H${X(m.end).toFixed(1)}`;
    all.forEach((x, i) => {
      const c = x.dashed ? "rgba(247,248,250,.6)" : colors[x.color % colors.length];
      if (i === 0 && !x.dashed) g += `<path d="${path(x.pts)}V${Ht - B}H${X(x.pts[0][0]).toFixed(1)}Z" fill="${c}" opacity=".08"/>`;
      g += `<path d="${path(x.pts)}" fill="none" stroke="${c}" stroke-width="1.6" ${x.dashed ? 'stroke-dasharray="5 4"' : ""} stroke-linejoin="round"/>`;
    });
    g += `<line class="cur" x1="0" x2="0" y1="${T}" y2="${Ht - B}" stroke="rgba(247,248,250,.5)" style="display:none"/>`;
    m.charts ||= {};
    m.charts[key] = { all, W, L, R, unit, dec, colors, span };
    return `<div class="chartwrap" data-ch="${key}"><svg viewBox="0 0 ${W} ${Ht}" role="img" aria-label="Gráfica">${g}</svg><div class="tip"></div></div>`;
  }
  _histInner() {
    const H = this._hist, m = H.model, f = (v, d = 1) => (Number.isFinite(v) ? v.toFixed(d).replace(".", ",") : "—");
    const ranges = Object.entries(HRANGES).map(([k, [l]]) => `<button class="btn sm ${H.range === k ? "on" : ""}" data-act="hrange" data-k="${k}">${l}</button>`).join("");
    let body = "";
    if (H.loading) body = `<p class="muted">Cargando…</p>`;
    else if (H.err) body = `<p class="warn">${esc(H.err)}</p>`;
    else if (m) {
      if (!m.temp.length) body = `<p class="muted">Sin datos de temperatura en este periodo.</p>`;
      else {
        m.charts = {};
        const all = [...m.temp, ...m.set];
        const vals = m.temp.flatMap((x) => x.pts.map((p) => p[1]));
        const mean = m.temp.reduce((a, x) => a + this._twMean(x.pts, m.end), 0) / m.temp.length;
        const cur = m.temp.reduce((a, x) => a + x.pts[x.pts.length - 1][1], 0) / m.temp.length;
        const colors = ["var(--c)", "var(--green)", "var(--warm)", "var(--heat)", "#b28dff", "#ff8fb1"];
        const leg = (m.temp.length > 1 || m.set.length) ? `<div class="hleg">${all.map((x) => `<span><i style="background:${x.dashed ? "rgba(247,248,250,.6)" : colors[x.color % colors.length]}"></i>${esc(x.label)}</span>`).join("")}</div>` : "";
        body = `<div class="hsec">Temperatura</div>${this._chart("temp", all, m, "°C", 1)}${leg}
          <div class="hstats"><div><div class="l">Mín</div><div class="v">${f(Math.min(...vals))} °C</div></div><div><div class="l">Máx</div><div class="v">${f(Math.max(...vals))} °C</div></div>
          <div><div class="l">Media</div><div class="v">${f(mean)} °C</div></div><div><div class="l">Actual</div><div class="v c">${f(cur)} °C</div></div></div>`;
        if (m.hum.length) body += `<div class="hsec">Humedad</div>${this._chart("hum", m.hum, m, "%", 0)}`;
      }
    }
    const n = m ? m.temp.reduce((a, x) => a + x.pts.length, 0) : 0;
    return `<div class="hmodal" role="dialog" aria-label="Histórico">
      <div class="hhead"><h3>Histórico · ${esc(H.name)}</h3><button class="iconbtn" data-act="hclose" aria-label="Cerrar">${ico("x")}</button></div>
      <div class="hranges">${ranges}</div>
      <div class="hdates"><label>Desde <input type="datetime-local" data-act="hfrom" value="${esc(H.from)}"></label><span>→</span>
        <label>Hasta <input type="datetime-local" data-act="hto" value="${esc(H.to)}"></label><button class="btn sm" data-act="happly">Aplicar</button></div>
      <p class="muted" style="margin:0">Toca la línea para ver el valor exacto en ese momento${m && !H.loading ? ` · ${n} puntos` : ""}</p>${body}</div>`;
  }
  _refreshHist() {
    const el = this.shadowRoot.querySelector(".hback"); if (!el || !this._hist) return;
    const sc = el.scrollTop; el.innerHTML = this._histInner(); el.scrollTop = sc; this._bindHist();
  }
  _bindHist() {
    const H = this._hist; if (!H || !H.model || !H.model.charts) return;
    this.shadowRoot.querySelectorAll(".chartwrap").forEach((w) => {
      const c = H.model.charts[w.dataset.ch]; if (!c) return;
      const svg = w.querySelector("svg"), cur = svg.querySelector(".cur"), tip = w.querySelector(".tip");
      const show = (ev) => {
        const r = svg.getBoundingClientRect(); if (!r.width) return;
        const vx = Math.min(Math.max(((ev.clientX - r.left) / r.width) * c.W, c.L), c.W - c.R);
        const t = H.model.start + ((vx - c.L) / (c.W - c.L - c.R)) * (H.model.end - H.model.start);
        const rows = c.all.map((x) => {
          let v = null; for (const p of x.pts) { if (p[0] <= t) v = p[1]; else break; }
          const col = x.dashed ? "rgba(247,248,250,.6)" : c.colors[x.color % c.colors.length];
          return `<div><i style="background:${col}"></i>${esc(x.label)}: <b>${v === null ? "—" : v.toFixed(c.dec).replace(".", ",") + " " + c.unit}</b></div>`;
        }).join("");
        cur.setAttribute("x1", vx); cur.setAttribute("x2", vx); cur.style.display = "";
        tip.innerHTML = `<div style="color:var(--sec)">${new Date(t).toLocaleString("es", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}</div>${rows}`;
        tip.style.display = "block";
        const left = (vx / c.W) * r.width, tw = tip.offsetWidth / 2;
        tip.style.left = `${Math.min(Math.max(left, tw + 4), r.width - tw - 4)}px`;
      };
      svg.addEventListener("pointermove", show); svg.addEventListener("pointerdown", show);
      svg.addEventListener("pointerleave", () => { cur.style.display = "none"; tip.style.display = "none"; });
    });
  }



  /* ---------- Termostatos virtuales (calentador + sondas) ---------- */
  _vtState() {
    return (this._vt = this._vt || { list: [], loaded: false, loading: false, err: null, busy: false, f: { name: "", heater: "", cooler: "", fan: "", sensors: [], room: "", q: "", qh: "", humidity: "", dewOn: true, dewMargin: 2, dewMin: 18, dewSensor: "", ...VT_KINDS.radiator.f, kind: "radiator", modes: [...VT_KINDS.radiator.modes] } });
  }
  _vtKind(k) {
    const f = this._vtState().f, d = VT_KINDS[k]; if (!d) return;
    Object.assign(f, d.f, { kind: k, modes: [...d.modes] });
    if (!d.modes.includes("fan_only")) f.fan = "";
    if (!d.modes.includes("cool")) f.cooler = "";
  }
  _vtSync() {
    const V = this._vtState();
    const here = !!(this._admin && this._view === "instalador" && this._itab === "termostatos");
    // Se vuelve a leer la lista cada vez que se entra en la pestaña, no solo la primera vez.
    if (here && !V.active && !V.loading) this._vtLoad();
    V.active = here;
  }
  async _vtLoad() {
    const V = this._vtState(); V.loading = true;
    try { V.list = await this._hass.callWS({ type: "casa_panel/vt_list" }); V.err = null; }
    catch (e) { V.err = "No se pudo leer la lista: " + (e.message || e.code || "error"); }
    V.loading = false; V.loaded = true; this._vtRefresh();
  }
  _vtRefresh() {
    const el = this.shadowRoot.querySelector(".vt"); if (!el) return;
    const ae = this.shadowRoot.activeElement, act = ae && ae.dataset && ae.dataset.act, pos = ae && ae.selectionStart;
    el.innerHTML = this._vtHtml();
    if (act) { const n = el.querySelector(`[data-act="${act}"]`); if (n) { n.focus(); if (pos != null && n.setSelectionRange) try { n.setSelectionRange(pos, pos); } catch (_) {} } }
    this._mxRefresh();
  }
  _vtHtml() {
    const V = this._vtState(), f = V.f, h = this._hass, st = h.states || {};
    const nm = (id) => (st[id] && st[id].attributes && st[id].attributes.friendly_name) || id;
    const areas = Object.entries(h.areas || {}).map(([id, a]) => [id, a.name]).sort((a, b) => a[1].localeCompare(b[1], "es"));
    const roomOf = (id) => { const e = (h.entities || {})[id]; const d = e && e.device_id && (h.devices || {})[e.device_id]; return (e && e.area_id) || (d && d.area_id) || ""; };
    const heaters = Object.keys(st).filter((id) => /^(switch|fan|input_boolean)\./.test(id)).map((id) => [id, nm(id)]).sort((a, b) => a[1].localeCompare(b[1], "es"));
    const probes = Object.keys(st).filter((id) => id.startsWith("sensor.") && (st[id].attributes.device_class === "temperature" || (!st[id].attributes.device_class && ["°C", "°F", "K"].includes(st[id].attributes.unit_of_measurement)))).map((id) => [id, nm(id)]).sort((a, b) => a[1].localeCompare(b[1], "es"));
    const humids = Object.keys(st).filter((id) => id.startsWith("sensor.") && st[id].attributes.device_class === "humidity").map((id) => [id, nm(id)]).sort((a, b) => a[1].localeCompare(b[1], "es"));
    const norm = (x) => x.toLowerCase();
    const hq = norm(f.qh), pq = norm(f.q);
    const hShow = heaters.filter(([id, n]) => [f.heater, f.cooler, f.fan].includes(id) || !hq || norm(n + id).includes(hq)).slice(0, 80);
    const kd = VT_KINDS[f.kind] || VT_KINDS.radiator, has = (m) => f.modes.includes(m);
    const outSel = (act, val, first) => `<select data-act="${act}" style="${fld}"><option value="">${first}</option>${hShow.map(([id, n]) => `<option value="${esc(id)}" ${id === val ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
    const modesLabel = (v) => (v.modes || [v.ac_mode ? "cool" : "heat"]).map((m) => VT_MODES[m]).join(" · ");
    const outsName = (v) => [v.heater && (v.modes ? "Calor: " : "") + nm(v.heater), v.cooler && "Frío: " + nm(v.cooler), v.fan && "Ventilador: " + nm(v.fan)].filter(Boolean).join(" · ");
    const pShow = probes.filter(([id, n]) => f.sensors.includes(id) || !pq || norm(n + id).includes(pq)).slice(0, 80);
    const fld = "font:inherit;font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit";
    const list = V.list.filter((v) => v.engine !== "mixed").map((v) => {
      const on = v.state !== "unavailable";
      return `<div class="rrow"><span class="dot ${on ? "ok" : "todo"}"></span><div class="rn">${esc(v.name)} <span class="pill">${esc((VT_KINDS[v.kind] || {}).label || "Termostato")} · ${esc(modesLabel(v))}</span>
        <small>${esc(outsName(v))} · ${v.sensors.length > 1 ? `media de ${v.sensors.length} sondas` : esc(nm(v.sensors[0]))}${on ? "" : " · no disponible"}</small>
        ${((st[v.climate] || {}).attributes || {}).problem ? `<small class="warn" style="display:block">${esc(st[v.climate].attributes.problem)}</small>` : ""}</div>
        <button class="btn sm" data-act="vtdel" data-id="${esc(v.id)}">Eliminar</button></div>`;
    }).join("");
    return `<p class="muted" style="margin:0 0 10px">Uno o varios interruptores (calefacción, refrigeración y ventilador) que se encienden y apagan según una o varias sondas de temperatura; con varias sondas se usa su media. Cada tipo de instalación ofrece sus modos. Se crea al instante y <b>nace apagado</b>: no activa nada hasta que lo pongas en marcha. Si falta lectura de las sondas, apaga las salidas.</p>
      ${V.err ? `<p class="warn">${esc(V.err)}</p>` : ""}
      ${list ? `<div class="card" style="margin-bottom:12px">${list}</div>` : (V.loaded ? `<p class="muted">Todavía no hay termostatos virtuales.</p>` : `<p class="muted">Cargando…</p>`)}
      <div class="card"><div style="font-weight:600;margin-bottom:10px">Nuevo termostato virtual</div>
        <label class="fld">Tipo de instalación
          <select data-act="vtkind" style="${fld}">${Object.entries(VT_KINDS).filter(([k]) => VT_ENABLED.includes(k) || k === f.kind).map(([k, d]) => `<option value="${k}" ${f.kind === k ? "selected" : ""}>${d.label}</option>`).join("")}</select>
          <span style="letter-spacing:0;text-transform:none;font-size:12.5px;opacity:.75">${esc(kd.note)}</span></label>
        ${kd.modes.length > 1 ? `<div class="fld">Modos que tendrá
          <div class="row" style="gap:16px;flex-wrap:wrap;margin-top:4px">${kd.modes.map((m) => `<label style="display:flex;gap:6px;align-items:center;justify-content:flex-start;letter-spacing:0;text-transform:none;font-size:14px;color:inherit;margin:0;cursor:pointer"><input type="checkbox" data-act="vtmode" data-id="${m}" ${has(m) ? "checked" : ""} style="width:auto;flex:none;margin:0;padding:0"> ${VT_MODES[m]}</label>`).join("")}</div></div>` : ""}
        <label class="fld">Nombre<input data-act="vtname" value="${esc(f.name)}" maxlength="60" placeholder="p. ej. Radiador salón" style="${fld}"></label>
        <div class="fld">Salidas (lo que se enciende y se apaga)
          <input data-act="vtqh" value="${esc(f.qh)}" placeholder="Buscar interruptor o ventilador… (${heaters.length})" style="${fld}">
          ${has("heat") ? `<span style="letter-spacing:0;text-transform:none;font-size:12.5px;opacity:.8">${has("fan_only") ? "Válvula o relé de calefacción" : "Calefacción"}</span>${outSel("vtheater", f.heater, "Elige una…")}` : ""}
          ${has("cool") ? `<span style="letter-spacing:0;text-transform:none;font-size:12.5px;opacity:.8">${has("fan_only") ? "Válvula o relé de refrigeración" : "Refrigeración"}</span>${outSel("vtcooler", f.cooler, has("heat") ? "La misma que calefacción" : "Elige una…")}` : ""}
          ${has("fan_only") ? `<span style="letter-spacing:0;text-transform:none;font-size:12.5px;opacity:.8">Ventilador (distinto de las válvulas)</span>${outSel("vtfan", f.fan, "Elige una…")}` : ""}</div>
        <div class="fld">Sondas de temperatura (${f.sensors.length} elegida${f.sensors.length === 1 ? "" : "s"}${f.sensors.length > 1 ? " · se usará la media" : ""})
          <input data-act="vtq" value="${esc(f.q)}" placeholder="Buscar sonda… (${probes.length})" style="${fld}">
          <div style="max-height:200px;overflow:auto;display:flex;flex-direction:column;gap:2px;border:1px solid var(--b);border-radius:8px;padding:6px 8px">
            ${pShow.length ? pShow.map(([id, n]) => `<label style="display:flex;gap:8px;align-items:center;justify-content:flex-start;font-size:14px;letter-spacing:0;text-transform:none;color:inherit;cursor:pointer;margin:0"><input type="checkbox" data-act="vtsensor" data-id="${esc(id)}" ${f.sensors.includes(id) ? "checked" : ""} style="width:auto;flex:none;margin:0;padding:0"> ${esc(n)} <small style="opacity:.6">${st[id] ? esc(st[id].state) + " " + esc(st[id].attributes.unit_of_measurement || "") : ""}</small></label>`).join("") : `<span class="muted">Ninguna sonda coincide</span>`}</div></div>
        ${f.kind === "floor" && has("cool") ? `<div class="fld">Condensación (el suelo no debe enfriarse por debajo del punto de rocío)
          <label style="display:flex;gap:6px;align-items:center;justify-content:flex-start;letter-spacing:0;text-transform:none;font-size:14px;color:inherit;margin:4px 0;cursor:pointer"><input type="checkbox" data-act="vtdewon" ${f.dewOn ? "checked" : ""} style="width:auto;margin:0"> Bloquear la refrigeración si hay riesgo de condensación (recomendado)</label>
          ${f.dewOn ? `<span style="letter-spacing:0;text-transform:none;font-size:12.5px;opacity:.8">Sonda de humedad (necesaria)</span>
            <input data-act="vthum" value="${esc(f.humidity)}" list="vt-hum" placeholder="Elige la sonda de humedad…" autocomplete="off" spellcheck="false" style="${fld}">
            <datalist id="vt-hum">${humids.map(([id, n]) => `<option value="${esc(id)}">${esc(n)}</option>`).join("")}</datalist>
            <div class="row" style="flex-wrap:wrap;gap:10px;margin-top:6px"><label class="fld" style="margin:0">Margen sobre el punto de rocío (°)<input type="number" data-act="vtdewmargin" value="${f.dewMargin}" min="0.5" max="6" step="0.5" style="${fld};width:90px"></label>
              <label class="fld" style="margin:0">Temperatura mínima del agua (°)<input type="number" data-act="vtdewmin" value="${f.dewMin}" min="8" max="30" step="0.5" style="${fld};width:90px"></label>
              <label class="fld" style="margin:0;flex:1;min-width:200px">Sonda del agua o del suelo (opcional)<input data-act="vtdewsensor" value="${esc(f.dewSensor)}" list="vt-cold" placeholder="Ninguna" autocomplete="off" spellcheck="false" style="${fld};width:100%;box-sizing:border-box"></label></div>
            <datalist id="vt-cold">${probes.map(([id, n]) => `<option value="${esc(id)}">${esc(n)}</option>`).join("")}</datalist>
            <span style="letter-spacing:0;text-transform:none;font-size:12.5px;opacity:.8">Se bloquea cuando el punto de rocío más el margen alcanza esa temperatura. Si hay sonda se usa su lectura; si no, la mínima. Sin lectura de humedad no se refrigera.</span>` : `<span style="letter-spacing:0;text-transform:none;font-size:12.5px;opacity:.8">Sin protección: el suelo puede enfriarse por debajo del punto de rocío y condensar.</span>`}</div>` : ""}
        <div class="row" style="flex-wrap:wrap;gap:10px;margin-top:6px">
          ${has("heat") ? `<label class="fld" style="margin:0">Consigna calefacción (°)<input type="number" data-act="vttheat" value="${f.theat}" min="0" max="45" step="0.5" style="${fld};width:90px"></label>` : ""}
          ${has("cool") ? `<label class="fld" style="margin:0">Consigna refrigeración (°)<input type="number" data-act="vttcool" value="${f.tcool}" min="0" max="45" step="0.5" style="${fld};width:90px"></label>` : ""}
          <label class="fld" style="margin:0">Mínima (°)<input type="number" data-act="vtmin" value="${f.min}" min="0" max="40" step="0.5" style="${fld};width:80px"></label>
          <label class="fld" style="margin:0">Máxima (°)<input type="number" data-act="vtmax" value="${f.max}" min="5" max="45" step="0.5" style="${fld};width:80px"></label>
          <label class="fld" style="margin:0">Tolerancia al frío (°)<input type="number" data-act="vtcold" value="${f.cold}" min="0" max="5" step="0.1" style="${fld};width:90px"></label>
          <label class="fld" style="margin:0">Tolerancia al calor (°)<input type="number" data-act="vthot" value="${f.hot}" min="0" max="5" step="0.1" style="${fld};width:90px"></label>
          <label class="fld" style="margin:0">Ciclo mínimo<select data-act="vtcycle" style="${fld}">${[[0, "Sin límite"], [60, "1 min"], [180, "3 min"], [300, "5 min"], [600, "10 min"], [900, "15 min"]].map(([v, l]) => `<option value="${v}" ${f.cycle === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
          <label class="fld" style="margin:0">Estancia<select data-act="vtroom" style="${fld}">${`<option value="">${(f.heater || f.cooler || f.fan) && roomOf(f.heater || f.cooler || f.fan) ? "La de la salida (" + esc(((h.areas || {})[roomOf(f.heater || f.cooler || f.fan)] || {}).name || "") + ")" : "Sin estancia"}</option>` + areas.map(([v, l]) => `<option value="${esc(v)}" ${v === f.room ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label></div>
        <div class="row" style="margin-top:14px"><button class="btn pri" data-act="vtcreate" ${V.busy ? "disabled" : ""}>${V.busy ? "Creando…" : "Crear termostato virtual"}</button></div></div>`;
  }
  /* ---------- Termostatos mixtos: varios equipos (suelo, radiadores, fancoil) con una sola temperatura ---------- */
  _mxNew() { return { name: "", sensors: [], q: "", humidity: "", room: "", theat: 21, tcool: 24, min: 10, max: 30, dew: { on: true, margin: 2, min: 18, sensor: "" }, equip: [this._mxEq("floor")] }; }
  _mxEq(kind) {
    const k = MX_KINDS[kind];
    return { kind, name: k.label, modes: [...k.modes], heater: "", cooler: "", cold: k.tol, hot: k.tol, cycle: k.cycle, dew: !!k.dew, fan: { type: "none", entity: "", n: 3, relays: {}, map: {}, preset: false, band: 1 } };
  }
  _mxState() { return (this._mx = this._mx || { f: this._mxNew(), edit: null, busy: false }); }
  /** Rellena el formulario con un termostato mixto ya creado, para editarlo. */
  _mxFromItem(it) {
    const f = this._mxNew();
    Object.assign(f, { name: it.name, sensors: [...it.sensors], humidity: it.humidity || "", theat: it.target_heat, tcool: it.target_cool, min: it.min_temp, max: it.max_temp });
    f.room = ((this._cfg && this._cfg.rooms) || {})[it.climate] || "";
    const dw = it.dew || {};
    f.dew = { on: dw.enabled !== false, margin: dw.margin ?? 2, min: dw.min_surface ?? 18, sensor: dw.surface_sensor || "" };
    f.equip = it.equipment.map((e) => {
      const q = this._mxEq(e.kind), fan = e.fan || { type: "none" }, keys = Object.keys(fan.map || fan.relays || {}).filter((k) => /^[1-5]$/.test(k));
      return { ...q, id: e.id, name: e.name, modes: [...e.modes], heater: e.heater || "", cooler: e.cooler || "", cold: e.cold_tolerance, hot: e.hot_tolerance, cycle: e.min_cycle_s, dew: !!e.dew_guard,
        fan: { ...q.fan, type: fan.type, entity: fan.entity || "", n: fan.type === "fan" && !fan.map ? fan.speeds || 3 : keys.length || 3, relays: { ...(fan.relays || {}) },
          map: Object.fromEntries(Object.entries(fan.map || {}).map(([k, v]) => [k, String(v)])), preset: fan.type === "fan" && !!fan.map, band: fan.auto_band || 1 } };
    });
    return f;
  }
  /** Lo que se manda al servidor para el control del ventilador, según cómo esté conectado. */
  _mxFanPayload(F) {
    const n = Number(F.n) || 3, ks = Array.from({ length: n }, (_, i) => String(i + 1));
    if (F.type === "none") return { type: "none" };
    const o = { type: F.type, auto_band: Number(F.band) || 1 };
    if (F.type === "relays") { o.relays = {}; ks.forEach((k) => { if (F.relays[k]) o.relays[k] = F.relays[k]; }); return o; }
    o.entity = F.entity;
    if (F.type === "switch") return o;
    const pick = (keys) => Object.fromEntries(keys.filter((k) => F.map[k] !== undefined && F.map[k] !== "").map((k) => [k, F.type === "number" ? Number(F.map[k]) : F.map[k]]));
    if (F.type === "fan") { if (F.preset) o.map = pick([...ks, "auto"]); else o.speeds = n; return o; }
    o.map = pick(["off", ...ks, "auto"]);
    return o;
  }
  _mxPayload(f) {
    const msg = { name: f.name.trim(), sensors: f.sensors, min_temp: Number(f.min), max_temp: Number(f.max), target_heat: Number(f.theat), target_cool: Number(f.tcool), step: "0.5",
      equipment: f.equip.map((e) => {
        const o = { kind: e.kind, name: (e.name || "").trim() || MX_KINDS[e.kind].label, modes: e.modes, cold_tolerance: Number(e.cold), hot_tolerance: Number(e.hot), min_cycle_s: Number(e.cycle), dew_guard: !!e.dew };
        if (e.id) o.id = e.id;
        if (e.heater) o.heater = e.heater;
        if (e.cooler) o.cooler = e.cooler;
        if (MX_KINDS[e.kind].fan) o.fan = this._mxFanPayload(e.fan);
        return o;
      }) };
    if (f.humidity) msg.humidity = f.humidity;
    msg.dew = { enabled: !!f.dew.on, margin: Number(f.dew.margin), min_surface: Number(f.dew.min) };
    if (f.dew.sensor) msg.dew.surface_sensor = f.dew.sensor;
    return msg;
  }
  _mxSetPath(t) {
    const path = t.dataset.p.split("."); let o = this._mxState().f;
    while (path.length > 1) { const k = path.shift(); o = o[k] = o[k] || {}; }
    let v = t.type === "checkbox" ? t.checked : t.value;
    if (t.dataset.t === "num") v = v === "" ? "" : Number(v);
    o[path[0]] = v;
    if (/\.fan\.entity$/.test(t.dataset.p)) this._mxSuggest(t.dataset.p);
    if (t.dataset.r) this._mxRefresh();
  }
  /** Al elegir el selector (o climate, o ventilador con modos) rellena el emparejamiento velocidad → opción a partir de sus opciones, sin repintar. */
  _mxSuggest(p) {
    const i = +p.split(".")[1], F = this._mxState().f.equip[i].fan, a = ((this._hass.states[F.entity] || {}).attributes) || {};
    const opts = F.type === "select" ? a.options : F.type === "climate" ? a.fan_modes : F.type === "fan" && F.preset ? a.preset_modes : null;
    if (!opts || !opts.length || Object.keys(F.map).length) return;
    const map = mxGuess(opts.map(String), Number(F.n) || 3);
    if (F.type === "fan") delete map.off;           // un ventilador se apaga con turn_off, no con un modo
    F.map = map;
    for (const [k, v] of Object.entries(map)) { const n = this.shadowRoot.querySelector(`[data-p="equip.${i}.fan.map.${k}"]`); if (n) n.value = v; }
    const dl = this.shadowRoot.querySelector(`#mx-o${i}`); if (dl) dl.innerHTML = opts.map((o) => `<option value="${esc(String(o))}"></option>`).join("");
    if (Object.keys(map).length) this._flash("He propuesto los valores a partir de las opciones del equipo: revísalos.");
  }
  _mxRefresh() {
    const el = this.shadowRoot && this.shadowRoot.querySelector(".mx"); if (!el) return;
    const ae = this.shadowRoot.activeElement, key = ae && ae.dataset && (ae.dataset.p || ae.dataset.act), pos = ae && ae.selectionStart;
    el.innerHTML = this._mxHtml();
    if (key) { const n = el.querySelector(`[data-p="${key}"],[data-act="${key}"]`); if (n) { n.focus(); if (pos != null && n.setSelectionRange) try { n.setSelectionRange(pos, pos); } catch (_) {} } }
  }
  _mxEdit(vtId) {
    const it = this._vtState().list.find((x) => x.id === vtId && x.engine === "mixed"); if (!it) return;
    const M = this._mxState(); M.edit = it.id; M.f = this._mxFromItem(it); this._mxRefresh();
    const el = this.shadowRoot.querySelector(".mx"); if (el && el.scrollIntoView) el.scrollIntoView({ block: "start" });
  }
  async _mxSave() {
    const M = this._mxState(), f = M.f;
    if (M.busy) return;
    if (!f.name.trim()) { this._flash("Ponle un nombre"); return; }
    if (!f.sensors.length) { this._flash("Elige al menos una sonda"); return; }
    if (!(Number(f.min) < Number(f.max))) { this._flash("La mínima debe ser menor que la máxima"); return; }
    M.busy = true; this._mxRefresh();
    const first = f.equip.map((q) => q.heater || q.cooler).find(Boolean), room = f.room || (first ? this._vtRoomOf(first) : "");
    try {
      const msg = { ...this._mxPayload(f), type: M.edit ? "casa_panel/mixed_update" : "casa_panel/mixed_create" };
      if (M.edit) msg.mx_id = M.edit;
      if (room) msg.room = room;
      const r = await this._hass.callWS(msg);
      this._vtApplyCfg(r.climate, r.name, room);
      this._flash(M.edit ? `«${r.name}» actualizado.` : `«${r.name}» creado y apagado: enciende cada equipo desde su tarjeta.`);
      M.edit = null; M.f = this._mxNew();
    } catch (e) { this._flash("No se pudo guardar: " + (e.message || e.code || "error")); }
    M.busy = false; this._mxRefresh(); this._vtLoad();
  }
  async _mxSet(id, patch) {
    try { await this._hass.callWS({ type: "casa_panel/mixed_set", entity: id, ...patch }); }
    catch (e) { this._flash(e.message || "No se pudo cambiar"); }
  }
  /** Sube o baja la consigna de calefacción o de refrigeración de un termostato mixto. */
  _mxStep(id, mode, dir) {
    const a = (this._hass.states[id] || {}).attributes; if (!a || !a.equipment || !a.equipment.length) return;
    const key = mode === "cool" ? "target_cool" : "target_heat", step = Math.max(0.5, Number(a.target_temp_step) || 0);
    let next = Math.round((Number(a[key]) + step * dir) * 10) / 10;
    if (Number.isFinite(a.min_temp)) next = Math.max(a.min_temp, next);
    if (Number.isFinite(a.max_temp)) next = Math.min(a.max_temp, next);
    if (next === Number(a[key])) { this._flash(`Límite del termostato: ${next}°`); return; }
    this._mxSet(id, { equipment: a.equipment[0].id, [key]: next });
  }
  /** Tarjeta del usuario: consigna y, por cada equipo, interruptor, modo y velocidad. */
  _mxCardHtml(id, a) {
    const e = esc(id), eqs = a.equipment || [], STAT = { heating: "Calentando", cooling: "Enfriando", fan: "Ventilando", idle: "En reposo" }, SPD = { off: "Off", auto: "Auto" };
    const inUse = new Set(eqs.filter((q) => q.on && (q.mode === "heat" || q.mode === "cool")).map((q) => q.mode));
    const stp = (label, m, val) => `<div><div class="mxcap" style="margin-top:0;text-align:center">${label}</div><div class="stepper"><button data-act="mxtemp" data-m="${m}" data-d="-1" data-id="${e}" aria-label="Bajar ${label.toLowerCase()}">−</button><span class="set">${Number(val).toFixed(1).replace(".", ",")}°</span><button data-act="mxtemp" data-m="${m}" data-d="1" data-id="${e}" aria-label="Subir ${label.toLowerCase()}">+</button></div></div>`;
    let h = inUse.size === 2 ? `<div class="mxtg">${stp("Calefacción", "heat", a.target_heat)}${stp("Refrigeración", "cool", a.target_cool)}</div>`
      : a.temperature != null ? `<div class="stepper"><button data-act="temp" data-d="-1" data-id="${e}" aria-label="Bajar">−</button><span class="set">${Number(a.temperature).toFixed(1).replace(".", ",")}°</span><button data-act="temp" data-d="1" data-id="${e}" aria-label="Subir">+</button></div><div class="cap">Consigna</div>` : "";
    h += eqs.map((q) => {
      const at = `data-id="${e}" data-eq="${esc(q.id)}"`, nm = esc(q.name);
      const stat = q.on ? STAT[q.action] || "" : "Apagado";
      const modes = q.on && q.modes.length > 1 ? `<div class="mxcap">Modo ${nm}</div><div class="mxseg" role="group" aria-label="Modo ${nm}">${q.modes.map((m) => `<button class="${q.mode === m ? "on " + m : ""}" data-act="mxmode" ${at} data-m="${m}" aria-pressed="${q.mode === m}">${MX_MODES[m]}</button>`).join("")}</div>` : "";
      const spd = q.on && q.speeds.length ? `<div class="mxcap">Velocidad ${nm}</div><div class="mxseg" role="group" aria-label="Velocidad ${nm}">${q.speeds.map((s) => `<button class="${q.speed === s ? "on" : ""}" data-act="mxspeed" ${at} data-s="${s}" aria-pressed="${q.speed === s}">${SPD[s] || s}</button>`).join("")}</div>` : "";
      return `<div class="mxeq"><div class="mxhead"><b title="${nm}">${nm}</b><span class="mxstat">${stat}</span><button class="mxsw ${q.on ? "on" : ""}" role="switch" aria-checked="${q.on}" aria-label="${nm}" data-act="mxon" ${at} data-v="${q.on ? 0 : 1}"></button></div>${modes}${spd}</div>`;
    }).join("");
    if (a.problem) h += `<div class="warn" style="margin-top:10px;font-size:13px">${esc(a.problem)}</div>`;
    return h + `<div class="chips" style="justify-content:center"><button class="btn sm" data-act="hvac" data-m="off" data-id="${e}">Apagar todo</button></div>`;
  }
  /** Asistente del Instalador: crear y editar termostatos mixtos. */
  _mxHtml() {
    const M = this._mxState(), f = M.f, h = this._hass, st = h.states || {}, V = this._vtState();
    const nm = (id) => (st[id] && st[id].attributes && st[id].attributes.friendly_name) || id;
    const by = (re, ok) => Object.keys(st).filter((id) => re.test(id) && (!ok || ok(st[id]))).map((id) => [id, nm(id)]).sort((a, b) => a[1].localeCompare(b[1], "es"));
    const dl = (name, arr) => `<datalist id="${name}">${arr.map(([i, n]) => `<option value="${esc(i)}">${esc(n)}</option>`).join("")}</datalist>`;
    const fld = "font:inherit;font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit";
    const small = "letter-spacing:0;text-transform:none;font-size:12.5px;opacity:.8";
    const areas = Object.entries(h.areas || {}).map(([id, a]) => [id, a.name]).sort((a, b) => a[1].localeCompare(b[1], "es"));
    const probes = by(/^sensor\./, (s) => s.attributes.device_class === "temperature" || (!s.attributes.device_class && ["°C", "°F", "K"].includes(s.attributes.unit_of_measurement)));
    const pq = (f.q || "").toLowerCase(), pShow = probes.filter(([i, n]) => f.sensors.includes(i) || !pq || (n + i).toLowerCase().includes(pq)).slice(0, 60);
    const inp = (p, v, extra = "", st2 = "") => `<input data-act="mxset" data-p="${p}" value="${esc(v ?? "")}" ${extra} style="${fld};${st2}">`;
    const ent = (p, v, list, ph) => inp(p, v, `list="${list}" placeholder="${esc(ph)}" autocomplete="off" spellcheck="false"`, "width:100%;box-sizing:border-box");
    const num = (p, v, min, max, step, w = "90px") => inp(p, v, `type="number" data-t="num" min="${min}" max="${max}" step="${step}"`, `width:${w}`);
    const optionsOf = (id, key) => ((st[id] && st[id].attributes && st[id].attributes[key]) || []).map(String);
    const mapRows = (p, F, keys, listId) => keys.map((k) => `<label class="fld" style="margin:0">${k === "off" ? "Apagado" : k === "auto" ? "Auto (si el equipo lo tiene)" : "Velocidad " + k}${inp(`${p}.map.${k}`, F.map[k] ?? "", `list="${listId}" autocomplete="off"${F.type === "number" ? ' type="number" step="any" data-t="none"' : ""}`, "width:150px")}</label>`).join("");
    const speedsN = (p, F) => `<label class="fld" style="margin:0">Velocidades<select data-act="mxset" data-p="${p}.n" data-t="num" data-r="1" style="${fld}">${[1, 2, 3, 4, 5].map((n) => `<option value="${n}" ${Number(F.n) === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>`;
    const fanHtml = (q, i) => {
      const F = q.fan, p = `equip.${i}.fan`, n = Number(F.n) || 3, ks = Array.from({ length: n }, (_, j) => String(j + 1)), lid = `mx-o${i}`;
      let body = "";
      if (F.type === "relays") body = `<div class="mxrow">${speedsN(p, F)}</div><div class="mxrow">${ks.map((k) => `<label class="fld" style="margin:0;flex:1;min-width:200px">Relé de la velocidad ${k}${ent(`${p}.relays.${k}`, F.relays[k], "mx-sw", "Elige un relé…")}</label>`).join("")}</div>`;
      else if (F.type === "switch") body = `<label class="fld" style="margin-top:8px">Relé del ventilador${ent(`${p}.entity`, F.entity, "mx-sw", "Elige un relé…")}</label>`;
      else if (F.type === "select" || F.type === "number" || F.type === "climate") {
        const list = { select: "mx-sel", number: "mx-num", climate: "mx-cl" }[F.type], opts = F.type === "select" ? optionsOf(F.entity, "options") : F.type === "climate" ? optionsOf(F.entity, "fan_modes") : [];
        body = `<label class="fld" style="margin-top:8px">Entidad${ent(`${p}.entity`, F.entity, list, "Elige la entidad…")}</label><div class="mxrow">${speedsN(p, F)}</div>
          <datalist id="${lid}">${opts.map((o) => `<option value="${esc(o)}"></option>`).join("")}</datalist><div class="mxrow">${mapRows(p, F, ["off", ...ks, "auto"], lid)}</div>
          <span style="${small}">${F.type === "number" ? "Escribe el número que hay que mandar para cada velocidad." : "Escribe, o elige de la lista, el valor que corresponde a cada velocidad."} «Auto» solo si el propio equipo tiene ese modo; si lo dejas vacío, el panel elige la velocidad según lo lejos que esté la temperatura de la consigna.</span>`;
      } else if (F.type === "fan") {
        const presets = optionsOf(F.entity, "preset_modes");
        body = `<label class="fld" style="margin-top:8px">Entidad${ent(`${p}.entity`, F.entity, "mx-fan", "Elige el ventilador…")}</label><div class="mxrow">${speedsN(p, F)}
          <label style="display:flex;gap:6px;align-items:center;${small};cursor:pointer"><input type="checkbox" data-act="mxset" data-p="${p}.preset" data-r="1" ${F.preset ? "checked" : ""} style="width:auto;margin:0"> Usar sus modos predefinidos</label></div>
          ${F.preset ? `<datalist id="${lid}">${presets.map((o) => `<option value="${esc(o)}"></option>`).join("")}</datalist><div class="mxrow">${mapRows(p, F, [...ks, "auto"], lid)}</div>` : `<span style="${small}">Reparte el porcentaje por igual entre las velocidades.</span>`}`;
      }
      return `<div class="fld" style="margin-top:10px">Control del ventilador
        <select data-act="mxfantype" data-i="${i}" style="${fld}">${MX_FANS.map(([v, l]) => `<option value="${v}" ${F.type === v ? "selected" : ""}>${l}</option>`).join("")}</select>
        ${F.type !== "none" ? `<span style="${small}">${MX_HELP[F.type]}</span>` : ""}${body}
        ${F.type !== "none" ? `<div class="mxrow"><label class="fld" style="margin:0">Banda del modo automático (°)${num(`${p}.band`, F.band, 0.2, 5, 0.1)}</label><span style="${small};align-self:flex-end">Una velocidad más cada vez que la temperatura se aleja esta cantidad de la consigna.</span></div>` : ""}</div>`;
    };
    const eqHtml = (q, i) => {
      const k = MX_KINDS[q.kind], has = (m) => q.modes.includes(m), fan = k.fan;
      return `<div class="mxeq"><div class="row" style="gap:8px;flex-wrap:wrap"><b>${esc(k.label)}</b><span class="sp"></span>
          <input data-act="mxset" data-p="equip.${i}.name" value="${esc(q.name)}" maxlength="40" aria-label="Nombre del equipo" style="${fld};width:180px">
          ${f.equip.length > 1 ? `<button class="btn sm" data-act="mxdeleq" data-i="${i}">Quitar</button>` : ""}</div>
        ${k.modes.length > 1 ? `<div class="row" style="gap:16px;flex-wrap:wrap;margin-top:8px">${k.modes.map((m) => `<label style="display:flex;gap:6px;align-items:center;justify-content:flex-start;letter-spacing:0;text-transform:none;font-size:14px;color:inherit;margin:0;cursor:pointer"><input type="checkbox" data-act="mxmodeck" data-i="${i}" data-m="${m}" ${has(m) ? "checked" : ""} style="width:auto;flex:none;margin:0;padding:0"> ${MX_MODES[m]}</label>`).join("")}</div>` : ""}
        ${has("cool") ? `<label style="display:flex;gap:6px;align-items:center;justify-content:flex-start;${small};cursor:pointer;margin:8px 0 0"><input type="checkbox" data-act="mxset" data-p="equip.${i}.dew" data-r="1" ${q.dew ? "checked" : ""} style="width:auto;margin:0"> Proteger contra condensación: no refrigera si el punto de rocío se acerca a la temperatura del agua</label>` : ""}
        <div class="mxrow">
          ${has("heat") || has("cool") ? `<label class="fld" style="margin:0;flex:1;min-width:220px">${has("heat") ? "Válvula o relé de calefacción" : "Válvula o relé de refrigeración"}${ent(`equip.${i}.${has("heat") ? "heater" : "cooler"}`, has("heat") ? q.heater : q.cooler, "mx-sw", "Elige una…")}</label>` : ""}
          ${has("heat") && has("cool") ? `<label class="fld" style="margin:0;flex:1;min-width:220px">Válvula o relé de refrigeración${ent(`equip.${i}.cooler`, q.cooler, "mx-sw", "La misma que calefacción (dos tubos)")}</label>` : ""}</div>
        ${fan ? fanHtml(q, i) : ""}
        <div class="mxrow"><label class="fld" style="margin:0">Tolerancia al frío (°)${num(`equip.${i}.cold`, q.cold, 0, 5, 0.1)}</label><label class="fld" style="margin:0">Tolerancia al calor (°)${num(`equip.${i}.hot`, q.hot, 0, 5, 0.1)}</label>
          <label class="fld" style="margin:0">Ciclo mínimo<select data-act="mxset" data-p="equip.${i}.cycle" data-t="num" style="${fld}">${[[0, "Sin límite"], [60, "1 min"], [180, "3 min"], [300, "5 min"], [600, "10 min"], [900, "15 min"]].map(([v, l]) => `<option value="${v}" ${Number(q.cycle) === v ? "selected" : ""}>${l}</option>`).join("")}</select></label></div></div>`;
    };
    const mixed = V.list.filter((v) => v.engine === "mixed");
    const rows = mixed.map((v) => `<div class="rrow"><span class="dot ${v.state !== "unavailable" ? "ok" : "todo"}"></span><div class="rn">${esc(v.name)} <span class="pill">${v.equipment.map((q) => esc(q.name)).join(" + ")}</span>
        <small>${v.sensors.length > 1 ? `media de ${v.sensors.length} sondas` : esc(nm(v.sensors[0]))}${v.state !== "unavailable" ? "" : " · no disponible"}</small></div>
        <button class="btn sm" data-act="mxedit" data-vt="${esc(v.id)}">Editar</button><button class="btn sm" data-act="mxdel" data-vt="${esc(v.id)}">Eliminar</button></div>`).join("");
    const addBtns = Object.entries(MX_KINDS).map(([k, d]) => `<button class="btn sm" data-act="mxaddeq" data-k="${k}" ${f.equip.length >= 4 ? "disabled" : ""}>＋ ${d.label}</button>`).join("");
    return `<div class="mxw"><p class="muted" style="margin:0 0 10px">Un único termostato que gobierna varios equipos con la misma temperatura y consigna: suelo radiante, radiadores y fancoil, cada uno con su interruptor, su modo y sus propias válvulas. El fancoil admite varias formas de controlar la velocidad. Nace apagado: no activa nada hasta que enciendas cada equipo desde su tarjeta.</p>
      ${rows ? `<div class="card" style="margin-bottom:12px">${rows}</div>` : ""}
      <div class="card"><div style="font-weight:600;margin-bottom:10px">${M.edit ? "Editar termostato mixto" : "Nuevo termostato mixto"}</div>
        <label class="fld">Nombre${inp("name", f.name, 'maxlength="60" placeholder="p. ej. Comedor"', "width:100%;box-sizing:border-box")}</label>
        <div class="fld">Sondas de temperatura (${f.sensors.length} elegida${f.sensors.length === 1 ? "" : "s"}${f.sensors.length > 1 ? " · se usará la media" : ""})
          <input data-act="mxq" value="${esc(f.q)}" placeholder="Buscar sonda… (${probes.length})" style="${fld}">
          <div style="max-height:180px;overflow:auto;display:flex;flex-direction:column;gap:2px;border:1px solid var(--b);border-radius:8px;padding:6px 8px">
            ${pShow.length ? pShow.map(([i, n]) => `<label style="display:flex;gap:8px;align-items:center;justify-content:flex-start;font-size:14px;letter-spacing:0;text-transform:none;color:inherit;cursor:pointer;margin:0"><input type="checkbox" data-act="mxsensor" data-id="${esc(i)}" ${f.sensors.includes(i) ? "checked" : ""} style="width:auto;flex:none;margin:0;padding:0"> ${esc(n)}</label>`).join("") : `<span class="muted">No hay sondas de temperatura.</span>`}</div></div>
        <label class="fld">Sonda de humedad${f.equip.some((q) => q.dew && q.modes.includes("cool")) && f.dew.on ? " (necesaria para proteger contra condensación)" : " (opcional)"}${ent("humidity", f.humidity, "mx-hum", "Ninguna")}</label>
        ${f.equip.some((q) => q.dew && q.modes.includes("cool")) ? `<div class="mxeq" style="margin-top:6px"><div style="font-weight:600">Condensación</div>
          <label style="display:flex;gap:6px;align-items:center;justify-content:flex-start;letter-spacing:0;text-transform:none;font-size:14px;color:inherit;margin:6px 0;cursor:pointer"><input type="checkbox" data-act="mxset" data-p="dew.on" data-r="1" ${f.dew.on ? "checked" : ""} style="width:auto;margin:0"> Bloquear la refrigeración si hay riesgo de condensación (recomendado)</label>
          ${f.dew.on ? `<div class="mxrow"><label class="fld" style="margin:0">Margen sobre el punto de rocío (°)${num("dew.margin", f.dew.margin, 0.5, 6, 0.5)}</label>
            <label class="fld" style="margin:0">Temperatura mínima del agua (°)${num("dew.min", f.dew.min, 8, 30, 0.5)}</label>
            <label class="fld" style="margin:0;flex:1;min-width:220px">Sonda del agua o del suelo (opcional)${ent("dew.sensor", f.dew.sensor, "mx-cold", "Ninguna: se usa la temperatura mínima")}</label></div>
          <span style="${small}">Se bloquea cuando el punto de rocío más el margen alcanza esa temperatura. Si hay sonda se usa su lectura; si no, la mínima que indicas. Sin lectura de humedad no se refrigera.</span>` : `<span style="${small}">Sin protección: el suelo puede enfriarse por debajo del punto de rocío y condensar.</span>`}</div>` : ""}
        <div class="row" style="flex-wrap:wrap;gap:10px;margin-top:6px">
          <label class="fld" style="margin:0">Consigna calefacción (°)${num("theat", f.theat, 0, 45, 0.5)}</label><label class="fld" style="margin:0">Consigna refrigeración (°)${num("tcool", f.tcool, 0, 45, 0.5)}</label>
          <label class="fld" style="margin:0">Mínima (°)${num("min", f.min, 0, 40, 0.5, "80px")}</label><label class="fld" style="margin:0">Máxima (°)${num("max", f.max, 5, 45, 0.5, "80px")}</label>
          <label class="fld" style="margin:0">Estancia<select data-act="mxset" data-p="room" style="${fld}"><option value="">La de sus salidas</option>${areas.map(([v, l]) => `<option value="${esc(v)}" ${v === f.room ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label></div>
        <div style="font-weight:600;margin:16px 0 0">Equipos (${f.equip.length} de 4)</div>${f.equip.map(eqHtml).join("")}
        <div class="row" style="gap:8px;flex-wrap:wrap;margin-top:12px">${addBtns}</div>
        <div class="row" style="margin-top:14px;gap:8px"><button class="btn pri" data-act="mxcreate" ${M.busy ? "disabled" : ""}>${M.busy ? "Guardando…" : M.edit ? "Guardar cambios" : "Crear termostato mixto"}</button>${M.edit ? `<button class="btn" data-act="mxcancel">Cancelar</button>` : ""}</div></div>
      ${dl("mx-cold", probes)}${dl("mx-sw", by(/^(switch|input_boolean|light|valve)\./))}${dl("mx-sel", by(/^(select|input_select)\./))}${dl("mx-num", by(/^(number|input_number)\./))}${dl("mx-fan", by(/^fan\./))}${dl("mx-cl", by(/^climate\./))}${dl("mx-hum", by(/^sensor\./, (s) => s.attributes.device_class === "humidity"))}</div>`;
  }
  _vtRoomOf(id) {
    const h = this._hass, e = (h.entities || {})[id], d = e && e.device_id && (h.devices || {})[e.device_id];
    return (e && e.area_id) || (d && d.area_id) || "";
  }
  /** Refleja en el panel el nombre/estancia que el servidor acaba de guardar para un termostato virtual. */
  _vtApplyCfg(climate, name, room) {
    for (const c of [this._cfg, this._draft]) {
      if (!c) continue;
      c.names = { ...(c.names || {}) }; c.rooms = { ...(c.rooms || {}) };
      if (name) { c.names[climate] = name; if (room) c.rooms[climate] = room; }
      else { delete c.names[climate]; delete c.rooms[climate]; }
    }
  }
  async _vtCreate() {
    const V = this._vtState(), f = V.f;
    if (V.busy) return;
    if (!f.name.trim()) { this._flash("Ponle un nombre"); return; }
    if (!f.modes.length) { this._flash("Elige al menos un modo"); return; }
    if (f.modes.includes("heat") && !f.heater) { this._flash("Elige la salida de calefacción"); return; }
    if (f.modes.includes("cool") && !f.cooler && !(f.modes.includes("heat") && f.heater)) { this._flash("Elige la salida de refrigeración"); return; }
    if (f.modes.includes("fan_only") && !f.fan) { this._flash("Elige la salida del ventilador"); return; }
    if (f.fan && [f.heater, f.cooler].includes(f.fan)) { this._flash("El ventilador debe ser una salida distinta de las válvulas"); return; }
    if (!f.sensors.length) { this._flash("Elige al menos una sonda"); return; }
    if (f.kind === "floor" && f.modes.includes("cool") && f.dewOn && !f.humidity) { this._flash("Elige la sonda de humedad o desactiva la protección contra condensación"); return; }
    if (!(Number(f.min) < Number(f.max))) { this._flash("La mínima debe ser menor que la máxima"); return; }
    for (const [m, v, n] of [["heat", f.theat, "calefacción"], ["cool", f.tcool, "refrigeración"]]) {
      if (f.modes.includes(m) && !(Number(v) >= Number(f.min) && Number(v) <= Number(f.max))) { this._flash(`La consigna de ${n} debe estar entre la mínima y la máxima`); return; }
    }
    V.busy = true; this._vtRefresh();
    const room = f.room || this._vtRoomOf(f.heater || f.cooler || f.fan);
    try {
      const msg = { type: "casa_panel/vt_create", name: f.name.trim(), kind: f.kind, modes: f.modes, sensors: f.sensors, cold_tolerance: Number(f.cold), hot_tolerance: Number(f.hot),
        min_cycle_s: f.cycle, target_heat: Number(f.theat), target_cool: Number(f.tcool), min_temp: Number(f.min), max_temp: Number(f.max), step: "0.5" };
      if (f.modes.includes("heat")) msg.heater = f.heater;
      if (f.modes.includes("cool") && f.cooler) msg.cooler = f.cooler;
      if (f.modes.includes("cool") && !f.modes.includes("heat")) msg.cooler = f.cooler;
      if (f.modes.includes("fan_only")) msg.fan = f.fan;
      if (f.kind === "floor" && f.modes.includes("cool")) {
        msg.dew = { enabled: !!f.dewOn, margin: Number(f.dewMargin), min_surface: Number(f.dewMin) };
        if (f.dewSensor) msg.dew.surface_sensor = f.dewSensor;
        if (f.humidity) msg.humidity = f.humidity;
      }
      if (room) msg.room = room;
      const r = await this._hass.callWS(msg);
      this._vtApplyCfg(r.climate, r.name, room);
      // Se añade a la lista al instante con lo que devuelve el servidor, sin esperar a otra lectura.
      V.list = [...V.list.filter((x) => x.id !== r.id), { ...r, config: undefined }];
      const where = room ? ((this._hass.areas || {})[room] || {}).name || "su estancia" : "Otros dispositivos";
      this._flash(`«${r.name}» creado y apagado. Lo encuentras en Clima › ${where}.`);
      V.f = { ...V.f, name: "", heater: "", cooler: "", fan: "", sensors: [], q: "", qh: "" };  // se conserva el tipo y sus valores para crear otro igual
    } catch (e) { this._flash("No se pudo crear: " + (e.message || e.code || "error")); }
    V.busy = false; V.loaded = true; this._vtRefresh();
    this._vtLoad();
  }
  async _vtDelete(id) {
    const V = this._vtState(), v = V.list.find((x) => x.id === id); if (!v) return;
    if (!confirm(`¿Eliminar el termostato virtual «${v.name}»?${v.helper_entry_id ? " También se elimina su media de sondas." : ""}`)) return;
    try {
      await this._hass.callWS({ type: "casa_panel/vt_delete", vt_id: id });
      this._vtApplyCfg(v.climate, null);
      V.list = V.list.filter((x) => x.id !== id);
      this._flash(`«${v.name}» eliminado`);
    } catch (e) { this._flash("No se pudo eliminar: " + (e.message || e.code || "error")); }
    this._vtRefresh(); this._vtLoad();
  }

  /* ---------- Z-Wave (alta guiada, nodos, añadir y quitar dispositivos) ---------- */
  _zwSync() {
    const want = this._admin && this._view === "instalador" && this._itab === "zwave";
    if (want && !this._zwState) this._zwStart();
    else if (!want && this._zwState) this._zwStop();
  }
  _zwStart() {
    const S = (this._zwState = { st: null, entry: null, net: null, rows: [], err: null, netErr: null, timer: null, op: null, unsub: null, strat: 0 });
    this._zwLoad(S);
  }
  _zwStop() {
    const S = this._zwState; if (!S) return;
    this._zwState = null; clearTimeout(S.timer);
    if (S.unsub) { try { S.unsub(); } catch (e) { /* ya cerrada */ } }
    // Si se sale con el modo de emparejamiento abierto, se cierra para no dejar la red esperando.
    if (S.op && S.op.entry && ["starting", "listening", "grant", "pin", "found"].includes(S.op.s.phase) && S.op.kind !== "remove")
      this._hass.callWS({ type: S.op.kind === "include" ? "zwave_js/stop_inclusion" : "zwave_js/stop_exclusion", entry_id: S.op.entry }).catch(() => {});
  }
  async _zwLoad(S) {
    try {
      S.st = await this._hass.callWS({ type: "casa_panel/zwave_status" }); S.err = null;
      S.entry = (S.st.entries || [])[0] || null;
      if (S.entry && S.entry.state === "loaded") await this._zwNetwork(S, S.entry.entry_id);
      else { S.net = null; S.rows = []; }
    } catch (e) { S.err = "No se pudo consultar Z-Wave: " + (e.message || e.code || "error"); }
    if (this._zwState !== S) return;
    this._zwRefresh(true);
    clearTimeout(S.timer);
    const sub = S.st && S.st.setup && S.st.setup.state;
    if (sub === "installing" || sub === "starting" || (S.entry && S.entry.state === "setup_in_progress")) S.timer = setTimeout(() => this._zwLoad(S), 3000);
  }
  /* «Actualizar»: vuelve a leer la red y lo dice, porque si nada ha cambiado el botón parecería muerto. */
  async _zwReload() {
    const S = this._zwState; if (!S || S.reloading) return;
    S.reloading = true; this._zwRefresh(true);
    await Promise.all([this._zwLoad(S), new Promise((r) => setTimeout(r, 500))]);
    if (this._zwState !== S) return;
    S.reloading = false; this._zwRefresh(true);
    const n = S.rows.length;
    this._flash(S.err || (S.net ? `Red actualizada: ${n} nodo${n === 1 ? "" : "s"}` : S.netErr || "No se pudo leer la red Z-Wave"));
  }
  async _zwNetwork(S, entryId) {
    try {
      const [net, devs] = await Promise.all([
        this._hass.callWS({ type: "zwave_js/network_status", entry_id: entryId }),
        this._hass.callWS({ type: "config/device_registry/list" }),
      ]);
      S.net = net; S.netErr = null;
      S.rows = zwNodeRows(net.controller.nodes, devs, net.controller.home_id);
    } catch (e) { S.net = null; S.rows = []; S.netErr = "No se pudo leer la red Z-Wave: " + (e.message || e.code || "error"); }
  }
  _zwRefresh(force = false) {
    const S = this._zwState; if (!S) return;
    const ae = this.shadowRoot.activeElement;
    if (!force && ae && ae.closest && ae.closest(".zw") && (ae.tagName === "INPUT" || ae.tagName === "SELECT")) return;
    const el = this.shadowRoot.querySelector(".zw"); if (el) el.innerHTML = this._zwHtml();
  }
  async _zwSetup(action, extra) {
    const S = this._zwState; if (!S) return;
    try {
      const r = await this._hass.callWS({ type: "casa_panel/zwave_setup", action, ...(extra || {}) });
      if (r.result === "busy") this._flash("Ya hay un alta en curso");
      else if (r.result === "configured") this._flash("Esta casa ya tiene Z-Wave JS");
      else if (r.result === "not_waiting") this._flash("El asistente ya no espera una respuesta");
      await this._zwLoad(S);
    } catch (e) { this._flash("No se pudo: " + (e.message || e.code || "error")); }
  }
  /* Abre una operación de red (añadir, quitar) y escucha sus eventos hasta que termina o se cancela. */
  async _zwOpen(kind, msg, reducer, retried = false, name = "") {
    const S = this._zwState; if (!S || !S.entry || S.op) return;
    const op = (S.op = { kind, entry: S.entry.entry_id, s: { phase: "starting" }, msg, reducer, name });
    this._zwRefresh(true);
    try {
      S.unsub = await this._hass.connection.subscribeMessage((ev) => {
        if (this._zwState !== S || S.op !== op) return;
        op.s = reducer(op.s, ev);
        this._zwRefresh(true);
        if (["done", "failed", "stopped"].includes(op.s.phase)) this._zwNetwork(S, op.entry).then(() => this._zwState === S && this._zwRefresh());
      }, { ...msg, entry_id: op.entry });
    } catch (e) {
      op.s = { phase: "failed", msg: "No se pudo iniciar: " + (e.message || e.code || "error") };
      this._zwRefresh(true);
    }
    // Si el controlador ya tenía una operación abierta, Home Assistant responde «en curso» sin emitir el evento de inicio.
    if (!retried) setTimeout(() => this._zwStale(S, op), 3000);
  }
  /* Una operación que sigue en «preparando» sin eventos puede ser una anterior a medias (p. ej. tras recargar la página):
     se cierra en el controlador y se repite una sola vez, en vez de dejar la pantalla esperando para siempre. */
  async _zwStale(S, op) {
    if (this._zwState !== S || S.op !== op || op.s.phase !== "starting") return;
    let st;
    try { st = (await this._hass.callWS({ type: "zwave_js/network_status", entry_id: op.entry })).controller.inclusion_state; } catch (e) { return; }
    if (this._zwState !== S || S.op !== op || op.s.phase !== "starting") return;
    if (!(op.kind === "include" ? [1, 3] : [2, 3]).includes(st)) return;   // 1 añadiendo, 2 quitando, 3 ocupado
    if (S.unsub) { try { S.unsub(); } catch (e) { /* ya cerrada */ } S.unsub = null; }
    await this._hass.callWS({ type: op.kind === "include" ? "zwave_js/stop_inclusion" : "zwave_js/stop_exclusion", entry_id: op.entry }).catch(() => {});
    S.op = null;
    await new Promise((r) => setTimeout(r, 800));
    if (this._zwState === S) this._zwOpen(op.kind, op.msg, op.reducer, true, op.name);
  }
  _zwInclude() { this._zwOpen("include", { type: "zwave_js/add_node", inclusion_strategy: this._zwState.strat }, zwInclusion); }
  _zwExclude(name) { this._zwOpen("exclude", { type: "zwave_js/remove_node" }, zwExclusion, false, name || ""); }
  async _zwRemoveFailed(deviceId, name) {
    const S = this._zwState; if (!S || !S.entry || S.op) return;
    if (!confirm(`¿Eliminar «${name}» de la red Z-Wave sin el dispositivo?\n\nSe borra de la red y de Home Assistant sin hablar con él. El controlador solo lo permite si lo da por caído (no responde o quedó a medias); si el dispositivo está bien, es mejor «Quitar» con el propio dispositivo.\n\nSi el dispositivo sigue funcionando, quedará unido a la red anterior hasta que lo restablezcas de fábrica.`)) return;
    const op = (S.op = { kind: "remove", entry: S.entry.entry_id, s: { phase: "listening" }, name });
    this._zwRefresh(true);
    try {
      S.unsub = await this._hass.connection.subscribeMessage((ev) => { if (ev.event === "node removed" && S.op === op) op.s = { phase: "done", nodeId: ev.node && ev.node.node_id }; }, { type: "zwave_js/remove_failed_node", device_id: deviceId });
      if (op.s.phase !== "done") op.s = { phase: "done" };
    } catch (e) { op.s = { phase: "failed", msg: "El controlador no ha dejado eliminarlo (" + (e.message || e.code || "error") + "). Si el dispositivo está bien, usa «Quitar» y activa en él el modo de emparejamiento; si no, restablécelo de fábrica y repite." }; }
    if (this._zwState !== S) return;
    await this._zwNetwork(S, op.entry); this._zwRefresh(true);
  }
  async _zwCancel() {
    const S = this._zwState; if (!S || !S.op) return;
    const op = S.op;
    if (S.unsub) { try { S.unsub(); } catch (e) { /* ya cerrada */ } S.unsub = null; }
    if (op.kind !== "remove") await this._hass.callWS({ type: op.kind === "include" ? "zwave_js/stop_inclusion" : "zwave_js/stop_exclusion", entry_id: op.entry }).catch(() => {});
    S.op = null; await this._zwNetwork(S, op.entry); this._zwRefresh(true);
  }
  async _zwClose() {
    const S = this._zwState; if (!S) return;
    if (S.unsub) { try { S.unsub(); } catch (e) { /* ya cerrada */ } S.unsub = null; }
    S.op = null; this._zwRefresh(true);
  }
  async _zwGrant() {
    const S = this._zwState; if (!S || !S.op) return;
    const classes = [...this.shadowRoot.querySelectorAll(".zw input[data-cls]:checked")].map((i) => parseInt(i.dataset.cls, 10));
    if (!classes.length) { this._flash("Elige al menos una clave de seguridad, o cancela"); return; }
    try { await this._hass.callWS({ type: "zwave_js/grant_security_classes", entry_id: S.op.entry, securityClasses: classes, clientSideAuth: false }); }
    catch (e) { this._flash("No se pudo conceder: " + (e.message || e.code || "error")); }
  }
  async _zwPin() {
    const S = this._zwState; if (!S || !S.op) return;
    const pin = ((this.shadowRoot.querySelector(".zw [data-pin]") || {}).value || "").trim();
    if (!/^\d{5}$/.test(pin)) { this._flash("El PIN son los 5 primeros dígitos de la clave DSK"); return; }
    try { await this._hass.callWS({ type: "zwave_js/validate_dsk_and_enter_pin", entry_id: S.op.entry, pin }); }
    catch (e) { this._flash("No se pudo validar el PIN: " + (e.message || e.code || "error")); }
  }
  async _zwRename() {
    const S = this._zwState; if (!S || !S.op || !S.op.s.device) return;
    const name = ((this.shadowRoot.querySelector(".zw [data-rename]") || {}).value || "").trim();
    if (!name) { this._flash("Ponle un nombre"); return; }
    try { await this._hass.callWS({ type: "config/device_registry/update", device_id: S.op.s.device.id, name_by_user: name }); this._flash("Nombre guardado"); S.op.s.device.name = name; await this._zwNetwork(S, S.op.entry); this._zwRefresh(true); }
    catch (e) { this._flash("No se pudo renombrar: " + (e.message || e.code || "error")); }
  }
  _zwSetupHtml(S) {
    const st = S.st, su = st.setup || {}, regions = st.regions || [];
    if (!st.supervisor) return `<div class="card"><p style="margin:0">Esta instalación no tiene Supervisor (solo Home Assistant OS o Supervised lo incluyen), así que Z-Wave JS debe instalarse a mano desde Ajustes › Dispositivos y servicios.</p></div>`;
    let body;
    if (su.state === "installing" || su.state === "starting") body = `<p class="muted" style="margin:0 0 12px">${esc(su.detail || "Trabajando…")}</p><button class="btn" data-act="zwabort">Cancelar</button>`;
    else if (su.state === "choose") {
      const ad = su.adapters || [];
      body = `<p style="margin:0 0 12px">El complemento ya está instalado. Elige el adaptador Z-Wave USB y la región de radio.</p>
        <div class="row" style="flex-wrap:wrap;margin-bottom:12px"><label class="muted">Adaptador <select data-zwusb style="width:auto">${ad.map((a) => `<option value="${esc(a.path)}">${esc(a.name)}</option>`).join("")}</select></label>
          <label class="muted">Región <select data-zwregion style="width:auto">${regions.map((r) => `<option ${r === st.default_region ? "selected" : ""}>${esc(r)}</option>`).join("")}</select></label></div>
        <div class="row"><button class="btn pri" data-act="zwchoose">Continuar</button><button class="btn" data-act="zwabort">Cancelar</button></div>`;
    } else body = `${su.state === "error" ? `<p class="warn" style="margin:0 0 12px">${esc(su.detail)}</p>` : ""}
      <p style="margin:0 0 12px">Instala el complemento Z-Wave JS y crea una red Z-Wave nueva, con claves de seguridad propias que genera el complemento.</p>
      <p class="muted" style="margin:0 0 12px">Si tu adaptador ya tiene una red con dispositivos emparejados, no lo hagas aquí: restáurala desde Ajustes › Dispositivos y servicios para no perder sus claves.</p>
      <button class="btn pri" data-act="zwstart">${su.state === "error" ? "Reintentar" : "Instalar Z-Wave JS"}</button>`;
    return `${S.err ? `<p class="warn">${esc(S.err)}</p>` : ""}<h2>Z-Wave</h2><div class="card">${body}</div>`;
  }
  _zwOpHtml(S) {
    const op = S.op, s = op.s;
    const stop = `<button class="btn" data-act="zwcancel">Cancelar</button>`, close = `<button class="btn" data-act="zwclose">Cerrar</button>`;
    let t = "", b = "";
    if (op.kind === "remove") {
      t = s.phase === "done" ? `Nodo quitado${s.nodeId ? " (" + s.nodeId + ")" : ""}.` : s.phase === "failed" ? s.msg : `Quitando «${esc(op.name)}»…`;
      b = s.phase === "listening" ? "" : close;
    } else if (op.kind === "exclude") {
      t = { starting: "Preparando… Si no avanza en unos segundos, pulsa Cancelar y vuelve a intentarlo.", listening: `La red espera${op.name ? " para quitar «" + esc(op.name) + "»" : ""}. Activa en el dispositivo el modo de emparejamiento (la misma pulsación que para añadirlo).`, done: `Dispositivo quitado de la red${s.nodeId ? " (nodo " + s.nodeId + ")" : ""}. Si seguía en el panel, desaparecerá solo.`, failed: s.msg, stopped: "Operación cancelada." }[s.phase] || "";
      b = s.phase === "starting" || s.phase === "listening" ? stop : close;
    } else {
      if (s.phase === "starting") { t = `Preparando… <span class="muted">Si no avanza en unos segundos, pulsa Cancelar y vuelve a intentarlo.</span>`; b = stop; }
      else if (s.phase === "listening") { t = "La red espera. Pon el dispositivo en modo de emparejamiento (en la mayoría se pulsa 3 veces su botón). Si pide un código, te lo pediré aquí."; b = stop; }
      else if (s.phase === "grant") {
        const cl = (s.grant && s.grant.classes) || [];
        t = `El dispositivo pide estas claves de seguridad. Déjalas marcadas salvo que sepas lo que haces.
          <div style="margin:10px 0">${cl.map((c) => `<label class="pill" style="cursor:pointer;display:block;margin:6px 0"><input type="checkbox" data-cls="${c}" checked> ${esc((ZW_CLASSES[c] || ["Clave " + c])[0])}${ZW_CLASSES[c] ? ` · <span class="muted">${esc(ZW_CLASSES[c][1])}</span>` : ""}</label>`).join("")}</div>`;
        b = `<button class="btn pri" data-act="zwgrant">Conceder y continuar</button>${stop}`;
      } else if (s.phase === "pin") {
        t = `Escribe los <b>5 primeros dígitos</b> de la clave DSK, impresa en el dispositivo o en su caja.<div class="muted" style="margin:8px 0">DSK: ${esc(s.dsk || "")}</div><input data-pin inputmode="numeric" maxlength="5" placeholder="12345" style="width:8em" aria-label="PIN">`;
        b = `<button class="btn pri" data-act="zwpin">Validar</button>${stop}`;
      } else if (s.phase === "found" || s.phase === "interview") {
        t = `${s.phase === "found" ? "Dispositivo encontrado" : "Dispositivo añadido"}${s.nodeId ? " (nodo " + s.nodeId + ")" : ""}. Configurándolo…${s.stage ? ` <span class="muted">${esc(s.stage)}${s.progress != null ? " · " + esc(s.progress) + "%" : ""}</span>` : ""}${s.low ? `<p class="warn" style="margin:8px 0 0">Se añadió con seguridad reducida${s.lowReason ? ": " + esc(s.lowReason) : ""}. Para cerraduras o alarmas conviene quitarlo y repetirlo.</p>` : ""}`;
        b = s.phase === "found" ? stop : "";
      } else if (s.phase === "done") {
        const d = s.device;
        t = `<b>Dispositivo añadido.</b>${d ? ` ${esc([d.manufacturer, d.model].filter(Boolean).join(" "))}` : ""}<p class="muted" style="margin:8px 0">Ahora aparece en la pestaña Dispositivos: allí le asignas estancia y tipo.</p>
          ${d ? `<div class="row" style="flex-wrap:wrap"><input data-rename value="${esc(d.name || "")}" aria-label="Nombre" style="flex:1;min-width:12em"><button class="btn sm" data-act="zwrename">Guardar nombre</button></div>` : ""}`;
        b = close;
      } else { t = s.phase === "stopped" ? "Emparejamiento cancelado." : esc(s.msg || "No se pudo completar."); b = close; }
    }
    return `<div class="card" style="border-color:var(--accent,var(--b))"><h2 style="margin-top:0">${op.kind === "include" ? "Añadir dispositivo" : op.kind === "exclude" ? "Quitar dispositivo" : "Eliminar nodo"}</h2><div style="margin:0 0 12px">${t}</div>${b ? `<div class="row">${b}</div>` : ""}</div>`;
  }
  _zwHtml() {
    const S = this._zwState;
    if (!S || !S.st) return S && S.err ? `<p class="warn">${esc(S.err)}</p>` : `<p class="muted">Consultando Z-Wave…</p>`;
    const e = S.entry;
    if (!e) return this._zwSetupHtml(S);
    const net = S.net, c = net && net.controller, busy = !!S.op;
    const head = net ? `<div class="rrow"><span class="dot ${net.client.state === "connected" ? "ok" : "todo"}"></span><div class="rn">Red Z-Wave <span class="pill">${net.client.state === "connected" ? "Conectada" : "Sin conexión con el servidor"}</span>
        <small>Red ${esc(((c.home_id >>> 0).toString(16)).toUpperCase().padStart(8, "0"))} · ${S.rows.length} nodo${S.rows.length === 1 ? "" : "s"}${c.firmware_version ? " · firmware " + esc(c.firmware_version) : ""}</small></div>
        <button class="btn sm" data-act="zwreload" ${S.reloading ? "disabled" : ""}>${S.reloading ? "Actualizando…" : "Actualizar"}</button></div>`
      : `<div class="rrow"><span class="dot todo"></span><div class="rn">${e.state === "loaded" ? "No se pudo leer la red" : "La integración Z-Wave JS no está cargada"} <span class="pill">${esc(e.state)}</span><small>${esc(S.netErr || "Comprueba que el complemento Z-Wave JS está en marcha y que el adaptador está conectado.")}</small></div><button class="btn sm" data-act="zwreload" ${S.reloading ? "disabled" : ""}>${S.reloading ? "Comprobando…" : "Reintentar"}</button></div>`;
    const rows = S.rows.map((r) => `<div class="rrow"><span class="dot ${r.tone}"></span><div class="rn">${esc(r.name)} <span class="pill">${esc(r.status)}</span>
        <small>${esc([`Nodo ${r.id}`, r.model, r.controller ? "" : r.security, r.ready || r.controller ? "" : "configurándose"].filter(Boolean).join(" · "))}</small></div>
        ${r.controller ? "" : `<div class="row" style="gap:6px;flex:0 0 auto">${r.deviceId ? `<button class="btn sm ${r.dead ? "pri" : ""}" data-act="zwremfail" data-d="${esc(r.deviceId)}" data-n="${esc(r.name)}" title="Borrarlo de la red sin el dispositivo. El controlador solo lo permite si lo da por caído." ${busy ? "disabled" : ""}>Eliminar</button>` : ""}<button class="btn sm" data-act="zwexcl" data-n="${esc(r.name)}" title="Desemparejarlo con el propio dispositivo (recomendado)" ${busy ? "disabled" : ""}>Quitar</button></div>`}</div>`).join("");
    return `${S.err ? `<p class="warn">${esc(S.err)}</p>` : ""}<h2>Z-Wave</h2><div class="card">${head}</div>
      ${net ? `<h2>Dispositivos de la red</h2>
        ${busy ? this._zwOpHtml(S) : `<div class="card"><div class="row" style="flex-wrap:wrap">
          <label class="muted">Seguridad <select data-act="zwstrat" style="width:auto">${ZW_STRATEGIES.map(([v, l]) => `<option value="${v}" ${v === S.strat ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>
          <button class="btn pri" data-act="zwadd">Añadir dispositivo</button><button class="btn" data-act="zwexcl">Quitar dispositivo</button></div></div>`}
        <div class="card">${rows || `<p class="muted" style="margin:0">La red no tiene nodos.</p>`}</div>
        <p class="muted">Cada nodo tiene «Quitar» (con el propio dispositivo, recomendado) y «Eliminar» (sin él, solo si el controlador lo da por caído). Añadir y quitar usa la propia integración Z-Wave JS de Home Assistant. «Automática» negocia la mayor seguridad que admita el dispositivo; «Sin seguridad» solo para dispositivos que no la necesiten.</p>` : ""}`;
  }

  /* ---------- Servicios (Mosquitto, Zigbee2MQTT, Tailscale) ---------- */
  _svcSync() {
    const want = this._admin && this._view === "instalador" && this._itab === "servicios";
    if (want && !this._svcState) this._svcStart();
    else if (!want && this._svcState) this._svcStop();
  }
  _svcStart() {
    const S = (this._svcState = { st: null, err: null, sel: null, port: "", frame: null, timer: null, busy: false });
    this._svcLoad(S);
  }
  _svcStop() { const S = this._svcState; if (!S) return; this._svcState = null; clearTimeout(S.timer); }
  async _svcLoad(S) {
    try {
      S.st = await this._hass.callWS({ type: "casa_panel/services_status" }); S.err = null;
      if (!S.sel) { S.sel = {}; for (const [k, v] of Object.entries(S.st.services)) S.sel[k] = !v.installed; }
      if (!S.port && S.st.serial.length) S.port = S.st.serial[0].path;
    } catch (e) { S.err = "No se pudo consultar Supervisor: " + (e.message || e.code || "error"); }
    if (this._svcState !== S) return;
    this._svcRefresh(true);
    clearTimeout(S.timer);
    if (S.st && S.st.job && S.st.job.running) S.timer = setTimeout(() => this._svcLoad(S), 3000);
  }
  _svcRefresh(force = false) {
    const S = this._svcState; if (!S) return;
    const ae = this.shadowRoot.activeElement;
    if (!force && ae && ae.closest && ae.closest(".svc") && (ae.tagName === "INPUT" || ae.tagName === "SELECT")) return;
    const el = this.shadowRoot.querySelector(".svc"); if (el) el.innerHTML = this._svcHtml();
  }
  async _svcInstall(keys, port) {
    const S = this._svcState; if (!S || !keys.length) return;
    try {
      const msg = { type: "casa_panel/services_install", services: keys };
      if (port) msg.zigbee_port = port;
      const r = await this._hass.callWS(msg);
      if (!r.started) this._flash("Ya hay una instalación en curso");
      await this._svcLoad(S);
    } catch (e) { this._flash("No se pudo iniciar la instalación: " + (e.message || e.code || "error")); }
  }
  async _svcFrame() {
    const S = this._svcState; if (!S) return;
    if (S.frame) { S.frame = null; this._svcRefresh(true); return; }
    const p = Object.values(this._hass.panels || {}).find((x) => x.component_name === "app" && /tailscale/i.test((x.config && x.config.addon) || ""));
    const slug = p ? p.config.addon : "a0d7b954_tailscale";
    try { S.frame = await this._ingressUrl(slug); this._svcRefresh(true); }
    catch (e) { this._flash("No se pudo abrir Tailscale: " + (e.message || e.code || "error")); }
  }
  _svcHtml() {
    const S = this._svcState;
    if (!S || !S.st) return S && S.err ? `<p class="warn">${esc(S.err)}</p>` : `<p class="muted">Consultando Supervisor…</p>`;
    const st = S.st, job = st.job || { steps: [] };
    if (!st.supervisor) return `<div class="card"><p style="margin:0">Esta instalación no tiene Supervisor (solo Home Assistant OS o Supervised lo incluyen), así que Mosquitto, Zigbee2MQTT y Tailscale deben instalarse a mano.</p></div>`;
    const stateLabel = (v) => !v.installed ? ["todo", "No instalado"] : v.state === "started" ? ["ok", "En marcha"] : v.state === "error" ? ["todo", "Con errores"] : ["opt", "Detenido"];
    const missing = Object.entries(st.services).filter(([, v]) => !v.installed).map(([k]) => k);
    const picked = missing.filter((k) => S.sel[k]);
    const multiSerial = st.serial.length > 1;
    const rows = Object.entries(st.services).map(([k, v]) => {
      const [dot, label] = stateLabel(v);
      let right = "";
      if (!v.installed) right = `<label class="pill" style="cursor:pointer"><input type="checkbox" data-act="svcsel" data-k="${esc(k)}" ${S.sel[k] ? "checked" : ""} ${job.running ? "disabled" : ""}> Instalar</label>`;
      else if (k === "zigbee2mqtt" && v.needs_adapter && st.serial.length)
        right = `<select data-act="svcport" aria-label="Adaptador">${st.serial.map((d) => `<option value="${esc(d.path)}" ${d.path === S.port ? "selected" : ""}>${esc(d.name)}</option>`).join("")}</select>
          <button class="btn sm pri" data-act="svcapply" ${job.running ? "disabled" : ""}>Aplicar y arrancar</button>`;
      else if (k === "tailscale") right = `<button class="btn sm" data-act="svcframe">${S.frame ? "Ocultar Tailscale" : "Abrir Tailscale"}</button>`;
      const sub = [v.version ? `Versión ${v.version}` : "", k === "zigbee2mqtt" && v.installed && v.needs_adapter ? (st.serial.length ? "Falta elegir el adaptador Zigbee" : "No se detecta ningún adaptador Zigbee USB") : ""].filter(Boolean).join(" · ");
      return `<div class="rrow"><span class="dot ${dot}"></span><div class="rn">${esc(v.name)} <span class="pill">${label}</span><small>${esc(sub)}</small></div>${right}</div>`;
    }).join("");
    const mark = { done: "ok", running: "todo", pending: "opt", error: "todo", skipped: "opt", attention: "todo" };
    const lab = { done: "Listo", running: "En curso", pending: "En espera", error: "Error", skipped: "Omitido", attention: "Requiere tu atención" };
    const steps = job.steps.map((x) => `<div class="rrow"><span class="dot ${mark[x.state] || "opt"}"></span><div class="rn">${esc(x.name)}<small>${lab[x.state] || x.state}${x.detail ? " · " + esc(x.detail) : ""}</small></div></div>`).join("");
    return `${S.err ? `<p class="warn">${esc(S.err)}</p>` : ""}
      <h2>Servicios de la casa</h2>
      <div class="card">${rows}
        ${missing.length ? `<div class="row" style="margin-top:14px;flex-wrap:wrap">
          ${picked.includes("zigbee2mqtt") && multiSerial ? `<label class="muted">Adaptador Zigbee <select data-act="svcport" style="width:auto">${st.serial.map((d) => `<option value="${esc(d.path)}" ${d.path === S.port ? "selected" : ""}>${esc(d.name)}</option>`).join("")}</select></label>` : ""}
          <button class="btn pri" data-act="svcinstall" ${job.running || !picked.length ? "disabled" : ""}>Instalar los seleccionados</button>
          <span class="muted">${job.running ? "Instalando…" : picked.length ? `${picked.length} seleccionado${picked.length > 1 ? "s" : ""}` : "Nada seleccionado"}</span></div>` : `<p class="ok" style="margin:12px 0 0">Todos los servicios están instalados.</p>`}</div>
      ${steps ? `<h2>${job.running ? "Instalación en curso" : "Última instalación"}</h2><div class="card">${steps}</div>` : ""}
      ${S.frame ? `<h2>Tailscale</h2><p class="muted" style="margin:0 0 10px">Inicia sesión aquí para unir esta casa a tu red Tailscale.</p><iframe class="zframe" src="${esc(S.frame)}" title="Tailscale"></iframe>` : ""}
      <p class="muted">Se instala en segundo plano y es seguro repetirlo: lo que ya está instalado no se toca ni se reinicia, y nunca se sobrescribe la configuración existente de Zigbee2MQTT. Mosquitto se conecta solo a Home Assistant; Zigbee2MQTT recibe sus credenciales MQTT automáticamente. Tailscale necesita que inicies sesión tú.</p>`;
  }

  /* ---------- Calefacción: cerebro en modo sombra ---------- */
  _htSync() {
    // la lista de termostatos necesita saber qué zonas tiene el cerebro; se lee al abrirla y se suelta al salir
    const inTherm = this._admin && this._view === "instalador" && this._itab === "termostatos";
    if (inTherm && !this._th) this._thLoad(); else if (!inTherm && this._th) this._th = null;
    const want = this._admin && this._view === "instalador" && this._itab === "calefaccion";
    if (want && !this._htS) this._htStart();
    else if (!want && this._htS) this._htStop();
  }
  async _thLoad() {
    if (this._thBusy) return;
    this._thBusy = true;
    try { const r = await this._hass.callWS({ type: "casa_panel/heating_get" }); this._th = { cfg: JSON.parse(JSON.stringify(r.config)), rev: r.rev }; }
    catch (_) { this._th = { error: true }; }
    this._thBusy = false; this._render();
  }
  /** La zona del cerebro que corresponde a un termostato: por vínculo, o por compartir la consigna (zonas anteriores al vínculo). */
  _zoneOf(e, zones) {
    zones = zones || [];
    const linked = zones.find((z) => z.therm === e.id); if (linked) return linked;
    if (e.dom === "thermo" && e.therm) return zones.find((z) => !z.therm && z.setpoint === e.therm.setpoint) || null;
    if (e.dom === "climate") return zones.find((z) => !z.therm && z.setpoint === e.id) || null;
    return null;
  }
  /** Activa o quita «Pide calor a la máquina» en un termostato: crea o borra su zona del cerebro y lo guarda al momento. */
  async _thToggle(id) {
    const T = this._th; if (!T || !T.cfg || this._thBusy) return;
    const e = this._thermListOf(this._draft || this._cfg).find((x) => x.id === id); if (!e) return;
    const cfg = JSON.parse(JSON.stringify(T.cfg)), zones = cfg.zones || [], cur = this._zoneOf(e, zones);
    if (cur) {
      if (!confirm(`¿Quitar «${cur.name}» de la calefacción central? Se pierden sus ajustes finos, y si el control real estaba armado se desarma.`)) { this._render(); return; }
      cfg.zones = zones.filter((z) => z !== cur && z.name !== cur.name);
    } else {
      let name = (e.name || "Zona").slice(0, 40), n = 2; while (zones.some((z) => z.name === name)) name = `${(e.name || "Zona").slice(0, 36)} ${n++}`;
      const f = e.dom === "thermo" ? { temp: e.therm.temp, setpoint: e.therm.setpoint } : { temp: e.id, setpoint: e.id };
      cfg.zones = [...zones, { name, ...f, therm: e.id }];
    }
    const clean = (o) => Object.fromEntries(Object.entries(o || {}).filter(([, v]) => v !== "" && v != null && !(typeof v === "number" && Number.isNaN(v))));
    const body = { mode: cfg.mode, profile: cfg.profile || "", roles: clean(cfg.roles), extras: clean(cfg.extras), zones: (cfg.zones || []).map(clean), season: cfg.season || "entity",
      params: clean(cfg.params), demand: cfg.demand || {}, curve: clean(cfg.curve), settings: cfg.settings || {}, machine_plan: cfg.machine_plan || [], forecast: cfg.forecast || {} };
    this._thBusy = true;
    try {
      const r = await this._hass.callWS({ type: "casa_panel/heating_set", config: body, base_rev: T.rev });
      this._th = { cfg: JSON.parse(JSON.stringify(r.config)), rev: r.rev };
      this._flash(cur ? "Quitado de la calefacción central" : "Ahora pide calor a la máquina: ajústalo con el botón «Ajuste»");
    } catch (err) { this._flash(err.code === "stale_config" ? "Otra sesión cambió la calefacción: recarga la pantalla" : (err.message || "No se pudo guardar")); }
    this._thBusy = false; this._render();
  }
  _htStart() { const S = (this._htS = { st: null, cfg: null, dirty: false, err: null, timer: null, busy: false, sub: "live" }); this._htLoad(S); }
  _htStop() { const S = this._htS; if (!S) return; this._htS = null; this._htFocus = null; clearTimeout(S.timer); }
  async _htLoad(S) {
    let first = false;
    try {
      S.st = await this._hass.callWS({ type: "casa_panel/heating_get" }); S.err = null;
      first = !S.cfg;
      if (!S.cfg) { S.cfg = this._htNorm(JSON.parse(JSON.stringify(S.st.config))); S.baseRev = S.st.rev; }  // base del formulario: el sondeo no la cambia
    } catch (e) { S.err = "No se pudo leer la calefacción: " + (e.message || e.code || "error"); }
    if (this._htS !== S) return;
    this._htRefresh(first || !S.st);  // el sondeo solo repinta el estado en vivo: así no se cierran los desplegables ni se pierde lo que se escribe
    clearTimeout(S.timer);
    S.timer = setTimeout(() => this._htLoad(S), 10000);
  }
  _htEditing() { const ae = this.shadowRoot.activeElement; return !!(ae && ae.closest && ae.closest(".ht") && (ae.tagName === "INPUT" || ae.tagName === "SELECT")); }
  /** full=true repinta también el formulario; si no, solo el estado en vivo (así no se pierde lo que se está escribiendo). */
  _htRefresh(full) {
    const S = this._htS; if (!S) return;
    const root = this.shadowRoot.querySelector(".ht"); if (!root) return;
    if (full) root.innerHTML = this._htHtml();
    else {
      const live = root.querySelector(".htlive"); if (live && !this._htEditing()) live.innerHTML = this._htLiveHtml();   // no se pisa el campo que se está escribiendo
      const stale = root.querySelector(".htstale"); if (stale) stale.innerHTML = this._htStaleHtml();
    }
  }
  _htSet(group, key, value) {
    const S = this._htS; const v = value.trim();
    if (v) S.cfg[group][key] = v; else delete S.cfg[group][key];
    S.dirty = true; this._htDirtyHint();
  }
  _htDirtyHint() { const el = this.shadowRoot.querySelector(".htdirty"); if (el) el.textContent = "Cambios sin guardar"; }
  async _htSave(mode) {
    const S = this._htS; if (!S || S.busy) return;
    S.busy = true;
    const clean = (o) => Object.fromEntries(Object.entries(o || {}).filter(([, v]) => v !== "" && v != null && !(typeof v === "number" && Number.isNaN(v))));
    const cfg = { mode, profile: S.cfg.profile || "", roles: clean(S.cfg.roles), extras: clean(S.cfg.extras), zones: (S.cfg.zones || []).map(clean),
      season: S.cfg.season || "entity", params: clean(S.cfg.params), demand: S.cfg.demand || {}, curve: clean(S.cfg.curve), settings: S.cfg.settings || {}, machine_plan: S.cfg.machine_plan || [], forecast: S.cfg.forecast || {}, model: S.cfg.model || {} };
    try {
      S.st = { ...S.st, ...(await this._hass.callWS({ type: "casa_panel/heating_set", config: cfg, base_rev: S.baseRev })) };
      S.cfg = this._htNorm(JSON.parse(JSON.stringify(S.st.config))); S.baseRev = S.st.rev; S.dirty = false; S.err = null;
      this._flash(mode === "shadow" ? "Modo sombra activado: solo observa y compara" : "Cerebro apagado");
    } catch (e) { S.err = e.message || e.code || "No se pudo guardar"; this._flash(S.err); }
    S.busy = false; this._htRefresh(true);
  }
  async _htImport() {
    const S = this._htS; if (!S || S.busy) return;
    try {
      const r = await this._hass.callWS({ type: "casa_panel/heating_import_learning" });
      S.st = { ...S.st, ...r }; const n = Object.keys(r.imported || {}).length;
      this._flash(n ? `Importado lo aprendido en ${n} zona${n > 1 ? "s" : ""}` : "No hay helpers enlazados con valores disponibles");
    } catch (e) { this._flash(e.message || "No se pudo importar"); }
    this._htRefresh(false);
  }
  async _htReset() {
    const S = this._htS; if (!S || !confirm("¿Poner a cero los contadores de la comparación?")) return;
    try { S.st = { ...S.st, ...(await this._hass.callWS({ type: "casa_panel/heating_reset" })) }; } catch (e) { this._flash(e.message || "No se pudo reiniciar"); }
    this._htRefresh(false);
  }
  _htList(domains) {
    const key = "ht-dl-" + domains.join("-");
    if (this._htSeen.has(key)) return key;
    this._htSeen.add(key);
    const opts = Object.keys(this._hass.states).filter((id) => domains.includes(id.split(".")[0])).sort().slice(0, 2500)
      .map((id) => { const n = (this._hass.states[id].attributes || {}).friendly_name; return `<option value="${esc(id)}">${esc(n || "")}</option>`; }).join("");
    this._htLists.push(`<datalist id="${key}">${opts}</datalist>`);
    return key;
  }
  _htInput(domains, act, attrs, value, ph) {
    const bad = value && !this._hass.states[value];
    return `<input list="${this._htList(domains)}" data-act="${act}" ${attrs} value="${esc(value || "")}" placeholder="${esc(ph || domains[0] + ".…")}" autocomplete="off" spellcheck="false"${bad ? ' title="Esta entidad no existe en esta casa" style="border-color:var(--warm)"' : ""}>`;
  }
  _htNorm(c) { c.forecast = { use: false, weight: 0.5, preheat: false, solar: false, ...(c.forecast || {}) }; c.model = { learn: true, use: false, preheat: false, ...(c.model || {}) }; c.settings = c.settings || {}; c.machine_plan = c.machine_plan || []; c.season = c.season || "entity"; c.params = c.params || {}; c.demand = c.demand || {}; c.curve = c.curve || {}; return c; }
  _htDemand(S) { const d = S.cfg.demand.steps || (S.st.defaults[S.cfg.profile] || { demand: { steps: [] } }).demand.steps; return d.map((r) => [r[0], r[1]]); }
  _htHtml() {
    const S = this._htS;
    if (!S || !S.st) return S && S.err ? `<p class="warn">${esc(S.err)}</p>` : `<p class="muted">Consultando…</p>`;
    this._htSeen = new Set(); this._htLists = [];
    const st = S.st, cfg = S.cfg, on = st.config.mode === "shadow", prof = st.profiles.find((p) => p.id === cfg.profile);
    const SUBS = { live: "En vivo", machine: "Máquina", zones: "Zonas", model: "Modelo", forecast: "Previsión", algo: "Algoritmo", data: "Datos de la casa" };
    const nav = `<div class="itabs" role="tablist" style="margin-top:0">${Object.entries(SUBS).map(([k, v]) =>
      `<button class="itab ${S.sub === k ? "on" : ""}" data-act="htsub" data-v="${k}">${v}${k === "zones" && cfg.zones.length ? ` <small>${cfg.zones.length}</small>` : ""}</button>`).join("")}</div>`;
    const head = `<div class="htstale">${this._htStaleHtml()}</div>${S.err ? `<p class="warn">${esc(S.err)}</p>` : ""}
      <div class="card"><div class="rrow"><span class="dot ${on ? "ok" : "opt"}"></span><div class="rn">Cerebro de calefacción · <b>${on ? "modo sombra" : "apagado"}</b>
        <small>Calcula con las entidades de esta casa y se compara con lo que hace tu sistema actual. ${st.active && st.active.armed ? "<b>El control real está activo: escribe la consigna de impulsión de la máquina.</b>" : "<b>En modo sombra no enciende ni apaga nada ni escribe ninguna consigna.</b>"}</small></div></div>
        <div class="row" style="margin-top:10px;flex-wrap:wrap"><button class="btn pri" data-act="htsave" ${S.busy || !cfg.profile ? "disabled" : ""}>Guardar y activar el modo sombra</button>
          <button class="btn" data-act="htoff" ${S.busy || (!on && !S.dirty) ? "disabled" : ""}>Apagar</button><button class="btn" data-act="htreset">Reiniciar contadores</button>
          <span class="muted htdirty">${S.dirty ? "Cambios sin guardar" : ""}</span></div></div>`;
    const body = { live: () => this._htTabLive(), machine: () => this._htTabMachine(prof), zones: () => this._htTabZones(), model: () => this._htTabModel(), forecast: () => this._htTabForecast(), algo: () => this._htTabAlgo(prof), data: () => this._htTabData() }[S.sub]();
    return `${head}${nav}${body}${this._htLists.join("")}`;
  }
  /** Aviso cuando otra sesión ha guardado la configuración después de abrir esta pantalla. */
  _htStaleHtml() {
    const S = this._htS;
    if (!S || !S.st || S.baseRev === undefined || S.st.rev === S.baseRev) return "";
    return `<div class="card" style="border-color:var(--warn,#e0a030);margin-bottom:10px"><p style="margin:0 0 8px"><b>Otra sesión ha cambiado la configuración</b> desde que abriste esta pantalla.
      ${S.dirty ? "Si guardas ahora, el servidor lo rechazará para no pisar ese cambio. " : ""}Recarga para ver los valores actuales${S.dirty ? " (se descartan tus cambios sin guardar)" : ""}.</p>
      <button class="btn pri" data-act="htreload">Recargar los valores actuales</button></div>`;
  }
  _htTabLive() { return `<div class="htlive">${this._htLiveHtml()}</div>`; }
  async _htDetectRoles() {
    const S = this._htS; if (!S || !S.cfg.profile) return;
    try {
      const r = await this._hass.callWS({ type: "casa_panel/machine_detect", profile: S.cfg.profile }), best = (r.roles || [])[0];
      if (!best) { this._flash("No he encontrado esta máquina en la casa"); return; }
      let n = 0; for (const [role, eid] of Object.entries(best.roles)) if (!S.cfg.roles[role]) { S.cfg.roles[role] = eid; n++; }
      S.dirty = true; this._htRefresh(true);
      const miss = best.missing.map((k) => (S.st.roles[k] || {}).label || k);
      this._flash(n ? `${n} entidades enlazadas${miss.length ? `; faltan: ${miss.join(", ")}` : ""}. Revísalas y guarda` : "Ya estaba todo enlazado");
    } catch (_) { this._flash("No se pudo buscar la máquina"); }
  }
  _htTabMachine(prof) {
    const S = this._htS, st = S.st, cfg = S.cfg;
    const roleRows = prof ? Object.entries(prof.roles).map(([r, m]) => `<label class="htf"><span>${esc(st.roles[r].label)}${m.optional ? ' <small class="muted">(opcional)</small>' : ""}</span>
        ${this._htInput(st.roles[r].domains, "htrole", `data-k="${esc(r)}"`, cfg.roles[r], m.example)}</label>`).join("") : "";
    return `<div class="card">
        <label class="htf"><span>Perfil de máquina</span><select data-act="htprofile"><option value="">Elige un perfil…</option>${st.profiles.map((p) => `<option value="${esc(p.id)}" ${p.id === cfg.profile ? "selected" : ""}>${esc(p.name)} · ${p.status === "verified" ? "verificado" : "teórico"}</option>`).join("")}</select></label>
        ${prof && prof.status !== "verified" ? `<p class="warn" style="margin:8px 0 0">Este perfil es teórico: no está comprobado en ninguna instalación real. Confirma sus límites con la ficha técnica de la máquina. ${esc(prof.notes || "")}</p>` : ""}
        ${prof ? `<div class="row" style="gap:8px;margin:10px 0 0"><button class="btn sm" data-act="htdetect">Detectar entidades</button><span class="muted">Busca la máquina por los nombres de sus entidades y rellena las que estén vacías.</span></div>` : ""}
        ${prof ? `<p class="muted" style="margin:10px 0 6px">Entidades de la máquina. Escribe para buscar; los campos opcionales pueden quedar vacíos y el cerebro se adapta a lo que haya.</p><div class="htgrid">${roleRows}</div>` : `<p class="muted" style="margin:8px 0 0">Elige un perfil para enlazar las entidades de la máquina.</p>`}</div>`;
  }
  _htTabForecast() {
    const S = this._htS, st = S.st, cfg = S.cfg, F = st.forecast || {}, fs = cfg.forecast || { use: false, weight: 0.5 }, d = F.data, ent = (cfg.extras || {}).weather || "";
    const deg = (v) => (v == null ? "—" : `${(+v).toLocaleString("es", { maximumFractionDigits: 1 })}°`);
    const L = (st.last && st.last.forecast) || {}, inst = st.last && st.last.curve ? st.last.curve.installation : null;
    const wx = Object.keys(this._hass.states).filter((id) => id.startsWith("weather.")).sort().map((id) => {
      const a = this._hass.states[id], t = a.attributes.temperature;
      return `<button class="btn sm ${id === ent ? "pri" : ""}" data-act="htfcpick" data-id="${esc(id)}" title="${esc(id)}">${esc(a.attributes.friendly_name || id)}${t != null ? ` · ${deg(t)}` : ""}</button>`;
    }).join("");
    const age = F.age_s == null ? "" : F.age_s < 90 ? "hace un momento" : `hace ${Math.round(F.age_s / 60)} min`;
    const cell = (k, v, hint) => `<div class="htf"><span>${k}</span><b style="font-size:18px">${v}</b>${hint ? `<small class="muted">${hint}</small>` : ""}</div>`;
    const data = !ent ? `<p class="muted" style="margin:10px 0 0">Elige una entidad de tiempo para leer su previsión.</p>`
      : d ? `<div class="htgrid" style="margin-top:12px">${cell("Dentro de 3 h", deg(d.t3))}${cell("Dentro de 6 h", deg(d.t6))}${cell("Mínima y máxima, 12 h", `${deg(d.tmin)} · ${deg(d.tmax)}`)}${cell("Nubosidad, 6 h", d.cloud6 == null ? "—" : `${d.cloud6} %`)}${cell("Sol esperado, 6 h", d.solar6 == null ? "—" : d.solar6.toLocaleString("es"), "índice de 0 a 1")}</div>
          <p class="muted" style="margin:8px 0 0">Leída ${age}${F.stale ? " · <span class=\"warn\">demasiado vieja: no se usa</span>" : ""}. Se actualiza cada 30 minutos.</p>`
      : `<p class="muted" style="margin:10px 0 0">${F.error ? "" : "Aún no se ha leído: se lee al guardar y después cada 30 minutos."}</p>`;
    const cmp = L.curve_with != null && L.curve_without != null ? `<div class="htgrid" style="margin-top:12px">${cell("Curva sin previsión", deg(L.curve_without))}${cell("Curva con previsión", deg(L.curve_with), `temperatura de cálculo ${deg(L.t_curve)}`)}${inst != null ? cell("La de tu instalación", deg(inst)) : ""}</div>` : "";
    return `<div class="card"><h3 style="margin:0 0 6px">Previsión del tiempo</h3>
      <p class="muted" style="margin:0 0 10px">El suelo radiante responde en horas, así que lo que importa es el tiempo que viene. La previsión sale de una entidad de tiempo de Home Assistant (Met.no, AEMET…): <b>sin clave ni coste</b>.</p>
      <div class="row" style="gap:8px;flex-wrap:wrap;margin-bottom:8px">${wx || `<span class="muted">No hay ninguna entidad de tiempo en esta casa: añade la integración Met.no o AEMET en Home Assistant.</span>`}</div>
      <label class="htf"><span>Entidad de tiempo</span>${this._htInput(["weather"], "htextra", 'data-k="weather"', ent, "weather.…")}</label>
      ${F.error ? `<p class="warn" style="margin:8px 0 0">${esc(F.error)}</p>` : ""}${data}</div>
      <div class="card" style="margin-top:12px"><h3 style="margin:0 0 6px">Usarla en el cálculo</h3>
      <label class="chk"><input type="checkbox" data-act="htfcuse" ${fs.use ? "checked" : ""} ${ent ? "" : "disabled"}> <span>Usar la previsión en el cálculo de la impulsión</span></label>
      <label class="htf" style="margin-top:10px"><span>Peso de la previsión <small class="muted">(0 = solo la temperatura de ahora · 1 = solo la prevista)</small></span><input type="number" min="0" max="1" step="0.1" data-act="htfcw" value="${fs.weight}" style="max-width:110px"></label>
      ${cmp}
      <p class="muted" style="margin:10px 0 0">Apagada, el cerebro calcula como siempre y aquí solo ves cuánto cambiaría. Encendida, la curva usa la mezcla de la temperatura de ahora y la prevista a +3 h y +6 h, y la temperatura prevista a 3 h entra en el límite de demanda, salvo que hayas enlazado tú esa entidad. Al activarla, la curva del cerebro deja de ser idéntica a la de tu automatización y la coincidencia bajará: es lo esperado.</p>
      <p class="muted" style="margin:6px 0 0">El índice de sol de arriba es una estimación con la altura del sol y la nubosidad prevista, sin orientación ni sombras. Por zonas, más abajo, se afina con la orientación de las ventanas.</p></div>
      ${this._htPreheatCard(st, cfg, fs, L, ent)}${this._htSavingsCard(st, cfg)}`;
  }
  /** Modelo térmico de cada habitación: lo que ha aprendido, cuánto se fía y, si se activa, qué impulsión pediría en lugar de la curva. */
  _htTabModel() {
    const S = this._htS, st = S.st, cfg = S.cfg, M = st.model || {}, ms = cfg.model || { learn: true, use: false, preheat: false };
    const L = (st.last && st.last.model) || {}, info = Object.fromEntries(((L && L.zones) || []).map((z) => [z.name, z]));
    const n = (v, d = 1) => (v == null ? "—" : (+v).toLocaleString("es", { maximumFractionDigits: d }));
    const deg = (v) => (v == null ? "—" : `${n(v)}°`);
    const EM = [["auto", "Automático"], ["floor", "Suelo radiante"], ["radiator", "Radiadores"]];
    const WHAT = { ajuste: "ajuste", deshecho: "deshecho por empeorar la predicción", "cambio físico": "cambio físico detectado: el tramo vuelve a aprender poco a poco" };
    const zones = (cfg.zones || []).map((z, i) => {
      const v = (M.zones || {})[z.name], zi = info[z.name] || {};
      if (!v) return `<details class="card" style="margin-bottom:10px"><summary style="cursor:pointer"><b>${esc(z.name)}</b> <span class="pill">sin lecturas todavía</span></summary>
        <p class="muted" style="margin:8px 0 0">Aún no ha leído esta habitación. Empieza a aprender en cuanto la calefacción esté en modo sombra, en invierno y con lecturas válidas.</p></details>`;
      const ok = !!zi.confident;
      const td = "padding:4px 6px;text-align:left;border-top:1px solid rgba(255,255,255,.08)";
      const bins = `<table style="width:100%;border-collapse:collapse;font-size:13px;margin-top:8px"><thead><tr class="muted">${["Tramo", "Datos", "a", "b", "Error", "Estado"].map((h) => `<th style="${td};border-top:0;font-weight:500">${h}</th>`).join("")}</tr></thead><tbody>${(v.bins || []).map((b, k) =>
        `<tr style="${k === v.bin ? "font-weight:600" : ""}"><td style="${td}">${esc(b.label)}${k === v.bin ? " · ahora" : ""}</td><td style="${td}">${b.n}</td><td style="${td}">${n(b.a, 3)}</td><td style="${td}">${n(b.b, 3)}</td><td style="${td}">${b.err == null ? "—" : `${n(b.err, 2)}°`}</td><td style="${td}">${b.ok ? "fiable" : "aprendiendo"}</td></tr>`).join("")}</tbody></table>`;
      const log = (v.log || []).slice().reverse().map((e) => `<li>${new Date(e.ts * 1000).toLocaleString("es", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })} · ${esc(WHAT[e.what] || e.what)} · tramo ${esc((M.bin_labels || [])[e.bin] || e.bin)}${e.what === "ajuste" || e.what === "deshecho" ? ` · a ${n(e.a[0], 3)} → ${n(e.a[1], 3)}, b ${n(e.b[0], 3)} → ${n(e.b[1], 3)}` : ""}</li>`).join("");
      const cell = (k, val, hint) => `<div class="htf"><span>${k}</span><b style="font-size:18px">${val}</b>${hint ? `<small class="muted">${hint}</small>` : ""}</div>`;
      const using = zi.using_supply ? "Manda su modelo" : ms.use && z.use_model ? (ok ? "Mandará su modelo cuando pida calor" : "Sigue la curva: aún no se fía de su modelo aquí") : "Sigue la curva";
      return `<details class="card" style="margin-bottom:10px" ${(cfg.zones || []).length === 1 ? "open" : ""}><summary style="cursor:pointer;display:flex;gap:12px;align-items:center;flex-wrap:wrap"><b>${esc(z.name)}</b>
        <span class="pill ${ok ? "" : "warn"}">${ok ? "predice bien aquí" : "aprendiendo"}</span><span class="muted">${esc(v.emitter_label)} · ${v.samples} lecturas · ${esc(using)}</span></summary>
        <div class="htgrid" style="margin-top:10px">
          <label class="htf"><span>Tipo de emisor</span><select data-act="htzem" data-i="${i}">${EM.map(([k, t]) => `<option value="${k}" ${(z.emitter || "auto") === k ? "selected" : ""}>${t}${k === "auto" ? ` (ahora: ${esc(v.emitter_label)})` : ""}</option>`).join("")}</select></label>
          ${cell("Tramo exterior ahora", esc(zi.bin_label || "—"), M.t_out != null ? `exterior ${deg(M.t_out)}` : "")}
          ${cell("Gana calor (a)", n(zi.a, 3), `base ${n(v.base.a, 3)} · lo que gana por cada grado de diferencia con el agua`)}
          ${cell("Pierde calor (b)", n(zi.b, 3), `base ${n(v.base.b, 3)} · lo que pierde hacia el exterior`)}
          ${cell("Error de predicción a 1 h", zi.err == null ? "—" : `${n(zi.err, 2)}°`, "media reciente; fiable por debajo de 0,4°")}
          ${cell("Impulsión mínima del modelo", deg(zi.min_supply), zi.curve != null ? `la curva de esta zona pide ${deg(zi.curve)}` : "")}
          ${cell("Adelanto de precalentado", zi.lag_model == null ? "—" : `${n(zi.lag_model, 0)} min`, `el aprendido hoy: ${n(zi.lag_curve, 0)} min`)}
        </div>
        <label class="chk" style="margin-top:10px"><input type="checkbox" data-act="htzmodel" data-i="${i}" ${z.use_model ? "checked" : ""} ${ms.use ? "" : "disabled"}> <span>Que mande el modelo de esta habitación<small class="muted" style="display:block">${ms.use ? "Solo manda cuando predice bien en el tramo de temperatura exterior actual; si deja de fiarse, vuelve sola a la curva y sigue aprendiendo." : "Activa antes «Usar el modelo para la impulsión» arriba."}</small></span></label>
        <details style="margin-top:8px"><summary class="muted" style="cursor:pointer">Lo aprendido por tramo de temperatura exterior</summary>
          ${bins}</details>
        <details style="margin-top:8px"><summary class="muted" style="cursor:pointer">Últimos ajustes</summary>${log ? `<ul style="margin:8px 0 0;padding-left:18px">${log}</ul>` : `<p class="muted" style="margin:8px 0 0">Aún no ha hecho ningún ajuste: necesita unas horas de datos en cada tramo.</p>`}</details></details>`;
    }).join("");
    const B = S.boot, A = S.audit;
    const boot = B ? `<p class="muted" style="margin:8px 0 0">${Object.entries(B.zones).map(([k, z]) => `${esc(k)}: ${z.used ? `${z.used} lecturas del historial` : esc(z.skipped || "sin datos")}`).join(" · ")}.</p>` : "";
    const aud = A ? `<div class="htgrid" style="margin-top:12px">
        <div class="htf"><span>Máquina en marcha</span><b style="font-size:18px">${n(A.audit.hours_on)} h</b><small class="muted">en los últimos ${A.days} días</small></div>
        <div class="htf"><span>Impulsión casi al máximo</span><b style="font-size:18px">${n(A.audit.hours_high)} h</b><small class="muted">a menos de ${n(A.audit.margin, 0)}° del tope (${n(A.audit.cap, 0)}°)</small></div>
        <div class="htf"><span>… con todas las habitaciones cerca de su consigna</span><b style="font-size:18px">${n(A.audit.hours_margin)} h</b><small class="muted">${A.audit.share_margin == null ? "" : `${Math.round(A.audit.share_margin * 100)} % de ese tiempo · a menos de ${n(A.audit.small)}°`}</small></div></div>
      <p style="margin:10px 0 0"><b>${A.model.samples ? `En ${n(A.model.hours)} h donde todas las habitaciones que pedían calor tienen un modelo fiable, la impulsión usada fue de media ${deg(A.model.avg_used)} y la que habría pedido su modelo, ${deg(A.model.avg_need)} (${A.model.avg_gap > 0 ? "unos " + n(A.model.avg_gap) + "° menos" : "sin diferencia"}; en el ${Math.round((A.model.share_over || 0) * 100)} % de las lecturas la usada superó en más de 1°).` : "Aún no hay habitaciones con un modelo fiable para comparar con lo que hizo la instalación."}</b></p>
      <p class="muted" style="margin:6px 0 0">Es un cálculo sobre el historial, no un ahorro medido: dice dónde hay margen. El ahorro real se mide con el contador de energía (pestaña Previsión) cuando el modelo mande.</p>` : "";
    return `<div class="card"><h3 style="margin:0 0 6px">Modelo térmico de cada habitación</h3>
      <p class="muted" style="margin:0 0 10px">Cada habitación aprende dos números con el tiempo: cuánto calor gana con el agua de la máquina y cuánto pierde hacia el exterior. Una habitación grande o con pérdidas acaba con valores distintos a una pequeña y aislada, sin que nadie escriba metros ni aislamientos. Aprende despacio y con memoria larga: parte de valores prudentes según el tipo de emisor, hace microajustes dentro de un margen, mide cuánto falla al predecir la temperatura de la hora siguiente y deshace solo lo que empeora esa predicción. <b>Nunca borra lo aprendido.</b></p>
      <label class="chk"><input type="checkbox" data-act="htmodset" data-k="learn" ${ms.learn ? "checked" : ""}> <span>Aprender (solo observa: no cambia ninguna decisión ni escribe nada)</span></label>
      <label class="chk"><input type="checkbox" data-act="htmodset" data-k="use" ${ms.use ? "checked" : ""} ${ms.learn ? "" : "disabled"}> <span>Usar el modelo para la impulsión<small class="muted" style="display:block">En lugar de la curva más el refuerzo fijo, calcula la impulsión más baja que lleva a la habitación a su consigna a tiempo; la máquina usa la de la habitación más exigente. Solo en invierno, solo en las habitaciones que lo tengan marcado abajo y solo donde el modelo predice bien. Empieza apagado.</small></span></label>
      <label class="chk"><input type="checkbox" data-act="htmodset" data-k="preheat" ${ms.preheat ? "checked" : ""} ${ms.learn ? "" : "disabled"}> <span>Usar el modelo para el adelanto de precalentado<small class="muted" style="display:block">Calcula cuánto tarda la habitación en llegar a su consigna con la impulsión actual, en lugar del adelanto aprendido. Si la previsión también ajusta el adelanto, manda el modelo. Empieza apagado.</small></span></label>
      <p class="muted" style="margin:10px 0 0">Los pasos, los márgenes y los umbrales de fiabilidad son valores de diseño, no medidos en tu casa. Un modelo de dos números es una aproximación, sobre todo en suelo radiante, que responde con mucho retraso. Hasta que una habitación predice bien en un tramo, manda la curva de siempre.</p></div>
      <div class="card" style="margin-top:12px"><h3 style="margin:0 0 6px">Empezar con el historial de Home Assistant</h3>
      <p class="muted" style="margin:0 0 10px">En una casa que ya funciona, el registro de Home Assistant guarda unos 10 días de lecturas. Se pueden usar, con poco peso, para que el modelo no empiece de cero. Es solo lectura, se hace una vez por habitación y no toca las que ya tienen datos propios.</p>
      <div class="row" style="gap:8px;flex-wrap:wrap;align-items:center"><label class="muted">Días <input type="number" data-act="htmoddays" min="1" max="30" value="10" style="width:70px"></label>
        <button class="btn" data-act="htmodboot" ${S.busy ? "disabled" : ""}>Arrancar con el historial</button><button class="btn" data-act="htaudit" ${S.busy ? "disabled" : ""}>Revisar el historial</button></div>${boot}${aud}</div>
      <h3 style="margin:16px 0 8px">Habitaciones</h3>${zones || `<p class="muted">Aún no hay habitaciones: actívalas desde Termostatos con «Pide calor».</p>`}`;
  }
  async _htModelBoot() {
    const S = this._htS; if (!S || S.busy) return;
    const days = parseInt((this.shadowRoot.querySelector('[data-act="htmoddays"]') || {}).value, 10) || 10;
    S.busy = true; this._htRefresh(true);
    try {
      const r = await this._hass.callWS({ type: "casa_panel/heating_model_bootstrap", days });
      S.st = { ...S.st, ...r }; S.boot = r.bootstrap; S.err = null;
      const k = Object.values(r.bootstrap.zones).filter((z) => z.used > 0).length;
      this._flash(k ? `Modelo arrancado con el historial en ${k} habitación${k > 1 ? "es" : ""}` : "Ninguna habitación necesitaba el historial");
    } catch (e) { S.err = e.message || e.code || "No se pudo leer el historial"; this._flash(S.err); }
    S.busy = false; this._htRefresh(true);
  }
  async _htAudit() {
    const S = this._htS; if (!S || S.busy) return;
    const days = parseInt((this.shadowRoot.querySelector('[data-act="htmoddays"]') || {}).value, 10) || 10;
    S.busy = true; this._htRefresh(true);
    try { S.audit = await this._hass.callWS({ type: "casa_panel/heating_audit", days }); S.err = null; }
    catch (e) { S.err = e.message || e.code || "No se pudo leer el historial"; this._flash(S.err); }
    S.busy = false; this._htRefresh(true);
  }
  _htPreheatCard(st, cfg, fs, L, ent) {
    const ORI = [["", "Sin indicar"], ["N", "Norte"], ["NE", "Noreste"], ["E", "Este"], ["SE", "Sureste"], ["S", "Sur"], ["SO", "Suroeste"], ["O", "Oeste"], ["NO", "Noroeste"]];
    const GL = [["small", "Poco cristal"], ["medium", "Cristal normal"], ["large", "Mucho cristal"]];
    const info = Object.fromEntries(((L && L.zones) || []).map((z) => [z.name, z]));
    const n1 = (v) => (v == null ? "—" : (+v).toLocaleString("es", { maximumFractionDigits: 2 }));
    const rows = (cfg.zones || []).map((z, i) => {
      const zi = info[z.name] || {}, learned = zi.lag != null && zi.lag > 0;
      const eff = !ent ? "Elige antes la entidad de tiempo" : zi.lag == null ? "Aún sin previsión" : !learned ? "Aún no ha aprendido su adelanto" : `${n1(zi.lag)} → ${n1(zi.lag_with)} min${zi.sun != null ? ` · sol ${n1(zi.sun)}` : ""}`;
      return `<div class="htzrow"><b>${esc(z.name)}</b>
        <select data-act="htzor" data-i="${i}" aria-label="Orientación de ${esc(z.name)}">${ORI.map(([v, t]) => `<option value="${v}" ${(z.orientation || "") === v ? "selected" : ""}>${t}</option>`).join("")}</select>
        <select data-act="htzgl" data-i="${i}" aria-label="Cristal de ${esc(z.name)}">${GL.map(([v, t]) => `<option value="${v}" ${(z.glazing || "medium") === v ? "selected" : ""}>${t}</option>`).join("")}</select>
        <span class="muted">${eff}</span></div>`;
    }).join("");
    return `<div class="card" style="margin-top:12px"><h3 style="margin:0 0 6px">Precalentado con previsión y sol</h3>
      <p class="muted" style="margin:0 0 6px">Cada zona aprende cuánto tarda en llegar a su consigna (su adelanto de precalentado). Con la previsión se estira ese adelanto si va a hacer más frío y se recorta si va a hacer más calor. El sol que entra por las ventanas lo recorta hasta un 25 %.</p>
      <label class="chk"><input type="checkbox" data-act="htfcpre" ${fs.preheat ? "checked" : ""} ${ent ? "" : "disabled"}> <span>Ajustar el adelanto de precalentado con la previsión</span></label>
      <label class="chk"><input type="checkbox" data-act="htfcsol" ${fs.solar ? "checked" : ""} ${fs.preheat ? "" : "disabled"}> <span>Tener en cuenta el sol que entra por las ventanas</span></label>
      <div class="htzrow hd"><span>Zona</span><span>Fachada con más cristal</span><span>Cristal</span><span>Adelanto aprendido → con previsión</span></div>${rows || `<p class="muted">Aún no hay zonas.</p>`}
      <p class="muted" style="margin:10px 0 0">Apagado, no cambia nada y la última columna solo enseña qué cambiaría. Una zona que aún no ha aprendido su adelanto no se toca. El tope del 25 % y el rango del ajuste (entre el 60 % y el 150 % de lo aprendido) son una elección razonable, no un valor medido en tu casa. El sol es una estimación: no sabe de persianas, cortinas ni sombras.</p></div>`;
  }
  /** COP medido de la máquina: calor entregado entre electricidad consumida, con los dos sensores de potencia. */
  _htCopCard(st) {
    const C = st.cop || {};
    const n = (v, d = 1) => (v == null ? "—" : (+v).toLocaleString("es", { maximumFractionDigits: d }));
    const cell = (k, val, hint) => `<div class="htf"><span>${k}</span><b style="font-size:18px">${val}</b>${hint ? `<small class="muted">${hint}</small>` : ""}</div>`;
    if (!C.linked) {
      return `<div class="card" style="margin-top:12px"><h3 style="margin:0 0 6px">COP de la máquina</h3>
        <p class="muted" style="margin:0">Enlaza la potencia térmica entregada y la potencia eléctrica consumida (en la pestaña Máquina) para medir cuánto calor da la máquina por cada kWh eléctrico. Valen sensores en W o en kW.</p></div>`;
    }
    const t = C.today, w = C.winter_30, cmp = C.compare;
    const days = (C.days || []).slice().reverse().slice(0, 7).map((d) => `<tr><td>${esc(d.day)}</td><td>${n(d.th)}</td><td>${n(d.el)}</td><td><b>${n(d.cop, 2)}</b></td><td>${d.winter ? (d.with ? "con modelo o previsión" : "sin") : "verano"}</td></tr>`).join("");
    const bins = (C.bins || []).map((b) => `<tr><td>${esc(b.label)}</td><td>${n(b.hours)}</td><td>${n(b.th)}</td><td>${n(b.el)}</td><td><b>${n(b.cop, 2)}</b></td></tr>`).join("");
    const th = (xs) => `<thead><tr class="muted">${xs.map((x) => `<th style="text-align:left;padding:4px 6px;font-weight:500">${x}</th>`).join("")}</tr></thead>`;
    const td = "padding:4px 6px;border-top:1px solid rgba(255,255,255,.08)";
    const tbl = (head, rows) => `<table style="width:100%;border-collapse:collapse;font-size:13px;margin-top:8px">${th(head)}<tbody>${rows.replace(/<td>/g, `<td style="${td}">`)}</tbody></table>`;
    return `<div class="card" style="margin-top:12px"><h3 style="margin:0 0 6px">COP de la máquina</h3>
      <p class="muted" style="margin:0 0 10px">Calor entregado dividido entre electricidad consumida, integrando las dos potencias en el tiempo. Solo cuenta mientras la máquina consume más de ${n(C.min_run_w, 0)} W (con la bomba sola no hay COP que medir). El desescarche, que es calor que la máquina pierde, baja el COP como en la realidad.</p>
      ${C.error ? `<p class="warn" style="margin:0 0 8px">${esc(C.error)}</p>` : ""}
      <div class="htgrid">
        ${cell("Ahora", C.now == null ? "—" : n(C.now, 2), C.now == null ? "máquina parada o lectura no creíble" : "calor entregado entre electricidad, este instante")}
        ${cell("Hoy", t && t.cop != null ? n(t.cop, 2) : "—", t ? `${n(t.th)} kWh de calor · ${n(t.el)} kWh eléctricos · ${n(t.hours)} h` : "sin consumo todavía")}
        ${cell("Últimos 30 días de invierno", w && w.cop != null ? n(w.cop, 2) : "—", w && w.days ? `${w.days} días · ${n(w.th, 0)} kWh de calor · ${n(w.el, 0)} kWh eléctricos` : "aún sin días completos")}
      </div>
      ${cmp ? `<p style="margin:12px 0 0"><b>Con el modelo o la previsión mandando, el COP medio fue ${n(cmp.with, 2)} (${cmp.days_with} días) y sin ellos, ${n(cmp.without, 2)} (${cmp.days_without} días): ${cmp.delta >= 0 ? "+" : ""}${n(cmp.delta, 2)}.</b></p>
        <p class="muted" style="margin:6px 0 0">Es una comparación entre días distintos, no una prueba: el tiempo de cada día cambia el COP por sí solo.</p>` : `<p class="muted" style="margin:12px 0 0">La comparación con y sin modelo o previsión aparece cuando hay al menos 3 días de invierno de cada tipo.</p>`}
      <details style="margin-top:10px"><summary class="muted" style="cursor:pointer">COP por temperatura exterior (invierno)</summary>${tbl(["Tramo", "Horas", "kWh calor", "kWh eléctricos", "COP"], bins)}</details>
      <details style="margin-top:8px"><summary class="muted" style="cursor:pointer">Últimos días</summary>${days ? tbl(["Día", "kWh calor", "kWh eléctricos", "COP", "Modo"], days) : `<p class="muted" style="margin:8px 0 0">Aún no hay días completos con consumo.</p>`}</details></div>`;
  }
  _htSavingsCard(st, cfg) {
    const Sv = st.savings || {}, meter = (cfg.extras || {}).energy_meter || "";
    const n2 = (v) => (v == null ? "—" : (+v).toLocaleString("es", { maximumFractionDigits: 2 }));
    const grp = (k, g) => `<div class="htf"><span>${k}</span><b style="font-size:18px">${g && g.kwh_per_hdd != null ? `${n2(g.kwh_per_hdd)} kWh/grado-día` : "—"}</b><small class="muted">${g ? g.n : 0} días válidos</small></div>`;
    let body = `<p class="muted" style="margin:10px 0 0">Enlaza un contador de energía acumulada en kWh (el de la casa o el de la máquina) para empezar a medir.</p>`;
    if (meter) {
      const t = Sv.today, st2 = Sv.state;
      const msg = st2 === "collecting" ? `Todavía no hay datos suficientes: faltan ${Sv.missing} días de cada tipo (con la previsión en uso y sin ella).`
        : Sv.delta_pct == null ? "Sin diferencia calculable todavía."
        : `Con la previsión, ${Math.abs(Sv.delta_pct).toLocaleString("es", { maximumFractionDigits: 1 })} % ${Sv.delta_pct <= 0 ? "menos" : "más"} de energía por grado-día${st2 === "provisional" ? " (provisional: faltan días para darlo por fiable)" : ""}.`;
      body = `${Sv.error ? `<p class="warn" style="margin:8px 0 0">${esc(Sv.error)}</p>` : ""}
        ${t ? `<p class="muted" style="margin:8px 0 0">Hoy (${esc(t.day)}): ${n2(t.kwh)} kWh en ${n2(t.hours)} h de lectura.</p>` : ""}
        <div class="htgrid" style="margin-top:12px">${grp("Sin previsión", Sv.without)}${grp("Con previsión", Sv.with)}</div>
        <p style="margin:10px 0 0"><b>${msg}</b></p>
        <p class="muted" style="margin:6px 0 0">${Sv.valid_compared || 0} días comparables, ${Sv.mixed || 0} descartados por estar a medias y ${Math.max((Sv.recorded || 0) - (Sv.valid || 0), 0)} por ser demasiado templados o incompletos.</p>`;
    }
    return `<div class="card" style="margin-top:12px"><h3 style="margin:0 0 6px">Ahorro medido con el contador</h3>
      <p class="muted" style="margin:0 0 10px">Cada día se anota la energía consumida y el frío que ha hecho (grados-día bajo ${n2(Sv.hdd_base || 18)} °C). Dividir una cosa por la otra quita el efecto de que un día haga más frío que otro, y así se comparan los días con la previsión en uso y los días sin ella.</p>
      <label class="htf"><span>Contador de energía (kWh, acumulado)</span>${this._htInput(["sensor"], "htextra", 'data-k="energy_meter"', meter, "sensor.…")}</label>${body}
      <p class="muted" style="margin:10px 0 0">Cómo medirlo bien: deja una o dos semanas con la previsión apagada y otras tantas con ella encendida, con tiempo parecido. Es una estimación: solo corrige el frío exterior, no la ocupación, el agua caliente, la fotovoltaica ni los cambios de tarifa, y no hay cifra hasta tener ${Sv.min_days || 7} días de cada tipo.</p></div>`;
  }
  _htTabZones() {
    const S = this._htS, st = S.st;
    const Z = { temp: "Temperatura", setpoint: "Consigna", overshoot: "Overshoot aprendido", lag: "Adelanto de precalentado (min)", occupied: "Zona en uso", schedule: "Horario",
      ramp_up: "Rampa de subida", ramp_down: "Rampa de bajada aprendida", cycles: "Ciclos aprendidos", slope: "Curva · pendiente", offset: "Curva · offset", cycle: "Ciclo de aprendizaje", err_ema: "Error de confort medio", inertia: "Inercia (min por grado)" };
    const V = { slope_value: "Pendiente de la curva", offset_value: "Offset de la curva" };
    const tlist = this._thermListOf(this._draft || this._cfg), focus = this._htFocus || null;
    const order = (S.cfg.zones || []).map((z, i) => ({ z, i })).sort((a, b) => (b.z.name === focus) - (a.z.name === focus));   // el que se viene a ajustar, primero
    const zones = order.map(({ z, i }) => {
      const te = tlist.find((x) => this._zoneOf(x, [z]) === z), open = z.name === focus || order.length === 1;
      const req = Object.entries(st.zone_fields).filter(([, f]) => f.required), opt = Object.entries(st.zone_fields).filter(([, f]) => !f.required);
      const f = ([k, m]) => `<label class="htf"><span>${esc(Z[k] || k)}</span>${this._htInput(m.domains, "htzone", `data-i="${i}" data-k="${esc(k)}"`, z[k])}</label>`;
      const vals = Object.entries(st.zone_values).map(([k, m]) => `<label class="htf"><span>${esc(V[k] || k)} <small class="muted">(si no hay entidad · por defecto ${m.default})</small></span>
        <input type="number" step="0.05" min="${m.min}" max="${m.max}" data-act="htzone" data-i="${i}" data-k="${esc(k)}" value="${z[k] ?? ""}" placeholder="${m.default}"></label>`).join("");
      const who = te ? `<span class="muted">Termostato: <b>${esc(te.name)}</b></span>` : `<span class="pill warn" title="Esta zona no corresponde a ningún termostato de la lista">sin termostato</span>`;
      return `<details class="card" style="margin-bottom:10px" ${open ? "open" : ""}><summary style="cursor:pointer;display:flex;gap:12px;align-items:center;flex-wrap:wrap"><b>${esc(z.name)}</b>${who}</summary><div class="row" style="margin:10px 0 8px"><input data-act="htzone" data-i="${i}" data-k="name" value="${esc(z.name)}" maxlength="40" aria-label="Nombre de la zona" style="max-width:240px">
          <button class="btn sm" data-act="htdelzone" data-i="${i}">${te ? "Quitar de la calefacción central" : "Quitar zona"}</button></div>
        <div class="htgrid">${req.map(f).join("")}</div>
        <div style="margin-top:10px"><div class="muted" style="margin-bottom:4px">Horario de confort de la zona <small>(propio; si enlazas una entidad de horario abajo, manda la entidad)</small></div>${this._htPlanHtml("z" + i, z.plan)}</div>
        <details style="margin-top:8px"><summary class="muted" style="cursor:pointer">Valores propios, datos aprendidos y entidades de la zona (opcionales)</summary><div class="htgrid" style="margin-top:8px">${vals}${opt.map(f).join("")}</div></details></details>`;
    }).join("");
    const D = S.detect, det = D ? (D.length ? `<div class="card" style="margin-bottom:12px"><h3 style="margin:0 0 6px">Zonas detectadas</h3>
        <p class="muted" style="margin:0 0 10px">Propuesta a partir de tus entidades: cada consigna se empareja con la sonda de temperatura de su mismo grupo, y cada termostato (climate) con temperatura es una zona por sí solo. Revísala antes de añadir; no se guarda nada hasta pulsar «Guardar cambios».</p>
        ${D.map((d, i) => `<label class="row" style="gap:10px;align-items:flex-start;margin-bottom:8px;cursor:pointer"><input type="checkbox" data-act="htdetpick" data-i="${i}" ${d.on ? "checked" : ""}>
          <span><b>${esc(d.name)}</b><br><small class="muted">${Object.entries(d.fields).map(([k, v]) => `${esc(k)}: ${esc(v)}`).join(" · ")}</small></span></label>`).join("")}
        <div class="row"><button class="btn pri" data-act="htdetadd">Añadir las marcadas</button><button class="btn" data-act="htdetcancel">Cancelar</button></div></div>`
      : `<div class="card" style="margin-bottom:12px"><p class="muted" style="margin:0 0 8px">No he encontrado ninguna zona nueva: ni termostatos con temperatura ni parejas de sonda y consigna (la consigna debe llevar «setpoint», «consigna» u «objetivo» en su id) que no estén ya en una zona. Puedes añadir la zona a mano.</p><button class="btn sm" data-act="htdetcancel">Cerrar</button></div>`) : "";
    return `<p class="muted" style="margin:0 0 10px">Las zonas salen de tus termostatos: en <b>Instalador › Termostatos</b> activa «Pide calor» en cada uno que deba tener en cuenta la máquina. Aquí solo se ajusta cada una (curva, precalentado, rampas y horario).</p>${det}${zones || `<p class="muted">Aún no hay zonas. Actívalas desde Termostatos.</p>`}
      <details style="margin-top:10px"><summary class="muted" style="cursor:pointer">Avanzado: zona sin termostato</summary><div class="row" style="margin-top:8px"><button class="btn" data-act="htdetectz">Detectar zonas</button><button class="btn" data-act="htaddzone">Añadir zona a mano</button></div></details>`;
  }
  /** Propone zonas: empareja cada consigna con la sonda de temperatura que comparte su prefijo de id (o su dispositivo) y busca las entidades opcionales de la misma zona. No guarda nada. */
  _htDetectZones() {
    const h = this._hass, S = this._htS, fieldsDef = S.st.zone_fields, st = h.states || {};
    const used = new Set(); (S.cfg.zones || []).forEach((z) => Object.values(z).forEach((v) => typeof v === "string" && used.add(v)));
    const toks = (id) => id.slice(id.indexOf(".") + 1).split("_");
    const startsWith = (a, b) => b.length <= a.length && b.every((t, i) => a[i] === t);
    const dev = (id) => ((h.entities || {})[id] || {}).device_id || "";
    const ids = Object.keys(st).sort();
    const num = (id) => Number.isFinite(parseFloat(st[id].state));
    const KW = /^(setpoint|consigna|target|objetivo)$/, NOT = /haier|impulsion|supply|acs|dhw|tank|deposito|curva|slope|offset|overshoot|lag|rampa/;
    // un sensor que lee la consigna («..._setpoint_leido») mide la consigna, no la temperatura de la estancia
    const temps = ids.filter((id) => id.startsWith("sensor.") && !used.has(id) && num(id) && !toks(id).some((x) => KW.test(x)) && (st[id].attributes.device_class === "temperature" || /°[CF]/.test(st[id].attributes.unit_of_measurement || "")));
    const sets = ids.filter((id) => /^(number|input_number)\./.test(id) && !used.has(id) && toks(id).some((t) => KW.test(t)) && !NOT.test(id));
    const taken = new Set(), out = [];
    for (const sp of sets) {
      const t = toks(sp), idx = t.findIndex((x) => KW.test(x)), stem = t.slice(0, idx);
      let cands = stem.length >= 2 ? temps.filter((x) => !taken.has(x) && startsWith(toks(x), stem)) : temps.filter((x) => !taken.has(x) && dev(sp) && dev(x) === dev(sp));
      if (!cands.length) continue;
      cands.sort((a, b) => a.length - b.length); const tmp = cands[0]; taken.add(tmp);
      const zt = stem.length ? stem[stem.length - 1] : "";
      const fields = { temp: tmp, setpoint: sp };
      const PAT = { overshoot: /overshoot/, lag: /lag|preheat|precal/, occupied: /en_uso|ocup|occupied|presenc/, ramp_up: /rampa_subida|ramp_up|rampa(?!_bajada)/, ramp_down: /rampa_bajada|ramp_down/, err_ema: /err.*ema|error.*confort/, inertia: /inercia.*hs|inertia/, cycles: /ciclos_aprendidos|learned_cycles|cycles_learned/, slope: /slope|pendiente/, offset: /offset/ };
      for (const [k, re] of Object.entries(PAT)) {
        const doms = (fieldsDef[k] || {}).domains || [];
        const m = ids.find((id) => !used.has(id) && doms.includes(id.split(".")[0]) && re.test(id) && zt && (toks(id).includes(zt) || startsWith(toks(id), stem)));
        if (m) fields[k] = m;
      }
      out.push({ zt, fields, area: this._area(tmp) || this._area(sp) || "", on: true });
    }
    // termostatos (climate): llevan la temperatura y la consigna en sus atributos, asi que cada uno es una zona por si solo
    for (const id of ids.filter((x) => x.startsWith("climate.") && !used.has(x))) {
      const a = st[id].attributes || {};
      if (st[id].state === "unavailable" || !Number.isFinite(parseFloat(a.current_temperature))) continue;
      out.push({ zt: "", fields: { temp: id, setpoint: id }, area: this._area(id), label: a.friendly_name || id.split(".")[1].replace(/_/g, " "), on: true });
    }
    const areaCount = {}; out.forEach((d) => { if (d.area) areaCount[d.area] = (areaCount[d.area] || 0) + 1; });
    out.forEach((d) => { d.name = (d.area && areaCount[d.area] === 1) ? d.area : (d.label || (d.zt ? d.zt.toUpperCase() : "Zona")); delete d.zt; delete d.area; delete d.label; });
    return out;
  }
  /** Termostatos de par que se pueden proponer: un sensor de temperatura y una consigna del mismo dispositivo o del mismo prefijo. */
  _thermDetect(d) {
    const h = this._hass, st = h.states || {}, reg = h.entities || {};
    const used = new Set((d.therms || []).flatMap((t) => [t.temp, t.setpoint].filter(Boolean)));
    const toks = (id) => id.slice(id.indexOf(".") + 1).split("_");
    const startsWith = (a, b) => b.length <= a.length && b.every((x, i) => a[i] === x);
    const dev = (id) => (reg[id] || {}).device_id || "";
    const config = (id) => !!(reg[id] || {}).entity_category || !!(reg[id] || {}).hidden;
    const ids = Object.keys(st).sort(), isNum = (id) => Number.isFinite(parseFloat(st[id].state));
    const KW = /^(setpoint|consigna|target|objetivo)$/;
    // un sensor que lee la consigna («..._setpoint_leido») mide la consigna, no la temperatura de la estancia
    const temps = ids.filter((id) => id.startsWith("sensor.") && !used.has(id) && !config(id) && isNum(id) && !toks(id).some((x) => KW.test(x)) && (st[id].attributes.device_class === "temperature" || /°[CF]/.test(st[id].attributes.unit_of_measurement || "")));
    const NOT = /^(impulsion|supply|flow|acs|dhw|tank|deposito|curva|slope|offset|overshoot|lag|rampa|antihielo|frost|calibracion|calibration|histeresis|hysteresis|limite|limit|min|max|minimo|maximo)$/;
    const sets = ids.filter((id) => /^(number|input_number)\./.test(id) && !used.has(id) && !config(id) && toks(id).some((x) => KW.test(x)) && !toks(id).some((x) => NOT.test(x)));
    const taken = new Set(), out = [];
    for (const sp of sets) {
      const t = toks(sp), idx = t.findIndex((x) => KW.test(x)), stem = t.slice(0, idx);
      const cands = (stem.length >= 2 ? temps.filter((x) => !taken.has(x) && startsWith(toks(x), stem)) : temps.filter((x) => !taken.has(x) && dev(sp) && dev(x) === dev(sp))).sort((a, b) => a.length - b.length);
      if (!cands.length) continue;
      taken.add(cands[0]);
      out.push({ temp: cands[0], setpoint: sp, zt: stem.length ? stem[stem.length - 1] : "", area: this._area(cands[0]) || this._area(sp) || "", on: true });
    }
    const areaCount = {}; out.forEach((x) => { if (x.area) areaCount[x.area] = (areaCount[x.area] || 0) + 1; });
    out.forEach((x) => { x.name = (x.area && areaCount[x.area] === 1) ? x.area : (x.zt ? x.zt.toUpperCase() : "Termostato"); delete x.zt; delete x.area; });
    return out;
  }
  /** Un termostato de sonda y consigna cuya «sonda» es en realidad la lectura de la consigna: la tarjeta enseñaría la consigna como temperatura. */
  _echoSensor(t) {
    if (!t || !t.temp) return false;
    const st = this._hass.states, re = /setpoint|consigna|objetivo/i, s = st[t.temp];
    return re.test(t.temp.slice(t.temp.indexOf(".") + 1)) || re.test((s && s.attributes && s.attributes.friendly_name) || "");
  }
  /** De dónde viene cada termostato, a partir de la integración que lo crea (no de marcas concretas). */
  _thermOrigin(e) {
    if (e.dom === "climate_group") return "Agrupado";
    if (e.dom === "thermo") return "Sonda + consigna";
    if (e.st && e.st.attributes && e.st.attributes.casa_mixed) return "Mixto";
    const p = (this._hass.entities?.[e.id] || {}).platform || "";
    const names = { generic_thermostat: "Virtual", zwave_js: "Z-Wave", mqtt: "MQTT", esphome: "ESPHome", zha: "Zigbee (ZHA)", homematicip_local: "Homematic", homematic: "Homematic", tuya: "Tuya", daikin: "Daikin", melcloud: "MELCloud", knx: "KNX", modbus: "Modbus" };
    return names[p] || p || "Climate";
  }
  /** Todos los termostatos de la casa en una sola lista: climate, de sonda y consigna, agrupados y virtuales. */
  _thermListOf(d) { return this._allWith(d).filter((e) => e.dom === "climate" || e.dom === "thermo" || e.dom === "climate_group"); }
  _thermOverviewHtml(d, areas, list, part) {
    const sel = "width:auto;max-width:190px;font:inherit;font-size:13px;padding:6px 8px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit";
    const deg = (v) => (Number.isFinite(+v) && v != null ? `${(+v).toLocaleString("es", { maximumFractionDigits: 1 })}°` : "—");
    const groupOf = (id) => (d.groups || []).find((g) => (g.members || []).includes(id));
    const ts = this._cfg.tsched || {}, O = this._outputs();
    const roomOpts = (cur, empty) => `<option value="">${empty}</option>` + areas.map(([id, n]) => `<option value="${esc(id)}" ${id === cur ? "selected" : ""}>${esc(n)}</option>`).join("");
    const selF = sel.replace("width:auto;max-width:190px", "width:100%");
    const rows = [...list].sort((a, b) => (!a.area - !b.area) || (a.area || "").localeCompare(b.area || "", "es") || a.name.localeCompare(b.name, "es")).map((e) => {
      const a = e.st.attributes, off = this._unavailable(e), g = e.dom === "climate" ? groupOf(e.id) : null;
      let room;
      if (e.dom === "thermo") room = `<select data-act="troom" data-tid="${esc(e.therm.id)}" style="${selF}" aria-label="Estancia">${roomOpts(e.therm.room || "", e.area ? `Auto (${esc(e.area)})` : "Auto")}</select>`;
      else if (e.dom === "climate_group") room = `<select data-act="groom" data-gid="${esc(e.group.id)}" style="${selF}" aria-label="Estancia">${roomOpts(e.group.room || "", e.area ? `Auto (${esc(e.area)})` : "Auto")}</select>`;
      else room = `<select data-act="rm" data-id="${esc(e.id)}" style="${selF}" aria-label="Estancia">${roomOpts(d.rooms[e.id] || "", e.area && !d.rooms[e.id] ? `Auto (${esc(e.area)})` : "Auto")}</select>`;
      const echo = e.dom === "thermo" && this._echoSensor(e.therm);
      const detail = [this._thermOrigin(e), g ? `en «${esc(g.name)}»` : "", echo ? `<span class="pill warn" title="La sonda de este termostato lee la consigna, no la temperatura de la estancia. Cámbiala por una sonda de temperatura.">la sonda es la consigna</span>` : ""].filter(Boolean).join(" · ");
      const temp = off ? `<span class="pill warn">sin datos</span>` : `${deg(a.current_temperature)}<i>→</i>${deg(a.temperature)}`;
      const vis = e.dom === "climate" && !g ? `<label class="tz" title="Mostrar en el panel del usuario"><input type="checkbox" data-act="vis" data-id="${esc(e.id)}" ${e.visible ? "checked" : ""} aria-label="Visible para el usuario"><span>Visible para el usuario</span></label>` : `<span class="muted">${g ? "Sale en el grupo" : "Siempre visible"}</span>`;
      const on = ts[e.id] && ts[e.id].on, oi = O.items[e.id];
      const hasOut = this._admin && (e.dom === "climate" || e.dom === "thermo") && !a.casa_mixed;   // el mixto lleva sus propias salidas
      const zn = this._th && this._th.cfg ? this._zoneOf(e, this._th.cfg.zones) : null;
      const canZone = this._admin && this._th && this._th.cfg && (e.dom === "thermo" || (e.dom === "climate" && !g));
      const nOut = oi && oi.switches ? oi.switches.length : 0;
      const chips = [on ? `<span class="pill" title="Tiene programación horaria activa">Horario</span>` : "", nOut ? `<span class="pill ${oi.on ? "" : "warn"}" title="Relés que enciende">${oi.on ? "Salidas" : "Salidas en pausa"} · ${nOut}</span>` : "",
        zn ? `<span class="pill" title="La calefacción central tiene en cuenta este termostato">Pide calor</span>` : "", e.dom === "climate" && !g && !e.visible ? `<span class="pill warn" title="No sale en el panel del usuario">Oculto</span>` : ""].filter(Boolean).join("");
      const open = this._topen === e.id;
      const vtItem = ((this._vtState().list) || []).find((v) => v.climate === e.id);
      const plat = (this._hass.entities?.[e.id] || {}).platform || "";
      let delBox;
      if (e.dom === "thermo") delBox = `<div class="opt"><b>Quitar el termostato</b><small>Deja de aparecer en la casa. No borra la sonda ni la consigna. Se quita al guardar cambios.</small><button class="btn sm" data-act="thdel" data-tid="${esc(e.therm.id)}">Quitar</button></div>`;
      else if (e.dom === "climate_group") delBox = `<div class="opt"><b>Eliminar el grupo</b><small>Sus termostatos vuelven a mostrarse sueltos. Se quita al guardar cambios.</small><button class="btn sm" data-act="gdel" data-gid="${esc(e.group.id)}">Eliminar grupo</button></div>`;
      else if (vtItem) delBox = `<div class="opt"><b>Eliminar el termostato</b><small>Lo creó Casa Panel: se borra de inmediato y se apagan sus salidas.</small><button class="btn sm" data-act="${vtItem.engine === "mixed" ? "mxdel" : "vtdel"}" ${vtItem.engine === "mixed" ? `data-vt="${esc(vtItem.id)}"` : `data-id="${esc(vtItem.id)}"`}>Eliminar</button></div>`;
      else delBox = `<div class="opt"><b>Quitar el termostato</b><small>Lo crea ${plat ? "la integración «" + esc(this._thermOrigin(e)) + "»" : "otra integración"} y Casa Panel no puede borrarlo. Para quitarlo, elimina ese dispositivo en Home Assistant. Aquí puedes ocultarlo del panel del usuario con «Visible».</small></div>`;
      const outBtn = hasOut ? `<div class="opt"><b>Salidas</b><small>Relés o electroválvulas que enciende este termostato.</small><button class="btn sm ${oi && oi.on ? "pri" : ""}" data-act="ouopen" data-id="${esc(e.id)}">${nOut ? (oi.on ? `Salidas · ${nOut}` : `En pausa · ${nOut}`) : "Configurar salidas"}</button></div>` : "";
      const schBtn = `<div class="opt"><b>Horario</b><small>Confort y eco por franjas de la semana.</small><button class="btn sm ${on ? "pri" : ""}" data-act="tsmodal" data-id="${esc(e.id)}">${on ? "Horario activo" : "Programar horario"}</button></div>`;
      const heatBox = canZone ? `<div class="opt"><b>Calefacción central</b><small>La máquina (aerotermia, caldera) tiene en cuenta este termostato.</small><label class="tz"><input type="checkbox" data-act="thzone" data-id="${esc(e.id)}" ${zn ? "checked" : ""} aria-label="Pide calor a la máquina"><span>Pide calor</span></label>${zn ? `<button class="btn sm" data-act="thadj" data-id="${esc(e.id)}" title="Curva, precalentado, rampas y horario de esta zona">Ajustes del cálculo</button>` : ""}</div>` : "";
      return `<div class="tlrow ${open ? "open" : ""}"><div class="tn"><b title="${esc(e.name)}">${esc(e.name)}</b><small>${detail}</small></div>
        <div class="tt" title="Temperatura actual → consigna">${temp}</div><div class="tro">${room}</div>
        <div class="tlst">${chips}<button class="btn sm ${open ? "pri" : ""}" data-act="tlopen" data-id="${esc(e.id)}" aria-expanded="${open}" title="Visible, salidas, horario y calefacción central de este termostato">${open ? "Cerrar" : "Ajustes"}</button></div></div>${open ? `<div class="tlmore"><div class="opt"><b>En el panel del usuario</b>${vis}</div>${outBtn}${schBtn}${heatBox}${delBox}</div>` : ""}`;
    }).join("");
    const by = { climate: 0, thermo: 0, climate_group: 0 }; list.forEach((e) => { by[e.dom]++; });
    const bits = [by.climate ? `${by.climate} climate` : "", by.thermo ? `${by.thermo} de sonda y consigna` : "", by.climate_group ? `${by.climate_group} agrupado${by.climate_group > 1 ? "s" : ""}` : ""].filter(Boolean).join(" · ");
    const heat = O.mode === "heat";
    const bar = this._admin ? `<div class="card" style="margin-bottom:12px"><div class="ouglobal">
        <div class="oulead"><b>Salidas de los termostatos</b><small>Cada termostato puede manejar uno o varios relés (electroválvulas) con este modo y este margen. Se configuran con el botón «Salidas» de su fila.</small></div>
        <div class="oucontrols">
          <div class="fld">Modo global<div class="ouseg" role="group" aria-label="Modo global"><button data-act="oumode" data-v="heat" class="heat ${heat ? "on" : ""}" aria-pressed="${heat}">Calor</button><button data-act="oumode" data-v="cool" class="cool ${heat ? "" : "on"}" aria-pressed="${!heat}">Frío</button></div></div>
          <div class="fld">Margen de histéresis<div class="oustep"><button data-act="oumstep" data-d="-1" aria-label="Bajar el margen">−</button><input type="number" data-act="oumargin" value="${O.margin}" min="0.1" max="2" step="0.1" aria-label="Margen en grados"><button data-act="oumstep" data-d="1" aria-label="Subir el margen">+</button></div></div>
        </div></div>
        <div class="ouglobal" style="margin-top:12px;padding-top:12px;border-top:1px solid var(--b)">
          <div class="oulead"><b>Condensación (solo en frío)</b><small>El suelo radiante no debe enfriarse por debajo del punto de rocío. Si el punto de rocío más el margen alcanza la temperatura del agua, se cierran los relés y no se abren hasta que pase. Sin lectura de humedad no se refrigera.</small></div>
          <div class="oucontrols">
            <label class="chk" style="margin:0"><input type="checkbox" data-act="oudewon" ${O.dew.enabled ? "checked" : ""}> <span>Proteger</span></label>
            ${O.dew.enabled ? `<div class="fld">Margen (°)<div class="oustep"><input type="number" data-act="oudewm" value="${O.dew.margin}" min="0.5" max="6" step="0.5" aria-label="Margen sobre el punto de rocío"></div></div>
            <div class="fld">Agua mínima (°)<div class="oustep"><input type="number" data-act="oudewmin" value="${O.dew.min_surface}" min="8" max="30" step="0.5" aria-label="Temperatura mínima del agua"></div></div>
            <div class="fld">Sonda del agua<input data-act="oudewsensor" value="${esc(O.dew.surface_sensor)}" list="ou-cold" placeholder="Ninguna" autocomplete="off" spellcheck="false" style="font:inherit;font-size:14px;padding:6px 8px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit;width:170px"></div>
            <datalist id="ou-cold">${Object.keys(this._hass.states).filter((id) => id.startsWith("sensor.") && this._hass.states[id].attributes.device_class === "temperature").map((id) => `<option value="${esc(id)}">${esc(this._name(id, this._hass.states[id]))}</option>`).join("")}</datalist>` : ""}
          </div></div>
        <details class="ouhow"><summary>Cómo funciona</summary><p style="margin:6px 0 0">En ${heat ? "calor" : "frío"}, los relés se ${heat ? "encienden si la temperatura baja" : "encienden si la temperatura sube"} de la consigna ${heat ? "menos" : "más"} el margen y se ${heat ? "apagan si sube" : "apagan si baja"} de la consigna ${heat ? "más" : "menos"} el margen. Dentro de esa banda no se toca nada. Se reevalúa al cambiar la temperatura o la consigna, al arrancar y cada 5 minutos.</p></details></div>` : "";
    if (part === "rules") return `<h2>Salidas y protección</h2><p class="muted" style="margin:0 0 12px">Ajustes comunes a las salidas a relés de todos los termostatos. Cada termostato elige sus relés en «Ajustes» de la lista.</p>${bar}`;
    return `<h2>Termostatos (${list.length})</h2>
      <p class="muted" style="margin:0 0 12px">${bits ? esc(bits) + ". " : ""}Los que forman parte de un grupo salen en el grupo y no sueltos. Pulsa «Ajustes» en uno para ver su horario, sus salidas y si pide calor a la máquina.</p>
      <div class="card tl">${rows ? `<div class="tlhead"><span>Termostato</span><span>Temp. → consigna</span><span>Estancia</span><span>Estado</span></div>${rows}` : `<p class="muted" style="margin:0">Aún no hay termostatos. Los «climate» de Home Assistant salen solos; los de sonda y consigna se detectan abajo.</p>`}</div>`;
  }
  /** Pestaña Termostatos: una lista, un asistente para añadir y los ajustes comunes de las salidas. */
  _thermTabHtml(d, areas, list, groupsHtml) {
    const sub = ["list", "add", "rules"].includes(this._tsub) ? this._tsub : "list", path = this._tadd || "";
    const nav = `<div class="itabs" role="tablist" style="margin-top:0">${[["list", "Lista"], ["add", "Añadir termostato"], ["rules", "Salidas y protección"]]
      .map(([k, v]) => `<button class="itab ${sub === k ? "on" : ""}" data-act="tsub" data-v="${k}">${v}</button>`).join("")}</div>`;
    if (sub === "list") return `${nav}${this._thermOverviewHtml(d, areas, list)}`;
    if (sub === "rules") return `${nav}${this._thermOverviewHtml(d, areas, list, "rules")}`;
    const back = `<p style="margin:0 0 12px"><button class="btn sm" data-act="tadd" data-v="">← Otras formas de añadir</button></p>`;
    let body;
    if (path === "pair") body = `${back}<h2>Una sonda y una consigna</h2>${this._thermSectionHtml(d, areas, true)}`;
    else if (path === "group") body = `${back}<h2>Juntar varios termostatos en uno</h2>${groupsHtml}`;
    else if (path === "equip") {
      const many = this._tequip === "many";
      body = `${back}<h2>Encender y apagar equipos según sondas</h2>
        <div class="row" style="gap:8px;margin:0 0 12px;flex-wrap:wrap"><button class="btn sm ${many ? "" : "pri"}" data-act="tequip" data-v="one">Un equipo (radiador, suelo radiante)</button>
          <button class="btn sm ${many ? "pri" : ""}" data-act="tequip" data-v="many">Varios equipos con una sola temperatura</button></div>
        ${many ? `<div class="mx">${this._mxHtml()}</div>` : `<div class="vt">${this._vtHtml()}</div>`}`;
    } else body = `<h2>Añadir un termostato</h2><p class="muted" style="margin:0 0 14px">Elige qué quieres controlar. Cada camino pide solo lo que necesita.</p>
      <div class="twz">
        <button class="twc" data-act="tsub" data-v="list"><b>Ya está en Home Assistant</b><small>Los termostatos «climate» salen solos en la Lista, con su estancia y su horario. No hay nada que crear: si falta alguno, mira que esté visible en Dispositivos.</small></button>
        <button class="twc" data-act="tadd" data-v="pair"><b>Una sonda y una consigna</b><small>Para equipos Modbus, ESPHome o PLC que no son un termostato de Home Assistant. Se detectan solos.</small></button>
        <button class="twc" data-act="tadd" data-v="equip"><b>Encender y apagar equipos según sondas</b><small>Radiadores, suelo radiante, o varios equipos (suelo y fancoil) que comparten una temperatura.</small></button>
        <button class="twc" data-act="tadd" data-v="group"><b>Juntar varios termostatos en uno</b><small>Se muestra la temperatura media y, al cambiar la consigna, se aplica a todos.</small></button>
      </div>`;
    return `${nav}${body}`;
  }
  _thermSectionHtml(d, areas, inner) {
    const sel = "width:auto;font:inherit;font-size:14px;padding:7px 9px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit";
    const fname = (id) => { const s = this._hass.states[id]; return s ? this._name(id, s) : id; };
    const list = (d.therms || []).map((t) => `<div class="card" style="margin-bottom:8px"><div class="row" style="flex-wrap:wrap;gap:8px">
        <input data-act="tname" data-tid="${esc(t.id)}" value="${esc(t.name)}" maxlength="60" aria-label="Nombre" style="flex:1;min-width:140px;font:inherit;font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
        <select data-act="troom" data-tid="${esc(t.id)}" style="${sel}"><option value="">Estancia: la de sus entidades</option>${areas.map(([id, n]) => `<option value="${esc(id)}" ${t.room === id ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>
        <button class="btn sm" data-act="thdel" data-tid="${esc(t.id)}">Quitar</button></div>
        <small class="muted">Temperatura: ${esc(fname(t.temp))} · Consigna: ${t.setpoint ? esc(fname(t.setpoint)) : "sin consigna (solo muestra la temperatura)"}</small></div>`).join("");
    const D = this._tDet, det = D ? (D.length ? `<div class="card" style="margin-bottom:10px"><h3 style="margin:0 0 6px">Termostatos detectados</h3>
        <p class="muted" style="margin:0 0 8px">Cada consigna se empareja con la sonda de temperatura de su mismo dispositivo o prefijo. Revisa la propuesta: no se guarda nada hasta pulsar «Guardar cambios».</p>
        ${D.map((x, i) => `<label class="row" style="gap:8px;margin-bottom:6px;cursor:pointer"><input type="checkbox" data-act="tdetpick" data-i="${i}" ${x.on ? "checked" : ""}>
          <span><b>${esc(x.name)}</b> <small class="muted">${esc(fname(x.temp))} · ${esc(fname(x.setpoint))}</small></span></label>`).join("")}
        <div class="row" style="gap:8px;margin-top:8px"><button class="btn pri" data-act="tdetadd">Añadir los marcados</button><button class="btn" data-act="tdetcancel">Cancelar</button></div></div>`
      : `<p class="muted">No se ha encontrado ningún termostato nuevo con sonda y consigna emparejables. Los termostatos «climate» ya salen solos; si los tuyos tienen otros nombres, añádelos desde Dispositivos.</p>`) : "";
    return `${inner ? "" : "<h2>Termostatos por sonda y consigna</h2>"}
      <p class="muted" style="margin:0 0 10px">Para equipos que no son un termostato de Home Assistant (Modbus, ESPHome, PLC…): una sonda de temperatura y su consigna forman un termostato con la misma tarjeta que cualquier otro. Subir o bajar la consigna cambia el valor de esa entidad, solo al pulsar el botón.</p>
      ${list}${det}<button class="btn" data-act="tdetect">Detectar termostatos</button>`;
  }
  /* ---------- vista de máquina (aerotermia…) guiada por el perfil ---------- */
  _mpIdOf(e, pre) { if (!pre) return e; const i = e.indexOf("."); return `${e.slice(0, i)}.${pre}_${e.slice(i + 1)}`; }
  _mpId(e) { return this._mpIdOf(e, this._mp.prefix); }
  _mpAllOf(P) {
    if (!P) return [];
    return [...Object.values(P.header || {}), ...(P.metrics || []).map((m) => m.e), ...P.sections.flatMap((x) => x.items.map((i) => i.e))];
  }
  _mpAll() { return this._mpAllOf(this._mp && this._mp.panel); }
  /** Cuántas de las entidades de una vista existen en esta casa. */
  _mpFound(v) {
    if (!v || !v.panel || !this._hass) return { n: 0, total: 0 };
    const st = this._hass.states, all = this._mpAllOf(v.panel);
    return { n: all.filter((e) => st[this._mpIdOf(e, v.prefix)]).length, total: all.length };
  }
  _mpActive(v) { return this._mpFound(v).n >= 3; }
  _mpSignature() { const st = this._hass.states; return this._mpAll().map((e) => { const s = st[this._mpId(e)]; return s ? s.state : "-"; }).join("|"); }
  _mpVal(item) {
    const s = this._hass.states[this._mpId(item.e)];
    if (!s || s.state === "unavailable" || s.state === "unknown") return { s, text: "—", ok: false };
    const n = parseFloat(s.state), dec = item.dec ?? 1;
    if (["text", "fault"].includes(item.type) || !Number.isFinite(n) || item.type === "text") return { s, text: s.state, ok: true };
    return { s, text: n.toLocaleString("es", { minimumFractionDigits: dec, maximumFractionDigits: dec }), ok: true };
  }
  _mpTile(it) {
    const v = this._mpVal(it), id = this._mpId(it.e), u = it.unit ?? (v.s && v.s.attributes.unit_of_measurement) ?? "";
    return `<div class="mtile" data-act="mhist" data-id="${esc(id)}" data-n="${esc(it.label)}" role="button" tabindex="0"><div class="mlab">${esc(it.label)}</div>
      <div class="mval ${esc(mpTone(it, v.ok && v.s ? v.s.state : ""))} ${it.type === "text" ? "txt" : ""}">${esc(v.text)}${v.ok && u && it.type !== "text" ? `<small>${esc(u)}</small>` : ""}</div></div>`;
  }
  _mpItem(it) {
    const id = this._mpId(it.e), s = this._hass.states[id], a = (s && s.attributes) || {}, na = !s || s.state === "unavailable";
    switch (it.type) {
      case "pill": return `<div class="mpill ${s && s.state === "on" ? "on" : ""}"><i></i>${esc(it.label)}</div>`;
      case "fault": { const v = this._mpVal(it), bad = v.ok && !/^(0|0\.0|none|ninguno)?$/i.test(String(v.text).trim()); return `<div class="mfault ${bad ? "bad" : ""}"><i></i><span>${esc(it.label)}</span><b>${esc(v.text)}</b></div>`; }
      case "choice": {
        const cur = s ? s.state : "", opts = (a.options || []);
        return `<div class="mcard mwide"><div class="mrow"><span class="mname">${esc(it.label)}</span><span class="mchips">${Object.entries(it.options).filter(([k]) => !opts.length || opts.includes(k))
          .map(([k, l]) => `<button class="btn sm ${cur === k ? "on" : ""}" data-act="mchoice" data-id="${esc(id)}" data-o="${esc(k)}" ${na ? "disabled" : ""}>${esc(l)}</button>`).join("")}</span></div></div>`;
      }
      case "number": {
        const v = parseFloat(s && s.state), min = it.min ?? a.min, max = it.max ?? a.max, step = it.step ?? a.step ?? 1;
        return `<div class="mcard"><div class="mname" style="margin-bottom:8px">${esc(it.label)}</div><div class="row" style="gap:8px">
          <input class="mnum" type="number" data-act="mnum" data-id="${esc(id)}" ${Number.isFinite(+min) ? `min="${min}"` : ""} ${Number.isFinite(+max) ? `max="${max}"` : ""} step="${step}" value="${Number.isFinite(v) ? v : ""}" ${na ? "disabled" : ""} aria-label="${esc(it.label)}">
          <span class="muted">${esc(a.unit_of_measurement || "")}</span></div>${it.note ? `<div class="mnote">${esc(it.note)}</div>` : ""}</div>`;
      }
      default: return this._mpTile(it);
    }
  }
  _mpSection(sec) {
    const vals = sec.items.filter((i) => i.type === "value"), sws = sec.items.filter((i) => i.type === "switch"), rest = sec.items.filter((i) => i.type !== "value" && i.type !== "switch");
    let html = "";
    if (rest.length) {
      const wide = rest.filter((i) => i.type === "choice"), cells = rest.filter((i) => i.type !== "choice");
      html += wide.map((i) => this._mpItem(i)).join("");
      if (cells.length) html += `<div class="mgrid" style="--c:${sec.cols || 3}">${cells.map((i) => this._mpItem(i)).join("")}</div>`;
    }
    if (vals.length || sws.length) {
      const row = (i) => { const v = this._mpVal(i), u = i.unit ?? (v.s && v.s.attributes.unit_of_measurement) ?? ""; return `<div class="mrow"><span class="mname">${esc(i.label)}</span><span class="mv">${esc(v.text)}${v.ok && u ? ` ${esc(u)}` : ""}</span></div>`; };
      let g = null;
      const sw = (i) => { const s = this._hass.states[this._mpId(i.e)], head = i.group && i.group !== g ? `<div class="msub">${esc(i.group)}</div>` : ""; g = i.group || g;
        return `${head}<div class="mrow"><span class="mname">${esc(i.label)}</span><button class="sw ${s && s.state === "on" ? "on" : ""}" data-act="mtoggle" data-id="${esc(this._mpId(i.e))}" aria-label="${esc(i.label)}" ${!s || s.state === "unavailable" ? "disabled" : ""}></button></div>`; };
      html += `<div class="mgrid" style="--c:2">${vals.length ? `<div class="mcard">${vals.map(row).join("")}</div>` : ""}${sws.length ? `<div class="mcard">${sws.map(sw).join("")}</div>` : ""}</div>`;
    }
    return `<div class="mlabel">${esc(sec.title)}</div>${html}`;
  }
  _renderMachine() {
    const P = this._mp.panel, st = this._hass.states, h = P.header || {};
    const on = h.on ? st[this._mpId(h.on)] : null, mode = h.mode ? st[this._mpId(h.mode)] : null;
    const head = `<div class="mhead"><span class="mdot ${on && on.state === "on" ? "on" : ""}"></span><span class="mtitle">${esc(P.title)}</span><span class="sp"></span>
      <span class="muted">${on ? (on.state === "on" ? "En marcha" : on.state === "off" ? "Parada" : "—") : ""}</span>${mode && !["unavailable", "unknown"].includes(mode.state) ? `<span class="mchip">${esc(mode.state)}</span>` : ""}</div>`;
    const metrics = (P.metrics || []).length ? `<div class="mgrid" style="--c:3;margin-top:10px">${P.metrics.map((m) => this._mpTile(m)).join("")}</div>` : "";
    let out = "", i = 0;
    while (i < P.sections.length) {
      if (P.sections[i].half && P.sections[i + 1] && P.sections[i + 1].half) { out += `<div class="mpair"><div>${this._mpSection(P.sections[i])}</div><div>${this._mpSection(P.sections[i + 1])}</div></div>`; i += 2; }
      else { out += this._mpSection(P.sections[i]); i++; }
    }
    return `<div class="machine">${head}${metrics}${out}</div>`;
  }
  /* ---------- generar, editar, exportar e importar la vista de una máquina ---------- */
  _mpDevices() {
    const h = this._hass, cnt = {};
    for (const [id, r] of Object.entries(h.entities || {})) if (r.device_id && h.states[id] && !r.hidden && ["sensor", "binary_sensor", "number", "select", "switch"].includes(id.split(".")[0])) cnt[r.device_id] = (cnt[r.device_id] || 0) + 1;
    return Object.entries(cnt).filter(([, n]) => n >= 3).map(([id, n]) => { const dv = (h.devices || {})[id] || {}; return { id, n, name: dv.name_by_user || dv.name || id }; }).sort((a, b) => a.name.localeCompare(b.name, "es"));
  }
  _mpGenerate(deviceId) {
    const h = this._hass, dv = (h.devices || {})[deviceId] || {}, name = dv.name_by_user || dv.name || "Equipo";
    const items = Object.entries(h.entities || {}).filter(([id, r]) => r.device_id === deviceId && h.states[id] && !r.hidden).map(([id]) => {
      const st = h.states[id], a = st.attributes || {};
      return { id, name: a.friendly_name || id, unit: a.unit_of_measurement || "", dc: a.device_class || "", options: a.options, state: st.state };
    });
    const r = buildMachinePanel(items, name);
    if (!r.total) { this._flash("Ese dispositivo no tiene entidades que mostrar"); return; }
    this._mg = { panel: r.panel, skipped: r.skipped, name, from: "device" };
    this._render();
  }
  _mpEditorHtml() {
    const G = this._mg; if (!G) return "";
    const P = G.panel, TONES = [["neutral", "Neutro"], ["warm", "Cálido"], ["blue", "Frío"], ["accent", "Verde"]];
    const secs = P.sections.map((sec, si) => `<div class="mgsec"><div class="row" style="gap:8px;margin-bottom:8px">
        <input data-act="mgstitle" data-s="${si}" value="${esc(sec.title)}" maxlength="40" aria-label="Título de la sección">
        <select data-act="mgscols" data-s="${si}" aria-label="Columnas">${[1, 2, 3, 4].map((c) => `<option value="${c}" ${c === (sec.cols || 3) ? "selected" : ""}>${c} col.</option>`).join("")}</select>
        <button class="btn sm" data-act="mgsdel" data-s="${si}">Quitar sección</button></div>
      ${sec.items.map((it, ii) => `<div class="mgit"><input data-act="mgilabel" data-s="${si}" data-i="${ii}" value="${esc(it.label)}" maxlength="60" aria-label="Nombre">
        <span class="muted mgtype">${esc(it.type)}</span>
        ${it.type === "metric" ? `<select data-act="mgitone" data-s="${si}" data-i="${ii}" aria-label="Color">${TONES.map(([v, l]) => `<option value="${v}" ${v === (it.tone || "neutral") ? "selected" : ""}>${l}</option>`).join("")}</select>
          <input class="mgrange" type="number" step="any" data-act="mgirfrom" data-s="${si}" data-i="${ii}" placeholder="por encima de…" value="${it.ranges && it.ranges[0] && it.ranges[0].to !== undefined ? it.ranges[0].to : ""}" aria-label="Cambiar de color por encima de este valor">
          <select data-act="mgirtone" data-s="${si}" data-i="${ii}" aria-label="Color por encima del umbral">${TONES.map(([v, l]) => `<option value="${v}" ${v === ((it.ranges && it.ranges[1] && it.ranges[1].tone) || "warm") ? "selected" : ""}>${l}</option>`).join("")}</select>` : ""}
        <button class="btn sm" data-act="mgimove" data-s="${si}" data-i="${ii}" data-d="-1" aria-label="Subir">↑</button><button class="btn sm" data-act="mgimove" data-s="${si}" data-i="${ii}" data-d="1" aria-label="Bajar">↓</button>
        <button class="btn sm" data-act="mgidel" data-s="${si}" data-i="${ii}" aria-label="Quitar">×</button></div>`).join("")}</div>`).join("");
    const total = P.sections.reduce((n, x) => n + x.items.length, 0);
    return `<div class="card"><div class="row" style="gap:8px;margin-bottom:10px"><b>Vista de «${esc(P.nav)}»</b><span class="sp"></span><span class="muted">${total} elementos${G.skipped ? ` · ${G.skipped} sin soporte (botones, termostatos…)` : ""}</span></div>
      <label class="fld">Nombre en el menú<input data-act="mgnav" value="${esc(P.nav)}" maxlength="40"></label>
      <p class="muted" style="margin:0 0 10px">${P.prefix ? `Las entidades se buscan por el prefijo «${esc(P.prefix)}»; en otra casa basta con poner el suyo.` : "Esta vista usa los identificadores completos de las entidades, así que solo vale para esta casa."}</p>
      ${secs}
      <div class="row" style="gap:8px;flex-wrap:wrap;margin-top:12px"><button class="btn" data-act="mguse">Usar esta vista</button><button class="btn" data-act="mgexport">Exportar perfil</button><button class="btn" data-act="mgdiscard">Descartar</button></div></div>`;
  }
  _mgSave() {
    const G = this._mg; if (!G) return;
    G.panel.sections = G.panel.sections.filter((x) => x.items.length);
    if (!G.panel.sections.length) { this._flash("La vista no tiene ningún elemento"); return; }
    const vs = this._mpDraftViews(this._draft), cur = G.editId && vs.find((x) => x.id === G.editId);
    if (cur) { cur.panel = G.panel; if (G.panel.prefix) cur.prefix = G.panel.prefix; }
    else if (vs.length >= 6) { this._flash("Una casa admite hasta 6 vistas de máquina"); return; }
    else vs.push({ id: this._mpNewId(vs), profile: "", panel: G.panel, ...(G.panel.prefix ? { prefix: G.panel.prefix } : {}) });
    this._mg = null; this._markDirty(); this._render(); this._flash(cur ? "Vista actualizada: pulsa Guardar cambios" : "Vista añadida: pulsa Guardar cambios");
  }
  _mgExport() {
    const G = this._mg; if (!G) return;
    const id = (G.panel.nav || "equipo").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40) || "equipo";
    const prof = { id: id.length < 2 ? id + "_x" : id, name: G.panel.nav, kind: "heat_pump", status: "theoretical", panel_only: true, notes: "Vista de máquina generada desde un dispositivo. Pendiente de verificar en una instalación real.", panel: G.panel };
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(prof, null, 2) + "\n"], { type: "application/json" })); a.download = `${prof.id}.json`; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  async _mgImport(input) {
    const f = input.files && input.files[0]; if (!f) return;
    try {
      const j = JSON.parse(await f.text()), panel = j && (j.panel || (j.sections ? j : null));
      if (!panel || !Array.isArray(panel.sections) || !panel.sections.length) throw new Error("sin vista");
      this._mg = { panel: { nav: String(panel.nav || j.name || "Equipo").slice(0, 40), title: String(panel.title || panel.nav || j.name || "Equipo").slice(0, 40), prefix: typeof panel.prefix === "string" ? panel.prefix : "", header: panel.header || {}, metrics: panel.metrics || [], sections: panel.sections }, skipped: 0, name: panel.nav || j.name, from: "file" };
      this._render(); this._flash("Perfil importado: revisa la vista y pulsa Usar esta vista");
    } catch { this._flash("Ese archivo no es un perfil de vista válido"); }
    input.value = "";
  }
  /** Las vistas de máquina del borrador. Una casa guardada con una sola vista (formato antiguo) pasa a la lista. */
  _mpDraftViews(d) {
    const old = d.machine || {};
    if (!Array.isArray(d.machines)) d.machines = [];
    if (!d.machines.length && (old.profile || old.panel)) d.machines = [{ id: "main", ...old }];
    d.machine = {};
    return d.machines;
  }
  _mpNewId(vs) { let n = 1; while (vs.some((x) => x.id === `m${n}`)) n++; return `m${n}`; }
  async _mpDetect() {
    try {
      const r = await this._hass.callWS({ type: "casa_panel/machine_detect" }), have = this._mpDraftViews(this._draft);
      this._mpDet = (r.machines || []).filter((x) => !have.some((m) => m.profile === x.profile && (m.prefix || "") === x.prefix));
    } catch (_) { this._mpDet = null; this._flash("No se pudo buscar equipos"); }
    this._render();
  }
  _mpSetupHtml(d) {
    const views = this._mpDraftViews(d), A = (this._mpData && this._mpData.available) || [], det = this._mpDet;
    const rows = views.map((m) => {
      const prof = A.find((x) => x.id === m.profile), panel = m.panel || null;
      const served = (this._views || []).find((v) => v.id === m.id && v.profile === (m.profile || "") && v.prefix === (m.prefix || (panel ? panel.prefix : prof ? prof.prefix : "")));
      const f = served ? this._mpFound(served) : null;
      return `<div class="card"><div class="row" style="gap:8px;flex-wrap:wrap">
        <input data-act="mvname" data-id="${esc(m.id)}" value="${esc(m.name || "")}" placeholder="${esc(panel ? panel.nav : prof ? prof.nav : "Nombre en el menú")}" maxlength="40" aria-label="Nombre en el menú">
        <span class="muted">${esc(prof ? prof.name : panel ? "Vista propia" : m.profile || "")}</span>
        <input data-act="mvprefix" data-id="${esc(m.id)}" value="${esc(m.prefix || "")}" placeholder="${esc(panel ? panel.prefix : prof ? prof.prefix : "prefijo")}" maxlength="60" aria-label="Prefijo de sus entidades" ${panel && panel.prefix === "" ? "disabled" : ""}>
        <span class="sp"></span>
        ${panel ? `<button class="btn sm" data-act="mgedit" data-id="${esc(m.id)}">Editar</button>` : ""}
        <button class="btn sm" data-act="mvdel" data-id="${esc(m.id)}">Quitar</button></div>
        <p class="muted" style="margin:8px 0 0">${f ? `Se encuentran ${f.n} de ${f.total} entidades.${f.n < 3 ? " Con menos de 3 la vista no aparece: revisa el prefijo." : ""}` : "Guarda los cambios para ver cuántas entidades se encuentran."}</p></div>`;
    }).join("");
    const found = det === null || det === undefined ? "" : det.length
      ? `<div class="card" style="margin-top:10px"><p class="muted" style="margin:0 0 8px">Equipos encontrados en esta casa:</p>${det.map((x) => `<div class="row" style="gap:8px;margin-bottom:6px"><span>${esc(x.name)}</span><span class="muted">prefijo «${esc(x.prefix)}» · ${x.found} de ${x.total} entidades</span><span class="sp"></span>
          <button class="btn sm" data-act="mvadd" data-p="${esc(x.profile)}" data-x="${esc(x.prefix)}">Añadir</button></div>`).join("")}</div>`
      : `<p class="muted" style="margin:10px 0 0">No he encontrado ningún equipo conocido (o ya están todos añadidos). Si el tuyo no está, genera su vista desde un dispositivo, más abajo.</p>`;
    return `<h2>Vistas de máquina</h2>
      <p class="muted" style="margin:0 0 10px">Una página por equipo (aerotermia, etc.) con todas sus lecturas y controles. Cada casa puede tener hasta 6, cada una con su prefijo.</p>
      ${rows || `<p class="muted">Todavía no hay ninguna.</p>`}
      <div class="row" style="gap:8px;flex-wrap:wrap;margin-top:10px"><button class="btn" data-act="mvdetect">Detectar equipos</button>
        <select data-act="mvprof" aria-label="Equipo"><option value="">Añadir a mano…</option>${A.map((x) => `<option value="${esc(x.id)}">${esc(x.name)}</option>`).join("")}</select>
        <input data-act="mvpre" placeholder="prefijo (opcional)" maxlength="60" aria-label="Prefijo"><button class="btn" data-act="mvaddm">Añadir</button></div>
      ${found}
      ${this._mg ? this._mpEditorHtml() : `<div class="card" style="margin-top:10px"><p class="muted" style="margin:0 0 10px">¿Otra máquina? Genera su vista desde un dispositivo de Home Assistant: agrupa sus entidades por tipo y luego la ajustas.</p>
        <div class="row" style="gap:8px;flex-wrap:wrap"><select data-act="mgdev" aria-label="Dispositivo"><option value="">Elige un dispositivo…</option>${this._mpDevices().map((x) => `<option value="${esc(x.id)}">${esc(x.name)} (${x.n})</option>`).join("")}</select>
          <button class="btn" data-act="mggen">Generar vista</button>
          <label class="btn">Importar perfil<input type="file" accept="application/json,.json" hidden data-act="mgfile"></label></div></div>`}`;
  }
  /* ---------- programación horaria de cada termostato ---------- */
  /** «on» (confort) u «off» (eco) ahora mismo según un horario. */
  _tsSlot(e, d = new Date()) {
    const day = (d.getDay() + 6) % 7, m = d.getHours() * 60 + d.getMinutes(), mn = (t) => (t === "24:00" ? 1440 : parseInt(t.slice(0, 2), 10) * 60 + parseInt(t.slice(3, 5), 10));
    return (e.plan || []).some((b) => b.days.includes(day) && mn(b.start) <= m && m < mn(b.end)) ? "on" : "off";
  }
  _tsGridFromPlan(plan) {
    const g = Array.from({ length: 7 }, () => Array(24).fill(false)), mn = (t) => (t === "24:00" ? 1440 : parseInt(t.slice(0, 2), 10) * 60 + parseInt(t.slice(3, 5), 10));
    for (const b of plan || []) for (const d of b.days) for (let h = 0; h < 24; h++) { const mid = h * 60 + 30; if (mid >= mn(b.start) && mid < mn(b.end)) g[d][h] = true; }
    return g;
  }
  _tsPlanFromGrid(g) {
    const hh = (h) => (h === 24 ? "24:00" : String(h).padStart(2, "0") + ":00"), runs = new Map();
    for (let d = 0; d < 7; d++) for (let h = 0; h < 24; h++) {
      if (!g[d][h] || (h > 0 && g[d][h - 1])) continue;
      let e = h; while (e < 24 && g[d][e]) e++;
      const k = h + "-" + e; if (!runs.has(k)) runs.set(k, { days: [], start: hh(h), end: hh(e), h }); runs.get(k).days.push(d);
    }
    return [...runs.values()].sort((a, b) => a.h - b.h || a.days[0] - b.days[0]).map(({ days, start, end }) => ({ days, start, end }));
  }
  _tsCardHtml(id, a) {
    const ts = (this._cfg.tsched || {})[id], ok = ts && ts.comfort != null && ts.eco != null, cur = Number(a.temperature);
    const chip = (m, label, on) => `<button class="btn sm ${on ? "on" : ""}" data-act="tsmode" data-m="${m}" data-id="${esc(id)}">${label}</button>`;
    const modes = ok ? `<div class="chips" style="justify-content:center">${chip("comfort", "Confort", !ts.on && cur === ts.comfort)}${chip("eco", "Eco", !ts.on && cur === ts.eco)}${chip("auto", "Auto", !!ts.on)}</div>` : "";
    const sub = ts && ts.on ? `Ahora: ${this._tsSlot(ts) === "on" ? "Confort" : "Eco"}` : ts && (ts.plan || []).length ? "En pausa" : "Sin programar";
    return `${modes}<button class="tsrow" data-act="tsmodal" data-id="${esc(id)}"><span>Programación horaria</span><small>${sub}</small></button>`;
  }
  _tsOpenModal(id) {
    const ts = (this._cfg.tsched || {})[id] || {}, e = this._all().find((x) => x.id === id);
    this._ts = { key: id, name: e ? e.name : id, comfort: ts.comfort ?? 21, eco: ts.eco ?? 17, on: !!ts.on, grid: this._tsGridFromPlan(ts.plan), err: "", busy: false, down: false, paint: true };
    this._render();
  }
  _tsClose() { this._ts = null; this._render(); }

  /* ---------- salidas de los termostatos (relés de electroválvula) ---------- */
  _outputs() {
    const o = this._cfg.outputs || {};
    const dw = o.dew || {};
    return { mode: o.mode === "cool" ? "cool" : "heat", margin: Number.isFinite(+o.margin) ? +o.margin : 0.3, items: o.items || {},
      dew: { enabled: dw.enabled !== false, margin: Number.isFinite(+dw.margin) ? +dw.margin : 2, min_surface: Number.isFinite(+dw.min_surface) ? +dw.min_surface : 18, surface_sensor: dw.surface_sensor || "" } };
  }
  _ouStore(outputs) { this._cfg.outputs = outputs; if (this._draft) this._draft.outputs = JSON.parse(JSON.stringify(outputs)); }
  async _ouGlobal(patch) {
    try { const r = await this._hass.callWS({ type: "casa_panel/outputs_global", ...patch }); this._ouStore(r.outputs); this._flash("Guardado"); }
    catch (e) { this._flash("No se pudo guardar: " + (e.message || e.code || "error")); }
    this._render();
  }
  _ouEntity(key) { return this._all().find((x) => x.id === key); }
  _ouOpen(key) {
    const e = this._ouEntity(key); if (!e) return;
    const it = this._outputs().items[key];
    this._ou = { key, name: e.name, on: it ? !!it.on : true, switches: it ? [...it.switches] : [], respect: it ? it.respect_off !== false : true, dew: it ? it.dew !== false : true, humidity: (it && it.humidity) || "", prop: it && it.prop ? { ...it.prop } : { on: false, period_min: 15, band: 1 }, q: "", err: "", busy: false, status: null, existing: !!it };
    this._render();
    this._hass.callWS({ type: "casa_panel/outputs_status" }).then((r) => { if (this._ou && this._ou.key === key) { this._ou.status = (r.last || {})[key] || null; this._ouRefresh(); } }).catch(() => {});
  }
  _ouClose() { this._ou = null; this._render(); }
  _ouRefresh() { const el = this.shadowRoot.querySelector(".hback.ou"); if (!el || !this._ou) return; const sc = el.scrollTop; el.innerHTML = this._ouInner(); el.scrollTop = sc; }
  _ouOwners() { const m = {}; const its = this._outputs().items; for (const k in its) if (its[k].on && k !== (this._ou && this._ou.key)) for (const sw of its[k].switches) m[sw] = k; return m; }
  _ouCandidates() {
    const h = this._hass, q = (this._ou.q || "").trim().toLowerCase(), owners = this._ouOwners();
    return Object.keys(h.states).filter((id) => /^(switch|valve)\./.test(id) && !this._ou.switches.includes(id)).map((id) => ({ id, name: this._name(id, h.states[id]), owner: owners[id] }))
      .filter((x) => !q || x.name.toLowerCase().includes(q) || x.id.includes(q)).sort((a, b) => a.name.localeCompare(b.name, "es")).slice(0, 30);
  }
  _ouResultsHtml() {
    const rows = this._ouCandidates(), ownerName = (k) => { const e = this._ouEntity(k); return e ? e.name : k; };
    return rows.map((x) => x.owner ? `<span class="ouchip pick used" title="Ya lo controla otro termostato">${esc(x.name)} · de ${esc(ownerName(x.owner))}</span>`
      : `<span class="ouchip pick" role="button" tabindex="0" data-act="oupick" data-id="${esc(x.id)}" title="${esc(x.id)}">${esc(x.name)}</span>`).join("") || `<span class="muted">Ningún interruptor o válvula coincide.</span>`;
  }
  _ouInner() {
    const U = this._ou, O = this._outputs(), h = this._hass, e = this._ouEntity(U.key), a = (e && e.st.attributes) || {};
    const f = (v) => (Number.isFinite(+v) && v != null ? (+v).toLocaleString("es", { maximumFractionDigits: 1 }) + "°" : "sin lectura");
    const heat = O.mode === "heat", m = O.margin.toLocaleString("es");
    const dec = ouDecide(O.mode, +a.current_temperature, +a.temperature, O.margin);
    const stateOf = (id) => { const st = h.states[id]; return !st ? "no existe" : ["unavailable", "unknown"].includes(st.state) ? "sin conexión" : ["on", "open", "opening"].includes(st.state) ? "encendido" : "apagado"; };
    const sel = U.switches.map((id) => `<span class="ouchip">${esc(this._name(id, h.states[id] || { attributes: {} }))} <span class="muted">${stateOf(id)}</span><button data-act="ourm" data-id="${esc(id)}" aria-label="Quitar" title="Quitar">${ico("x")}</button></span>`).join("") || `<span class="muted">Ninguno todavía.</span>`;
    const stt = U.status;
    return `<div class="hmodal oumodal" role="dialog" aria-label="Salidas del termostato">
      <div class="row" style="margin:0 0 10px"><h2 style="margin:0;flex:1">Salidas · ${esc(U.name)}</h2><button class="iconbtn" data-act="ouclose" aria-label="Cerrar">${ico("x")}</button></div>
      <p class="muted" style="margin:0 0 10px">Relés (electroválvulas) que sigue este termostato. Modo <b>${heat ? "calor" : "frío"}</b>: se ${heat ? "encienden si la temperatura baja de" : "encienden si la temperatura sube de"} consigna ${heat ? "−" : "+"} ${m}° y se ${heat ? "apagan si sube de" : "apagan si baja de"} consigna ${heat ? "+" : "−"} ${m}°. En medio no se tocan. El modo y el margen son globales y se cambian arriba, en la lista de termostatos.</p>
      <div class="muted" style="margin:0 0 12px">Ahora: ${f(a.current_temperature)} · consigna ${f(a.temperature)} · ${dec === "on" ? "toca encender" : dec === "off" ? "toca apagar" : "dentro de la banda, no se toca"}${stt && stt.reason ? ` · el panel: ${esc(stt.reason)}` : ""}</div>
      <h3 style="margin:0 0 6px">Relés de este termostato</h3>
      <div class="chips" style="margin:0 0 12px">${sel}</div>
      <input data-act="ouq" value="${esc(U.q)}" placeholder="Buscar un interruptor o una válvula…" style="width:100%;font:inherit;font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
      <div class="chips ouresults" style="margin:8px 0 14px">${this._ouResultsHtml()}</div>
      <label class="chk"><input type="checkbox" data-act="ouon" ${U.on ? "checked" : ""}> <span>Activas: el panel manda a estos relés<small class="muted" style="display:block">Desmarca para dejarlas pausadas sin perder la elección. No se toca ningún relé mientras estén pausadas.</small></span></label>
      <label class="chk"><input type="checkbox" data-act="ourespect" ${U.respect ? "checked" : ""}> <span>Cerrar los relés si el termostato está apagado</span></label>
      <label class="chk"><input type="checkbox" data-act="oudew" ${U.dew ? "checked" : ""}> <span>Proteger contra condensación en modo frío<small class="muted" style="display:block">Si el punto de rocío se acerca a la temperatura del agua, se cierran los relés y no se abren hasta que pase. Desmárcalo para un aire acondicionado u otro equipo que no enfríe el agua.</small></span></label>
      ${U.dew ? `<label class="fld" style="margin:6px 0 0">Sonda de humedad (si el termostato no la da él mismo)<input data-act="ouhum" value="${esc(U.humidity)}" list="ou-hum" placeholder="${a.current_humidity != null ? "Usa la del propio termostato" : "Elige la sonda de humedad…"}" autocomplete="off" spellcheck="false" style="width:100%;box-sizing:border-box;font:inherit;font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit"></label>
        <datalist id="ou-hum">${Object.keys(h.states).filter((id) => id.startsWith("sensor.") && h.states[id].attributes.device_class === "humidity").map((id) => `<option value="${esc(id)}">${esc(this._name(id, h.states[id]))}</option>`).join("")}</datalist>` : ""}
      <label class="chk"><input type="checkbox" data-act="ouprop" ${U.prop.on ? "checked" : ""}> <span>Reparto proporcional del tiempo abierto (opcional)<small class="muted" style="display:block">En lugar de abrir y cerrar del todo al cruzar la banda, en cada periodo la salida está abierta una parte que crece con lo lejos que está la habitación de su consigna: casi cerrada si está cerca, abierta todo el periodo si le falta la banda o más. Es un reparto sencillo por déficit, no un modelo térmico. Una válvula no se mueve por menos de 3 minutos.</small></span></label>
      ${U.prop.on ? `<div class="row" style="gap:12px;flex-wrap:wrap;margin:6px 0 0"><label class="fld">Periodo (minutos)<input type="number" data-act="oupper" min="5" max="60" step="1" value="${U.prop.period_min}" style="max-width:110px"></label>
        <label class="fld">Banda (°C)<input type="number" data-act="oupband" min="0.3" max="5" step="0.1" value="${U.prop.band}" style="max-width:110px"></label></div>` : ""}
      ${U.err ? `<p class="warn" style="margin:10px 0 0">${esc(U.err)}</p>` : ""}
      <div class="row" style="justify-content:flex-end;gap:8px;margin-top:14px">${U.existing ? `<button class="btn" data-act="ouclear" ${U.busy ? "disabled" : ""}>Quitar las salidas</button>` : ""}<button class="btn" data-act="ouclose">Cancelar</button><button class="btn pri" data-act="ousave" ${U.busy ? "disabled" : ""}>Guardar</button></div></div>`;
  }
  async _ouSave(clear = false) {
    const U = this._ou; if (!U || U.busy) return;
    if (!clear && U.on && !U.switches.length) { U.err = "Para activarlas elige al menos un relé."; this._ouRefresh(); return; }
    U.busy = true; U.err = ""; this._ouRefresh();
    try {
      const entry = clear ? { on: false, switches: [] } : { on: U.on, switches: U.switches, respect_off: U.respect, dew: !!U.dew, humidity: U.dew && U.humidity ? U.humidity : null, prop: { on: !!U.prop.on, period_min: Math.min(60, Math.max(5, +U.prop.period_min || 15)), band: Math.min(5, Math.max(0.3, +U.prop.band || 1)) } };
      const r = await this._hass.callWS({ type: "casa_panel/outputs_set", key: U.key, entry });
      this._ouStore(r.outputs); this._ou = null; this._flash(clear ? "Salidas quitadas" : U.on ? "Salidas guardadas y activas" : "Salidas guardadas en pausa"); this._render();
    } catch (e) { U.busy = false; U.err = e.message || e.code || "No se pudo guardar"; this._ouRefresh(); }
  }
  _tsInner() {
    const T = this._ts, f = (v) => Number(v).toFixed(1), now = this._tsSlot({ plan: this._tsPlanFromGrid(T.grid) }) === "on";
    const stepper = (k, label) => `<div class="tsbox"><div class="tslab ${k}">${label}</div><div class="tsstep"><button data-act="tsstep" data-f="${k}" data-d="-1" aria-label="Bajar ${label}">−</button><span>${f(T[k])}°</span><button data-act="tsstep" data-f="${k}" data-d="1" aria-label="Subir ${label}">+</button></div></div>`;
    const rows = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"].map((n, d) => `<div class="tsrowg"><span class="tsday">${n}</span><div class="tscells">${T.grid[d].map((on, h) => `<div class="tsc ${on ? "on" : ""}" data-d="${d}" data-h="${h}"></div>`).join("")}</div></div>`).join("");
    return `<div class="hmodal tsmodal" role="dialog" aria-label="Programación horaria">
      <div class="row" style="margin:0 0 10px"><h2 style="margin:0;flex:1">Programación · ${esc(T.name)}</h2><button class="iconbtn" data-act="tsclose" aria-label="Cerrar">${ico("x")}</button></div>
      <div class="row" style="gap:8px;margin:0 0 12px"><span class="tspill ${now ? "warm" : ""}">${now ? "Confort" : "Eco"}</span><span class="muted">ahora · ${T.on ? "Auto" : "Manual"}</span></div>
      <div class="tsboxes">${stepper("comfort", "Confort")}${stepper("eco", "Eco")}</div>
      <p class="muted" style="margin:10px 0 6px">Pinta en naranja las horas de Confort. El resto es Eco. Arrastra para pintar.</p>
      <div class="tslegend"><span><i class="warm"></i>Confort ${f(T.comfort)}°</span><span><i></i>Eco ${f(T.eco)}°</span></div>
      <div class="row" style="gap:8px;flex-wrap:wrap;margin:8px 0 12px"><button class="btn sm" data-act="tscopy">Copiar Lun → L–V</button><button class="btn sm" data-act="tsweekend">Fin de semana Eco</button></div>
      <div class="tsaxis"><span></span><div><span>0</span><span>6</span><span>12</span><span>18</span><span>24</span></div></div>
      <div class="tsgrid">${rows}</div>
      ${T.err ? `<p class="warn" style="margin:10px 0 0">${esc(T.err)}</p>` : ""}
      <div class="row" style="justify-content:flex-end;gap:8px;margin-top:14px"><button class="btn" data-act="tsclose">Cancelar</button><button class="btn pri" data-act="tssave" ${T.busy ? "disabled" : ""}>Guardar</button></div></div>`;
  }
  _tsRefresh() {
    const el = this.shadowRoot.querySelector(".hback.ts"); if (!el || !this._ts) return;
    const sc = el.scrollTop; el.innerHTML = this._tsInner(); el.scrollTop = sc; this._bindTs();
  }
  _bindTs() {
    const T = this._ts, g = this.shadowRoot.querySelector(".tsgrid"); if (!T || !g) return;
    const at = (x, y) => { const el = this.shadowRoot.elementFromPoint(x, y); return el && el.classList && el.classList.contains("tsc") ? el : null; };
    const paint = (el) => { if (!el) return; const d = +el.dataset.d, h = +el.dataset.h; if (T.grid[d][h] === T.paint) return; T.grid[d][h] = T.paint; el.classList.toggle("on", T.paint); };
    g.onpointerdown = (e) => { const el = at(e.clientX, e.clientY); if (!el) return; e.preventDefault(); try { g.setPointerCapture(e.pointerId); } catch (_) { /* sin captura */ } T.paint = !T.grid[+el.dataset.d][+el.dataset.h]; T.down = true; paint(el); };
    g.onpointermove = (e) => { if (T.down) paint(at(e.clientX, e.clientY)); };
    const up = () => { if (!T.down) return; T.down = false; const p = this.shadowRoot.querySelector(".tspill"); if (p) { const on = this._tsSlot({ plan: this._tsPlanFromGrid(T.grid) }) === "on"; p.textContent = on ? "Confort" : "Eco"; p.classList.toggle("warm", on); } };
    g.onpointerup = up; g.onpointercancel = up;
  }
  async _tsSave() {
    const T = this._ts; if (!T || T.busy) return;
    const plan = this._tsPlanFromGrid(T.grid);
    T.busy = true; T.err = ""; this._tsRefresh();
    try {
      const r = await this._hass.callWS({ type: "casa_panel/tsched_set", key: T.key, entry: { on: plan.length > 0, comfort: T.comfort, eco: T.eco, plan } });
      (this._cfg.tsched ||= {})[T.key] = r.entry; this._ts = null; this._render(); this._flash("Programación guardada");
    } catch (e) { T.busy = false; T.err = e.message || e.code || "No se pudo guardar"; this._tsRefresh(); }
  }
  async _tsMode(id, mode) {
    try {
      const r = await this._hass.callWS({ type: "casa_panel/tsched_mode", key: id, mode });
      (this._cfg.tsched ||= {})[id] = r.entry; this._render();
    } catch (e) { this._flash(e.message || "No se pudo cambiar el modo"); }
  }
  /** Horario semanal propio (sin crear ningún `schedule` en Home Assistant). `target`: "m" = máquina, "z<i>" = zona i. */
  _htPlanRef(target, create) {
    const S = this._htS; if (!S) return null;
    if (target === "m") { if (create && !S.cfg.machine_plan) S.cfg.machine_plan = []; return target === "m" ? S.cfg.machine_plan : null; }
    const z = S.cfg.zones[parseInt(target.slice(1), 10)]; if (!z) return null;
    if (create && !z.plan) z.plan = [];
    return z.plan || null;
  }
  _htPlanHtml(target, blocks) {
    const D = ["L", "M", "X", "J", "V", "S", "D"], list = blocks || [];
    const rows = list.map((b, bi) => `<div class="row" style="gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <span class="row" style="gap:3px">${D.map((d, di) => `<label class="chip" style="cursor:pointer;padding:2px 7px;border:1px solid var(--line,#444);border-radius:6px;${b.days.includes(di) ? "background:var(--c);color:#000" : ""}">
          <input type="checkbox" hidden data-act="htplanday" data-t="${target}" data-b="${bi}" data-d="${di}" ${b.days.includes(di) ? "checked" : ""}>${d}</label>`).join("")}</span>
        <input type="time" data-act="htplantime" data-t="${target}" data-b="${bi}" data-k="start" value="${esc(b.start)}" aria-label="Desde">
        <span class="muted">a</span>
        <input type="time" data-act="htplantime" data-t="${target}" data-b="${bi}" data-k="end" value="${b.end === "24:00" ? "23:59" : esc(b.end)}" aria-label="Hasta">
        <button class="btn sm" data-act="htplandel" data-t="${target}" data-b="${bi}">Quitar</button></div>`).join("");
    return `${rows || `<p class="muted" style="margin:0 0 6px">Sin franjas: no hay horario (la zona se considera siempre en confort y la máquina sin horario).</p>`}
      <div class="row" style="gap:6px;flex-wrap:wrap"><button class="btn sm" data-act="htplanadd" data-t="${target}">Añadir franja</button>
        <button class="btn sm" data-act="htplanpreset" data-t="${target}" data-p="week">Lunes a viernes 07:00–22:00</button>
        <button class="btn sm" data-act="htplanpreset" data-t="${target}" data-p="all">Todos los días 07:00–22:00</button></div>
      <small class="muted">Una franja no cruza la medianoche: para una noche, haz dos (hasta 23:59 y desde 00:00).</small>`;
  }
  _htPlanAct(act, t) {
    const S = this._htS; if (!S) return;
    const tg = t.dataset.t, blocks = this._htPlanRef(tg, true); if (!blocks) return;
    const bi = parseInt(t.dataset.b, 10);
    if (act === "htplanadd") blocks.push({ days: [0, 1, 2, 3, 4], start: "07:00", end: "22:00" });
    else if (act === "htplanpreset") { blocks.length = 0; blocks.push({ days: t.dataset.p === "all" ? [0, 1, 2, 3, 4, 5, 6] : [0, 1, 2, 3, 4], start: "07:00", end: "22:00" }); }
    else if (act === "htplandel") blocks.splice(bi, 1);
    else if (act === "htplanday") { const b = blocks[bi], d = parseInt(t.dataset.d, 10); if (b) { b.days = t.checked ? [...new Set([...b.days, d])].sort() : b.days.filter((x) => x !== d); } }
    else if (act === "htplantime") { const b = blocks[bi]; if (b && t.value) b[t.dataset.k] = t.value; }
    if (tg !== "m" && !blocks.length) delete S.cfg.zones[parseInt(tg.slice(1), 10)].plan;
    S.dirty = true; this._htRefresh(true);
  }
  _htTabData() {
    const S = this._htS, st = S.st, cfg = S.cfg;
    const X = { winter: "Modo invierno (encendido = invierno)", learning: "Aprendizaje térmico activo", occupancy_learning: "Aprendizaje por ocupación activo", restart_block: "Bloqueo de rearranque de la máquina",
      machine_schedule: "Horario de la máquina", outdoor_forecast: "Temperatura exterior prevista a 3 h", curve_enabled: "Curva de impulsión activada", curve_autocal: "Autocalibración de la curva activada", curve_value: "Impulsión que calcula tu automatización",
      applied_ts: "Hora de la última consigna escrita", curve_gain: "Curva · ganancia", curve_boost: "Curva · refuerzo de fase", curve_min_winter: "Curva · mínimo invierno", curve_max_winter: "Curva · máximo invierno",
      curve_min_summer: "Curva · mínimo verano", curve_max_summer: "Curva · máximo verano" };
    const on = (k) => cfg.settings[k] !== false, chk = (k, label, help) => `<label class="htf"><span>${esc(label)}</span>
      <span class="row" style="gap:8px"><input type="checkbox" data-act="htsetting" data-k="${k}" ${on(k) ? "checked" : ""}> <small class="muted">${esc(help)}</small></span></label>`;
    return `<h3 style="margin:0 0 6px">Ajustes de esta casa</h3>
      <p class="muted" style="margin:0 0 8px">No hace falta crear ningún interruptor ni horario en Home Assistant: se guardan aquí. Si enlazas una entidad abajo, manda la entidad.</p>
      <div class="htgrid card">${chk("learning", "Aprendizaje térmico", "overshoot, adelanto de precalentado y rampas de cada zona, y precalentado antes del horario")}
        ${chk("occupancy_learning", "Aprendizaje por ocupación", "una zona solo pide calor dentro de su horario (o precalentando)")}
        ${chk("autocal", "Autocalibración de la curva", "con la curva propia activada, en invierno, cada 6 h")}</div>
      <h3 style="margin:14px 0 6px">Horario de la máquina</h3>
      <div class="card" style="margin-bottom:14px">${this._htPlanHtml("m", cfg.machine_plan)}</div>
      <h3 style="margin:14px 0 6px">Entidades de la instalación (opcionales)</h3>
      <p class="muted">Entidades que el cerebro puede leer. Todas son opcionales: si no enlazas una, usa los ajustes de arriba, el valor de la pestaña «Algoritmo» o su valor por defecto. Sirven sobre todo para comparar con una automatización que ya tengas funcionando.</p>
      <div class="htgrid card">${Object.entries(st.extras).map(([k, d]) => `<label class="htf"><span>${esc(X[k] || k)}</span>${this._htInput(d, "htextra", `data-k="${esc(k)}"`, cfg.extras[k])}</label>`).join("")}</div>`;
  }
  _htNumField(c, prof) {
    const S = this._htS, def = ((S.st.defaults[prof] || {})[c.scope] || {})[c.key], cur = S.cfg[c.scope][c.key], over = cur !== undefined;
    return `<label class="htf"><span>${esc(c.label)}${c.unit ? ` <small class="muted">(${esc(c.unit)})</small>` : ""}</span>
      <span class="row" style="gap:6px"><input type="number" data-act="htnum" data-s="${c.scope}" data-k="${esc(c.key)}" min="${c.min}" max="${c.max}" step="${c.step}" value="${over ? cur : ""}" placeholder="${def ?? ""}" ${over ? 'style="border-color:var(--c)"' : ""}>
        ${over ? `<button class="btn sm" data-act="htunset" data-s="${c.scope}" data-k="${esc(c.key)}" title="Volver al valor del perfil (${def})">Restablecer</button>` : ""}</span>
      <small class="muted">${esc(c.help)}${over ? ` Valor del perfil: ${def}.` : ""}</small></label>`;
  }
  _htTabAlgo(prof) {
    const S = this._htS, st = S.st, cfg = S.cfg;
    if (!prof) return `<p class="muted">Elige primero un perfil en la pestaña «Máquina».</p>`;
    const cat = st.catalog, byGroup = (g) => cat.filter((c) => c.group === g && c.scope !== "demand");
    const dem = cat.filter((c) => c.scope === "demand"), steps = this._htDemand(S), custom = !!cfg.demand.steps;
    const group = (g) => `<h2>${esc(st.groups[g])}</h2><div class="card"><div class="htgrid">${byGroup(g).map((c) => this._htNumField(c, cfg.profile)).join("")}</div></div>`;
    return `<p class="muted">Variables del algoritmo de esta casa. Lo que dejes vacío usa el valor del perfil «${esc(prof.name)}» (se ve en gris). Se aplica al guardar y se comprueba antes: un valor fuera de rango o incoherente se rechaza con el motivo.</p>
      <h2>Estación y curva</h2><div class="card"><div class="htgrid">
        <label class="htf"><span>Estación</span><select data-act="htseason"><option value="entity" ${cfg.season === "entity" ? "selected" : ""}>La indica una entidad (pestaña «Datos de la casa»)</option>
          <option value="winter" ${cfg.season === "winter" ? "selected" : ""}>Siempre invierno (calefacción)</option><option value="summer" ${cfg.season === "summer" ? "selected" : ""}>Siempre verano (refrigeración)</option></select></label>
        <label class="htf"><span>Curva de impulsión</span><select data-act="htcurve"><option value="" ${cfg.curve.enabled === undefined ? "selected" : ""}>Automática (activa si la máquina tiene consigna de impulsión)</option>
          <option value="1" ${cfg.curve.enabled === true ? "selected" : ""}>Activada</option><option value="0" ${cfg.curve.enabled === false ? "selected" : ""}>Desactivada: impulsión fija</option></select></label></div></div>
      ${group("curve")}${group("supply")}${group("tank")}${group("write")}
      <h2>${esc(st.groups.demand)}</h2><div class="card"><p class="muted" style="margin:0 0 8px">El límite sube con la suma de lo que le falta a las zonas que piden calor. Cada fila: «si el déficit total es menor que… el límite es…».</p>
        <div class="stepsgrid">${steps.map((r, i) => `<div class="row" style="gap:8px;margin-bottom:6px"><span class="muted">Déficit &lt;</span>
          <input type="number" step="0.1" min="0" data-act="htstep" data-i="${i}" data-j="0" value="${r[0]}" style="width:90px" aria-label="Déficit">
          <span class="muted">→ límite</span><input type="number" step="1" min="0" max="100" data-act="htstep" data-i="${i}" data-j="1" value="${r[1]}" style="width:80px" aria-label="Límite"><span class="muted">%</span>
          <button class="btn sm" data-act="htstepdel" data-i="${i}" ${steps.length < 2 ? "disabled" : ""}>Quitar</button></div>`).join("")}</div>
        <div class="row" style="margin-bottom:10px"><button class="btn sm" data-act="htstepadd">Añadir escalón</button>${custom ? `<button class="btn sm" data-act="htstepreset">Restablecer la tabla del perfil</button>` : ""}</div>
        <div class="htgrid">${dem.map((c) => this._htNumField(c, cfg.profile)).join("")}</div></div>`;
  }
  /** Control real: el único sitio desde el que el cerebro escribe en la máquina. Siempre a la vista, con la parada. */
  _htActiveHtml() {
    const S = this._htS, A = S && S.st && S.st.active; if (!A) return "";
    const when = (ts) => new Date(ts * 1000).toLocaleString("es", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    const num = (v) => (v == null ? "—" : `${Math.round(v * 100) / 100}°`);
    const logRows = (A.log || []).slice().reverse().slice(0, 8).map((e) => {
      const txt = e.kind === "write" ? `Escribió la consigna de impulsión: ${num(e.old)} a ${num(e.new)}${e.target !== e.new ? ` <small class="muted">(el cerebro quería ${num(e.target)})</small>` : ""}`
        : e.kind === "arm" ? `Armado${e.forced ? " <b>sin evidencia suficiente</b>" : ""}, salto máximo ${num(e.max_jump)}` : `Vuelve a sombra: ${esc(e.reason || "")}`;
      return `<div class="rrow"><span class="dot ${e.kind === "write" ? "ok" : e.kind === "arm" ? "opt" : "todo"}"></span><div class="rn">${txt}<small>${when(e.ts)}</small></div></div>`;
    }).join("");
    const log = logRows ? `<h3 style="margin:14px 0 6px">Registro</h3>${logRows}` : "";
    if (A.armed) {
      return `<div class="card" style="border-color:var(--warn,#e0a030);margin-bottom:12px"><div class="rrow"><span class="dot ok"></span><div class="rn"><b>Control real activo</b>
        <small>Desde ${when(A.since)}. Escribe solo la consigna de impulsión, con un salto máximo de ${num(A.max_jump)} por escritura${A.forced ? " y se armó sin evidencia suficiente" : ""}. ${A.last_written != null ? `Última escritura: ${num(A.last_written)} (${when(A.last_write_ts)}).` : "Todavía no ha escrito nada."}</small></div></div>
        ${A.note ? `<p class="muted" style="margin:8px 0 0">${esc(A.note)}</p>` : ""}
        <div class="row" style="margin-top:10px"><button class="btn pri" data-act="htdisarm" ${S.busy ? "disabled" : ""}>Parar y volver a sombra</button></div>${log}</div>`;
    }
    const lists = (arr, cls) => arr.length ? `<ul style="margin:6px 0 0 18px" class="${cls}">${arr.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
    const t = A.thresholds || {};
    const stop = A.reason ? `<p class="warn" style="margin:0 0 8px">Se paró: ${esc(A.reason)}.</p>` : "";
    const state = A.blockers.length ? `<p style="margin:0">No se puede armar todavía:</p>${lists(A.blockers, "warn")}`
      : A.gaps.length ? `<p style="margin:0">Falta evidencia en la comparación en sombra:</p>${lists(A.gaps, "")}<p class="muted" style="margin:8px 0 0">Se puede armar igualmente, pero entonces se registra como «sin evidencia suficiente».</p>`
      : `<p style="margin:0">La comparación en sombra tiene evidencia suficiente (más de ${t.cycles || 0} ciclos y los porcentajes mínimos).</p>`;
    const form = A.blockers.length ? "" : `<div class="row" style="margin-top:10px;flex-wrap:wrap;align-items:flex-end;gap:12px">
        <label class="fld" style="margin:0">Salto máximo por escritura (°)<input type="number" data-act="htjump" value="${S.jump != null ? S.jump : A.max_jump}" min="${(t.max_jump || [0.5, 10])[0]}" max="${(t.max_jump || [0.5, 10])[1]}" step="0.5" style="width:90px"></label>
        <button class="btn ${A.gaps.length ? "" : "pri"}" data-act="htarm" ${S.busy ? "disabled" : ""}>${A.gaps.length ? "Armar sin evidencia suficiente…" : "Armar el control real…"}</button></div>`;
    return `<div class="card" style="margin-bottom:12px"><div class="rrow"><span class="dot opt"></span><div class="rn"><b>Control real de la máquina</b>
      <small>Hoy solo observa. Al armarlo escribe la consigna de impulsión y nada más: no arranca ni para la máquina, no cambia su modo y no toca los relés. Cada vez que se reinicia Home Assistant o se cambia esta configuración, vuelve a sombra.</small></div></div>
      ${stop}${state}${lists(A.warnings, "warn")}${form}${log}</div>`;
  }
  async _htArm() {
    const S = this._htS, A = S && S.st && S.st.active; if (!S || !A || S.busy) return;
    const jump = Number(S.jump != null ? S.jump : A.max_jump);
    const gaps = A.gaps.length ? `\n\nSin evidencia suficiente:\n- ${A.gaps.join("\n- ")}` : "";
    const warn = A.warnings.length ? `\n\nAtención:\n- ${A.warnings.join("\n- ")}` : "";
    if (!confirm(`¿Armar el control real?\n\nCasa Panel empezará a escribir la consigna de impulsión de la máquina (salto máximo ${jump} °C por escritura). Podrás pararlo en cualquier momento y vuelve solo a sombra si algo falla.${gaps}${warn}`)) return;
    S.busy = true; this._htRefresh(false);
    try { S.st = { ...S.st, ...(await this._hass.callWS({ type: "casa_panel/heating_arm", max_jump: jump, force: A.gaps.length > 0 })) }; this._flash("Control real armado"); }
    catch (e) { this._flash(e.message || "No se pudo armar"); }
    S.busy = false; this._htRefresh(true);
  }
  async _htDisarm() {
    const S = this._htS; if (!S || S.busy) return;
    S.busy = true;
    try { S.st = { ...S.st, ...(await this._hass.callWS({ type: "casa_panel/heating_disarm" })) }; this._flash("Vuelve a modo sombra"); }
    catch (e) { this._flash(e.message || "No se pudo parar"); }
    S.busy = false; this._htRefresh(true);
  }
  _htLiveHtml() {
    const S = this._htS, st = S && S.st; if (!st) return "";
    if (st.config.mode !== "shadow") return `<p class="muted">El cerebro está apagado. Enlaza la máquina y las zonas y pulsa «Guardar y activar el modo sombra».</p>`;
    return this._htActiveHtml() + this._htShadowHtml() + this._htCopCard(st);
  }
  _htShadowHtml() {
    const S = this._htS, st = S && S.st; if (!st) return "";
    const n = (v) => (v == null ? "—" : `${Math.round(v * 10) / 10}°`), pct = (v, c) => (v == null ? "—" : `${v}%${c != null ? ` <small class="muted">(${c} ciclos)</small>` : ""}`);
    const s = st.stats, L = st.last;
    const stats = `<div class="stats"><div><div class="n">${s.cycles}</div><div class="muted">ciclos comparados</div></div>
      <div><div class="n ${s.machine_agree_pct != null && s.machine_agree_pct < 90 ? "warn" : ""}">${s.machine_agree_pct == null ? "—" : s.machine_agree_pct + "%"}</div><div class="muted">marcha y paro coinciden</div></div>
      <div><div class="n ${s.supply_within_1_pct != null && s.supply_within_1_pct < 90 ? "warn" : ""}">${s.supply_within_1_pct == null ? "—" : s.supply_within_1_pct + "%"}</div><div class="muted">impulsión a menos de 1° (${s.supply_cycles})</div></div>
      <div><div class="n">${s.curve_exact_pct == null ? "—" : s.curve_exact_pct + "%"}</div><div class="muted">curva igual a la de tu automatización (${s.curve_cycles})</div></div></div>`;
    if (!L) return stats + `<p class="muted">Esperando el primer cálculo…</p>`;
    const w = L.would, a = L.actual, cmp = st.compare || {};
    const col = (title, on_, sup, extra) => `<div class="card" style="flex:1;min-width:230px"><div class="muted">${title}</div><div style="font-size:20px;margin:4px 0">${on_ ? "Máquina en marcha" : "Máquina parada"}</div>
      <div class="muted">Impulsión ${n(sup)}</div>${extra || ""}</div>`;
    const zones = L.zones.map((z) => `<div class="rrow"><span class="dot ${z.asks ? "todo" : "opt"}"></span><div class="rn">${esc(z.name)}<small>${n(z.temp)} de ${n(z.setpoint)} · ${z.asks ? "pide calor" : "no pide"}${z.urgent ? " (urgente)" : ""}</small></div></div>`).join("");
    const recent = (s.recent || []).slice().reverse().slice(0, 8).map((r) => `<div class="rrow"><span class="dot todo"></span><div class="rn">${new Date(r.ts * 1000).toLocaleString("es", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
        <small>Cerebro: ${r.would.machine_on ? "en marcha" : "parada"} a ${n(r.would.supply)} · Tu sistema: ${r.actual.machine_on ? "en marcha" : "parada"}${r.actual.supply != null ? " a " + n(r.actual.supply) : ""}</small></div></div>`).join("");
    return `${stats}
      ${L.problems.length ? `<div class="card"><p class="warn" style="margin:0 0 6px">Este ciclo no cuenta porque faltan lecturas:</p>${L.problems.map((p) => `<div class="muted">· ${esc(p)}</div>`).join("")}</div>` : ""}
      <div class="row" style="align-items:stretch;flex-wrap:wrap;gap:12px;margin-top:10px">
        ${col("El cerebro haría", w.machine_on, w.supply, w.block_restart ? `<div class="muted">Bloquearía el rearranque</div>` : "")}
        ${col("Tu instalación hace", a.machine_on, a.supply, cmp.machine === false ? `<p class="warn" style="margin:6px 0 0">No coincide con el cerebro</p>` : `<p class="ok" style="margin:6px 0 0">Coincide</p>`)}</div>
      <div class="card" style="margin-top:10px">${zones}</div>
      ${recent ? `<h2>Últimas diferencias</h2><div class="card">${recent}</div>` : ""}${this._htLearnHtml()}`;
  }
  /** Lo que Casa Panel ha aprendido por su cuenta de cada zona, junto a lo que dicen tus helpers si están enlazados. */
  _htLearnHtml() {
    const S = this._htS, LR = S && S.st && S.st.learning; if (!LR) return "";
    const f = (v, d = 2) => (v == null ? "—" : String(Math.round(v * 10 ** d) / 10 ** d));
    const NAMES = { overshoot: "Overshoot (°C)", lag_min: "Adelanto de precalentado (min)", ramp_up: "Rampa de subida (°C/h)", ramp_down: "Rampa de bajada (°C/h)", cycles: "Ciclos aprendidos", err_ema: "Error de confort medio (°C)", slope: "Curva · pendiente", offset: "Curva · offset", adjustments: "Ajustes de la curva", inertia_hs: "Inercia (min por grado)" };
    const zones = Object.entries(LR.zones || {});
    const rows = zones.map(([name, z]) => `<div class="card" style="margin-bottom:8px"><b>${esc(name)}</b>
      <div class="htgrid" style="margin-top:6px">${Object.keys(NAMES).map((k) => {
        const own = z.learned[k], h = z.helpers[k], diff = h != null && own != null && Math.abs(own - h) > 0.05 * Math.max(1, Math.abs(h));
        return `<div><div class="muted">${NAMES[k]}</div><div style="font-size:17px">${f(own, k === "cycles" || k === "adjustments" || k === "inertia_hs" ? 0 : 2)}${h != null ? ` <small class="${diff ? "warn" : "muted"}">tus helpers: ${f(h, k === "cycles" || k === "inertia_hs" ? 0 : 2)}</small>` : ""}</div></div>`;
      }).join("")}</div>
      <small class="muted">${z.learned.measuring ? "Midiendo overshoot ahora. " : ""}${z.learned.cycle_active ? "Ciclo de calentamiento en curso. " : ""}${z.uses.overshoot === "entity" ? "El cerebro usa tus helpers; el aprendizaje propio corre en paralelo." : "El cerebro usa este aprendizaje propio."}</small></div>`).join("");
    const ac = LR.autocal || {}, last = ac.last && ac.last.zones ? Object.entries(ac.last.zones).map(([n, v]) => `${esc(n)}: pendiente ${v.slope[0]} → ${v.slope[1]}, offset ${v.offset[0]} → ${v.offset[1]} (error medio ${v.err})`).join(" · ") : "";
    const autocal = `<p class="muted" style="margin:8px 0 0">Autocalibración de la curva: ${ac.enabled ? "activa (a las 00:07, 06:07, 12:07 y 18:07, solo en invierno; con frío medio sube la curva, con calor la baja, y dentro de ±0,4 °C no la toca)" : "apagada por la entidad «Autocalibración de la curva activada» o «Curva de impulsión activada»"}.${last ? ` Último ajuste: ${last}.` : ""} El cerebro usa la curva calibrada donde la zona no tiene enlazada la suya.</p>`;
    const canImport = zones.some(([, z]) => Object.keys(z.helpers).length);
    return `<h2>Aprendizaje térmico</h2>
      <p class="muted" style="margin:0 0 8px">Casa Panel aprende por su cuenta, sin helpers, el overshoot, el adelanto de precalentado y las rampas de cada zona: empieza un ciclo cuando se enciende la demanda y lo cierra cuando se apaga. ${LR.can_run ? "" : "<b class=\"warn\">No puede aprender: falta enlazar la entidad «Zona de la máquina» (rol de la pestaña Máquina), que marca el inicio y el fin de cada ciclo.</b> "}${LR.enabled ? "" : "El aprendizaje está apagado (ajuste «Aprendizaje térmico» de la pestaña Datos de la casa, o la entidad enlazada)."}</p>
      ${rows || `<p class="muted">Añade zonas para ver lo que se aprende.</p>`}${autocal}
      ${canImport ? `<div class="row"><button class="btn" data-act="htimport">Importar lo aprendido por mis helpers</button><small class="muted">Copia sus valores actuales para no empezar de cero. Es seguro repetirlo.</small></div>` : ""}`;
  }

  /* ---------- Zigbee2MQTT (dentro del instalador) ---------- */
  _hasZ2m() {
    const h = this._hass;
    return !!(h.states["binary_sensor.zigbee2mqtt_bridge_connection_state"] || this._z2mAddon());
  }
  _z2mAddon() {
    const p = Object.values(this._hass.panels || {}).find((x) => x.component_name === "app" && /zigbee2mqtt/i.test((x.config && x.config.addon) || ""));
    return p ? p.config.addon : null;
  }
  _z2mSync() {
    const want = this._admin && this._view === "instalador" && this._itab === "zigbee" && this._hasZ2m();
    if (want && !this._z2m) this._z2mStart();
    else if (!want && this._z2m) this._z2mStop();
  }
  async _z2mStart() {
    const Z = (this._z2m = { devices: null, info: null, events: [], lqi: {}, subs: [], err: null, edit: null, filter: "", pending: {}, frame: null, rt: null });
    const sub = async (topic, cb) => {
      try {
        const unsub = await this._hass.connection.subscribeMessage((m) => { try { cb(m); } catch (e) { /* mensaje ajeno o mal formado */ } this._z2mRefresh(); }, { type: "mqtt/subscribe", topic });
        if (this._z2m !== Z) { unsub(); return; }
        Z.subs.push(unsub);
      } catch (e) { Z.err = "No se pudo leer MQTT: " + (e.message || e.code || "error"); this._z2mRefresh(true); }
    };
    Z.tick = setInterval(() => { const c = this.shadowRoot.querySelector(".z2m-count"); if (c) c.textContent = this._z2mCountdown(); }, 1000);
    await Promise.all([
      sub(`${Z2M}/bridge/devices`, (m) => { Z.devices = JSON.parse(m.payload); }),
      sub(`${Z2M}/bridge/info`, (m) => { Z.info = JSON.parse(m.payload); }),
      sub(`${Z2M}/bridge/event`, (m) => {
        const e = JSON.parse(m.payload), n = (e.data && (e.data.friendly_name || e.data.ieee_address)) || "";
        const st = e.data && e.data.status;
        const txt = { device_joined: `Se ha unido «${n}»`, device_announce: `«${n}» se ha reconectado`, device_leave: `«${n}» ha salido de la red`,
          device_interview: `«${n}»: ${st === "successful" ? "configurado" : st === "failed" ? "falló la configuración" : "configurando…"}` }[e.type];
        if (txt) Z.events.unshift({ t: Date.now(), txt, bad: st === "failed" }), Z.events.length = Math.min(Z.events.length, 12);
      }),
      sub(`${Z2M}/bridge/response/#`, (m) => {
        const a = m.topic.replace(`${Z2M}/bridge/response/`, ""), r = JSON.parse(m.payload);
        if (!Z.pending[a]) return;
        delete Z.pending[a];
        const lab = { permit_join: "Emparejamiento", "device/rename": "Renombrado", "device/remove": "Dispositivo eliminado" }[a] || a;
        this._flash(r.status === "ok" ? `${lab}: correcto` : `${lab}: ${r.error || "error"}`);
      }),
      sub(`${Z2M}/+`, (m) => {
        const n = m.topic.split("/")[1]; if (n === "bridge") return;
        const j = JSON.parse(m.payload); if (j && j.linkquality != null) Z.lqi[n] = j.linkquality;
      }),
    ]);
  }
  _z2mStop() {
    const Z = this._z2m; if (!Z) return;
    this._z2m = null; clearInterval(Z.tick); clearTimeout(Z.rt);
    Z.subs.forEach((u) => { try { u(); } catch (e) { /* ya cerrada */ } });
  }
  _z2mPublish(path, payload, action) {
    this._z2m.pending[action] = true;
    this._hass.callService("mqtt", "publish", { topic: `${Z2M}/${path}`, payload: JSON.stringify(payload) })
      .catch((e) => { delete this._z2m.pending[action]; this._flash("No se pudo enviar: " + (e.message || "error")); });
  }
  _z2mRefresh(force = false) {
    const Z = this._z2m; if (!Z) return;
    const ae = this.shadowRoot.activeElement;
    if (!force && ae && (ae.tagName === "INPUT" || ae.tagName === "SELECT") && ae.closest(".z2m")) return;
    const run = () => {
      const el = this.shadowRoot.querySelector(".z2m");
      if (!el || this._z2m !== Z) return;
      const keep = ae && ae.dataset && ae.dataset.act === "zq";
      el.innerHTML = this._z2mHtml();
      if (keep) { const i = this.shadowRoot.querySelector('[data-act="zq"]'); if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length); } }
    };
    clearTimeout(Z.rt);
    if (force) run(); else Z.rt = setTimeout(run, 150);
  }
  _z2mCountdown() {
    const end = this._z2m && this._z2m.info && this._z2m.info.permit_join_end;
    if (!end) return "";
    const s = Math.max(0, Math.round((end - Date.now()) / 1000));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }
  /** Entidades de HA de un dispositivo Zigbee (a partir de su dirección IEEE). */
  _z2mEntities(ieee) {
    const h = this._hass, dev = Object.values(h.devices || {}).find((d) => (d.identifiers || []).some((i) => i[0] === "mqtt" && i[1] === `zigbee2mqtt_${ieee}`));
    if (!dev) return { dev: null, ents: [] };
    return { dev, ents: Object.values(h.entities || {}).filter((e) => e.device_id === dev.id).map((e) => e.entity_id) };
  }
  _z2mRoom(ieee, area) {
    const { ents } = this._z2mEntities(ieee), d = this._draft;
    ents.forEach((id) => { if (area) d.rooms[id] = area; else delete d.rooms[id]; });
    this._markDirty();
  }
  /** Dirección del panel integrado (ingress) de un complemento, abriendo antes la sesión de ingress. */
  async _ingressUrl(slug) {
    const sess = await this._hass.callWS({ type: "supervisor/api", endpoint: "/ingress/session", method: "post" });
    document.cookie = `ingress_session=${sess.session};path=/api/hassio_ingress/;SameSite=Strict${location.protocol === "https:" ? ";Secure" : ""}`;
    const info = await this._hass.callWS({ type: "supervisor/api", endpoint: `/addons/${slug}/info`, method: "get" });
    if (!info.ingress_url) throw new Error("el complemento no tiene panel integrado");
    return info.ingress_url;
  }
  async _z2mFrame() {
    const Z = this._z2m; if (!Z) return;
    if (Z.frame) { Z.frame = null; this._z2mRefresh(true); return; }
    const slug = this._z2mAddon();
    if (!slug) { this._flash("No se encuentra el complemento Zigbee2MQTT"); return; }
    try { Z.frame = await this._ingressUrl(slug); this._z2mRefresh(true); }
    catch (e) { this._flash("No se pudo abrir Zigbee2MQTT: " + (e.message || e.code || "error")); }
  }
  _z2mHtml() {
    const Z = this._z2m, h = this._hass, d = this._draft;
    if (!Z) return `<p class="muted">Conectando con Zigbee2MQTT…</p>`;
    const bridge = h.states["binary_sensor.zigbee2mqtt_bridge_connection_state"], online = bridge ? bridge.state === "on" : null;
    const ver = h.states["sensor.zigbee2mqtt_bridge_version"]?.state || (Z.info && Z.info.version) || "—";
    const pj = !!(Z.info && Z.info.permit_join);
    const areas = Object.entries(h.areas || {}).map(([id, a]) => [id, a.name]).sort((a, b) => a[1].localeCompare(b[1], "es"));
    const coord = (Z.devices || []).find((x) => x.type === "Coordinator");
    const q = (Z.filter || "").toLowerCase();
    const list = (Z.devices || []).filter((x) => x.type !== "Coordinator").filter((x) => !q || `${x.friendly_name} ${x.manufacturer || ""} ${x.model_id || ""} ${(x.definition && x.definition.model) || ""}`.toLowerCase().includes(q))
      .sort((a, b) => a.friendly_name.localeCompare(b.friendly_name, "es"));
    const rows = list.map((x) => {
      const { dev, ents } = this._z2mEntities(x.ieee_address);
      const bat = ents.map((id) => h.states[id]).find((st) => st && st.attributes.device_class === "battery" && Number.isFinite(parseFloat(st.state)));
      const allNa = ents.length > 0 && ents.every((id) => !h.states[id] || h.states[id].state === "unavailable");
      let st = ["ok", "En línea"];
      if (x.disabled) st = ["off", "Desactivado"]; else if (x.interviewing) st = ["todo", "Configurando"]; else if (!x.interview_completed) st = ["todo", "Entrevista incompleta"];
      else if (!x.supported) st = ["todo", "No soportado"]; else if (allNa) st = ["todo", "Sin conexión"];
      const cur = ents.length ? (d.rooms[ents[0]] || (h.entities[ents[0]] && h.entities[ents[0]].area_id) || (dev && dev.area_id) || "") : "";
      const model = (x.definition && x.definition.description) || (x.definition && x.definition.model) || x.model_id || "";
      const lqi = Z.lqi[x.friendly_name], edit = Z.edit === x.ieee_address;
      const kind = x.type === "Router" ? "Router" : x.power_source === "Battery" ? "Batería" : "Terminal";
      return `<div class="zrow">
        <div class="zn">${edit ? `<input data-act="zname" value="${esc(x.friendly_name)}" maxlength="60" aria-label="Nuevo nombre">`
          : `<b>${esc(x.friendly_name)}</b>`}<small>${esc([x.manufacturer, model].filter(Boolean).join(" · "))}</small></div>
        <div class="zi"><span class="pill">${kind}</span>${bat ? `<span class="pill">${Math.round(parseFloat(bat.state))} %</span>` : ""}${lqi != null ? `<span class="pill">LQI ${lqi}</span>` : ""}</div>
        <div class="zs"><span class="dot ${st[0] === "ok" ? "ok" : st[0] === "off" ? "opt" : "todo"}"></span>${st[1]}</div>
        <div>${ents.length ? `<select data-act="zroom" data-dev="${esc(x.ieee_address)}" aria-label="Estancia"><option value="">Sin estancia</option>${areas.map(([id, n]) => `<option value="${esc(id)}" ${id === cur ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>` : `<span class="muted">Sin entidades en HA</span>`}</div>
        <div class="za">${edit ? `<button class="btn sm pri" data-act="zrename" data-n="${esc(x.friendly_name)}">Guardar</button><button class="btn sm" data-act="zcancel">Cancelar</button>`
          : `<button class="btn sm" data-act="zedit" data-ieee="${esc(x.ieee_address)}">Renombrar</button><button class="btn sm" data-act="zremove" data-n="${esc(x.friendly_name)}">Quitar</button>`}</div></div>`;
    }).join("");
    const evs = Z.events.map((e) => `<div class="rrow"><span class="dot ${e.bad ? "todo" : "ok"}"></span><div class="rn">${esc(e.txt)}<small>${new Date(e.t).toLocaleTimeString("es", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</small></div></div>`).join("");
    return `${Z.err ? `<p class="warn">${esc(Z.err)}</p>` : ""}
      <h2>Estado de la red</h2>
      <div class="card"><div class="rrow"><span class="dot ${online === false ? "todo" : "ok"}"></span><div class="rn">Zigbee2MQTT ${online === false ? "desconectado" : "conectado"}<small>Versión ${esc(ver)}${coord ? ` · Coordinador: ${esc((coord.definition && coord.definition.description) || coord.model_id || "—")}` : ""}${Z.devices ? ` · ${Z.devices.length - 1} dispositivos` : ""}</small></div>
          <button class="btn sm" data-act="zframe">${Z.frame ? "Ocultar Zigbee2MQTT completo" : "Abrir Zigbee2MQTT completo"}</button></div>
        <div class="rrow"><span class="dot ${pj ? "todo" : "opt"}"></span><div class="rn">Emparejar dispositivos nuevos<small>${pj ? `Abierto: <span class="z2m-count">${this._z2mCountdown()}</span> restante. Pon el dispositivo en modo emparejamiento.` : "Cerrado. Ábrelo y pon el dispositivo en modo emparejamiento."}</small></div>
          ${pj ? `<button class="btn sm" data-act="zpermit" data-t="0">Detener</button>` : `<button class="btn sm pri" data-act="zpermit" data-t="254">Permitir 4 minutos</button>`}</div></div>
      ${Z.frame ? `<h2>Zigbee2MQTT completo</h2><p class="muted" style="margin:0 0 10px">Mapa de red, actualizaciones OTA, enlaces y grupos. Es la propia interfaz de Zigbee2MQTT dentro del panel.</p>
        <iframe class="zframe" src="${esc(Z.frame)}" title="Zigbee2MQTT"></iframe>` : ""}
      ${evs ? `<h2>Actividad reciente</h2><div class="card">${evs}</div>` : ""}
      <h2>Dispositivos Zigbee${Z.devices ? ` <span class="muted">${list.length}</span>` : ""}</h2>
      <label class="fld"><input data-act="zq" value="${esc(Z.filter)}" placeholder="Buscar por nombre, fabricante o modelo…"></label>
      <div class="card">${!Z.devices ? `<p class="muted" style="margin:0">Leyendo la lista de dispositivos…</p>` : rows || `<p class="muted" style="margin:0">Ningún dispositivo coincide.</p>`}</div>
      <p class="muted">Renombrar cambia el nombre en Zigbee2MQTT sin tocar los entity_id de Home Assistant, así que tus automatizaciones y paneles no se rompen. La estancia se guarda con «Guardar cambios». La señal (LQI) aparece cuando el dispositivo reporta.</p>`;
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
      tiles.push(this._tile("bulb", `${on} / ${luces.length}`, "luces encendidas", "luces",
        `<button class="btn sm" data-act="all" data-d="light" data-s="turn_off" data-ids="${esc(luces.map((e) => e.id).join(","))}">Apagar todas</button>`));
    }
    const clima = by("clima");
    if (clima.length) {
      const temps = clima.map((e) => (e.dom === "sensor" && e.st.attributes.device_class === "temperature" ? parseFloat(e.st.state) : isClimate(e) ? parseFloat(e.st.attributes.current_temperature) : NaN)).filter(Number.isFinite);
      tiles.push(this._tile("temp", temps.length ? `${num(temps.reduce((a, b) => a + b, 0) / temps.length)}°` : "—", "temperatura media", "clima"));
    }
    const per = by("persianas");
    if (per.length) {
      const ab = per.filter((e) => e.st.state === "open" || e.st.state === "opening").length;
      tiles.push(this._tile("blind", `${ab} / ${per.length}`, "persianas abiertas", "persianas",
        `<button class="btn sm" data-act="all" data-d="cover" data-s="close_cover" data-ids="${esc(per.map((e) => e.id).join(","))}">Cerrar todas</button>`));
    }
    const acc = by("accesos");
    if (acc.length) {
      const ab = acc.filter((e) => this._isOpen(e)).length;
      tiles.push(this._tile(ab ? "unlock" : "lock", ab ? `${ab} abierto${ab > 1 ? "s" : ""}` : "Todo cerrado", "accesos", "accesos"));
    }
    if (by("energia").length) {
      const c = this._cfg.energy.consumo && this._hass.states[this._cfg.energy.consumo];
      const p = (c && Number.isFinite(parseFloat(c.state)) ? c : null) ||
        by("energia").find((e) => e.st.attributes.device_class === "power" && Number.isFinite(parseFloat(e.st.state)))?.st;
      tiles.push(this._tile("bolt", p ? this._fmtPower(p) : "—", "consumo actual", "energia"));
    }
    for (const t of this._cfg.types || []) {
      const es = by(t.id);
      if (es.length) tiles.push(this._tile(t.icon, String(es.length), t.name, t.id));
    }
    const rooms = {};
    all.filter((e) => e.area).forEach((e) => (rooms[e.area] ||= []).push(e));
    const names = Object.keys(rooms).sort((a, b) => a.localeCompare(b, "es"));
    return `<h2>Resumen</h2><div class="tiles">${tiles.join("")}</div>
      <h2>Estancias</h2><div class="grid">${names.map((n) => this._roomCard(n, rooms[n])).join("")}</div>`;
  }
  _tile(icon, value, label, view, extra = "") {
    return `<div class="card tile" data-act="nav" data-v="${view}"><div class="ico">${ico(icon)}</div><div class="v">${value}</div><div class="l">${label}</div>${extra ? `<div class="act">${extra}</div>` : ""}</div>`;
  }
  _roomCard(name, ents) {
    const chips = [];
    const l = ents.filter((e) => e.cat === "luces");
    if (l.length) chips.push(`Luces ${l.filter((e) => e.st.state === "on").length}/${l.length}`);
    const p = ents.filter((e) => e.cat === "persianas");
    if (p.length) chips.push(`Persianas ${p.filter((e) => e.st.state === "open").length}/${p.length}`);
    const a = ents.filter((e) => e.cat === "accesos" && this._isOpen(e));
    if (a.length) chips.push(`${a.length} abierto${a.length > 1 ? "s" : ""}`);
    const f1 = (v) => (v !== null && v !== undefined && v !== "" && Number.isFinite(+v) ? (+v).toFixed(1).replace(".", ",") + "°" : null);
    const cl = ents.find((e) => isClimate(e) && e.st.attributes.current_temperature != null);
    const sn = ents.find((e) => !isClimate(e) && e.cat === "clima" && e.st.attributes.device_class === "temperature" && Number.isFinite(parseFloat(e.st.state)));
    const real = cl ? f1(cl.st.attributes.current_temperature) : sn ? f1(sn.st.state) : null;
    const cons = cl ? f1(cl.st.attributes.temperature) : null;
    const rl = real ? `<div class="rl">Real <b>${real}</b>${cons ? `Consigna <b class="w">${cons}</b>` : ""}</div>` : "";
    const bg = safeBg(this._cfg.bg?.[name]);
    return `<div class="card tile room ${bg ? "has-bg" : ""}" ${bg ? `style="--bgimg:url('${esc(bg)}')"` : ""} data-act="room" data-r="${esc(name)}"><h3>${esc(name)}</h3>${rl}<div class="chipsr">${chips.join("<span>·</span>") || (rl ? "" : `<span>${ents.length} dispositivos</span>`)}</div></div>`;
  }
  _isOpen(e) {
    const s = e.st.state;
    if (e.dom === "lock") return s === "unlocked" || s === "open";
    if (e.dom === "cover") return s === "open" || s === "opening";
    if (e.dom === "binary_sensor") return s === "on" && ["door", "window", "garage_door", "opening", "lock"].includes(e.st.attributes.device_class);
    return false;
  }
  _renderRoom(ents) {
    let hid = 0;
    if (this._admin && this._view === "inicio" && this._room !== null) hid = this._all().filter((e) => !e.virtual && !e.visible && (e.area || "Sin asignar") === this._room).length;
    const note = hid ? `<p class="muted" style="margin:14px 0 0">${hid} entidad${hid === 1 ? "" : "es"} de esta estancia no se muestra${hid === 1 ? "" : "n"} (diagnóstico, configuración o sin datos). Para verlas: Instalador › Dispositivos, busca «${esc(this._room)}» y pulsa «Mostrar los ${hid}».</p>` : "";
    return `${ents.length ? `<div class="grid">${ents.map((e) => this._entity(e)).join("")}</div>` : `<div class="empty">Sin dispositivos.</div>`}${note}`;
  }
  _renderCategory(ents) {
    if (!ents.length) return `<div class="empty">Nada que mostrar aquí.</div>`;
    const rooms = {};
    ents.filter((e) => e.area).forEach((e) => (rooms[e.area] ||= []).push(e));
    const names = Object.keys(rooms).sort((x, y) => x.localeCompare(y, "es"));
    const loose = ents.filter((e) => !e.area);
    return names.map((n) => `<h2>${esc(n)}</h2><div class="grid">${rooms[n].map((e) => this._entity(e)).join("")}</div>`).join("") +
      (loose.length ? `${names.length ? "<h2>Otros dispositivos</h2>" : ""}<div class="grid">${loose.map((e) => this._entity(e)).join("")}</div>` : "");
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
    const icon = ico({ light: "bulb", climate: "temp", climate_group: "temp", thermo: "temp", water_heater: "drop", cover: "blind", lock: "lock", switch: "plug", fan: "fan", input_boolean: "power", scene: "scene", number: "tool", input_number: "tool", select: "grid", input_select: "grid", button: "play", input_button: "play", script: "play", media_player: "music", sensor: "sensor", binary_sensor: "eye" }[dom]);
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
    else if (dom === "number" || dom === "input_number") {
      const step = Number(a.step) > 0 ? Number(a.step) : 1, dec = Math.min(3, (String(step).split(".")[1] || "").length), v = parseFloat(st.state);
      body = `<div class="stepper"><button data-act="numstep" data-d="-1" data-id="${esc(id)}" aria-label="Bajar">−</button>
        <span class="set">${Number.isFinite(v) ? esc(num(v, dec)) : "—"}${a.unit_of_measurement ? ` <small>${esc(a.unit_of_measurement)}</small>` : ""}</span><button data-act="numstep" data-d="1" data-id="${esc(id)}" aria-label="Subir">+</button></div>`;
    } else if (dom === "select" || dom === "input_select") {
      body = `<select class="sel" data-act="selopt" data-id="${esc(id)}" aria-label="${esc(e.name)}">${(a.options || []).map((o) => `<option value="${esc(o)}" ${o === st.state ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
    } else if (dom === "button" || dom === "input_button") right = `<button class="btn sm pri" data-act="press" data-id="${esc(id)}">Pulsar</button>`;
    else if (dom === "scene" || dom === "script") right = `<button class="btn sm pri" data-act="run" data-id="${esc(id)}">Activar</button>`;
    else if (dom === "media_player") right = `<button class="btn sm" data-act="mp" data-id="${esc(id)}">${ico(st.state === "playing" ? "pause" : "play")}</button>`;
    else if (dom === "lock") {
      const lk = st.state === "locked";
      right = `<span class="${lk ? "ok" : "warn"}">${lk ? "Cerrada" : st.state === "unlocked" ? "Abierta" : esc(st.state)}</span>`;
      body = `<div class="row"><button class="btn sm" data-act="lock" data-id="${esc(id)}" data-lk="${lk ? 0 : 1}">${lk ? "Abrir" : "Cerrar con llave"}</button></div>`;
    } else if (dom === "cover") {
      const lab = { open: "Abierta", closed: "Cerrada", opening: "Abriendo…", closing: "Cerrando…" }[st.state] || st.state;
      right = `<span class="muted">${lab}${a.current_position != null ? ` · ${a.current_position}%` : ""}</span>`;
      body = `<div class="row c"><button class="btn round" data-act="cover" data-s="open_cover" data-id="${esc(id)}" aria-label="Abrir">${ico("up")}</button>
        <button class="btn round" data-act="cover" data-s="stop_cover" data-id="${esc(id)}" aria-label="Parar">${ico("stop")}</button>
        <button class="btn round" data-act="cover" data-s="close_cover" data-id="${esc(id)}" aria-label="Cerrar">${ico("down")}</button></div>` +
        (a.current_position != null ? `<input type="range" min="0" max="100" value="${a.current_position}" data-act="pos" data-id="${esc(id)}" aria-label="Posición">` : "");
    } else if (dom === "climate" || dom === "climate_group" || dom === "thermo" || dom === "water_heater") {
      const act = ACTION[a.hvac_action] ?? "";
      right = act ? `<span class="badge ${a.hvac_action === "heating" ? "heat" : ""}">${act}</span>` : "";
      const curN = a.current_temperature != null ? Number(a.current_temperature) : NaN;
      if (Number.isFinite(curN)) {
        const [ent, dec] = curN.toFixed(1).split(".");
        body = `<div class="big">${ent}<span class="dec">,${dec}</span><span class="deg">°</span></div>`;
        if (a.current_humidity != null) body += `<div class="sub">Humedad ${num(a.current_humidity, 0)} %</div>`;
      }
      if (a.casa_mixed) body += this._mxCardHtml(id, a);
      else if (a.temperature != null) {
        body += `<div class="stepper"><button data-act="temp" data-d="-1" data-id="${esc(id)}" aria-label="Bajar">−</button>
          <span class="set">${Number(a.temperature).toFixed(1).replace(".", ",")}°</span><button data-act="temp" data-d="1" data-id="${esc(id)}" aria-label="Subir">+</button></div><div class="cap">Consigna</div>`;
      }
      if (!a.casa_mixed && (dom === "climate" || dom === "climate_group") && (a.hvac_modes || []).length) {
        body += `<div class="chips" style="justify-content:center">${a.hvac_modes.map((m) => `<button class="btn sm ${st.state === m ? "on" : ""}" data-act="hvac" data-m="${esc(m)}" data-id="${esc(id)}">${HVAC[m] || esc(m)}</button>`).join("")}</div>`;
      }
      if (!a.casa_mixed && a.engine === "casa_panel" && a.problem) body += `<div class="warn" style="margin-top:8px;font-size:13px;text-align:center">${esc(a.problem)}</div>`;
      if (dom !== "water_heater") body += this._tsCardHtml(id, a);
      if (dom !== "thermo") body += `<button class="btn chartbtn" data-act="hist" data-id="${esc(id)}">${ico("chart")}Ver gráficas</button>`;
      const info = [dom === "climate_group" ? `${a.members} termostato${a.members > 1 ? "s" : ""}${a.members_on < a.members ? ` (${a.members - a.members_on} sin conexión)` : ""}${st.state === "mixed" ? " · modos distintos" : ""}` : ""].filter(Boolean);
      if (info.length) body += `<div class="muted" style="margin-top:10px;text-align:center">${info.join(" · ")}</div>`;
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

  /* ---------- estancias propuestas por el nombre ---------- */
  _roomProposals(d) {
    if (this._roomIgnore) return [];
    const areas = Object.entries(this._hass.areas || {}).map(([id, a]) => [id, a.name]);
    if (!areas.length) return [];
    return this._allWith(d).filter((e) => !e.virtual && e.visible && !e.area && !d.rooms[e.id]).map((e) => {
      const r = guessRoom(`${e.st.attributes.friendly_name || ""} ${e.id.split(".")[1] || ""}`, areas);
      return r ? { e, room: r, roomName: this._hass.areas[r].name } : null;
    }).filter(Boolean);
  }
  _roomBoxHtml(prop) {
    if (!prop.length) return "";
    return `<div class="card"><div class="row" style="gap:8px;margin-bottom:6px"><b>Estancias propuestas por el nombre</b><span class="sp"></span>
      <button class="btn sm" data-act="roomaccept">Aceptar las ${prop.length}</button><button class="btn sm" data-act="roomignore">Ignorar</button></div>
      <p class="muted" style="margin:0 0 8px">Dispositivos sin estancia cuyo nombre menciona una. Es una propuesta: revisa antes de aceptar.</p>
      ${prop.slice(0, 12).map((x) => `<div class="rrow"><div class="rn">${esc(x.e.name)}<small>${esc(x.e.id)}</small></div><span>${esc(x.roomName)}</span><button class="btn sm" data-act="roomone" data-id="${esc(x.e.id)}" data-r="${esc(x.room)}">Aceptar</button></div>`).join("")}
      ${prop.length > 12 ? `<p class="muted" style="margin:8px 0 0">y ${prop.length - 12} más</p>` : ""}</div>`;
  }

  /* ---------- puesta en marcha: lista de comprobaciones e informe ---------- */
  async _comLoadHeating() {
    try { const r = await this._hass.callWS({ type: "casa_panel/heating_get" }), c = r.config || {}, st = r.stats || {}; this._comHt = { mode: c.mode, profile: c.profile, cycles: st.cycles || 0, agree: st.machine_agree_pct }; }
    catch (_) { this._comHt = { error: true }; }
    this._render();
  }
  /** Lo que falta antes de entregar la casa. Cada comprobación: ok, opt (opcional), t (título), d (detalle), go (pestaña) e items (lista completa para el informe). */
  _commissionChecks(d, all, areas, na, nProp = 0) {
    const list = (arr, n = 5) => arr.slice(0, n).join(", ") + (arr.length > n ? `… (+${arr.length - n})` : "");
    const nm = (e) => e.name || e.id;
    const sinRoom = all.filter((e) => e.visible && !e.area);
    const prop = nProp;
    const therm = all.filter((e) => e.visible && ["climate", "climate_group", "thermo"].includes(e.dom) && !this._unavailable(e));
    const noSched = therm.filter((e) => { const t = (d.tsched || {})[e.id]; return !t || !(t.plan || []).length; });
    const low = [];
    for (const [id, st] of Object.entries(this._hass.states)) {
      const a = st.attributes || {};
      if (a.device_class !== "battery") continue;
      const n = parseFloat(st.state), dom = id.split(".")[0];
      if (dom === "sensor" && Number.isFinite(n) && n <= 20) low.push(`${a.friendly_name || id} (${Math.round(n)} %)`);
      else if (dom === "binary_sensor" && st.state === "on") low.push(`${a.friendly_name || id} (batería baja)`);
    }
    const echoT = (d.therms || []).filter((t) => this._echoSensor(t));
    const views = this._views || [], badViews = views.filter((v) => this._mpFound(v).n < 3);
    const al = { ...ALERT_DEFAULTS, ...(d.alerts || {}) }, H = this._comHt;
    const out = [
      { ok: areas.length > 0, t: "Estancias", d: areas.length ? `${areas.length} definidas` : "Aún no hay ninguna", go: "estancias" },
      { ok: !sinRoom.length, t: "Dispositivos con estancia", d: sinRoom.length ? `${sinRoom.length} visibles sin estancia: ${list(sinRoom.map(nm))}${prop ? `. ${prop} con propuesta por el nombre` : ""}` : "Todos los visibles tienen estancia", go: "dispositivos", items: sinRoom.map(nm) },
      { ok: !na.length, t: "Conexión de dispositivos", d: na.length ? `${na.length} sin conexión: ${list(na.map(nm))}` : "Todos responden", go: "dispositivos", items: na.map(nm) },
      { ok: !low.length, t: "Baterías", d: low.length ? `${low.length} con batería baja: ${list(low)}` : "Ninguna batería baja", go: "dispositivos", items: low },
      ...((d.therms || []).length ? [{ ok: !echoT.length, t: "Sondas de los termostatos", d: echoT.length ? `${echoT.length} leen la consigna en vez de la temperatura: ${list(echoT.map((t) => t.name || t.id))}` : "Cada termostato de sonda y consigna lee una sonda de temperatura", go: "termostatos", items: echoT.map((t) => t.name || t.id) }] : []),
      { ok: !noSched.length, opt: true, t: "Termostatos con horario", d: therm.length ? (noSched.length ? `${noSched.length} de ${therm.length} sin horario: ${list(noSched.map(nm))}` : `${therm.length} con horario`) : "No hay termostatos", go: "termostatos", items: noSched.map(nm) },
      { ok: views.length > 0 && !badViews.length, opt: !views.length, t: "Vistas de máquina", d: !views.length ? "Ninguna configurada" : badViews.length ? `${badViews.length} sin entidades: ${list(badViews.map((v) => v.name || v.panel.nav))}` : `${views.length} encuentran sus entidades`, go: "ajustes", items: badViews.map((v) => v.name || v.panel.nav) },
    ];
    if (H === null) out.push({ ok: false, opt: true, t: "Calefacción", d: "Comprobando…", go: "calefaccion" });
    else if (H.error) out.push({ ok: false, opt: true, t: "Calefacción", d: "No se pudo leer su estado", go: "calefaccion" });
    else if (!H.profile || H.mode === "off") out.push({ ok: false, opt: true, t: "Calefacción", d: "Sin configurar (opcional si la casa no tiene máquina)", go: "calefaccion" });
    else if (H.cycles < 50) out.push({ ok: false, t: "Calefacción", d: `En sombra con solo ${H.cycles} ciclos: déjala funcionar unos días antes de fiarte. Solo compara, no gobierna`, go: "calefaccion" });
    else if (H.agree != null && H.agree < 90) out.push({ ok: false, t: "Calefacción", d: `En sombra: coincide el ${H.agree} % con la instalación en ${H.cycles} ciclos. Revisa las diferencias`, go: "calefaccion" });
    else out.push({ ok: true, t: "Calefacción", d: `En sombra: coincide el ${H.agree ?? "—"} % en ${H.cycles} ciclos. Solo compara, no gobierna`, go: "calefaccion" });
    out.push({ ok: !!(al.on && al.notify.length), opt: true, t: "Avisos automáticos", d: al.on && al.notify.length ? `Activos hacia ${al.notify.length} dispositivo${al.notify.length > 1 ? "s" : ""}` : "No configurados", go: "avisos" });
    const ng = (d.groups || []).length;
    out.push({ ok: ng > 0, opt: true, t: "Termostatos agrupados", d: ng ? `${ng} grupo${ng > 1 ? "s" : ""}` : "Opcional: unir varios termostatos en uno", go: "termostatos" });
    out.push({ ok: Object.keys(d.bg || {}).length > 0, opt: true, t: "Fondos de estancia", d: Object.keys(d.bg || {}).length ? `${Object.keys(d.bg).length} con fondo` : "Opcional: una foto por estancia", go: "estancias" });
    return out;
  }
  /** Informe de la puesta en marcha como página que se descarga y se imprime o se guarda como PDF. */
  _commissionReport() {
    const d = this._draft || this._cfg, all = this._allWith(d).filter((e) => !e.virtual);
    const areas = Object.entries(this._hass.areas || {}).map(([id, a]) => [id, a.name]);
    const na = all.filter((e) => this._unavailable(e) && (e.visible || !(e.dom === "sensor" || e.dom === "binary_sensor")));
    const checks = this._commissionChecks(d, all, areas, na, this._roomProposals(d).length);
    const date = new Date().toLocaleDateString("es", { day: "numeric", month: "long", year: "numeric" });
    const state = (c) => (c.ok ? ["Correcto", "ok"] : c.opt ? ["Opcional", "opt"] : ["Pendiente", "todo"]);
    const pend = checks.filter((c) => !c.ok && !c.opt).length;
    const therm = all.filter((e) => e.visible && ["climate", "climate_group", "thermo"].includes(e.dom)).length;
    const rows = checks.map((c) => { const [label, cls] = state(c); const items = (c.items || []).slice(0, 40);
      return `<tr><td class="s ${cls}">${label}</td><td><b>${esc(c.t)}</b><div>${esc(c.d)}</div>${items.length ? `<ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}${(c.items || []).length > 40 ? `<li>y ${(c.items || []).length - 40} más</li>` : ""}</ul>` : ""}</td></tr>`; }).join("");
    const title = esc(d.title || "Casa");
    const html = `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Informe de puesta en marcha · ${title}</title><style>
body{font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;color:#1d2126;max-width:820px;margin:32px auto;padding:0 20px}
h1{font-size:24px;margin:0 0 4px}.sub{color:#5b6570;margin:0 0 20px}.sum{display:flex;gap:12px;flex-wrap:wrap;margin:0 0 20px}.sum div{flex:1;min-width:120px;border:1px solid #d6dbe0;border-radius:10px;padding:10px 14px}.sum b{display:block;font-size:22px}
table{border-collapse:collapse;width:100%}td{border-top:1px solid #d6dbe0;padding:10px 8px;vertical-align:top}td.s{width:96px;font-weight:600}.ok{color:#1b7f4b}.opt{color:#6b7580}.todo{color:#b45a00}
ul{margin:6px 0 0;padding-left:20px;color:#444}.foot{margin-top:28px;color:#6b7580;font-size:12px}button{font:inherit;padding:8px 14px;border:1px solid #9aa4ae;border-radius:8px;background:#fff;cursor:pointer}
@media print{.noprint{display:none}body{margin:0}}</style></head><body>
<p class="noprint"><button onclick="window.print()">Imprimir o guardar como PDF</button></p>
<h1>Informe de puesta en marcha</h1><p class="sub">${title} · ${esc(date)}</p>
<div class="sum"><div><b>${all.filter((e) => e.visible).length}</b>dispositivos visibles</div><div><b>${areas.length}</b>estancias</div><div><b>${therm}</b>termostatos</div><div><b class="${pend ? "todo" : "ok"}">${pend}</b>pendientes</div></div>
<table>${rows}</table>
<p class="foot">Generado por Casa Panel. Lo marcado como opcional no impide entregar la instalación.</p></body></html>`;
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([html], { type: "text/html" })); a.download = "informe-puesta-en-marcha.html"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    this._flash("Informe descargado");
  }

  /* ---------- avisos automáticos ---------- */
  async _alLoad() {
    if (this._alBusy) return;
    this._alBusy = true;
    try { this._al = await this._hass.callWS({ type: "casa_panel/alerts_status" }); } catch (_) { this._al = { log: [], active: [], services: [], error: true }; }
    this._alBusy = false; this._render();
  }
  async _alTest() {
    const list = (this._draft.alerts || {}).notify || [];
    if (!list.length) { this._flash("Elige primero a qué dispositivo avisar"); return; }
    try {
      const r = await this._hass.callWS({ type: "casa_panel/alerts_test", notify: list });
      this._flash(r.sent.length ? `Aviso enviado a ${r.sent.length} dispositivo${r.sent.length > 1 ? "s" : ""}` : `No se pudo enviar: ${(r.errors || []).join("; ")}`);
    } catch (e) { this._flash("Error: " + (e.message || e.code)); }
    this._al = undefined; this._alLoad();
  }
  _alertsHtml(d) {
    if (this._itab !== "avisos") return "";
    if (this._al === undefined) { this._al = null; this._alLoad(); }
    const a = { ...ALERT_DEFAULTS, ...(d.alerts || {}), kinds: { ...ALERT_DEFAULTS.kinds, ...((d.alerts || {}).kinds || {}) } }, A = this._al || { log: [], active: [], services: [] };
    const svc = [...new Set([...(A.services || []), ...a.notify])];
    const KIND = [["fault", "Fallo de la máquina", "Cuando una vista de máquina muestra un código de fallo distinto de 0."], ["offline", "Dispositivo sin conexión", "Termostatos, la marcha de las máquinas y las entidades del cerebro de calefacción."], ["disagree", "Calefacción no coincide", "El cerebro en sombra no coincide con la instalación (marcha/paro o impulsión) durante un rato seguido."], ["active_stop", "El control real se paró solo", "Cuando el control real de la calefacción vuelve a sombra por falta de lecturas, una escritura fallida o un conflicto con otro sistema."]];
    const num = (k, label, unit) => `<label class="fld">${label}<span class="row" style="gap:8px"><input class="alnum" type="number" min="${ALERT_LIMITS[k][0]}" max="${ALERT_LIMITS[k][1]}" data-act="alnum" data-k="${k}" value="${a[k]}"><span class="muted">${unit}</span></span></label>`;
    const nameOf = (key) => { const id = key.split(":").slice(1).join(":"), s = this._hass.states[id]; return (s && s.attributes.friendly_name) || id; };
    const when = (ts) => new Date(ts * 1000).toLocaleString("es", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    return `<h2>Avisos automáticos</h2>
      <div class="card"><label class="chk"><input type="checkbox" data-act="alon" ${a.on ? "checked" : ""}> Activar los avisos de esta casa</label>
        <p class="muted" style="margin:6px 0 0">Una notificación cuando algo falla y se mantiene. No repite el mismo aviso antes del plazo indicado y avisa una vez cuando se resuelve. Solo manda notificaciones: no toca ningún dispositivo.</p></div>
      <h2>A quién avisar</h2>
      <div class="card">${this._al === null ? `<p class="muted" style="margin:0">Buscando los servicios de notificación…</p>` : svc.length
        ? svc.map((x) => `<label class="chk"><input type="checkbox" data-act="alnotify" data-s="${esc(x)}" ${a.notify.includes(x) ? "checked" : ""}> ${esc(x)}${(A.services || []).includes(x) ? "" : ' <span class="muted">(ya no existe)</span>'}</label>`).join("")
        : `<p class="muted" style="margin:0">Esta casa no tiene servicios de notificación. Instala la app de Home Assistant en el móvil (crea uno «notify.mobile_app_…») o usa «notify.persistent_notification».</p>`}
        <div class="row" style="gap:8px;margin-top:10px"><button class="btn" data-act="altest" ${a.notify.length ? "" : "disabled"}>Enviar aviso de prueba</button><span class="muted">Usa lo elegido aquí, sin necesidad de guardar.</span></div></div>
      <h2>Qué avisar</h2>
      <div class="card">${KIND.map(([k, t, desc]) => `<label class="chk"><input type="checkbox" data-act="alkind" data-k="${k}" ${a.kinds[k] ? "checked" : ""}> <span>${t}<small class="muted" style="display:block">${desc}</small></span></label>`).join("")}
        <div class="row" style="gap:16px;flex-wrap:wrap;margin-top:6px">${num("offline_min", "Sin conexión durante", "minutos")}${num("disagree_min", "No coincide durante", "minutos")}${num("repeat_hours", "No repetir antes de", "horas")}</div></div>
      <h2>Últimos avisos</h2>
      <div class="card">${(A.active || []).length ? `<p class="warn" style="margin:0 0 8px">En vigilancia ahora: ${A.active.map((x) => esc(nameOf(x.key))).join(", ")}</p>` : ""}
        ${(A.log || []).length ? A.log.slice(0, 12).map((x) => `<div class="rrow"><div class="rn">${esc(x.title)}<small>${esc(x.message)}</small></div><span class="muted">${when(x.ts)}</span><span class="${x.errors && x.errors.length ? "warn" : "muted"}">${x.errors && x.errors.length ? "con errores" : `${x.sent.length} enviado${x.sent.length === 1 ? "" : "s"}`}</span></div>`).join("") : `<p class="muted" style="margin:0">Todavía no se ha avisado de nada desde que arrancó Home Assistant.</p>`}</div>`;
  }

  /* ---------- instalador ---------- */
  _renderInstaller() {
    if (!this._draft) { this._draft = JSON.parse(JSON.stringify(this._cfg)); this._dirty = false; }
    const d = this._draft, all = this._allWith(d).filter((e) => !e.virtual);
    d.groups ||= []; d.types ||= []; d.cats ||= {};
    const defs = this._catDefs(d);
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
      <div><select data-act="ct" data-id="${esc(e.id)}"><option value="">Auto (${esc(defs[e.catAuto]?.label || "")})</option>${this._catOrder(d).map((k) => `<option value="${esc(k)}" ${d.cats[e.id] === k ? "selected" : ""}>${esc(defs[k].label)}</option>`).join("")}</select>${this._unavailable(e) ? ` <span class="pill warn">sin datos</span>` : ""}</div>`).join("");
    const P = {}, thermList = this._thermListOf(d);
    const goto = (v, label) => `<button class="btn sm" data-act="itab" data-v="${v}">${label}</button>`;
    if (this._comHt === undefined && this._admin) { this._comHt = null; this._comLoadHeating(); }
    const roomProp = this._roomProposals(d);
    const steps = this._commissionChecks(d, all, areas, na, roomProp.length);
    const pend = steps.filter((x) => !x.ok && !x.opt).length;
    P.resumen = `<div class="stats">
        <div class="card"><div class="n">${all.length}</div><div class="l">Entidades detectadas</div></div>
        <div class="card"><div class="n">${all.filter((e) => e.visible).length}</div><div class="l">Visibles para el usuario</div></div>
        <div class="card"><div class="n">${areas.length}</div><div class="l">Estancias</div></div>
        <div class="card"><div class="n ${na.length ? "warn" : ""}">${na.length}</div><div class="l">Sin conexión</div></div></div>
      <div class="row" style="gap:8px;align-items:center;margin:18px 0 8px"><h2 style="margin:0">Puesta en marcha</h2><span class="${pend ? "warn" : "muted"}">${pend ? `${pend} pendiente${pend > 1 ? "s" : ""}` : "Todo en orden"}</span><span class="sp"></span><button class="btn sm" data-act="report">Exportar informe</button></div>
      <div class="card">${steps.map((x) => `<div class="rrow"><span class="dot ${x.ok ? "ok" : x.opt ? "opt" : "todo"}"></span>
        <div class="rn">${x.t}<small>${esc(x.d)}</small></div>${goto(x.go, x.ok ? "Revisar" : "Abrir")}</div>`).join("")}</div>
      ${na.length ? `<h2>Dispositivos sin conexión</h2><div class="card"><p class="warn" style="margin:0">${na.slice(0, 12).map((e) => esc(e.name)).join(", ")}${na.length > 12 ? "…" : ""}</p></div>` : ""}
      ${naHidden ? `<p class="muted">${naHidden} sensores técnicos sin datos están ocultos por defecto (filtro «Sin datos» en Dispositivos).</p>` : ""}`;
    P.ajustes = `${this._mpSetupHtml(d)}<h2>General</h2>
      <div class="card"><label class="fld">Nombre del panel<input data-act="title" value="${esc(d.title)}" maxlength="60"></label>
        <label class="fld">Sensor de consumo total (W)<select data-act="en" data-k="consumo">${opt(power.map((e) => [e.id, e.name]), d.energy.consumo || "", "Automático")}</select></label>
        <label class="fld">Sensor de producción solar (W)<select data-act="en" data-k="solar">${opt(power.map((e) => [e.id, e.name]), d.energy.solar || "", "Ninguno")}</select></label></div>`;
    P.estancias = `<h2>Estancias</h2>
      <div class="card">
        ${areas.length ? areas.map(([id, n]) => { const u = safeBg(d.bg[n]); const cnt = all.filter((e) => (d.rooms[e.id] || "") === id || (!d.rooms[e.id] && e.area === n)).length;
          return `<div class="rrow"><div class="thumb" ${u ? `style="background-image:url('${esc(u)}')"` : ""}></div><div class="rn">${esc(n)}<small>${cnt} dispositivo${cnt === 1 ? "" : "s"}</small></div>
            <label class="btn sm">${u ? "Cambiar fondo" : "Añadir fondo"}<input type="file" accept="image/*" hidden data-act="bgfile" data-room="${esc(n)}"></label>
            ${u ? `<button class="btn sm" data-act="bgdel" data-room="${esc(n)}">Quitar</button>` : ""}</div>`; }).join("") : `<span class="muted">Aún no hay estancias.</span>`}
        <div class="row" style="margin:12px 0 0"><input data-act="newroom" placeholder="Nueva estancia (p. ej. Salón, Cocina…)" maxlength="40" style="flex:1;font:inherit;font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
          <button class="btn pri" data-act="addroom">Crear</button></div>
        <p class="muted" style="margin:10px 0 0">Se crean como áreas de Home Assistant, así que también las verás en sus ajustes. Después asigna dispositivos abajo, uno a uno o en bloque.</p></div>`;
    P.tipos = `<h2>Tipos de dispositivo (paneles)</h2>
      <p class="muted" style="margin:0 0 10px">Cada tipo es un panel del menú. Los de serie se detectan solos; crea los tuyos (p. ej. «Radiadores», «Aerotermia») y clasifica en ellos tus dispositivos en la lista de abajo, uno a uno o en bloque.</p>
      <div class="card">
        <div class="chips" style="margin:0 0 12px">${CAT_ORDER.map((k) => `<span class="pill" style="font-size:13px;padding:3px 10px">${CATS[k].label} · de serie</span>`).join("")}</div>
        ${d.types.map((t) => `<div class="row" style="margin:0 0 8px">
          <select data-act="ticon" data-tid="${esc(t.id)}" aria-label="Icono" style="width:auto;font:inherit;font-size:14px;padding:7px 9px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">${Object.entries(PICKABLE).map(([k, n]) => `<option value="${k}" ${(ICONS[t.icon] ? t.icon : "grid") === k ? "selected" : ""}>${n}</option>`).join("")}</select>
          <input data-act="tname" data-tid="${esc(t.id)}" value="${esc(t.name)}" maxlength="40" aria-label="Nombre del tipo" style="flex:1;font:inherit;font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
          <span class="muted">${all.filter((e) => e.cat === t.id).length} disp.</span>
          <button class="btn sm" data-act="tdel" data-tid="${esc(t.id)}">Eliminar</button></div>`).join("")}
        <div class="row" style="margin:0">
          <select data-act="newtypeicon" aria-label="Icono" style="width:auto;font:inherit;font-size:14px;padding:7px 9px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">${Object.entries(PICKABLE).map(([k, n]) => `<option value="${k}" ${"grid" === k ? "selected" : ""}>${n}</option>`).join("")}</select>
          <input data-act="newtypename" placeholder="Nuevo tipo (p. ej. Radiadores)" maxlength="40" style="flex:1;font:inherit;font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
          <button class="btn pri" data-act="typeadd">Crear tipo</button></div>
      </div>`;
    const groupsHtml = `<p class="muted" style="margin:0 0 10px">Une varios termostatos en uno solo: se muestra la temperatura media y, al cambiar la consigna o el modo, se aplica a todos. Los termostatos agrupados dejan de aparecer sueltos.</p>
      ${d.groups.map((g) => `<div class="card" style="margin-bottom:10px">
        <div class="row" style="margin:0 0 10px;flex-wrap:wrap">
          <input data-act="gname" data-gid="${esc(g.id)}" value="${esc(g.name)}" placeholder="Nombre (p. ej. Radiadores)" maxlength="60" style="flex:1;min-width:150px;font:inherit;font-size:14px;padding:8px 10px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
          <select data-act="groom" data-gid="${esc(g.id)}" style="width:auto;font:inherit;font-size:14px;padding:7px 9px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">${opt(areas, g.room || "", "Estancia: automática")}</select>
          <select data-act="gtype" data-gid="${esc(g.id)}" style="width:auto;font:inherit;font-size:14px;padding:7px 9px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit"><option value="">Tipo: Clima (auto)</option>${this._catOrder(d).filter((k) => k !== "clima").map((k) => `<option value="${esc(k)}" ${d.cats["group:" + g.id] === k ? "selected" : ""}>${esc(defs[k].label)}</option>`).join("")}</select>
          <button class="btn sm" data-act="gdel" data-gid="${esc(g.id)}">Eliminar</button></div>
        <div class="muted" style="margin-bottom:6px">Termostatos que lo forman (${g.members.length}):</div>
        <div class="chips" style="margin:0">${all.filter((e) => e.dom === "climate").map((c) => `<label class="pill" style="font-size:13px;padding:4px 10px;cursor:pointer;${g.members.includes(c.id) ? "background:var(--c);color:#fff" : ""}"><input type="checkbox" data-act="gmem" data-gid="${esc(g.id)}" data-id="${esc(c.id)}" ${g.members.includes(c.id) ? "checked" : ""} style="display:none">${esc(c.name)}${c.area ? ` · ${esc(c.area)}` : ""}</label>`).join("") || `<span class="muted">No hay termostatos.</span>`}</div>
      </div>`).join("")}
      <button class="btn" data-act="gnew">＋ Nuevo termostato agrupado</button>`;
    P.termostatos = this._thermTabHtml(d, areas, thermList, groupsHtml);
    P.dispositivos = `<h2>Dispositivos</h2>
      ${this._roomBoxHtml(roomProp)}
      <label class="fld"><input data-act="q" value="${esc(this._q)}" placeholder="Buscar por nombre, entidad o estancia…"></label>
      <div class="row" style="flex-wrap:wrap;margin:0 0 10px">
        <select data-act="tf" style="width:auto;font:inherit;padding:7px 9px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
          ${[["", "Todos"], ["_visible", "Solo visibles"], ["_hidden", "Solo ocultos"], ["_nodata", "Sin datos"], ...this._catOrder(d).map((k) => [k, this._catDefs(d)[k].label])]
            .map(([v, l]) => `<option value="${v}" ${v === tf ? "selected" : ""}>${l}</option>`).join("")}
        </select>
        <span class="muted">${filt.length} en la lista</span><span class="sp"></span>
        <button class="btn sm" data-act="bulk" data-v="0" ${filt.length ? "" : "disabled"}>Ocultar los ${filt.length}</button>
        <button class="btn sm" data-act="bulk" data-v="1" ${filt.length ? "" : "disabled"}>Mostrar los ${filt.length}</button>
        <select data-act="bulkroom" ${filt.length ? "" : "disabled"} style="width:auto;font:inherit;font-size:13px;padding:5px 8px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
          <option value="">Mover los ${filt.length} a…</option>${areas.map(([id, n]) => `<option value="${esc(id)}">${esc(n)}</option>`).join("")}<option value="__none">Quitar estancia asignada</option></select>
        <select data-act="bulktype" ${filt.length ? "" : "disabled"} style="width:auto;font:inherit;font-size:13px;padding:5px 8px;border:1px solid var(--b);border-radius:8px;background:var(--card);color:inherit">
          <option value="">Clasificar los ${filt.length} como…</option>${this._catOrder(d).map((k) => `<option value="${esc(k)}">${esc(defs[k].label)}</option>`).join("")}<option value="__auto">Automático</option></select>
      </div>
      <div class="card"><div class="tbl"><div class="h">Ver</div><div class="h">Nombre</div><div class="h">Estancia</div><div class="h">Tipo</div>${rows}</div>
        ${filt.length > shown.length ? `<p class="muted">Mostrando ${shown.length} de ${filt.length}. Afina la búsqueda.</p>` : ""}</div>`;
    P.copia = `<h2>Copiar configuración a otra instalación</h2>
      <div class="card"><div class="row"><button class="btn" data-act="export">Descargar JSON</button><button class="btn" data-act="import">Aplicar JSON pegado</button></div>
        <textarea data-act="json" placeholder="Pega aquí una configuración exportada…"></textarea>
        <p class="muted">Sirve para dejar una casa igual que otra. Los entity_id que no existan aquí se ignoran.</p></div>`;
    P.zigbee = `<div class="z2m">${this._z2mHtml()}</div>`;
    P.servicios = `<div class="svc">${this._svcHtml()}</div>`;
    P.zwave = `<div class="zw">${this._zwHtml()}</div>`;
    P.avisos = this._alertsHtml(d);
    P.calefaccion = `<div class="ht">${this._htHtml()}</div>`;
    const tabs = Object.entries(INSTALL_TABS).filter(([k]) => k !== "zigbee" || this._hasZ2m()).map(([k, m]) => {
      const n = { estancias: areas.length, dispositivos: all.length, tipos: d.types.length, termostatos: thermList.length }[k];
      return `<button class="itab ${this._itab === k ? "on" : ""}" data-act="itab" data-v="${k}">${m.label}${n ? ` <small>${n}</small>` : ""}${k === "resumen" && na.length ? ` <small class="w">${na.length}</small>` : ""}</button>`;
    }).join("");
    return `<div class="inst">
      <div class="bar"><button class="btn pri" data-act="save" ${this._dirty ? "" : "disabled"}>Guardar cambios</button>
        <button class="btn" data-act="discard" ${this._dirty ? "" : "disabled"}>Descartar</button>
        <span class="muted">${this._dirty ? "Cambios sin guardar" : "Todo guardado"}</span></div>
      <div class="itabs" role="tablist">${tabs}</div>
      ${P[this._itab] || P.resumen}</div>`;
  }
  _filtered(all) {
    const q = this._q.toLowerCase(), tf = this._tf || "";
    return all.filter((e) => !e.virtual &&
      (!q || e.id.includes(q) || e.name.toLowerCase().includes(q) || e.area.toLowerCase().includes(q)) &&
      (!tf || (tf === "_nodata" ? this._unavailable(e) : tf === "_visible" ? e.visible : tf === "_hidden" ? !e.visible : e.cat === tf)));
  }
  /** Reduce la foto en el navegador (máx. 1920 px, JPEG) para que pese poco y se vea nítida. */
  async _toJpeg(file) {
    const bmp = await createImageBitmap(file);
    const k = Math.min(1, 1920 / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    for (const q of [0.82, 0.7, 0.55, 0.4]) {
      const b64 = c.toDataURL("image/jpeg", q).split(",")[1];
      if (b64.length * 0.75 < 2_300_000) return b64;
    }
    throw new Error("La imagen es demasiado grande");
  }
  async _uploadBg(input) {
    const file = input.files && input.files[0], room = input.dataset.room;
    if (!file || !room) return;
    this._flash("Subiendo fondo…");
    try {
      const data = await this._toJpeg(file);
      const r = await this._hass.callWS({ type: "casa_panel/upload_bg", room, data });
      this._draft.bg = { ...(this._draft.bg || {}), [room]: r.url };
      this._markDirty(); this._flash("Fondo subido: pulsa Guardar cambios"); this._render();
    } catch (e) { this._flash(`No se pudo subir: ${e.message || e.code || "error"}`); }
  }
  async _delBg(room) {
    try {
      await this._hass.callWS({ type: "casa_panel/delete_bg", room });
      const bg = { ...(this._draft.bg || {}) }; delete bg[room]; this._draft.bg = bg;
      this._markDirty(); this._render();
    } catch (e) { this._flash(`No se pudo quitar: ${e.message || e.code || "error"}`); }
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
      this._flash("Guardado"); this._loadMachine();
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
      d.types = (Array.isArray(j.types) ? j.types : []).filter((x) => x && x.id && x.name).map((x) => ({ id: String(x.id), name: String(x.name), icon: ICONS[x.icon] ? x.icon : "grid" }));
      const okTypes = new Set([...CAT_ORDER, ...d.types.map((x) => x.id)]);
      d.cats = Object.fromEntries(Object.entries(j.cats || {}).filter(([k, v]) => (ex(k) || k.startsWith("group:")) && okTypes.has(v)));
      d.groups = (Array.isArray(j.groups) ? j.groups : [])
        .map((g) => ({ id: String(g.id || "g" + Math.random().toString(36).slice(2, 7)), name: String(g.name || "Grupo"), room: String(g.room || ""), members: (g.members || []).filter(ex) }))
        .filter((g) => g.members.length);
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
        this._view = t.dataset.v; this._room = null; if (this._view !== "instalador") this._draft = null;
        if (!this._wide()) this._navOpen = false;
        this._render(); break;
      case "room": this._room = t.dataset.r || null; this._view = "inicio"; if (!this._wide()) this._navOpen = false; this._render(); break;
      case "side": this._navOpen = !this._navOpen; this._render(); break;
      case "menu": this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })); break;
      case "toggle": this._svc(id.split(".")[0], "toggle", { entity_id: id }); break;
      case "press": if (confirm(`¿Pulsar «${h.states[id].attributes.friendly_name || id}»?`)) this._svc(id.split(".")[0], "press", { entity_id: id }); break;
      case "numstep": {
        const a = h.states[id].attributes, cur = parseFloat(h.states[id].state); if (!Number.isFinite(cur)) break;
        const step = Number(a.step) > 0 ? Number(a.step) : 1, dec = Math.min(3, (String(step).split(".")[1] || "").length);
        let next = Number((cur + step * +t.dataset.d).toFixed(dec));
        if (Number.isFinite(+a.min)) next = Math.max(+a.min, next);
        if (Number.isFinite(+a.max)) next = Math.min(+a.max, next);
        if (next === cur) { this._flash(next === +a.max ? `Máximo: ${next}` : `Mínimo: ${next}`); break; }
        this._svc(id.split(".")[0], "set_value", { entity_id: id, value: next }); break;
      }
      case "run": this._svc(id.split(".")[0], "turn_on", { entity_id: id }); break;
      case "mp": this._svc("media_player", "media_play_pause", { entity_id: id }); break;
      case "cover": this._svc("cover", t.dataset.s, { entity_id: id }); break;
      case "lock":
        if (t.dataset.lk === "0" && !confirm(`¿Abrir «${h.states[id].attributes.friendly_name || id}»?`)) break;
        this._svc("lock", t.dataset.lk === "0" ? "unlock" : "lock", { entity_id: id }); break;
      case "all": this._svc(t.dataset.d, t.dataset.s, { entity_id: t.dataset.ids.split(",") }); break;
      case "hvac": {
        const g = id.startsWith("group:") ? this._cfg.groups.find((x) => "group:" + x.id === id) : null;
        const targets = g ? this._liveMembers(g).filter((m) => (h.states[m].attributes.hvac_modes || []).includes(t.dataset.m)) : [id];
        if (targets.length) this._svc("climate", "set_hvac_mode", { entity_id: targets, hvac_mode: t.dataset.m });
        break;
      }
      case "temp": if (id.startsWith("therm:")) { this._thermStep(id, +t.dataset.d); break; }
      // eslint-disable-next-line no-fallthrough
      case "temp_": {
        const g = id.startsWith("group:") ? this._cfg.groups.find((x) => "group:" + x.id === id) : null;
        const ge = g && this._groupEntity(g);
        const a = ge ? ge.st.attributes : h.states[id].attributes;
        const targets = g ? this._liveMembers(g) : [id];
        if (!targets.length || a.temperature == null) break;
        // Un paso de 0,1° (el de serie del termostato genérico) obligaría a pulsar decenas de veces: nunca menos de 0,5°.
        const fahrenheit = h.config?.unit_system?.temperature === "°F";
        const step = Math.max(fahrenheit ? 1 : 0.5, Number(a.target_temp_step) || 0);
        let next = Math.round((a.temperature + step * +t.dataset.d) * 10) / 10;
        if (Number.isFinite(a.min_temp)) next = Math.max(a.min_temp, next);
        if (Number.isFinite(a.max_temp)) next = Math.min(a.max_temp, next);
        if (next === a.temperature) { this._flash(next === a.max_temp ? `Máximo del termostato: ${next}°` : `Mínimo del termostato: ${next}°`); break; }
        this._svc(g ? "climate" : id.split(".")[0], "set_temperature", { entity_id: targets, temperature: next }); break;
      }
      case "save": this._save(); break;
      case "discard": this._draft = null; this._dirty = false; this._render(); break;
      case "bulk": {
        const ids = this._filtered(this._allWith(this._draft)).map((e) => e.id);
        if (ids.length > 20 && !confirm(`¿${t.dataset.v === "1" ? "Mostrar" : "Ocultar"} ${ids.length} dispositivos?`)) break;
        this._setVisibleMany(ids, t.dataset.v === "1"); this._dirty = true; this._render(); break;
      }
      case "itab": this._itab = t.dataset.v; this._render(); { const m = this.shadowRoot.querySelector(".main"); if (m) m.scrollTop = 0; } break;
      case "hist": this._openHist(id); break;
      case "hclose": this._closeHist(); break;
      case "hbg": if (e.target === t) this._closeHist(); break;
      case "mggen": { const v = this.shadowRoot.querySelector('[data-act="mgdev"]').value; if (!v) { this._flash("Elige primero un dispositivo"); break; } this._mpGenerate(v); break; }
      case "mgedit": { const v = this._mpDraftViews(this._draft).find((x) => x.id === t.dataset.id); if (v && v.panel) { this._mg = { panel: JSON.parse(JSON.stringify(v.panel)), skipped: 0, name: v.panel.nav, from: "saved", editId: v.id }; this._render(); } break; }
      case "mvdetect": this._mpDetect(); break;
      case "report": this._commissionReport(); break;
      case "roomignore": this._roomIgnore = true; this._render(); break;
      case "roomone": { this._draft.rooms[t.dataset.id] = t.dataset.r; this._markDirty(); this._render(); break; }
      case "roomaccept": { const d = this._draft, prop = this._roomProposals(d); for (const x of prop) d.rooms[x.e.id] = x.room; this._markDirty(); this._render(); this._flash(`${prop.length} dispositivos asignados: pulsa Guardar cambios`); break; }
      case "altest": this._alTest(); break;
      case "htdetect": this._htDetectRoles(); break;
      case "mvdel": { const d = this._draft, vs = this._mpDraftViews(d); d.machines = vs.filter((x) => x.id !== t.dataset.id); this._markDirty(); this._render(); break; }
      case "mvadd": case "mvaddm": {
        const vs = this._mpDraftViews(this._draft); let profile = t.dataset.p, prefix = t.dataset.x;
        if (act === "mvaddm") { profile = this.shadowRoot.querySelector('[data-act="mvprof"]').value; prefix = this.shadowRoot.querySelector('[data-act="mvpre"]').value.trim().toLowerCase().replace(/[^a-z0-9_]/g, ""); if (!profile) { this._flash("Elige primero un equipo"); break; } }
        if (vs.length >= 6) { this._flash("Una casa admite hasta 6 vistas de máquina"); break; }
        vs.push({ id: this._mpNewId(vs), profile, ...(prefix ? { prefix } : {}) });
        this._mpDet = (this._mpDet || []).filter((x) => !(x.profile === profile && x.prefix === prefix));
        this._markDirty(); this._render(); this._flash("Vista añadida: pulsa Guardar cambios"); break;
      }
      case "mguse": this._mgSave(); break;
      case "mgexport": this._mgExport(); break;
      case "mgdiscard": this._mg = null; this._render(); break;
      case "mgsdel": { this._mg.panel.sections.splice(+t.dataset.s, 1); this._render(); break; }
      case "mgidel": { const sec = this._mg.panel.sections[+t.dataset.s]; sec.items.splice(+t.dataset.i, 1); if (!sec.items.length) this._mg.panel.sections.splice(+t.dataset.s, 1); this._render(); break; }
      case "mgimove": { const sec = this._mg.panel.sections[+t.dataset.s], i = +t.dataset.i, j = i + +t.dataset.d; if (j >= 0 && j < sec.items.length) { [sec.items[i], sec.items[j]] = [sec.items[j], sec.items[i]]; this._render(); } break; }
      case "mhist": this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: id }, bubbles: true, composed: true })); break;
      case "mchoice": this._svc("select", "select_option", { entity_id: id, option: t.dataset.o }); break;
      case "mtoggle": this._svc("switch", "toggle", { entity_id: id }); break;
      case "tsmodal": this._tsOpenModal(id); break;
      case "tsmode": this._tsMode(id, t.dataset.m); break;
      case "tsbg": if (e.target === t) this._tsClose(); break;
      case "tsclose": this._tsClose(); break;
      case "ouopen": this._ouOpen(id); break;
      case "thadj": { const z = this._th && this._th.cfg ? this._zoneOf(this._thermListOf(this._draft || this._cfg).find((x) => x.id === id) || {}, this._th.cfg.zones) : null; this._itab = "calefaccion"; this._htFocus = z ? z.name : null; this._render(); const S = this._htS; if (S) { S.sub = "zones"; this._htRefresh(true); } break; }
      case "oumode": if (t.dataset.v && t.dataset.v !== this._outputs().mode) this._ouGlobal({ mode: t.dataset.v }); break;
      case "oumstep": { const m = Math.min(2, Math.max(0.1, Math.round((this._outputs().margin + 0.1 * +t.dataset.d) * 10) / 10)); if (m !== this._outputs().margin) this._ouGlobal({ margin: m }); break; }
      case "ouclose": this._ouClose(); break;
      case "oubg": if (e.target === t) this._ouClose(); break;
      case "oupick": if (this._ou && !this._ou.switches.includes(id) && this._ou.switches.length < 8) { this._ou.switches.push(id); this._ouRefresh(); } break;
      case "ourm": if (this._ou) { this._ou.switches = this._ou.switches.filter((x) => x !== id); this._ouRefresh(); } break;
      case "ousave": this._ouSave(); break;
      case "ouclear": if (confirm(`¿Quitar los relés de «${this._ou.name}»? No se vuelve a mandar ninguno desde este termostato; los relés se quedan como estén.`)) this._ouSave(true); break;
      case "tssave": this._tsSave(); break;
      case "tsstep": { const T = this._ts; if (T) { const f = t.dataset.f, v = Math.round((T[f] + 0.5 * +t.dataset.d) * 10) / 10; T[f] = Math.min(35, Math.max(5, v)); this._tsRefresh(); } break; }
      case "tscopy": { const T = this._ts; if (T) { for (let d = 1; d < 5; d++) T.grid[d] = [...T.grid[0]]; this._tsRefresh(); } break; }
      case "tsweekend": { const T = this._ts; if (T) { T.grid[5] = Array(24).fill(false); T.grid[6] = Array(24).fill(false); this._tsRefresh(); } break; }
      case "hrange": this._hist.range = t.dataset.k; this._loadHist(); break;
      case "happly": this._hist.range = "custom"; this._loadHist(); break;
      case "zpermit": this._z2mPublish("bridge/request/permit_join", { time: +t.dataset.t }, "permit_join"); break;
      case "zedit": this._z2m.edit = t.dataset.ieee; this._z2mRefresh(true); { const i = this.shadowRoot.querySelector('[data-act="zname"]'); if (i) { i.focus(); i.select(); } } break;
      case "zcancel": this._z2m.edit = null; this._z2mRefresh(true); break;
      case "zrename": {
        const i = this.shadowRoot.querySelector('[data-act="zname"]'), to = i && i.value.trim();
        if (!to) { this._flash("Escribe el nuevo nombre"); break; }
        if (to !== t.dataset.n) this._z2mPublish("bridge/request/device/rename", { from: t.dataset.n, to, homeassistant_rename: false }, "device/rename");
        this._z2m.edit = null; this._z2mRefresh(true); break;
      }
      case "zremove":
        if (confirm(`¿Quitar «${t.dataset.n}» de la red Zigbee?\n\nSe desemparejará y desaparecerá de Home Assistant. Para volver a usarlo habrá que emparejarlo de nuevo.`))
          this._z2mPublish("bridge/request/device/remove", { id: t.dataset.n, force: false }, "device/remove");
        break;
      case "zframe": this._z2mFrame(); break;
      case "svcinstall": this._svcInstall(Object.keys(this._svcState.sel).filter((k) => this._svcState.sel[k] && this._svcState.st.services[k] && !this._svcState.st.services[k].installed), this._svcState.port); break;
      case "svcapply": this._svcInstall(["zigbee2mqtt"], this._svcState.port); break;
      case "svcframe": this._svcFrame(); break;
      case "zwstart":
        if (confirm("Se instalará el complemento Z-Wave JS y se creará una red Z-Wave nueva, con claves de seguridad propias.\n\nSi tu adaptador ya tiene una red con dispositivos, cancela y restáurala desde Ajustes de Home Assistant.\n\n¿Continuar?")) this._zwSetup("start");
        break;
      case "zwabort": this._zwSetup("cancel"); break;
      case "zwchoose": {
        const u = this.shadowRoot.querySelector(".zw [data-zwusb]"), r = this.shadowRoot.querySelector(".zw [data-zwregion]");
        if (u && u.value) this._zwSetup("choose", { usb_path: u.value, rf_region: r ? r.value : undefined });
        break;
      }
      case "zwreload": this._zwReload(); break;
      case "zwadd": this._zwInclude(); break;
      case "zwexcl": this._zwExclude(t.dataset.n); break;
      case "zwcancel": this._zwCancel(); break;
      case "zwclose": this._zwClose(); break;
      case "zwgrant": this._zwGrant(); break;
      case "zwpin": this._zwPin(); break;
      case "zwrename": this._zwRename(); break;
      case "zwremfail": this._zwRemoveFailed(t.dataset.d, t.dataset.n); break;
      case "htsave": this._htSave("shadow"); break;
      case "htoff": this._htSave("off"); break;
      case "htreset": this._htReset(); break;
      case "htarm": this._htArm(); break;
      case "htdisarm": this._htDisarm(); break;
      case "htimport": { this._htImport(); break; }
      case "htmodboot": this._htModelBoot(); break;
      case "htaudit": this._htAudit(); break;
      case "htreload": { const S = this._htS; if (S) { S.cfg = null; S.dirty = false; S.err = null; this._htLoad(S); } break; }
      case "htsub": { const S = this._htS; if (S) { S.sub = t.dataset.v; this._htRefresh(true); } break; }
      case "htunset": { const S = this._htS; if (S) { delete S.cfg[t.dataset.s][t.dataset.k]; S.dirty = true; this._htRefresh(true); } break; }
      case "htstepadd": { const S = this._htS; if (S) { const d = this._htDemand(S); d.push([(d.length ? d[d.length - 1][0] : 0) + 1, 50]); S.cfg.demand.steps = d; S.dirty = true; this._htRefresh(true); } break; }
      case "htstepdel": { const S = this._htS; if (S) { const d = this._htDemand(S); d.splice(parseInt(t.dataset.i, 10), 1); S.cfg.demand.steps = d; S.dirty = true; this._htRefresh(true); } break; }
      case "htstepreset": { const S = this._htS; if (S) { delete S.cfg.demand.steps; S.dirty = true; this._htRefresh(true); } break; }
      case "htfcpick": { const S = this._htS; if (S) { S.cfg.extras = S.cfg.extras || {}; S.cfg.extras.weather = id; S.dirty = true; this._htRefresh(true); } break; }
      case "htdetectz": { const S = this._htS; if (S) { S.detect = this._htDetectZones(); this._htRefresh(true); } break; }
      case "htdetcancel": { const S = this._htS; if (S) { S.detect = null; this._htRefresh(true); } break; }
      case "htdetadd": { const S = this._htS; if (S && S.detect) { const n = S.detect.filter((d) => d.on); n.forEach((d) => S.cfg.zones.push({ name: d.name, ...d.fields })); S.detect = null; if (n.length) S.dirty = true; this._htRefresh(true); } break; }
      case "htplanadd": case "htplandel": case "htplanpreset": { this._htPlanAct(act, t); break; }
      case "htaddzone": { const S = this._htS; if (S) { S.cfg.zones.push({ name: "Zona " + (S.cfg.zones.length + 1) }); S.dirty = true; this._htRefresh(true); } break; }
      case "htdelzone": { const S = this._htS; if (S) { S.cfg.zones.splice(parseInt(t.dataset.i, 10), 1); S.dirty = true; this._htRefresh(true); } break; }
      case "vtcreate": this._vtCreate(); break;
      case "mxon": this._mxSet(id, { equipment: t.dataset.eq, on: t.dataset.v === "1" }); break;
      case "mxmode": this._mxSet(id, { equipment: t.dataset.eq, mode: t.dataset.m }); break;
      case "mxspeed": this._mxSet(id, { equipment: t.dataset.eq, speed: t.dataset.s }); break;
      case "mxtemp": this._mxStep(id, t.dataset.m, +t.dataset.d); break;
      case "mxaddeq": { const M = this._mxState(); if (M.f.equip.length < 4) { M.f.equip.push(this._mxEq(t.dataset.k)); this._mxRefresh(); } break; }
      case "mxdeleq": { const M = this._mxState(); if (M.f.equip.length > 1) { M.f.equip.splice(+t.dataset.i, 1); this._mxRefresh(); } break; }
      case "mxcreate": this._mxSave(); break;
      case "mxcancel": { const M = this._mxState(); M.edit = null; M.f = this._mxNew(); this._mxRefresh(); break; }
      case "mxedit": this._mxEdit(t.dataset.vt); break;
      case "mxdel": this._vtDelete(t.dataset.vt).then(() => { this._topen = null; this._render(); }); break;
      case "vtdel": this._vtDelete(t.dataset.id).then(() => { this._topen = null; this._render(); }); break;
      case "bgdel": this._delBg(t.dataset.room); break;
      case "addroom": {
        const i = this.shadowRoot.querySelector('[data-act="newroom"]');
        this._addRoom(i && i.value).then(() => { const j = this.shadowRoot.querySelector('[data-act="newroom"]'); if (j) j.value = ""; });
        break;
      }
      case "typeadd": {
        const nm = this.shadowRoot.querySelector('[data-act="newtypename"]').value.trim();
        const ic = this.shadowRoot.querySelector('[data-act="newtypeicon"]').value || "grid";
        if (!nm) { this._flash("Escribe el nombre del tipo"); break; }
        if (this._catOrder(this._draft).some((k) => this._catDefs(this._draft)[k].label.toLowerCase() === nm.toLowerCase())) { this._flash(`Ya existe un tipo «${nm}»`); break; }
        this._draft.types.push({ id: "t_" + Date.now().toString(36), name: nm, icon: ic });
        this._dirty = true; this._render(); break;
      }
      case "tdel": {
        const ty = this._draft.types.find((x) => x.id === t.dataset.tid);
        if (ty && confirm(`¿Eliminar el tipo «${ty.name}»? Sus dispositivos volverán a clasificarse automáticamente.`)) {
          this._draft.types = this._draft.types.filter((x) => x.id !== ty.id);
          for (const k of Object.keys(this._draft.cats)) if (this._draft.cats[k] === ty.id) delete this._draft.cats[k];
          this._dirty = true; this._render();
        }
        break;
      }
      case "tsub": this._tsub = t.dataset.v; this._tadd = ""; this._render(); break;
      case "tadd": this._tadd = t.dataset.v || ""; this._render(); break;
      case "tequip": this._tequip = t.dataset.v; this._render(); break;
      case "tlopen": this._topen = this._topen === id ? null : id; this._render(); break;
      case "tdetect": this._tDet = this._thermDetect(this._draft); this._render(); break;
      case "tdetcancel": this._tDet = null; this._render(); break;
      case "tdetadd": {
        const d = this._draft; d.therms ||= [];
        (this._tDet || []).filter((x) => x.on).forEach((x, i) => d.therms.push({ id: "t" + Date.now().toString(36) + i, name: x.name, temp: x.temp, setpoint: x.setpoint }));
        this._tDet = null; this._dirty = true; this._render(); break;
      }
      case "thdel": {
        const d = this._draft, th = (d.therms || []).find((x) => x.id === t.dataset.tid);
        if (th && confirm(`¿Quitar el termostato «${th.name}»? Se quita al pulsar «Guardar cambios». Si pedía calor a la máquina, su zona sigue en Calefacción hasta que la quites allí.`)) {
          d.therms = d.therms.filter((x) => x.id !== th.id); this._topen = null; this._dirty = true; this._render();
        }
        break;
      }
      case "gnew":
        (this._draft.groups ||= []).push({ id: "g" + Date.now().toString(36), name: "Nuevo grupo", members: [], room: "" });
        this._dirty = true; this._render(); break;
      case "gdel": {
        const g = this._draft.groups.find((x) => x.id === t.dataset.gid);
        if (g && confirm(`¿Eliminar el grupo «${g.name}»? Sus termostatos volverán a mostrarse sueltos.`)) {
          this._draft.groups = this._draft.groups.filter((x) => x.id !== g.id); this._topen = null; this._dirty = true; this._render();
        }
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
      case "zq": this._z2m.filter = t.value; clearTimeout(this._qt); this._qt = setTimeout(() => { this._z2mRefresh(true); }, 200); break;
      case "q": this._q = t.value; clearTimeout(this._qt); this._qt = setTimeout(() => { this._render(); const i = this.shadowRoot.querySelector('[data-act="q"]'); if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length); } }, 250); break;
      case "nm": if (t.value.trim()) d.names[t.dataset.id] = t.value.trim(); else delete d.names[t.dataset.id]; this._markDirty(); break;
      case "title": d.title = t.value; this._markDirty(); break;
      case "mxq": this._mxState().f.q = t.value; clearTimeout(this._mxT); this._mxT = setTimeout(() => this._mxRefresh(), 180); break;
      case "vtname": this._vtState().f.name = t.value; break;
      case "ouq": if (this._ou) { this._ou.q = t.value; const r = this.shadowRoot.querySelector(".ouresults"); if (r) r.innerHTML = this._ouResultsHtml(); } break;
      case "vtqh": this._vtState().f.qh = t.value; clearTimeout(this._vtT); this._vtT = setTimeout(() => this._vtRefresh(), 180); break;
      case "vtq": this._vtState().f.q = t.value; clearTimeout(this._vtT); this._vtT = setTimeout(() => this._vtRefresh(), 180); break;
      case "tname": { const ty = d.types.find((x) => x.id === t.dataset.tid); if (ty) { ty.name = t.value; this._markDirty(); } break; }
      case "gname": { const g = d.groups.find((x) => x.id === t.dataset.gid); if (g) { g.name = t.value; this._markDirty(); } break; }
    }
  }
  _onChange(e) {
    const t = e.target, act = t.dataset.act, id = t.dataset.id;
    if (act === "bri") { this._busy = false; this._svc("light", "turn_on", { entity_id: id, brightness_pct: +t.value }); }
    else if (act === "mnum") { const v = parseFloat(t.value); if (Number.isFinite(v)) { this._busy = false; this._svc("number", "set_value", { entity_id: id, value: v }); } }
    else if (act === "ouon") { if (this._ou) this._ou.on = t.checked; }
    else if (act === "oudew") { if (this._ou) { this._ou.dew = t.checked; this._ouRefresh(); } }
    else if (act === "ouhum") { if (this._ou) this._ou.humidity = t.value.trim(); }
    else if (act === "ouprop") { if (this._ou) { this._ou.prop.on = t.checked; this._ouRefresh(); } }
    else if (act === "oupper") { if (this._ou) this._ou.prop.period_min = parseFloat(t.value) || 15; }
    else if (act === "oupband") { if (this._ou) this._ou.prop.band = parseFloat(t.value) || 1; }
    else if (act === "oudewon") this._ouGlobal({ dew: { ...this._outputs().dew, enabled: t.checked } });
    else if (act === "oudewm") { const v = parseFloat(t.value); if (Number.isFinite(v)) this._ouGlobal({ dew: { ...this._outputs().dew, margin: v } }); else this._render(); }
    else if (act === "oudewmin") { const v = parseFloat(t.value); if (Number.isFinite(v)) this._ouGlobal({ dew: { ...this._outputs().dew, min_surface: v } }); else this._render(); }
    else if (act === "oudewsensor") this._ouGlobal({ dew: { ...this._outputs().dew, surface_sensor: t.value.trim() || null } });
    else if (act === "ourespect") { if (this._ou) this._ou.respect = t.checked; }
    else if (act === "oumargin") { const v = parseFloat(t.value); if (Number.isFinite(v)) this._ouGlobal({ margin: v }); else this._render(); }
    else if (act === "mgfile") this._mgImport(t);
    else if (act === "mgnav") { this._mg.panel.nav = t.value.trim().slice(0, 40) || "Equipo"; this._mg.panel.title = this._mg.panel.nav; }
    else if (act === "mgstitle") { this._mg.panel.sections[+t.dataset.s].title = t.value.trim().slice(0, 40) || "Sección"; }
    else if (act === "mgscols") { this._mg.panel.sections[+t.dataset.s].cols = +t.value; }
    else if (act === "mgilabel") { this._mg.panel.sections[+t.dataset.s].items[+t.dataset.i].label = t.value.trim().slice(0, 60) || "Sin nombre"; }
    else if (act === "mgitone") { const it = this._mg.panel.sections[+t.dataset.s].items[+t.dataset.i]; it.tone = t.value; if (it.ranges) it.ranges[0].tone = t.value; }
    else if (act === "mgirfrom" || act === "mgirtone") {
      const it = this._mg.panel.sections[+t.dataset.s].items[+t.dataset.i], row = t.closest(".mgit");
      const from = row.querySelector('[data-act="mgirfrom"]').value, tone = row.querySelector('[data-act="mgirtone"]').value;
      if (from === "" || !Number.isFinite(+from)) delete it.ranges; else it.ranges = [{ to: +from, tone: it.tone || "neutral" }, { tone }];
    }
    else if (act === "alon") { (this._draft.alerts ||= {}).on = t.checked; this._markDirty(); }
    else if (act === "alnotify") { const A = (this._draft.alerts ||= {}), cur = new Set(A.notify || []); if (t.checked) cur.add(t.dataset.s); else cur.delete(t.dataset.s); A.notify = [...cur].slice(0, 5); this._markDirty(); this._render(); }
    else if (act === "alkind") { const A = (this._draft.alerts ||= {}); A.kinds = { ...ALERT_DEFAULTS.kinds, ...(A.kinds || {}), [t.dataset.k]: t.checked }; this._markDirty(); }
    else if (act === "alnum") { const A = (this._draft.alerts ||= {}), [lo, hi] = ALERT_LIMITS[t.dataset.k], v = Math.round(+t.value); A[t.dataset.k] = Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : ALERT_DEFAULTS[t.dataset.k]; t.value = A[t.dataset.k]; this._markDirty(); }
    else if (act === "mvname") { const v = this._mpDraftViews(this._draft).find((x) => x.id === t.dataset.id); if (v) { const n = t.value.trim().slice(0, 40); if (n) v.name = n; else delete v.name; this._markDirty(); } }
    else if (act === "mvprefix") { const v = this._mpDraftViews(this._draft).find((x) => x.id === t.dataset.id); if (v) { const x = t.value.trim().toLowerCase().replace(/[^a-z0-9_]/g, ""); if (x) v.prefix = x; else delete v.prefix; this._markDirty(); } }
    else if (act === "selopt") { this._busy = false; this._svc(id.split(".")[0], "select_option", { entity_id: id, option: t.value }); }
    else if (act === "pos") { this._busy = false; this._svc("cover", "set_cover_position", { entity_id: id, position: +t.value }); }
    else if (act === "bgfile") this._uploadBg(t);
    else if (act === "zroom") this._z2mRoom(t.dataset.dev, t.value);
    else if (act === "mxset") this._mxSetPath(t);
    else if (act === "mxfantype") { const F = this._mxState().f.equip[+t.dataset.i].fan; Object.assign(F, { type: t.value, entity: "", relays: {}, map: {}, preset: false }); this._mxRefresh(); }
    else if (act === "mxmodeck") {
      const q = this._mxState().f.equip[+t.dataset.i], next = t.checked ? [...new Set([...q.modes, t.dataset.m])] : q.modes.filter((x) => x !== t.dataset.m);
      if (!next.length) { this._flash("Tiene que haber al menos un modo"); this._mxRefresh(); return; }
      q.modes = ["heat", "cool", "fan_only"].filter((m) => next.includes(m)); this._mxRefresh();
    } else if (act === "mxsensor") { const f = this._mxState().f; f.sensors = t.checked ? [...new Set([...f.sensors, t.dataset.id])].slice(0, 6) : f.sensors.filter((x) => x !== t.dataset.id); this._mxRefresh(); }
    else if (act === "vtheater") { this._vtState().f.heater = t.value; this._vtRefresh(); }
    else if (act === "vtsensor") { const f = this._vtState().f; f.sensors = t.checked ? [...new Set([...f.sensors, id])].slice(0, 6) : f.sensors.filter((x) => x !== id); this._vtRefresh(); }
    else if (act === "vtkind") { this._vtKind(t.value); this._vtRefresh(); }
    else if (act === "vtcooler") { this._vtState().f.cooler = t.value; this._vtRefresh(); }
    else if (act === "vtfan") { this._vtState().f.fan = t.value; this._vtRefresh(); }
    else if (act === "vtmode") {
      const f = this._vtState().f, next = t.checked ? [...new Set([...f.modes, id])] : f.modes.filter((x) => x !== id);
      if (!next.length) { this._flash("Tiene que haber al menos un modo"); this._vtRefresh(); return; }
      f.modes = Object.keys(VT_MODES).filter((m) => next.includes(m));
      if (!f.modes.includes("fan_only")) f.fan = "";
      if (!f.modes.includes("cool")) f.cooler = "";
      this._vtRefresh();
    }
    else if (act === "vttheat") this._vtState().f.theat = parseFloat(t.value);
    else if (act === "vttcool") this._vtState().f.tcool = parseFloat(t.value);
    else if (act === "htjump") { const S = this._htS; if (S) S.jump = parseFloat(t.value); }
    else if (act === "vtmin") this._vtState().f.min = parseFloat(t.value);
    else if (act === "vtdewon") { this._vtState().f.dewOn = t.checked; this._vtRefresh(); }
    else if (act === "vthum") this._vtState().f.humidity = t.value.trim();
    else if (act === "vtdewmargin") this._vtState().f.dewMargin = parseFloat(t.value);
    else if (act === "vtdewmin") this._vtState().f.dewMin = parseFloat(t.value);
    else if (act === "vtdewsensor") this._vtState().f.dewSensor = t.value.trim();
    else if (act === "vtmax") this._vtState().f.max = parseFloat(t.value);
    else if (act === "vtcold") this._vtState().f.cold = Math.min(5, Math.max(0, parseFloat(t.value) || 0));
    else if (act === "vthot") this._vtState().f.hot = Math.min(5, Math.max(0, parseFloat(t.value) || 0));
    else if (act === "vtcycle") this._vtState().f.cycle = parseInt(t.value, 10) || 0;
    else if (act === "vtroom") this._vtState().f.room = t.value;
    else if (act === "svcsel" && this._svcState) { this._svcState.sel[t.dataset.k] = t.checked; this._svcRefresh(true); }
    else if (act === "svcport" && this._svcState) this._svcState.port = t.value;
    else if (act === "zwstrat" && this._zwState) this._zwState.strat = parseInt(t.value, 10) || 0;
    else if (act === "htdetpick" && this._htS && this._htS.detect) { const d = this._htS.detect[parseInt(t.dataset.i, 10)]; if (d) d.on = !!t.checked; }
    else if (act === "htprofile" && this._htS) { const S = this._htS; S.cfg.profile = t.value; S.cfg.roles = {}; S.dirty = true; this._htRefresh(true); }
    else if (act === "htrole" && this._htS) this._htSet("roles", t.dataset.k, t.value);
    else if (act === "htextra" && this._htS) { this._htSet("extras", t.dataset.k, t.value); if (t.dataset.k === "weather" && !t.value.trim()) { Object.assign(this._htS.cfg.forecast, { use: false, preheat: false, solar: false }); this._htRefresh(true); } }
    else if (act === "htfcpre" && this._htS) { const f = this._htS.cfg.forecast; f.preheat = !!t.checked; if (!f.preheat) f.solar = false; this._htS.dirty = true; this._htRefresh(true); }
    else if (act === "htfcsol" && this._htS) { this._htS.cfg.forecast.solar = !!t.checked; this._htS.dirty = true; this._htDirtyHint(); }
    else if ((act === "htzor" || act === "htzgl") && this._htS) {
      const z = this._htS.cfg.zones[parseInt(t.dataset.i, 10)];
      if (z) { if (act === "htzor") z.orientation = t.value; else z.glazing = t.value; this._htS.dirty = true; this._htDirtyHint(); }
    }
    else if (act === "htmodset" && this._htS) { const m = this._htS.cfg.model; m[t.dataset.k] = !!t.checked; if (!m.learn) { m.use = false; m.preheat = false; } this._htS.dirty = true; this._htRefresh(true); }
    else if (act === "htzem" && this._htS) { const z = this._htS.cfg.zones[parseInt(t.dataset.i, 10)]; if (z) { if (t.value === "auto") delete z.emitter; else z.emitter = t.value; this._htS.dirty = true; this._htDirtyHint(); } }
    else if (act === "htzmodel" && this._htS) { const z = this._htS.cfg.zones[parseInt(t.dataset.i, 10)]; if (z) { z.use_model = !!t.checked; this._htS.dirty = true; this._htDirtyHint(); } }
    else if (act === "htfcuse" && this._htS) { this._htS.cfg.forecast.use = !!t.checked; this._htS.dirty = true; this._htDirtyHint(); }
    else if (act === "htfcw" && this._htS) { const v = parseFloat(t.value); this._htS.cfg.forecast.weight = Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : 0.5; this._htS.dirty = true; this._htDirtyHint(); }
    else if (act === "htzone" && this._htS) {
      const z = this._htS.cfg.zones[parseInt(t.dataset.i, 10)];
      if (z) {
        const k = t.dataset.k, v = t.value.trim();
        if (k.endsWith("_value")) { const n = parseFloat(v); if (v !== "" && Number.isFinite(n)) z[k] = n; else delete z[k]; }
        else if (v) z[k] = v; else if (k !== "name") delete z[k];
        this._htS.dirty = true; this._htDirtyHint();
      }
    }
    else if (act === "htnum" && this._htS) {
      const S = this._htS, sc = t.dataset.s, k = t.dataset.k, v = t.value.trim(), n = parseFloat(v);
      if (v === "" || !Number.isFinite(n)) delete S.cfg[sc][k]; else S.cfg[sc][k] = n;
      S.dirty = true; this._htRefresh(true);
    }
    else if (act === "htstep" && this._htS) {
      const S = this._htS, d = this._htDemand(S), i = parseInt(t.dataset.i, 10), j = parseInt(t.dataset.j, 10), n = parseFloat(t.value);
      if (d[i] && Number.isFinite(n)) { d[i][j] = n; S.cfg.demand.steps = d; S.dirty = true; this._htDirtyHint(); }
    }
    else if (act === "htsetting" && this._htS) { const S = this._htS; S.cfg.settings = S.cfg.settings || {}; S.cfg.settings[t.dataset.k] = !!t.checked; S.dirty = true; this._htDirtyHint(); }
    else if ((act === "htplanday" || act === "htplantime") && this._htS) this._htPlanAct(act, t);
    else if (act === "htseason" && this._htS) { this._htS.cfg.season = t.value; this._htS.dirty = true; this._htDirtyHint(); }
    else if (act === "htcurve" && this._htS) { const c = this._htS.cfg.curve; if (t.value === "") delete c.enabled; else c.enabled = t.value === "1"; this._htS.dirty = true; this._htDirtyHint(); }
    else if (act === "hfrom" && this._hist) this._hist.from = t.value;
    else if (act === "hto" && this._hist) this._hist.to = t.value;
    else if (act === "ticon") { const ty = this._draft.types.find((x) => x.id === t.dataset.tid); if (ty) { ty.icon = t.value; this._markDirty(); } }
    else if (act === "tf") { this._tf = t.value; this._render(); }
    else if (act === "ct") { if (t.value) this._draft.cats[id] = t.value; else delete this._draft.cats[id]; this._markDirty(); }
    else if (act === "gtype") { const k = "group:" + t.dataset.gid; if (t.value) this._draft.cats[k] = t.value; else delete this._draft.cats[k]; this._markDirty(); }
    else if (act === "bulktype") {
      if (!t.value) return;
      const ids = this._filtered(this._allWith(this._draft)).map((x) => x.id);
      const dest = t.value === "__auto" ? "automático" : `«${t.selectedOptions[0].textContent.trim()}»`;
      if (!ids.length || (ids.length > 1 && !confirm(`¿Clasificar ${ids.length} dispositivos como ${dest}?`))) { t.value = ""; return; }
      for (const i of ids) { if (t.value === "__auto") delete this._draft.cats[i]; else this._draft.cats[i] = t.value; }
      this._dirty = true; this._render();
    }
    else if (act === "tdetpick" && this._tDet) { const x = this._tDet[parseInt(t.dataset.i, 10)]; if (x) x.on = !!t.checked; }
    else if (act === "tname") { const x = (this._draft.therms || []).find((y) => y.id === t.dataset.tid); if (x) { x.name = t.value; this._markDirty(); } }
    else if (act === "troom") { const x = (this._draft.therms || []).find((y) => y.id === t.dataset.tid); if (x) { if (t.value) x.room = t.value; else delete x.room; this._dirty = true; this._render(); } }
    else if (act === "groom") { const g = this._draft.groups.find((x) => x.id === t.dataset.gid); if (g) { g.room = t.value; this._dirty = true; this._render(); } }
    else if (act === "gmem") {
      const gs = this._draft.groups, g = gs.find((x) => x.id === t.dataset.gid);
      if (!g) return;
      // Un termostato solo puede estar en un grupo: al marcarlo aquí se saca de los demás.
      if (t.checked) { gs.forEach((x) => { x.members = x.members.filter((m) => m !== id); }); g.members.push(id); }
      else g.members = g.members.filter((m) => m !== id);
      this._dirty = true; this._render();
    }
    else if (act === "bulkroom") {
      if (!t.value) return;
      const ids = this._filtered(this._allWith(this._draft)).map((x) => x.id);
      const label = t.value === "__none" ? "quitar la estancia de" : `mover a «${t.selectedOptions[0].textContent}»`;
      if (!ids.length || (ids.length > 1 && !confirm(`¿${label[0].toUpperCase() + label.slice(1)} ${ids.length} dispositivos?`))) { t.value = ""; return; }
      for (const i of ids) { if (t.value === "__none") delete this._draft.rooms[i]; else this._draft.rooms[i] = t.value; }
      this._dirty = true; this._render();
    }
    else if (act === "vis") { this._setVisible(id, t.checked); this._markDirty(); }
    else if (act === "thzone") this._thToggle(id);
    else if (act === "rm") { if (t.value) this._draft.rooms[id] = t.value; else delete this._draft.rooms[id]; this._markDirty(); }
    else if (act === "en") { this._draft.energy[t.dataset.k] = t.value || null; this._markDirty(); }
  }
}

if (!customElements.get("casa-panel")) customElements.define("casa-panel", CasaPanel);
