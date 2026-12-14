"""Termostatos virtuales: un calentador (interruptor) controlado por una o varias sondas de temperatura.

Se montan con las piezas oficiales de Home Assistant, sin código propio de control:
- «Termostato genérico» (generic_thermostat): enciende/apaga el calentador según la sonda.
- Con varias sondas se crea antes un auxiliar «Mín./máx.» (min_max) que calcula su media, y el
  termostato usa esa media como sonda.

Casa Panel solo recuerda qué ha creado (en su propio almacén, que el navegador no puede escribir)
y únicamente borra lo que él mismo creó. El termostato nace apagado: no activa el calentador
hasta que alguien lo ponga en modo calefacción/frío.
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
THERMOSTAT = "generic_thermostat"
HELPER = "min_max"
HEATER_DOMAINS = ("switch", "fan")


class VirtualError(Exception):
    """Error que se puede mostrar tal cual al instalador."""


def _store(hass: HomeAssistant) -> Store:
    return hass.data.setdefault(f"{DOMAIN}_vt_store", Store(hass, 1, STORE_KEY))


async def _load(hass: HomeAssistant) -> list[dict[str, Any]]:
    data = await _store(hass).async_load()
    return list((data or {}).get("items", []))


async def _save(hass: HomeAssistant, items: list[dict[str, Any]]) -> None:
    await _store(hass).async_save({"items": items})


async def _run_flow(hass: HomeAssistant, domain: str, user_input: dict[str, Any]) -> Any:
    """Recorre el flujo de configuración oficial de una integración y devuelve la entrada creada."""
    result = await hass.config_entries.flow.async_init(domain, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
    # El termostato genérico tiene un segundo paso opcional (modos predefinidos): se acepta vacío.
    for _ in range(3):
        if result["type"] == "form" and not result.get("errors") and result.get("step_id") == "presets":
            result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        else:
            break
    if result["type"] != "create_entry":
        if result["type"] == "form":
            hass.config_entries.flow.async_abort(result["flow_id"])
        errors = result.get("errors") or {}
        raise VirtualError("Home Assistant no ha aceptado la configuración" + (f" ({', '.join(f'{k}: {v}' for k, v in errors.items())})" if errors else ""))
    return result["result"]


async def _entity_of(hass: HomeAssistant, entry, domain: str) -> str:
    """entity_id que ha creado una entrada de configuración (espera a que se registre)."""
    reg = er.async_get(hass)
    for _ in range(20):
        for e in er.async_entries_for_config_entry(reg, entry.entry_id):
            if e.domain == domain:
                return e.entity_id
        await asyncio.sleep(0.25)
    raise VirtualError("La entidad no ha llegado a crearse")


def _check_sources(hass: HomeAssistant, heater: str, sensors: list[str]) -> None:
    if len(set(sensors)) != len(sensors):
        raise VirtualError("Hay sondas repetidas")
    for eid in [heater, *sensors]:
        if hass.states.get(eid) is None:
            raise VirtualError(f"No existe la entidad {eid}")
    for eid in sensors:
        dc = (hass.states.get(eid).attributes or {}).get("device_class")
        if dc not in (None, "temperature"):
            raise VirtualError(f"{eid} no es una sonda de temperatura")


async def async_create(hass: HomeAssistant, spec: dict[str, Any]) -> dict[str, Any]:
    """Crea un termostato virtual. `spec`: name, heater, sensors, ac_mode, cold/hot_tolerance, min_cycle_s."""
    items = await _load(hass)
    if len(items) >= MAX_ITEMS:
        raise VirtualError("Se ha alcanzado el máximo de termostatos virtuales")
    name = spec["name"].strip()
    if any(i["name"].casefold() == name.casefold() for i in items):
        raise VirtualError("Ya existe un termostato virtual con ese nombre")
    heater, sensors = spec["heater"], list(spec["sensors"])
    _check_sources(hass, heater, sensors)

    helper_entry = None
    probe = sensors[0]
    try:
        if len(sensors) > 1:
            helper_entry = await _run_flow(hass, HELPER, {"name": f"{name} sondas (media)", "entity_ids": sensors, "type": "mean", "round_digits": 1})
            probe = await _entity_of(hass, helper_entry, "sensor")
        conf: dict[str, Any] = {
            "name": name,
            "ac_mode": bool(spec.get("ac_mode", False)),
            "target_sensor": probe,
            "heater": heater,
            "cold_tolerance": float(spec.get("cold_tolerance", 0.3)),
            "hot_tolerance": float(spec.get("hot_tolerance", 0.3)),
        }
        if spec.get("min_cycle_s"):
            s = int(spec["min_cycle_s"])
            conf["min_cycle_duration"] = {"hours": s // 3600, "minutes": (s % 3600) // 60, "seconds": s % 60}
        entry = await _run_flow(hass, THERMOSTAT, conf)
        climate = await _entity_of(hass, entry, "climate")
    except Exception:
        # Si algo falla a medias no se deja basura: se retira el auxiliar de media ya creado.
        if helper_entry is not None:
            await hass.config_entries.async_remove(helper_entry.entry_id)
        raise

    item = {
        "id": uuid.uuid4().hex[:8],
        "name": name,
        "climate": climate,
        "entry_id": entry.entry_id,
        "helper_entry_id": helper_entry.entry_id if helper_entry is not None else None,
        "heater": heater,
        "sensors": sensors,
        "ac_mode": bool(spec.get("ac_mode", False)),
    }
    await _save(hass, [*items, item])
    return item


async def async_list(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Termostatos virtuales creados por Casa Panel, con el estado actual de cada uno."""
    out = []
    for i in await _load(hass):
        st = hass.states.get(i["climate"])
        out.append({**i, "state": st.state if st is not None else "unavailable"})
    return out


async def async_delete(hass: HomeAssistant, item_id: str) -> bool:
    """Borra un termostato virtual (y su auxiliar de media). Solo toca lo que creó Casa Panel."""
    items = await _load(hass)
    item = next((i for i in items if i["id"] == item_id), None)
    if item is None:
        return False
    for entry_id, domain in ((item["entry_id"], THERMOSTAT), (item.get("helper_entry_id"), HELPER)):
        if not entry_id:
            continue
        entry = hass.config_entries.async_get_entry(entry_id)
        # Doble comprobación: solo se borra si la entrada sigue siendo del tipo esperado.
        if entry is not None and entry.domain == domain:
            await hass.config_entries.async_remove(entry_id)
    await _save(hass, [i for i in items if i["id"] != item_id])
    return True
