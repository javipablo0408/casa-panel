"""Calefacción en modo sombra: el cerebro calcula con las entidades reales y se compara con lo que ya hace la instalación.

**No escribe nada.** Este módulo no llama a ningún servicio de Home Assistant: solo lee estados, calcula con `brain.py`
y guarda la comparación («el cerebro haría X / tu sistema hace Y»). Sirve para confirmar, con datos de la propia casa
durante días, que el cerebro decide lo mismo que la automatización actual antes de dejarle mandar.
"""
from __future__ import annotations

import datetime as dt
import logging
import re
import time
from collections import deque
from typing import Any, Callable

from . import brain, profile

_LOGGER = logging.getLogger(__name__)

STORE_KEY = "casa_panel.heating"
EVAL_EVERY_S = 30
RECENT_MAX = 30
MAX_ZONES = 12
ENTITY_RE = profile.ENTITY_RE
BAD = ("unavailable", "unknown", "", None)

# campo de zona → (dominios admitidos, obligatorio)
ZONE_FIELDS: dict[str, tuple[tuple[str, ...], bool]] = {
    "temp": (("sensor", "number", "input_number"), True),
    "setpoint": (("number", "input_number", "sensor"), True),
    "overshoot": (("input_number", "number", "sensor"), False),
    "lag": (("input_number", "number", "sensor"), False),
    "occupied": (("binary_sensor", "input_boolean", "switch"), False),
    "schedule": (("schedule",), False),
    "ramp_up": (("input_number", "number", "sensor"), False),
    "slope": (("input_number", "number"), False),
    "offset": (("input_number", "number"), False),
    "cycle": (("input_boolean", "binary_sensor"), False),
}
# entidades de la instalación que no son de la máquina ni de una zona
EXTRAS: dict[str, tuple[str, ...]] = {
    "winter": ("input_boolean", "binary_sensor", "switch"),
    "learning": ("input_boolean", "binary_sensor", "switch"),
    "occupancy_learning": ("input_boolean", "binary_sensor", "switch"),
    "restart_block": ("input_boolean", "binary_sensor", "switch"),
    "machine_schedule": ("schedule",),
    "outdoor_forecast": ("sensor", "input_number", "number"),
    "curve_enabled": ("input_boolean", "binary_sensor", "switch"),
    "curve_value": ("sensor", "input_number", "number"),
    "applied_ts": ("input_number", "sensor", "number"),
    "curve_gain": ("input_number", "number"),
    "curve_boost": ("input_number", "number"),
    "curve_min_winter": ("input_number", "number"),
    "curve_max_winter": ("input_number", "number"),
    "curve_min_summer": ("input_number", "number"),
    "curve_max_summer": ("input_number", "number"),
}
CURVE_SITE_KEYS = ("curve_gain", "curve_boost", "curve_min_winter", "curve_max_winter", "curve_min_summer", "curve_max_summer")
DEFAULT_CONFIG: dict[str, Any] = {"mode": "off", "profile": "", "roles": {}, "extras": {}, "zones": []}


class ConfigError(ValueError):
    """Configuración de calefacción no válida; el mensaje va al instalador."""


def _entity(value: Any, where: str, domains: tuple[str, ...]) -> str:
    if not isinstance(value, str) or not ENTITY_RE.match(value):
        raise ConfigError(f"{where}: «{value}» no es un entity_id")
    if value.split(".")[0] not in domains:
        raise ConfigError(f"{where}: «{value}» debe ser de tipo {' o '.join(domains)}")
    return value


def validate_config(cfg: Any, directory=profile.PROFILES_DIR) -> dict[str, Any]:
    """Valida y normaliza la configuración. Lanza ConfigError con el motivo."""
    if not isinstance(cfg, dict):
        raise ConfigError("La configuración debe ser un objeto")
    mode = cfg.get("mode", "off")
    if mode not in ("off", "shadow"):
        raise ConfigError("mode: solo «off» o «shadow» (el modo activo aún no existe)")
    out: dict[str, Any] = {"mode": mode, "profile": cfg.get("profile", ""), "roles": {}, "extras": {}, "zones": []}
    if mode == "off":
        if not cfg.get("profile"):
            return out
        try:  # apagar conserva la configuración si está completa, para poder volver a encender sin rehacerla
            kept = validate_config({**cfg, "mode": "shadow"}, directory)
        except ConfigError:
            return {**out, "profile": ""}
        kept["mode"] = "off"
        return kept
    try:
        prof = profile.load(str(cfg.get("profile", "")), directory)
    except profile.ProfileError as err:
        raise ConfigError(f"profile: {err}") from err
    problems = profile.check_mapping(prof, {"roles": cfg.get("roles", {})})
    if problems:
        raise ConfigError("Máquina: " + "; ".join(problems))
    out["roles"] = dict(cfg["roles"])
    extras = cfg.get("extras", {})
    if not isinstance(extras, dict):
        raise ConfigError("extras: debe ser un objeto")
    for key, eid in extras.items():
        if key not in EXTRAS:
            raise ConfigError(f"extras.{key}: campo desconocido")
        out["extras"][key] = _entity(eid, f"extras.{key}", EXTRAS[key])
    zones = cfg.get("zones", [])
    if not isinstance(zones, list) or len(zones) > MAX_ZONES:
        raise ConfigError(f"zones: lista de hasta {MAX_ZONES} zonas")
    seen: set[str] = set()
    for i, z in enumerate(zones):
        if not isinstance(z, dict):
            raise ConfigError(f"zones[{i}]: debe ser un objeto")
        name = z.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > 40:
            raise ConfigError(f"zones[{i}].name: obligatorio (hasta 40 caracteres)")
        if name in seen:
            raise ConfigError(f"zones[{i}].name: «{name}» está repetida")
        seen.add(name)
        zone: dict[str, Any] = {"name": name.strip()}
        for field, (domains, required) in ZONE_FIELDS.items():
            if z.get(field):
                zone[field] = _entity(z[field], f"zones[{i}].{field}", domains)
            elif required:
                raise ConfigError(f"zones[{i}].{field}: obligatorio")
        unknown = set(z) - set(ZONE_FIELDS) - {"name"}
        if unknown:
            raise ConfigError(f"zones[{i}]: campos desconocidos: {', '.join(sorted(unknown))}")
        out["zones"].append(zone)
    if mode == "shadow" and not out["zones"]:
        raise ConfigError("zones: añade al menos una zona")
    used = [e for e in out["roles"].values()] + list(out["extras"].values()) + [v for z in out["zones"] for k, v in z.items() if k != "name"]
    # Una misma entidad puede servir a varias zonas, pero no puede ser a la vez de la máquina y de otra cosa.
    if len(set(out["roles"].values())) != len(out["roles"].values()):
        raise ConfigError("Una misma entidad no puede ocupar dos roles de la máquina")
    del used
    return out


# ----------------------------------------------------------------------------- lectura y cálculo (puro)

def _ts(value: Any) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        return dt.datetime.fromisoformat(value).timestamp()
    except ValueError:
        return None


def evaluate(cfg: dict[str, Any], get: Callable[[str], tuple[str | None, dict]], now_ts: float, params: brain.Params) -> dict[str, Any]:
    """Un ciclo: lee con `get(entity_id) -> (estado, atributos)`, calcula y devuelve el resultado.

    `valid` es falso si falta alguna lectura imprescindible: entonces el ciclo se enseña pero no cuenta para la comparación.
    """
    roles, extras = cfg["roles"], cfg["extras"]
    problems: list[str] = []

    def state(eid: str | None, label: str, *, need: bool = False) -> tuple[str | None, dict]:
        if not eid:
            return None, {}
        st, attrs = get(eid)
        if st in BAD:
            if need:
                problems.append(f"{label}: «{eid}» no está disponible")
            return None, attrs or {}
        return st, attrs or {}

    def num(eid, label, default, *, need=False):
        st, _ = state(eid, label, need=need)
        return brain.fnum(st, default)

    def on(eid) -> bool:
        st, _ = state(eid, "")
        return st == "on"

    winter_ent = extras.get("winter")
    winter = on(winter_ent) if winter_ent else True

    zones, zones_curve = [], []
    for z in cfg["zones"]:
        nm = z["name"]
        temp = num(z["temp"], f"{nm} · temperatura", brain.D_TEMP, need=True)
        sp = num(z["setpoint"], f"{nm} · consigna", brain.D_SETPOINT, need=True)
        nxt_state, nxt_attrs = state(z.get("schedule"), "")
        base = dict(
            name=nm, temp=temp, setpoint=sp, overshoot=num(z.get("overshoot"), "", 0), lag_min=num(z.get("lag"), "", 0),
            occupied=on(z.get("occupied")), learning_cycle=on(z.get("cycle")), ramp_up=num(z.get("ramp_up"), "", 0),
            slope=num(z.get("slope"), "", 0.6), offset=num(z.get("offset"), "", 0),
        )
        zones.append(brain.Zone(**base, mins_to_start=brain.minutes_to_next(nxt_state or "", _ts(nxt_attrs.get("next_event")), now_ts)))
        zones_curve.append(brain.Zone(**base))

    t_out_ent = roles.get("outdoor_temp")
    t_out = num(t_out_ent, "Temperatura exterior", brain.D_OUTDOOR, need=bool(t_out_ent))
    t_buf_ent = roles.get("buffer_temp")
    t_buf = None
    if t_buf_ent:
        t_buf = num(t_buf_ent, "Depósito", brain.D_BUFFER, need=True)
    forecast_ent = extras.get("outdoor_forecast")
    forecast = None
    if forecast_ent:
        st, _ = state(forecast_ent, "")
        forecast = brain.fnum(st, None) if st is not None else None

    machine_st, _ = state(roles.get("power"), "Marcha de la máquina", need=True)
    machine_on = machine_st == "on"
    sup_ent = roles.get("supply_setpoint")
    actual_supply = None
    if sup_ent:
        st, _ = state(sup_ent, "Consigna de impulsión")
        actual_supply = brain.fnum(st, None) if st is not None else None
    applied_ts = num(extras.get("applied_ts"), "", 0)

    sched_st, sched_attrs = state(extras.get("machine_schedule"), "")
    schedule_state = sched_st if extras.get("machine_schedule") else "on"
    mins_sched = brain.minutes_to_next(schedule_state or "", _ts(sched_attrs.get("next_event")), now_ts)

    # Curva de impulsión: la propia (si hay con qué calcularla) y la que publica la instalación, para compararlas.
    curve_flag = extras.get("curve_enabled")
    curve_on = on(curve_flag) if curve_flag else bool(sup_ent)
    yaml_curve = None
    if extras.get("curve_value"):
        st, _ = state(extras["curve_value"], "")
        yaml_curve = brain.fnum(st, None) if st is not None else None
    own_curve = None
    if curve_on and zones_curve and all(extras.get(k) for k in CURVE_SITE_KEYS):
        site = brain.CurveSite(
            gain=num(extras["curve_gain"], "", 1.0), boost=num(extras["curve_boost"], "", 2.0),
            min_winter=num(extras["curve_min_winter"], "", 28.0), max_winter=num(extras["curve_max_winter"], "", 45.0),
            min_summer=num(extras["curve_min_summer"], "", 12.0), max_summer=num(extras["curve_max_summer"], "", 18.0),
        )
        own_curve = brain.flow_temperature(zones_curve, winter, t_out, site, params)
    used_curve = (own_curve if own_curve is not None else yaml_curve) if curve_on else None

    plant = brain.Plant(
        winter=winter, machine_on=machine_on, block_active=on(extras.get("restart_block")), zone_call_on=on(roles.get("zone_call")),
        learning_on=on(extras.get("learning")), occupancy_learning_on=on(extras.get("occupancy_learning")),
        schedule_state=schedule_state or "off", mins_to_schedule=mins_sched, t_buffer=t_buf, t_outdoor=t_out, t_outdoor_3h=forecast,
        curve_value=used_curve, applied_supply=actual_supply if actual_supply is not None else brain.D_APPLIED, applied_ts=applied_ts, now_ts=now_ts,
    )
    d = brain.decide(zones, plant, params)
    return {
        "ts": now_ts, "valid": not problems, "problems": problems, "winter": winter,
        "zones": [{"name": r.name, "asks": r.asks, "urgent": r.urgent, "deficit": r.deficit, "in_use": r.in_use,
                   "temp": zn.temp, "setpoint": zn.setpoint} for r, zn in zip(d.zones, zones)],
        "would": {"machine_on": d.machine_on, "supply": d.final_imp, "write_supply": d.write_supply, "demand": d.demanda_activa,
                  "weight": d.demanda_peso, "demand_limit": d.demand_limit, "block_restart": d.block_restart, "pump": d.pump_and_zone_call_on},
        "actual": {"machine_on": machine_on, "supply": actual_supply},
        "curve": {"own": own_curve, "installation": yaml_curve},
    }


def compare(result: dict[str, Any]) -> dict[str, Any]:
    """Qué coincide entre lo que haría el cerebro y lo que hace la instalación en este ciclo."""
    w, a = result["would"], result["actual"]
    machine = w["machine_on"] == a["machine_on"]
    supply = None
    if a["machine_on"] and w["machine_on"] and a["supply"] is not None:
        supply = abs(w["supply"] - a["supply"])
    c = result["curve"]
    curve = None if c["own"] is None or c["installation"] is None else abs(c["own"] - c["installation"])
    return {"machine": machine, "supply_delta": supply, "curve_delta": curve}


class Stats:
    """Contadores de la comparación. Solo cuentan los ciclos con todas las lecturas disponibles."""

    def __init__(self, saved: dict | None = None) -> None:
        s = saved or {}
        self.cycles = int(s.get("cycles", 0))
        self.skipped = int(s.get("skipped", 0))
        self.machine_agree = int(s.get("machine_agree", 0))
        self.supply_cycles = int(s.get("supply_cycles", 0))
        self.supply_within_1 = int(s.get("supply_within_1", 0))
        self.curve_cycles = int(s.get("curve_cycles", 0))
        self.curve_exact = int(s.get("curve_exact", 0))
        self.since = s.get("since") or time.time()
        self.recent: deque = deque(s.get("recent", []), maxlen=RECENT_MAX)

    def add(self, result: dict[str, Any], cmp: dict[str, Any]) -> None:
        if not result["valid"]:
            self.skipped += 1
            return
        self.cycles += 1
        self.machine_agree += cmp["machine"]
        if cmp["supply_delta"] is not None:
            self.supply_cycles += 1
            self.supply_within_1 += cmp["supply_delta"] <= 1.0
        if cmp["curve_delta"] is not None:
            self.curve_cycles += 1
            self.curve_exact += cmp["curve_delta"] <= 0.01
        if not cmp["machine"] or (cmp["supply_delta"] is not None and cmp["supply_delta"] > 1.0):
            last = self.recent[-1] if self.recent else None
            sig = (result["would"]["machine_on"], result["actual"]["machine_on"], result["would"]["supply"], result["actual"]["supply"])
            if not last or tuple(last["sig"]) != sig:
                self.recent.append({"ts": result["ts"], "sig": list(sig), "would": result["would"], "actual": result["actual"],
                                    "zones": [{k: z[k] for k in ("name", "temp", "setpoint", "asks")} for z in result["zones"]]})

    def as_dict(self) -> dict[str, Any]:
        pct = lambda a, b: None if not b else round(100 * a / b, 1)  # noqa: E731
        return {"cycles": self.cycles, "skipped": self.skipped, "since": self.since,
                "machine_agree_pct": pct(self.machine_agree, self.cycles), "supply_cycles": self.supply_cycles,
                "supply_within_1_pct": pct(self.supply_within_1, self.supply_cycles), "curve_cycles": self.curve_cycles,
                "curve_exact_pct": pct(self.curve_exact, self.curve_cycles), "recent": list(self.recent)}

    def dump(self) -> dict[str, Any]:
        return {**{k: getattr(self, k) for k in ("cycles", "skipped", "machine_agree", "supply_cycles", "supply_within_1", "curve_cycles", "curve_exact", "since")},
                "recent": list(self.recent)}


# ----------------------------------------------------------------------------- integración con Home Assistant

class Shadow:
    """Ejecuta el cerebro en sombra dentro de Home Assistant. Solo lee: no hay ninguna llamada a servicios en este módulo."""

    def __init__(self, hass) -> None:
        from homeassistant.helpers.storage import Store

        self.hass = hass
        self._store = Store(hass, 1, STORE_KEY)
        self.cfg: dict[str, Any] = dict(DEFAULT_CONFIG)
        self.stats = Stats()
        self.last: dict[str, Any] | None = None
        self.last_cmp: dict[str, Any] | None = None
        self.params = brain.Params()
        self.profile: dict[str, Any] | None = None
        self._unsub: list = []
        self._debounce = None

    async def async_load(self) -> None:
        saved = await self._store.async_load() or {}
        self.stats = Stats(saved.get("stats"))
        try:
            self.cfg = await self.hass.async_add_executor_job(validate_config, saved.get("config", DEFAULT_CONFIG))
        except ConfigError as err:
            _LOGGER.warning("Configuración de calefacción guardada no válida, se ignora: %s", err)
            self.cfg = dict(DEFAULT_CONFIG)
        await self.hass.async_add_executor_job(self._apply_profile)  # lee el JSON del perfil: fuera del bucle de eventos
        self._listen()

    def _apply_profile(self) -> None:
        self.profile, self.params = None, brain.Params()
        if self.cfg["mode"] == "shadow":
            self.profile = profile.load(self.cfg["profile"])
            self.params = profile.params_from_profile(self.profile)

    def _entities(self) -> set[str]:
        c = self.cfg
        ents = set(c["roles"].values()) | set(c["extras"].values())
        for z in c["zones"]:
            ents |= {v for k, v in z.items() if k != "name"}
        return ents

    def _listen(self) -> None:
        from homeassistant.core import callback
        from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval

        self._stop_listening()
        if self.cfg["mode"] != "shadow":
            return

        @callback
        def _soon(*_):
            if self._debounce is None:
                def fire(_now):
                    self._debounce = None
                    self.run_once()
                self._debounce = async_call_later(self.hass, 2, fire)

        @callback
        def _tick(_now):
            self.run_once()

        self._unsub.append(async_track_state_change_event(self.hass, sorted(self._entities()), _soon))
        self._unsub.append(async_track_time_interval(self.hass, _tick, dt.timedelta(seconds=EVAL_EVERY_S)))
        self.run_once()

    def _stop_listening(self) -> None:
        for u in self._unsub:
            u()
        self._unsub.clear()
        if self._debounce is not None:
            self._debounce()
            self._debounce = None

    def _get(self, eid: str):
        st = self.hass.states.get(eid)
        return (None, {}) if st is None else (st.state, dict(st.attributes))

    def run_once(self) -> None:
        if self.cfg["mode"] != "shadow":
            return
        try:
            res = evaluate(self.cfg, self._get, time.time(), self.params)
        except Exception:  # noqa: BLE001 - un fallo del cálculo no debe tumbar Home Assistant
            _LOGGER.exception("Fallo calculando la calefacción en sombra")
            return
        cmp = compare(res)
        self.last, self.last_cmp = res, cmp
        self.stats.add(res, cmp)
        self._store.async_delay_save(self._data, 60)

    def _data(self) -> dict[str, Any]:
        return {"config": self.cfg, "stats": self.stats.dump()}

    async def async_set_config(self, cfg: dict[str, Any]) -> None:
        new = await self.hass.async_add_executor_job(validate_config, cfg)
        self.cfg = new
        self.stats = Stats()
        self.last = self.last_cmp = None
        await self.hass.async_add_executor_job(self._apply_profile)
        await self._store.async_save(self._data())
        self._listen()

    async def async_reset_stats(self) -> None:
        self.stats = Stats()
        await self._store.async_save(self._data())

    def status(self) -> dict[str, Any]:
        prof = self.profile
        caps = profile.capabilities(prof, {"roles": self.cfg["roles"]}) if prof else {}
        return {
            "config": self.cfg, "profile_status": prof["status"] if prof else None, "profile_name": prof["name"] if prof else None,
            "capabilities": caps, "last": self.last, "compare": self.last_cmp, "stats": self.stats.as_dict(),
        }

    async def async_close(self) -> None:
        self._stop_listening()
        await self._store.async_save(self._data())
