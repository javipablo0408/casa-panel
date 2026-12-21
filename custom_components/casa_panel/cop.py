"""COP medido de la máquina: energía térmica entregada entre energía eléctrica consumida.

Pura y sin Home Assistant. Cada ciclo recibe la potencia térmica y la eléctrica (en W o kW, según la unidad del sensor) y las integra en el
tiempo: de ahí salen los kWh de cada día, el COP del día, el COP por tramo de temperatura exterior y, si el instalador usa el modelo o la
previsión, una comparación entre los días «con» y «sin» (que es una comparación, no una prueba: el tiempo de cada día es distinto).

Solo cuentan los intervalos en que la máquina consume de verdad (`MIN_RUN_W`): con la bomba sola o en reposo no hay COP que medir. Una
potencia térmica negativa (desescarche) se suma tal cual, porque es calor que la máquina pierde y baja el COP real.
"""
from __future__ import annotations

import math
from typing import Any

from .model import BIN_LABELS, bin_of

UNITS = {"w": 1.0, "kw": 1000.0, "mw": 1_000_000.0}
MIN_RUN_W = 150.0          # por debajo, la máquina está parada o solo mueve la bomba: no se integra
MAX_GAP_S = 300.0          # entre dos lecturas, más que esto es un hueco (reinicio, sensor caído): no se inventa lo que pasó
TH_RANGE = (-30000.0, 60000.0)   # W: fuera de aquí la lectura es un fallo del sensor
EL_RANGE = (0.0, 40000.0)
COP_RANGE = (0.0, 10.0)    # un COP fuera de esto no se enseña como valor
MAX_DAYS = 120
MIN_DAY_KWH = 1.0          # un día con menos de 1 kWh eléctrico no dice nada
MIN_KWH_SHOWN = 2.0        # tramo o periodo con menos energía eléctrica que esto no enseña COP
MIN_DAYS_COMPARE = 3
EPS = 1e-6                 # la suma de muchos intervalos deja restos de coma flotante justo en los umbrales


def _num(v: Any, default: float = 0.0) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default


def to_watts(value: Any, unit: Any) -> float | None:
    """Lectura de potencia en W; None si no es un número o la unidad no se reconoce."""
    v = _num(value, float("nan"))
    factor = UNITS.get(str(unit or "").strip().lower())
    if math.isnan(v) or factor is None:
        return None
    return v * factor


def new() -> dict[str, Any]:
    return {"days": [], "day": None, "last": None, "bins": [[0.0, 0.0, 0.0] for _ in BIN_LABELS]}


def load(raw: Any) -> dict[str, Any]:
    """Estado guardado; lo que no cuadra se descarta sin fallar."""
    st = new()
    if not isinstance(raw, dict):
        return st
    for d in (raw.get("days") if isinstance(raw.get("days"), list) else [])[-MAX_DAYS:]:
        if isinstance(d, dict) and isinstance(d.get("day"), str):
            th, el, h = _num(d.get("th")), _num(d.get("el")), _num(d.get("h"))
            if el >= 0 and h >= 0:
                st["days"].append({"day": d["day"], "th": round(th, 3), "el": round(el, 3), "h": round(h, 3), "winter": bool(d.get("winter", True)), "with": bool(d.get("with"))})
    d = raw.get("day")
    if isinstance(d, dict) and isinstance(d.get("day"), str):
        st["day"] = {"day": d["day"], "th": _num(d.get("th")), "el": max(0.0, _num(d.get("el"))), "h": max(0.0, _num(d.get("h"))), "winter": bool(d.get("winter", True)), "with": bool(d.get("with"))}
    b = raw.get("bins")
    if isinstance(b, list) and len(b) == len(BIN_LABELS):
        for i, row in enumerate(b):
            if isinstance(row, list) and len(row) == 3:
                st["bins"][i] = [_num(row[0]), max(0.0, _num(row[1])), max(0.0, _num(row[2]))]
    return st


def _close(st: dict[str, Any]) -> None:
    d = st["day"]
    st["day"] = None
    if d and d["el"] >= MIN_DAY_KWH - EPS:
        st["days"].append({"day": d["day"], "th": round(d["th"], 3), "el": round(d["el"], 3), "h": round(d["h"], 3), "winter": d["winter"], "with": d["with"]})
        del st["days"][:-MAX_DAYS]


def sample(st: dict[str, Any], now_ts: float, day: str, th_w: float | None, el_w: float | None, t_out: float | None, winter: bool, used: bool) -> None:
    """Integra esta lectura. Con una lectura inválida se corta la integración (el siguiente intervalo no cuenta)."""
    ok = th_w is not None and el_w is not None and TH_RANGE[0] <= th_w <= TH_RANGE[1] and EL_RANGE[0] <= el_w <= EL_RANGE[1]
    last = st["last"]
    st["last"] = [now_ts, th_w, el_w] if ok else None
    if st["day"] is not None and st["day"]["day"] != day:
        _close(st)
    if not ok or not last:
        return
    dt = now_ts - last[0]
    if not 0 < dt <= MAX_GAP_S:
        return
    th, el = (last[1] + th_w) / 2, (last[2] + el_w) / 2     # media de las dos lecturas del intervalo
    if el < MIN_RUN_W:
        return
    hours = dt / 3600
    if st["day"] is None:
        st["day"] = {"day": day, "th": 0.0, "el": 0.0, "h": 0.0, "winter": bool(winter), "with": False}
    d = st["day"]
    d["th"] += th * hours / 1000
    d["el"] += el * hours / 1000
    d["h"] += hours
    d["winter"] = d["winter"] and bool(winter)       # un día que tuvo algo de verano no cuenta como de invierno
    d["with"] = d["with"] or bool(used)
    if winter and t_out is not None and math.isfinite(t_out):
        b = st["bins"][bin_of(t_out)]
        b[0] += th * hours / 1000
        b[1] += el * hours / 1000
        b[2] += hours


def instant(th_w: float | None, el_w: float | None) -> float | None:
    """COP de este momento; None si la máquina no consume o la lectura no es creíble."""
    if th_w is None or el_w is None or el_w < MIN_RUN_W:
        return None
    c = th_w / el_w
    return round(c, 2) if COP_RANGE[0] <= c <= COP_RANGE[1] else None


def _cop(th: float, el: float) -> float | None:
    if el < MIN_KWH_SHOWN - EPS:
        return None
    c = th / el
    return round(c, 2) if COP_RANGE[0] <= c <= COP_RANGE[1] else None


def summarize(st: dict[str, Any]) -> dict[str, Any]:
    days = list(st["days"])
    today = st["day"]
    last = days[-14:]
    winter = [d for d in days[-30:] if d["winter"]]
    bins = [{"label": BIN_LABELS[i], "hours": round(b[2], 1), "th": round(b[0], 1), "el": round(b[1], 1), "cop": _cop(b[0], b[1])} for i, b in enumerate(st["bins"])]
    with_, without = [d for d in days if d["winter"] and d["with"]], [d for d in days if d["winter"] and not d["with"]]
    compare = None
    if len(with_) >= MIN_DAYS_COMPARE and len(without) >= MIN_DAYS_COMPARE:
        cw = _cop(sum(d["th"] for d in with_), sum(d["el"] for d in with_))
        cn = _cop(sum(d["th"] for d in without), sum(d["el"] for d in without))
        if cw is not None and cn is not None:
            compare = {"with": cw, "without": cn, "days_with": len(with_), "days_without": len(without), "delta": round(cw - cn, 2)}
    return {"today": None if not today else {"day": today["day"], "th": round(today["th"], 2), "el": round(today["el"], 2), "hours": round(today["h"], 2), "cop": _cop(today["th"], today["el"])},
            "days": [{"day": d["day"], "th": d["th"], "el": d["el"], "hours": d["h"], "cop": _cop(d["th"], d["el"]), "winter": d["winter"], "with": d["with"]} for d in last],
            "winter_30": {"days": len(winter), "th": round(sum(d["th"] for d in winter), 1), "el": round(sum(d["el"] for d in winter), 1),
                          "cop": _cop(sum(d["th"] for d in winter), sum(d["el"] for d in winter))},
            "bins": bins, "compare": compare, "recorded": len(days)}
