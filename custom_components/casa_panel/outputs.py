"""Salidas de los termostatos: relés (electroválvulas) que siguen la consigna con una banda de histéresis.

La regla es la de las automatizaciones «EV … Control por modo global»:

* modo calor: se enciende la salida si la temperatura baja de «consigna − margen» y se apaga si sube de «consigna + margen»;
* modo frío: al revés;
* dentro de la banda no se toca nada, así la salida conserva su estado.

Se reevalúa cuando cambia la temperatura o la consigna del termostato, al cambiar el modo o el margen, al arrancar Home Assistant y
cada 5 minutos, para corregir un relé que se haya quedado desfasado. Sin lectura válida no se toca ninguna salida.
Solo se llama al servicio de un relé cuando su estado real es distinto del que toca.

Opcionalmente (`prop`, apagado por omisión) un termostato puede usar un ciclo proporcional en vez de la histéresis: en cada periodo la
salida está abierta una parte que crece con lo lejos que está de su consigna. Así una habitación casi en su consigna recibe poco tiempo de
válvula abierta y una lejana, casi todo, en lugar de abrir y cerrar del todo con cada cruce de la banda. Es un reparto sencillo basado en el
déficit de esa habitación; no es un modelo térmico.

La parte que decide (`decide`, `duty`, `phase`) es pura y se prueba sin Home Assistant.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import math
import re
from typing import Any

from . import dewpoint

_LOGGER = logging.getLogger(__name__)

MODES = ("heat", "cool")
MARGIN_MIN, MARGIN_MAX, DEFAULT_MARGIN = 0.1, 2.0, 0.3
DOMAINS = ("switch", "valve", "input_boolean")
MAX_SWITCHES, MAX_ITEMS = 8, 200
PROP_PERIOD = (5.0, 60.0, 15.0)    # minutos: mínimo, máximo y valor por omisión del periodo del ciclo proporcional
PROP_BAND = (0.3, 5.0, 1.0)        # °C de déficit a partir de los cuales la salida está abierta todo el periodo
PROP_MIN_ON_S = 180.0              # una electroválvula no se abre ni se cierra por menos de esto
DEFAULT: dict[str, Any] = {"mode": "heat", "margin": DEFAULT_MARGIN, "items": {}, "dew": dict(dewpoint.DEFAULTS)}

_ENTITY = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
_ON = ("on", "open", "opening")
_OFF = ("off", "closed", "closing")
_BAD = ("unavailable", "unknown", "", None)


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or v in _BAD:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def decide(mode: str, actual: float, setpoint: float, margin: float) -> str | None:
    """«on» si hay que encender la salida, «off» si hay que apagarla y None si la temperatura está dentro de la banda."""
    low, high = setpoint - margin, setpoint + margin
    if mode == "cool":
        return "on" if actual > high else "off" if actual < low else None
    return "on" if actual < low else "off" if actual > high else None


def duty(mode: str, actual: float, setpoint: float, band: float, margin: float) -> float:
    """Parte del periodo con la salida abierta (0 a 1): 0 por encima de «consigna + margen» y 1 con un déficit de `band` o más."""
    deficit = (actual - setpoint) if mode == "cool" else (setpoint - actual)
    return min(max((deficit + margin) / (band + margin), 0.0), 1.0)


def phase(now_ts: float, period_s: float, d: float, min_on_s: float = PROP_MIN_ON_S) -> tuple[str, float | None]:
    """(«on» o «off» ahora, segundos hasta el siguiente cambio). El periodo se reparte en «abierta» y «cerrada» y ninguna parte dura menos de
    `min_on_s`: un reparto tan corto se redondea a 0 o a todo el periodo en vez de mover la válvula a golpes."""
    if d * period_s < min_on_s:
        return "off", None
    if (1.0 - d) * period_s < min_on_s:
        return "on", None
    on_s = d * period_s
    pos = now_ts % period_s
    return ("on", on_s - pos) if pos < on_s else ("off", period_s - pos)


def _now() -> float:
    return dt.datetime.now().timestamp()


def validate(value: Any) -> dict[str, Any]:
    """Valida {mode, margin, items: {clave: {on, switches, respect_off}}}; devuelve una copia limpia."""
    if not isinstance(value, dict):
        raise ValueError("salidas: formato no válido")
    mode = value.get("mode", "heat")
    if mode not in MODES:
        raise ValueError("el modo global debe ser calor o frío")
    margin = value.get("margin", DEFAULT_MARGIN)
    if isinstance(margin, bool) or not isinstance(margin, (int, float)) or not (MARGIN_MIN <= margin <= MARGIN_MAX):
        raise ValueError(f"el margen debe estar entre {MARGIN_MIN:g} y {MARGIN_MAX:g} °C")
    try:
        dew = dewpoint.validate(value.get("dew"), None, "Condensación")
    except ValueError as err:
        raise ValueError(str(err)) from err
    items = value.get("items") or {}
    if not isinstance(items, dict) or len(items) > MAX_ITEMS:
        raise ValueError(f"salidas: hasta {MAX_ITEMS} termostatos")
    out: dict[str, dict[str, Any]] = {}
    owner: dict[str, str] = {}
    for key, e in items.items():
        if not isinstance(key, str) or not (1 <= len(key) <= 80):
            raise ValueError("clave de termostato no válida")
        if not isinstance(e, dict):
            raise ValueError(f"{key}: salidas no válidas")
        sw = e.get("switches") or []
        if not isinstance(sw, list) or len(sw) > MAX_SWITCHES:
            raise ValueError(f"{key}: hasta {MAX_SWITCHES} salidas por termostato")
        clean_sw: list[str] = []
        for s in sw:
            if not isinstance(s, str) or not _ENTITY.match(s) or s.split(".")[0] not in DOMAINS:
                raise ValueError(f"{key}: «{s}» no es un relé válido (switch, valve o input_boolean)")
            if s not in clean_sw:
                clean_sw.append(s)
        on = bool(e.get("on", False))
        if on and not clean_sw:
            raise ValueError(f"{key}: para activar las salidas elige al menos un relé")
        if on:
            for s in clean_sw:
                if s in owner:
                    raise ValueError(f"{s} ya lo controla {owner[s]}: un relé solo puede seguir a un termostato")
                owner[s] = key
        humidity = e.get("humidity") or None
        if humidity is not None and (not isinstance(humidity, str) or not _ENTITY.match(humidity) or humidity.split(".")[0] != "sensor"):
            raise ValueError(f"{key}: la sonda de humedad debe ser un sensor")
        guard = e.get("dew", True)
        if not isinstance(guard, bool):
            raise ValueError(f"{key}: «proteger contra condensación» debe ser verdadero o falso")
        out[key] = {"on": on, "switches": clean_sw, "respect_off": bool(e.get("respect_off", True)), "humidity": humidity, "dew": guard}
        if e.get("prop") is not None:
            p = e["prop"]
            if not isinstance(p, dict) or set(p) - {"on", "period_min", "band"}:
                raise ValueError(f"{key}: el ciclo proporcional no es válido")
            if not isinstance(p.get("on", False), bool):
                raise ValueError(f"{key}: el ciclo proporcional debe ser verdadero o falso")
            clean = {"on": bool(p.get("on", False))}
            for field, (lo, hi, default), label in (("period_min", PROP_PERIOD, "el periodo"), ("band", PROP_BAND, "la banda")):
                v = p.get(field, default)
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not (lo <= v <= hi):
                    raise ValueError(f"{key}: {label} del ciclo proporcional debe estar entre {lo:g} y {hi:g}")
                clean[field] = float(v)
            out[key]["prop"] = clean
    return {"mode": mode, "margin": float(margin), "items": out, "dew": dew}


def known(hass, cfg: dict[str, Any], key: str) -> bool:
    """¿Existe ese termostato? Solo los que tienen temperatura y consigna propias: un climate o uno de sonda y consigna."""
    if key.startswith("climate."):
        return hass.states.get(key) is not None
    if key.startswith("therm:"):
        return any("therm:" + t.get("id", "") == key for t in cfg.get("therms", []))
    return False


class Runner:
    def __init__(self, hass, get_config):
        self.hass, self._cfg = hass, get_config
        self.last: dict[str, dict[str, Any]] = {}
        self.log: list[dict[str, Any]] = []
        self._unsub_time = None
        self._unsub_state = None
        self._unsub_start = None
        self._watched: frozenset[str] = frozenset()
        self._timers: dict[str, Any] = {}      # próximo cambio de cada salida en ciclo proporcional
        self._dew: dict[str, dewpoint.Verdict] = {}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ ciclo de vida
    def start(self):
        from homeassistant.helpers.event import async_track_time_interval  # noqa: PLC0415
        from homeassistant.helpers.start import async_at_started  # noqa: PLC0415
        self._unsub_time = async_track_time_interval(self.hass, self._tick, dt.timedelta(minutes=5))
        self._resubscribe()
        # Como «al arrancar Home Assistant» del YAML: con HA ya en marcha se evalúa ya; si no, cuando termine de arrancar.
        self._unsub_start = async_at_started(self.hass, self._started)

    def stop(self):
        for name in ("_unsub_time", "_unsub_state", "_unsub_start"):
            fn = getattr(self, name)
            if fn:
                fn()
                setattr(self, name, None)
        for key in list(self._timers):
            self._wake(key, None)

    def _wake(self, key: str, delay: float | None) -> None:
        """Programa (o cancela) la reevaluación justo en el próximo cambio del ciclo proporcional."""
        old = self._timers.pop(key, None)
        if old:
            old()
        if delay is not None:
            from homeassistant.helpers.event import async_call_later  # noqa: PLC0415
            self._timers[key] = async_call_later(self.hass, delay + 1.0, self._woke)

    async def _woke(self, now):
        await self.async_evaluate()

    async def _started(self, hass):
        await self.async_evaluate()

    async def _tick(self, now):
        await self.async_evaluate()

    def config_changed(self):
        """El instalador guardó: se vuelven a vigilar las entidades y se evalúa en el momento."""
        self._resubscribe()
        self.hass.async_create_task(self.async_evaluate())

    # ------------------------------------------------------------------ lectura
    def _settings(self) -> dict[str, Any]:
        cfg = self._cfg().get("outputs") or DEFAULT
        return {"mode": cfg.get("mode", "heat"), "margin": float(cfg.get("margin", DEFAULT_MARGIN)), "items": cfg.get("items") or {},
                "dew": dewpoint.settings(cfg.get("dew"))}

    def _entities(self, key: str) -> list[str]:
        if key.startswith("therm:"):
            t = next((x for x in self._cfg().get("therms", []) if "therm:" + x.get("id", "") == key), None)
            return [e for e in ((t or {}).get("temp"), (t or {}).get("setpoint")) if e]
        return [key] if key.startswith("climate.") else []

    def _resubscribe(self):
        from homeassistant.helpers.event import async_track_state_change_event  # noqa: PLC0415
        s = self._settings()
        want = frozenset(e for k, it in s["items"].items() if it.get("on") for e in self._entities(k))
        if s["mode"] == "cool" and s["dew"]["enabled"]:
            # En frío también cuentan la humedad de cada termostato y la sonda fría: si cambian, hay que revaluar.
            want |= frozenset(e for k, it in s["items"].items() if it.get("on") and it.get("dew", True)
                              for e in (it.get("humidity"), s["dew"].get("surface_sensor")) if e)
        if want == self._watched and self._unsub_state:
            return
        if self._unsub_state:
            self._unsub_state()
            self._unsub_state = None
        self._watched = want
        if want:
            self._unsub_state = async_track_state_change_event(self.hass, list(want), self._on_state)

    async def _on_state(self, event):
        await self.async_evaluate()

    def _read(self, key: str) -> tuple[float, float, str] | None:
        """(temperatura, consigna, estado del termostato) o None si falta alguna lectura válida."""
        if key.startswith("climate."):
            st = self.hass.states.get(key)
            if st is None or st.state in ("unavailable", "unknown"):
                return None
            actual, setpoint = _num(st.attributes.get("current_temperature")), _num(st.attributes.get("temperature"))
            return None if actual is None or setpoint is None else (actual, setpoint, st.state)
        ents = self._entities(key)
        if len(ents) != 2:
            return None
        ts, ss = self.hass.states.get(ents[0]), self.hass.states.get(ents[1])
        actual, setpoint = _num(ts.state if ts else None), _num(ss.state if ss else None)
        return None if actual is None or setpoint is None else (actual, setpoint, "on")

    # ------------------------------------------------------------------ decisión y escritura
    async def async_evaluate(self):
        async with self._lock:
            s = self._settings()
            for key in [k for k in self.last if not (s["items"].get(k) or {}).get("on")]:
                self.last.pop(key, None)
            for key in [k for k in self._timers if not (s["items"].get(k) or {}).get("on")]:
                self._wake(key, None)
            for key, item in s["items"].items():
                if item.get("on"):
                    await self._evaluate_one(key, item, s)

    async def _evaluate_one(self, key: str, item: dict[str, Any], s: dict[str, Any]):
        r = self._read(key)
        now = _now()
        if r is None:
            self._wake(key, None)
            self.last[key] = {"target": None, "reason": "sin lectura: no se toca ninguna salida", "ts": now}
            return
        actual, setpoint, hvac = r
        verdict = self._dew_verdict(key, item, s, actual)
        share = None
        if item.get("respect_off", True) and hvac == "off":
            target, reason = "off", "termostato apagado"
            self._wake(key, None)
        elif verdict is not None and verdict.blocked:
            # Riesgo de condensación: se cierra ya (cerrar siempre es seguro) y no se vuelve a abrir hasta que pase.
            target, reason = "off", verdict.reason
            self._wake(key, None)
        elif (item.get("prop") or {}).get("on"):
            p = item["prop"]
            share = duty(s["mode"], actual, setpoint, p["band"], s["margin"])
            target, change = phase(now, p["period_min"] * 60.0, share)
            reason = f"ciclo proporcional: abierta el {round(share * 100)} % del periodo"
            self._wake(key, change)
        else:
            self._wake(key, None)
            target = decide(s["mode"], actual, setpoint, s["margin"])
            reason = "dentro de la banda" if target is None else ("pide " + ("calor" if (target == "on") == (s["mode"] == "heat") else "parar"))
        self.last[key] = {"target": target, "actual": actual, "setpoint": setpoint, "reason": reason, "ts": now,
                          "dew": None if verdict is None else verdict.public()}
        if share is not None:
            self.last[key]["duty"] = round(share, 2)
        if target is None:
            return
        for sw in item.get("switches", []):
            await self._drive(key, sw, target, actual, setpoint)

    def _humidity_of(self, key: str, item: dict[str, Any]) -> float | None:
        """Humedad del termostato: su sonda propia o, en un climate, la que él mismo da."""
        if item.get("humidity"):
            st = self.hass.states.get(item["humidity"])
            return None if st is None else _num(st.state)
        if key.startswith("climate."):
            st = self.hass.states.get(key)
            return None if st is None else _num(st.attributes.get("current_humidity"))
        return None

    def _dew_verdict(self, key: str, item: dict[str, Any], s: dict[str, Any], actual: float) -> dewpoint.Verdict | None:
        """Solo en modo frío, con la protección activa en la casa y en ese termostato."""
        if s["mode"] != "cool" or not s["dew"]["enabled"] or not item.get("dew", True):
            self._dew.pop(key, None)
            return None
        sensor = s["dew"].get("surface_sensor")
        surface = None
        if sensor:
            ss = self.hass.states.get(sensor)
            surface = None if ss is None else _num(ss.state)
        prev = key in self._dew and self._dew[key].blocked
        v = dewpoint.evaluate(prev, actual, self._humidity_of(key, item), surface, s["dew"]["margin"], s["dew"]["min_surface"])
        self._dew[key] = v
        return v

    async def _drive(self, key: str, switch: str, target: str, actual: float, setpoint: float):
        st = self.hass.states.get(switch)
        if st is None or st.state in ("unavailable", "unknown"):
            self._note(key, switch, target, actual, setpoint, "sin conexión: no se escribe")
            return
        if (target == "on" and st.state in _ON) or (target == "off" and st.state in _OFF):
            return
        domain = switch.split(".")[0]
        service = ("open_valve" if target == "on" else "close_valve") if domain == "valve" else ("turn_on" if target == "on" else "turn_off")
        try:
            await self.hass.services.async_call(domain, service, {"entity_id": switch}, blocking=False)
            self._note(key, switch, target, actual, setpoint, "aplicada")
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Salida %s de %s: no se pudo escribir: %s", switch, key, err)
            self._note(key, switch, target, actual, setpoint, f"error: {err}")

    def status(self) -> dict[str, Any]:
        return {"last": {k: dict(v) for k, v in self.last.items()}, "log": list(self.log[-15:])}

    def _note(self, key, switch, target, actual, setpoint, result):
        self.log.append({"key": key, "switch": switch, "target": target, "actual": actual, "setpoint": setpoint, "result": result,
                         "ts": dt.datetime.now().timestamp()})
        del self.log[:-40]
