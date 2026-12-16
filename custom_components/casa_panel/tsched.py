"""Control horario de cada termostato: consigna de confort dentro de las franjas y de ahorro fuera de ellas.

Solo escribe en el equipo cuando el horario cambia de franja (o cuando el instalador guarda un horario nuevo o
modificado), nunca de forma continua: así un cambio manual de la consigna dura hasta la siguiente franja.
Al arrancar Home Assistant no escribe nada. La parte que decide es pura y se prueba sin Home Assistant.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
from typing import Any

from . import plan

_LOGGER = logging.getLogger(__name__)

MIN_TEMP, MAX_TEMP = 5.0, 35.0


def target(entry: dict[str, Any] | None, local: dt.datetime) -> tuple[str, float] | None:
    """(«on»/«off», consigna) que toca a esa hora, o None si el horario no está activo o está incompleto."""
    if not entry or not entry.get("on"):
        return None
    comfort, eco = entry.get("comfort"), entry.get("eco")
    if not isinstance(comfort, (int, float)) or not isinstance(eco, (int, float)) or isinstance(comfort, bool) or isinstance(eco, bool):
        return None
    state, _ = plan.state_at(entry.get("plan") or [], local)
    return state, float(comfort if state == "on" else eco)


def validate(value: Any) -> dict[str, dict[str, Any]]:
    """Valida el mapa de horarios {clave: {on, comfort, eco, plan}}; devuelve una copia limpia."""
    if not isinstance(value, dict) or len(value) > 200:
        raise ValueError("los horarios deben ser un mapa de hasta 200 termostatos")
    out: dict[str, dict[str, Any]] = {}
    for key, e in value.items():
        if not isinstance(key, str) or not (1 <= len(key) <= 80):
            raise ValueError("clave de termostato no válida")
        if not isinstance(e, dict):
            raise ValueError(f"{key}: horario no válido")
        clean: dict[str, Any] = {"on": bool(e.get("on", False))}
        for k in ("comfort", "eco"):
            v = e.get(k)
            if v is None or v == "":
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not (MIN_TEMP <= v <= MAX_TEMP):
                raise ValueError(f"{key}: la consigna de {'confort' if k == 'comfort' else 'ahorro'} debe estar entre {MIN_TEMP:g} y {MAX_TEMP:g}")
            clean[k] = float(v)
        try:
            clean["plan"] = plan.normalize(e.get("plan"), f"{key}: horario")
        except plan.PlanError as err:
            raise ValueError(str(err)) from err
        if clean["on"] and not ("comfort" in clean and "eco" in clean and clean["plan"]):
            raise ValueError(f"{key}: para activar el horario hacen falta las dos consignas y al menos una franja")
        out[key] = clean
    return out


def known(hass, cfg: dict[str, Any], key: str) -> bool:
    """¿Existe ese termostato? (climate en Home Assistant, de sonda y consigna o agrupado)."""
    if key.startswith("climate."):
        return hass.states.get(key) is not None
    if key.startswith("therm:"):
        return any("therm:" + t.get("id", "") == key for t in cfg.get("therms", []))
    if key.startswith("group:"):
        return any("group:" + g.get("id", "") == key for g in cfg.get("groups", []))
    return False


class Runner:
    """Revisa cada minuto los horarios y escribe la consigna cuando cambia de franja."""

    def __init__(self, hass, get_config):
        self.hass, self._cfg = hass, get_config
        self._last: dict[str, str] = {}
        self._sig: dict[str, str] = {}
        self._pending: set[str] = set()
        self._unsub = None
        self.log: list[dict[str, Any]] = []

    def start(self):
        from homeassistant.helpers.event import async_track_time_change  # noqa: PLC0415
        self._unsub = async_track_time_change(self.hass, self._tick, second=5)

    def stop(self):
        if self._unsub:
            self._unsub(); self._unsub = None

    def _entities_for(self, key: str) -> list[tuple[str, str, str]]:
        """[(dominio, servicio, entidad)] con que se escribe la consigna de ese termostato (un grupo escribe en todos sus miembros)."""
        if key.startswith("therm:"):
            t = next((x for x in self._cfg().get("therms", []) if "therm:" + x["id"] == key), None)
            sp = t.get("setpoint") if t else None
            return [(sp.split(".")[0], "set_value", sp)] if sp else []
        if key.startswith("group:"):
            g = next((x for x in self._cfg().get("groups", []) if "group:" + x["id"] == key), None)
            return [("climate", "set_temperature", m) for m in (g or {}).get("members", []) if m.startswith("climate.")]
        if key.startswith("climate."):
            return [("climate", "set_temperature", key)]
        return []

    @staticmethod
    def _now() -> dt.datetime:
        return dt.datetime.now().astimezone()   # un solo sitio para el reloj: las pruebas lo sustituyen

    def config_changed(self, old: dict, new: dict):
        """El instalador guardó: los horarios activos nuevos o distintos se aplican una vez en el momento."""
        for key, e in (new or {}).items():
            if e.get("on") and (old or {}).get(key) != e:
                self._pending.add(key)
        self.hass.async_create_task(self.async_evaluate(self._now()))

    async def _tick(self, now):
        await self.async_evaluate(self._now())

    async def async_evaluate(self, local: dt.datetime, force: bool = False):
        sched = self._cfg().get("tsched", {}) or {}
        for key in list(self._last):
            if key not in sched or not sched[key].get("on"):
                self._last.pop(key, None); self._sig.pop(key, None)
        for key, entry in sched.items():
            tg = target(entry, local)
            if tg is None:
                continue
            state, setpoint = tg
            sig = json.dumps(entry, sort_keys=True)
            first = key not in self._last
            transition = not first and self._last[key] != state
            saved = key in self._pending
            self._pending.discard(key)
            self._last[key], self._sig[key] = state, sig
            # Al arrancar solo se memoriza; se escribe al cambiar de franja o al guardar un horario nuevo o distinto.
            if (first and not force and not saved) or not (transition or saved or (first and force)):
                continue
            await self._apply(key, state, setpoint)

    async def _apply(self, key: str, state: str, setpoint: float):
        for domain, service, entity in self._entities_for(key):
            await self._apply_one(key, state, setpoint, domain, service, entity)

    async def _apply_one(self, key: str, state: str, setpoint: float, domain: str, service: str, entity: str):
        st = self.hass.states.get(entity)
        if st is None or st.state in ("unavailable", "unknown"):
            self._note(key, state, setpoint, "sin conexión: no se escribe")
            return
        a = st.attributes
        lo, hi = a.get("min", a.get("min_temp")), a.get("max", a.get("max_temp"))
        if isinstance(lo, (int, float)):
            setpoint = max(setpoint, float(lo))
        if isinstance(hi, (int, float)):
            setpoint = min(setpoint, float(hi))
        data = {"entity_id": entity, "value": setpoint} if service == "set_value" else {"entity_id": entity, "temperature": setpoint}
        try:
            await self.hass.services.async_call(domain, service, data, blocking=False)
            self._note(key, state, setpoint, "aplicada")
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Horario de %s: no se pudo escribir la consigna: %s", key, err)
            self._note(key, state, setpoint, f"error: {err}")

    async def apply_now(self, key: str, state: str, setpoint: float):
        """Escribe ya una consigna (botones Confort y Eco de la tarjeta)."""
        self._last[key] = state
        await self._apply(key, state, setpoint)

    def status(self) -> dict[str, Any]:
        return {"state": dict(self._last), "log": list(self.log[-10:])}

    def _note(self, key, state, setpoint, result):
        self.log.append({"key": key, "state": state, "setpoint": setpoint, "result": result, "ts": dt.datetime.now().timestamp()})
        del self.log[:-30]
