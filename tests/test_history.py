"""Lectura del historial (solo lectura): series, arranque del modelo de cada habitación y revisión de una instalación."""
from __future__ import annotations

import asyncio
import importlib.util
import re
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import homeassistant  # noqa: F401
from homeassistant.core import HomeAssistant

from custom_components.casa_panel import heating, history_read, model

_spec = importlib.util.spec_from_file_location("model_tests", Path(__file__).parent / "test_model.py")
mt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mt)

H = 3600.0


def test_series_hold_the_last_value_and_forget_what_is_too_old_or_unavailable():
    rows = [(100.0, "20.0", {}), (200.0, "unavailable", {}), (300.0, "21.5", {}), (50.0, "19.0", {})]
    s = history_read.numeric(rows)
    assert [p[0] for p in s] == [50.0, 100.0, 200.0, 300.0], "se ordena"
    assert history_read.value_at(s, 150.0) == 20.0 and history_read.value_at(s, 250.0) is None, "un hueco no se rellena con el valor anterior"
    assert history_read.value_at(s, 310.0) == 21.5 and history_read.value_at(s, 10.0) is None
    assert history_read.value_at(s, 300.0 + 30 * H) == 21.5, "una consigna que no cambió en días sigue valiendo"
    assert history_read.value_at(s, 300.0 + 7 * H, max_age=6 * H) is None, "se puede descartar lo antiguo si se pide"
    clim = [(0.0, "heat", {"current_temperature": 19.5, "temperature": 21})]
    assert history_read.numeric(clim, "current_temperature") == [(0.0, 19.5)] and history_read.numeric(clim, "temperature") == [(0.0, 21.0)]
    assert history_read.state_at([(0.0, "ON", {})], 100.0) == "on" and history_read.state_at([], 5.0) is None


def test_the_zone_timeline_marks_heating_only_with_the_machine_on_and_the_room_below_its_setpoint():
    temp = [(0.0, 19.0)]
    out = history_read.zone_timeline(temp, [(0.0, 21.0)], [(0.0, 5.0)], [(0.0, 40.0)], [(0.0, "on", {})], 0.0, 3600.0)
    assert out and all(r[4] and r[3] == 40.0 and r[2] == 5.0 for r in out)
    off = history_read.zone_timeline(temp, [(0.0, 21.0)], [(0.0, 5.0)], [(0.0, 40.0)], [(0.0, "off", {})], 0.0, 3600.0)
    warm = history_read.zone_timeline([(0.0, 22.0)], [(0.0, 21.0)], [(0.0, 5.0)], [(0.0, 40.0)], [(0.0, "on", {})], 0.0, 3600.0)
    assert not any(r[4] for r in off) and not any(r[4] for r in warm)
    assert history_read.zone_timeline([], [(0.0, 21.0)], [(0.0, 5.0)], [], [], 0.0, 3600.0) == [], "sin temperatura no hay lectura"


def test_bootstrap_uses_the_history_with_little_weight_once_and_never_over_a_room_with_its_own_data():
    timeline, ts = [], 0.0
    ref = model.new("floor")
    rnd_end = mt.simulate(ref, 0.05, 0.045, days=10, t_out=7.0, swing=0.4)
    m = model.new("floor")
    temp = 20.0
    for k in range(10 * 48):
        heating_on = (k // 12) % 2 == 0
        temp = model.predict_temp(0.05, 0.045, temp, 40.0 if heating_on else None, heating_on, 7.0, 0.5)
        ts += 1800
        timeline.append((ts, round(temp, 1), 7.0, 40.0, heating_on))
    used = history_read.bootstrap(m, timeline, 123.0)
    assert used > 400 and m["boot"] == 123.0 and m["last"] is None and m["pend"] is None
    assert 0 < m["bins"][model.bin_of(7.0)]["n"] < ref["bins"][model.bin_of(7.0)]["n"]
    assert history_read.bootstrap(m, timeline, 200.0) == 0 and m["boot"] == 123.0, "solo una vez"
    own = model.new("floor")
    mt.simulate(own, 0.05, 0.045, days=3, t_out=7.0, swing=0.4)
    before = own["n_total"]
    assert before >= 20 and history_read.bootstrap(own, timeline, 5.0) == 0 and own["n_total"] == before, "con datos propios no se toca"


def _sample(ts, supply, deficits, on=True, tout=5.0):
    return {"ts": ts, "on": on, "supply": supply, "zones": [{"name": f"z{i}", "temp": 21.0 - d, "setpoint": 21.0, "tout": tout} for i, d in enumerate(deficits)]}


def test_the_audit_counts_the_time_with_a_high_supply_while_every_room_was_close_to_its_setpoint():
    base = 1_700_000_000.0
    samples = [_sample(base + k * 1800, 45.0, [0.2, 0.1]) for k in range(8)]             # 4 h con 45 °C y todo cerca: margen
    samples += [_sample(base + 86400 + k * 1800, 45.0, [1.5, 0.2]) for k in range(4)]     # 2 h con 45 °C pero una habitación lejos: justificado
    samples += [_sample(base + 2 * 86400 + k * 1800, 33.0, [0.2]) for k in range(6)]      # 3 h con impulsión baja
    samples += [_sample(base + 3 * 86400 + k * 1800, 45.0, [0.2], on=False) for k in range(4)]   # máquina parada: no cuenta
    a = history_read.audit(samples, cap=45.0)
    assert a["hours_on"] == 9.0 and a["hours_high"] == 6.0 and a["hours_margin"] == 4.0 and a["share_margin"] == 0.67
    assert a["avg_supply_margin"] == 45.0 and a["days"] and sum(d["hours"] for d in a["days"]) == 4.0
    assert history_read.audit([], 45.0)["share_margin"] is None and history_read.audit([], 45.0)["hours_on"] == 0.0


def test_the_gap_with_the_models_only_counts_rooms_that_predict_well():
    m = model.new("floor")
    mt.simulate(m, 0.05, 0.045, days=60, t_out=7.0, swing=0.4)
    assert model.confident(m, 7.0)
    samples = [_sample(1e9 + k * 1800, 45.0, [0.5], tout=7.0) for k in range(10)]
    g = history_read.model_gap(samples, {"z0": m}, 20.0, 55.0)
    assert g["samples"] == 10 and g["avg_used"] == 45.0 and g["avg_need"] < 45.0 and g["avg_gap"] > 0 and g["share_over"] == 1.0
    assert history_read.model_gap(samples, {"z0": model.new("floor")}, 20.0, 55.0)["samples"] == 0, "un modelo sin probar no cuenta"
    assert history_read.model_gap(samples, {}, 20.0, 55.0)["avg_gap"] is None


def test_the_history_module_cannot_call_a_service_or_write_anything():
    src = (Path(history_read.__file__)).read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.strip().startswith("#"))
    assert not re.search(r"\.services\b|\basync_call\(|\bturn_on\b|\bturn_off\b|\bset_value\b|\bselect_option\b|\bset_temperature\b|\bpress\b", code)


# ----------------------------------------------------------------------------- dentro del cerebro

def _rows_for(shadow_cfg, end, days=10):
    """Historial sintético de una habitación que se calienta 6 h sí y 6 h no, con una consigna fija."""
    start = end - days * 86400
    rows = {"sensor.e": [(start, "7", {})], "number.s": [(start, "40", {})], "switch.m": [(start, "on", {})], "number.c": [(start, "21", {})]}
    temp, ts, out = 20.0, start, []
    for k in range(days * 48):
        heating_on = (k // 12) % 2 == 0
        temp = model.predict_temp(0.05, 0.045, temp, 40.0 if heating_on else None, heating_on, 7.0, 0.5)
        ts += 1800
        out.append((ts, f"{temp:.1f}", {}))
    rows["sensor.t"] = out
    return rows


async def _bootstrap_flow():
    hass = HomeAssistant(tempfile.mkdtemp())
    shadow = heating.Shadow(hass)
    cfg = {"mode": "shadow", "profile": "haier_r290",
           "roles": {"power": "switch.m", "supply_setpoint": "number.s", "outdoor_temp": "sensor.e", "buffer_temp": "sensor.d"},
           "zones": [{"name": "Salón", "temp": "sensor.t", "setpoint": "number.c"}, {"name": "Cocina", "temp": "sensor.t", "setpoint": "number.c"}]}
    await shadow.async_set_config(cfg)
    end = time.time()
    rows = _rows_for(cfg, end)

    async def fetch(_hass, ids, _start, _end):
        return {k: v for k, v in rows.items() if k in ids}

    # una habitación ya tiene datos propios: el historial no la toca
    shadow.models["Cocina"] = model.new("floor")
    mt.simulate(shadow.models["Cocina"], 0.05, 0.045, days=3, t_out=7.0, swing=0.4)
    own_n = shadow.models["Cocina"]["n_total"]
    with patch.object(history_read, "async_fetch", fetch):
        res = await shadow.async_model_bootstrap(10)
        assert res["zones"]["Salón"]["used"] > 300 and res["zones"]["Salón"]["skipped"] is None
        assert res["zones"]["Cocina"]["used"] == 0 and "datos propios" in res["zones"]["Cocina"]["skipped"] and shadow.models["Cocina"]["n_total"] == own_n
        again = await shadow.async_model_bootstrap(10)
        assert again["zones"]["Salón"]["used"] == 0, "no se arranca dos veces"
        audit = await shadow.async_audit(10)
    assert audit["days"] == 10 and audit["audit"]["hours_on"] > 100 and audit["audit"]["cap"] == 45.0 and "model" in audit
    assert shadow.models["Salón"]["boot"] > 0 and shadow.status()["model"]["zones"]["Salón"]["boot"] > 0
    await shadow.async_close()

    async def broken(*_a, **_k):
        raise history_read.HistoryError("El registro histórico (recorder) no está activo en esta casa")

    off = heating.Shadow(hass)
    await off.async_set_config({"mode": "off"})
    try:
        await off.async_model_bootstrap(5)
        raise AssertionError("sin calefacción en sombra no debe leer nada")
    except history_read.HistoryError as e:
        assert "sombra" in str(e)
    with patch.object(history_read, "async_fetch", broken):
        sh2 = heating.Shadow(hass)
        await sh2.async_set_config(cfg)
        try:
            await sh2.async_audit(5)
            raise AssertionError("debía fallar")
        except history_read.HistoryError as e:
            assert "recorder" in str(e)
        await sh2.async_close()
    await off.async_close()


def test_the_shadow_bootstraps_from_history_without_touching_rooms_with_their_own_data_and_explains_failures():
    asyncio.run(_bootstrap_flow())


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
