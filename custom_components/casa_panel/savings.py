"""Medición de ahorro con el contador de energía: pura, sin Home Assistant.

Cada día se anota cuánta energía ha consumido la casa (lectura de un contador en kWh) y cuánto frío ha hecho, como **grados-día de
calefacción** (cuánto por debajo de 18 °C ha estado la temperatura exterior media). El cociente kWh por grado-día quita el efecto
de que un día haga más frío que otro. Después se compara el de los días con la previsión del tiempo en uso con el de los días sin
ella.

Es una medida honesta, no una demostración. Solo corrige el frío exterior: no sabe de la ocupación, del agua caliente, de la
fotovoltaica ni de los cambios de tarifa, y comparar semanas distintas mete ruido. Por eso no da ningún porcentaje hasta tener
unos días de cada tipo, y lo marca como provisional hasta tener dos semanas.
"""
from __future__ import annotations

import math
from typing import Any

HDD_BASE = 18.0            # por debajo de esta temperatura exterior media se cuenta como día de calefacción
MIN_HDD_DAY = 3.0          # días más templados que esto no entran: el cociente kWh/grado-día se dispara con pocos grados-día
MIN_DAYS = 7               # días de cada tipo para dar una cifra (provisional)
READY_DAYS = 14            # días de cada tipo para darla por fiable
MAX_DAYS = 400             # historial que se guarda
MIN_SPAN_S = 20 * 3600     # un día se da por bueno si se observó al menos 20 h
MIN_TEMP_COVER = 0.8       # y si se conoció la temperatura exterior durante el 80 % de ese tiempo
MODE_FRACTION = 0.95       # un día es «con previsión» (o «sin ella») si estuvo así el 95 % del tiempo
MAX_GAP_S = 3600.0         # un hueco entre lecturas más largo que esto no se da por medido

UNITS = {"kwh": 1.0, "wh": 0.001, "mwh": 1000.0}


def new() -> dict[str, Any]:
    return {"day": None, "first_ts": 0.0, "last_ts": 0.0, "start_kwh": 0.0, "last_kwh": 0.0, "temp_acc": 0.0, "temp_dt": 0.0,
            "fc_dt": 0.0, "dt": 0.0, "bad": False, "days": []}


def _num(v: Any, default: float = 0.0) -> float:
    if isinstance(v, bool):
        return default
    try:
        out = float(v)
    except (TypeError, ValueError):
        return default
    return out if math.isfinite(out) else default


def load(raw: Any) -> dict[str, Any]:
    """Lee el estado guardado sin fiarse de él: lo desconocido se ignora y lo corrupto vuelve a su valor por defecto."""
    st = new()
    if not isinstance(raw, dict):
        return st
    if isinstance(raw.get("day"), str) and len(raw["day"]) == 10:
        st["day"] = raw["day"]
        for k in ("first_ts", "last_ts", "start_kwh", "last_kwh", "temp_acc", "temp_dt", "fc_dt", "dt"):
            st[k] = _num(raw.get(k))
        st["bad"] = raw.get("bad") is True
    days = []
    for d in (raw.get("days") if isinstance(raw.get("days"), list) else [])[-MAX_DAYS:]:
        if not isinstance(d, dict) or not isinstance(d.get("date"), str) or d.get("mode") not in ("with", "without", "mixed"):
            continue
        days.append({"date": d["date"][:10], "kwh": round(max(_num(d.get("kwh")), 0.0), 2), "hdd": round(max(_num(d.get("hdd")), 0.0), 2),
                     "tmean": round(_num(d.get("tmean")), 1), "mode": d["mode"]})
    st["days"] = days
    return st


def to_kwh(value: Any, unit: Any) -> float | None:
    """Lectura del contador en kWh; None si no es un número o la unidad no se reconoce."""
    v = _num(value, float("nan"))
    factor = UNITS.get(str(unit or "").strip().lower())
    if math.isnan(v) or factor is None:
        return None
    return v * factor


def _close(st: dict[str, Any]) -> None:
    """Cierra el día en curso: se guarda solo si se observó lo bastante y el contador no se reinició."""
    if not st["day"] or st["bad"]:
        return
    span = st["last_ts"] - st["first_ts"]
    if span < MIN_SPAN_S or st["dt"] <= 0 or st["temp_dt"] < MIN_TEMP_COVER * span:
        return
    kwh = st["last_kwh"] - st["start_kwh"]
    if kwh < 0:
        return
    tmean = st["temp_acc"] / st["temp_dt"]
    frac = st["fc_dt"] / st["dt"]
    mode = "with" if frac >= MODE_FRACTION else "without" if frac <= 1 - MODE_FRACTION else "mixed"
    st["days"].append({"date": st["day"], "kwh": round(kwh, 2), "hdd": round(max(HDD_BASE - tmean, 0.0), 2), "tmean": round(tmean, 1), "mode": mode})
    del st["days"][:-MAX_DAYS]


def sample(st: dict[str, Any], ts: float, day: str, kwh: float | None, t_out: float | None, forecast_on: bool) -> None:
    """Anota una lectura. `day` es la fecha local (AAAA-MM-DD); al cambiar, se cierra el día anterior."""
    if kwh is None or not math.isfinite(kwh) or kwh < 0:
        return
    if st["day"] != day:
        _close(st)
        st.update(day=day, first_ts=ts, last_ts=ts, start_kwh=kwh, last_kwh=kwh, temp_acc=0.0, temp_dt=0.0, fc_dt=0.0, dt=0.0, bad=False)
        return
    dt = min(max(ts - st["last_ts"], 0.0), MAX_GAP_S)
    if t_out is not None and math.isfinite(t_out):
        st["temp_acc"] += t_out * dt
        st["temp_dt"] += dt
    st["dt"] += dt
    if forecast_on:
        st["fc_dt"] += dt
    if kwh < st["last_kwh"] - 0.01:     # el contador volvió a cero: ese día no sirve
        st["bad"] = True
    st["last_kwh"], st["last_ts"] = kwh, ts


def _group(days: list[dict[str, Any]]) -> dict[str, Any]:
    kwh, hdd = sum(d["kwh"] for d in days), sum(d["hdd"] for d in days)
    return {"n": len(days), "kwh": round(kwh, 1), "hdd": round(hdd, 1), "kwh_per_hdd": round(kwh / hdd, 2) if hdd > 0 else None}


def summarize(st: dict[str, Any]) -> dict[str, Any]:
    """Resultado de la medición: días válidos de cada tipo, kWh por grado-día y diferencia."""
    good = [d for d in st["days"] if d["hdd"] >= MIN_HDD_DAY and d["kwh"] > 0]
    withf = _group([d for d in good if d["mode"] == "with"])
    without = _group([d for d in good if d["mode"] == "without"])
    n = min(withf["n"], without["n"])
    delta = None
    if n >= MIN_DAYS and withf["kwh_per_hdd"] and without["kwh_per_hdd"]:
        delta = round((withf["kwh_per_hdd"] / without["kwh_per_hdd"] - 1.0) * 100.0, 1)
    state = "ready" if n >= READY_DAYS else "provisional" if n >= MIN_DAYS else "collecting"
    today = None
    if st["day"]:
        today = {"day": st["day"], "kwh": round(max(st["last_kwh"] - st["start_kwh"], 0.0), 2), "hours": round((st["last_ts"] - st["first_ts"]) / 3600, 1)}
    return {"state": state, "delta_pct": delta, "with": withf, "without": without, "recorded": len(st["days"]), "valid": len(good),
            "mixed": sum(1 for d in good if d["mode"] == "mixed"), "valid_compared": withf["n"] + without["n"], "missing": max(MIN_DAYS - n, 0), "today": today,
            "hdd_base": HDD_BASE, "min_days": MIN_DAYS, "ready_days": READY_DAYS, "last": st["days"][-14:]}
