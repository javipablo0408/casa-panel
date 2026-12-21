"""Medición de ahorro con el contador de energía: días válidos, grados-día y comparación con y sin previsión."""
from __future__ import annotations

import copy

from custom_components.casa_panel import savings

H = 3600.0


def run_day(st, day, start_ts, kwh_per_hour, t_out, forecast_on, hours=24, step=600.0, start_kwh=1000.0, meter_start=None):
    """Simula un día entero de lecturas cada `step` segundos."""
    kwh = start_kwh if meter_start is None else meter_start
    n = int(hours * H / step)
    for i in range(n + 1):
        savings.sample(st, start_ts + i * step, day, kwh + kwh_per_hour * (i * step / H), t_out, forecast_on)
    return kwh + kwh_per_hour * hours


def fill(st, mode, n, rate, hdd=10.0, start=0):
    """Atajo: añade `n` días ya cerrados con un consumo de `rate` kWh por grado-día."""
    for i in range(n):
        st["days"].append({"date": f"2026-01-{start + i + 1:02d}", "kwh": round(rate * hdd, 2), "hdd": hdd, "tmean": 18 - hdd, "mode": mode})


def test_a_full_day_is_recorded_with_its_consumption_temperature_and_degree_days():
    st = savings.new()
    run_day(st, "2026-01-10", 0.0, 2.0, 8.0, False)
    savings.sample(st, 86400.0 + 60, "2026-01-11", 1100.0, 8.0, False)          # al cambiar de día se cierra el anterior
    assert len(st["days"]) == 1
    d = st["days"][0]
    assert d["date"] == "2026-01-10" and d["mode"] == "without"
    assert abs(d["kwh"] - 48.0) < 0.05 and abs(d["tmean"] - 8.0) < 0.05 and abs(d["hdd"] - 10.0) < 0.05
    assert st["day"] == "2026-01-11"                                            # y arranca el siguiente


def test_the_day_is_with_forecast_only_if_it_was_on_nearly_all_the_time():
    for fc_hours, expected in ((24, "with"), (0, "without"), (12, "mixed")):
        st = savings.new()
        n = int(24 * H / 600)
        for i in range(n + 1):
            savings.sample(st, i * 600.0, "2026-01-10", 1000 + i * 0.2, 8.0, i * 600.0 < fc_hours * H)
        savings.sample(st, 90000.0, "2026-01-11", 1100.0, 8.0, False)
        assert st["days"][0]["mode"] == expected, (fc_hours, st["days"])


def test_short_or_unreliable_days_are_dropped():
    st = savings.new()
    run_day(st, "2026-01-10", 0.0, 2.0, 8.0, False, hours=10)                    # solo se observaron 10 h
    run_day(st, "2026-01-11", 90000.0, 2.0, 8.0, False, hours=24)                # abrir el día 11 cierra el 10, que no se guarda
    assert st["days"] == []
    savings.sample(st, 90000.0 + 25 * H, "2026-01-12", 5000.0, 8.0, False)       # y el día 11, completo, sí
    assert len(st["days"]) == 1 and st["days"][0]["date"] == "2026-01-11"
    nodata = savings.new()                                                       # sin temperatura exterior no se puede calcular el frío
    for i in range(145):
        savings.sample(nodata, i * 600.0, "2026-01-10", 1000 + i, None, False)
    savings.sample(nodata, 90000.0, "2026-01-11", 1200.0, None, False)
    assert nodata["days"] == []
    reset = savings.new()                                                        # el contador volvió a cero a media jornada
    for i in range(145):
        savings.sample(reset, i * 600.0, "2026-01-10", 500 + i if i < 70 else i - 70, 8.0, False)
    savings.sample(reset, 90000.0, "2026-01-11", 100.0, 8.0, False)
    assert reset["days"] == []


def test_a_long_gap_between_readings_is_not_counted_as_measured_time():
    st = savings.new()
    savings.sample(st, 0.0, "2026-01-10", 1000.0, 8.0, False)
    savings.sample(st, 20 * H, "2026-01-10", 1040.0, 8.0, False)                # 20 h sin lecturas: solo se cuenta 1 h de temperatura
    assert st["temp_dt"] == savings.MAX_GAP_S and st["dt"] == savings.MAX_GAP_S


def test_readings_that_make_no_sense_are_ignored():
    st = savings.new()
    for bad in (None, float("nan"), float("inf"), -5.0):
        savings.sample(st, 0.0, "2026-01-10", bad, 8.0, False)
    assert st["day"] is None
    assert savings.to_kwh("12.5", "kWh") == 12.5 and savings.to_kwh("12500", "Wh") == 12.5 and savings.to_kwh("0.0125", "MWh") == 12.5
    assert savings.to_kwh("12", "°C") is None and savings.to_kwh("x", "kWh") is None and savings.to_kwh("12", None) is None
    assert savings.to_kwh(True, "kWh") is None


def test_no_figure_is_given_until_there_are_enough_days_of_each_kind():
    st = savings.new()
    fill(st, "without", 10, 2.0)
    r = savings.summarize(st)
    assert r["state"] == "collecting" and r["delta_pct"] is None and r["missing"] == savings.MIN_DAYS and r["without"]["n"] == 10 and r["with"]["n"] == 0
    fill(st, "with", 6, 1.8, start=10)
    r = savings.summarize(st)
    assert r["state"] == "collecting" and r["delta_pct"] is None and r["missing"] == 1
    fill(st, "with", 1, 1.8, start=20)
    r = savings.summarize(st)
    assert r["state"] == "provisional" and r["delta_pct"] == -10.0 and r["with"]["kwh_per_hdd"] == 1.8 and r["without"]["kwh_per_hdd"] == 2.0
    fill(st, "without", 4, 2.0, start=21)
    fill(st, "with", 7, 1.8, start=25)
    assert savings.summarize(st)["state"] == "ready" and savings.summarize(st)["delta_pct"] == -10.0


def test_mild_days_and_mixed_days_do_not_count_and_a_worse_result_is_shown_as_such():
    st = savings.new()
    fill(st, "without", 8, 2.0)
    fill(st, "with", 8, 2.4, start=8)
    fill(st, "with", 5, 0.5, hdd=1.0, start=16)                  # días templados: el cociente se dispara y se descartan
    fill(st, "mixed", 5, 9.0, start=21)
    r = savings.summarize(st)
    assert r["with"]["n"] == 8 and r["mixed"] == 5 and r["delta_pct"] == 20.0 and r["valid"] == 21 and r["valid_compared"] == 16   # con previsión consumió más: se dice tal cual


def test_the_saved_state_is_sanitised_and_bounded():
    st = savings.new()
    fill(st, "with", 3, 2.0)
    again = savings.load(copy.deepcopy(st))
    assert again["days"] == st["days"]
    junk = savings.load({"day": 5, "days": [1, {"date": "2026-01-01", "mode": "raro"}, {"date": "2026-01-02", "kwh": "mucho", "hdd": 4, "mode": "with"}], "last_kwh": "x"})
    assert junk["day"] is None and len(junk["days"]) == 1 and junk["days"][0]["kwh"] == 0.0 and junk["last_kwh"] == 0.0
    assert savings.load(None) == savings.new() and savings.load("x") == savings.new()
    big = savings.new()
    fill(big, "with", savings.MAX_DAYS + 50, 2.0, start=0)
    assert len(savings.load(big)["days"]) == savings.MAX_DAYS
    run = savings.new()
    for i in range(savings.MAX_DAYS + 5):
        savings.sample(run, i * 86400.0, f"d{i:05d}", 0.0, 8.0, False)
    assert len(run["days"]) <= savings.MAX_DAYS


def test_today_is_reported_while_the_day_is_in_progress():
    st = savings.new()
    for i in range(7):
        savings.sample(st, i * H, "2026-01-10", 1000.0 + i * 3, 8.0, False)
    t = savings.summarize(st)["today"]
    assert t == {"day": "2026-01-10", "kwh": 18.0, "hours": 6.0}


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
