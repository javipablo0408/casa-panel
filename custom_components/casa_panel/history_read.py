"""Lectura del historial de Home Assistant (solo lectura) para arrancar el modelo de cada habitación y revisar una instalación.

No llama a ningún servicio ni escribe nada: lee la base de datos del registro (recorder) con la API de historial y el resto son
funciones puras sobre listas de lecturas. Por omisión Home Assistant guarda unos 10 días, así que sirve de punto de partida con poco
peso; el aprendizaje de verdad lo acumula Casa Panel.
"""
from __future__ import annotations

import bisect
import datetime as dt
import math
from typing import Any, Sequence

from . import model as tmodel

STEP_S = 1800
MAX_DAYS = 30
BAD = ("unknown", "unavailable", "none", "")


class HistoryError(Exception):
    """El historial no se puede leer; el mensaje es lo que ve el instalador."""


def _f(raw: Any) -> float | None:
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def numeric(rows: Sequence[tuple[float, str, dict]], attr: str | None = None) -> list[tuple[float, float | None]]:
    """[(ts, estado, atributos)] → [(ts, valor)]. Un estado no disponible deja un hueco (None) hasta la siguiente lectura buena."""
    out: list[tuple[float, float | None]] = []
    for ts, st, attrs in rows:
        raw = (attrs or {}).get(attr) if attr else st
        out.append((float(ts), None if str(st).lower() in BAD else _f(raw)))
    out.sort(key=lambda r: r[0])
    return out


def value_at(series: Sequence[tuple[float, Any]], ts: float, max_age: float | None = None) -> Any:
    """Último valor conocido a esa hora. Home Assistant solo anota los cambios, así que una consigna que no se movió en días sigue valiendo;
    un sensor que se cayó deja un hueco (None) explícito. `max_age` solo se usa si se quiere descartar lo antiguo."""
    i = bisect.bisect_right([p[0] for p in series], ts) - 1
    if i < 0 or (max_age is not None and ts - series[i][0] > max_age):
        return None
    return series[i][1]


def state_at(rows: Sequence[tuple[float, str, dict]], ts: float) -> str | None:
    i = bisect.bisect_right([r[0] for r in rows], ts) - 1
    return None if i < 0 else str(rows[i][1]).lower()


def zone_timeline(temp: Sequence, setpoint: Sequence, t_out: Sequence, supply: Sequence, power: Sequence, start: float, end: float,
                  step: float = STEP_S) -> list[tuple[float, float, float, float | None, bool]]:
    """Lecturas cada 30 min de una habitación: (hora, temperatura, exterior, impulsión, ¿le llegaba calor?).

    «Le llegaba calor» es una aproximación: la máquina en marcha y la habitación por debajo de su consigna."""
    keys_t, keys_o = [p[0] for p in temp], [p[0] for p in t_out]
    out: list[tuple[float, float, float, float | None, bool]] = []
    ts = start
    while ts <= end:
        t, to = _at(temp, keys_t, ts), _at(t_out, keys_o, ts)
        if t is not None and to is not None:
            sp, sup = value_at(setpoint, ts), value_at(supply, ts)
            on = state_at(power, ts) == "on"
            out.append((ts, t, to, sup, bool(on and sp is not None and t < sp)))
        ts += step
    return out


def _at(series: Sequence, keys: Sequence[float], ts: float) -> float | None:
    i = bisect.bisect_right(keys, ts) - 1
    return None if i < 0 else series[i][1]


def bootstrap(m: dict[str, Any], timeline: Sequence, now_ts: float, weight: float = 0.3) -> int:
    """Arranca el modelo de una habitación sin datos propios con su historial. Devuelve cuántas lecturas usó (0 si ya tenía datos)."""
    if m["n_total"] >= 20 or m.get("boot"):
        return 0
    used = tmodel.replay(m, timeline, weight)
    m["last"], m["pend"], m["boot"] = None, None, float(now_ts)     # el modelo vivo empieza de cero sobre lo pasado: no se mezclan horas
    return used


def audit(samples: Sequence[dict[str, Any]], cap: float, margin: float = 3.0, small: float = 0.5) -> dict[str, Any]:
    """Cuánto tiempo la máquina trabajó con la impulsión casi al máximo cuando ninguna habitación estaba lejos de su consigna.

    `samples`: una por cada 30 min, {"ts", "on", "supply", "zones": [{"temp", "setpoint"}]}. No mide ahorro: dice dónde hay margen."""
    on_n = high_n = waste_n = 0
    sup_sum = waste_sup = 0.0
    days: dict[str, int] = {}
    for s in samples:
        if not s.get("on") or s.get("supply") is None:
            continue
        on_n += 1
        sup_sum += s["supply"]
        if s["supply"] < cap - margin:
            continue
        high_n += 1
        deficits = [max(z["setpoint"] - z["temp"], 0.0) for z in s["zones"]]
        if deficits and max(deficits) <= small:
            waste_n += 1
            waste_sup += s["supply"]
            day = dt.datetime.fromtimestamp(s["ts"]).date().isoformat()
            days[day] = days.get(day, 0) + 1
    h = STEP_S / 3600
    top = sorted(days.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return {"samples": len(samples), "hours_on": round(on_n * h, 1), "hours_high": round(high_n * h, 1), "hours_margin": round(waste_n * h, 1),
            "share_margin": None if high_n == 0 else round(waste_n / high_n, 2), "avg_supply": None if on_n == 0 else round(sup_sum / on_n, 1),
            "avg_supply_margin": None if waste_n == 0 else round(waste_sup / waste_n, 1), "cap": cap, "margin": margin, "small": small,
            "days": [{"day": d, "hours": round(n * h, 1)} for d, n in top]}


def model_gap(samples: Sequence[dict[str, Any]], models: dict[str, dict[str, Any]], lo: float, hi: float) -> dict[str, Any]:
    """Qué impulsión habrían pedido los modelos de las habitaciones (solo donde predicen bien) frente a la que se usó."""
    n = over = 0
    gap = used = need_sum = 0.0
    for s in samples:
        if not s.get("on") or s.get("supply") is None:
            continue
        needs, ok = [], True
        for z in s["zones"]:
            if z["setpoint"] - z["temp"] <= 0:
                continue
            m = models.get(z["name"])
            if m is None or not tmodel.confident(m, z["tout"]):
                ok = False
                break
            a, b = tmodel.params_at(m, z["tout"])
            v = tmodel.min_supply(a, b, z["temp"], z["setpoint"], z["tout"], tmodel.HORIZON_MIN, lo, hi)
            if v is None:
                ok = False
                break
            needs.append(v)
        if not ok or not needs:
            continue
        need = max(needs)
        n += 1
        used += s["supply"]
        need_sum += need
        gap += s["supply"] - need
        over += s["supply"] - need > 1.0
    h = STEP_S / 3600
    return {"samples": n, "hours": round(n * h, 1), "avg_used": None if n == 0 else round(used / n, 1), "avg_need": None if n == 0 else round(need_sum / n, 1),
            "avg_gap": None if n == 0 else round(gap / n, 1), "share_over": None if n == 0 else round(over / n, 2)}


async def async_fetch(hass, entity_ids: Sequence[str], start: dt.datetime, end: dt.datetime) -> dict[str, list[tuple[float, str, dict]]]:
    """Lee del registro histórico (solo lectura) los cambios de esas entidades. Lanza `HistoryError` con un motivo claro si no se puede."""
    ids = [e for e in dict.fromkeys(entity_ids) if e]
    try:
        from homeassistant.components.recorder import get_instance, history
    except ImportError as err:  # pragma: no cover
        raise HistoryError("Esta versión de Home Assistant no trae el registro histórico") from err
    try:
        instance = get_instance(hass)
    except Exception as err:  # noqa: BLE001 - el recorder puede no estar cargado
        raise HistoryError("El registro histórico (recorder) no está activo en esta casa") from err

    def _read() -> dict[str, list]:
        return history.get_significant_states(hass, start, end, ids, None, include_start_time_state=True, significant_changes_only=False,
                                              minimal_response=False, no_attributes=False)

    try:
        raw = await instance.async_add_executor_job(_read)
    except Exception as err:  # noqa: BLE001 - cualquier fallo de la base de datos se explica, no se propaga
        raise HistoryError(f"No se pudo leer el historial: {err}") from err
    out: dict[str, list[tuple[float, str, dict]]] = {}
    for eid, states in (raw or {}).items():
        rows = []
        for st in states:
            when = getattr(st, "last_updated", None) or getattr(st, "last_changed", None)
            if when is None:
                continue
            rows.append((when.timestamp(), str(st.state), dict(getattr(st, "attributes", None) or {})))
        out[eid] = rows
    return out
