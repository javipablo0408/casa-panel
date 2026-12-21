"""Previsión del tiempo para el cerebro de calefacción: pura, sin Home Assistant.

La previsión llega de una entidad `weather` de Home Assistant (Met.no, AEMET, etc.): no hace falta clave ni pagar nada.
Del pronóstico por horas se sacan unos pocos números que el cerebro entiende:

* temperatura exterior prevista a +3 h y a +6 h (el suelo radiante responde en horas, no en minutos),
* mínima y máxima de las próximas 12 h,
* nubosidad media de las próximas 6 h y un **índice de sol esperado** (0 a 1) que combina la altura del sol, calculada
  a partir de la latitud y la longitud de la casa, con la nubosidad prevista.

El índice de sol es una estimación para mirar, no una medida: no conoce la orientación de las ventanas ni las sombras.
Hoy no entra en ningún cálculo; solo se muestra.
"""
from __future__ import annotations

import datetime as dt
import math
from typing import Any, Sequence

MAX_AGE_S = 3 * 3600.0      # una previsión más vieja que esto no se usa
DEFAULTS = {"use": False, "weight": 0.5}
WEIGHT_RANGE = (0.0, 1.0)

# Si la previsión no trae cloud_coverage, la nubosidad se deduce de la condición de Home Assistant.
CONDITION_CLOUD: dict[str, float] = {
    "sunny": 0.0, "clear-night": 0.0, "partlycloudy": 0.5, "cloudy": 0.9, "fog": 0.9, "windy": 0.3, "windy-variant": 0.6,
    "rainy": 1.0, "pouring": 1.0, "snowy": 1.0, "snowy-rainy": 1.0, "hail": 1.0, "lightning": 1.0, "lightning-rainy": 1.0,
    "exceptional": 0.5,
}
UNKNOWN_CLOUD = 0.5


def _num(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _ts(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if not isinstance(value, str):
        return None
    try:
        d = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.timestamp()


def solar_elevation(lat: float, lon: float, ts: float) -> float:
    """Altura del sol sobre el horizonte en grados (aproximación de la NOAA, con error de décimas de grado)."""
    d = dt.datetime.fromtimestamp(ts, dt.timezone.utc)
    hours = d.hour + d.minute / 60 + d.second / 3600
    g = 2 * math.pi / 365 * (d.timetuple().tm_yday - 1 + (hours - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    solar_minutes = hours * 60 + eqt + 4 * lon
    ha = math.radians(solar_minutes / 4 - 180)
    lat_r = math.radians(lat)
    cosz = math.sin(lat_r) * math.sin(decl) + math.cos(lat_r) * math.cos(decl) * math.cos(ha)
    return math.degrees(math.asin(max(-1.0, min(1.0, cosz))))


def parse(items: Sequence[Any]) -> list[dict[str, float | None]]:
    """Pasa la lista de Home Assistant a puntos ordenados por hora. Se descartan los que no traen hora o temperatura."""
    pts: list[dict[str, float | None]] = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        ts, temp = _ts(it.get("datetime")), _num(it.get("temperature"))
        if ts is None or temp is None:
            continue
        cloud = _num(it.get("cloud_coverage"))
        if cloud is not None:
            frac = max(0.0, min(1.0, cloud / 100.0))
        else:
            frac = CONDITION_CLOUD.get(str(it.get("condition", "")), UNKNOWN_CLOUD)
        pts.append({"ts": ts, "temp": temp, "cloud": frac})
    pts.sort(key=lambda p: p["ts"])
    return pts


def _at(pts: list[dict[str, float | None]], ts: float) -> float | None:
    """Temperatura interpolada a la hora `ts`; None si la previsión no llega hasta ahí."""
    if len(pts) < 2 or ts < pts[0]["ts"] or ts > pts[-1]["ts"]:
        return None
    for a, b in zip(pts, pts[1:]):
        if a["ts"] <= ts <= b["ts"]:
            span = b["ts"] - a["ts"]
            return float(a["temp"]) if span <= 0 else float(a["temp"]) + (float(b["temp"]) - float(a["temp"])) * (ts - a["ts"]) / span
    return None


def summarize(items: Sequence[Any], now_ts: float, lat: float | None = None, lon: float | None = None) -> dict[str, Any] | None:
    """Resumen de la previsión por horas. None si no hay datos suficientes para mirar hacia delante."""
    pts = parse(items)
    ahead = [p for p in pts if now_ts <= p["ts"] <= now_ts + 12 * 3600]
    if len(ahead) < 3:
        return None
    t3, t6 = _at(pts, now_ts + 3 * 3600), _at(pts, now_ts + 6 * 3600)
    temps = [float(p["temp"]) for p in ahead]
    six = [p for p in pts if now_ts <= p["ts"] <= now_ts + 6 * 3600]
    cloud6 = sum(float(p["cloud"]) for p in six) / len(six) if six else None
    solar6 = None
    if lat is not None and lon is not None and pts:
        acc = 0.0
        for h in range(6):
            mid = now_ts + (h + 0.5) * 3600
            nearest = min(pts, key=lambda p: abs(p["ts"] - mid))
            if abs(nearest["ts"] - mid) > 2 * 3600:
                acc = float("nan")
                break
            elev = solar_elevation(lat, lon, mid)
            acc += max(0.0, math.sin(math.radians(elev))) * (1.0 - float(nearest["cloud"]))
        solar6 = None if math.isnan(acc) else acc / 6
    r = lambda v, n=1: None if v is None else round(v, n)  # noqa: E731
    return {"t3": r(t3), "t6": r(t6), "tmin": r(min(temps)), "tmax": r(max(temps)),
            "cloud6": r(None if cloud6 is None else cloud6 * 100, 0), "solar6": r(solar6, 2), "points": len(ahead)}


def blend(t_now: float, t3: float | None, t6: float | None, weight: float) -> float:
    """Temperatura exterior con la que se calcula la curva: la de ahora y la prevista, según el peso (0 = solo la actual)."""
    future = [t for t in (t3, t6) if t is not None]
    if not future or weight <= 0:
        return t_now
    w = min(1.0, weight)
    return (1 - w) * t_now + w * (sum(future) / len(future))
