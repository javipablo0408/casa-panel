"""Prueba dorada: `learning.py` contra las automatizaciones de aprendizaje originales ejecutadas por Home Assistant.

Se lee `tests/fixtures/calefaccion_aprendizaje.yaml` (copia sin modificar), se renderizan sus `variables:` y
condiciones con el motor de plantillas de HA sobre cientos de escenarios aleatorios (semilla fija) y se compara
lo que habrían escrito sus `input_number.set_value` con lo que calcula el aprendizaje en Python.

Se ejecuta con `python tests/test_learning_golden.py` (hace falta `homeassistant` instalado) o con pytest.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import math
import random
import tempfile
from pathlib import Path
from unittest.mock import patch

import yaml

import homeassistant  # noqa: F401
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util

from custom_components.casa_panel import learning
from custom_components.casa_panel.learning import ZoneLearn

FIX = Path(__file__).parent / "fixtures"
NOW = dt.datetime(2026, 12, 15, 9, 30, tzinfo=dt.UTC)
NOW_TS = int(NOW.timestamp())

_doc = yaml.safe_load((FIX / "calefaccion_aprendizaje.yaml").read_text(encoding="utf-8"))
_AUTO = {a["id"]: a for a in _doc["automation"]}
_START = _AUTO["cerebro_aprendizaje_inicio_ciclo"]
_END = _AUTO["cerebro_aprendizaje_fin_ciclo"]
_MON = _AUTO["cerebro_aprendizaje_overshoot_monitor"]

START_VARS = _START["actions"][1]["repeat"]["sequence"][0]["variables"]
START_COND = _START["actions"][1]["repeat"]["sequence"][1]["if"][0]["value_template"]
END_VARS = _END["actions"][1]["repeat"]["sequence"][0]["then"][0]["variables"]
END_LAG_COND = _END["actions"][1]["repeat"]["sequence"][0]["then"][2]["if"][0]["value_template"]
MON_VARS_A = _MON["actions"][1]["repeat"]["sequence"][0]["then"][0]["variables"]
MON_COND = _MON["actions"][1]["repeat"]["sequence"][0]["then"][2]["if"][0]["value_template"]
MON_VARS_B = _MON["actions"][1]["repeat"]["sequence"][0]["then"][2]["then"][0]["variables"]
ALPHA_YAML = _END["actions"][0]["variables"]["alpha"]

_auto_doc = yaml.safe_load((FIX / "calefaccion_autonomia.yaml").read_text(encoding="utf-8"))
_AUTONOMY = {a["id"]: a for a in _auto_doc["automation"]}
_EMA = _AUTONOMY["curva_error_confort_ema"]
EMA_ALPHA = _EMA["variables"]["alpha"]
EMA_VARS = _EMA["actions"][0]["repeat"]["sequence"][0]["variables"]
EMA_COND = _EMA["actions"][0]["repeat"]["sequence"][1]["if"][0]["value_template"]
EMA_VALUE = _EMA["actions"][0]["repeat"]["sequence"][1]["then"][0]["data"]["value"]
_CAL = _AUTONOMY["cerebro_autonomia_autocalibrar_curva"]
CAL_SEQ = _CAL["actions"][0]["repeat"]["sequence"]
CAL_VARS_A, CAL_VARS_B, CAL_COND = CAL_SEQ[0]["variables"], CAL_SEQ[1]["variables"], CAL_SEQ[2]["if"][0]["value_template"]
CAL_SLOPE, CAL_OFFSET = CAL_SEQ[2]["then"][0]["data"]["value"], CAL_SEQ[2]["then"][1]["data"]["value"]
_INERTIA = _AUTO["1778528368073"]
IN_THEN = _INERTIA["actions"][2]["then"]
IN_VARS, IN_COND, IN_VALUE = IN_THEN[0]["variables"], IN_THEN[1]["if"][0]["value_template"], IN_THEN[1]["then"][0]["data"]["value"]


def render(hass, tpl, ctx: dict):
    """Renderiza una plantilla con el contexto de variables de la automatización."""
    if not isinstance(tpl, str) or ("{{" not in tpl and "{%" not in tpl):
        return tpl
    return Template(tpl, hass).async_render(variables=ctx, parse_result=True)


def run_vars(hass, block: dict, ctx: dict) -> dict:
    """Evalúa un bloque `variables:` en orden, cada variable con las anteriores ya disponibles."""
    ctx = dict(ctx)
    for k, tpl in block.items():
        ctx[k] = render(hass, tpl, ctx)
    return ctx


def put(hass, eid: str, state, **kw) -> None:
    hass.states.async_set(eid, str(state), {}, **kw)


def pick(rng: random.Random, lo: float, hi: float, nd: int = 2) -> float:
    return round(rng.uniform(lo, hi), nd)


def same(a, b, tol: float = 1e-9) -> bool:
    return math.isclose(float(a), float(b), rel_tol=0, abs_tol=tol)


def base_ctx(winter: bool) -> dict:
    return {"now_ts": NOW_TS, "alpha": ALPHA_YAML, "invierno": winter, "repeat": {"item": "z1"}}


def learned(rng: random.Random) -> dict:
    """Valores aprendidos previos: vacíos (primera vez) o con historia."""
    zero = rng.random() < 0.25
    return {"ramp_up": 0.0 if zero else pick(rng, 0.05, 5, 2), "ramp_down": 0.0 if zero else pick(rng, 0.05, 5, 2),
            "overshoot": 0.0 if zero else pick(rng, 0.05, 1.5, 2), "lag_min": 0.0 if zero else float(rng.randint(1, 180)),
            "cycles": rng.randint(0, 40)}


async def run_golden(n: int = 400, seed: int = 20261215, tamper: bool = False) -> dict:
    rng = random.Random(seed)
    hass = HomeAssistant(tempfile.mkdtemp())
    count = {"start": 0, "end": 0, "lag": 0, "monitor": 0, "closed": 0, "bad": []}
    with patch.object(dt_util, "utcnow", lambda: NOW), patch.object(dt_util, "now", lambda time_zone=None: NOW):
        assert render(hass, "{{ as_timestamp(now()) | int }}", {}) == NOW_TS  # el reloj del arnés manda
        for i in range(n):
            winter = rng.random() < 0.8
            temp, sp = pick(rng, 14, 30, 1), pick(rng, 16, 28, 1)
            L = learned(rng)

            # --- inicio de ciclo ---
            put(hass, "sensor.modbus_roth_z1_temperatura_actual", temp)
            put(hass, "number.modbus_roth_z1_setpoint", sp)
            ctx = run_vars(hass, START_VARS, base_ctx(winter))
            outside = bool(render(hass, START_COND, ctx))
            z0 = ZoneLearn(**L)
            z1 = learning.cycle_start(z0, temp, sp, winter, NOW_TS)
            count["start"] += 1
            if z1.cycle_active != outside or (outside and not (same(z1.cycle_t0, ctx["zt"]) and same(z1.cycle_ts0, ctx["now_ts"]))):
                count["bad"].append(("start", i, winter, temp, sp, outside, z1))

            # --- fin de ciclo ---
            t0 = pick(rng, 10, 28, 1)
            minutes = rng.choice([0.5, 3, 5, 20, 60, 120, 179, 180, 181, 400, 900])
            ts0 = NOW_TS - int(minutes * 60) - rng.randint(0, 59)
            put(hass, "input_number.z1_ciclo_temp_inicio", t0)
            put(hass, "input_number.z1_ciclo_ts_inicio", ts0)
            put(hass, "input_number.z1_rampa_subida_cph", L["ramp_up"])
            put(hass, "input_number.z1_lag_preheat_min", L["lag_min"])
            put(hass, "input_number.z1_ciclos_aprendidos", L["cycles"])
            ctx = run_vars(hass, END_VARS, base_ctx(winter))
            exp_ramp = min(ctx["nueva_r"], 5)
            reaches_lag = bool(render(hass, END_LAG_COND, ctx))
            exp_lag = min(ctx["nueva_lag"], 180) if reaches_lag else L["lag_min"]
            active = ZoneLearn(**{**L, "cycle_active": True, "cycle_t0": t0, "cycle_ts0": float(ts0)})
            z2 = learning.cycle_end(active, temp, sp, winter, NOW_TS)
            count["end"] += 1
            count["lag"] += reaches_lag
            ok = (same(z2.ramp_up, exp_ramp) and same(z2.lag_min, exp_lag) and z2.cycles == L["cycles"] + 1
                  and same(z2.t_cut, ctx["zt"]) and same(z2.t_peak, ctx["zt"]) and z2.measuring and not z2.cycle_active)
            if tamper:
                ok = ok and same(z2.ramp_up + 0.01, exp_ramp)  # a propósito: debe fallar
            if not ok:
                count["bad"].append(("end", i, winter, temp, sp, t0, minutes, L, exp_ramp, exp_lag, z2))
            if learning.cycle_end(ZoneLearn(**L), temp, sp, winter, NOW_TS) != ZoneLearn(**L):
                count["bad"].append(("end-sin-ciclo", i))  # sin ciclo en curso no hace nada

            # --- monitor de overshoot ---
            if rng.random() < 0.9:
                cut = pick(rng, 14, 30, 1)
                peak = round(cut + rng.uniform(-1, 2.5), 1)
                m = rng.choice([1, 5, 12, 19, 19.9, 20, 20.1, 25, 40])
                since = NOW_TS - m * 60
                hass.states.async_remove("input_boolean.z1_midiendo_overshoot")  # si no, un «on» repetido conserva su last_changed viejo
                put(hass, "input_boolean.z1_midiendo_overshoot", "on", timestamp=float(since))
                put(hass, "input_number.z1_temp_al_corte", cut)
                put(hass, "input_number.z1_temp_pico_overshoot", peak)
                put(hass, "input_number.z1_overshoot_c", L["overshoot"])
                put(hass, "input_number.z1_rampa_bajada_cph", L["ramp_down"])
                ctx = run_vars(hass, MON_VARS_A, base_ctx(winter))
                done = bool(render(hass, MON_COND, ctx))
                zm = ZoneLearn(**{**L, "measuring": True, "measuring_since": float(since), "t_cut": cut, "t_peak": peak})
                z3 = learning.monitor(zm, temp, winter, NOW_TS)
                count["monitor"] += 1
                bad = not same(z3.t_peak, ctx["nuevo_pico"])
                if done:
                    ctx = run_vars(hass, MON_VARS_B, ctx)
                    count["closed"] += 1
                    bad = bad or not (same(z3.overshoot, min(ctx["nueva"], 1.5)) and same(z3.ramp_down, min(ctx["nueva_b"], 5)) and not z3.measuring)
                else:
                    bad = bad or not (z3.measuring and same(z3.overshoot, L["overshoot"]) and same(z3.ramp_down, L["ramp_down"]))
                if bad:
                    count["bad"].append(("monitor", i, winter, temp, cut, peak, m, L, z3))
    return count


async def run_autonomy(n: int = 400, seed: int = 20261216, tamper: bool = False) -> dict:
    rng = random.Random(seed)
    hass = HomeAssistant(tempfile.mkdtemp())
    c = {"ema": 0, "ema_applied": 0, "cal": 0, "cal_applied": 0, "inertia": 0, "inertia_applied": 0, "bad": []}
    with patch.object(dt_util, "utcnow", lambda: NOW), patch.object(dt_util, "now", lambda time_zone=None: NOW):
        for i in range(n):
            # --- error de confort (media móvil) ---
            temp = rng.choice([None, None, pick(rng, 12, 30, 1)] + [pick(rng, 18, 24, 1)] * 6)
            sp = rng.choice([None] + [pick(rng, 16, 26, 1)] * 9)
            prev, in_sched = pick(rng, -3, 3, 2), rng.random() < 0.7
            hass.states.async_remove("sensor.modbus_roth_z1_temperatura_actual"); hass.states.async_remove("number.modbus_roth_z1_setpoint")
            if temp is not None:
                put(hass, "sensor.modbus_roth_z1_temperatura_actual", temp)
            if sp is not None:
                put(hass, "number.modbus_roth_z1_setpoint", sp)
            put(hass, "input_number.curva_err_z1_ema", prev)
            put(hass, "schedule.horario_calefaccion_showroom", "on" if in_sched else "off")
            ctx = {"alpha": EMA_ALPHA, "repeat": {"item": {"z": "z1", "horario": "schedule.horario_calefaccion_showroom"}}}
            ctx = run_vars(hass, EMA_VARS, ctx)
            applies = bool(render(hass, EMA_COND, ctx))
            exp = render(hass, EMA_VALUE, ctx) if applies else prev
            got = learning.error_ema(ZoneLearn(err_ema=prev), temp, sp, in_sched).err_ema
            c["ema"] += 1; c["ema_applied"] += applies
            if not same(got, exp + (0.01 if tamper else 0)):
                c["bad"].append(("ema", i, temp, sp, prev, in_sched, exp, got))

            # --- autocalibración ---
            e = pick(rng, -1.2, 1.2, 2) if rng.random() < 0.85 else rng.choice([-0.4, 0.4, 0.0])
            s0 = rng.choice([0.3, 1.2, pick(rng, 0.3, 1.2, 2), 0.6]); n0 = rng.choice([-3.0, 3.0, round(rng.uniform(-3, 3), 1), 0.0])
            in_sched = rng.random() < 0.8
            put(hass, "input_number.curva_err_z1_ema", e); put(hass, "input_number.curva_slope_z1", s0); put(hass, "input_number.curva_offset_z1", n0)
            put(hass, "schedule.horario_calefaccion_showroom", "on" if in_sched else "off")
            ctx = run_vars(hass, CAL_VARS_A, {"repeat": {"item": {"z": "z1", "horario": "schedule.horario_calefaccion_showroom"}}})
            ctx = run_vars(hass, CAL_VARS_B, ctx)
            applies = bool(render(hass, CAL_COND, ctx))
            z = ZoneLearn(err_ema=e, slope=s0, offset=n0)
            got, changed = learning.autocalibrate(z, in_sched)
            c["cal"] += 1; c["cal_applied"] += applies
            ok = changed == applies and (not applies or (same(got.slope, render(hass, CAL_SLOPE, ctx)) and same(got.offset, render(hass, CAL_OFFSET, ctx)) and got.adjustments == 1))
            ok = ok and (applies or got == z)
            if not ok:
                c["bad"].append(("cal", i, e, s0, n0, in_sched, applies, got))

            # --- inercia ---
            t0 = pick(rng, 12, 24, 1)
            now_t = round(t0 + rng.choice([0.2, 0.5, 0.51, 1.0, 2.5, 4.0]) + rng.uniform(-0.05, 0.05), 1)
            secs = rng.choice([90, 600, 1800, 5400, 14400, 28000]) + rng.randint(0, 59)
            prev_in = rng.choice([600.0, 120.0, float(rng.randint(60, 900))])
            put(hass, "sensor.modbus_roth_z1_temperatura_actual", now_t); put(hass, "input_number.inercia_showroom_hs", prev_in)
            ctx = {"zona": "z1", "id_hs": "showroom", "temp_inicio": t0, "hora_inicio": NOW - dt.timedelta(seconds=secs)}
            ctx = run_vars(hass, IN_VARS, ctx)
            applies = bool(render(hass, IN_COND, ctx))
            zi = ZoneLearn(inertia_hs=prev_in, inertia_pending=True, inertia_t0=t0, inertia_ts0=float(NOW_TS - secs))
            got = learning.inertia_check(zi, now_t, now_t, NOW_TS)  # la zona acaba de llegar a su consigna
            c["inertia"] += 1; c["inertia_applied"] += applies
            exp_in = render(hass, IN_VALUE, ctx) if applies else prev_in
            if got.inertia_pending or not same(got.inertia_hs, exp_in):
                c["bad"].append(("inertia", i, t0, now_t, secs, prev_in, exp_in, got.inertia_hs))
    return c


def _run_autonomy(**kw) -> dict:
    return asyncio.run(run_autonomy(**kw))


def test_error_ema_autocalibration_and_inertia_match_the_original_automations():
    c = _run_autonomy()
    assert not c["bad"], f"{len(c['bad'])} diferencias; la primera: {c['bad'][0]}"
    assert c["ema_applied"] > 120 and c["cal_applied"] > 120 and c["inertia_applied"] > 100, c


def test_the_autonomy_harness_really_detects_differences():
    assert _run_autonomy(n=60, tamper=True)["bad"]


def test_autonomy_constants_are_those_of_the_yaml():
    assert learning.ERR_ALPHA == EMA_ALPHA
    assert (learning.SLOPE_MIN, learning.SLOPE_MAX, learning.OFFSET_MIN, learning.OFFSET_MAX) == (0.3, 1.2, -3.0, 3.0)


def test_inertia_edge_cases_and_curve_init():
    z = ZoneLearn()
    # ya estaba en la consigna: no hay nada que medir
    assert not learning.inertia_start(z, 21.0, 21.0, 1000).inertia_pending
    z = learning.inertia_start(z, 18.0, 21.0, 1000)
    assert z.inertia_pending and z.inertia_t0 == 18.0
    # ocho horas sin llegar: se abandona sin cambiar nada
    assert not learning.inertia_check(z, 19.0, 21.0, 1000 + 8 * 3600).inertia_pending
    assert learning.inertia_check(z, 19.0, 21.0, 1000 + 8 * 3600).inertia_hs == 600.0
    # sube menos de medio grado: se cierra sin aprender
    z2 = learning.inertia_check(learning.inertia_start(ZoneLearn(), 20.6, 21.0, 0), 21.0, 21.0, 600)
    assert not z2.inertia_pending and z2.inertia_hs == 600.0
    # la curva parte de la que ya tenia, acotada, y no se reinicializa
    c = learning.init_curve(ZoneLearn(), 5.0, -9.0)
    assert (c.slope, c.offset) == (1.2, -3.0)
    assert learning.init_curve(c, 0.6, 0.0) == c
    # sin inicializar o fuera de horario, no calibra
    assert learning.autocalibrate(ZoneLearn(err_ema=-2), True) == (ZoneLearn(err_ema=-2), False)
    assert learning.autocalibrate(learning.init_curve(ZoneLearn(err_ema=-2), 0.6, 0.0), False)[1] is False


def _run(**kw) -> dict:
    return asyncio.run(run_golden(**kw))


def test_learning_matches_the_original_automations():
    c = _run()
    assert not c["bad"], f"{len(c['bad'])} diferencias; la primera: {c['bad'][0]}"
    # el arnés ejercita todos los caminos (no es una prueba que solo ve un caso)
    assert c["start"] == 400 and c["end"] == 400 and c["monitor"] > 300
    assert c["lag"] > 40 and c["closed"] > 60, c


def test_the_golden_harness_really_detects_differences():
    assert _run(n=60, tamper=True)["bad"], "una diferencia de 0,01 en la rampa debía detectarse"


def test_alpha_and_limits_are_those_of_the_yaml():
    assert learning.ALPHA == ALPHA_YAML == 0.3
    assert (learning.RAMP_MAX, learning.OVERSHOOT_MAX, learning.LAG_MAX, learning.MONITOR_MINUTES) == (5.0, 1.5, 180.0, 20)


if __name__ == "__main__":
    import sys

    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, str(e)[:1500])
    sys.exit(1 if fails else 0)
