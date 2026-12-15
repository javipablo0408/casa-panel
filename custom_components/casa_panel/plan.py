"""Horarios semanales propios: sustituyen a los `schedule.*` de Home Assistant para que una casa nueva no necesite crearlos.

Un horario es una lista de bloques `{"days": [0..6], "start": "HH:MM", "end": "HH:MM"}` (0 = lunes). Mientras algún
bloque cubre el instante actual, el horario está «on»; el resto del tiempo, «off». Un bloque no cruza la medianoche:
para una franja nocturna se escriben dos (hasta «24:00» un día y desde «00:00» el siguiente).

Módulo puro, sin Home Assistant: devuelve lo mismo que una entidad `schedule` (estado y próximo cambio).
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

WEEK = 7 * 1440
MAX_BLOCKS = 100
_HHMM = re.compile(r"^(\d{1,2}):(\d{2})$")


class PlanError(ValueError):
    """Un horario mal formado."""


def minutes(text: Any, what: str) -> int:
    m = _HHMM.match(text.strip()) if isinstance(text, str) else None
    if not m:
        raise PlanError(f"{what}: hora no válida «{text}» (usa HH:MM)")
    h, mi = int(m.group(1)), int(m.group(2))
    if mi > 59 or h > 24 or (h == 24 and mi != 0):
        raise PlanError(f"{what}: hora fuera de rango «{text}»")
    return h * 60 + mi


def normalize(blocks: Any, what: str = "plan") -> list[dict[str, Any]]:
    """Valida un horario y lo devuelve ordenado y con las horas escritas como HH:MM."""
    if blocks in (None, ""):
        return []
    if not isinstance(blocks, list):
        raise PlanError(f"{what}: debe ser una lista de bloques")
    if len(blocks) > MAX_BLOCKS:
        raise PlanError(f"{what}: demasiados bloques (máximo {MAX_BLOCKS})")
    out = []
    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            raise PlanError(f"{what}[{i}]: cada bloque es un objeto")
        days = b.get("days")
        if not isinstance(days, list) or not days or any(isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 6 for d in days):
            raise PlanError(f"{what}[{i}].days: lista de días de 0 (lunes) a 6 (domingo)")
        start, end = minutes(b.get("start"), f"{what}[{i}].start"), minutes(b.get("end"), f"{what}[{i}].end")
        if start >= end:
            raise PlanError(f"{what}[{i}]: la hora de inicio debe ser anterior a la de fin (una franja nocturna se divide en dos bloques)")
        out.append({"days": sorted(set(days)), "start": f"{start // 60:02d}:{start % 60:02d}", "end": f"{end // 60:02d}:{end % 60:02d}"})
    return sorted(out, key=lambda b: (b["days"], b["start"]))


def _spans(blocks: list[dict[str, Any]]) -> list[tuple[int, int]]:
    """Intervalos [inicio, fin) en minutos desde el lunes 00:00, fundidos y circulares (el domingo enlaza con el lunes)."""
    raw = sorted((d * 1440 + minutes(b["start"], "plan"), d * 1440 + minutes(b["end"], "plan")) for b in blocks for d in b["days"])
    merged: list[list[int]] = []
    for s, e in raw:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    if len(merged) > 1 and merged[0][0] == 0 and merged[-1][1] == WEEK:  # la semana empalma consigo misma
        merged[0][0] = merged[-1][0] - WEEK
        merged.pop()
    return [(s, e) for s, e in merged]


def state_at(blocks: list[dict[str, Any]] | None, local: dt.datetime) -> tuple[str, float | None]:
    """Estado («on»/«off») a una hora local y marca de tiempo del próximo cambio (None si nunca cambia)."""
    if not blocks:
        return "off", None
    spans = _spans(blocks)
    t = local.weekday() * 1440 + local.hour * 60 + local.minute
    here = t + local.second / 60
    if len(spans) == 1 and spans[0][1] - spans[0][0] >= WEEK:
        return "on", None
    on = any(s <= here < e or s <= here - WEEK < e or s <= here + WEEK < e for s, e in spans)
    edges = sorted({x for s, e in spans for x in (s, e)} | {x + WEEK for s, e in spans for x in (s, e)} | {x - WEEK for s, e in spans for x in (s, e)})
    nxt = next((x for x in edges if x > here), None)
    if nxt is None:
        return ("on" if on else "off"), None
    base = local.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=local.weekday())
    when = base + dt.timedelta(minutes=nxt)
    return ("on" if on else "off"), when.timestamp()
