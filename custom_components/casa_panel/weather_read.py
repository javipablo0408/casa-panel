"""Lectura de la previsión por horas de una entidad `weather` de Home Assistant.

Es, junto con `active.py`, el único módulo del cerebro que llama a un servicio, y lo hace solo para LEER: `weather.get_forecasts`
devuelve datos y no cambia nada en ningún equipo. Está aparte para que `heating.py` siga sin poder llamar a ninguno.
"""
from __future__ import annotations

from typing import Any


async def async_hourly(hass, entity_id: str) -> list[Any]:
    """Lista de puntos de la previsión por horas (formato de Home Assistant). Vacía si la entidad no la da."""
    resp = await hass.services.async_call("weather", "get_forecasts", {"entity_id": entity_id, "type": "hourly"}, blocking=True, return_response=True)
    return ((resp or {}).get(entity_id) or {}).get("forecast") or []
