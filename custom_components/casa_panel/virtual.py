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

# Valores de partida por tipo de instalación (todos se pueden cambiar al crear):
#   tol: tolerancia (°) · cycle: ciclo mínimo (s) entre encendidos · min/max: rango de consigna (°)
#   heat/cool: consigna inicial en calefacción / frío · ac: modo por defecto (False = calefacción)
KINDS: dict[str, dict[str, Any]] = {
    # Radiadores: respuesta rápida, tolerancia pequeña.
    "radiator": {"tol": 0.3, "cycle": 180, "min": 7, "max": 30, "heat": 21.0, "cool": 24.0, "ac": False},
    # Suelo radiante: mucha inercia; tolerancia y ciclo grandes para no «picar» válvula/bomba.
    "floor": {"tol": 0.5, "cycle": 600, "min": 10, "max": 30, "heat": 21.0, "cool": 24.0, "ac": False},
    # Fancoil: calefacción o frío con agua; ciclo medio.
    "fancoil": {"tol": 0.5, "cycle": 180, "min": 16, "max": 30, "heat": 22.0, "cool": 24.0, "ac": False},
    # Aire acondicionado: por defecto frío; el ciclo de 5 min protege el compresor.
    "ac": {"tol": 0.5, "cycle": 300, "min": 16, "max": 30, "heat": 21.0, "cool": 24.0, "ac": True},
}
STEPS = ("0.1", "0.5", "1")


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

    kind = spec.get("kind") or "radiator"
    if kind not in KINDS:
        raise VirtualError("Tipo de instalación desconocido")
    k = KINDS[kind]
    ac_mode = bool(spec["ac_mode"]) if "ac_mode" in spec else k["ac"]
    cold = float(spec.get("cold_tolerance", k["tol"]))
    hot = float(spec.get("hot_tolerance", k["tol"]))
    cycle = int(spec["min_cycle_s"]) if "min_cycle_s" in spec else k["cycle"]
    t_min = float(spec.get("min_temp", k["min"]))
    t_max = float(spec.get("max_temp", k["max"]))
    target = float(spec["target"]) if spec.get("target") is not None else (k["cool"] if ac_mode else k["heat"])
    step = str(spec.get("step", "0.5"))
    if step not in STEPS:
        raise VirtualError("Paso de consigna no válido")
    if t_min >= t_max:
        raise VirtualError("La temperatura mínima debe ser menor que la máxima")
    if not t_min <= target <= t_max:
        raise VirtualError("La consigna inicial debe estar entre la mínima y la máxima")

    helper_entry = None
    probe = sensors[0]
    try:
        if len(sensors) > 1:
            helper_entry = await _run_flow(hass, HELPER, {"name": f"{name} sondas (media)", "entity_ids": sensors, "type": "mean", "round_digits": 1})
            probe = await _entity_of(hass, helper_entry, "sensor")
        conf: dict[str, Any] = {
            "name": name,
            "ac_mode": ac_mode,
            "target_sensor": probe,
            "heater": heater,
            "cold_tolerance": cold,
            "hot_tolerance": hot,
            "min_temp": t_min,
            "max_temp": t_max,
            # HA crea el termostato con paso de 0,1° y consigna en el mínimo: subir de 7 a 21° serían 140 pulsaciones.
            "target_temp_step": step,
        }
        if cycle:
            conf["min_cycle_duration"] = {"hours": cycle // 3600, "minutes": (cycle % 3600) // 60, "seconds": cycle % 60}
        entry = await _run_flow(hass, THERMOSTAT, conf)
        climate = await _entity_of(hass, entry, "climate")
        # Consigna inicial. Con el termostato apagado solo se guarda el valor: no activa el calentador.
        try:
            await hass.services.async_call("climate", "set_temperature", {"entity_id": climate, "temperature": target}, blocking=True)
        except Exception as err:  # noqa: BLE001 - es un detalle de comodidad; el termostato ya existe
            _LOGGER.warning("No se pudo fijar la consigna inicial de %s: %s", climate, err)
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
        "ac_mode": ac_mode,
        "kind": kind,
        "target": target,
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
