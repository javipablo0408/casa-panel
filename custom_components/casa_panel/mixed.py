"""Termostato mixto: una sola temperatura y consigna que gobiernan varios equipos a la vez.

Un termostato mixto tiene una o varias sondas, una consigna de calor y otra de frío, y hasta cuatro equipos:

- Suelo radiante (calor y frío), radiadores (calor) y fancoil (calor, frío y solo ventilador).
- Cada equipo tiene su propio interruptor, su propio modo y sus propias válvulas: una sola para los dos
  modos (instalación a dos tubos) o una por modo (a cuatro tubos).
- El fancoil puede llevar un ventilador con velocidades. Hay seis formas de conectarlo, porque cada instalación lo
  hace distinto: un relé por velocidad, un solo relé encendido/apagado, una entidad `select`, una `number`, una `fan`
  o un `climate` con modos de ventilador. El valor «auto» lo elige el panel según lo lejos que esté la temperatura
  de la consigna, o lo hace el propio equipo si tiene un «auto» nativo.

Todo lo que decide es puro (sin Home Assistant) y se prueba aparte: validar, traducir una velocidad en órdenes y
leer la velocidad actual a partir del estado de las entidades. La entidad (climate_mixed.py) solo ejecuta el plan.
"""
from __future__ import annotations

import asyncio
import math
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from . import dewpoint, engine
from .const import DOMAIN

Action = tuple[str, str, dict[str, Any]]
StateFn = Callable[[str], Any]   # entity_id → (estado, atributos) o None

MIXED_KEY = f"{DOMAIN}_mixed"          # hass.data: id → entidad, para que el panel pueda mandarle órdenes
MAX_EQUIPMENT = 4
MAX_SPEEDS = 5
SPEED_KEYS = tuple(str(i) for i in range(1, MAX_SPEEDS + 1))
BINARY_DOMAINS = ("switch", "input_boolean", "light")
VALVE_DOMAINS = (*BINARY_DOMAINS, "valve")
FAN_TYPES = ("none", "relays", "switch", "select", "number", "fan", "climate")
ON_STATES = ("on", "open", "opening")
UNREACHABLE = ("unavailable", "unknown")
TEMPERATURE_UNITS = ("°C", "°F", "K")
STEPS = ("0.1", "0.5", "1")
ENTITY = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
ID = re.compile(r"^[a-z0-9_]{1,16}$")
MODE_NAMES = {"heat": "calefacción", "cool": "refrigeración", "fan_only": "solo ventilador"}

# Valores de partida por tipo de equipo: modes · tol: tolerancia (°) · cycle: ciclo mínimo (s) · fan: admite ventilador con velocidades
# · dew: se protege por defecto contra condensación al refrigerar (el suelo; el fancoil lleva bandeja de condensados)
EQUIPMENT: dict[str, dict[str, Any]] = {
    "floor": {"label": "Suelo radiante", "modes": ["heat", "cool"], "tol": 0.5, "cycle": 600, "fan": False, "dew": True},
    "radiator": {"label": "Radiadores", "modes": ["heat"], "tol": 0.3, "cycle": 180, "fan": False},
    "fancoil": {"label": "Fancoil", "modes": ["heat", "cool", "fan_only"], "tol": 0.5, "cycle": 180, "fan": True},
}


class MixedError(Exception):
    """Error que se puede mostrar tal cual al instalador."""


# ----------------------------------------------------------------------------- utilidades
def _num(v: Any) -> float | None:
    if isinstance(v, bool) or v in (None, "", "unknown", "unavailable"):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _is_on(s: Any) -> bool:
    return s is not None and s[0] in ON_STATES


def _gone(s: Any) -> bool:
    return s is None or s[0] in UNREACHABLE


def binary_action(entity: str, on: bool) -> Action:
    """Encender o apagar una salida de dos estados. Las válvulas de Home Assistant se abren y se cierran."""
    if entity.split(".")[0] == "valve":
        return ("valve", "open_valve" if on else "close_valve", {"entity_id": entity})
    return ("homeassistant", "turn_on" if on else "turn_off", {"entity_id": entity})


def _consecutive(keys: list[str]) -> bool:
    return sorted(keys, key=int) == [str(i) for i in range(1, len(keys) + 1)]


# ----------------------------------------------------------------------------- ventilador con velocidades
def speed_keys(fan: dict[str, Any]) -> list[str]:
    """Velocidades numéricas del ventilador, de menor a mayor."""
    t = fan.get("type", "none")
    if t == "none":
        return []
    if t == "relays":
        return sorted(fan["relays"], key=int)
    if t == "switch":
        return ["1"]
    if t == "fan" and not fan.get("map"):
        return [str(i) for i in range(1, int(fan.get("speeds", 3)) + 1)]
    return sorted((k for k in fan.get("map", {}) if k in SPEED_KEYS), key=int)


def ui_speeds(fan: dict[str, Any]) -> list[str]:
    """Lo que ofrece el panel: apagado, automático y cada velocidad."""
    keys = speed_keys(fan)
    return ["off", "auto", *keys] if keys else []


def native_auto(fan: dict[str, Any]) -> bool:
    """¿El propio equipo tiene un «auto»? Entonces se le manda y no se calcula en el panel."""
    return "auto" in fan.get("map", {})


def auto_speed(keys: list[str], error: float, band: float = 1.0) -> str:
    """Velocidad según lo lejos que está la temperatura de la consigna: una por cada «banda» de error, sin pasarse de la última."""
    idx = min(len(keys) - 1, int(abs(error) // band))
    return keys[max(0, idx)]


def fan_percentage(fan: dict[str, Any], speed: str) -> int:
    n = max(1, int(fan.get("speeds", 3)))
    return round(100 * int(speed) / n)


def fan_entities(fan: dict[str, Any]) -> list[str]:
    t = fan.get("type", "none")
    if t == "none":
        return []
    if t == "relays":
        return list(fan["relays"].values())
    return [fan["entity"]]


def fan_actions(fan: dict[str, Any], speed: str, st: StateFn) -> list[Action]:
    """Órdenes que faltan para dejar el ventilador en `speed` («off», «1»…, o «auto» si es nativo). Vacío si ya está así."""
    t = fan.get("type", "none")
    if t == "none":
        return []
    if speed != "off" and speed not in speed_keys(fan) and not (speed == "auto" and native_auto(fan)):
        raise ValueError(f"velocidad {speed!r} no disponible")
    if t == "relays":
        relays = fan["relays"]
        want = relays.get(speed) if speed != "off" else None
        acts = [binary_action(e, False) for k, e in relays.items() if e != want and _is_on(st(e))]   # primero se sueltan los demás: nunca dos a la vez
        if want and not _is_on(st(want)):
            acts.append(binary_action(want, True))
        return acts
    e = fan["entity"]
    s = st(e)
    if t == "switch":
        on = speed != "off"
        return [] if _is_on(s) == on else [binary_action(e, on)]
    if t == "select":
        opt = fan["map"][speed]
        return [] if s is not None and s[0] == opt else [("select", "select_option", {"entity_id": e, "option": opt})]
    if t == "number":
        v = fan["map"][speed]
        cur = _num(s[0]) if s is not None else None
        return [] if cur is not None and abs(cur - v) < 1e-6 else [("number", "set_value", {"entity_id": e, "value": v})]
    if t == "climate":
        mode = fan["map"][speed]
        return [] if s is not None and s[1].get("fan_mode") == mode else [("climate", "set_fan_mode", {"entity_id": e, "fan_mode": mode})]
    # fan
    if speed == "off":
        return [("fan", "turn_off", {"entity_id": e})] if _is_on(s) else []
    if fan.get("map"):
        preset = fan["map"][speed]
        return [] if _is_on(s) and s[1].get("preset_mode") == preset else [("fan", "set_preset_mode", {"entity_id": e, "preset_mode": preset})]
    pct = fan_percentage(fan, speed)
    cur = _num(s[1].get("percentage")) if s is not None else None
    tol = (_num(s[1].get("percentage_step")) or 1) / 2 if s is not None else 0.5
    return [] if _is_on(s) and cur is not None and abs(cur - pct) <= tol else [("fan", "set_percentage", {"entity_id": e, "percentage": pct})]


def read_speed(fan: dict[str, Any], st: StateFn) -> str | None:
    """Velocidad actual según el estado real de las entidades («off», «1»…, «auto» nativo) o None si no encaja con ninguna."""
    t = fan.get("type", "none")
    if t == "none":
        return None
    if t == "relays":
        for k in sorted(fan["relays"], key=int):
            if _is_on(st(fan["relays"][k])):
                return k
        return "off"
    s = st(fan["entity"])
    if s is None or s[0] in UNREACHABLE:
        return None
    if t == "switch":
        return "1" if _is_on(s) else "off"
    inv = {str(v): k for k, v in fan.get("map", {}).items()}
    if t == "select":
        return inv.get(s[0])
    if t == "climate":
        return inv.get(str(s[1].get("fan_mode")))
    if t == "number":
        cur = _num(s[0])
        if cur is None:
            return None
        return next((k for k, v in fan["map"].items() if abs(v - cur) < 1e-6), None)
    # fan
    if not _is_on(s):
        return "off"
    if fan.get("map"):
        return inv.get(str(s[1].get("preset_mode")))
    cur = _num(s[1].get("percentage"))
    if cur is None:
        return None
    tol = (_num(s[1].get("percentage_step")) or 1) / 2 + 0.5
    return next((k for k in speed_keys(fan) if abs(fan_percentage(fan, k) - cur) <= tol), None)


# ----------------------------------------------------------------------------- validación
def _entity(st: StateFn, eid: Any, domains: tuple[str, ...], what: str) -> str:
    if not isinstance(eid, str) or not ENTITY.match(eid) or eid.split(".")[0] not in domains:
        raise MixedError(f"{what}: «{eid}» no es una entidad válida ({', '.join(domains)})")
    if st(eid) is None:
        raise MixedError(f"{what}: no existe la entidad {eid}")
    return eid


def _map_keys(m: Any, what: str, need_off: bool) -> list[str]:
    if not isinstance(m, dict) or not m:
        raise MixedError(f"{what}: indica qué valor corresponde a cada velocidad")
    for k in m:
        if k not in ("off", "auto", *SPEED_KEYS):
            raise MixedError(f"{what}: velocidad «{k}» no válida")
    if need_off and "off" not in m:
        raise MixedError(f"{what}: indica qué valor significa «apagado»")
    nums = [k for k in m if k in SPEED_KEYS]
    if not nums:
        raise MixedError(f"{what}: indica al menos una velocidad")
    if not _consecutive(nums):
        raise MixedError(f"{what}: las velocidades deben ser 1, 2, 3… sin saltos")
    return nums


def validate_fan(raw: Any, st: StateFn, what: str) -> dict[str, Any]:
    raw = raw or {}
    if not isinstance(raw, dict):
        raise MixedError(f"{what}: configuración del ventilador no válida")
    t = raw.get("type") or "none"
    if t not in FAN_TYPES:
        raise MixedError(f"{what}: tipo de control del ventilador desconocido")
    if t == "none":
        return {"type": "none"}
    band = raw.get("auto_band", 1.0)
    if isinstance(band, bool) or not isinstance(band, (int, float)) or not 0.2 <= band <= 5:
        raise MixedError(f"{what}: la banda del modo automático debe estar entre 0,2 y 5 °C")
    out: dict[str, Any] = {"type": t, "auto_band": float(band)}
    if t == "relays":
        relays = raw.get("relays")
        if not isinstance(relays, dict) or not 1 <= len(relays) <= MAX_SPEEDS:
            raise MixedError(f"{what}: elige entre 1 y {MAX_SPEEDS} relés, uno por velocidad")
        clean = {}
        for k, e in relays.items():
            if k not in SPEED_KEYS:
                raise MixedError(f"{what}: velocidad «{k}» no válida")
            clean[k] = _entity(st, e, BINARY_DOMAINS, f"{what}, velocidad {k}")
        if not _consecutive(list(clean)):
            raise MixedError(f"{what}: las velocidades deben ser 1, 2, 3… sin saltos")
        if len(set(clean.values())) != len(clean):
            raise MixedError(f"{what}: un mismo relé no puede servir para dos velocidades")
        out["relays"] = {k: clean[k] for k in sorted(clean, key=int)}
        return out
    if t == "switch":
        out["entity"] = _entity(st, raw.get("entity"), BINARY_DOMAINS, what)
        return out
    if t == "fan":
        e = _entity(st, raw.get("entity"), ("fan",), what)
        out["entity"] = e
        attrs = st(e)[1]
        m = raw.get("map")
        if m:
            nums = _map_keys(m, what, need_off=False)
            if "off" in m:
                raise MixedError(f"{what}: con modos predefinidos el apagado se hace con turn_off, quita «off»")
            presets = attrs.get("preset_modes") or []
            clean = {}
            for k, v in m.items():
                if not isinstance(v, str) or not v or (presets and v not in presets):
                    raise MixedError(f"{what}: «{v}» no es un modo predefinido de {e}")
                clean[k] = v
            if len(set(clean.values())) != len(clean):
                raise MixedError(f"{what}: dos velocidades no pueden tener el mismo modo")
            out["map"] = {k: clean[k] for k in (*sorted(nums, key=int), *(["auto"] if "auto" in clean else []))}
            out["speeds"] = len(nums)
        else:
            n = raw.get("speeds", 3)
            if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MAX_SPEEDS:
                raise MixedError(f"{what}: el número de velocidades debe estar entre 1 y {MAX_SPEEDS}")
            out["speeds"] = n
        return out
    # select, number, climate: tabla velocidad → valor
    domains = {"select": ("select", "input_select"), "number": ("number", "input_number"), "climate": ("climate",)}[t]
    e = _entity(st, raw.get("entity"), domains, what)
    out["entity"] = e
    m = raw.get("map")
    nums = _map_keys(m, what, need_off=True)
    attrs = st(e)[1]
    clean: dict[str, Any] = {}
    for k, v in m.items():
        if t == "number":
            x = _num(v)
            if x is None:
                raise MixedError(f"{what}: los valores de {e} deben ser números")
            lo, hi = _num(attrs.get("min")), _num(attrs.get("max"))
            if (lo is not None and x < lo) or (hi is not None and x > hi):
                raise MixedError(f"{what}: {x:g} está fuera del rango de {e} ({lo:g} a {hi:g})")
            clean[k] = x
        else:
            allowed = attrs.get("options") if t == "select" else attrs.get("fan_modes")
            if not isinstance(v, str) or not v or (allowed and v not in allowed):
                raise MixedError(f"{what}: «{v}» no es una opción de {e}")
            clean[k] = v
    if len(set(clean.values())) != len(clean):
        raise MixedError(f"{what}: dos velocidades no pueden tener el mismo valor (no se sabría leer cuál está activa)")
    out["map"] = {k: clean[k] for k in ("off", *sorted(nums, key=int), *(["auto"] if "auto" in clean else []))}
    return out


def validate(spec: dict[str, Any], st: StateFn) -> dict[str, Any]:
    """Valida un termostato mixto completo y devuelve su configuración limpia. `st(entity_id)` da (estado, atributos) o None."""
    name = str(spec.get("name") or "").strip()
    if not 1 <= len(name) <= 60:
        raise MixedError("Ponle un nombre")
    sensors = list(spec.get("sensors") or [])
    if not 1 <= len(sensors) <= 6:
        raise MixedError("Elige entre 1 y 6 sondas de temperatura")
    if len(set(sensors)) != len(sensors):
        raise MixedError("Hay sondas repetidas")
    for eid in sensors:
        _entity(st, eid, ("sensor",), "Sonda")
        attrs = st(eid)[1] or {}
        dc, unit = attrs.get("device_class"), attrs.get("unit_of_measurement")
        # Las sondas Modbus y de ESPHome en YAML suelen venir sin device_class: valen si miden en °C, °F o K.
        if dc not in (None, "temperature") or (dc is None and unit not in (None, *TEMPERATURE_UNITS)):
            raise MixedError(f"{eid} no es una sonda de temperatura")
    humidity = spec.get("humidity") or None
    if humidity:
        _entity(st, humidity, ("sensor",), "Sonda de humedad")
    try:
        dew = dewpoint.validate(spec.get("dew"), st)
    except ValueError as err:
        raise MixedError(str(err)) from err

    t_min, t_max = _num(spec.get("min_temp", 10)), _num(spec.get("max_temp", 30))
    t_heat, t_cool = _num(spec.get("target_heat", 21)), _num(spec.get("target_cool", 24))
    if None in (t_min, t_max, t_heat, t_cool):
        raise MixedError("Las temperaturas deben ser números")
    step = str(spec.get("step", "0.5"))
    if step not in STEPS:
        raise MixedError("Paso de consigna no válido")
    if t_min >= t_max:
        raise MixedError("La temperatura mínima debe ser menor que la máxima")
    if not (t_min <= t_heat <= t_max and t_min <= t_cool <= t_max):
        raise MixedError("Las consignas iniciales deben estar entre la mínima y la máxima")

    raw_eq = spec.get("equipment")
    if not isinstance(raw_eq, list) or not 1 <= len(raw_eq) <= MAX_EQUIPMENT:
        raise MixedError(f"Añade entre 1 y {MAX_EQUIPMENT} equipos")
    equipment, used, seen_ids = [], {}, set()
    for i, r in enumerate(raw_eq):
        if not isinstance(r, dict):
            raise MixedError("Equipo no válido")
        kind = r.get("kind")
        if kind not in EQUIPMENT:
            raise MixedError("Tipo de equipo desconocido")
        k = EQUIPMENT[kind]
        eq_id = r.get("id") or (kind if kind not in seen_ids else f"{kind}{i + 1}")
        if not isinstance(eq_id, str) or not ID.match(eq_id) or eq_id in seen_ids:
            raise MixedError("Identificador de equipo no válido o repetido")
        seen_ids.add(eq_id)
        ename = str(r.get("name") or k["label"]).strip()[:40] or k["label"]
        what = f"«{ename}»"
        wanted = r.get("modes") or k["modes"]
        modes = [m for m in ("heat", "cool", "fan_only") if m in wanted]
        if not modes:
            raise MixedError(f"{what}: elige al menos un modo")
        bad = [m for m in modes if m not in k["modes"]]
        if bad:
            raise MixedError(f"{what}: {k['label'].lower()} no admite el modo " + ", ".join(MODE_NAMES[m] for m in bad))
        heater, cooler = r.get("heater") or None, r.get("cooler") or None
        for label, e in (("calefacción", heater), ("refrigeración", cooler)):
            if e:
                _entity(st, e, VALVE_DOMAINS, f"{what}, válvula de {label}")
        if "heat" in modes and not (heater or cooler):
            raise MixedError(f"{what}: elige la válvula o el relé de calefacción")
        if "cool" in modes and not (cooler or heater):
            raise MixedError(f"{what}: elige la válvula o el relé de refrigeración (o usa la de calefacción)")
        if cooler and "cool" not in modes:
            raise MixedError(f"{what}: has elegido salida de refrigeración pero no el modo refrigeración")
        if heater and not ({"heat", "cool"} & set(modes)):
            raise MixedError(f"{what}: has elegido salida de calefacción pero no hay modo de calor ni de frío")
        if not k["fan"] and (r.get("fan") or {}).get("type", "none") != "none":
            raise MixedError(f"{what}: {k['label'].lower()} no lleva ventilador")
        fan = validate_fan(r.get("fan"), st, f"{what}, ventilador") if k["fan"] else {"type": "none"}
        if "fan_only" in modes and fan["type"] == "none":
            raise MixedError(f"{what}: para el modo solo ventilador elige cómo se controla el ventilador")
        tol_c, tol_h = _num(r.get("cold_tolerance", k["tol"])), _num(r.get("hot_tolerance", k["tol"]))
        cycle = r.get("min_cycle_s", k["cycle"])
        if tol_c is None or tol_h is None or not (0 <= tol_c <= 5 and 0 <= tol_h <= 5):
            raise MixedError(f"{what}: las tolerancias deben estar entre 0 y 5 °C")
        if isinstance(cycle, bool) or not isinstance(cycle, int) or not 0 <= cycle <= 3600:
            raise MixedError(f"{what}: el ciclo mínimo debe estar entre 0 y 3600 s")
        for e in (heater, cooler, *fan_entities(fan)):
            if e:
                if e in used:
                    raise MixedError(f"{e} se usa en dos sitios ({used[e]} y {what}): cada salida solo puede gobernarla un equipo")
                used[e] = what
        guard = r.get("dew_guard", k.get("dew", False))
        if not isinstance(guard, bool):
            raise MixedError(f"{what}: «proteger contra condensación» debe ser verdadero o falso")
        if guard and "cool" not in modes:
            guard = False            # sin refrigeración no hay nada que proteger
        if guard and dew["enabled"] and not humidity:
            raise MixedError(f"{what}: para refrigerar con este equipo elige la sonda de humedad (protección contra condensación) "
                             "o desactiva la protección en su opción de condensación")
        equipment.append({"id": eq_id, "kind": kind, "name": ename, "modes": modes, "heater": heater, "cooler": cooler,
                          "cold_tolerance": tol_c, "hot_tolerance": tol_h, "min_cycle_s": cycle, "fan": fan, "dew_guard": guard})
    return {"name": name, "sensors": sensors, "humidity": humidity, "min_temp": t_min, "max_temp": t_max, "step": float(step),
            "target_heat": t_heat, "target_cool": t_cool, "dew": dew, "equipment": equipment}


# ----------------------------------------------------------------------------- control
@dataclass
class EqState:
    on: bool = False
    mode: str = "heat"
    speed: str = "auto"


@dataclass
class Plan:
    actions: list[Action] = field(default_factory=list)
    valve_changed: set[str] = field(default_factory=set)        # equipos cuya válvula acaba de cambiar (reinicia su ciclo mínimo)
    equip: dict[str, dict[str, Any]] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)


def valve_outputs(eq: dict[str, Any]) -> dict[str, str | None]:
    """Válvula de cada modo. Si falta una de calor o de frío se usa la otra (una sola válvula para los dos modos)."""
    heat, cool = eq.get("heater") or eq.get("cooler"), eq.get("cooler") or eq.get("heater")
    return {"heat": heat if "heat" in eq["modes"] else None, "cool": cool if "cool" in eq["modes"] else None}


def all_outputs(item: dict[str, Any]) -> list[str]:
    """Todas las entidades que gobierna un termostato mixto."""
    out: list[str] = []
    for eq in item["equipment"]:
        for e in (eq.get("heater"), eq.get("cooler"), *fan_entities(eq.get("fan") or {})):
            if e and e not in out:
                out.append(e)
    return out


def fan_target(fan: dict[str, Any], chosen: str, mode: str, valve_on: bool, cur: float | None, target: float | None) -> str:
    """Velocidad que debe llevar el ventilador ahora. En calor y frío solo gira con la válvula abierta."""
    keys = speed_keys(fan)
    if mode == "off" or chosen == "off":
        return "off"
    if mode in ("heat", "cool") and not valve_on:
        return "off"
    if chosen != "auto":
        return chosen if chosen in keys else keys[0]
    if native_auto(fan):
        return "auto"
    if mode == "fan_only" or cur is None or target is None:
        return keys[(len(keys) - 1) // 2]
    return auto_speed(keys, cur - target, float(fan.get("auto_band", 1.0)))


def control(item: dict[str, Any], eqs: dict[str, EqState], targets: dict[str, float], cur: float | None, st: StateFn,
            since: dict[str, float | None], name_of: Callable[[str], str] = lambda e: e,
            dew: dewpoint.Verdict | None = None) -> Plan:
    """Decide, equipo a equipo, qué órdenes hacen falta. No toca nada: devuelve el plan.

    `dew` es el veredicto de condensación del termostato: si bloquea, los equipos protegidos (el suelo radiante) no refrigeran
    y cierran su válvula en el acto, sin esperar al ciclo mínimo (cerrar siempre es seguro)."""
    plan = Plan()
    for eq in item["equipment"]:
        s = eqs[eq["id"]]
        mode = s.mode if s.on else "off"
        outs = valve_outputs(eq)
        active = outs.get(mode) if mode in ("heat", "cool") else None
        info: dict[str, Any] = {"valve": None, "action": "off" if mode == "off" else "idle", "fan_now": None, "fan_read": None}
        ename = eq["name"]
        # La válvula del otro modo (o todas si el equipo está apagado o en solo ventilador) nunca debe quedarse abierta.
        for v in dict.fromkeys(o for o in outs.values() if o):
            if v != active and _is_on(st(v)):
                plan.actions.append(binary_action(v, False))
                plan.valve_changed.add(eq["id"])
        valve_on = False
        if active:
            ss = st(active)
            if _gone(ss):
                plan.problems.append(f"{ename}: la salida «{name_of(active)}» no está disponible")
            elif cur is None:
                plan.problems.append(f"{ename}: ninguna sonda da lectura, salida apagada")
                if _is_on(ss):
                    plan.actions.append(binary_action(active, False))
                    plan.valve_changed.add(eq["id"])
            else:
                is_on = _is_on(ss)
                if mode == "cool" and eq.get("dew_guard") and dew is not None and dew.blocked:
                    want = False
                    info["dew"] = True
                    if is_on:
                        plan.actions.append(binary_action(active, False))
                        plan.valve_changed.add(eq["id"])
                    plan.problems.append(f"{ename}: {dew.reason}")
                else:
                    d = engine.decide(mode, cur, targets[mode], eq["cold_tolerance"], eq["hot_tolerance"], is_on, since.get(eq["id"]), eq["min_cycle_s"])
                    want = is_on if d.turn_on is None else d.turn_on
                    if d.turn_on is not None:
                        plan.actions.append(binary_action(active, d.turn_on))
                        plan.valve_changed.add(eq["id"])
                # El ventilador solo gira con la válvula realmente abierta y deja de girar a la vez que se cierra: soplar antes
                # de que llegue el agua daría aire frío en calefacción (o caliente en refrigeración).
                valve_on = is_on and want
                info["valve"] = want
                if want:
                    info["action"] = "heating" if mode == "heat" else "cooling"
        elif mode == "fan_only":
            info["action"] = "fan"
        fan = eq.get("fan") or {"type": "none"}
        if fan["type"] != "none":
            gone = [e for e in fan_entities(fan) if _gone(st(e))]
            if gone:
                if mode != "off":
                    plan.problems.append(f"{ename}: el ventilador «{name_of(gone[0])}» no está disponible")
            else:
                want = fan_target(fan, s.speed, mode, valve_on, cur, targets.get(mode if mode in ("heat", "cool") else "heat"))
                info["fan_now"], info["fan_read"] = want, read_speed(fan, st)
                plan.actions.extend(fan_actions(fan, want, st))
        plan.equip[eq["id"]] = info
    return plan


def shutdown_valves(eq: dict[str, Any], st: StateFn) -> list[Action]:
    """Órdenes para cerrar las válvulas de un equipo (no toca el ventilador: lo gobierna el control)."""
    return [binary_action(v, False) for v in dict.fromkeys(o for o in (eq.get("heater"), eq.get("cooler")) if o) if _is_on(st(v))]


def shutdown_actions(item: dict[str, Any], st: StateFn) -> list[Action]:
    """Órdenes para dejar todo apagado: válvulas y ventiladores. Se usa al borrar un termostato."""
    acts: list[Action] = []
    for eq in item["equipment"]:
        for v in dict.fromkeys(o for o in (eq.get("heater"), eq.get("cooler")) if o):
            if _is_on(st(v)):
                acts.append(binary_action(v, False))
        fan = eq.get("fan") or {"type": "none"}
        if fan["type"] != "none":
            acts.extend(fan_actions(fan, "off", st))   # select, number y climate llevan siempre su valor de «apagado» (lo exige validate)
    return acts


# ----------------------------------------------------------------------------- alta, edición y baja
def _state_fn(hass) -> StateFn:
    def st(eid: str):
        s = hass.states.get(eid)
        return None if s is None else (s.state, dict(s.attributes))
    return st


async def _wait_entity(hass, item_id: str) -> str:
    from homeassistant.helpers import entity_registry as er  # noqa: PLC0415

    from .climate_mixed import unique_id  # noqa: PLC0415

    reg = er.async_get(hass)
    for _ in range(40):
        eid = reg.async_get_entity_id("climate", DOMAIN, unique_id(item_id))
        if eid:
            return eid
        await asyncio.sleep(0.25)
    raise MixedError("La entidad no ha llegado a crearse")


async def async_create(hass, spec: dict[str, Any]) -> dict[str, Any]:
    """Crea un termostato mixto. Nace con todos sus equipos apagados y sin tocar ninguna salida."""
    from . import virtual  # noqa: PLC0415

    items = await virtual.async_load_items(hass)
    if len(items) >= virtual.MAX_ITEMS:
        raise MixedError("Se ha alcanzado el máximo de termostatos virtuales")
    conf = validate(spec, _state_fn(hass))
    if any(i["name"].casefold() == conf["name"].casefold() for i in items):
        raise MixedError("Ya existe un termostato con ese nombre")
    add = hass.data.get(f"{DOMAIN}_vt_add_entities")
    if add is None:
        raise MixedError("El termostato virtual aún no está listo: reinicia Home Assistant")
    from .climate_mixed import MixedThermostat  # noqa: PLC0415

    item = {"id": uuid.uuid4().hex[:8], "engine": "mixed", "kind": "mixed", **conf}
    add([MixedThermostat(hass, item)])
    item["climate"] = await _wait_entity(hass, item["id"])
    await virtual._save(hass, [*items, item])
    return item


async def async_update(hass, item_id: str, spec: dict[str, Any]) -> dict[str, Any]:
    """Cambia la configuración de un termostato mixto existente sin perder su entidad ni sus estados."""
    from . import virtual  # noqa: PLC0415

    items = await virtual.async_load_items(hass)
    old = next((i for i in items if i["id"] == item_id and i.get("engine") == "mixed"), None)
    if old is None:
        raise MixedError("No existe ese termostato mixto")
    conf = validate(spec, _state_fn(hass))
    if any(i["id"] != item_id and i["name"].casefold() == conf["name"].casefold() for i in items):
        raise MixedError("Ya existe un termostato con ese nombre")
    new = {**old, **conf}
    entity = hass.data.get(MIXED_KEY, {}).get(item_id)
    if entity is not None:
        await entity.async_reconfigure(new)
    await virtual._save(hass, [new if i["id"] == item_id else i for i in items])
    return new
