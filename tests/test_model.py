"""Modelo térmico por habitación: aprende con microajustes acotados, mide su error y se corrige solo."""
from __future__ import annotations

import copy
import json
import math
import random

from custom_components.casa_panel import model

H = 3600.0


def simulate(m, a, b, days, t_out=3.0, sup=40.0, seed=1, start=0.0, noise=0.03, swing=1.0, heat_hours=6):
    """Una habitación de verdad (a, b) con calefacción 6 h sí y 6 h no, leída cada 30 min con un sensor de 0,1 °C."""
    rnd = random.Random(seed)
    temp, ts = 20.0, start
    per = int(heat_hours * 2)
    for k in range(int(days * 48)):
        heating = (k // per) % 2 == 0
        to = t_out + swing * math.sin(k / 20)
        temp = model.predict_temp(a, b, temp, sup if heating else None, heating, to, 0.5)
        ts += 1800
        model.observe(m, ts, round(temp + rnd.gauss(0, noise), 1), to, sup, heating)
    return ts


def test_the_outdoor_bins_and_the_emitter_guess():
    assert [model.bin_of(t) for t in (-5, 0, 4.9, 5, 12, 15, 30)] == [0, 1, 1, 2, 3, 4, 4]
    assert model.infer_emitter("Suelo salón") == "floor" and model.infer_emitter("Radiador baño") == "radiator"
    assert model.infer_emitter("PANELES") == "unknown"
    assert model.infer_emitter("PANELES", inertia=378) == "floor" and model.infer_emitter("PANELES", inertia=90) == "radiator"
    assert model.infer_emitter("PANELES", inertia=180) == "unknown", "ni lento ni rápido: no se adivina"
    assert model.infer_emitter("Suelo salón", manual="radiator") == "radiator", "lo que elige el instalador manda"


def test_with_no_data_the_numbers_stay_at_their_base_value():
    m = model.new("floor")
    a0, b0 = model.EMITTERS["floor"]
    for bn in m["bins"]:
        a, b = model._solve(bn)
        assert abs(a - a0) < 1e-9 and abs(b - b0) < 1e-9
    assert not model.confident(m, 3.0)


def test_it_learns_each_room_and_moves_toward_the_truth_in_small_steps_inside_its_corridor():
    m = model.new("floor")
    a0, b0 = m["base"]
    simulate(m, 0.05, 0.045, days=70)
    i = model.bin_of(3.0)
    a, b = m["p"][i]
    assert a > a0 and b > b0, "va hacia los valores reales de esa habitación"
    assert model.CORRIDOR[0] * a0 <= a <= model.CORRIDOR[1] * a0 and model.CORRIDOR[0] * b0 <= b <= model.CORRIDOR[1] * b0
    # cada ajuste del registro mueve como mucho un STEP de la base, y nunca varios números a la vez fuera de su paso
    steps = [e for e in m["log"] if e["what"] == "ajuste"]
    assert steps
    for e in steps:
        assert abs(e["a"][1] - e["a"][0]) <= model.STEP * a0 + 1e-3 and abs(e["b"][1] - e["b"][0]) <= model.STEP * b0 + 1e-3
    assert m["pe"][i]["ema"] is not None and m["pe"][i]["ema"] < 0.5


def test_two_rooms_end_up_with_different_numbers():
    big, small = model.new("floor"), model.new("floor")
    simulate(big, 0.02, 0.02, days=70)       # grande: tarda en subir y en bajar
    simulate(small, 0.06, 0.06, days=70)     # pequeña: responde rápido
    i = model.bin_of(3.0)
    assert big["p"][i][0] < model.EMITTERS["floor"][0] < small["p"][i][0]
    assert big["p"][i][1] < model.EMITTERS["floor"][1] < small["p"][i][1]


def test_what_is_learned_in_one_outdoor_range_does_not_touch_the_others():
    m = model.new("floor")
    simulate(m, 0.05, 0.045, days=40, t_out=3.0, swing=0.5)
    i = model.bin_of(3.0)
    for j in range(model.NBINS):
        if j != i:
            assert m["p"][j] == list(m["base"]) and m["bins"][j]["n"] == 0
    assert not model.confident(m, 12.0), "sin datos de ese tramo no se fía"


def test_a_range_is_only_trusted_after_it_predicts_well_for_a_while():
    m = model.new("floor")
    end = simulate(m, 0.03, 0.03, days=2)                  # un par de días: pocos datos
    assert not model.confident(m, 3.0)
    simulate(m, 0.03, 0.03, days=40, start=end)
    assert model.confident(m, 3.0), m["pe"][model.bin_of(3.0)]


def test_a_change_that_makes_the_prediction_worse_is_undone_by_itself_and_not_retried_for_days():
    m = model.new("floor")
    i = 1
    m["p"][i] = [0.04, 0.03]
    m["chg"][i] = {"ts": 0, "prev": [0.03, 0.03], "err0": 0.1, "sum": 0.0, "k": 0}
    for k in range(model.REVIEW_K):
        model._record_err(m, i, 0.6, 1000.0 + k)
    assert m["p"][i] == [0.03, 0.03] and m["chg"][i] is None
    assert m["frozen"][i] > 1000.0 + model.FREEZE_S - 10
    assert m["log"][-1]["what"] == "deshecho"
    # con el tramo congelado no se vuelve a ajustar, aunque los datos lo pidan
    for bn in m["bins"]:
        bn["n"] = 500.0
    m["bins"][i]["suy"] += 5000.0
    model._adjust(m, 2000.0)
    assert m["p"][i] == [0.03, 0.03]


def test_a_change_that_keeps_the_prediction_is_kept():
    m = model.new("floor")
    i = 2
    m["p"][i] = [0.04, 0.03]
    m["chg"][i] = {"ts": 0, "prev": [0.03, 0.03], "err0": 0.3, "sum": 0.0, "k": 0}
    for k in range(model.REVIEW_K):
        model._record_err(m, i, 0.25, 1000.0 + k)
    assert m["p"][i] == [0.04, 0.03] and m["chg"][i] is None and not any(e["what"] == "deshecho" for e in m["log"])


def test_a_sustained_jump_in_the_error_makes_the_range_learn_again_without_erasing_it():
    m = model.new("floor")
    i = 1
    m["bins"][i]["n"] = 400.0
    n_before = m["bins"][i]["n"]
    ts = 0.0
    for _ in range(300):                      # mucho tiempo con error bajo
        ts += 3600
        model._record_err(m, i, 0.1, ts)
    for _ in range(4 * 24):                   # cuatro días con error alto: algo cambió
        ts += 3600
        model._record_err(m, i, 1.5, ts)
    assert any(e["what"] == "cambio físico" for e in m["log"])
    assert 0 < m["bins"][i]["n"] < n_before, "pesa menos, pero no se borra"
    assert m["p"][i] == list(m["base"]), "los valores aprendidos tampoco se tiran de golpe"


def test_the_minimum_supply_reaches_the_setpoint_on_time_and_is_lower_with_more_time():
    a, b = 0.08, 0.03
    s_fast = model.min_supply(a, b, 18.0, 21.0, 3.0, 90, 20.0, 55.0)
    s_slow = model.min_supply(a, b, 18.0, 21.0, 3.0, 240, 20.0, 55.0)
    assert s_slow < s_fast, "con más tiempo basta una impulsión más baja"
    for sup, mins in ((s_fast, 90), (s_slow, 240)):
        t = model.predict_temp(a, b, 18.0, sup, True, 3.0, mins / 60)
        assert abs(t - 21.0) < 0.1, (sup, t)
    # ya en la consigna: la mantiene con la impulsión justa
    hold = model.min_supply(a, b, 21.0, 21.0, 3.0, 120, 20.0, 55.0)
    assert abs(model.predict_temp(a, b, 21.0, hold, True, 3.0, 5.0) - 21.0) < 0.1
    assert model.min_supply(a, b, 18.0, 21.0, 3.0, 5, 20.0, 55.0) == model.min_supply(a, b, 18.0, 21.0, 3.0, 15, 20.0, 55.0), "el horizonte mínimo es de 15 min"
    assert model.min_supply(0.0, b, 18.0, 21.0, 3.0, 60, 20.0, 55.0) is None
    assert model.min_supply(a, b, 18.0, 21.0, 3.0, 20, 30.0, 35.0) == 35.0, "respeta los límites de la máquina"


def test_a_room_that_needs_more_heat_asks_for_a_higher_supply_than_a_well_insulated_one():
    lossy = model.min_supply(0.04, 0.06, 20.0, 21.0, 3.0, 120, 20.0, 60.0)
    tight = model.min_supply(0.04, 0.015, 20.0, 21.0, 3.0, 120, 20.0, 60.0)
    assert lossy > tight


def test_time_to_reach_and_the_preheat_lead():
    a, b = 0.08, 0.03
    assert model.time_to_reach(a, b, 21.0, 21.0, 3.0, 40.0) == 0.0
    assert model.time_to_reach(a, b, 15.0, 21.0, 3.0, 10.0) is None, "con una impulsión baja nunca llegaría"
    sup = model.min_supply(a, b, 18.0, 21.0, 3.0, 90, 20.0, 60.0)
    assert abs(model.time_to_reach(a, b, 18.0, 21.0, 3.0, sup) - 90) < 2
    cold = model.preheat_lag(a, b, 20.0, 21.0, -5.0, 40.0, 120, 180)
    mild = model.preheat_lag(a, b, 20.0, 21.0, 12.0, 40.0, 120, 180)
    assert cold > mild, "con más frío fuera hace falta empezar antes"
    assert model.preheat_lag(a, b, 20.0, 21.0, 3.0, 10.0, 120, 180) == 180, "si no llega, se usa el máximo"
    assert model.preheat_lag(a, b, 20.0, 21.0, 3.0, 40.0, None, 180) <= 180


def test_bad_readings_are_ignored_and_gaps_start_over():
    m = model.new()
    assert not model.observe(m, 0.0, None, 3.0, 40.0, True)
    assert not model.observe(m, 0.0, float("nan"), 3.0, 40.0, True)
    assert not model.observe(m, 0.0, 80.0, 3.0, 40.0, True), "una sonda a 80 °C no es una habitación"
    assert model.observe(m, 100.0, 20.0, 3.0, 40.0, True)       # primera lectura: solo se anota
    assert not model.observe(m, 200.0, 20.0, 3.0, 40.0, True)   # demasiado pronto
    assert m["n_total"] == 0
    model.observe(m, 100.0 + 1800, 20.1, 3.0, 40.0, True)
    assert m["n_total"] == 1
    model.observe(m, 100.0 + 1800 + 20000, 20.1, 3.0, 40.0, True)   # un hueco de horas: no se mezcla
    assert m["n_total"] == 1 and m["pend"] is None


def test_the_state_survives_saving_and_garbage_is_repaired():
    m = model.new("radiator")
    simulate(m, 0.07, 0.03, days=20)
    again = model.load(json.loads(json.dumps(m)))
    assert again["p"] == m["p"] and again["emitter"] == "radiator" and again["n_total"] == m["n_total"]
    assert model.load(None)["emitter"] == "unknown" and model.load("x")["n_total"] == 0
    bad = copy.deepcopy(m)
    bad["p"][1] = [999.0, -5.0]
    bad["bins"][2]["suu"] = float("nan")
    bad["pe"][0] = {"n": "x"}
    bad["log"] = [{"what": "otra cosa"}, 5, {"what": "ajuste", "bin": 1, "ts": 1, "a": [1, 2], "b": [3, 4]}]
    fixed = model.load(bad)
    a0, b0 = fixed["base"]
    assert a0 * model.CORRIDOR[0] <= fixed["p"][1][0] <= a0 * model.CORRIDOR[1] and fixed["p"][1][1] >= model.B_MIN
    assert all(math.isfinite(v) for bn in fixed["bins"] for v in bn.values())
    assert fixed["pe"][0] == {"n": 0, "ema": None, "slow": None}
    assert len(fixed["log"]) == 1


def test_changing_the_emitter_never_throws_away_what_was_learned():
    m = model.new("unknown")
    assert model.rebase(m, "floor") and m["base"] == list(model.EMITTERS["floor"])     # aún sin datos: se parte de la base nueva
    simulate(m, 0.05, 0.045, days=10)
    learned = copy.deepcopy(m["p"])
    assert model.rebase(m, "radiator") and m["emitter"] == "radiator"
    assert m["p"] == learned and m["base"] == list(model.EMITTERS["floor"]), "ya hay datos: se anota el tipo y lo aprendido se queda"


def test_it_can_start_from_past_readings_with_little_weight():
    full, boot = model.new("floor"), model.new("floor")
    simulate(full, 0.05, 0.045, days=10)
    timeline = []
    rnd, temp, ts = random.Random(3), 20.0, 0.0
    for k in range(10 * 48):
        heating = (k // 12) % 2 == 0
        temp = model.predict_temp(0.05, 0.045, temp, 40.0 if heating else None, heating, 3.0, 0.5)
        ts += 1800
        timeline.append((ts, round(temp + rnd.gauss(0, 0.03), 1), 3.0, 40.0, heating))
    used = model.replay(boot, timeline, weight=0.3)
    i = model.bin_of(3.0)
    assert used > 400 and 0 < boot["bins"][i]["n"] < full["bins"][i]["n"], "con la mitad de peso o menos que los datos propios"


def test_the_view_for_the_panel_has_what_it_needs():
    m = model.new("floor")
    simulate(m, 0.04, 0.03, days=30)
    v = model.view(m, 3.0)
    assert v["emitter_label"] == "Suelo radiante" and v["bin"] == model.bin_of(3.0) and len(v["bins"]) == model.NBINS
    assert set(v["bins"][1]) >= {"label", "n", "a", "b", "err", "ok", "predictions"} and isinstance(v["log"], list)
    assert model.view(m, None)["bin"] is None


if __name__ == "__main__":
    import sys
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, e)
    sys.exit(1 if fails else 0)
