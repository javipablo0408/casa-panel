"""Pruebas de la lógica de decisión del termostato (pura, sin Home Assistant).

Se ejecutan con `python tests/test_engine.py` o con pytest.
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys

# engine.py no depende de Home Assistant: se carga directamente para que estas pruebas corran en cualquier sitio.
_spec = importlib.util.spec_from_file_location("engine", pathlib.Path(__file__).parent.parent / "custom_components" / "casa_panel" / "engine.py")
engine = importlib.util.module_from_spec(_spec)
sys.modules["engine"] = engine  # los dataclasses necesitan encontrar su módulo
_spec.loader.exec_module(engine)
decide, mean_temperature = engine.decide, engine.mean_temperature


def d(mode, cur, tgt, on, since=None, cycle=0, cold=0.5, hot=0.5):
    return decide(mode, cur, tgt, cold, hot, on, since, cycle)


def test_heat_turns_on_when_too_cold_and_off_when_reached():
    assert d("heat", 19.0, 21.0, False).turn_on is True
    assert d("heat", 20.6, 21.0, False).turn_on is None            # dentro de la banda: no enciende
    assert d("heat", 21.6, 21.0, True).turn_on is False            # pasa de la consigna + tolerancia: para
    assert d("heat", 21.0, 21.0, True).turn_on is None             # en la banda: sigue como está


def test_cool_turns_on_when_too_hot_and_off_when_reached():
    assert d("cool", 26.0, 24.0, False).turn_on is True
    assert d("cool", 24.4, 24.0, False).turn_on is None
    assert d("cool", 23.4, 24.0, True).turn_on is False
    assert d("cool", 24.0, 24.0, True).turn_on is None


def test_heat_never_turns_on_when_it_is_hot_and_cool_never_when_cold():
    assert d("heat", 30.0, 21.0, False).turn_on is None
    assert d("cool", 10.0, 24.0, False).turn_on is None


def test_hysteresis_band_does_not_chatter():
    """Oscilando alrededor de la consigna no debe conmutar en cada lectura."""
    on, switches = False, 0
    for t in [20.4, 20.6, 20.4, 20.6, 21.0, 21.4, 21.0, 20.6, 20.4, 20.6, 21.0, 21.6, 21.0]:
        r = d("heat", t, 21.0, on)
        if r.turn_on is not None:
            on, switches = r.turn_on, switches + 1
    assert switches == 2  # una vez encendió (20.4 → … sin pasar 20.5 no) y una vez paró en 21.6


def test_off_mode_always_turns_the_output_off():
    assert d("off", 10.0, 21.0, True).turn_on is False
    assert d("off", 10.0, 21.0, False).turn_on is None
    assert d("off", 10.0, 21.0, True, since=0, cycle=999).turn_on is False  # apagar por seguridad no espera al ciclo


def test_no_valid_reading_switches_everything_off():
    r = d("heat", None, 21.0, True, since=0, cycle=999)
    assert r.turn_on is False and "seguridad" in r.reason          # y sin esperar al ciclo mínimo
    assert d("cool", None, 24.0, False).turn_on is None
    assert d("heat", 20.0, None, True).turn_on is False


def test_minimum_cycle_delays_regulation_but_not_safety():
    assert d("heat", 18.0, 21.0, False, since=30, cycle=180).turn_on is None      # quiere encender, pero espera
    assert "ciclo mínimo" in d("heat", 18.0, 21.0, False, since=30, cycle=180).reason
    assert d("heat", 18.0, 21.0, False, since=200, cycle=180).turn_on is True     # ya pasó el ciclo
    assert d("cool", 22.0, 24.0, True, since=10, cycle=300).turn_on is None       # quiere parar, pero espera
    assert d("heat", 18.0, 21.0, False, since=None, cycle=180).turn_on is True    # sin historial no se espera


def test_unknown_mode_is_treated_as_off():
    assert d("auto", 10.0, 21.0, True).turn_on is False
    assert d("fan_only", 10.0, 21.0, False).turn_on is None


def test_mean_temperature_ignores_garbage():
    assert mean_temperature(["20", "22"]) == 21.0
    assert mean_temperature(["20", "unavailable", "unknown", None, "", "nan", "inf"]) == 20.0
    assert mean_temperature(["unavailable", "unknown"]) is None
    assert mean_temperature([]) is None
    assert round(mean_temperature([20, 21.5, "22.5"]), 3) == 21.333


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, e)
    sys.exit(1 if fails else 0)
