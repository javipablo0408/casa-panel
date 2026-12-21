"""Calefacción en modo sombra: el cerebro calcula con las entidades reales y se compara con lo que ya hace la instalación.

**En sombra no escribe nada:** solo lee estados, calcula con `brain.py` y guarda la comparación («el cerebro haría X /
tu sistema hace Y»). Sirve para confirmar, con datos de la propia casa durante días, que el cerebro decide lo mismo que
la automatización actual antes de dejarle mandar.

La única escritura posible es la del **modo activo** (`active.py`): se arma a mano en tiempo de ejecución, no se guarda
en la configuración, y escribe solo la consigna de impulsión con límites, parada automática y registro.
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import dataclasses
import re
import time
from collections import deque
from typing import Any, Callable

from homeassistant.util import dt as dt_util

from . import active, brain, history_read, learning, plan, profile, savings, weather_read
from . import cop as tcop
from . import model as tmodel
from . import forecast as fcast

_LOGGER = logging.getLogger(__name__)

STORE_KEY = "casa_panel.heating"
EVAL_EVERY_S = 30
RECENT_MAX = 30
MAX_ZONES = 12
ENTITY_RE = profile.ENTITY_RE
BAD = ("unavailable", "unknown", "", None)

# campo de zona → (dominios admitidos, obligatorio)
ZONE_FIELDS: dict[str, tuple[tuple[str, ...], bool]] = {
    "temp": (("sensor", "number", "input_number", "climate"), True),
    "setpoint": (("number", "input_number", "sensor", "climate"), True),
    "overshoot": (("input_number", "number", "sensor"), False),
    "lag": (("input_number", "number", "sensor"), False),
    "occupied": (("binary_sensor", "input_boolean", "switch"), False),
    "schedule": (("schedule",), False),
    "ramp_up": (("input_number", "number", "sensor"), False),
    "slope": (("input_number", "number"), False),
    "offset": (("input_number", "number"), False),
    "cycle": (("input_boolean", "binary_sensor"), False),
    # valores aprendidos por tus automatizaciones: sirven para importarlos y para comparar con el aprendizaje propio
    "ramp_down": (("input_number", "number", "sensor"), False),
    "cycles": (("input_number", "number", "sensor"), False),
    "err_ema": (("input_number", "number", "sensor"), False),
    "inertia": (("input_number", "number", "sensor"), False),
}
# entidades de la instalación que no son de la máquina ni de una zona
EXTRAS: dict[str, tuple[str, ...]] = {
    "winter": ("input_boolean", "binary_sensor", "switch"),
    "learning": ("input_boolean", "binary_sensor", "switch"),
    "occupancy_learning": ("input_boolean", "binary_sensor", "switch"),
    "restart_block": ("input_boolean", "binary_sensor", "switch"),
    "machine_schedule": ("schedule",),
    "outdoor_forecast": ("sensor", "input_number", "number"),
    "energy_meter": ("sensor",),   # contador de energía en kWh (acumulado): sirve para medir el ahorro; no se escucha, se lee en cada ciclo
    "weather": ("weather",),   # la previsión sale de una entidad de tiempo de Home Assistant (get_forecasts): sin clave ni coste
    "curve_enabled": ("input_boolean", "binary_sensor", "switch"),
    "curve_autocal": ("input_boolean", "binary_sensor", "switch"),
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
SEASONS = ("entity", "winter", "summer")  # de dónde sale la estación: de una entidad, o fija
CURVE_DEFAULTS = {"gain": 1.0, "boost": 2.0, "min_winter": 28.0, "max_winter": 45.0, "min_summer": 12.0, "max_summer": 18.0}
CURVE_RANGES = {"gain": (0.0, 5.0), "boost": (0.0, 10.0), "min_winter": (-10.0, 90.0), "max_winter": (-10.0, 90.0), "min_summer": (-10.0, 90.0), "max_summer": (-10.0, 90.0)}
ZONE_VALUES = {"slope_value": (0.0, 2.0, 0.6), "offset_value": (-10.0, 10.0, 0.0)}  # valores propios de la zona si no hay entidad
# Interruptores propios de la casa: valen cuando no hay una entidad enlazada (si la hay, manda la entidad)
SETTINGS_DEFAULTS = {"learning": True, "occupancy_learning": True, "autocal": True}
# Modelo térmico por habitación: aprender no cambia ninguna decisión; usarlo para la impulsión o el precalentado es opcional y arranca apagado.
MODEL_DEFAULTS = {"learn": True, "use": False, "preheat": False}
EMITTER_CHOICES = ("auto", "floor", "radiator")
DEFAULT_CONFIG: dict[str, Any] = {"mode": "off", "profile": "", "roles": {}, "extras": {}, "zones": [], "season": "entity", "params": {}, "demand": {}, "curve": {},
                                  "settings": dict(SETTINGS_DEFAULTS), "machine_plan": [], "forecast": dict(fcast.DEFAULTS), "model": dict(MODEL_DEFAULTS)}

# Variables del algoritmo que el instalador puede ajustar por casa: (clave en `limits`) → (grupo, etiqueta corta, paso del campo).
_GROUPS = {
    "tank": "Depósito de inercia", "write": "Escritura de la impulsión", "supply": "Límites de impulsión",
    "curve": "Curva de impulsión", "demand": "Límite de demanda de la máquina",
}
_LIMIT_META = {
    "buffer_start_winter": ("tank", "Invierno · arrancar si el depósito está por debajo de", 0.5),
    "buffer_run_winter": ("tank", "Invierno · ya en marcha, seguir mientras esté por debajo de", 0.5),
    "buffer_wait_winter": ("tank", "Invierno · hay margen para esperar si está por encima de", 0.5),
    "buffer_start_summer": ("tank", "Verano · arrancar si el depósito está por encima de", 0.5),
    "buffer_run_summer": ("tank", "Verano · ya en marcha, seguir mientras esté por encima de", 0.5),
    "buffer_wait_summer": ("tank", "Verano · hay margen para esperar si está por debajo de", 0.5),
    "write_interval_s": ("write", "Tiempo mínimo entre escrituras de la consigna", 60),
    "write_step": ("write", "Paso de la consigna y diferencia mínima para reescribirla", 0.1),
    "restart_block_s": ("write", "Bloqueo de rearranque tras parar con el depósito caliente", 60),
    "fixed_supply_winter": ("supply", "Impulsión fija en invierno (sin curva)", 0.5),
    "fixed_supply_summer": ("supply", "Impulsión fija en verano (sin curva)", 0.5),
    "supply_min_winter": ("supply", "Impulsión mínima en invierno", 0.5),
    "supply_max_winter": ("supply", "Impulsión máxima en invierno", 0.5),
    "supply_min_summer": ("supply", "Impulsión mínima en verano", 0.5),
    "supply_max_summer": ("supply", "Impulsión máxima en verano", 0.5),
}
_CURVE_META = {
    "gain": ("Ganancia sobre el déficit de la zona", "", 0.1, "Cuánto sube la consigna de la curva por cada grado que falta."),
    "boost": ("Refuerzo en la fase de subida", "°C", 0.5, "Suma extra mientras la zona está muy por debajo de su consigna o en ciclo de aprendizaje."),
    "min_winter": ("Mínimo de la curva en invierno", "°C", 0.5, "La curva nunca baja de aquí."),
    "max_winter": ("Máximo de la curva en invierno", "°C", 0.5, "La curva nunca sube de aquí."),
    "min_summer": ("Mínimo de la curva en verano", "°C", 0.5, "La curva nunca baja de aquí."),
    "max_summer": ("Máximo de la curva en verano", "°C", 0.5, "La curva nunca sube de aquí."),
}
_DEMAND_META = {
    "max": ("Límite máximo", "%", 1, "Tope del límite de demanda."),
    "min": ("Límite mínimo", "%", 1, "Suelo del límite de demanda."),
    "urgent_bonus": ("Extra si hay una zona urgente", "%", 1, "Se suma al escalón cuando alguna zona está muy por debajo de su consigna."),
    "margin_gain": ("Sensibilidad a la previsión exterior", "", 1, "Cuánto ajusta el límite la diferencia con la temperatura exterior prevista."),
}


def catalog() -> list[dict[str, Any]]:
    """Variables ajustables, con su rango y descripción, para que el Instalador pinte el formulario."""
    out: list[dict[str, Any]] = []
    for key, (lo, hi, unit, desc) in profile.LIMITS.items():
        group, label, step = _LIMIT_META[key]
        out.append({"scope": "params", "key": key, "group": group, "label": label, "unit": unit, "min": lo, "max": hi, "step": step, "help": desc})
    for key, (label, unit, step, desc) in _CURVE_META.items():
        lo, hi = CURVE_RANGES[key]
        out.append({"scope": "curve", "key": key, "group": "curve", "label": label, "unit": unit, "min": lo, "max": hi, "step": step, "help": desc})
    for key, (label, unit, step, desc) in _DEMAND_META.items():
        out.append({"scope": "demand", "key": key, "group": "demand", "label": label, "unit": unit, "min": 0, "max": 100, "step": step, "help": desc})
    return out


def effective_profile(prof: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """El perfil con los ajustes de esta casa encima. Es lo que realmente usa el cerebro."""
    eff = {**prof, "limits": {**prof.get("limits", {}), **cfg.get("params", {})}, "demand": {**prof.get("demand", {}), **cfg.get("demand", {})}}
    return eff


def defaults_for(prof: dict[str, Any]) -> dict[str, Any]:
    """Valores por defecto que ve el instalador: los del perfil (y, donde no los define, los del cerebro)."""
    p = profile.params_from_profile(prof)
    return {
        "params": {k: getattr(p, k) for k in profile.LIMITS},
        "demand": {"steps": [list(x) for x in p.demand_steps], "max": p.demand_max, "min": p.demand_min,
                   "urgent_bonus": p.demand_urgent_bonus, "margin_gain": p.demand_margin_gain},
        "curve": dict(CURVE_DEFAULTS),
    }


class StaleConfig(Exception):
    """El guardado parte de una configuración que otra sesión ya ha cambiado."""


class ConfigError(ValueError):
    """Configuración de calefacción no válida; el mensaje va al instalador."""


def _bad(msg: str):
    raise ConfigError(msg)


def _number(value: Any, where: str, lo: float, hi: float) -> float:
    import math

    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ConfigError(f"{where}: tiene que ser un número")
    if not lo <= value <= hi:
        raise ConfigError(f"{where}: {value} está fuera de {lo:g}–{hi:g}")
    return float(value)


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
        raise ConfigError("mode: solo «off» o «shadow». El modo activo no se guarda en la configuración: se arma desde Calefacción cuando haya evidencia suficiente")
    out: dict[str, Any] = {"mode": mode, "profile": cfg.get("profile", ""), "roles": {}, "extras": {}, "zones": [], "season": "entity", "params": {}, "demand": {}, "curve": {},
                           "settings": dict(SETTINGS_DEFAULTS), "machine_plan": [], "forecast": dict(fcast.DEFAULTS), "model": dict(MODEL_DEFAULTS)}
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
    if prof.get("panel_only"):
        raise ConfigError("profile: ese perfil solo trae la vista de máquina, no sirve para el cerebro de calefacción")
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
        for key, (lo, hi, _d) in ZONE_VALUES.items():
            if z.get(key) not in (None, ""):
                zone[key] = _number(z[key], f"zones[{i}].{key}", lo, hi)
        if z.get("plan") not in (None, "", []):
            try:
                zone["plan"] = plan.normalize(z["plan"], f"zones[{i}].plan")
            except plan.PlanError as e:
                raise ConfigError(str(e)) from None
        # termostato de Casa Panel del que viene la zona (el id que usa la lista de termostatos): solo un vínculo, no cambia el cálculo
        if z.get("therm") not in (None, ""):
            if not isinstance(z["therm"], str) or len(z["therm"]) > 80:
                raise ConfigError(f"zones[{i}].therm: id de termostato no válido")
            zone["therm"] = z["therm"]
        # orientación de la fachada con más cristal y cuánto cristal tiene: sirven para estimar el sol directo (fcast.exposure)
        if z.get("orientation") not in (None, ""):
            if z["orientation"] not in fcast.ORIENTATIONS:
                raise ConfigError(f"zones[{i}].orientation: debe ser {', '.join(fcast.ORIENTATIONS)}")
            zone["orientation"] = z["orientation"]
        if z.get("glazing") not in (None, ""):
            if z["glazing"] not in fcast.GLAZING:
                raise ConfigError(f"zones[{i}].glazing: debe ser {', '.join(fcast.GLAZING)}")
            zone["glazing"] = z["glazing"]
        # tipo de emisor (auto lo deduce del nombre y de lo que mide) y si esta habitación deja mandar a su modelo
        if z.get("emitter") not in (None, ""):
            if z["emitter"] not in EMITTER_CHOICES:
                raise ConfigError(f"zones[{i}].emitter: debe ser {', '.join(EMITTER_CHOICES)}")
            zone["emitter"] = z["emitter"]
        if z.get("use_model") not in (None, ""):
            if not isinstance(z["use_model"], bool):
                raise ConfigError(f"zones[{i}].use_model: debe ser verdadero o falso")
            zone["use_model"] = z["use_model"]
        unknown = set(z) - set(ZONE_FIELDS) - set(ZONE_VALUES) - {"name", "plan", "therm", "orientation", "glazing", "emitter", "use_model"}
        if unknown:
            raise ConfigError(f"zones[{i}]: campos desconocidos: {', '.join(sorted(unknown))}")
        out["zones"].append(zone)
    if mode == "shadow" and not out["zones"]:
        raise ConfigError("zones: añade al menos una zona")
    if len(set(out["roles"].values())) != len(out["roles"].values()):
        raise ConfigError("Una misma entidad no puede ocupar dos roles de la máquina")
    # Ajustes del algoritmo propios de esta casa: se validan sobre el perfil ya con ellos aplicados.
    season = cfg.get("season", "entity")
    if season not in SEASONS:
        raise ConfigError(f"season: debe ser uno de {', '.join(SEASONS)}")
    out["season"] = season
    settings = cfg.get("settings", {})
    if not isinstance(settings, dict):
        raise ConfigError("settings: debe ser un objeto")
    for key, val in settings.items():
        if key not in SETTINGS_DEFAULTS:
            raise ConfigError(f"settings.{key}: ajuste desconocido")
        if not isinstance(val, bool):
            raise ConfigError(f"settings.{key}: debe ser verdadero o falso")
        out["settings"][key] = val
    fset = cfg.get("forecast", {})
    if not isinstance(fset, dict):
        raise ConfigError("forecast: debe ser un objeto")
    for key, val in fset.items():
        if key == "use":
            if not isinstance(val, bool):
                raise ConfigError("forecast.use: debe ser verdadero o falso")
            out["forecast"]["use"] = val
        elif key == "weight":
            out["forecast"]["weight"] = _number(val, "forecast.weight", *fcast.WEIGHT_RANGE)
        elif key in ("preheat", "solar"):
            if not isinstance(val, bool):
                raise ConfigError(f"forecast.{key}: debe ser verdadero o falso")
            out["forecast"][key] = val
        else:
            raise ConfigError(f"forecast.{key}: ajuste desconocido")
    if out["forecast"]["use"] and not out["extras"].get("weather"):
        raise ConfigError("forecast.use: elige antes la entidad de tiempo («Previsión del tiempo»)")
    if out["forecast"]["preheat"] and not out["extras"].get("weather"):
        raise ConfigError("forecast.preheat: elige antes la entidad de tiempo («Previsión del tiempo»)")
    if out["forecast"]["solar"] and not out["forecast"]["preheat"]:
        raise ConfigError("forecast.solar: el sol solo ajusta el precalentado; activa antes «Ajustar el precalentado»")
    mset = cfg.get("model", {})
    if not isinstance(mset, dict):
        raise ConfigError("model: debe ser un objeto")
    for key, val in mset.items():
        if key not in MODEL_DEFAULTS:
            raise ConfigError(f"model.{key}: ajuste desconocido")
        if not isinstance(val, bool):
            raise ConfigError(f"model.{key}: debe ser verdadero o falso")
        out["model"][key] = val
    if (out["model"]["use"] or out["model"]["preheat"]) and not out["model"]["learn"]:
        raise ConfigError("model: para usar el modelo en una decisión tiene que estar aprendiendo")
    if (out["model"]["use"] or out["model"]["preheat"]) and not out["roles"].get("outdoor_temp"):
        raise ConfigError("model: usar el modelo necesita la temperatura exterior (rol «Temperatura exterior»)")
    try:
        out["machine_plan"] = plan.normalize(cfg.get("machine_plan"), "machine_plan")
    except plan.PlanError as e:
        raise ConfigError(str(e)) from None
    params = cfg.get("params", {})
    if not isinstance(params, dict):
        raise ConfigError("params: debe ser un objeto")
    for key, val in params.items():
        if key not in profile.LIMITS:
            raise ConfigError(f"params.{key}: variable desconocida")
        lo, hi, _u, _d = profile.LIMITS[key]
        out["params"][key] = _number(val, f"params.{key}", lo, hi)
    demand = cfg.get("demand", {})
    if not isinstance(demand, dict):
        raise ConfigError("demand: debe ser un objeto")
    for key, val in demand.items():
        if key == "steps":
            if not isinstance(val, list):
                raise ConfigError("demand.steps: lista de pares [umbral, límite]")
            out["demand"]["steps"] = [[_number(r[0], "demand.steps umbral", 0, 1000), _number(r[1], "demand.steps límite", 0, 100)] if isinstance(r, (list, tuple)) and len(r) == 2
                                      else _bad("demand.steps: cada fila es [umbral, límite]") for r in val]
        elif key in ("max", "min", "urgent_bonus", "margin_gain"):
            out["demand"][key] = _number(val, f"demand.{key}", 0, 100)
        else:
            raise ConfigError(f"demand.{key}: variable desconocida")
    curve = cfg.get("curve", {})
    if not isinstance(curve, dict):
        raise ConfigError("curve: debe ser un objeto")
    for key, val in curve.items():
        if key == "enabled":
            if not isinstance(val, bool):
                raise ConfigError("curve.enabled: debe ser verdadero o falso")
            out["curve"]["enabled"] = val
        elif key in CURVE_RANGES:
            out["curve"][key] = _number(val, f"curve.{key}", *CURVE_RANGES[key])
        else:
            raise ConfigError(f"curve.{key}: variable desconocida")
    site = {**CURVE_DEFAULTS, **{k: v for k, v in out["curve"].items() if k != "enabled"}}
    for sea in ("winter", "summer"):
        if site[f"min_{sea}"] >= site[f"max_{sea}"]:
            raise ConfigError(f"curve: el mínimo de {'invierno' if sea == 'winter' else 'verano'} debe ser menor que el máximo")
    try:
        profile.validate(effective_profile(prof, out))
    except profile.ProfileError as err:
        raise ConfigError(f"Ajustes de la máquina: {err}") from err
    return out


# ----------------------------------------------------------------------------- lectura y cálculo (puro)

def _ts(value: Any) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        return dt.datetime.fromisoformat(value).timestamp()
    except ValueError:
        return None


def evaluate(cfg: dict[str, Any], get: Callable[[str], tuple[str | None, dict]], now_ts: float, params: brain.Params,
             learned: dict[str, learning.ZoneLearn] | None = None, applied_ts_override: float | None = None,
             forecast_data: dict[str, Any] | None = None, model_states: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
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

    def num(eid, label, default, *, need=False, attr=None):
        st, attrs = state(eid, label, need=need)
        if eid and attr and eid.startswith("climate."):
            # un termostato (climate) no tiene la temperatura en su estado, sino en un atributo
            if st is None:
                return default
            value = attrs.get(attr)
            if value is None and need:
                problems.append(f"{label}: «{eid}» no informa de «{attr}»")
            return brain.fnum(value, default)
        return brain.fnum(st, default)

    def on(eid) -> bool:
        st, _ = state(eid, "")
        return st == "on"

    season = cfg.get("season", "entity")
    winter_ent = extras.get("winter")
    winter = True if season == "winter" else False if season == "summer" else (on(winter_ent) if winter_ent else True)

    settings = {**SETTINGS_DEFAULTS, **cfg.get("settings", {})}
    local_now = dt_util.as_local(dt_util.utc_from_timestamp(now_ts))

    def schedule_of(entity, blocks):
        """Estado y próximo cambio de un horario: la entidad si está enlazada; si no, el horario propio; si no hay ninguno, nada."""
        if entity:
            st, attrs = state(entity, "")
            return st, _ts(attrs.get("next_event")), True
        if blocks:
            st, nxt = plan.state_at(blocks, local_now)
            return st, nxt, True
        return "", None, False

    def flag(entity, key):
        return on(entity) if entity else bool(settings[key])

    zones, zones_curve = [], []
    for z in cfg["zones"]:
        nm = z["name"]
        temp = num(z["temp"], f"{nm} · temperatura", brain.D_TEMP, need=True, attr="current_temperature")
        sp = num(z["setpoint"], f"{nm} · consigna", brain.D_SETPOINT, need=True, attr="temperature")
        nxt_state, nxt_ts, has_sched = schedule_of(z.get("schedule"), z.get("plan"))
        lz = (learned or {}).get(nm)  # lo aprendido por Casa Panel: solo vale donde no hay una entidad enlazada
        base = dict(
            name=nm, temp=temp, setpoint=sp,
            overshoot=num(z["overshoot"], "", 0) if z.get("overshoot") else (lz.overshoot if lz else 0.0),
            lag_min=num(z["lag"], "", 0) if z.get("lag") else (lz.lag_min if lz else 0.0),
            occupied=on(z["occupied"]) if z.get("occupied") else (nxt_state == "on" if has_sched else True),
            learning_cycle=on(z["cycle"]) if z.get("cycle") else (lz.cycle_active if lz else False),
            ramp_up=num(z["ramp_up"], "", 0) if z.get("ramp_up") else (lz.ramp_up if lz else 0.0),
            slope=num(z["slope"], "", 0.6) if z.get("slope") else (lz.slope if lz and lz.slope is not None else z.get("slope_value", 0.6)),
            offset=num(z["offset"], "", 0.0) if z.get("offset") else (lz.offset if lz and lz.offset is not None else z.get("offset_value", 0.0)),
        )
        zones.append(brain.Zone(**base, mins_to_start=brain.minutes_to_next(nxt_state or "", nxt_ts, now_ts)))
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

    # Previsión del tiempo (entidad weather): solo cuenta si no es vieja. Siempre se calcula la curva con ella para compararla;
    # solo manda en el cálculo si el instalador la activa (forecast.use).
    fset = {**fcast.DEFAULTS, **cfg.get("forecast", {})}
    fc = forecast_data if forecast_data and now_ts - float(forecast_data.get("fetched", 0)) <= fcast.MAX_AGE_S else None
    fc_ok = bool(fc and fc.get("t3") is not None)
    use_fc = bool(fset["use"] and fc_ok)
    if forecast is None and use_fc:
        forecast = fc["t3"]      # una entidad «temperatura prevista» enlazada a mano sigue mandando sobre la de la entidad de tiempo

    # Precalentado: el adelanto que aprendió cada zona se estira si va a hacer más frío y se recorta si va a hacer más calor o si el
    # sol le entra por las ventanas. Siempre se calcula para compararlo; solo cambia la decisión si el instalador lo activa.
    zinfo: list[dict[str, Any]] = []
    if fc_ok:
        adjusted = []
        for zc, zn in zip(cfg["zones"], zones):
            sun = fcast.exposure(fc.get("sun_hours"), zc.get("orientation"), zc.get("glazing"))
            f_temp = fcast.preheat_factor(t_out, fc["t3"], fc.get("t6"), None, fset["weight"])
            f_full = fcast.preheat_factor(t_out, fc["t3"], fc.get("t6"), sun, fset["weight"])
            applied = (f_full if fset["solar"] else f_temp) if fset["preheat"] else 1.0
            zinfo.append({"name": zn.name, "orientation": zc.get("orientation"), "glazing": zc.get("glazing") or fcast.DEFAULT_GLAZING, "sun": sun,
                          "lag": round(zn.lag_min, 1), "factor_temp": f_temp, "factor_sun": f_full, "lag_with": round(zn.lag_min * (f_full if fset["solar"] else f_temp), 1),
                          "factor": applied})
            adjusted.append(dataclasses.replace(zn, lag_min=zn.lag_min * applied) if applied != 1.0 else zn)
        zones = adjusted
    preheat_on = bool(fc_ok and fset["preheat"])

    machine_st, _ = state(roles.get("power"), "Marcha de la máquina", need=True)
    machine_on = machine_st == "on"
    sup_ent = roles.get("supply_setpoint")
    actual_supply = None
    if sup_ent:
        st, _ = state(sup_ent, "Consigna de impulsión")
        actual_supply = brain.fnum(st, None) if st is not None else None
    applied_ts = num(extras.get("applied_ts"), "", 0)
    if applied_ts_override is not None:   # en modo activo manda la última escritura propia, no la de la automatización antigua
        applied_ts = applied_ts_override

    sched_st, sched_ts, has_machine_sched = schedule_of(extras.get("machine_schedule"), cfg.get("machine_plan"))
    schedule_state = sched_st if has_machine_sched else "on"
    mins_sched = brain.minutes_to_next(schedule_state or "", sched_ts, now_ts)

    # Modelo térmico de cada habitación (model.py). Se calcula siempre que aprende, para compararlo con la curva, y solo cambia una
    # decisión si el instalador lo activa (model.use: impulsión; model.preheat: adelanto) y esa habitación predice bien en este tramo.
    mset = {**MODEL_DEFAULTS, **cfg.get("model", {})}
    minfo: list[dict[str, Any]] = []
    zones_curve_base = list(zones_curve)
    t_out_ok = bool(t_out_ent and math.isfinite(t_out))
    if mset["learn"] and t_out_ok:
        lo_s, hi_s = params.supply_min_winter, params.supply_max_winter
        now_supply = actual_supply if actual_supply is not None else params.fixed_supply_winter
        new_zones, new_curve = [], []
        for zc, zn, zk in zip(cfg["zones"], zones, zones_curve):
            m = (model_states or {}).get(zn.name)
            if m is None:
                m = tmodel.new(tmodel.infer_emitter(zn.name, zc.get("emitter")))
            a, b = tmodel.params_at(m, t_out)
            conf = tmodel.confident(m, t_out)
            horizon = zn.mins_to_start if 0 < zn.mins_to_start <= 240 else tmodel.HORIZON_MIN
            sup_m = tmodel.min_supply(a, b, zn.temp, zn.setpoint, t_out, horizon, lo_s, hi_s) if winter else None
            to_start = zn.mins_to_start if 0 < zn.mins_to_start < brain.NO_SCHEDULE else None
            lag_m = tmodel.preheat_lag(a, b, zn.temp, zn.setpoint, t_out, now_supply, to_start, params.lag_max) if winter else None
            use_sup = bool(winter and mset["use"] and zc.get("use_model") and conf and sup_m is not None)
            use_lag = bool(winter and mset["preheat"] and conf and lag_m is not None)
            v = tmodel.view(m, t_out)
            bi = v["bin"]
            minfo.append({"name": zn.name, "emitter": m["emitter"], "emitter_label": v["emitter_label"], "a": round(a, 4), "b": round(b, 4),
                          "bin": bi, "bin_label": None if bi is None else tmodel.BIN_LABELS[bi], "confident": conf, "samples": m["n_total"],
                          "err": None if bi is None else v["bins"][bi]["err"], "min_supply": sup_m, "curve": None, "using_supply": use_sup,
                          "lag_model": lag_m, "lag_curve": round(zn.lag_min, 1), "using_lag": use_lag, "enabled": bool(zc.get("use_model"))})
            new_zones.append(dataclasses.replace(zn, lag_min=lag_m) if use_lag else zn)
            new_curve.append(dataclasses.replace(zk, model_supply=sup_m) if use_sup else zk)
        zones, zones_curve = new_zones, new_curve

    # Curva de impulsión: la propia (si hay con qué calcularla) y la que publica la instalación, para compararlas.
    curve_flag = extras.get("curve_enabled")
    own = cfg.get("curve", {})
    curve_on = on(curve_flag) if curve_flag else own.get("enabled", bool(sup_ent))  # el interruptor propio vive en curve.enabled
    yaml_curve = None
    if extras.get("curve_value"):
        st, _ = state(extras["curve_value"], "")
        yaml_curve = brain.fnum(st, None) if st is not None else None
    own_curve = curve_plain = curve_fc = t_curve = None
    zone_curve: dict[str, float] = {}
    if curve_on and zones_curve:
        # Cada variable de la curva sale de una entidad si está enlazada y disponible; si no, del valor de esta casa.
        mine = {**CURVE_DEFAULTS, **{k: v for k, v in own.items() if k != "enabled"}}
        site = brain.CurveSite(**{k: num(extras.get(f"curve_{k}"), "", mine[k]) for k in CURVE_DEFAULTS})
        curve_plain = brain.flow_temperature(zones_curve, winter, t_out, site, params)
        if winter:
            zone_curve = {zb.name: brain.flow_temperature([zb], winter, t_out, site, params) for zb in zones_curve_base}
        if fc_ok and math.isfinite(t_out):
            t_curve = fcast.blend(t_out, fc["t3"], fc.get("t6"), fset["weight"])
            curve_fc = brain.flow_temperature(zones_curve, winter, t_curve, site, params)
        own_curve = curve_fc if (use_fc and curve_fc is not None) else curve_plain
    used_curve = (own_curve if own_curve is not None else yaml_curve) if curve_on else None

    for me in minfo:
        me["curve"] = zone_curve.get(me["name"])
    plant = brain.Plant(
        winter=winter, machine_on=machine_on, block_active=on(extras.get("restart_block")), zone_call_on=on(roles.get("zone_call")),
        learning_on=flag(extras.get("learning"), "learning"), occupancy_learning_on=flag(extras.get("occupancy_learning"), "occupancy_learning"),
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
        "forecast": {"available": fc_ok, "used": use_fc, "weight": fset["weight"], "preheat": preheat_on, "solar": bool(preheat_on and fset["solar"]),
                     "active": bool(use_fc or preheat_on), "zones": zinfo,
                     **{k: (fc or {}).get(k) for k in ("t3", "t6", "tmin", "tmax", "cloud6", "solar6")},
                     "age_s": round(now_ts - float(fc["fetched"])) if fc else None,
                     "t_curve": None if t_curve is None else round(t_curve, 1), "curve_with": curve_fc, "curve_without": curve_plain},
        "model": {"learn": bool(mset["learn"]), "use": bool(mset["use"]), "preheat": bool(mset["preheat"]), "t_out": t_out if t_out_ok else None,
                  "active": any(z["using_supply"] or z["using_lag"] for z in minfo), "zones": minfo},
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
    """Ejecuta el cerebro dentro de Home Assistant. En sombra solo lee; con el modo activo armado (`active.Governor`) escribe la consigna de impulsión."""

    def __init__(self, hass) -> None:
        from homeassistant.helpers.storage import Store

        self.hass = hass
        self._store = Store(hass, 1, STORE_KEY)
        self.cfg: dict[str, Any] = dict(DEFAULT_CONFIG)
        self.rev = 0  # sube con cada configuración guardada: sirve para detectar guardados sobre datos viejos
        self.learn: dict[str, learning.ZoneLearn] = {}  # aprendizaje térmico por zona (estado propio)
        self.models: dict[str, dict[str, Any]] = {}      # modelo térmico de cada habitación (memoria larga, nunca se borra)
        self._last_ema = 0.0      # última vez que se midió el error de confort
        self._autocal_slot = None  # franja de 6 h en la que ya se calibró la curva
        self.last_autocal: dict[str, Any] | None = None  # último ajuste de la curva (para mostrarlo)
        self.stats = Stats()
        self.gov = active.Governor()   # modo activo: nunca arranca armado
        self.last: dict[str, Any] | None = None
        self.last_cmp: dict[str, Any] | None = None
        self.params = brain.Params()
        self.fc: dict[str, Any] | None = None    # última previsión leída (resumen + cuándo + de qué entidad)
        self.fc_err: str | None = None
        self.savings = savings.new()              # ahorro medido con el contador de energía
        self.savings_err: str | None = None
        self.cop = tcop.new()                     # COP medido: energía térmica entre eléctrica, por día y por tramo exterior
        self.cop_err: str | None = None
        self.cop_now: float | None = None
        self.profile: dict[str, Any] | None = None
        self._unsub: list = []
        self._debounce = None

    async def async_load(self) -> None:
        saved = await self._store.async_load() or {}
        raw = saved.get("learning")
        self.learn = {k: learning.ZoneLearn.from_dict(v) for k, v in list(raw.items())[:64] if isinstance(k, str)} if isinstance(raw, dict) else {}
        rawm = saved.get("model_state")
        self.models = {k: tmodel.load(v) for k, v in list(rawm.items())[:64] if isinstance(k, str)} if isinstance(rawm, dict) else {}
        self.stats = Stats(saved.get("stats"))
        self.gov = active.Governor(saved.get("active_log"))
        self.savings = savings.load(saved.get("savings"))
        self.cop = tcop.load(saved.get("cop"))
        self.rev = int(saved.get("rev", 0)) if str(saved.get("rev", 0)).lstrip("-").isdigit() else 0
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
            self.profile = effective_profile(profile.load(self.cfg["profile"]), self.cfg)
            self.params = profile.params_from_profile(self.profile)

    def _entities(self) -> set[str]:
        c = self.cfg
        # el contador de energía y las potencias cambian cada pocos segundos: se leen en cada ciclo, no se escuchan
        ents = {v for k, v in c["roles"].items() if k not in ("thermal_power", "electrical_power")} | {v for k, v in c["extras"].items() if k != "energy_meter"}
        for z in c["zones"]:
            ents |= {v for k, v in z.items() if k in ZONE_FIELDS}
        return ents

    def _listen(self) -> None:
        from homeassistant.core import callback
        from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval

        self._stop_listening()
        if self.cfg["mode"] != "shadow":
            self._disarm("la calefacción ya no está en modo sombra")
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

        @callback
        def _demand(event):
            self._demand_changed(event.data.get("old_state"), event.data.get("new_state"))

        @callback
        def _minute(_now):
            self._monitor_tick()

        self._unsub.append(async_track_state_change_event(self.hass, sorted(self._entities()), _soon))
        self._unsub.append(async_track_time_interval(self.hass, _tick, dt.timedelta(seconds=EVAL_EVERY_S)))
        zone_call = self.cfg["roles"].get("zone_call")
        if zone_call:  # la demanda de las zonas marca el inicio y el fin de cada ciclo de aprendizaje
            self._unsub.append(async_track_state_change_event(self.hass, [zone_call], _demand))
        sp_ents = sorted({z["setpoint"] for z in self.cfg["zones"]})
        if sp_ents:  # una subida de consigna en invierno empieza una medición de inercia
            self._unsub.append(async_track_state_change_event(self.hass, sp_ents, lambda ev: self._setpoint_changed(ev.data["entity_id"], ev.data.get("old_state"), ev.data.get("new_state"))))
        self._unsub.append(async_track_time_interval(self.hass, _minute, dt.timedelta(seconds=60)))
        self._unsub.append(async_track_time_interval(self.hass, self._forecast_refresh, dt.timedelta(minutes=30)))
        if self.cfg["extras"].get("weather"):
            self.hass.async_create_task(self._forecast_refresh())
        else:
            self.fc = self.fc_err = None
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

    async def _forecast_refresh(self, *_) -> None:
        """Lee la previsión por horas de la entidad de tiempo elegida (cada 30 min). Un fallo no tumba nada: se avisa en el panel."""
        ent = self.cfg["extras"].get("weather")
        if self.cfg["mode"] != "shadow" or not ent:
            self.fc = self.fc_err = None
            return
        if self.fc and self.fc.get("entity") != ent:
            self.fc = None
        try:
            items = await weather_read.async_hourly(self.hass, ent)
            now = time.time()
            summary = fcast.summarize(items, now, self.hass.config.latitude, self.hass.config.longitude)
            if summary is None:
                self.fc_err = "La entidad no devolvió una previsión por horas utilizable"
            else:
                self.fc, self.fc_err = {**summary, "fetched": now, "entity": ent}, None
        except Exception as err:  # noqa: BLE001 - una entidad de tiempo caída no debe afectar al cerebro
            self.fc_err = f"No se pudo leer la previsión: {err}"
        self.run_once()

    def forecast_status(self) -> dict[str, Any]:
        fs = {**fcast.DEFAULTS, **self.cfg.get("forecast", {})}
        age = None if not self.fc else round(time.time() - self.fc["fetched"])
        return {"entity": self.cfg["extras"].get("weather"), "use": fs["use"], "weight": fs["weight"], "preheat": fs["preheat"], "solar": fs["solar"],
                "data": self.fc, "age_s": age, "stale": age is not None and age > fcast.MAX_AGE_S, "error": self.fc_err}

    def _savings_sample(self, res: dict[str, Any], now_ts: float) -> None:
        """Anota la lectura del contador de energía y la temperatura exterior para medir el ahorro. Sin contador no hace nada."""
        meter = self.cfg["extras"].get("energy_meter")
        if not meter:
            self.savings_err = None
            return
        try:
            st, attrs = self._get(meter)
            kwh = None if st in BAD else savings.to_kwh(st, attrs.get("unit_of_measurement"))
            if kwh is None:
                self.savings_err = (f"«{meter}» no está disponible" if st in BAD else
                                    f"«{meter}» no da la energía en kWh, Wh o MWh (unidad: {attrs.get('unit_of_measurement') or 'ninguna'})")
                return
            self.savings_err = None
            day = dt_util.as_local(dt_util.utc_from_timestamp(now_ts)).date().isoformat()
            savings.sample(self.savings, now_ts, day, kwh, self._value(self.cfg["roles"].get("outdoor_temp")), bool(res.get("forecast", {}).get("active") or res.get("model", {}).get("active")))
        except Exception:  # noqa: BLE001 - medir el ahorro nunca debe tumbar el cerebro
            _LOGGER.exception("Fallo midiendo el ahorro")

    def _model_observe(self, res: dict[str, Any], now_ts: float) -> None:
        """Alimenta el modelo de cada habitación con esta lectura. Solo observa: no cambia ninguna decisión ni escribe nada."""
        try:
            info = res.get("model") or {}
            t_out = info.get("t_out")
            if not info.get("learn") or t_out is None or not res.get("valid") or not res.get("winter"):
                return
            heating_machine = bool(res["actual"]["machine_on"])
            sup = res["actual"]["supply"]
            by_name = {z["name"]: z for z in res["zones"]}
            for zc in self.cfg["zones"]:
                nm, zr = zc["name"], by_name.get(zc["name"])
                if zr is None:
                    continue
                lz = self.learn.get(nm)
                measured = lz.inertia_hs if lz is not None and lz.inertia_hs != learning.INERTIA_DEFAULT and lz.cycles > 0 else None
                want = tmodel.infer_emitter(nm, zc.get("emitter"), measured)
                m = self.models.get(nm)
                if m is None:
                    if len(self.models) >= 64:
                        continue
                    m = self.models[nm] = tmodel.new(want)
                elif want != "unknown" and (m["emitter"] == "unknown" or zc.get("emitter") in ("floor", "radiator")):
                    tmodel.rebase(m, want)
                tmodel.observe(m, now_ts, zr["temp"], t_out, sup, heating_machine and bool(zr["asks"]))
        except Exception:  # noqa: BLE001 - aprender nunca debe tumbar el cerebro
            _LOGGER.exception("Fallo actualizando el modelo térmico")

    async def _history(self, days: int) -> tuple[dict[str, list], float, float]:
        """Historial (solo lectura) de lo que usa el modelo: exterior, impulsión, marcha y la temperatura y consigna de cada habitación."""
        roles = self.cfg["roles"]
        if self.cfg["mode"] != "shadow" or not roles.get("outdoor_temp"):
            raise history_read.HistoryError("Primero configura la calefacción en modo sombra, con la temperatura exterior")
        days = max(1, min(int(days), history_read.MAX_DAYS))
        end = dt_util.utcnow()
        start = end - dt.timedelta(days=days)
        ids = [roles.get("outdoor_temp"), roles.get("supply_setpoint"), roles.get("power")]
        for z in self.cfg["zones"]:
            ids += [z["temp"], z["setpoint"]]
        rows = await history_read.async_fetch(self.hass, [i for i in ids if i], start, end)
        return rows, start.timestamp(), end.timestamp()

    @staticmethod
    def _zone_series(rows: dict[str, list], z: dict[str, Any]) -> tuple[list, list]:
        t_ent, s_ent = z["temp"], z["setpoint"]
        return (history_read.numeric(rows.get(t_ent, []), "current_temperature" if t_ent.startswith("climate.") else None),
                history_read.numeric(rows.get(s_ent, []), "temperature" if s_ent.startswith("climate.") else None))

    async def async_model_bootstrap(self, days: int) -> dict[str, Any]:
        """Arranca el modelo de las habitaciones que aún no tienen datos propios con el historial de Home Assistant, con poco peso."""
        rows, start, end = await self._history(days)
        roles = self.cfg["roles"]
        t_out = history_read.numeric(rows.get(roles["outdoor_temp"], []))
        supply = history_read.numeric(rows.get(roles.get("supply_setpoint") or "", []))
        power = rows.get(roles.get("power") or "", [])
        out: dict[str, Any] = {}
        for z in self.cfg["zones"]:
            nm = z["name"]
            temp, sp = self._zone_series(rows, z)
            tl = history_read.zone_timeline(temp, sp, t_out, supply, power, start, end)
            m = self.models.get(nm) or tmodel.new(tmodel.infer_emitter(nm, z.get("emitter")))
            used = history_read.bootstrap(m, tl, time.time())
            self.models[nm] = m
            out[nm] = {"points": len(tl), "used": used,
                       "skipped": None if used else ("ya tiene datos propios o ya se arrancó" if (m["n_total"] >= 20 or m.get("boot")) else "el historial no tiene lecturas suficientes")}
        await self._store.async_save(self._data())
        return {"days": max(1, min(int(days), history_read.MAX_DAYS)), "zones": out}

    async def async_audit(self, days: int) -> dict[str, Any]:
        """Revisa el historial: cuánto tiempo la impulsión estuvo casi al máximo con las habitaciones ya cerca de su consigna."""
        rows, start, end = await self._history(days)
        roles = self.cfg["roles"]
        t_out = history_read.numeric(rows.get(roles["outdoor_temp"], []))
        supply = history_read.numeric(rows.get(roles.get("supply_setpoint") or "", []))
        power = rows.get(roles.get("power") or "", [])
        series = {z["name"]: self._zone_series(rows, z) for z in self.cfg["zones"]}
        samples: list[dict[str, Any]] = []
        ts = start
        while ts <= end:
            to, sup = history_read.value_at(t_out, ts), history_read.value_at(supply, ts)
            zs = []
            for nm, (temp, sp) in series.items():
                t, s = history_read.value_at(temp, ts), history_read.value_at(sp, ts)
                if t is not None and s is not None and to is not None:
                    zs.append({"name": nm, "temp": t, "setpoint": s, "tout": to})
            samples.append({"ts": ts, "on": history_read.state_at(power, ts) == "on", "supply": sup, "zones": zs})
            ts += history_read.STEP_S
        cap = float({**CURVE_DEFAULTS, **self.cfg.get("curve", {})}["max_winter"])
        return {"days": max(1, min(int(days), history_read.MAX_DAYS)),
                "audit": history_read.audit(samples, cap),
                "model": history_read.model_gap(samples, self.models, self.params.supply_min_winter, self.params.supply_max_winter)}

    def model_status(self) -> dict[str, Any]:
        t_out = self._value(self.cfg["roles"].get("outdoor_temp"))
        zones = {}
        for zc in self.cfg["zones"]:
            m = self.models.get(zc["name"])
            zones[zc["name"]] = tmodel.view(m, t_out) if m else None
        return {"settings": {**MODEL_DEFAULTS, **self.cfg.get("model", {})}, "t_out": t_out, "zones": zones, "bin_labels": list(tmodel.BIN_LABELS)}

    def _cop_sample(self, res: dict[str, Any], now_ts: float) -> None:
        """Integra la potencia térmica y la eléctrica de la máquina para medir su COP. Sin los dos sensores enlazados no hace nada."""
        roles = self.cfg["roles"]
        th_e, el_e = roles.get("thermal_power"), roles.get("electrical_power")
        if not (th_e and el_e):
            self.cop_err, self.cop_now = None, None
            return
        try:
            vals, err = [], None
            for eid in (th_e, el_e):
                st, attrs = self._get(eid)
                w = None if st in BAD else tcop.to_watts(st, attrs.get("unit_of_measurement"))
                if w is None and err is None:
                    err = (f"«{eid}» no está disponible" if st in BAD else
                           f"«{eid}» no da la potencia en W, kW o MW (unidad: {attrs.get('unit_of_measurement') or 'ninguna'})")
                vals.append(w)
            self.cop_err, self.cop_now = err, tcop.instant(vals[0], vals[1])
            day = dt_util.as_local(dt_util.utc_from_timestamp(now_ts)).date().isoformat()
            tcop.sample(self.cop, now_ts, day, vals[0], vals[1], self._value(roles.get("outdoor_temp")), bool(res.get("winter")),
                        bool(res.get("forecast", {}).get("active") or res.get("model", {}).get("active")))
        except Exception:  # noqa: BLE001 - medir el COP nunca debe tumbar el cerebro
            _LOGGER.exception("Fallo midiendo el COP")

    def cop_status(self) -> dict[str, Any]:
        roles = self.cfg["roles"]
        linked = bool(roles.get("thermal_power") and roles.get("electrical_power"))
        return {"linked": linked, "thermal": roles.get("thermal_power"), "electrical": roles.get("electrical_power"), "error": self.cop_err,
                "now": self.cop_now, "min_run_w": tcop.MIN_RUN_W, **tcop.summarize(self.cop)}

    def savings_status(self) -> dict[str, Any]:
        return {"entity": self.cfg["extras"].get("energy_meter"), "error": self.savings_err, **savings.summarize(self.savings)}

    def run_once(self) -> None:
        if self.cfg["mode"] != "shadow":
            return
        try:
            res = evaluate(self.cfg, self._get, time.time(), self.params, self.learn,
                           applied_ts_override=self.gov.last_write_ts if self.gov.armed else None, forecast_data=self.fc,
                           model_states=self.models)
        except Exception:  # noqa: BLE001 - un fallo del cálculo no debe tumbar Home Assistant
            _LOGGER.exception("Fallo calculando la calefacción en sombra")
            if self.gov.armed:   # sin cálculo no se escribe: vuelve a sombra
                self._disarm("falló el cálculo de la calefacción", auto=True)
            return
        cmp = compare(res)
        self.last, self.last_cmp = res, cmp
        self.stats.add(res, cmp)
        self._savings_sample(res, time.time())
        self._cop_sample(res, time.time())
        self._model_observe(res, time.time())
        if self.gov.armed:
            self._active_step(res)
        self._store.async_delay_save(self._data, 60)

    # ---- aprendizaje térmico (estado propio) ----
    def _value(self, eid: str | None, attr: str | None = None) -> float | None:
        """Lectura numérica de una entidad (o de un atributo si es un termostato); None si no está disponible."""
        if not eid:
            return None
        st, attrs = self._get(eid)
        if st in BAD:
            return None
        raw = attrs.get(attr) if (attr and eid.startswith("climate.")) else st
        try:
            v = float(raw)
        except (TypeError, ValueError):
            return None
        return v if math.isfinite(v) else None

    def _winter(self) -> bool:
        season = self.cfg.get("season", "entity")
        if season in ("winter", "summer"):
            return season == "winter"
        ent = self.cfg["extras"].get("winter")
        return True if not ent else self._get(ent)[0] == "on"

    def learning_enabled(self) -> bool:
        """Con la entidad «aprendizaje activo» enlazada manda ella; sin enlazar, aprende siempre."""
        ent = self.cfg["extras"].get("learning")
        return self._get(ent)[0] == "on" if ent else bool(self.cfg.get("settings", {}).get("learning", True))

    def _learn_of(self, name: str) -> learning.ZoneLearn:
        return self.learn.get(name) or learning.ZoneLearn()

    def _demand_changed(self, old, new) -> None:
        """La demanda de las zonas se enciende (empieza un ciclo) o se apaga (lo cierra)."""
        if self.cfg["mode"] != "shadow" or new is None or old is None or old.state in BAD or new.state not in ("on", "off") or new.state == old.state:
            return
        if not self.learning_enabled():
            return
        now, winter, changed = int(time.time()), self._winter(), False
        for z in self.cfg["zones"]:
            temp, sp = self._value(z["temp"], "current_temperature"), self._value(z["setpoint"], "temperature")
            if temp is None or sp is None:
                continue  # sin lectura no se aprende (el YAML usaba 20 °C como si fuera real)
            cur = self._learn_of(z["name"])
            nxt = learning.cycle_start(cur, temp, sp, winter, now) if new.state == "on" else learning.cycle_end(cur, temp, sp, winter, now)
            if nxt != cur:
                self.learn[z["name"]] = nxt
                changed = True
        if changed:
            self._store.async_delay_save(self._data, 10)

    def _monitor_tick(self) -> None:
        """Cada minuto: monitor de overshoot, inercia pendiente, error de confort (5 min) y autocalibración (cada 6 h)."""
        if self.cfg["mode"] != "shadow" or not self.learning_enabled():
            return
        now, winter, changed = time.time(), self._winter(), False
        for z in self.cfg["zones"]:
            cur = self._learn_of(z["name"])
            temp = self._value(z["temp"], "current_temperature")
            if temp is None:
                continue
            nxt = learning.monitor(cur, temp, winter, now) if cur.measuring else cur
            if nxt.inertia_pending:
                sp = self._value(z["setpoint"], "temperature")
                if sp is not None:
                    nxt = learning.inertia_check(nxt, temp, sp, now)
            if nxt != cur:
                self.learn[z["name"]] = nxt
                changed = True
        changed |= self._error_tick(now, winter)
        changed |= self._autocal_tick(winter)
        if changed:
            self._store.async_delay_save(self._data, 10)

    def _in_schedule(self, z: dict[str, Any]) -> bool:
        """Con horario (entidad o propio), manda él; sin ninguno, la zona se considera siempre en confort."""
        if z.get("schedule"):
            return self._get(z["schedule"])[0] == "on"
        if z.get("plan"):
            return plan.state_at(z["plan"], dt_util.now())[0] == "on"
        return True

    def _error_tick(self, now: float, winter: bool) -> bool:
        if not winter or now - self._last_ema < 300:
            return False
        self._last_ema, changed = now, False
        for z in self.cfg["zones"]:
            cur = self._learn_of(z["name"])
            nxt = learning.error_ema(cur, self._value(z["temp"], "current_temperature"), self._value(z["setpoint"], "temperature"), self._in_schedule(z))
            if nxt != cur:
                self.learn[z["name"]] = nxt
                changed = True
        return changed

    def _gate(self, name: str) -> bool:
        """Interruptor de la curva: manda la entidad si está enlazada; si no, el ajuste propio de la casa."""
        ent = self.cfg["extras"].get(name)
        if ent:
            return self._get(ent)[0] == "on"
        if name == "curve_enabled":
            return bool(self.cfg.get("curve", {}).get("enabled", bool(self.cfg["roles"].get("supply_setpoint"))))
        return bool(self.cfg.get("settings", {}).get("autocal", True)) if name == "curve_autocal" else True

    def _autocal_tick(self, winter: bool) -> bool:
        """A las 00:07, 06:07, 12:07 y 18:07 (como el YAML original), con la curva propia activada."""
        local = dt_util.now()
        if local.minute != 7 or local.hour % 6 != 0:
            return False
        slot = (local.date(), local.hour)
        if slot == self._autocal_slot:
            return False
        self._autocal_slot = slot
        if not (winter and self._gate("curve_autocal") and self._gate("curve_enabled")):
            return False
        changed, steps = False, {}
        for z in self.cfg["zones"]:
            cur = self._learn_of(z["name"])
            if cur.slope is None:  # primera vez: parte de la curva que la zona ya tenía
                base_s = self._value(z.get("slope")) if z.get("slope") else z.get("slope_value", 0.6)
                base_o = self._value(z.get("offset")) if z.get("offset") else z.get("offset_value", 0.0)
                cur = learning.init_curve(cur, 0.6 if base_s is None else base_s, 0.0 if base_o is None else base_o)
                self.learn[z["name"]] = cur
                changed = True
            nxt, moved = learning.autocalibrate(cur, self._in_schedule(z))
            if moved:
                self.learn[z["name"]] = nxt
                steps[z["name"]] = {"slope": [cur.slope, nxt.slope], "offset": [cur.offset, nxt.offset], "err": cur.err_ema}
                changed = True
        if steps:
            self.last_autocal = {"ts": time.time(), "zones": steps}
        return changed

    def _setpoint_changed(self, eid: str, old, new) -> None:
        """Una subida de consigna en invierno empieza a medir cuánto tarda la zona en alcanzarla."""
        if self.cfg["mode"] != "shadow" or old is None or new is None or old.state in BAD or new.state in BAD or not self.learning_enabled() or not self._winter():
            return
        attr = "temperature" if eid.startswith("climate.") else None
        try:
            before = float(old.attributes.get(attr) if attr else old.state)
            after = float(new.attributes.get(attr) if attr else new.state)
        except (TypeError, ValueError):
            return
        if not (math.isfinite(before) and math.isfinite(after)) or after <= before:
            return
        now, changed = time.time(), False
        for z in self.cfg["zones"]:
            if z["setpoint"] != eid:
                continue
            temp = self._value(z["temp"], "current_temperature")
            if temp is None:
                continue
            cur = self._learn_of(z["name"])
            nxt = learning.inertia_start(cur, temp, after, now)
            if nxt != cur:
                self.learn[z["name"]] = nxt
                changed = True
        if changed:
            self._store.async_delay_save(self._data, 10)

    _HELPER_FIELDS = (("overshoot", "overshoot"), ("lag_min", "lag"), ("ramp_up", "ramp_up"), ("ramp_down", "ramp_down"), ("cycles", "cycles"),
                      ("err_ema", "err_ema"), ("slope", "slope"), ("offset", "offset"), ("inertia_hs", "inertia"))

    def learning_status(self) -> dict[str, Any]:
        zones = {}
        for z in self.cfg["zones"]:
            helpers = {k: v for k, f in self._HELPER_FIELDS if (v := self._value(z.get(f))) is not None}
            zones[z["name"]] = {"learned": self._learn_of(z["name"]).to_dict(), "helpers": helpers,
                                "uses": {k: ("entity" if z.get(f) else "own") for k, f in (self._HELPER_FIELDS[:3] + self._HELPER_FIELDS[6:8])}}
        return {"enabled": self.learning_enabled(), "can_run": bool(self.cfg["roles"].get("zone_call")), "zones": zones,
                "autocal": {"enabled": self._gate("curve_autocal") and self._gate("curve_enabled"), "last": self.last_autocal}}

    async def async_import_learning(self) -> dict[str, list[str]]:
        """Copia a Casa Panel lo que tus automatizaciones ya han aprendido (los helpers enlazados), para no empezar de cero."""
        done: dict[str, list[str]] = {}
        for z in self.cfg["zones"]:
            got = {k: v for k, f in self._HELPER_FIELDS if (v := self._value(z.get(f))) is not None}
            if got:
                self.learn[z["name"]] = learning.ZoneLearn.from_dict({**self._learn_of(z["name"]).to_dict(), **got})
                done[z["name"]] = sorted(got)
        await self._store.async_save(self._data())
        return done

    def _data(self) -> dict[str, Any]:
        return {"config": self.cfg, "stats": self.stats.dump(), "rev": self.rev, "learning": {k: v.to_dict() for k, v in self.learn.items()},
                "active_log": list(self.gov.log), "savings": self.savings, "cop": self.cop, "model_state": self.models}

    async def async_set_config(self, cfg: dict[str, Any], base_rev: int | None = None) -> None:
        """Guarda la configuración. Con `base_rev` se rechaza si otra sesión la ha cambiado desde que se abrió el formulario."""
        if base_rev is not None and base_rev != self.rev:
            raise StaleConfig("La configuración ha cambiado desde que abriste esta pantalla (otra sesión la guardó). "
                              "Recarga los valores actuales antes de guardar para no pisar ese cambio.")
        new = await self.hass.async_add_executor_job(validate_config, cfg)
        if base_rev is not None and base_rev != self.rev:  # otro guardado se coló mientras se validaba
            raise StaleConfig("La configuración ha cambiado mientras guardabas. Recarga los valores actuales e inténtalo de nuevo.")
        self.rev += 1
        self._disarm("la configuración de calefacción cambió")
        self.cfg = new
        self.stats = Stats()
        self.last = self.last_cmp = None
        await self.hass.async_add_executor_job(self._apply_profile)
        await self._store.async_save(self._data())
        self._listen()

    # ---- modo activo (único sitio que escribe en la máquina) ----
    def _disarm(self, reason: str, auto: bool = False) -> None:
        if self.gov.disarm(reason, time.time(), auto):
            _LOGGER.warning("Calefacción activa: vuelve a sombra (%s)", reason)
            self._store.async_delay_save(self._data, 5)

    def _season_limits(self, winter: bool) -> tuple[float, float]:
        p = self.params
        return (p.supply_min_winter, p.supply_max_winter) if winter else (p.supply_min_summer, p.supply_max_summer)

    def _mode_ok(self, winter: bool) -> bool | None:
        """¿El modo de la máquina (calefacción o refrigeración) es el de la estación? None si no hay un selector de modo enlazado."""
        ent = self.cfg["roles"].get("mode")
        if not ent:
            return None
        want = (((self.profile or {}).get("roles") or {}).get("mode") or {}).get("options", {}).get("heat" if winter else "cool")
        if not want:
            return None
        st = self._get(ent)[0]
        return False if st in BAD else str(st).strip().casefold() == str(want).strip().casefold()

    def _active_step(self, res: dict[str, Any]) -> None:
        ent = self.cfg["roles"].get("supply_setpoint")
        attrs = self._get(ent)[1] if ent else {}
        lo, hi, step = active.write_limits(*self._season_limits(res["winter"]), attrs)
        act = self.gov.step(now=res["ts"], valid=res["valid"], would=res["would"], actual=res["actual"]["supply"], machine_on=res["actual"]["machine_on"],
                            mode_ok=self._mode_ok(res["winter"]), lo=lo, hi=hi, step=step)
        if act is None:
            return
        self._store.async_delay_save(self._data, 5)
        if act.kind == "disarm":
            _LOGGER.warning("Calefacción activa: vuelve a sombra (%s)", act.reason)
        elif ent and act.value is not None:
            self.hass.async_create_task(self._async_write(ent, act.value))

    async def _async_write(self, entity: str, value: float) -> None:
        try:
            await active.async_write(self.hass, entity, value)
        except Exception as err:  # noqa: BLE001 - cualquier fallo al escribir deja el control en sombra
            _LOGGER.error("No se pudo escribir la consigna de impulsión en %s: %s", entity, err)
            self._disarm(f"falló la escritura de la consigna de impulsión: {err}", auto=True)

    def active_status(self) -> dict[str, Any]:
        ent = self.cfg["roles"].get("supply_setpoint")
        blockers, warnings = active.prerequisites(self.cfg, self.profile["status"] if self.profile else None, self.last, self._get(ent)[0] if ent else None)
        gaps = active.readiness(self.stats.as_dict())
        return {**self.gov.public(), "blockers": blockers, "warnings": warnings, "gaps": gaps,
                "can_arm": not blockers and not gaps, "can_force": not blockers and bool(gaps),
                "thresholds": {"cycles": active.MIN_CYCLES, "machine_agree": active.MIN_MACHINE_AGREE, "supply_cycles": active.MIN_SUPPLY_CYCLES,
                               "supply_agree": active.MIN_SUPPLY_AGREE, "max_jump": list(active.MAX_JUMP_RANGE)}}

    async def async_arm(self, max_jump: float | None = None, force: bool = False) -> dict[str, Any]:
        """Arma el modo activo. Sin evidencia suficiente solo con `force`; con un impedimento, nunca."""
        st = self.active_status()
        if st["blockers"]:
            raise active.ActiveError(st["blockers"])
        if st["gaps"] and not force:
            raise active.ActiveError(st["gaps"], needs_force=True)
        self.gov.arm(time.time(), max_jump, forced=bool(st["gaps"]))
        _LOGGER.warning("Calefacción activa armada (salto máximo %s °C, forzada: %s)", self.gov.max_jump, bool(st["gaps"]))
        await self._store.async_save(self._data())
        return self.active_status()

    async def async_disarm(self) -> dict[str, Any]:
        self._disarm("parada manual")
        await self._store.async_save(self._data())
        return self.active_status()

    async def async_reset_stats(self) -> None:
        self.stats = Stats()
        await self._store.async_save(self._data())

    def status(self) -> dict[str, Any]:
        prof = self.profile
        caps = profile.capabilities(prof, {"roles": self.cfg["roles"]}) if prof else {}
        return {
            "config": self.cfg, "profile_status": prof["status"] if prof else None, "profile_name": prof["name"] if prof else None,
            "capabilities": caps, "last": self.last, "compare": self.last_cmp, "stats": self.stats.as_dict(), "rev": self.rev,
            "learning": self.learning_status(), "active": self.active_status(), "forecast": self.forecast_status(), "model": self.model_status(),
            "savings": self.savings_status(), "cop": self.cop_status(),
        }

    async def async_close(self) -> None:
        self._disarm("Home Assistant se para o la integración se recarga")
        self._stop_listening()
        await self._store.async_save(self._data())
