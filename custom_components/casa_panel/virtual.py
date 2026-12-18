"""Termostatos virtuales: una o varias sondas de temperatura gobiernan una o varias salidas.

Cuatro tipos de instalación, cada uno con los modos que le corresponden:
- Radiadores: calefacción.
- Suelo radiante: calefacción y refrigeración.
- Fancoil: calefacción, refrigeración y ventilador (el ventilador tiene su propia salida).
- Aire acondicionado: calefacción y refrigeración.

La lógica de control vive en engine.py (pura) y climate.py (la entidad). Aquí solo se valida, se
guarda lo creado en un almacén propio (que el navegador no puede escribir) y se da de alta o baja la
entidad. Casa Panel únicamente borra lo que él mismo creó. El termostato nace apagado.

Los termostatos creados con la versión 0.5.x (termostato genérico de HA) se siguen listando y se
pueden eliminar; los nuevos ya no usan ese componente porque solo admite un modo.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

STORE_KEY = f"{DOMAIN}.virtual_thermostats"
MAX_ITEMS = 50
LEGACY_THERMOSTAT = "generic_thermostat"
LEGACY_HELPER = "min_max"
OUTPUT_DOMAINS = ("switch", "fan", "input_boolean")
ALL_MODES = ("heat", "cool", "fan_only")
MODE_NAMES = {"heat": "calefacción", "cool": "refrigeración", "fan_only": "ventilador"}

# Modos permitidos y valores de partida por tipo (todo editable al crear):
#   modes: los que ofrece · tol: tolerancia (°) · cycle: ciclo mínimo (s) · min/max: rango · heat/cool: consignas iniciales
KINDS: dict[str, dict[str, Any]] = {
    "radiator": {"modes": ["heat"], "tol": 0.3, "cycle": 180, "min": 7, "max": 30, "heat": 21.0, "cool": 24.0},
    "floor": {"modes": ["heat", "cool"], "tol": 0.5, "cycle": 600, "min": 10, "max": 30, "heat": 21.0, "cool": 24.0},
    "fancoil": {"modes": ["heat", "cool", "fan_only"], "tol": 0.5, "cycle": 180, "min": 16, "max": 30, "heat": 22.0, "cool": 24.0},
    "ac": {"modes": ["heat", "cool"], "tol": 0.5, "cycle": 300, "min": 16, "max": 30, "heat": 21.0, "cool": 24.0},
}
STEPS = ("0.1", "0.5", "1")
TEMPERATURE_UNITS = ("°C", "°F", "K")


class VirtualError(Exception):
    """Error que se puede mostrar tal cual al instalador."""


def _store(hass: HomeAssistant) -> Store:
    return hass.data.setdefault(f"{DOMAIN}_vt_store", Store(hass, 1, STORE_KEY))


async def _load(hass: HomeAssistant) -> list[dict[str, Any]]:
    data = await _store(hass).async_load()
    return list((data or {}).get("items", []))


async def async_load_items(hass: HomeAssistant) -> list[dict[str, Any]]:
    return await _load(hass)


async def _save(hass: HomeAssistant, items: list[dict[str, Any]]) -> None:
    await _store(hass).async_save({"items": items})


def _check_sources(hass: HomeAssistant, outputs: list[str], sensors: list[str]) -> None:
    if len(set(sensors)) != len(sensors):
        raise VirtualError("Hay sondas repetidas")
    for eid in [*outputs, *sensors]:
        if hass.states.get(eid) is None:
            raise VirtualError(f"No existe la entidad {eid}")
    for eid in sensors:
        attrs = hass.states.get(eid).attributes or {}
        dc, unit = attrs.get("device_class"), attrs.get("unit_of_measurement")
        # Las sondas Modbus y de ESPHome en YAML suelen venir sin device_class: valen si miden en °C, °F o K.
        if dc not in (None, "temperature") or (dc is None and unit not in (None, *TEMPERATURE_UNITS)):
            raise VirtualError(f"{eid} no es una sonda de temperatura")


def _resolve(spec: dict[str, Any]) -> dict[str, Any]:
    """Aplica los valores del tipo y valida el conjunto. No toca Home Assistant."""
    kind = spec.get("kind") or "radiator"
    if kind not in KINDS:
        raise VirtualError("Tipo de instalación desconocido")
    k = KINDS[kind]
    wanted = spec.get("modes") or k["modes"]
    modes = [m for m in ALL_MODES if m in wanted]
    if not modes:
        raise VirtualError("Elige al menos un modo")
    bad = [m for m in modes if m not in k["modes"]]
    if bad:
        raise VirtualError("Este tipo de instalación no admite el modo " + ", ".join(MODE_NAMES[m] for m in bad))

    heater, cooler, fan = spec.get("heater") or None, spec.get("cooler") or None, spec.get("fan") or None
    if "fan_only" in modes and not fan:
        raise VirtualError("Para el modo ventilador elige la salida del ventilador")
    if fan and "fan_only" not in modes:
        raise VirtualError("Has elegido salida de ventilador pero no el modo ventilador")
    if "heat" in modes and not (heater or cooler):
        raise VirtualError("Elige la salida de calefacción")
    if "cool" in modes and not (cooler or heater):
        raise VirtualError("Elige la salida de refrigeración (o usa la de calefacción)")
    if cooler and "cool" not in modes:
        raise VirtualError("Has elegido salida de refrigeración pero no el modo refrigeración")
    if heater and "heat" not in modes and "cool" not in modes:
        raise VirtualError("Has elegido salida de calefacción pero no el modo calefacción")
    if fan and fan in (heater, cooler):
        raise VirtualError("El ventilador debe ser una salida distinta de la de calor y frío")

    t_min, t_max = float(spec.get("min_temp", k["min"])), float(spec.get("max_temp", k["max"]))
    t_heat = float(spec["target_heat"]) if spec.get("target_heat") is not None else k["heat"]
    t_cool = float(spec["target_cool"]) if spec.get("target_cool") is not None else k["cool"]
    step = str(spec.get("step", "0.5"))
    if step not in STEPS:
        raise VirtualError("Paso de consigna no válido")
    if t_min >= t_max:
        raise VirtualError("La temperatura mínima debe ser menor que la máxima")
    if not (t_min <= t_heat <= t_max and t_min <= t_cool <= t_max):
        raise VirtualError("La consigna inicial debe estar entre la mínima y la máxima")
    return {
        "kind": kind, "modes": modes, "heater": heater, "cooler": cooler, "fan": fan,
        "cold_tolerance": float(spec.get("cold_tolerance", k["tol"])),
        "hot_tolerance": float(spec.get("hot_tolerance", k["tol"])),
        "min_cycle_s": int(spec["min_cycle_s"]) if "min_cycle_s" in spec else k["cycle"],
        "min_temp": t_min, "max_temp": t_max, "step": float(step),
        "target_heat": t_heat, "target_cool": t_cool,
    }


def _dew_conf(hass: HomeAssistant, spec: dict[str, Any], conf: dict[str, Any]) -> dict[str, Any]:
    """Protección contra condensación: solo el suelo radiante que refrigera la necesita (humedad obligatoria salvo que se desactive)."""
    from . import dewpoint

    humidity = spec.get("humidity") or None
    if humidity:
        st = hass.states.get(humidity)
        if st is None:
            raise VirtualError(f"No existe la entidad {humidity}")
        if humidity.split(".")[0] != "sensor":
            raise VirtualError(f"{humidity} no es una sonda de humedad")

    def get(eid: str):
        s = hass.states.get(eid)
        return None if s is None else (s.state, dict(s.attributes))

    try:
        dew = dewpoint.validate(spec.get("dew"), get)
    except ValueError as err:
        raise VirtualError(str(err)) from err
    guard = conf["kind"] == "floor" and "cool" in conf["modes"]
    if guard and dew["enabled"] and not humidity:
        raise VirtualError("Para refrigerar con suelo radiante elige la sonda de humedad (protección contra condensación) "
                           "o desactiva la protección")
    return {"humidity": humidity, "dew": dew, "dew_guard": guard}


async def _wait_entity_id(hass: HomeAssistant, item_id: str) -> str:
    from .climate import unique_id

    reg = er.async_get(hass)
    for _ in range(40):
        eid = reg.async_get_entity_id("climate", DOMAIN, unique_id(item_id))
        if eid:
            return eid
        await asyncio.sleep(0.25)
    raise VirtualError("La entidad no ha llegado a crearse")


async def async_create(hass: HomeAssistant, spec: dict[str, Any]) -> dict[str, Any]:
    """Crea un termostato virtual. `spec`: name, kind, modes, heater/cooler/fan, sensors y ajustes opcionales."""
    items = await _load(hass)
    if len(items) >= MAX_ITEMS:
        raise VirtualError("Se ha alcanzado el máximo de termostatos virtuales")
    name = spec["name"].strip()
    if not name:
        raise VirtualError("Ponle un nombre")
    if any(i["name"].casefold() == name.casefold() for i in items):
        raise VirtualError("Ya existe un termostato virtual con ese nombre")
    sensors = list(spec["sensors"])
    conf = _resolve(spec)
    _check_sources(hass, [o for o in (conf["heater"], conf["cooler"], conf["fan"]) if o], sensors)
    conf.update(_dew_conf(hass, spec, conf))

    add = hass.data.get(f"{DOMAIN}_vt_add_entities")
    if add is None:
        raise VirtualError("El termostato virtual aún no está listo: reinicia Home Assistant")

    from .climate import VirtualThermostat

    item = {"id": uuid.uuid4().hex[:8], "name": name, "engine": "panel", "sensors": sensors, **conf}
    add([VirtualThermostat(hass, item)])
    item["climate"] = await _wait_entity_id(hass, item["id"])
    await _save(hass, [*items, item])
    return item


async def async_list(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Termostatos virtuales creados por Casa Panel, con el estado actual de cada uno."""
    out = []
    for i in await _load(hass):
        st = hass.states.get(i.get("climate", ""))
        out.append({**i, "state": st.state if st is not None else "unavailable"})
    return out


async def _turn_off(hass: HomeAssistant, entity_ids: list[str]) -> None:
    for eid in entity_ids:
        st = hass.states.get(eid)
        if st is not None and st.state == "on":
            await hass.services.async_call("homeassistant", "turn_off", {"entity_id": eid}, blocking=False)


async def async_delete(hass: HomeAssistant, item_id: str) -> bool:
    """Borra un termostato virtual. Solo toca lo que creó Casa Panel; sus salidas se dejan apagadas."""
    items = await _load(hass)
    item = next((i for i in items if i["id"] == item_id), None)
    if item is None:
        return False
    if item.get("engine") == "mixed":
        from . import mixed
        from .climate_mixed import unique_id as mixed_uid

        # Igual que en los demás: borrar un termostato con la calefacción encendida la dejaría encendida para siempre.
        st = mixed._state_fn(hass)
        for domain, service, data in mixed.shutdown_actions(item, st):
            await hass.services.async_call(domain, service, data, blocking=False)
        reg = er.async_get(hass)
        eid = reg.async_get_entity_id("climate", DOMAIN, mixed_uid(item["id"]))
        if eid:
            reg.async_remove(eid)
        hass.data.get(mixed.MIXED_KEY, {}).pop(item["id"], None)
    elif item.get("engine") == "panel":
        # Borrar un termostato con la calefacción encendida la dejaría encendida para siempre.
        await _turn_off(hass, [o for o in (item.get("heater"), item.get("cooler"), item.get("fan")) if o])
        reg = er.async_get(hass)
        from .climate import unique_id

        eid = reg.async_get_entity_id("climate", DOMAIN, unique_id(item["id"]))
        if eid:
            reg.async_remove(eid)
    else:
        for entry_id, domain in ((item.get("entry_id"), LEGACY_THERMOSTAT), (item.get("helper_entry_id"), LEGACY_HELPER)):
            if not entry_id:
                continue
            entry = hass.config_entries.async_get_entry(entry_id)
            # Doble comprobación: solo se borra si la entrada sigue siendo del tipo esperado.
            if entry is not None and entry.domain == domain:
                await hass.config_entries.async_remove(entry_id)
    await _save(hass, [i for i in items if i["id"] != item_id])
    return True
