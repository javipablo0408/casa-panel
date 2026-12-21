"""Modelo térmico de cada habitación (puro: no usa Home Assistant).

Cada habitación tiene dos números que Casa Panel aprende de los datos, sin pedir metros ni aislamiento:

    dT/dt = a · (impulsión − T)  −  b · (T − T exterior)

`a` es cuánto calor gana por cada grado de diferencia con el agua que le llega (solo cuando le llega calor) y `b` cuánto pierde
hacia el exterior. Una habitación grande o con pérdidas acaba con números distintos a una pequeña y aislada.

Cómo aprende:
- Parte de valores prudentes según el tipo de emisor (`EMITTERS`) y los afina con microajustes: un paso pequeño por vez, siempre dentro de un
  pasillo alrededor de la base (`CORRIDOR`). Nunca se borra lo aprendido.
- Memoria larga: cada tramo de temperatura exterior (`BIN_EDGES`) acumula sus propios datos y olvida muy despacio (`DECAY`). Lo aprendido
  en enero no toca lo de abril, y un tramo con pocos datos no se usa.
- Cada hora se predice la temperatura de la hora siguiente y se mide el error. Ese error decide la confianza y deshace solo los ajustes que
  empeoran la predicción. Si el error sube de forma sostenida (una reforma, un emisor nuevo), el tramo vuelve a aprender poco a poco.

Los pasos, el pasillo, los umbrales y los valores base de cada emisor son elecciones de diseño, no valores medidos: hay que ajustarlos con datos.
"""
from __future__ import annotations

import math
import re
from typing import Any, Sequence

BIN_EDGES = (0.0, 5.0, 10.0, 15.0)
NBINS = len(BIN_EDGES) + 1
BIN_LABELS = ("menos de 0 °C", "0 a 5 °C", "5 a 10 °C", "10 a 15 °C", "15 °C o más")

SAMPLE_MIN_S = 1800     # un dato cada 30 min como mucho
SAMPLE_MAX_S = 5400     # si pasa más tiempo entre dos lecturas, el hueco se descarta
DECAY = 0.9999          # olvido por dato de ese tramo (vida media: unos 7.000 datos, meses de uso)
PRIOR_N = 20.0          # peso (en datos) de los valores base al empezar
MIN_N = 60              # datos de un tramo antes de empezar a ajustarlo (unas 30 h de calefacción y reposo)
MIN_MOVE = 0.01         # un ajuste menor que el 1 % de la base no se hace: ya está donde toca
STEP = 0.05             # un ajuste mueve cada número, como mucho, el 5 % de su valor base
CORRIDOR = (0.4, 2.5)   # lo aprendido no sale de [0,4 · base, 2,5 · base] sin que lo amplíe el instalador
REVIEW_K = 24           # predicciones (unas 24 h) tras un ajuste antes de decidir si se queda
FREEZE_S = 3 * 86400    # un ajuste deshecho no se vuelve a probar en ese tramo durante tres días
PRED_S = 3600           # horizonte de la predicción
CONF_N = 96             # predicciones medidas (unos 4 días) para fiarse de un tramo
CONF_ERR = 0.4          # error medio (°C) por debajo del cual el modelo se considera fiable
DRIFT_S = 3 * 86400     # tiempo de error alto sostenido para tratarlo como un cambio físico
MAX_LOG = 40
A_MIN = B_MIN = 0.002
HORIZON_MIN = 120.0     # horizonte por omisión de la impulsión mínima (sin horario cercano)

EMITTERS: dict[str, tuple[float, float]] = {"floor": (0.03, 0.03), "radiator": (0.06, 0.03), "unknown": (0.04, 0.03)}
EMITTER_LABELS = {"floor": "Suelo radiante", "radiator": "Radiadores", "unknown": "Sin determinar"}
_FLOOR = re.compile(r"suelo|radiante|floor|underfloor")
_RADIATOR = re.compile(r"radiador|radiator")
INERTIA_FLOOR_MIN = 240.0     # minutos por grado a partir de los cuales una zona responde como suelo radiante
INERTIA_RADIATOR_MAX = 120.0  # y por debajo de los cuales responde como un radiador

_SUMS = ("suu", "suv", "svv", "suy", "svy")


def _finite(*xs: Any) -> bool:
    return all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in xs)


def _clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def bin_of(t_out: float) -> int:
    """Tramo de temperatura exterior (0 a NBINS - 1)."""
    for i, edge in enumerate(BIN_EDGES):
        if t_out < edge:
            return i
    return NBINS - 1


def infer_emitter(name: str, manual: str | None = None, inertia: float | None = None) -> str:
    """Tipo de emisor: el que elige el instalador; si no, el que dice el nombre; si no, el que se mide por la inercia aprendida."""
    if manual in ("floor", "radiator"):
        return manual
    n = (name or "").lower()
    if _FLOOR.search(n):
        return "floor"
    if _RADIATOR.search(n):
        return "radiator"
    if inertia is not None and math.isfinite(inertia):
        if inertia >= INERTIA_FLOOR_MIN:
            return "floor"
        if inertia <= INERTIA_RADIATOR_MAX:
            return "radiator"
    return "unknown"


def _prior(a0: float, b0: float) -> dict[str, float]:
    """Datos «virtuales» que mantienen los números en su valor base mientras no hay datos reales."""
    return {"n": 0.0, "suu": 100.0 * PRIOR_N, "suv": 0.0, "svv": 100.0 * PRIOR_N, "suy": 100.0 * a0 * PRIOR_N, "svy": 100.0 * b0 * PRIOR_N}


def _pe() -> dict[str, Any]:
    return {"n": 0, "ema": None, "slow": None}


def new(emitter: str = "unknown") -> dict[str, Any]:
    emitter = emitter if emitter in EMITTERS else "unknown"
    a0, b0 = EMITTERS[emitter]
    return {"emitter": emitter, "base": [a0, b0], "bins": [_prior(a0, b0) for _ in range(NBINS)], "p": [[a0, b0] for _ in range(NBINS)],
            "pe": [_pe() for _ in range(NBINS)], "chg": [None] * NBINS, "frozen": [0.0] * NBINS, "drift": [0.0] * NBINS,
            "last": None, "pend": None, "adj_ts": 0.0, "log": [], "n_total": 0, "boot": 0.0}


def rebase(m: dict[str, Any], emitter: str) -> bool:
    """Cambia el tipo de emisor. Solo se vuelve a partir de cero si aún no se ha aprendido nada: lo aprendido nunca se borra."""
    if emitter == m["emitter"] or emitter not in EMITTERS:
        return False
    if m["n_total"] >= MIN_N:
        m["emitter"] = emitter   # se anota, pero la base y lo aprendido se quedan
        return True
    fresh = new(emitter)
    for k in ("bins", "p", "base", "emitter"):
        m[k] = fresh[k]
    return True


def _solve(bn: dict[str, float]) -> tuple[float, float] | None:
    det = bn["suu"] * bn["svv"] - bn["suv"] ** 2
    if det <= 1e-9:
        return None
    a = (bn["svv"] * bn["suy"] - bn["suv"] * bn["svy"]) / det
    b = (bn["suu"] * bn["svy"] - bn["suv"] * bn["suy"]) / det
    return (a, b) if _finite(a, b) else None


def _add(bn: dict[str, float], u: float, v: float, y: float, w: float) -> None:
    d = DECAY ** w
    for k in _SUMS:
        bn[k] *= d
    bn["n"] = bn["n"] * d + w
    bn["suu"] += w * u * u
    bn["suv"] += w * u * v
    bn["svv"] += w * v * v
    bn["suy"] += w * u * y
    bn["svy"] += w * v * y


def predict_temp(a: float, b: float, temp: float, supply: float | None, heating: bool, t_out: float, hours: float) -> float:
    """Temperatura dentro de `hours` si la impulsión y el exterior se mantienen."""
    aa = a if (heating and supply is not None) else 0.0
    k = aa + b
    if k <= 1e-9:
        return temp
    t_inf = (aa * (supply if aa else 0.0) + b * t_out) / k
    return t_inf + (temp - t_inf) * math.exp(-k * hours)


def _log(m: dict[str, Any], ts: float, what: str, i: int, a: Sequence[float], b: Sequence[float]) -> None:
    m["log"].append({"ts": round(ts), "what": what, "bin": i, "a": [round(a[0], 4), round(a[1], 4)], "b": [round(b[0], 4), round(b[1], 4)]})
    del m["log"][:-MAX_LOG]


def _review(m: dict[str, Any], i: int, now_ts: float) -> None:
    ch = m["chg"][i]
    mean = ch["sum"] / max(ch["k"], 1)
    if ch["err0"] is not None and mean > ch["err0"] * 1.2 + 0.03:
        cur = m["p"][i]
        _log(m, now_ts, "deshecho", i, (cur[0], ch["prev"][0]), (cur[1], ch["prev"][1]))
        m["p"][i] = list(ch["prev"])
        m["frozen"][i] = now_ts + FREEZE_S
    m["chg"][i] = None


def _record_err(m: dict[str, Any], i: int, err: float, now_ts: float) -> None:
    pe = m["pe"][i]
    pe["n"] += 1
    pe["ema"] = err if pe["ema"] is None else 0.05 * err + 0.95 * pe["ema"]
    pe["slow"] = err if pe["slow"] is None else 0.003 * err + 0.997 * pe["slow"]
    ch = m["chg"][i]
    if ch is not None:
        ch["sum"] += err
        ch["k"] += 1
        if ch["k"] >= REVIEW_K:
            _review(m, i, now_ts)
    # error alto y sostenido: algo cambió en la habitación. No se borra nada: el tramo pesa menos y vuelve a aprender.
    if pe["n"] >= 100 and pe["ema"] > 2 * pe["slow"] + 0.3:
        if m["drift"][i] == 0:
            m["drift"][i] = now_ts
        elif now_ts - m["drift"][i] >= DRIFT_S:
            bn = m["bins"][i]
            for k in ("n", *_SUMS):
                bn[k] *= 0.2
            _log(m, now_ts, "cambio físico", i, m["p"][i], m["p"][i])
            pe["slow"] = pe["ema"]
            m["drift"][i] = 0.0
    else:
        m["drift"][i] = 0.0


def _adjust(m: dict[str, Any], now_ts: float) -> bool:
    a0, b0 = m["base"]
    moved = False
    for i, bn in enumerate(m["bins"]):
        if bn["n"] < MIN_N or now_ts < m["frozen"][i] or m["chg"][i] is not None:
            continue
        th = _solve(bn)
        if th is None:
            continue
        ta, tb = _clamp(th[0], a0 * CORRIDOR[0], a0 * CORRIDOR[1]), _clamp(th[1], b0 * CORRIDOR[0], b0 * CORRIDOR[1])
        pa, pb = m["p"][i]
        na, nb = pa + _clamp(ta - pa, -STEP * a0, STEP * a0), pb + _clamp(tb - pb, -STEP * b0, STEP * b0)
        na, nb = max(na, A_MIN), max(nb, B_MIN)
        if abs(na - pa) < MIN_MOVE * a0 and abs(nb - pb) < MIN_MOVE * b0:
            continue
        m["chg"][i] = {"ts": round(now_ts), "prev": [pa, pb], "err0": m["pe"][i]["ema"], "sum": 0.0, "k": 0}
        m["p"][i] = [na, nb]
        _log(m, now_ts, "ajuste", i, (pa, na), (pb, nb))
        moved = True
    return moved


def observe(m: dict[str, Any], now_ts: float, temp: float | None, t_out: float | None, supply: float | None, heating: bool,
            weight: float = 1.0) -> bool:
    """Una lectura de la habitación. Devuelve si cambió algo que merezca guardarse."""
    if not _finite(now_ts) or temp is None or t_out is None or not _finite(temp, t_out) or not (5.0 <= temp <= 40.0):
        return False
    sup = supply if (supply is not None and _finite(supply) and 10.0 <= supply <= 80.0) else None
    last = m["last"]
    if last is None or now_ts < last["ts"] or now_ts - last["ts"] > SAMPLE_MAX_S:
        m["last"] = {"ts": now_ts, "temp": temp, "tout": t_out, "sup": sup, "heat": bool(heating)}
        m["pend"] = None
        return True
    if now_ts - last["ts"] < SAMPLE_MIN_S:
        return False
    hours = (now_ts - last["ts"]) / 3600
    tout_avg = (last["tout"] + t_out) / 2
    i = bin_of(tout_avg)
    changed = True
    # 1) ¿venció la predicción de hace una hora?
    pend = m["pend"]
    if pend is not None and now_ts >= pend["due"]:
        if now_ts - pend["due"] <= SAMPLE_MAX_S and pend["heat"] == bool(heating):
            _record_err(m, pend["bin"], abs(temp - pend["pred"]), now_ts)
        m["pend"] = None
    # 2) dato para la regresión
    y = (temp - last["temp"]) / hours
    # Un intervalo en el que la calefacción empezó o paró a medias no sirve para separar lo que gana de lo que pierde: se salta.
    if abs(y) <= 6.0 and bool(last["heat"]) == bool(heating):
        through = bool(heating) and last["sup"] is not None
        t_mid = (last["temp"] + temp) / 2        # punto medio: el error de discretizar es de segundo orden
        u = (last["sup"] - t_mid) if through else 0.0
        v = -(t_mid - tout_avg)
        _add(m["bins"][i], u, v, y, _clamp(weight, 0.05, 1.0))
        m["n_total"] += 1
    # 3) predicción nueva para dentro de una hora
    if m["pend"] is None:
        a, b = m["p"][bin_of(t_out)]
        m["pend"] = {"due": now_ts + PRED_S, "pred": predict_temp(a, b, temp, sup, bool(heating), t_out, PRED_S / 3600), "bin": bin_of(t_out), "heat": bool(heating)}
    m["last"] = {"ts": now_ts, "temp": temp, "tout": t_out, "sup": sup, "heat": bool(heating)}
    # 4) microajustes, como mucho una vez por hora
    if now_ts - m["adj_ts"] >= 3600:
        m["adj_ts"] = now_ts
        _adjust(m, now_ts)
    return changed


def params_at(m: dict[str, Any], t_out: float) -> tuple[float, float]:
    a, b = m["p"][bin_of(t_out)]
    return a, b


def confident(m: dict[str, Any], t_out: float) -> bool:
    """¿Predice bien este tramo de temperatura exterior? Solo entonces se puede usar en una decisión."""
    i = bin_of(t_out)
    pe = m["pe"][i]
    return bool(m["bins"][i]["n"] >= MIN_N and pe["n"] >= CONF_N and pe["ema"] is not None and pe["ema"] <= CONF_ERR)


def min_supply(a: float, b: float, temp: float, setpoint: float, t_out: float, horizon_min: float, lo: float, hi: float) -> float | None:
    """La impulsión más baja que lleva la habitación a su consigna dentro de `horizon_min` minutos (o la mantiene si ya está en ella)."""
    if a <= 1e-6 or not _finite(a, b, temp, setpoint, t_out, horizon_min):
        return None
    h = max(horizon_min, 15.0) / 60
    k = a + b
    e = math.exp(-k * h)
    t_inf = setpoint if temp >= setpoint else (setpoint - temp * e) / (1 - e)
    return round(_clamp((t_inf * k - b * t_out) / a, lo, hi), 1)


def time_to_reach(a: float, b: float, temp: float, setpoint: float, t_out: float, supply: float) -> float | None:
    """Minutos que tarda en llegar a la consigna con esa impulsión (None si con ella nunca llegaría)."""
    if temp >= setpoint:
        return 0.0
    k = a + b
    if k <= 1e-9 or not _finite(temp, setpoint, t_out, supply):
        return None
    t_inf = (a * supply + b * t_out) / k
    if t_inf <= setpoint + 0.05:
        return None
    return -math.log((setpoint - t_inf) / (temp - t_inf)) / k * 60


def preheat_lag(a: float, b: float, temp: float, setpoint: float, t_out: float, supply: float, mins_to_start: float | None, lag_max: float) -> float:
    """Minutos de adelanto: lo que tarda en subir a la consigna desde la temperatura que tendrá al empezar el horario."""
    t_start = predict_temp(a, b, temp, None, False, t_out, mins_to_start / 60) if mins_to_start is not None and mins_to_start > 0 else temp
    mins = time_to_reach(a, b, t_start, setpoint, t_out, supply)
    return lag_max if mins is None else round(_clamp(mins, 0.0, lag_max), 1)


def view(m: dict[str, Any], t_out: float | None) -> dict[str, Any]:
    """Lo que enseña el panel de esta habitación."""
    cur = bin_of(t_out) if t_out is not None and _finite(t_out) else None
    bins = []
    for i in range(NBINS):
        bn, pe = m["bins"][i], m["pe"][i]
        bins.append({"label": BIN_LABELS[i], "n": round(bn["n"]), "a": round(m["p"][i][0], 4), "b": round(m["p"][i][1], 4),
                     "err": None if pe["ema"] is None else round(pe["ema"], 2), "predictions": pe["n"],
                     "ok": bool(bn["n"] >= MIN_N and pe["n"] >= CONF_N and pe["ema"] is not None and pe["ema"] <= CONF_ERR), "pending_review": m["chg"][i] is not None})
    return {"emitter": m["emitter"], "emitter_label": EMITTER_LABELS[m["emitter"]], "base": {"a": m["base"][0], "b": m["base"][1]}, "bin": cur,
            "confident": cur is not None and confident(m, t_out), "samples": m["n_total"], "bins": bins, "log": list(m["log"][-6:]), "boot": m["boot"]}


def replay(m: dict[str, Any], timeline: Sequence[tuple[float, float | None, float | None, float | None, bool]], weight: float = 0.3) -> int:
    """Arranca el modelo con lecturas pasadas (ts, temperatura, exterior, impulsión, calentando), con poco peso. Devuelve cuántas usó."""
    used = 0
    for ts, temp, tout, sup, heat in timeline:
        if observe(m, ts, temp, tout, sup, heat, weight):
            used += 1
    return used


def load(raw: Any) -> dict[str, Any]:
    """Estado guardado → estado válido. Cualquier cosa rara se corrige o se descarta; nunca lanza."""
    try:
        if not isinstance(raw, dict):
            return new()
        base = new(raw.get("emitter") if raw.get("emitter") in EMITTERS else "unknown")
        a0, b0 = base["base"]
        rb = raw.get("base")
        if isinstance(rb, list) and len(rb) == 2 and _finite(*rb) and rb[0] > 0 and rb[1] > 0:
            base["base"] = [float(rb[0]), float(rb[1])]
            a0, b0 = base["base"]
        for i in range(NBINS):
            for key, dst in (("bins", base["bins"]), ("p", base["p"]), ("pe", base["pe"]), ("chg", base["chg"]), ("frozen", base["frozen"]), ("drift", base["drift"])):
                src = raw.get(key)
                if not isinstance(src, list) or len(src) != NBINS:
                    continue
                v = src[i]
                if key == "bins" and isinstance(v, dict) and all(_finite(v.get(k)) for k in ("n", *_SUMS)):
                    dst[i] = {k: float(v[k]) for k in ("n", *_SUMS)}
                elif key == "p" and isinstance(v, list) and len(v) == 2 and _finite(*v):
                    dst[i] = [_clamp(float(v[0]), max(a0 * CORRIDOR[0], A_MIN), a0 * CORRIDOR[1]), _clamp(float(v[1]), max(b0 * CORRIDOR[0], B_MIN), b0 * CORRIDOR[1])]
                elif key == "pe" and isinstance(v, dict) and isinstance(v.get("n"), int) and not isinstance(v.get("n"), bool):
                    e, s = v.get("ema"), v.get("slow")
                    dst[i] = {"n": max(0, min(v["n"], 10**7)), "ema": float(e) if _finite(e) else None, "slow": float(s) if _finite(s) else None}
                elif key == "chg" and isinstance(v, dict) and _finite(v.get("sum"), v.get("k"), v.get("ts")) and isinstance(v.get("prev"), list) and len(v["prev"]) == 2 and _finite(*v["prev"]):
                    e0 = v.get("err0")
                    dst[i] = {"ts": v["ts"], "prev": [float(v["prev"][0]), float(v["prev"][1])], "err0": float(e0) if _finite(e0) else None, "sum": float(v["sum"]), "k": int(v["k"])}
                elif key in ("frozen", "drift") and _finite(v):
                    dst[i] = float(v)
        last = raw.get("last")
        if isinstance(last, dict) and _finite(last.get("ts"), last.get("temp"), last.get("tout")) and (last.get("sup") is None or _finite(last.get("sup"))):
            base["last"] = {"ts": float(last["ts"]), "temp": float(last["temp"]), "tout": float(last["tout"]),
                            "sup": None if last.get("sup") is None else float(last["sup"]), "heat": bool(last.get("heat"))}
        pend = raw.get("pend")
        if isinstance(pend, dict) and _finite(pend.get("due"), pend.get("pred")) and isinstance(pend.get("bin"), int) and 0 <= pend["bin"] < NBINS:
            base["pend"] = {"due": float(pend["due"]), "pred": float(pend["pred"]), "bin": pend["bin"], "heat": bool(pend.get("heat"))}
        if _finite(raw.get("adj_ts")):
            base["adj_ts"] = float(raw["adj_ts"])
        if _finite(raw.get("n_total")):
            base["n_total"] = max(0, min(int(raw["n_total"]), 10**9))
        if _finite(raw.get("boot")):
            base["boot"] = float(raw["boot"])
        log = raw.get("log")
        if isinstance(log, list):
            for e in log[-MAX_LOG:]:
                if isinstance(e, dict) and e.get("what") in ("ajuste", "deshecho", "cambio físico") and isinstance(e.get("bin"), int) and _finite(e.get("ts")) \
                        and isinstance(e.get("a"), list) and len(e["a"]) == 2 and isinstance(e.get("b"), list) and len(e["b"]) == 2 and _finite(*e["a"], *e["b"]):
                    base["log"].append({"ts": round(e["ts"]), "what": e["what"], "bin": e["bin"], "a": [float(e["a"][0]), float(e["a"][1])], "b": [float(e["b"][0]), float(e["b"][1])]})
        return base
    except Exception:  # noqa: BLE001 - un estado guardado dañado nunca debe impedir arrancar
        return new()
