"""Control horario por termostato: decisión pura, validación y escritura contra un Home Assistant de pruebas."""
from __future__ import annotations

import asyncio
import datetime as dt
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from homeassistant.core import HomeAssistant  # noqa: E402

from custom_components.casa_panel import tsched  # noqa: E402

UTC = dt.timezone.utc
MON = dt.datetime(2026, 12, 14, 0, 0, tzinfo=UTC)  # lunes
PLAN = [{"days": [0, 1, 2, 3, 4], "start": "07:00", "end": "22:00"}]
ENTRY = {"on": True, "comfort": 21, "eco": 17, "plan": PLAN}


def at(h, m=0, day=0):
    return MON.replace(hour=h, minute=m) + dt.timedelta(days=day)


def test_target_confort_y_ahorro():
    assert tsched.target(ENTRY, at(8)) == ("on", 21.0)
    assert tsched.target(ENTRY, at(23)) == ("off", 17.0)
    assert tsched.target(ENTRY, at(8, day=5)) == ("off", 17.0)  # sábado: sin franja
    assert tsched.target({**ENTRY, "on": False}, at(8)) is None
    assert tsched.target({"on": True, "plan": PLAN}, at(8)) is None  # sin consignas
    assert tsched.target(None, at(8)) is None


def test_validate():
    ok = tsched.validate({"climate.a": ENTRY})["climate.a"]
    assert ok["comfort"] == 21.0 and ok["plan"][0]["start"] == "07:00"
    for bad in (
        {"k": {"on": True, "comfort": 21, "eco": 17, "plan": []}},          # activo sin franjas
        {"k": {"on": True, "comfort": 21, "plan": PLAN}},                    # falta ahorro
        {"k": {"on": False, "comfort": 99, "eco": 17, "plan": PLAN}},        # fuera de rango
        {"k": {"on": False, "comfort": True, "eco": 17, "plan": PLAN}},      # bool no es número
        {"k": {"on": False, "comfort": "nan", "eco": 17, "plan": PLAN}},
        {"k": {"on": False, "plan": [{"days": [9], "start": "07:00", "end": "08:00"}]}},
        {"": {"on": False}}, "no es un mapa",
    ):
        try:
            tsched.validate(bad)
        except ValueError:
            continue
        raise AssertionError(f"debía rechazar {bad!r}")
    assert tsched.validate({"k": {"on": False}})["k"]["on"] is False  # desactivado puede estar incompleto


async def _env(cfg):
    hass = HomeAssistant(tempfile.mkdtemp())
    calls = []

    async def rec(call):
        calls.append((call.domain, call.service, dict(call.data)))
    for d, s in (("number", "set_value"), ("climate", "set_temperature")):
        hass.services.async_register(d, s, rec)
    hass.states.async_set("number.sp", "20", {"min": 5, "max": 30})
    hass.states.async_set("climate.a", "heat", {"min_temp": 7, "max_temp": 26, "temperature": 20})
    return hass, calls, tsched.Runner(hass, lambda: cfg)


async def _flow():
    cfg = {"therms": [{"id": "t1", "name": "Z1", "temp": "sensor.t", "setpoint": "number.sp"}],
           "tsched": {"therm:t1": ENTRY, "climate.a": {**ENTRY, "comfort": 30}}}
    hass, calls, r = await _env(cfg)
    await r.async_evaluate(at(6, 59))             # arranque: solo memoriza, no escribe
    assert calls == [], calls
    await r.async_evaluate(at(7, 0))              # entra en confort: escribe ambos
    got = {(c[0], c[2]["entity_id"]): c[2].get("value", c[2].get("temperature")) for c in calls}
    assert got == {("number", "number.sp"): 21.0, ("climate", "climate.a"): 26.0}, got   # el climate se acota a su máximo
    calls.clear()
    await r.async_evaluate(at(7, 1)); await r.async_evaluate(at(12))
    assert calls == [], "dentro de la misma franja no se vuelve a escribir (respeta cambios manuales)"
    await r.async_evaluate(at(22, 0))             # sale a ahorro
    assert sorted(c[2].get("value", c[2].get("temperature")) for c in calls) == [17.0, 17.0], calls
    calls.clear()
    # guardar un horario nuevo o distinto lo aplica al momento, aunque no haya cambiado de franja
    cfg["tsched"]["therm:t1"] = {**ENTRY, "comfort": 23}
    r.config_changed({"therm:t1": ENTRY, "climate.a": cfg["tsched"]["climate.a"]}, cfg["tsched"])
    await r.async_evaluate(at(22, 1)); 
    assert [c[2]["value"] for c in calls if c[0] == "number"] == [17.0], calls   # a las 22:01 toca ahorro
    calls.clear()
    # sin conexión no escribe
    hass.states.async_set("number.sp", "unavailable")
    await r.async_evaluate(at(23)); await r.async_evaluate(at(8, day=1))
    assert not [c for c in calls if c[0] == "number"], calls
    assert any("sin conexión" in n["result"] for n in r.log)
    # horario desactivado: deja de gestionarse
    cfg["tsched"]["therm:t1"] = {**ENTRY, "on": False}
    await r.async_evaluate(at(9, day=1)); assert "therm:t1" not in r.status()["state"]
    # entidad desconocida o sin consigna: se ignora sin romper
    cfg["tsched"]["sensor.raro"] = ENTRY
    await r.async_evaluate(at(9, day=1)); await r.async_evaluate(at(23, day=1))


def test_runner():
    asyncio.run(_flow())


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, str(e)[:600])
    sys.exit(1 if fails else 0)
