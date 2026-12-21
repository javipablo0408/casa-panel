"""COP medido: unidades, integración, huecos, reposo, desescarche, tramos exteriores y comparación con y sin modelo."""
from __future__ import annotations

import json

from custom_components.casa_panel import cop

H = 3600.0
T0 = 1_800_000_000.0


def feed(st, day, start_ts, th_w, el_w, hours, t_out=5.0, winter=True, used=False, step=30.0):
    n = int(hours * H / step)
    for i in range(n + 1):
        cop.sample(st, start_ts + i * step, day, th_w, el_w, t_out, winter, used)
    return start_ts + n * step


def test_power_units_are_converted_and_unknown_ones_refused():
    assert cop.to_watts("1500", "W") == 1500
    assert cop.to_watts("1.5", "kW") == 1500
    assert cop.to_watts("0.002", " MW ") == 2000
    assert cop.to_watts("3", "kWh") is None, "una energía no es una potencia"
    assert cop.to_watts("3", None) is None and cop.to_watts("x", "W") is None and cop.to_watts("nan", "W") is None


def test_a_constant_run_gives_its_cop_and_its_kwh():
    st = cop.new()
    feed(st, "2026-01-10", T0, 3000.0, 1000.0, 2.0)
    t = cop.summarize(st)["today"]
    assert t["th"] == 6.0 and t["el"] == 2.0 and t["hours"] == 2.0 and t["cop"] == 3.0


def test_standby_and_a_pump_alone_are_not_counted():
    st = cop.new()
    feed(st, "2026-01-10", T0, 0.0, 60.0, 5.0)           # bomba sola: 60 W
    assert cop.summarize(st)["today"] is None
    assert cop.instant(0.0, 60.0) is None and cop.instant(3000.0, 1000.0) == 3.0


def test_defrost_lowers_the_cop_instead_of_being_ignored():
    st = cop.new()
    t = feed(st, "2026-01-10", T0, 4000.0, 1000.0, 4.0)       # 16 kWh térmicos y 4 eléctricos
    feed(st, "2026-01-10", t + 30, -1000.0, 900.0, 0.5)         # desescarche: la máquina pierde calor
    d = cop.summarize(st)["today"]
    assert d["th"] < 16.0 and d["cop"] < 4.0, d


def test_a_gap_or_a_bad_reading_is_not_made_up():
    st = cop.new()
    t = feed(st, "2026-01-10", T0, 3000.0, 1000.0, 1.0)
    cop.sample(st, t + 3600, "2026-01-10", 3000.0, 1000.0, 5.0, True, False)     # una hora sin lecturas: hueco
    assert cop.summarize(st)["today"]["hours"] == 1.0
    cop.sample(st, t + 3630, "2026-01-10", None, 1000.0, 5.0, True, False)        # sensor caído: corta la integración
    cop.sample(st, t + 3660, "2026-01-10", 3000.0, 1000.0, 5.0, True, False)
    assert cop.summarize(st)["today"]["hours"] == 1.0
    cop.sample(st, t + 3690, "2026-01-10", 999999.0, 1000.0, 5.0, True, False)    # un valor imposible tampoco cuenta
    cop.sample(st, t + 3720, "2026-01-10", 3000.0, 1000.0, 5.0, True, False)
    assert cop.summarize(st)["today"]["hours"] == 1.0


def test_an_implausible_cop_is_not_shown_as_a_value():
    assert cop.instant(20000.0, 1000.0) is None and cop.instant(-500.0, 1000.0) is None
    st = cop.new()
    feed(st, "2026-01-10", T0, 30000.0, 1000.0, 3.0)
    assert cop.summarize(st)["today"]["cop"] is None


def test_the_day_closes_at_midnight_and_tiny_days_are_dropped():
    st = cop.new()
    t = feed(st, "2026-01-10", T0, 3000.0, 1000.0, 3.0)
    feed(st, "2026-01-11", t + 30, 3000.0, 1000.0, 0.2)       # 0,2 kWh: no dice nada
    s = cop.summarize(st)
    assert [d["day"] for d in s["days"]] == ["2026-01-10"] and s["today"]["day"] == "2026-01-11"
    feed(st, "2026-01-12", T0 + 3 * 86400, 3000.0, 1000.0, 0.1)
    assert [d["day"] for d in cop.summarize(st)["days"]] == ["2026-01-10"], "el día de 0,2 kWh no se guarda"


def test_cop_by_outdoor_temperature_only_counts_winter_heating():
    st = cop.new()
    t = feed(st, "2026-01-10", T0, 2800.0, 1000.0, 3.0, t_out=-2.0)
    t = feed(st, "2026-01-10", t + 30, 4200.0, 1000.0, 3.0, t_out=12.0)
    feed(st, "2026-01-10", t + 30, 5000.0, 1000.0, 3.0, t_out=2.0, winter=False)      # verano: no entra en los tramos
    by = {b["label"]: b for b in cop.summarize(st)["bins"]}
    assert by["menos de 0 °C"]["cop"] == 2.8 and by["10 a 15 °C"]["cop"] == 4.2
    assert by["0 a 5 °C"]["cop"] is None and by["0 a 5 °C"]["hours"] == 0.0


def test_comparison_needs_enough_days_of_each_kind_and_says_nothing_otherwise():
    st = cop.new()
    for i in range(3):
        feed(st, f"2026-01-{10 + i}", T0 + i * 86400, 3000.0, 1000.0, 4.0, used=False)
    assert cop.summarize(st)["compare"] is None
    for i in range(2):
        feed(st, f"2026-01-{20 + i}", T0 + (10 + i) * 86400, 3300.0, 1000.0, 4.0, used=True)
    assert cop.summarize(st)["compare"] is None, "dos días no bastan"
    feed(st, "2026-01-25", T0 + 15 * 86400, 3300.0, 1000.0, 4.0, used=True)
    feed(st, "2026-01-26", T0 + 16 * 86400, 3000.0, 1000.0, 4.0)       # cierra el día anterior
    c = cop.summarize(st)["compare"]
    assert c["with"] == 3.3 and c["without"] == 3.0 and c["delta"] == 0.3 and c["days_with"] == 3 and c["days_without"] >= 3


def test_summer_days_do_not_count_as_winter_and_history_is_capped():
    st = cop.new()
    feed(st, "2026-07-10", T0, 5000.0, 1000.0, 3.0, winter=False)
    cop.sample(st, T0 + 5 * 86400, "2026-07-11", 5000.0, 1000.0, 20.0, False, False)
    s = cop.summarize(st)
    assert s["days"][0]["winter"] is False and s["winter_30"]["days"] == 0 and s["winter_30"]["cop"] is None
    st = cop.new()
    for i in range(cop.MAX_DAYS + 20):
        st["days"].append({"day": f"d{i}", "th": 3.0, "el": 1.0, "h": 1.0, "winter": True, "with": False})
    st["day"] = {"day": "hoy", "th": 5.0, "el": 2.0, "h": 1.0, "winter": True, "with": False}
    cop.sample(st, T0, "mañana", 3000.0, 1000.0, 5.0, True, False)
    assert len(st["days"]) == cop.MAX_DAYS


def test_saved_state_round_trips_and_garbage_is_repaired():
    st = cop.new()
    feed(st, "2026-01-10", T0, 3000.0, 1000.0, 2.0)
    feed(st, "2026-01-11", T0 + 86400, 3500.0, 1000.0, 2.0)
    again = cop.load(json.loads(json.dumps(st)))
    assert cop.summarize(again) == cop.summarize(st)
    for junk in (None, [], "x", {"days": "no", "day": 3, "bins": [1]}, {"days": [None, {"day": 5}, {"day": "a", "th": "x", "el": -3, "h": 1}], "bins": [[1, 2]] * 5}):
        s = cop.load(junk)
        cop.summarize(s)
        json.dumps(s)


def test_the_module_never_calls_a_service_or_touches_home_assistant():
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "custom_components" / "casa_panel" / "cop.py").read_text(encoding="utf-8")
    for bad in ("homeassistant", ".services", "async_call(", "turn_on", "turn_off", "set_temperature", "select_option"):
        assert bad not in src, bad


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
