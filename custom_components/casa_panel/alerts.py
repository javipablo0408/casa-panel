"""Avisos automáticos: una notificación cuando algo importante falla y se mantiene.

Qué avisa (cada tipo se puede apagar):
- **fault**: un elemento «fallo» de una vista de máquina (código de fallo de la bomba) deja de ser 0.
- **offline**: un termostato, o la marcha de una máquina, lleva sin conexión más de unos minutos.
- **disagree**: el cerebro de calefacción en sombra no coincide con la instalación (marcha/paro o impulsión)
  durante un rato seguido.
- **active_stop**: el control real de la calefacción se paró solo (faltaron lecturas, falló una escritura o otro
  sistema pisó la consigna). Avisa al momento y se da por resuelto al volver a armarlo.

Cómo evita el ruido: un problema solo avisa cuando se mantiene el tiempo configurado, no se repite antes de
`repeat_hours` y, cuando se arregla, manda un único aviso de «resuelto». Tras reiniciar Home Assistant empieza de cero.

Este módulo solo lee estados y llama al dominio `notify`. No escribe en ningún dispositivo.
La parte que decide (Tracker, problems) no depende de Home Assistant y se prueba aparte.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import deque
from datetime import timedelta
from typing import Any, Callable

_LOGGER = logging.getLogger(__name__)

KINDS = ("fault", "offline", "disagree", "active_stop")
NOTIFY_RE = re.compile(r"^notify\.[a-z0-9_]{1,60}$")
DEFAULTS: dict[str, Any] = {"on": False, "notify": [], "kinds": {k: True for k in KINDS}, "offline_min": 15, "disagree_min": 60, "repeat_hours": 12}
TITLES = {"fault": "Fallo en la máquina", "offline": "Dispositivo sin conexión", "disagree": "Calefacción: no coincide con la instalación",
          "active_stop": "Calefacción: el control real se paró solo"}
_FAULT_OK = {"", "0", "0.0", "none", "ninguno", "unknown", "unavailable"}
FAULT_HOLD = 60          # segundos: un código de fallo aislado de un solo ciclo no avisa
LOG_MAX = 30


def normalize(cfg: Any) -> dict[str, Any]:
    """La configuración de avisos con los valores por omisión rellenos."""
    cfg = cfg if isinstance(cfg, dict) else {}
    out = {**DEFAULTS, **{k: v for k, v in cfg.items() if k in DEFAULTS}}
    out["kinds"] = {**DEFAULTS["kinds"], **(cfg.get("kinds") if isinstance(cfg.get("kinds"), dict) else {})}
    out["notify"] = [s for s in out["notify"] if isinstance(s, str) and NOTIFY_RE.match(s)]
    return out


def full_id(e: str, prefix: str) -> str:
    if not prefix:
        return e
    dom, _, rest = e.partition(".")
    return f"{dom}.{prefix}_{rest}"


def watched(cfg: dict[str, Any], views: list[dict[str, Any]], roles: dict[str, str] | None) -> list[str]:
    """Entidades cuya falta de conexión merece un aviso: termostatos, la marcha de las máquinas y los roles del cerebro."""
    out: dict[str, None] = {}
    for t in cfg.get("therms") or []:
        for k in ("temp", "setpoint"):
            if t.get(k):
                out.setdefault(t[k], None)
    for g in cfg.get("groups") or []:
        for m in g.get("members") or []:
            out.setdefault(m, None)
    for key in (cfg.get("tsched") or {}):
        if isinstance(key, str) and key.startswith("climate."):
            out.setdefault(key, None)
    for v in views:
        on = (v["panel"].get("header") or {}).get("on")
        if on:
            out.setdefault(full_id(on, v["prefix"]), None)
    for role in ("power", "supply_setpoint", "outdoor_temp"):
        if roles and roles.get(role):
            out.setdefault(roles[role], None)
    return list(out)


def problems(cfg: dict[str, Any], views: list[dict[str, Any]], get: Callable[[str], tuple[str, str] | None], heat: dict[str, Any] | None) -> dict[str, tuple[str, str, float]]:
    """Lo que está mal ahora: {clave: (tipo, mensaje, segundos que debe mantenerse para avisar)}.

    `get(entity_id)` da (estado, nombre) o None si la entidad no existe. `heat` es {"mode", "cmp", "roles"} del cerebro.
    """
    a = normalize(cfg.get("alerts"))
    out: dict[str, tuple[str, str, float]] = {}
    if a["kinds"]["fault"]:
        for v in views:
            for sec in v["panel"]["sections"]:
                for it in sec["items"]:
                    if it.get("type") != "fault":
                        continue
                    eid = full_id(it["e"], v["prefix"]); s = get(eid)
                    if s and s[0].strip().lower() not in _FAULT_OK:
                        out[f"fault:{eid}"] = ("fault", f"{v.get('name') or v['panel'].get('nav', 'Máquina')}: {it.get('label') or 'fallo'} = {s[0]}", FAULT_HOLD)
    if a["kinds"]["offline"]:
        for eid in watched(cfg, views, (heat or {}).get("roles")):
            s = get(eid)
            if s and s[0] == "unavailable":
                out[f"offline:{eid}"] = ("offline", f"{s[1] or eid} lleva sin conexión", a["offline_min"] * 60)
    if a["kinds"]["disagree"] and heat and heat.get("mode") == "shadow":
        c = heat.get("cmp")
        if c and ((not c.get("machine")) or (c.get("supply_delta") is not None and c["supply_delta"] > 1.0)):
            out["disagree:brain"] = ("disagree", "El cerebro de calefacción en sombra no coincide con la instalación (marcha/paro o impulsión)", a["disagree_min"] * 60)
    if a["kinds"]["active_stop"] and heat and heat.get("active_stop"):
        out["active_stop:brain"] = ("active_stop", f"El control real de la calefacción se paró solo: {heat['active_stop']}. La máquina conserva la última consigna escrita; vuelve a gobernarla tu instalación.", 0)
    return out


class Tracker:
    """Decide cuándo un problema avisa: debe mantenerse, no se repite antes de `repeat` y avisa una vez al resolverse."""

    def __init__(self) -> None:
        self._since: dict[str, float] = {}
        self._sent: dict[str, tuple[float, str, str]] = {}

    def update(self, now: float, active: dict[str, tuple[str, str, float]], repeat: float) -> tuple[list[tuple[str, str, str]], list[tuple[str, str, str]]]:
        raised, cleared = [], []
        for key, (kind, msg, hold) in active.items():
            since = self._since.setdefault(key, now)
            last = self._sent.get(key)
            if now - since >= hold and (last is None or now - last[0] >= repeat):
                self._sent[key] = (now, kind, msg)
                raised.append((key, kind, msg))
        for key in [k for k in self._since if k not in active]:
            del self._since[key]
            sent = self._sent.pop(key, None)
            if sent:
                cleared.append((key, sent[1], sent[2]))
        return raised, cleared

    def reset(self) -> None:
        self._since.clear(); self._sent.clear()

    def active(self) -> list[dict[str, Any]]:
        return [{"key": k, "since": s, "notified": k in self._sent} for k, s in self._since.items()]


class Runner:
    """Revisa cada minuto y manda las notificaciones. Solo lee estados y llama a `notify`."""

    def __init__(self, hass, get_config: Callable[[], dict], get_heat: Callable[[], dict | None], load_views: Callable[[dict], Any]) -> None:
        self.hass, self._cfg, self._heat, self._load = hass, get_config, get_heat, load_views
        self.tracker = Tracker()
        self.log: deque = deque(maxlen=LOG_MAX)
        self._unsub = None
        self._views: list[dict[str, Any]] = []
        self._views_key = ""

    def start(self) -> None:
        from homeassistant.helpers.event import async_track_time_interval  # noqa: PLC0415
        self._unsub = async_track_time_interval(self.hass, self._tick, timedelta(minutes=1))

    def stop(self) -> None:
        if self._unsub:
            self._unsub(); self._unsub = None

    async def _tick(self, _now) -> None:
        await self.async_evaluate(time.time())

    def _get(self, eid: str):
        s = self.hass.states.get(eid)
        return None if s is None else (s.state, s.attributes.get("friendly_name") or "")

    async def async_evaluate(self, now: float) -> None:
        cfg = self._cfg(); a = normalize(cfg.get("alerts"))
        if not a["on"] or not a["notify"]:
            self.tracker.reset()
            return
        key = json.dumps([cfg.get("machines"), cfg.get("machine")], sort_keys=True, default=str)
        if key != self._views_key:
            self._views, self._views_key = await self._load(cfg), key
        act = problems(cfg, self._views, self._get, self._heat())
        raised, cleared = self.tracker.update(now, act, a["repeat_hours"] * 3600)
        house = cfg.get("title") or "Casa"
        for _key, kind, msg in raised:
            await self._send(a["notify"], f"{house}: {TITLES[kind]}", msg, kind, now)
        for _key, kind, msg in cleared:
            await self._send(a["notify"], f"{house}: resuelto", msg, kind, now)

    async def _send(self, services: list[str], title: str, message: str, kind: str, now: float) -> dict[str, list[str]]:
        sent, errors = [], []
        for full in services:
            name = full.split(".", 1)[1]
            if not self.hass.services.has_service("notify", name):
                errors.append(f"{full}: el servicio no existe"); continue
            try:
                await asyncio.wait_for(self.hass.services.async_call("notify", name, {"title": title, "message": message}, blocking=True), 20)
                sent.append(full)
            except Exception as err:  # noqa: BLE001 - un móvil caído no debe parar los demás avisos
                errors.append(f"{full}: {type(err).__name__}")
                _LOGGER.warning("Aviso no enviado a %s: %s", full, err)
        self.log.appendleft({"ts": now, "kind": kind, "title": title, "message": message, "sent": sent, "errors": errors})
        return {"sent": sent, "errors": errors}

    async def send_test(self, services: list[str], house: str) -> dict[str, list[str]]:
        return await self._send(services, f"{house}: aviso de prueba", "Si lees esto, las notificaciones de esta casa llegan a este dispositivo.", "test", time.time())

    def status(self) -> dict[str, Any]:
        return {"log": list(self.log), "active": self.tracker.active()}
