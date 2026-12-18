"""Termostato virtual de Casa Panel: calefacción y/o frío, con una o varias sondas.

A diferencia del termostato genérico de HA (un solo modo, calefacción *o* frío), este puede tener los
dos y se cambia de uno a otro como en un fancoil o un aire. Maneja interruptores/ventiladores:
un «calentador» para el modo calor y, si hace falta, otra salida para el frío (o la misma).
La lógica de decisión está en engine.py, sin Home Assistant, y se prueba aparte.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta
from typing import Any

from homeassistant.components.climate import (
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
    RestoreClimate,
)
from homeassistant.const import ATTR_TEMPERATURE, SERVICE_TURN_OFF, SERVICE_TURN_ON, STATE_ON
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval

from . import dewpoint, engine
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

ADD_KEY = f"{DOMAIN}_vt_add_entities"
CONFIRM_S = 90  # tiempo que se le da a una salida (relé de un ESP32, bobina Modbus…) para reflejar la orden antes de avisar
_UNREACHABLE = ("unavailable", "unknown")
CHECK_EVERY = timedelta(seconds=30)  # revisa también por tiempo: el ciclo mínimo caduca sin que cambie ninguna entidad
_MODE = {"heat": HVACMode.HEAT, "cool": HVACMode.COOL, "fan_only": HVACMode.FAN_ONLY}


def unique_id(item_id: str) -> str:
    return f"{DOMAIN}_vt_{item_id}"


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities) -> None:
    """Crea las entidades de los termostatos guardados y deja listo el alta de nuevos en caliente."""
    from . import virtual

    hass.data[ADD_KEY] = async_add_entities
    from .climate_mixed import MixedThermostat

    stored = await virtual.async_load_items(hass)
    items = [i for i in stored if i.get("engine") == "panel"]
    async_add_entities([VirtualThermostat(hass, i) for i in items] + [MixedThermostat(hass, i) for i in stored if i.get("engine") == "mixed"])


class VirtualThermostat(RestoreClimate):
    """Termostato con modos calor/frío sobre salidas de tipo interruptor."""

    _attr_should_poll = False

    def __init__(self, hass: HomeAssistant, item: dict[str, Any]) -> None:
        self._item_id = item["id"]
        self._attr_name = item["name"]
        self._attr_unique_id = unique_id(item["id"])
        self._sensors: list[str] = list(item["sensors"])
        modes = [m for m in ("heat", "cool", "fan_only") if m in item.get("modes", ["heat"])] or ["heat"]
        self._modes = modes
        # Cada modo usa su salida; si falta una de calor/frío se usa la otra (un fancoil o aire con una sola salida).
        self._outputs = {
            "heat": item.get("heater") or item.get("cooler"),
            "cool": item.get("cooler") or item.get("heater"),
            "fan": item.get("fan"),
        }
        self._cold = float(item.get("cold_tolerance", 0.3))
        self._hot = float(item.get("hot_tolerance", 0.3))
        self._cycle = float(item.get("min_cycle_s", 0) or 0)
        self._targets = {
            "heat": float(item.get("target_heat", item.get("target", 21.0))),
            "cool": float(item.get("target_cool", item.get("target", 24.0))),
        }
        self._humidity: str | None = item.get("humidity") or None
        self._dew_cfg = dewpoint.settings(item.get("dew"))
        # Solo protege si el alta lo marcó (suelo radiante con refrigeración) y el instalador no lo desactivó.
        self._dew_guard = bool(item.get("dew_guard")) and self._dew_cfg["enabled"]
        self._dew: dewpoint.Verdict | None = None
        self._attr_native_temperature_unit = hass.config.units.temperature_unit
        self._attr_min_temp = float(item.get("min_temp", 7.0))
        self._attr_max_temp = float(item.get("max_temp", 35.0))
        self._attr_target_temperature_step = float(item.get("step", 0.5))
        self._attr_hvac_modes = [_MODE[m] for m in modes] + [HVACMode.OFF]
        self._attr_hvac_mode = HVACMode.OFF
        self._attr_hvac_action = HVACAction.OFF
        self._attr_native_current_temperature = None
        self._attr_native_target_temperature = self._targets[self._temp_mode(modes[0])]
        self._attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        self._lock = asyncio.Lock()
        self._pending: dict[str, tuple[bool, float]] = {}  # salida → (orden enviada, cuándo): para detectar órdenes que no se cumplen
        self._problem: str | None = None
        # Al arrancar se cuenta como «recién cambiado»: no se enciende nada antes de un ciclo mínimo (compresores).
        self._last_change: float | None = time.monotonic()

    # ------------------------------------------------------------------ propiedades
    @property
    def _mode(self) -> str:
        return {HVACMode.HEAT: "heat", HVACMode.COOL: "cool", HVACMode.FAN_ONLY: "fan_only"}.get(self._attr_hvac_mode, "off")

    def _temp_mode(self, mode: str) -> str:
        """Modo cuya consigna se muestra: en apagado o ventilador, la del primer modo de temperatura."""
        if mode in ("heat", "cool"):
            return mode
        return next((m for m in self._modes if m in ("heat", "cool")), "heat")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "engine": "casa_panel",
            "probes": self._sensors,
            "heat_output": self._outputs["heat"] if "heat" in self._modes else None,
            "cool_output": self._outputs["cool"] if "cool" in self._modes else None,
            "fan_output": self._outputs["fan"],
            "target_heat": self._targets["heat"],
            "target_cool": self._targets["cool"] if "cool" in self._modes else None,
            "problem": self._problem,
            "dew": None if self._dew is None else self._dew.public(),
        }

    # ------------------------------------------------------------------ ciclo de vida
    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        watch = [*self._sensors, *{o for o in self._outputs.values() if o},
                 *[e for e in (self._humidity, self._dew_cfg.get("surface_sensor")) if self._dew_guard and e]]
        self.async_on_remove(async_track_state_change_event(self.hass, watch, self._async_changed))
        self.async_on_remove(async_track_time_interval(self.hass, self._async_control, CHECK_EVERY))

        if (old := await self.async_get_last_state()) is not None:
            for key, mode in _MODE.items():
                if old.state == mode.value and key in self._modes:
                    self._attr_hvac_mode = mode
            for key, attr in (("heat", "target_heat"), ("cool", "target_cool")):
                try:
                    v = float(old.attributes.get(attr))
                except (TypeError, ValueError):
                    continue
                if self._attr_min_temp <= v <= self._attr_max_temp:
                    self._targets[key] = v
        self._sync_target()
        self.hass.async_create_task(self._async_control())

    @callback
    def _async_changed(self, _event: Event) -> None:
        self.hass.async_create_task(self._async_control())

    # ------------------------------------------------------------------ órdenes del usuario
    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            new = "off"
        elif hvac_mode == HVACMode.HEAT and "heat" in self._modes:
            new = "heat"
        elif hvac_mode == HVACMode.COOL and "cool" in self._modes:
            new = "cool"
        elif hvac_mode == HVACMode.FAN_ONLY and "fan_only" in self._modes:
            new = "fan_only"
        else:
            raise ValueError(f"Modo no disponible: {hvac_mode}")
        if new == self._mode:
            return
        async with self._lock:
            # Al cambiar de modo se apaga todo y se cuenta como cambio reciente (protege el compresor).
            self._attr_hvac_mode = _MODE.get(new, HVACMode.OFF)
            await self._async_all_off()
            self._last_change = time.monotonic()
            self._sync_target()
        await self._async_control()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (t := kwargs.get(ATTR_TEMPERATURE)) is None:
            return
        t = min(max(float(t), self._attr_min_temp), self._attr_max_temp)
        self._targets[self._temp_mode(self._mode)] = t
        self._sync_target()
        await self._async_control()

    def _sync_target(self) -> None:
        self._attr_native_target_temperature = self._targets[self._temp_mode(self._mode)]

    # ------------------------------------------------------------------ control
    def _output_on(self, entity_id: str | None) -> bool:
        st = self.hass.states.get(entity_id) if entity_id else None
        return st is not None and st.state == STATE_ON

    def _reachable(self, entity_id: str | None) -> bool:
        """Una salida desconectada (ESP32 apagado, bus Modbus caído) llega como unavailable/unknown: no se le dan órdenes."""
        st = self.hass.states.get(entity_id) if entity_id else None
        return st is not None and st.state not in _UNREACHABLE

    def _name_of(self, entity_id: str) -> str:
        st = self.hass.states.get(entity_id)
        return (st.attributes.get("friendly_name") if st is not None else None) or entity_id

    async def _async_switch(self, entity_id: str | None, on: bool) -> None:
        if not entity_id:
            return
        # El reloj cuenta desde la primera orden sin confirmar: reenviarla no lo reinicia, o una salida sorda nunca llegaría a avisar.
        if self._pending.get(entity_id, (None, 0))[0] != on:
            self._pending[entity_id] = (on, time.monotonic())
        await self.hass.services.async_call("homeassistant", SERVICE_TURN_ON if on else SERVICE_TURN_OFF, {"entity_id": entity_id}, blocking=False)

    async def _async_all_off(self) -> None:
        for out in {o for o in self._outputs.values() if o}:
            if self._output_on(out):
                await self._async_switch(out, False)

    def _read_temperature(self) -> float | None:
        return engine.mean_temperature(
            (self.hass.states.get(s).state if self.hass.states.get(s) is not None else None) for s in self._sensors
        )

    def _dew_verdict(self, cur: float | None) -> dewpoint.Verdict:
        rh, surface = dewpoint.read_inputs(
            lambda e: (lambda s: None if s is None else (s.state, {}))(self.hass.states.get(e)), self._humidity, self._dew_cfg["surface_sensor"])
        prev = self._dew is not None and self._dew.blocked
        return dewpoint.evaluate(prev, cur, rh, surface, self._dew_cfg["margin"], self._dew_cfg["min_surface"])

    async def _async_control(self, *_: Any) -> None:
        async with self._lock:
            cur = self._read_temperature()
            self._attr_native_current_temperature = None if cur is None else round(cur, 1)
            mode = self._mode
            fan = self._outputs.get("fan")
            active = self._outputs.get(mode) if mode in ("heat", "cool") else None

            # La salida del otro modo nunca debe quedarse encendida.
            for key in ("heat", "cool"):
                out = self._outputs.get(key)
                if out and out != active and self._output_on(out):
                    await self._async_switch(out, False)

            problems: list[str] = []
            if mode != "off" and cur is None:
                problems.append("Ninguna sonda da lectura: salidas apagadas")

            valve_on = False
            if mode in ("heat", "cool") and active is not None and not self._reachable(active):
                # Sin conexión con la salida no se le manda nada ni se aparenta que calienta o enfría.
                problems.append(f"La salida «{self._name_of(active)}» no está disponible")
                self._attr_hvac_action = HVACAction.IDLE
            elif mode in ("heat", "cool") and active is not None:
                on = self._output_on(active)
                self._dew = self._dew_verdict(cur) if self._dew_guard else None
                if mode == "cool" and self._dew is not None and self._dew.blocked and cur is not None:
                    # Riesgo de condensación: se cierra ya, sin esperar al ciclo mínimo (cerrar siempre es seguro).
                    problems.append(self._dew.reason or "refrigeración bloqueada por condensación")
                    if on:
                        await self._async_switch(active, False)
                        self._last_change = time.monotonic()
                    on = False
                else:
                    since = None if self._last_change is None else time.monotonic() - self._last_change
                    d = engine.decide(mode, cur, self._targets[mode], self._cold, self._hot, on, since, self._cycle)
                    if d.turn_on is not None:
                        _LOGGER.debug("%s: %s -> %s (%s)", self.entity_id, mode, "on" if d.turn_on else "off", d.reason)
                        await self._async_switch(active, d.turn_on)
                        self._last_change = time.monotonic()
                        on = d.turn_on
                valve_on = on
                self._attr_hvac_action = (HVACAction.HEATING if mode == "heat" else HVACAction.COOLING) if on else HVACAction.IDLE
            elif mode == "fan_only":
                self._attr_hvac_action = HVACAction.FAN
            else:
                await self._async_all_off()
                self._attr_hvac_action = HVACAction.OFF

            # Ventilador del fancoil: solo en su modo, o siguiendo a la válvula en calor/frío.
            if fan:
                if not self._reachable(fan):
                    if mode != "off":
                        problems.append(f"El ventilador «{self._name_of(fan)}» no está disponible")
                else:
                    want_fan = mode == "fan_only" or valve_on
                    if want_fan != self._output_on(fan):
                        await self._async_switch(fan, want_fan)

            # Una orden que la salida no refleja pasado un tiempo (escritura Modbus fallida, relé que no responde) se avisa;
            # la decisión parte siempre del estado real, así que la orden se reenvía sola en cuanto el ciclo mínimo lo permite.
            now = time.monotonic()
            for eid, (want, sent) in list(self._pending.items()):
                st = self.hass.states.get(eid)
                if st is not None and st.state in ("on", "off") and (st.state == "on") == want:
                    del self._pending[eid]
                elif now - sent > CONFIRM_S and self._reachable(eid):
                    problems.append(f"La salida «{self._name_of(eid)}» no responde a la orden")
            self._problem = "; ".join(problems) or None
            self.async_write_ha_state()
