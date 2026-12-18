"""Entidad del termostato mixto: una temperatura y una consigna que gobiernan varios equipos.

Toda la lógica de decisión está en mixed.py (pura). Aquí solo se lee el estado real, se pide un plan y se ejecutan sus
órdenes. Cada equipo (suelo radiante, radiadores, fancoil) tiene su interruptor, su modo y, el fancoil, su velocidad.

Para Home Assistant es un `climate` normal: consigna, encender y apagar y los modos calor, frío y ventilador. El panel
usa además `casa_panel/mixed_set` para tocar un equipo concreto.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta
from typing import Any

from homeassistant.components.climate import ClimateEntityFeature, HVACAction, HVACMode, RestoreClimate
from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval

from . import dewpoint, engine, mixed
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

CHECK_EVERY = timedelta(seconds=30)   # revisa también por tiempo: el ciclo mínimo caduca sin que cambie ninguna entidad
_HVAC = {"heat": HVACMode.HEAT, "cool": HVACMode.COOL, "fan_only": HVACMode.FAN_ONLY}
_ACTION = {"heating": HVACAction.HEATING, "cooling": HVACAction.COOLING, "fan": HVACAction.FAN}


def unique_id(item_id: str) -> str:
    return f"{DOMAIN}_mx_{item_id}"


class MixedThermostat(RestoreClimate):
    _attr_should_poll = False

    def __init__(self, hass: HomeAssistant, item: dict[str, Any]) -> None:
        self._item_id = item["id"]
        self._attr_unique_id = unique_id(item["id"])
        self._lock = asyncio.Lock()
        self._eqs: dict[str, mixed.EqState] = {}
        self._targets: dict[str, float] = {}
        self._last_change: dict[str, float | None] = {}
        self._info: dict[str, dict[str, Any]] = {}
        self._problem: str | None = None
        self._dew: dewpoint.Verdict | None = None
        self._unsubs: list = []
        self._attr_native_current_temperature = None
        self._attr_current_humidity = None
        self._attr_native_temperature_unit = hass.config.units.temperature_unit
        self._attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        self._attr_hvac_mode = HVACMode.OFF
        self._attr_hvac_action = HVACAction.OFF
        self._configure(item, first=True)

    # ------------------------------------------------------------------ configuración
    def _configure(self, item: dict[str, Any], first: bool = False) -> None:
        self._item = item
        self._attr_name = item["name"]
        self._attr_min_temp, self._attr_max_temp = float(item["min_temp"]), float(item["max_temp"])
        self._attr_target_temperature_step = float(item.get("step", 0.5))
        for m, key in (("heat", "target_heat"), ("cool", "target_cool")):
            old = self._targets.get(m)
            v = float(item[key]) if first or old is None or not (self._attr_min_temp <= old <= self._attr_max_temp) else old
            self._targets[m] = v
        eqs = {}
        for eq in item["equipment"]:
            prev = self._eqs.get(eq["id"])
            s = mixed.EqState(False, eq["modes"][0], "auto")
            if prev is not None:
                s = mixed.EqState(prev.on, prev.mode if prev.mode in eq["modes"] else eq["modes"][0],
                                  prev.speed if prev.speed in self._speeds(eq) else "auto")
            eqs[eq["id"]] = s
            # Al arrancar (o al añadir un equipo) cuenta como «recién cambiado»: no se enciende nada antes de un ciclo mínimo.
            self._last_change.setdefault(eq["id"], time.monotonic())
        self._eqs = eqs
        modes = [m for m in ("heat", "cool", "fan_only") if any(m in eq["modes"] for eq in item["equipment"])]
        self._attr_hvac_modes = [_HVAC[m] for m in modes] + [HVACMode.OFF]
        self._sync_target()

    @staticmethod
    def _speeds(eq: dict[str, Any]) -> list[str]:
        return mixed.ui_speeds(eq.get("fan") or {"type": "none"})

    def _equipment(self, eq_id: str) -> dict[str, Any] | None:
        return next((e for e in self._item["equipment"] if e["id"] == eq_id), None)

    def _watched(self) -> list[str]:
        extra = [e for e in (self._item.get("humidity"), dewpoint.settings(self._item.get("dew")).get("surface_sensor")) if e]
        return [*self._item["sensors"], *extra, *mixed.all_outputs(self._item)]

    def _subscribe(self) -> None:
        for u in self._unsubs:
            u()
        self._unsubs = [async_track_state_change_event(self.hass, self._watched(), self._async_changed),
                        async_track_time_interval(self.hass, self._async_control, CHECK_EVERY)]

    async def async_reconfigure(self, item: dict[str, Any]) -> None:
        """Aplica una configuración nueva (cambio de salidas, de ventilador, de tolerancias…) sin perder los estados."""
        async with self._lock:
            self._configure(item)
        if self.hass is not None and self._unsubs:
            self._subscribe()
        await self._async_control()

    # ------------------------------------------------------------------ ciclo de vida
    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.hass.data.setdefault(mixed.MIXED_KEY, {})[self._item_id] = self
        self._subscribe()
        self.async_on_remove(lambda: [u() for u in self._unsubs])
        if (old := await self.async_get_last_state()) is not None:
            a = old.attributes
            for r in a.get("equipment") or []:
                eq, s = self._equipment(r.get("id")), self._eqs.get(r.get("id"))
                if eq is None or s is None:
                    continue
                s.on = bool(r.get("on"))
                if r.get("mode") in eq["modes"]:
                    s.mode = r["mode"]
                if r.get("speed") in self._speeds(eq):
                    s.speed = r["speed"]
            for m, attr in (("heat", "target_heat"), ("cool", "target_cool")):
                v = mixed._num(a.get(attr))
                if v is not None and self._attr_min_temp <= v <= self._attr_max_temp:
                    self._targets[m] = v
        self._sync_target()
        self.hass.async_create_task(self._async_control())

    async def async_will_remove_from_hass(self) -> None:
        self.hass.data.get(mixed.MIXED_KEY, {}).pop(self._item_id, None)

    @callback
    def _async_changed(self, _event: Event) -> None:
        self.hass.async_create_task(self._async_control())

    # ------------------------------------------------------------------ modo y consigna
    def _primary(self) -> str:
        """Modo cuya consigna se enseña: el del primer equipo encendido que calienta o enfría, o el primero que sepa hacerlo."""
        for want_on in (True, False):
            for eq in self._item["equipment"]:
                s = self._eqs[eq["id"]]
                if s.on == want_on and s.mode in ("heat", "cool"):
                    return s.mode
                if not want_on:
                    m = next((m for m in eq["modes"] if m in ("heat", "cool")), None)
                    if m:
                        return m
        return "heat"

    def _sync_target(self) -> None:
        self._attr_native_target_temperature = self._targets[self._primary()]
        on = [self._eqs[e["id"]].mode for e in self._item["equipment"] if self._eqs[e["id"]].on]
        self._attr_hvac_mode = next((_HVAC[m] for m in ("heat", "cool", "fan_only") if m in on), HVACMode.OFF)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (t := kwargs.get(ATTR_TEMPERATURE)) is None:
            return
        self._targets[self._primary()] = min(max(float(t), self._attr_min_temp), self._attr_max_temp)
        self._sync_target()
        await self._async_control()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Modo global de Home Assistant: enciende los equipos que saben hacerlo y apaga los demás."""
        new = {HVACMode.HEAT: "heat", HVACMode.COOL: "cool", HVACMode.FAN_ONLY: "fan_only", HVACMode.OFF: "off"}.get(hvac_mode)
        if new is None or (new != "off" and not any(new in e["modes"] for e in self._item["equipment"])):
            raise ValueError(f"Modo no disponible: {hvac_mode}")
        for eq in self._item["equipment"]:
            await self._set_equipment(eq, on=(new != "off" and new in eq["modes"]), mode=new if new in eq["modes"] else None, speed=None)
        self._sync_target()
        await self._async_control()

    # ------------------------------------------------------------------ órdenes del panel
    async def async_set_equipment(self, eq_id: str, *, on: bool | None = None, mode: str | None = None, speed: str | None = None,
                                  target_heat: float | None = None, target_cool: float | None = None) -> None:
        eq = self._equipment(eq_id)
        if eq is None:
            raise ValueError("Ese equipo no existe")
        await self._set_equipment(eq, on=on, mode=mode, speed=speed)
        for m, v in (("heat", target_heat), ("cool", target_cool)):
            if v is not None:
                self._targets[m] = min(max(float(v), self._attr_min_temp), self._attr_max_temp)
        self._sync_target()
        await self._async_control()

    async def _set_equipment(self, eq: dict[str, Any], *, on: bool | None, mode: str | None, speed: str | None) -> None:
        s = self._eqs[eq["id"]]
        if mode is not None and mode not in eq["modes"]:
            raise ValueError(f"{eq['name']} no admite el modo {mixed.MODE_NAMES.get(mode, mode)}")
        if speed is not None and speed not in self._speeds(eq):
            raise ValueError(f"{eq['name']} no tiene la velocidad {speed}" if self._speeds(eq) else f"{eq['name']} no tiene ventilador con velocidades")
        async with self._lock:
            if mode is not None and mode != s.mode:
                # Al cambiar de modo se apagan las válvulas y se cuenta como cambio reciente (protege el compresor y la bomba).
                s.mode = mode
                await self._async_run(mixed.shutdown_valves(eq, self._state))
                self._last_change[eq["id"]] = time.monotonic()
            if on is not None and on != s.on:
                s.on = on
                if not on:
                    await self._async_run(mixed.shutdown_valves(eq, self._state))
                    self._last_change[eq["id"]] = time.monotonic()
            if speed is not None:
                s.speed = speed
        self._sync_target()

    # ------------------------------------------------------------------ control
    def _state(self, eid: str):
        st = self.hass.states.get(eid)
        return None if st is None else (st.state, dict(st.attributes))

    def _name_of(self, eid: str) -> str:
        st = self.hass.states.get(eid)
        return (st.attributes.get("friendly_name") if st is not None else None) or eid

    async def _async_run(self, actions: list[mixed.Action]) -> None:
        for domain, service, data in actions:
            try:
                await self.hass.services.async_call(domain, service, data, blocking=False)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("%s: no se pudo ejecutar %s.%s sobre %s: %s", self.entity_id, domain, service, data.get("entity_id"), err)

    def _dew_verdict(self, cur: float | None) -> dewpoint.Verdict | None:
        """Riesgo de condensación, solo si hay algún equipo protegido que sepa refrigerar y la protección está activa."""
        cfg = dewpoint.settings(self._item.get("dew"))
        if not cfg["enabled"] or not any(e.get("dew_guard") and "cool" in e["modes"] for e in self._item["equipment"]):
            return None
        rh, surface = dewpoint.read_inputs(self._state, self._item.get("humidity"), cfg["surface_sensor"])
        prev = self._dew is not None and self._dew.blocked
        return dewpoint.evaluate(prev, cur, rh, surface, cfg["margin"], cfg["min_surface"])

    async def _async_control(self, *_: Any) -> None:
        async with self._lock:
            cur = engine.mean_temperature((self.hass.states.get(s).state if self.hass.states.get(s) is not None else None) for s in self._item["sensors"])
            self._attr_native_current_temperature = None if cur is None else round(cur, 1)
            h = self.hass.states.get(self._item["humidity"]) if self._item.get("humidity") else None
            self._attr_current_humidity = mixed._num(h.state) if h is not None else None
            now = time.monotonic()
            since = {k: (None if v is None else now - v) for k, v in self._last_change.items()}
            self._dew = self._dew_verdict(cur)
            plan = mixed.control(self._item, self._eqs, self._targets, cur, self._state, since, self._name_of, self._dew)
            await self._async_run(plan.actions)
            for eid in plan.valve_changed:
                self._last_change[eid] = time.monotonic()
            self._info = plan.equip
            self._problem = "; ".join(plan.problems) or None
            acts = [i["action"] for i in plan.equip.values()]
            self._attr_hvac_action = next((_ACTION[a] for a in ("heating", "cooling", "fan") if a in acts),
                                          HVACAction.IDLE if any(self._eqs[e].on for e in self._eqs) else HVACAction.OFF)
            self._sync_target()
            self.async_write_ha_state()

    # ------------------------------------------------------------------ atributos
    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        eqs = []
        for eq in self._item["equipment"]:
            s, i = self._eqs[eq["id"]], self._info.get(eq["id"], {})
            fan = eq.get("fan") or {"type": "none"}
            eqs.append({"id": eq["id"], "kind": eq["kind"], "name": eq["name"], "on": s.on, "mode": s.mode, "modes": eq["modes"],
                        "speed": s.speed, "speeds": self._speeds(eq), "fan_type": fan["type"], "n_speeds": len(mixed.speed_keys(fan)),
                        "valve": i.get("valve"), "action": i.get("action", "off"), "fan_now": i.get("fan_now"),
                        "dew_guard": bool(eq.get("dew_guard")), "dew_blocked": bool(i.get("dew"))})
        return {"casa_mixed": True, "engine": "casa_panel", "probes": self._item["sensors"], "equipment": eqs,
                "target_heat": self._targets["heat"], "target_cool": self._targets["cool"], "problem": self._problem,
                "dew": None if self._dew is None else self._dew.public()}
