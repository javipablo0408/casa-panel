"""Perfiles de máquina: el contrato entre el cerebro y cada aerotermia, caldera o relé.

Un perfil es un archivo JSON (carpeta `profiles/`) que dice, para una máquina:
- qué **roles** necesita el cerebro (marcha, modo, consigna de impulsión, sondas…) y cuáles son opcionales,
- sus **límites** (umbrales del depósito, frecuencia de escritura, límites de impulsión…),
- su **estado**: `verified` (comprobado en una instalación real) o `theoretical`.

El cerebro se degrada según los roles que la casa haya enlazado (ver `capabilities`): sin temperatura exterior
usa impulsión fija, sin depósito se salta esa lógica, sin consigna de impulsión solo manda marcha y paro.

Este módulo no depende de Home Assistant y se prueba aparte.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from .brain import Params

PROFILES_DIR = Path(__file__).parent / "profiles"
ENTITY_RE = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")
SLUG_RE = re.compile(r"^[a-z0-9_]{2,40}$")
STATUSES = ("verified", "theoretical")
KINDS = ("heat_pump", "boiler", "generic")
SEASONS = ("heat", "cool")


@dataclass(frozen=True)
class Role:
    label: str
    domains: tuple[str, ...]
    required: bool = False


# Lo que el cerebro sabe usar. Un perfil solo puede relajar la obligatoriedad de un rol opcional (nunca la de `power`).
ROLES: dict[str, Role] = {
    "power": Role("Marcha y paro de la máquina", ("switch", "input_boolean"), required=True),
    "mode": Role("Modo calefacción / refrigeración", ("select",)),
    "supply_setpoint": Role("Consigna de la temperatura de impulsión", ("number",)),
    "eco": Role("Modo eco (verano)", ("switch", "input_boolean")),
    "circulation_pump": Role("Bomba de impulsión", ("switch", "input_boolean")),
    "zone_call": Role("Relé de demanda de zonas", ("switch", "input_boolean")),
    "demand_limit": Role("Límite de demanda de la máquina", ("number",)),
    "outdoor_temp": Role("Temperatura exterior", ("sensor",)),
    "buffer_temp": Role("Temperatura del depósito de inercia", ("sensor",)),
    "water_in": Role("Temperatura de entrada de agua", ("sensor",)),
    "water_out": Role("Temperatura de salida de agua", ("sensor",)),
}

# Límites escalares: clave → (mínimo, máximo, unidad, descripción). El valor por defecto es el de `Params`.
LIMITS: dict[str, tuple[float, float, str, str]] = {
    "buffer_start_winter": (0, 90, "°C", "Invierno: arranca si el depósito está por debajo de esto"),
    "buffer_run_winter": (0, 90, "°C", "Invierno: ya en marcha, sigue mientras el depósito esté por debajo"),
    "buffer_wait_winter": (0, 90, "°C", "Invierno: por encima de esto hay margen para esperar"),
    "buffer_start_summer": (0, 90, "°C", "Verano: arranca si el depósito está por encima de esto"),
    "buffer_run_summer": (0, 90, "°C", "Verano: ya en marcha, sigue mientras el depósito esté por encima"),
    "buffer_wait_summer": (0, 90, "°C", "Verano: por debajo de esto hay margen para esperar"),
    "write_interval_s": (0, 86400, "s", "Tiempo mínimo entre escrituras de la consigna de impulsión"),
    "write_step": (0.1, 5, "°C", "Paso de la consigna de impulsión y diferencia mínima para reescribirla"),
    "restart_block_s": (0, 86400, "s", "Bloqueo de rearranque tras parar con el depósito caliente"),
    "fixed_supply_winter": (0, 90, "°C", "Impulsión en invierno si la curva está desactivada"),
    "fixed_supply_summer": (0, 90, "°C", "Impulsión en verano si la curva está desactivada"),
    "supply_min_winter": (-10, 90, "°C", "Impulsión mínima que se le escribe en invierno"),
    "supply_max_winter": (-10, 90, "°C", "Impulsión máxima que se le escribe en invierno"),
    "supply_min_summer": (-10, 90, "°C", "Impulsión mínima que se le escribe en verano"),
    "supply_max_summer": (-10, 90, "°C", "Impulsión máxima que se le escribe en verano"),
}
DEMAND_KEYS = ("steps", "max", "min", "urgent_bonus", "margin_gain")
_PARAM_FIELDS = {f.name for f in fields(Params)}


class ProfileError(ValueError):
    """Perfil mal formado: el mensaje dice qué falla y dónde."""


def _num(v: Any, where: str, lo: float, hi: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ProfileError(f"{where}: tiene que ser un número")
    if not lo <= v <= hi:
        raise ProfileError(f"{where}: {v} está fuera de {lo}–{hi}")
    return float(v)


def validate(profile: Any) -> dict[str, Any]:
    """Valida un perfil ya leído de JSON y lo devuelve. Lanza ProfileError con el motivo."""
    if not isinstance(profile, dict):
        raise ProfileError("El perfil debe ser un objeto JSON")
    panel_only = profile.get("panel_only") is True
    if "panel_only" in profile and not isinstance(profile["panel_only"], bool):
        raise ProfileError("panel_only: debe ser true o false")
    for key in ("id", "name", "kind", "status", "panel" if panel_only else "roles"):
        if key not in profile:
            raise ProfileError(f"Falta el campo «{key}»")
    if not isinstance(profile["id"], str) or not SLUG_RE.match(profile["id"]):
        raise ProfileError("id: solo minúsculas, números y guion bajo (2–40)")
    if not isinstance(profile["name"], str) or not profile["name"].strip():
        raise ProfileError("name: no puede estar vacío")
    if profile["kind"] not in KINDS:
        raise ProfileError(f"kind: debe ser uno de {', '.join(KINDS)}")
    if profile["status"] not in STATUSES:
        raise ProfileError(f"status: debe ser uno de {', '.join(STATUSES)}")
    if panel_only:   # solo trae la vista de máquina: sin cerebro de calefacción (roles, límites, demanda)
        extra = [k for k in ("roles", "limits", "demand", "modes") if k in profile]
        if extra:
            raise ProfileError(f"Un perfil solo de vista no lleva {', '.join(extra)}")
        return profile
    modes = profile.get("modes", ["heat"])
    if not isinstance(modes, list) or not modes or any(m not in SEASONS for m in modes):
        raise ProfileError("modes: lista con «heat» y/o «cool»")

    roles = profile["roles"]
    if not isinstance(roles, dict):
        raise ProfileError("roles: debe ser un objeto")
    for name, spec in roles.items():
        if name not in ROLES:
            raise ProfileError(f"roles.{name}: rol desconocido (válidos: {', '.join(ROLES)})")
        if not isinstance(spec, dict):
            raise ProfileError(f"roles.{name}: debe ser un objeto")
        if spec.get("optional") and ROLES[name].required:
            raise ProfileError(f"roles.{name}: es obligatorio y no puede ser opcional")
        ex = spec.get("example")
        if ex is not None:
            if not isinstance(ex, str) or not ENTITY_RE.match(ex):
                raise ProfileError(f"roles.{name}.example: no es un entity_id")
            if ex.split(".")[0] not in ROLES[name].domains:
                raise ProfileError(f"roles.{name}.example: «{ex}» no es de un dominio válido para este rol ({', '.join(ROLES[name].domains)})")
        opts = spec.get("options")
        if name == "mode":
            need = [m for m in modes]
            if not isinstance(opts, dict) or any(not isinstance(opts.get(m), str) or not opts[m] for m in need):
                raise ProfileError(f"roles.mode.options: indica el texto de la opción para {', '.join(need)}")
        elif opts is not None:
            raise ProfileError(f"roles.{name}: «options» solo se usa en el rol mode")
    if "power" not in roles:
        raise ProfileError("roles.power: falta el rol de marcha y paro")

    limits = profile.get("limits", {})
    if not isinstance(limits, dict):
        raise ProfileError("limits: debe ser un objeto")
    for key, val in limits.items():
        if key not in LIMITS:
            raise ProfileError(f"limits.{key}: límite desconocido")
        lo, hi, _unit, _d = LIMITS[key]
        _num(val, f"limits.{key}", lo, hi)
    merged = {**{f.name: f.default for f in fields(Params) if f.name in LIMITS}, **limits}
    for season in ("winter", "summer"):
        if merged[f"supply_min_{season}"] >= merged[f"supply_max_{season}"]:
            raise ProfileError(f"limits.supply_min_{season} debe ser menor que supply_max_{season}")
        if not merged[f"supply_min_{season}"] <= merged[f"fixed_supply_{season}"] <= merged[f"supply_max_{season}"]:
            raise ProfileError(f"limits.fixed_supply_{season}: debe estar entre la impulsión mínima y la máxima de {season}")

    demand = profile.get("demand", {})
    if not isinstance(demand, dict) or any(k not in DEMAND_KEYS for k in demand):
        raise ProfileError(f"demand: solo admite {', '.join(DEMAND_KEYS)}")
    for key in ("max", "min", "urgent_bonus", "margin_gain"):
        if key in demand:
            _num(demand[key], f"demand.{key}", 0, 100)
    if demand.get("min", Params.demand_min) > demand.get("max", Params.demand_max):
        raise ProfileError("demand.min no puede superar a demand.max")
    if "steps" in demand:
        steps = demand["steps"]
        if not isinstance(steps, list) or not steps or any(not (isinstance(s, list) and len(s) == 2) for s in steps):
            raise ProfileError("demand.steps: lista de pares [umbral, límite]")
        prev = 0.0
        dmax = demand.get("max", Params.demand_max)
        dmin = demand.get("min", Params.demand_min)
        for thr, val in steps:
            _num(thr, "demand.steps umbral", 0, 1000)
            _num(val, "demand.steps límite", 0, 100)
            if thr <= prev:
                raise ProfileError("demand.steps: los umbrales deben ser crecientes")
            if not dmin <= val <= dmax:
                raise ProfileError("demand.steps: cada límite debe estar entre min y max")
            prev = thr
    return profile


PANEL_TYPES = ("metric", "text", "pill", "choice", "number", "switch", "value", "fault")
PANEL_TONES = ("neutral", "warm", "blue", "accent")
_PANEL_ENTITY_RE = re.compile(r"^(sensor|binary_sensor|number|select|switch)\.[a-z0-9_]{1,80}$")


def _panel_item(item: Any, where: str) -> None:
    if not isinstance(item, dict):
        raise ProfileError(f"{where}: cada elemento debe ser un objeto")
    e, t = item.get("e"), item.get("type", "metric")
    if not isinstance(e, str) or not _PANEL_ENTITY_RE.match(e):
        raise ProfileError(f"{where}: «e» debe ser dominio.sufijo (sensor, binary_sensor, number, select o switch)")
    if t not in PANEL_TYPES:
        raise ProfileError(f"{where}: type debe ser uno de {', '.join(PANEL_TYPES)}")
    dom = e.split(".")[0]
    need = {"pill": ("binary_sensor",), "choice": ("select",), "number": ("number",), "switch": ("switch",)}.get(t)
    if need and dom not in need:
        raise ProfileError(f"{where}: un elemento «{t}» necesita una entidad {need[0]}")
    if not isinstance(item.get("label", ""), str) or len(item.get("label", "")) > 60:
        raise ProfileError(f"{where}: label no válido")
    if item.get("tone", "neutral") not in PANEL_TONES:
        raise ProfileError(f"{where}: tone debe ser uno de {', '.join(PANEL_TONES)}")
    if "dec" in item and (isinstance(item["dec"], bool) or not isinstance(item["dec"], int) or not 0 <= item["dec"] <= 3):
        raise ProfileError(f"{where}: dec debe ser un entero de 0 a 3")
    if t == "choice":
        opts = item.get("options")
        if not isinstance(opts, dict) or not opts or not all(isinstance(k, str) and isinstance(v, str) for k, v in opts.items()):
            raise ProfileError(f"{where}: «choice» necesita options {{valor: etiqueta}}")


def validate_panel(panel: Any) -> dict[str, Any]:
    """Valida el diseño de la vista de máquina que lleva un perfil."""
    if not isinstance(panel, dict):
        raise ProfileError("panel: debe ser un objeto")
    for k in ("nav", "title"):
        if not isinstance(panel.get(k), str) or not 0 < len(panel[k]) <= 40:
            raise ProfileError(f"panel.{k}: texto de 1 a 40 caracteres")
    pre = panel.get("prefix")
    if not isinstance(pre, str) or (pre != "" and not SLUG_RE.match(pre)):
        raise ProfileError("panel.prefix: vacío (ids completos) o solo minúsculas, números y guion bajo (2–40)")
    header = panel.get("header", {})
    if not isinstance(header, dict) or any(not isinstance(v, str) or not _PANEL_ENTITY_RE.match(v) for v in header.values()) or any(k not in ("on", "mode") for k in header):
        raise ProfileError("panel.header: solo «on» y «mode», cada uno una entidad")
    for i, it in enumerate(panel.get("metrics", [])):
        _panel_item(it, f"panel.metrics[{i}]")
    sections = panel.get("sections")
    if not isinstance(sections, list) or not sections or len(sections) > 20:
        raise ProfileError("panel.sections: lista de 1 a 20 secciones")
    total = len(panel.get("metrics", []))
    for si, sec in enumerate(sections):
        w = f"panel.sections[{si}]"
        if not isinstance(sec, dict) or not isinstance(sec.get("title"), str) or not sec["title"] or not isinstance(sec.get("items"), list) or not sec["items"]:
            raise ProfileError(f"{w}: necesita title e items")
        if sec.get("cols", 3) not in (1, 2, 3, 4):
            raise ProfileError(f"{w}: cols debe ser 1, 2, 3 o 4")
        for ii, it in enumerate(sec["items"]):
            _panel_item(it, f"{w}.items[{ii}]")
        total += len(sec["items"])
    if total > 200:
        raise ProfileError("panel: demasiados elementos (máximo 200)")
    return panel


def panels(directory: Path = PROFILES_DIR) -> list[dict[str, str]]:
    """Perfiles que traen vista de máquina."""
    out = []
    for path in sorted(directory.glob("*.json")):
        try:
            prof = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(prof, dict) and "panel" in prof:
                validate_panel(prof["panel"])
                out.append({"id": str(prof["id"]), "name": str(prof["name"]), "prefix": prof["panel"]["prefix"], "nav": prof["panel"]["nav"]})
        except (OSError, json.JSONDecodeError, ProfileError, KeyError):
            continue
    return out


def params_from_profile(profile: dict[str, Any]) -> Params:
    """Construye los parámetros del cerebro: los valores por omisión con lo que el perfil redefine."""
    validate(profile)
    kw: dict[str, Any] = {k: float(v) for k, v in profile.get("limits", {}).items()}
    d = profile.get("demand", {})
    if "steps" in d:
        kw["demand_steps"] = tuple((float(t), int(v)) for t, v in d["steps"])
    for src, dst in (("max", "demand_max"), ("min", "demand_min"), ("urgent_bonus", "demand_urgent_bonus"), ("margin_gain", "demand_margin_gain")):
        if src in d:
            kw[dst] = int(d[src])
    assert set(kw) <= _PARAM_FIELDS
    return Params(**kw)


def load(profile_id: str, directory: Path = PROFILES_DIR) -> dict[str, Any]:
    if not SLUG_RE.match(profile_id):
        raise ProfileError("id de perfil no válido")
    path = directory / f"{profile_id}.json"
    if not path.is_file():
        raise ProfileError(f"No existe el perfil «{profile_id}»")
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise ProfileError(f"{path.name}: JSON no válido ({err.msg}, línea {err.lineno})") from err
    validate(profile)
    if profile["id"] != profile_id:
        raise ProfileError(f"{path.name}: el id del archivo no coincide con «{profile['id']}»")
    if "panel" in profile:
        validate_panel(profile["panel"])
    return profile


def available(directory: Path = PROFILES_DIR) -> list[dict[str, str]]:
    """Perfiles instalados, con su estado, para el asistente de mapeo."""
    out = []
    for path in sorted(directory.glob("*.json")):
        p = load(path.stem, directory)
        if p.get("panel_only"):
            continue   # solo traen vista de máquina: no sirven para el cerebro de calefacción
        out.append({"id": p["id"], "name": p["name"], "kind": p["kind"], "status": p["status"], "notes": p.get("notes", ""),
                    "roles": {r: {"optional": bool(spec.get("optional")), "example": spec.get("example", "")} for r, spec in p["roles"].items()}})
    return out


def check_mapping(profile: dict[str, Any], mapping: dict[str, Any]) -> list[str]:
    """Comprueba el mapeo de una casa (rol → entity_id) contra el perfil. Devuelve los problemas; vacío = válido."""
    problems: list[str] = []
    roles = mapping.get("roles") if isinstance(mapping, dict) else None
    if not isinstance(roles, dict):
        return ["El mapeo debe incluir «roles»"]
    for name, eid in roles.items():
        if name not in ROLES:
            problems.append(f"{name}: rol desconocido")
            continue
        if name not in profile["roles"]:
            problems.append(f"{name}: este perfil no usa ese rol")
            continue
        if not isinstance(eid, str) or not ENTITY_RE.match(eid):
            problems.append(f"{name}: «{eid}» no es un entity_id")
        elif eid.split(".")[0] not in ROLES[name].domains:
            problems.append(f"{name}: «{eid}» debe ser de tipo {' o '.join(ROLES[name].domains)}")
    for name, spec in profile["roles"].items():
        if not spec.get("optional") and name not in roles:
            problems.append(f"{name}: falta («{ROLES[name].label}»)")
    chosen = [e for e in roles.values() if isinstance(e, str)]
    if len(set(chosen)) != len(chosen):
        problems.append("Una misma entidad no puede ocupar dos roles")
    return problems


def capabilities(profile: dict[str, Any], mapping: dict[str, Any]) -> dict[str, bool]:
    """Qué partes del cerebro quedan activas con los roles enlazados (lo demás se degrada o se omite)."""
    mapped = set((mapping.get("roles") or {}))
    return {
        "weather_curve": "outdoor_temp" in mapped and "supply_setpoint" in mapped,
        "buffer_logic": "buffer_temp" in mapped,
        "write_supply": "supply_setpoint" in mapped,
        "season_mode": "mode" in mapped and len(profile.get("modes", ["heat"])) > 1,
        "eco": "eco" in mapped,
        "pump": "circulation_pump" in mapped,
        "zone_call": "zone_call" in mapped,
        "demand_limit": "demand_limit" in mapped,
    }
