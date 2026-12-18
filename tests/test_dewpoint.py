"""Protección contra condensación: punto de rocío, reglas de bloqueo y su efecto en cada motor de salidas.

La parte que decide (`dewpoint`) es pura. Después se comprueba que los tres sitios que pueden refrigerar —el termostato mixto,
el termostato virtual de suelo radiante y las salidas (relés) de los termostatos— la respetan: cierran la válvula al
instante aunque falte ciclo mínimo, no abren mientras dure el riesgo y fallan hacia el lado seguro cuando falta la humedad.

Se ejecutan con `python tests/test_dewpoint.py` (hace falta `homeassistant` instalado) o con pytest.
"""
from __future__ import annotations

import asyncio
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import homeassistant  # noqa: F401, E402
from homeassistant.components.climate import HVACMode  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402

from custom_components.casa_panel import dewpoint, mixed, outputs, virtual  # noqa: E402
from custom_components.casa_panel.mixed import EqState, MixedError  # noqa: E402
from tests import test_mixed as tm  # noqa: E402
from tests import test_virtual as tv  # noqa: E402


# ----------------------------------------------------------------------------- el cálculo
def test_the_dew_point_matches_the_reference_values():
    for t, rh, expect in ((25.0, 50.0, 13.86), (20.0, 100.0, 20.0), (30.0, 70.0, 23.93), (10.0, 80.0, 6.71), (0.0, 50.0, -9.19)):
        got = dewpoint.dew_point(t, rh)
        assert got is not None and abs(got - expect) < 0.15, (t, rh, got, expect)
    # con humedad 100 % el punto de rocío es la propia temperatura, y nunca la supera
    for t in (5.0, 18.0, 26.0, 35.0):
        assert abs(dewpoint.dew_point(t, 100.0) - t) < 1e-6
    for rh in (10, 40, 70, 99):
        assert dewpoint.dew_point(24.0, rh) < 24.0


def test_readings_that_cannot_be_right_give_no_dew_point():
    for t, rh in ((None, 50), (20, None), (20, 0), (20, 0.5), (20, 100.5), (20, -3), (80, 50), (-60, 50), (math.nan, 50), (20, math.inf)):
        assert dewpoint.dew_point(t, rh) is None, (t, rh)


def test_the_dew_point_rises_with_humidity_and_with_temperature():
    last = None
    for rh in range(10, 101, 10):
        v = dewpoint.dew_point(25.0, float(rh))
        assert last is None or v > last
        last = v
    last = None
    for t in range(5, 40, 5):
        v = dewpoint.dew_point(float(t), 60.0)
        assert last is None or v > last
        last = v


# ----------------------------------------------------------------------------- la decisión
def ev(prev=False, t=26.0, rh=70.0, surface=None, margin=2.0, minimum=18.0):
    return dewpoint.evaluate(prev, t, rh, surface, margin, minimum)


def test_a_wet_room_blocks_the_cooling_and_a_dry_one_does_not():
    wet = ev(t=26.0, rh=70.0)           # punto de rocío ≈ 20 °C: más que el límite de 18 − 2
    assert wet.state == "blocked" and wet.blocked and wet.reason and "condensación" in wet.reason
    assert 19.5 < wet.dew < 20.8 and wet.limit == 18.0
    dry = ev(t=24.0, rh=45.0)           # punto de rocío ≈ 11 °C
    assert dry.state == "ok" and not dry.blocked and dry.reason is None


def test_the_limit_is_the_margin_below_the_cold_temperature():
    # punto de rocío 13,86 °C con 25 °C y 50 %
    assert not ev(t=25.0, rh=50.0, surface=16.0, margin=2.0).blocked      # 15,86 < 16
    assert ev(t=25.0, rh=50.0, surface=15.8, margin=2.0).blocked          # 15,86 >= 15,8
    assert not ev(t=25.0, rh=50.0, surface=16.0, margin=1.0).blocked      # con menos margen aguanta más
    assert ev(t=25.0, rh=50.0, surface=16.0, margin=3.0).blocked


def test_hysteresis_stops_the_output_from_flapping():
    # riesgo 15,86 frente a 16: libre si venía libre, pero sigue bloqueado si ya lo estaba (15,86 + 0,5 >= 16)
    assert not ev(prev=False, t=25.0, rh=50.0, surface=16.0).blocked
    assert ev(prev=True, t=25.0, rh=50.0, surface=16.0).blocked
    # con holgura suficiente (15,86 + 0,5 < 16,5) se libera
    assert not ev(prev=True, t=25.0, rh=50.0, surface=16.5).blocked
    # un bloqueo nuevo no depende del historial
    assert ev(prev=False, t=26.0, rh=70.0).blocked and ev(prev=True, t=26.0, rh=70.0).blocked


def test_a_measured_cold_temperature_replaces_the_assumed_one():
    assert ev(t=25.0, rh=50.0, surface=12.0, minimum=18.0).blocked        # agua a 12 °C: condensa aunque se asumiera 18
    assert not ev(t=25.0, rh=50.0, surface=22.0, minimum=10.0).blocked    # agua a 22 °C: seguro aunque se asumiera 10
    assert ev(t=25.0, rh=50.0, surface=None, minimum=15.0).limit == 15.0


def test_missing_readings_block_the_cooling():
    for kw, state in (({"rh": None}, "no_humidity"), ({"t": None}, "no_temp"), ({"rh": 0.0}, "no_humidity"), ({"rh": 130.0}, "no_humidity")):
        v = ev(**kw)
        assert v.blocked and v.state == state and v.reason, (kw, v)
        assert v.dew is None


def test_the_public_attributes_are_rounded_and_plain():
    p = ev(t=26.0, rh=70.0).public()
    assert set(p) == {"state", "blocked", "dew", "limit", "margin"} and p["blocked"] is True and p["limit"] == 18.0
    assert isinstance(p["dew"], float) and round(p["dew"], 1) == p["dew"]
    assert ev(rh=None).public()["dew"] is None


# ----------------------------------------------------------------------------- los ajustes
def test_defaults_and_partial_settings():
    assert dewpoint.validate(None, None) == dewpoint.DEFAULTS
    assert dewpoint.settings(None) == dewpoint.DEFAULTS and dewpoint.settings("raro") == dewpoint.DEFAULTS
    assert dewpoint.settings({"margin": 3.0})["min_surface"] == 18.0
    assert dewpoint.validate({"margin": 3, "enabled": False}, None) == {"enabled": False, "margin": 3.0, "min_surface": 18.0, "surface_sensor": None}


def test_invalid_settings_are_refused_with_a_reason():
    st = {"sensor.agua": ("14.0", {"device_class": "temperature"}), "sensor.hum": ("50", {"device_class": "humidity"})}
    get = lambda e: st.get(e)  # noqa: E731
    for raw, word in (
        ("texto", "formato"), ({"enabled": "si"}, "activa"), ({"enabled": 1}, "activa"),
        ({"margin": 0.1}, "margen"), ({"margin": 7}, "margen"), ({"margin": True}, "margen"), ({"margin": "dos"}, "margen"), ({"margin": math.nan}, "margen"),
        ({"min_surface": 5}, "impulsión"), ({"min_surface": 31}, "impulsión"), ({"min_surface": None}, "impulsión"),
        ({"surface_sensor": "switch.x"}, "sensor"), ({"surface_sensor": "sensor.nada"}, "no existe"), ({"surface_sensor": "sensor.hum"}, "temperatura"),
        ({"surface_sensor": 5}, "sensor"),
    ):
        try:
            dewpoint.validate(raw, get)
        except ValueError as e:
            assert word in str(e), (raw, str(e))
            continue
        raise AssertionError(f"aceptó {raw!r}")
    assert dewpoint.validate({"surface_sensor": "sensor.agua"}, get)["surface_sensor"] == "sensor.agua"


# ----------------------------------------------------------------------------- termostato mixto
def test_a_floor_that_cools_needs_a_humidity_probe_or_the_protection_switched_off():
    h = tm.make_hass(tm.drivers()["relays"][1])
    st = tm.sfn(h.st)
    out = mixed.validate(tm.spec(), st)
    floor, fan = out["equipment"]
    assert floor["dew_guard"] is True and fan["dew_guard"] is False        # el fancoil lleva bandeja de condensados
    assert out["dew"] == dewpoint.DEFAULTS
    try:
        mixed.validate(tm.spec(humidity=None), st)
    except MixedError as e:
        assert "humedad" in str(e) and "Suelo radiante" in str(e)
    else:
        raise AssertionError("aceptó un suelo que refrigera sin sonda de humedad")
    ok = mixed.validate(tm.spec(humidity=None, dew={"enabled": False}), st)
    assert ok["dew"]["enabled"] is False
    # sin modo frío no hay nada que proteger y no hace falta humedad
    heat_only = tm.spec(humidity=None)
    heat_only["equipment"][0] = {"kind": "floor", "heater": "switch.suelo", "modes": ["heat"]}
    assert mixed.validate(heat_only, st)["equipment"][0]["dew_guard"] is False
    # el instalador puede proteger también un fancoil, o dejar el suelo sin proteger
    spec = tm.spec()
    spec["equipment"][0]["dew_guard"], spec["equipment"][1]["dew_guard"] = False, True
    got = mixed.validate(spec, st)["equipment"]
    assert got[0]["dew_guard"] is False and got[1]["dew_guard"] is True
    spec["equipment"][0]["dew_guard"] = "si"
    try:
        mixed.validate(spec, st)
    except MixedError as e:
        assert "condensación" in str(e)
    else:
        raise AssertionError("aceptó un valor que no es booleano")
    try:
        mixed.validate(tm.spec(dew={"margin": 99}), st)
    except MixedError as e:
        assert "margen" in str(e)
    else:
        raise AssertionError("aceptó un margen absurdo")


WET = dict(prev=False, t=28.0, rh=80.0)


def blocked_verdict():
    v = ev(**WET)
    assert v.blocked
    return v


def test_the_blocked_floor_closes_its_valve_at_once_even_inside_the_minimum_cycle():
    item, h = tm.item_with()
    h.st["switch.suelo"] = ("on", {})
    eqs = {"floor": EqState(True, "cool"), "fancoil": EqState(False, "heat")}
    # la válvula acaba de abrirse hace 1 s (ciclo mínimo del suelo: 600 s): sin condensación no se tocaría...
    free = mixed.control(item, eqs, {"heat": 21.0, "cool": 24.0}, 20.0, tm.sfn(h.st), {"floor": 1.0})
    assert free.actions == []
    # ...pero con riesgo se cierra ya
    p = mixed.control(item, eqs, {"heat": 21.0, "cool": 24.0}, 28.0, tm.sfn(h.st), {"floor": 1.0}, dew=blocked_verdict())
    assert tm.acts(p) == [("turn_off", "switch.suelo")] and p.valve_changed == {"floor"}
    assert p.equip["floor"]["valve"] is False and p.equip["floor"]["dew"] is True and p.equip["floor"]["action"] == "idle"
    assert any("condensación" in x and "Suelo radiante" in x for x in p.problems), p.problems


def test_the_blocked_floor_never_opens_while_the_risk_lasts():
    item, h = tm.item_with()
    eqs = {"floor": EqState(True, "cool"), "fancoil": EqState(False, "heat")}
    for cur in (24.5, 26.0, 30.0):         # la temperatura pide frío, pero hay condensación
        p = mixed.control(item, eqs, {"heat": 21.0, "cool": 24.0}, cur, tm.sfn(h.st), {}, dew=blocked_verdict())
        assert p.actions == [] and p.equip["floor"]["valve"] is False
    ok = mixed.control(item, eqs, {"heat": 21.0, "cool": 24.0}, 26.0, tm.sfn(h.st), {}, dew=ev(t=24.0, rh=45.0))
    assert tm.acts(ok) == [("turn_on", "switch.suelo")]


def test_only_the_cooling_of_a_protected_equipment_is_blocked():
    item, h = tm.item_with()
    v = blocked_verdict()
    # calefacción del suelo: no se toca
    heat = mixed.control(item, {"floor": EqState(True, "heat"), "fancoil": EqState(False, "heat")}, {"heat": 21.0, "cool": 24.0}, 18.0, tm.sfn(h.st), {}, dew=v)
    assert tm.acts(heat) == [("turn_on", "switch.suelo")]
    # el fancoil refrigera con normalidad: no está protegido
    fc = mixed.control(item, {"floor": EqState(False, "heat"), "fancoil": EqState(True, "cool")}, {"heat": 21.0, "cool": 24.0}, 28.0, tm.sfn(h.st), {}, dew=v)
    assert ("turn_on", "switch.fan_frio") in tm.acts(fc) and not fc.equip["fancoil"].get("dew")
    # un termostato sin veredicto (protección apagada) no bloquea nada
    free = mixed.control(item, {"floor": EqState(True, "cool"), "fancoil": EqState(False, "heat")}, {"heat": 21.0, "cool": 24.0}, 28.0, tm.sfn(h.st), {}, dew=None)
    assert tm.acts(free) == [("turn_on", "switch.suelo")]


def test_the_mixed_entity_waits_for_dry_air_before_cooling_and_reports_why():
    h = tm.make_hass(temps=("28.0",))
    h.st["sensor.humedad"] = ("80", {"device_class": "humidity"})
    ent = tm.entity(h)
    clock = [1000.0]
    tm.drive(ent.async_set_equipment("floor", on=True, mode="cool"), clock)
    clock[0] += 700.0                      # pasa el ciclo mínimo del suelo (600 s): lo único que frena ya es la condensación
    tm.drive(ent._async_control(), clock)
    a = ent.extra_state_attributes
    assert h.service_calls == [], h.service_calls
    assert a["dew"]["blocked"] is True and a["dew"]["state"] == "blocked" and a["equipment"][0]["dew_blocked"] is True
    assert a["equipment"][0]["dew_guard"] is True and a["equipment"][1]["dew_guard"] is False
    assert "condensación" in (a["problem"] or "")
    # el aire se seca: abre
    h.st["sensor.humedad"] = ("40", {"device_class": "humidity"})
    tm.drive(ent._async_control(), clock)
    assert h.service_calls == [("homeassistant", "turn_on", "switch.suelo")], h.service_calls
    a = ent.extra_state_attributes
    assert a["dew"]["blocked"] is False and a["equipment"][0]["dew_blocked"] is False and "condensación" not in (a["problem"] or "")
    # vuelve la humedad: se cierra otra vez
    h.service_calls.clear()
    h.st["sensor.humedad"] = ("85", {"device_class": "humidity"})
    tm.drive(ent._async_control(), clock)          # el reloj no ha avanzado: la válvula acaba de abrirse y aun así se cierra
    assert h.service_calls == [("homeassistant", "turn_off", "switch.suelo")], h.service_calls


def test_the_mixed_entity_blocks_when_the_humidity_probe_goes_away():
    h = tm.make_hass(temps=("28.0",))
    ent = tm.entity(h)
    clock = [1000.0]
    tm.drive(ent.async_set_equipment("floor", on=True, mode="cool"), clock)
    clock[0] += 700.0
    tm.drive(ent._async_control(), clock)
    assert h.service_calls == [("homeassistant", "turn_on", "switch.suelo")], h.service_calls
    h.service_calls.clear()
    h.st["sensor.humedad"] = ("unavailable", {"device_class": "humidity"})
    tm.drive(ent._async_control(), clock)
    assert h.service_calls == [("homeassistant", "turn_off", "switch.suelo")], h.service_calls
    assert ent.extra_state_attributes["dew"]["state"] == "no_humidity" and "humedad" in ent.extra_state_attributes["problem"]


def test_a_mixed_thermostat_without_protected_cooling_publishes_no_dew():
    h = tm.make_hass()
    ent = tm.entity(h, dew={"enabled": False})
    tm.drive(ent._async_control())
    assert ent.extra_state_attributes["dew"] is None
    # y la sonda de humedad y la fría se vigilan para reevaluar al cambiar
    h2 = tm.make_hass()
    h2.st["sensor.agua"] = ("14.0", {"device_class": "temperature"})
    ent2 = tm.entity(h2, dew={"surface_sensor": "sensor.agua"})
    assert "sensor.humedad" in ent2._watched() and "sensor.agua" in ent2._watched()


def test_what_the_panel_wizard_sends_for_the_condensation_settings_is_accepted_and_survives_an_edit():
    import json
    got = tm._panel_node("""
const f = t._mxNew(); f.name = 'Dormitorio'; f.sensors = ['sensor.sonda']; f.humidity = 'sensor.humedad'; f.equip[0].heater = 'switch.suelo';
f.dew.margin = 3; f.dew.min = 16;
const a = t._mxPayload(f);
f.humidity = ''; const b = t._mxPayload(f);
f.dew.on = false; const c = t._mxPayload(f);
f.equip[0].dew = false; f.dew.on = true; const d = t._mxPayload(f);
console.log(JSON.stringify([a, b, c, d]));""")
    if got is None:
        return                                   # sin node no se puede ejecutar el código del panel
    a, b, c, d = json.loads(got)
    st = tm._panel_states()
    ok = mixed.validate(a, st)
    assert ok["dew"] == {"enabled": True, "margin": 3.0, "min_surface": 16.0, "surface_sensor": None} and ok["equipment"][0]["dew_guard"] is True
    try:
        mixed.validate(b, st)
    except MixedError as e:
        assert "humedad" in str(e)
    else:
        raise AssertionError("el servidor aceptó un suelo que refrigera sin humedad")
    assert mixed.validate(c, st)["dew"]["enabled"] is False
    assert mixed.validate(d, st)["equipment"][0]["dew_guard"] is False        # sin proteger y sin humedad: lo permite el instalador
    back = tm._panel_node(f"""
const it = {json.dumps({**ok, "climate": "climate.x"})};
console.log(JSON.stringify(t._mxPayload(t._mxFromItem(it))));""")
    assert mixed.validate(json.loads(back), st) == ok                         # editar y guardar no cambia nada


# ----------------------------------------------------------------------------- termostato virtual
def floor_spec(**kw):
    return {"name": "Suelo", "sensors": ["sensor.sonda_a"], "kind": "floor", "heater": "switch.caldera", "cooler": "switch.frio", **kw}


def test_a_virtual_floor_thermostat_needs_humidity_to_cool():
    h = tv.make_hass()
    try:
        tv.run(h, virtual.async_create, floor_spec())
    except virtual.VirtualError as e:
        assert "humedad" in str(e)
    else:
        raise AssertionError("creó un suelo que refrigera sin humedad")
    item = tv.run(tv.make_hass(), virtual.async_create, floor_spec(humidity="sensor.humedad"))
    assert item["dew_guard"] is True and item["humidity"] == "sensor.humedad" and item["dew"] == dewpoint.DEFAULTS
    off = tv.run(tv.make_hass(), virtual.async_create, floor_spec(dew={"enabled": False}))
    assert off["dew"]["enabled"] is False and off["humidity"] is None
    # un radiador (sin frío) o un fancoil no llevan protección
    rad = tv.run(tv.make_hass(), virtual.async_create, {"name": "Rad", "sensors": ["sensor.sonda_a"], "kind": "radiator", "heater": "switch.caldera"})
    assert rad["dew_guard"] is False
    fc = tv.run(tv.make_hass(), virtual.async_create, {"name": "Fc", "sensors": ["sensor.sonda_a"], "kind": "fancoil", "heater": "switch.caldera", "cooler": "switch.frio",
                                                          "modes": ["heat", "cool"]})
    assert fc["dew_guard"] is False
    for bad, word in ((floor_spec(humidity="switch.caldera"), "humedad"), (floor_spec(humidity="sensor.nada"), "existe"),
                      (floor_spec(humidity="sensor.humedad", dew={"margin": 40}), "margen")):
        try:
            tv.run(tv.make_hass(), virtual.async_create, bad)
        except virtual.VirtualError as e:
            assert word in str(e), (bad, str(e))
            continue
        raise AssertionError(f"aceptó {bad}")


def test_the_virtual_floor_closes_and_waits_for_dry_air():
    h = tv.make_hass(temps=("28.0",))
    h.st["sensor.humedad"] = ("80", {"device_class": "humidity"})
    ent, clock = tv.thermostat(h, kind="floor", modes=["heat", "cool"], cooler="switch.frio", heater="switch.caldera", humidity="sensor.humedad",
                               dew_guard=True, dew=dict(dewpoint.DEFAULTS), target_cool=24.0)
    tv.mode(ent, clock, HVACMode.COOL)
    tv.control(ent, clock)
    assert h.service_calls == [] and ent.extra_state_attributes["dew"]["blocked"] is True and "condensación" in ent._problem
    h.st["sensor.humedad"] = ("40", {"device_class": "humidity"})
    tv.control(ent, clock)
    assert h.service_calls == [("homeassistant", "turn_on", "switch.frio")], h.service_calls
    assert ent.extra_state_attributes["dew"]["blocked"] is False and not ent._problem
    h.service_calls.clear()
    h.st["sensor.humedad"] = ("90", {"device_class": "humidity"})     # vuelve la humedad con la válvula abierta
    ent._last_change = clock[0]                                        # aunque acabe de abrirse: cerrar es seguro
    tv.control(ent, clock)
    assert h.service_calls == [("homeassistant", "turn_off", "switch.frio")], h.service_calls


def test_a_virtual_thermostat_without_the_flag_ignores_humidity_and_calefaction_is_never_blocked():
    h = tv.make_hass(temps=("28.0",))
    h.st["sensor.humedad"] = ("95", {"device_class": "humidity"})
    ent, clock = tv.thermostat(h, kind="fancoil", modes=["heat", "cool"], cooler="switch.frio", heater="switch.caldera", target_cool=24.0)
    tv.mode(ent, clock, HVACMode.COOL)
    tv.control(ent, clock)
    assert h.service_calls == [("homeassistant", "turn_on", "switch.frio")] and ent.extra_state_attributes["dew"] is None
    h2 = tv.make_hass(temps=("18.0",))
    h2.st["sensor.humedad"] = ("95", {"device_class": "humidity"})
    ent2, clock2 = tv.thermostat(h2, kind="floor", modes=["heat", "cool"], cooler="switch.frio", heater="switch.caldera", humidity="sensor.humedad",
                                 dew_guard=True, dew=dict(dewpoint.DEFAULTS), target_heat=21.0)
    tv.mode(ent2, clock2, HVACMode.HEAT)
    tv.control(ent2, clock2)
    assert h2.service_calls == [("homeassistant", "turn_on", "switch.caldera")], h2.service_calls


# ----------------------------------------------------------------------------- salidas (relés) de los termostatos
def out_cfg(items, mode="cool", dew=None):
    return {"outputs": {"mode": mode, "margin": 0.3, "items": items, "dew": {**dewpoint.DEFAULTS, **(dew or {})}}}


def item(**kw):
    return {"on": True, "switches": ["switch.r1"], "respect_off": True, **kw}


def clim(hass, actual, setpoint, humidity=None, state="cool"):
    attrs = {"current_temperature": actual, "temperature": setpoint}
    if humidity is not None:
        attrs["current_humidity"] = humidity
    hass.states.async_set("climate.t", state, attrs)


async def _outputs_flow():
    cfg = out_cfg({"climate.t": item()})
    hass, calls, r = await tm_env(cfg)
    hass.states.async_set("switch.r1", "on")
    # modo frío con aire húmedo: la salida se cierra aunque la temperatura pida frío
    clim(hass, 28.0, 24.0, humidity=85)
    await r.async_evaluate()
    assert calls == [("switch", "turn_off", "switch.r1")], calls
    last = r.last["climate.t"]
    assert last["target"] == "off" and "condensación" in last["reason"] and last["dew"]["blocked"] is True
    # y no se abre mientras dure
    calls.clear()
    hass.states.async_set("switch.r1", "off")
    await r.async_evaluate()
    assert calls == [], calls
    # aire seco: vuelve a seguir la temperatura
    clim(hass, 28.0, 24.0, humidity=40)
    await r.async_evaluate()
    assert calls == [("switch", "turn_on", "switch.r1")] and r.last["climate.t"]["dew"]["blocked"] is False
    # sin lectura de humedad: fallo seguro
    calls.clear()
    hass.states.async_set("switch.r1", "on")
    clim(hass, 28.0, 24.0)
    await r.async_evaluate()
    assert calls == [("switch", "turn_off", "switch.r1")] and r.last["climate.t"]["dew"]["state"] == "no_humidity"
    # la protección se puede quitar a un termostato (un aire acondicionado, por ejemplo) o a toda la casa
    calls.clear()
    cfg["outputs"]["items"]["climate.t"]["dew"] = False
    hass.states.async_set("switch.r1", "off")
    await r.async_evaluate()
    assert calls == [("switch", "turn_on", "switch.r1")] and r.last["climate.t"]["dew"] is None
    calls.clear()
    cfg["outputs"]["items"]["climate.t"]["dew"] = True
    cfg["outputs"]["dew"]["enabled"] = False
    await r.async_evaluate()
    assert calls == [("switch", "turn_on", "switch.r1")] or calls == [], calls
    assert r.last["climate.t"]["dew"] is None and "condensación" not in r.last["climate.t"]["reason"]
    # en calefacción la humedad no importa
    cfg["outputs"]["dew"]["enabled"] = True
    cfg["outputs"]["mode"] = "heat"
    calls.clear()
    hass.states.async_set("switch.r1", "off")
    clim(hass, 18.0, 21.0, humidity=99, state="heat")
    await r.async_evaluate()
    assert calls == [("switch", "turn_on", "switch.r1")] and r.last["climate.t"]["dew"] is None


async def tm_env(cfg):
    from tests import test_outputs as to
    return await to._env(cfg)


def test_the_outputs_close_and_wait_when_there_is_condensation_risk():
    asyncio.run(_outputs_flow())


async def _outputs_probe_flow():
    # termostato de sonda y consigna sueltas: la humedad viene de su propia sonda
    cfg = out_cfg({"therm:a": item(humidity="sensor.h1")}, dew={"surface_sensor": "sensor.agua"})
    cfg["therms"] = [{"id": "a", "name": "Salon", "temp": "sensor.t1", "setpoint": "number.s1"}]
    hass, calls, r = await tm_env(cfg)
    hass.states.async_set("switch.r1", "on")
    hass.states.async_set("sensor.t1", "26.0")
    hass.states.async_set("number.s1", "24.0")
    hass.states.async_set("sensor.h1", "60")
    hass.states.async_set("sensor.agua", "12.0")        # agua a 12 °C: condensa con 26 °C y 60 % (punto de rocío ≈ 17,6 °C)
    await r.async_evaluate()
    assert calls == [("switch", "turn_off", "switch.r1")] and r.last["therm:a"]["dew"]["limit"] == 12.0, (calls, r.last)
    # misma habitación con agua a 22 °C: no condensa
    calls.clear()
    hass.states.async_set("switch.r1", "off")
    hass.states.async_set("sensor.agua", "22.0")
    await r.async_evaluate()
    assert calls == [("switch", "turn_on", "switch.r1")], calls
    # la sonda de humedad y la fría se vigilan para revaluar en cuanto cambien
    r._resubscribe()
    assert {"sensor.h1", "sensor.agua"} <= set(r._watched), r._watched


def test_a_pair_thermostat_uses_its_own_humidity_probe_and_the_cold_probe():
    asyncio.run(_outputs_probe_flow())


def test_the_outputs_settings_carry_the_dew_protection():
    d = outputs.validate({})
    assert d["dew"] == dewpoint.DEFAULTS and outputs.DEFAULT["dew"] == dewpoint.DEFAULTS
    ok = outputs.validate({"dew": {"margin": 3, "min_surface": 16, "enabled": True}, "items": {"k": {"on": False, "humidity": "sensor.h", "dew": False}}})
    assert ok["dew"]["margin"] == 3.0 and ok["items"]["k"]["humidity"] == "sensor.h" and ok["items"]["k"]["dew"] is False
    assert outputs.validate({"items": {"k": {"on": False}}})["items"]["k"] == {"on": False, "switches": [], "respect_off": True, "humidity": None, "dew": True}
    for bad in ({"dew": {"margin": 0}}, {"dew": "si"}, {"dew": {"enabled": "no"}},
                {"items": {"k": {"on": False, "humidity": "switch.x"}}}, {"items": {"k": {"on": False, "humidity": "no es"}}},
                {"items": {"k": {"on": False, "dew": "si"}}}):
        try:
            outputs.validate(bad)
        except ValueError:
            continue
        raise AssertionError(f"debía rechazar {bad!r}")


def test_a_config_saved_before_the_protection_existed_still_works():
    old = {"mode": "cool", "margin": 0.3, "items": {"climate.t": {"on": True, "switches": ["switch.r1"], "respect_off": True}}}
    new = outputs.validate(old)
    assert new["dew"] == dewpoint.DEFAULTS and new["items"]["climate.t"]["dew"] is True


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FALLA", name, "->", type(e).__name__, str(e)[:700])
    sys.exit(1 if fails else 0)
