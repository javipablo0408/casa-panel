"""Salidas de los termostatos (relés de electroválvula): la regla frente a las automatizaciones de la persona usuaria,
la validación y la escritura contra un Home Assistant de pruebas.

`tests/fixtures/ev_control_ejemplo.yaml` es su ejemplo: se renderizan sus condiciones con el motor de plantillas de Home
Assistant y la regla de `outputs.decide` debe dar siempre lo mismo.
"""
from __future__ import annotations

import asyncio
import inspect
import random
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.helpers.template import Template  # noqa: E402

from custom_components.casa_panel import outputs  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
DOC = yaml.safe_load((FIX / "ev_control_ejemplo.yaml").read_text(encoding="utf-8"))
AUTOS = DOC["automation"]
A0 = AUTOS[0]
GUARD = A0["condition"][0]["value_template"]
ON_TPL = A0["action"][0]["choose"][0]["conditions"][0]["value_template"]
OFF_TPL = A0["action"][0]["choose"][1]["conditions"][0]["value_template"]


def _render(hass, tpl, ctx):
    return Template(tpl, hass).async_render(variables=ctx, parse_result=True)


def test_the_example_automations_are_all_the_same_rule():
    assert len(AUTOS) == 7
    for a in AUTOS:
        ch = a["action"][0]["choose"]
        assert ch[0]["conditions"][0]["value_template"] == ON_TPL and ch[1]["conditions"][0]["value_template"] == OFF_TPL
        assert a["condition"][0]["value_template"] == GUARD
        assert ch[0]["sequence"][0]["service"] == "switch.turn_on" and ch[1]["sequence"][0]["service"] == "switch.turn_off"
        assert ch[0]["sequence"][0]["target"] == ch[1]["sequence"][0]["target"]   # los mismos relés para encender y apagar


def test_decide_gives_what_the_user_automations_give():
    async def run():
        hass = HomeAssistant(tempfile.mkdtemp())
        rnd = random.Random(7)
        vectors = []
        for _ in range(500):
            sp = round(rnd.uniform(10, 30) * 2) / 2
            mar = round(rnd.uniform(0.1, 2.0), 1)
            act = round(rnd.uniform(sp - 3, sp + 3), 1)
            vectors.append((sp, mar, act))
        for sp in (19.0, 21.0, 22.5):       # justo en los límites de la banda
            for mar in (0.1, 0.3, 0.5, 1.0):
                for d in (-mar, mar, 0.0, -mar - 0.1, mar + 0.1):
                    vectors.append((sp, mar, round(sp + d, 1)))
        n = 0
        for sp, mar, act in vectors:
            for modo, mode in (("calor", "heat"), ("frio", "cool")):
                ctx = {"setpoint": sp, "actual": act, "modo": modo, "margen": float(str(mar))}
                want_on, want_off = _render(hass, ON_TPL, ctx), _render(hass, OFF_TPL, ctx)
                want = "on" if want_on else "off" if want_off else None
                assert outputs.decide(mode, act, sp, mar) == want, (mode, act, sp, mar, want_on, want_off)
                n += 1
        assert n > 1000
    asyncio.run(run())


def test_the_reading_guard_is_the_one_of_the_yaml():
    async def run():
        hass = HomeAssistant(tempfile.mkdtemp())
        for sp in (21.5, "21.5", None, "unknown", "unavailable", "abc", "", float("nan")):
            for act in (20.0, "20", None, "unavailable"):
                yaml_ok = bool(_render(hass, GUARD, {"setpoint": sp, "actual": act}))
                ours = outputs._num(sp) is not None and outputs._num(act) is not None
                assert ours == yaml_ok, (sp, act, yaml_ok, ours)
    asyncio.run(run())


def test_it_is_reevaluated_every_five_minutes_like_the_yaml():
    assert any(t.get("platform") == "time_pattern" and t.get("minutes") == "/5" for t in A0["trigger"])
    assert any(t.get("platform") == "homeassistant" and t.get("event") == "start" for t in A0["trigger"])
    seen = {}

    async def run():
        hass = HomeAssistant(tempfile.mkdtemp())
        with patch("homeassistant.helpers.event.async_track_time_interval", lambda h, cb, interval: seen.setdefault("iv", interval) and (lambda: None)), \
             patch("homeassistant.helpers.start.async_at_started", lambda h, cb: (lambda: None)):
            outputs.Runner(hass, lambda: {"outputs": outputs.DEFAULT}).start()
    asyncio.run(run())
    assert seen["iv"].total_seconds() == 300


def test_validate():
    ok = outputs.validate({"mode": "cool", "margin": 0.5, "items": {"climate.a": {"on": True, "switches": ["switch.r1", "valve.v1", "switch.r1"]}}})
    assert ok["mode"] == "cool" and ok["margin"] == 0.5
    assert ok["items"]["climate.a"] == {"on": True, "switches": ["switch.r1", "valve.v1"], "respect_off": True,
                                        "humidity": None, "dew": True}   # sin repetidos
    assert outputs.validate({}) == {"mode": "heat", "margin": 0.3, "items": {},
                                    "dew": {"enabled": True, "margin": 2.0, "min_surface": 18.0, "surface_sensor": None}}
    assert outputs.validate({"items": {"k": {"on": False}}})["items"]["k"]["switches"] == []   # desactivado puede estar vacío
    for bad in (
        {"mode": "auto"}, {"margin": 0.05}, {"margin": 2.5}, {"margin": True}, {"margin": "0.3"}, "no es un mapa",
        {"items": {"k": {"on": True}}},                                                        # activo sin relés
        {"items": {"k": {"on": False, "switches": ["light.sala"]}}},                          # dominio no admitido
        {"items": {"k": {"on": False, "switches": ["switch.Mal"]}}},
        {"items": {"k": {"on": False, "switches": ["switch.r%d" % i for i in range(9)]}}},    # demasiados
        {"items": {"": {"on": False}}},
        {"items": {"a": {"on": True, "switches": ["switch.r1"]}, "b": {"on": True, "switches": ["switch.r1"]}}},   # un relé, dos termostatos
    ):
        try:
            outputs.validate(bad)
        except ValueError:
            continue
        raise AssertionError(f"debía rechazar {bad!r}")
    # un relé repetido entre un termostato activo y otro desactivado no choca
    outputs.validate({"items": {"a": {"on": True, "switches": ["switch.r1"]}, "b": {"on": False, "switches": ["switch.r1"]}}})


async def _env(cfg):
    hass = HomeAssistant(tempfile.mkdtemp())
    calls = []

    async def rec(call):
        calls.append((call.domain, call.service, call.data["entity_id"]))
    for d, ss in (("switch", ("turn_on", "turn_off")), ("input_boolean", ("turn_on", "turn_off")), ("valve", ("open_valve", "close_valve"))):
        for s in ss:
            hass.services.async_register(d, s, rec)
    return hass, calls, outputs.Runner(hass, lambda: cfg)


def _cfg(items, mode="heat", margin=0.3, **extra):
    return {"outputs": {"mode": mode, "margin": margin, "items": items}, **extra}


def _clim(hass, actual, setpoint, state="heat"):
    # con una humedad normal (45 %): la protección contra condensación no interviene en estas pruebas de la regla
    hass.states.async_set("climate.t", state, {"current_temperature": actual, "temperature": setpoint, "current_humidity": 45})


async def _rule_flow():
    item = {"on": True, "switches": ["switch.r1", "switch.r2"], "respect_off": True}
    cfg = _cfg({"climate.t": item})
    hass, calls, r = await _env(cfg)
    hass.states.async_set("switch.r1", "off"); hass.states.async_set("switch.r2", "off")
    # calor: por debajo de consigna - margen se encienden todos los relés
    _clim(hass, 20.6, 21.0); await r.async_evaluate()
    assert calls == [("switch", "turn_on", "switch.r1"), ("switch", "turn_on", "switch.r2")], calls
    assert r.last["climate.t"]["target"] == "on" and r.log[-1]["result"] == "aplicada"
    calls.clear()
    # ya están encendidos: no se vuelve a llamar al servicio
    hass.states.async_set("switch.r1", "on"); hass.states.async_set("switch.r2", "on")
    await r.async_evaluate(); assert calls == [], calls
    # dentro de la banda no se toca nada (conservan su estado)
    _clim(hass, 21.0, 21.0); await r.async_evaluate(); assert calls == [] and r.last["climate.t"]["target"] is None
    _clim(hass, 21.3, 21.0); await r.async_evaluate(); assert calls == [], "justo en el límite superior aún no apaga"
    # por encima de consigna + margen se apagan
    _clim(hass, 21.4, 21.0); await r.async_evaluate()
    assert calls == [("switch", "turn_off", "switch.r1"), ("switch", "turn_off", "switch.r2")], calls
    calls.clear()
    # un relé desfasado (apagado con la temperatura baja) se corrige en la siguiente evaluación; solo ese
    hass.states.async_set("switch.r1", "off"); hass.states.async_set("switch.r2", "on")
    _clim(hass, 20.0, 21.0); await r.async_evaluate()
    assert calls == [("switch", "turn_on", "switch.r1")], calls
    calls.clear()
    # modo frío: al revés
    cfg["outputs"]["mode"] = "cool"
    hass.states.async_set("switch.r1", "off"); hass.states.async_set("switch.r2", "off")
    _clim(hass, 22.0, 21.0, "cool"); await r.async_evaluate()
    assert [c[1] for c in calls] == ["turn_on", "turn_on"], calls
    calls.clear()
    hass.states.async_set("switch.r1", "on"); hass.states.async_set("switch.r2", "on")
    _clim(hass, 20.0, 21.0, "cool"); await r.async_evaluate()
    assert [c[1] for c in calls] == ["turn_off", "turn_off"], calls
    calls.clear()
    # el margen global se respeta
    cfg["outputs"]["mode"], cfg["outputs"]["margin"] = "heat", 1.0
    hass.states.async_set("switch.r1", "off"); hass.states.async_set("switch.r2", "off")
    _clim(hass, 20.5, 21.0); await r.async_evaluate(); assert calls == [], "con margen 1 °C, 20,5 aún está dentro de la banda"
    _clim(hass, 19.9, 21.0); await r.async_evaluate(); assert len(calls) == 2


def test_the_rule_against_a_climate():
    asyncio.run(_rule_flow())


async def _guards_flow():
    cfg = _cfg({"climate.t": {"on": True, "switches": ["switch.r1", "switch.r2"], "respect_off": True}})
    hass, calls, r = await _env(cfg)
    hass.states.async_set("switch.r1", "off"); hass.states.async_set("switch.r2", "off")
    # sin lectura válida no se toca nada
    for attrs in ({"current_temperature": None, "temperature": 21}, {"current_temperature": 18, "temperature": None}, {"current_temperature": "x", "temperature": 21}, {}):
        hass.states.async_set("climate.t", "heat", attrs); await r.async_evaluate()
        assert calls == [] and "sin lectura" in r.last["climate.t"]["reason"], (attrs, calls)
    hass.states.async_set("climate.t", "unavailable"); await r.async_evaluate(); assert calls == []
    hass.states.async_remove("climate.t"); await r.async_evaluate(); assert calls == []
    # termostato apagado: se cierran las salidas aunque haga frío
    hass.states.async_set("switch.r1", "on"); hass.states.async_set("switch.r2", "on")
    _clim(hass, 15.0, 21.0, "off"); await r.async_evaluate()
    assert [c[1] for c in calls] == ["turn_off", "turn_off"], calls
    calls.clear()
    # ...salvo que se haya desmarcado «cerrar si está apagado»: entonces manda la temperatura
    cfg["outputs"]["items"]["climate.t"]["respect_off"] = False
    hass.states.async_set("switch.r1", "off"); hass.states.async_set("switch.r2", "off")
    await r.async_evaluate(); assert [c[1] for c in calls] == ["turn_on", "turn_on"], calls
    calls.clear()
    # un relé sin conexión se anota y no frena a los demás
    cfg["outputs"]["items"]["climate.t"]["respect_off"] = True
    _clim(hass, 18.0, 21.0)
    hass.states.async_set("switch.r1", "unavailable"); hass.states.async_set("switch.r2", "off")
    await r.async_evaluate()
    assert calls == [("switch", "turn_on", "switch.r2")] and any("sin conexión" in n["result"] for n in r.log)
    # un relé que ya no existe se ignora sin romper
    calls.clear(); cfg["outputs"]["items"]["climate.t"]["switches"] = ["switch.fantasma", "switch.r2"]
    await r.async_evaluate(); assert calls == [("switch", "turn_on", "switch.r2")], calls
    # salidas desactivadas: deja de gestionarse y no escribe
    calls.clear(); cfg["outputs"]["items"]["climate.t"]["on"] = False
    await r.async_evaluate(); assert calls == [] and "climate.t" not in r.status()["last"]


def test_guards():
    asyncio.run(_guards_flow())


async def _kinds_flow():
    cfg = _cfg({"therm:z1": {"on": True, "switches": ["valve.v1"], "respect_off": True},
                "climate.b": {"on": True, "switches": ["input_boolean.sim"], "respect_off": True}},
               therms=[{"id": "z1", "name": "Z1", "temp": "sensor.t", "setpoint": "number.sp"}])
    hass, calls, r = await _env(cfg)
    hass.states.async_set("valve.v1", "closed"); hass.states.async_set("input_boolean.sim", "off")
    hass.states.async_set("sensor.t", "19.5"); hass.states.async_set("number.sp", "21")      # de sonda y consigna: lee los dos estados
    hass.states.async_set("climate.b", "heat", {"current_temperature": 18, "temperature": 21})
    await r.async_evaluate()
    assert ("valve", "open_valve", "valve.v1") in calls and ("input_boolean", "turn_on", "input_boolean.sim") in calls, calls
    calls.clear()
    hass.states.async_set("valve.v1", "open")
    hass.states.async_set("sensor.t", "22")
    await r.async_evaluate()
    assert ("valve", "close_valve", "valve.v1") in calls, calls
    calls.clear()
    hass.states.async_set("sensor.t", "unavailable"); hass.states.async_set("valve.v1", "open")
    await r.async_evaluate(); assert [c for c in calls if c[0] == "valve"] == []
    assert r._entities("therm:z1") == ["sensor.t", "number.sp"] and r._entities("climate.b") == ["climate.b"] and r._entities("group:x") == []


def test_pair_thermostats_valves_and_input_booleans():
    asyncio.run(_kinds_flow())


async def _watch_flow():
    from homeassistant.core import CoreState  # noqa: PLC0415
    cfg = _cfg({"climate.t": {"on": True, "switches": ["switch.r1"], "respect_off": True}})
    hass, calls, r = await _env(cfg)
    hass.set_state(CoreState.running)
    hass.states.async_set("switch.r1", "off"); _clim(hass, 21.0, 21.0)
    r._resubscribe()
    assert r._watched == frozenset({"climate.t"})
    _clim(hass, 20.0, 21.0)                      # cambia la temperatura: se reevalúa sin esperar a los 5 min
    for _ in range(20):
        await asyncio.sleep(0.02)
        if calls:
            break
    assert calls == [("switch", "turn_on", "switch.r1")], calls
    cfg["outputs"]["items"]["climate.t"]["on"] = False
    r._resubscribe(); assert r._watched == frozenset()
    r.stop()


def test_a_state_change_triggers_the_evaluation():
    asyncio.run(_watch_flow())


class _Conn:
    def __init__(self):
        self.res, self.err = None, None

    def send_result(self, _id, r):
        self.res = r

    def send_error(self, _id, code, msg):
        self.err = (code, msg)


class _Store:
    def __init__(self):
        self.saved = None

    async def async_save(self, cfg):
        self.saved = cfg


async def _ws_flow():
    from custom_components.casa_panel import ws_outputs_global, ws_outputs_set, ws_outputs_status, ws_set_config  # noqa: PLC0415
    from custom_components.casa_panel.const import DEFAULT_CONFIG, DOMAIN  # noqa: PLC0415
    cfg = {**DEFAULT_CONFIG, "therms": [{"id": "z1", "name": "Z1", "temp": "sensor.t", "setpoint": "number.sp"}], "groups": [{"id": "g1", "name": "G", "members": ["climate.a"]}]}
    hass, calls, r = await _env(cfg)
    hass.states.async_set("climate.a", "heat", {"current_temperature": 20, "temperature": 21}); hass.states.async_set("climate.b", "heat", {})
    hass.states.async_set("switch.r1", "off"); hass.states.async_set("switch.r2", "off")
    st = _Store(); hass.data[DOMAIN] = {"store": st, "config": cfg, "outputs": r}
    f_set, f_glob, f_stat, f_cfg = (inspect.unwrap(x) for x in (ws_outputs_set, ws_outputs_global, ws_outputs_status, ws_set_config))

    async def go(fn, **msg):
        c = _Conn(); res = fn(hass, c, {"id": 1, **msg})
        if inspect.isawaitable(res):
            await res
        return c

    c = await go(f_set, key="climate.nope", entry={"on": False})
    assert c.err and c.err[0] == "unknown_thermostat", c.err
    c = await go(f_set, key="group:g1", entry={"on": False})                      # un grupo no tiene temperatura propia
    assert c.err and c.err[0] == "unknown_thermostat", c.err
    c = await go(f_set, key="climate.a", entry={"on": True})
    assert c.err and c.err[0] == "invalid_config", c.err                           # activar sin relés
    c = await go(f_set, key="climate.a", entry={"on": True, "switches": ["switch.r1"]})
    assert c.err is None and st.saved["outputs"]["items"]["climate.a"]["switches"] == ["switch.r1"]
    await asyncio.sleep(0.05); await r.async_evaluate()                            # el guardado reevalúa: 20 < 21 - 0,3
    assert ("switch", "turn_on", "switch.r1") in calls, calls
    c = await go(f_set, key="climate.b", entry={"on": True, "switches": ["switch.r1"]})
    assert c.err and "ya lo controla" in c.err[1], c.err                           # un relé, un termostato
    c = await go(f_set, key="therm:z1", entry={"on": False, "switches": ["switch.r2"]})
    assert c.err is None and set(st.saved["outputs"]["items"]) == {"climate.a", "therm:z1"}
    c = await go(f_set, key="therm:z1", entry={"on": False, "switches": []})      # sin relés y desactivado: se borra
    assert set(st.saved["outputs"]["items"]) == {"climate.a"}
    c = await go(f_glob, mode="cool", margin=0.5)
    assert c.err is None and st.saved["outputs"]["mode"] == "cool" and st.saved["outputs"]["margin"] == 0.5
    assert st.saved["outputs"]["items"]["climate.a"]["on"] is True              # cambiar el modo no toca los termostatos
    for bad in ({"margin": 9}, {"margin": 0}):
        c = await go(f_glob, **bad); assert c.err and c.err[0] == "invalid_config", (bad, c.err)
    assert hass.data[DOMAIN]["config"]["outputs"]["mode"] == "cool"
    c = await go(f_stat)
    assert "climate.a" in c.res["last"] and isinstance(c.res["log"], list)
    # el borrador del Instalador trae una copia vieja de las salidas: no debe pisar las guardadas
    c = await go(f_cfg, config={"hidden": ["light.x"], "outputs": {"mode": "heat", "margin": 0.3, "items": {}}})
    assert c.err is None, c.err
    assert hass.data[DOMAIN]["config"]["outputs"]["items"]["climate.a"]["on"] is True and hass.data[DOMAIN]["config"]["outputs"]["mode"] == "cool"
    r.stop()


def test_ws():
    asyncio.run(_ws_flow())


# ----------------------------------------------------------------------------- ciclo proporcional (opcional)

def test_the_proportional_share_grows_with_the_distance_to_the_setpoint():
    d = outputs.duty
    assert d("heat", 22.0, 21.0, 1.0, 0.3) == 0.0 and d("heat", 21.3, 21.0, 1.0, 0.3) == 0.0, "por encima de consigna + margen: cerrada"
    assert d("heat", 19.9, 21.0, 1.0, 0.3) == 1.0 and d("heat", 15.0, 21.0, 1.0, 0.3) == 1.0, "con un déficit de la banda o más: abierta"
    assert 0.2 < d("heat", 21.0, 21.0, 1.0, 0.3) < 0.3, "en la consigna mantiene un poco de calor"
    assert d("heat", 20.5, 21.0, 1.0, 0.3) > d("heat", 20.9, 21.0, 1.0, 0.3) > d("heat", 21.1, 21.0, 1.0, 0.3)
    assert d("cool", 22.0, 21.0, 1.0, 0.3) == 1.0 and d("cool", 20.0, 21.0, 1.0, 0.3) == 0.0 and d("cool", 21.0, 21.0, 1.0, 0.3) == d("heat", 21.0, 21.0, 1.0, 0.3)


def test_the_cycle_opens_for_its_share_and_never_pulses_for_less_than_the_minimum():
    per = 900.0
    assert outputs.phase(0.0, per, 0.5) == ("on", 450.0) and outputs.phase(450.0, per, 0.5) == ("off", 450.0)
    assert outputs.phase(899.0, per, 0.5) == ("off", 1.0) and outputs.phase(per, per, 0.5) == ("on", 450.0), "el periodo se repite"
    assert outputs.phase(100.0, per, 0.0) == ("off", None) and outputs.phase(100.0, per, 1.0) == ("on", None)
    assert outputs.phase(100.0, per, 0.1) == ("off", None), "90 s abierta es menos de lo que aguanta una válvula: se queda cerrada"
    assert outputs.phase(100.0, per, 0.9) == ("on", None), "90 s cerrada tampoco: se queda abierta"
    on_total = sum(1 for t in range(0, 900, 5) if outputs.phase(float(t), per, 0.4)[0] == "on") * 5
    assert on_total == 360, on_total


def test_the_proportional_settings_are_validated_and_omitted_when_not_given():
    base = {"mode": "heat", "margin": 0.3, "items": {"climate.a": {"on": True, "switches": ["switch.r1"]}}}
    assert "prop" not in outputs.validate(base)["items"]["climate.a"]
    ok = {**base, "items": {"climate.a": {"on": True, "switches": ["switch.r1"], "prop": {"on": True, "period_min": 20, "band": 1.5}}}}
    assert outputs.validate(ok)["items"]["climate.a"]["prop"] == {"on": True, "period_min": 20.0, "band": 1.5}
    assert outputs.validate({**base, "items": {"climate.a": {"on": True, "switches": ["switch.r1"], "prop": {}}}})["items"]["climate.a"]["prop"] == \
        {"on": False, "period_min": 15.0, "band": 1.0}
    for bad in ({"on": "si"}, {"period_min": 1}, {"period_min": 120}, {"band": 0}, {"band": 9}, {"otro": 1}, {"period_min": True}, [], "x"):
        try:
            outputs.validate({**base, "items": {"climate.a": {"on": True, "switches": ["switch.r1"], "prop": bad}}})
        except ValueError:
            continue
        raise AssertionError(bad)


async def _prop_flow():
    item = {"on": True, "switches": ["switch.r1"], "respect_off": True, "prop": {"on": True, "period_min": 15.0, "band": 1.0}}
    cfg = _cfg({"climate.t": item})
    hass, calls, r = await _env(cfg)
    hass.states.async_set("switch.r1", "off")
    clock = {"t": 0.0}
    with patch.object(outputs, "_now", lambda: clock["t"]):
        _clim(hass, 20.5, 21.0)                                          # déficit 0,5: abierta algo más de la mitad del periodo
        await r.async_evaluate()
        share = r.last["climate.t"]["duty"]
        assert 0.55 < share < 0.65 and r.last["climate.t"]["target"] == "on" and calls == [("switch", "turn_on", "switch.r1")], (share, calls)
        assert "climate.t" in r._timers, "queda programado el próximo cambio"
        calls.clear()
        hass.states.async_set("switch.r1", "on")
        clock["t"] = share * 900.0 + 10.0                                 # pasada su parte del periodo: se cierra
        await r.async_evaluate()
        assert r.last["climate.t"]["target"] == "off" and calls == [("switch", "turn_off", "switch.r1")], calls
        calls.clear()
        hass.states.async_set("switch.r1", "off")
        clock["t"] = 900.0 + 5.0                                          # periodo nuevo: vuelve a abrir
        await r.async_evaluate()
        assert calls == [("switch", "turn_on", "switch.r1")], calls
        calls.clear()
        hass.states.async_set("switch.r1", "on")
        _clim(hass, 21.5, 21.0); await r.async_evaluate()                 # sobrepasada: cerrada y sin reloj pendiente
        assert r.last["climate.t"]["duty"] == 0.0 and calls == [("switch", "turn_off", "switch.r1")] and "climate.t" not in r._timers, (calls, r._timers)
        calls.clear()
        _clim(hass, 18.0, 21.0, "off"); await r.async_evaluate()          # termostato apagado: manda el apagado, no el ciclo
        assert "apagado" in r.last["climate.t"]["reason"] and "duty" not in r.last["climate.t"]
        cfg["outputs"]["items"]["climate.t"]["prop"]["on"] = False        # sin ciclo, la histéresis de siempre
        hass.states.async_set("switch.r1", "off"); _clim(hass, 20.0, 21.0); await r.async_evaluate()
        assert r.last["climate.t"]["target"] == "on" and "duty" not in r.last["climate.t"] and "climate.t" not in r._timers
    r.stop()


def test_the_proportional_cycle_against_a_real_home_assistant():
    asyncio.run(_prop_flow())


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
