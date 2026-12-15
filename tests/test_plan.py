"""Horarios semanales propios: se comparan con un recorrido minuto a minuto de la semana (sin Home Assistant)."""
from __future__ import annotations

import datetime as dt
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.casa_panel import plan  # noqa: E402

UTC = dt.timezone.utc
MON = dt.datetime(2026, 12, 14, 0, 0, tzinfo=UTC)  # un lunes


def brute(blocks, when):
    """Estado y próximo cambio mirando minuto a minuto (hasta dos semanas)."""
    def on_at(t):
        m = t.weekday() * 1440 + t.hour * 60 + t.minute
        return any(m >= d * 1440 + plan.minutes(b["start"], "x") and m < d * 1440 + plan.minutes(b["end"], "x") for b in blocks for d in b["days"])
    now = on_at(when)
    t = when.replace(second=0, microsecond=0)
    for _ in range(2 * 7 * 1440):
        t += dt.timedelta(minutes=1)
        if on_at(t) != now:
            return ("on" if now else "off"), t.timestamp()
    return ("on" if now else "off"), None


def rand_plan(rng):
    blocks = []
    for _ in range(rng.randint(0, 6)):
        s = rng.randint(0, 23 * 60 + 30)
        e = rng.randint(s + 1, 24 * 60)
        blocks.append({"days": rng.sample(range(7), rng.randint(1, 7)), "start": f"{s // 60:02d}:{s % 60:02d}", "end": f"{e // 60:02d}:{e % 60:02d}"})
    return plan.normalize(blocks)


def test_state_and_next_change_match_a_minute_by_minute_walk():
    rng = random.Random(7)
    checked = flips = 0
    for _ in range(250):
        blocks = rand_plan(rng)
        for _ in range(12):
            when = MON + dt.timedelta(minutes=rng.randint(0, 7 * 1440 - 1), seconds=rng.choice([0, 0, 30]))
            got, want = plan.state_at(blocks, when), brute(blocks, when)
            assert got == want, (blocks, when, got, want)
            checked += 1
            flips += want[1] is not None
    assert checked == 3000 and flips > 1500


def test_edges_of_the_week_and_special_plans():
    # sin bloques: siempre apagado y nunca cambia
    assert plan.state_at([], MON) == ("off", None)
    # toda la semana encendida: no cambia nunca
    allweek = plan.normalize([{"days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "24:00"}])
    assert plan.state_at(allweek, MON + dt.timedelta(hours=5)) == ("on", None)
    # el domingo por la noche enlaza con el lunes por la mañana
    wrap = plan.normalize([{"days": [6], "start": "22:00", "end": "24:00"}, {"days": [0], "start": "00:00", "end": "06:00"}])
    sun = MON + dt.timedelta(days=6, hours=23)
    st, nxt = plan.state_at(wrap, sun)
    assert st == "on" and dt.datetime.fromtimestamp(nxt, UTC) == MON + dt.timedelta(days=7, hours=6)
    st, nxt = plan.state_at(wrap, MON + dt.timedelta(hours=7))
    assert st == "off" and dt.datetime.fromtimestamp(nxt, UTC) == MON + dt.timedelta(days=6, hours=22)
    # el instante exacto de un cambio ya está en el estado nuevo
    one = plan.normalize([{"days": [0], "start": "08:00", "end": "09:00"}])
    assert plan.state_at(one, MON + dt.timedelta(hours=8))[0] == "on" and plan.state_at(one, MON + dt.timedelta(hours=9))[0] == "off"


def test_invalid_plans_are_rejected_with_a_reason():
    bad = [
        ("x", "debe ser una lista"), ([1], "cada bloque"), ([{"days": [], "start": "08:00", "end": "09:00"}], "días"),
        ([{"days": [7], "start": "08:00", "end": "09:00"}], "días"), ([{"days": [True], "start": "08:00", "end": "09:00"}], "días"),
        ([{"days": [0], "start": "9", "end": "10:00"}], "hora no válida"), ([{"days": [0], "start": "08:00", "end": "25:00"}], "fuera de rango"),
        ([{"days": [0], "start": "10:00", "end": "09:00"}], "anterior"), ([{"days": [0], "start": "08:00", "end": "08:00"}], "anterior"),
        ([{"days": [0], "start": "08:60", "end": "09:00"}], "fuera de rango"), ([{"days": [0], "start": "08:00", "end": "09:00"}] * (plan.MAX_BLOCKS + 1), "demasiados"),
    ]
    for value, reason in bad:
        try:
            plan.normalize(value)
        except plan.PlanError as e:
            assert reason in str(e), (value, str(e))
        else:
            raise AssertionError(f"debía rechazar {value!r}")
    assert plan.normalize(None) == [] and plan.normalize("") == []


def test_normalize_sorts_and_writes_hours_the_same_way():
    out = plan.normalize([{"days": [3, 1, 1], "start": "7:05", "end": "9:00"}, {"days": [0], "start": "06:00", "end": "07:00"}])
    assert out == [{"days": [0], "start": "06:00", "end": "07:00"}, {"days": [1, 3], "start": "07:05", "end": "09:00"}]


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, str(e)[:600])
    sys.exit(1 if fails else 0)
