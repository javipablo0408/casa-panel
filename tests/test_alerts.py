"""Avisos automáticos: la decisión pura (cuándo avisar) y las notificaciones contra un Home Assistant de pruebas."""
from __future__ import annotations

import asyncio
import inspect
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from homeassistant.core import HomeAssistant  # noqa: E402

from custom_components.casa_panel import alerts, profile  # noqa: E402

PANEL = profile.load("haier_r290")["panel"]
VIEW = {"id": "m1", "name": "Planta baja", "profile": "haier_r290", "prefix": "haier_r290", "panel": PANEL}
FAULT = "sensor.haier_r290_codigo_fallo_actual"
ON = "binary_sensor.haier_r290_estado_real_on_off"


def getter(states):
    return lambda eid: states.get(eid)


def test_defaults_and_normalisation():
    a = alerts.normalize(None)
    assert a["on"] is False and a["notify"] == [] and a["kinds"] == {"fault": True, "offline": True, "disagree": True, "active_stop": True} and a["offline_min"] == 15
    a = alerts.normalize({"on": True, "notify": ["notify.mobile_app_x", "light.mal", 5], "kinds": {"offline": False}, "repeat_hours": 3})
    assert a["notify"] == ["notify.mobile_app_x"] and a["kinds"]["offline"] is False and a["kinds"]["fault"] is True and a["repeat_hours"] == 3


def test_a_fault_code_is_only_a_problem_when_it_is_not_zero():
    cfg = {"alerts": {"on": True, "notify": ["notify.x"]}}
    assert FAULT in [alerts.full_id(i["e"], "haier_r290") for s in PANEL["sections"] for i in s["items"] if i.get("type", "metric") == "fault"]
    for ok in ("0", "0.0", "None", "ninguno", "unknown", "unavailable", ""):
        assert alerts.problems(cfg, [VIEW], getter({FAULT: (ok, "Fallo")}), None) == {}, ok
    got = alerts.problems(cfg, [VIEW], getter({FAULT: ("E4", "Fallo")}), None)
    assert list(got) == [f"fault:{FAULT}"] and got[f"fault:{FAULT}"][0] == "fault" and "E4" in got[f"fault:{FAULT}"][1] and "Planta baja" in got[f"fault:{FAULT}"][1]
    # sin esa entidad en la casa no hay nada que avisar
    assert alerts.problems(cfg, [VIEW], getter({}), None) == {}


def test_offline_watches_thermostats_machines_and_brain_roles_but_not_every_device():
    cfg = {"alerts": {}, "therms": [{"id": "t", "name": "Z1", "temp": "sensor.z1_t", "setpoint": "number.z1_sp"}], "groups": [{"id": "g", "members": ["climate.a", "climate.b"]}],
           "tsched": {"climate.c": {"on": True}, "therm:t": {"on": True}}}
    heat = {"mode": "shadow", "cmp": None, "roles": {"power": "switch.m", "outdoor_temp": "sensor.ext", "eco": "switch.eco"}}
    w = alerts.watched(cfg, [VIEW], heat["roles"])
    assert set(w) == {"sensor.z1_t", "number.z1_sp", "climate.a", "climate.b", "climate.c", ON, "switch.m", "sensor.ext"}, w
    states = {e: ("unavailable", e) for e in w} | {"light.salon": ("unavailable", "Luz salón"), "sensor.z1_t": ("21", "Sonda Z1")}
    got = alerts.problems(cfg, [VIEW], getter(states), heat)
    assert "offline:light.salon" not in got and "offline:sensor.z1_t" not in got and f"offline:{ON}" in got and "offline:switch.m" in got
    assert all(v[0] == "offline" and v[2] == 15 * 60 for v in got.values())
    # un tipo apagado no avisa
    cfg["alerts"] = {"kinds": {"offline": False}}
    assert alerts.problems(cfg, [VIEW], getter(states), heat) == {}


def test_a_brain_that_disagrees_is_a_problem_only_in_shadow_mode():
    cfg = {"alerts": {"disagree_min": 30}}
    bad = {"machine": False, "supply_delta": 0.2, "curve_delta": 0}
    for cmp, mode, expected in ((bad, "shadow", True), ({"machine": True, "supply_delta": 3.0, "curve_delta": 0}, "shadow", True), ({"machine": True, "supply_delta": 0.5, "curve_delta": 0}, "shadow", False),
                                ({"machine": True, "supply_delta": None, "curve_delta": None}, "shadow", False), (None, "shadow", False), (bad, "off", False)):
        got = alerts.problems(cfg, [], getter({}), {"mode": mode, "cmp": cmp, "roles": {}})
        assert (list(got) == ["disagree:brain"]) is expected, (cmp, mode)
        if expected:
            assert got["disagree:brain"][2] == 30 * 60


def test_an_automatic_stop_of_the_active_mode_warns_at_once():
    heat = {"mode": "shadow", "cmp": None, "roles": {}, "active_stop": "falló la escritura de la consigna de impulsión: la máquina no responde"}
    got = alerts.problems({}, [], getter({}), heat)
    assert list(got) == ["active_stop:brain"] and got["active_stop:brain"][0] == "active_stop" and got["active_stop:brain"][2] == 0
    assert "falló la escritura" in got["active_stop:brain"][1] and "última consigna" in got["active_stop:brain"][1]
    assert alerts.problems({}, [], getter({}), {**heat, "active_stop": None}) == {}, "una parada manual o un reinicio no avisan"
    assert alerts.problems({"alerts": {"kinds": {"active_stop": False}}}, [], getter({}), heat) == {}
    t = alerts.Tracker()
    raised, cleared = t.update(1000.0, got, 3600.0)
    assert len(raised) == 1 and not cleared, "avisa en el primer ciclo, sin esperar"
    raised, cleared = t.update(1060.0, {}, 3600.0)
    assert not raised and len(cleared) == 1, "al volver a armarlo se avisa de que está resuelto"


def test_the_tracker_waits_does_not_repeat_and_announces_the_fix_once():
    t = alerts.Tracker()
    act = {"k": ("offline", "Z1 sin conexión", 900)}
    assert t.update(0, act, 3600) == ([], [])                       # recién visto
    assert t.update(899, act, 3600) == ([], [])                     # aún no ha aguantado lo suficiente
    raised, cleared = t.update(900, act, 3600); assert raised == [("k", "offline", "Z1 sin conexión")] and cleared == []
    assert t.update(1800, act, 3600) == ([], [])                    # no se repite antes de tiempo
    assert t.update(900 + 3600, act, 3600)[0] == [("k", "offline", "Z1 sin conexión")]   # pasado el plazo, recuerda
    raised, cleared = t.update(5000, {}, 3600); assert raised == [] and cleared == [("k", "offline", "Z1 sin conexión")]
    assert t.update(5100, {}, 3600) == ([], [])                     # el aviso de resuelto sale una sola vez
    # un problema que se arregla antes de avisar no avisa ni de que se arregló
    t = alerts.Tracker(); t.update(0, act, 3600); assert t.update(100, {}, 3600) == ([], [])
    # y si vuelve, el reloj empieza de cero
    t.update(200, act, 3600); assert t.update(1000, act, 3600) == ([], []) and t.update(1100, act, 3600)[0]


async def _env(cfg, heat=None):
    hass = HomeAssistant(tempfile.mkdtemp())
    notes, others = [], []

    async def note(call): notes.append((call.service, dict(call.data)))
    async def other(call): others.append((call.domain, call.service))
    hass.services.async_register("notify", "mobile_app_javi", note)
    hass.services.async_register("notify", "roto", lambda call: (_ for _ in ()).throw(RuntimeError("sin red")))
    for d, s in (("light", "turn_off"), ("climate", "set_temperature"), ("number", "set_value"), ("switch", "turn_off"), ("select", "select_option")):
        hass.services.async_register(d, s, other)

    async def load(c): return [VIEW]
    runner = alerts.Runner(hass, lambda: cfg, lambda: heat, load)
    return hass, runner, notes, others


async def _flow():
    cfg = {"title": "Casa Javi", "alerts": {"on": True, "notify": ["notify.mobile_app_javi"], "repeat_hours": 1}}
    hass, r, notes, others = await _env(cfg, {"mode": "shadow", "cmp": None, "roles": {}})
    hass.states.async_set(FAULT, "0", {"friendly_name": "Código de fallo"})
    await r.async_evaluate(0); assert notes == []
    hass.states.async_set(FAULT, "E4")
    await r.async_evaluate(100); assert notes == []                 # recién aparecido
    await r.async_evaluate(100 + alerts.FAULT_HOLD)
    assert len(notes) == 1 and notes[0][1]["title"] == "Casa Javi: Fallo en la máquina" and "E4" in notes[0][1]["message"], notes
    await r.async_evaluate(1000); assert len(notes) == 1             # mantiene, pero aún no toca recordar
    await r.async_evaluate(100 + alerts.FAULT_HOLD + 3600); assert len(notes) == 2   # a la hora, lo recuerda
    hass.states.async_set(FAULT, "0")
    await r.async_evaluate(9000)
    assert len(notes) == 3 and notes[2][1]["title"] == "Casa Javi: resuelto", notes
    assert [x["kind"] for x in r.log][:1] == ["fault"] and all(x["sent"] == ["notify.mobile_app_javi"] for x in r.log)
    # un servicio roto o que no existe se anota pero no impide avisar a los demás
    cfg["alerts"]["notify"] = ["notify.roto", "notify.no_existe", "notify.mobile_app_javi"]
    hass.states.async_set(FAULT, "E9"); await r.async_evaluate(20000); await r.async_evaluate(20000 + alerts.FAULT_HOLD)
    last = r.log[0]; assert last["sent"] == ["notify.mobile_app_javi"] and len(last["errors"]) == 2, last
    # apagado: ni avisa ni guarda nada pendiente
    cfg["alerts"]["on"] = False; n = len(notes)
    await r.async_evaluate(99999); assert len(notes) == n and r.tracker.active() == []
    # solo toca el dominio notify
    assert others == [], others
    # prueba manual
    res = await r.send_test(["notify.mobile_app_javi"], "Casa Javi"); assert res["sent"] == ["notify.mobile_app_javi"] and "prueba" in notes[-1][1]["title"]


def test_notifications_are_sent_once_repeated_late_and_resolved():
    asyncio.run(_flow())


def test_the_module_only_ever_calls_the_notify_domain():
    src = (Path(__file__).resolve().parents[1] / "custom_components" / "casa_panel" / "alerts.py").read_text(encoding="utf-8")
    calls = re.findall(r"async_call\(([^,]+),", src)
    assert calls and all(c.strip() == '"notify"' for c in calls), calls
    assert not re.search(r"\.services\.(async_)?(call|register|remove)\b(?!.*notify)", src.replace("has_service", ""))


def test_config_schema_and_commands():
    import voluptuous as vol
    from custom_components.casa_panel import CONFIG_SCHEMA_WS, DOMAIN, ws_alerts_status, ws_alerts_test
    from custom_components.casa_panel.const import DEFAULT_CONFIG
    ok = CONFIG_SCHEMA_WS({**DEFAULT_CONFIG, "alerts": {"on": True, "notify": ["notify.mobile_app_javi"], "kinds": {"fault": False}, "offline_min": 20, "disagree_min": 45, "repeat_hours": 6}})
    assert ok["alerts"]["offline_min"] == 20
    for bad in ({"notify": ["light.salon"]}, {"notify": ["notify.a"] * 6}, {"offline_min": 0}, {"offline_min": True}, {"disagree_min": 4}, {"repeat_hours": 169}, {"kinds": {"otro": True}}, {"extra": 1}, {"on": "si"}):
        try:
            CONFIG_SCHEMA_WS({**DEFAULT_CONFIG, "alerts": bad})
        except vol.Invalid:
            continue
        raise AssertionError(f"avisos no válidos aceptados: {bad!r}")

    class Conn:
        def __init__(self): self.out = None
        def send_result(self, _id, r): self.out = ("ok", r)
        def send_error(self, _id, code, msg): self.out = ("error", code)

    async def run():
        cfg = {"title": "Casa", "alerts": {"on": True, "notify": ["notify.mobile_app_javi"]}}
        hass, r, notes, _ = await _env(cfg)
        hass.data = {DOMAIN: {"config": cfg, "alerts": r}}
        c = Conn(); inspect.unwrap(ws_alerts_status)(hass, c, {"id": 1})
        assert c.out[0] == "ok" and c.out[1]["services"][0] == "notify.mobile_app_javi" and "notify.send_message" not in c.out[1]["services"], c.out
        c = Conn(); await inspect.unwrap(ws_alerts_test)(hass, c, {"id": 2}); assert c.out[0] == "ok" and c.out[1]["sent"] == ["notify.mobile_app_javi"] and len(notes) == 1
        c = Conn(); await inspect.unwrap(ws_alerts_test)(hass, c, {"id": 3, "notify": ["notify.roto"]}); assert c.out[0] == "ok" and c.out[1]["sent"] == [] and c.out[1]["errors"]
        cfg["alerts"]["notify"] = []
        c = Conn(); await inspect.unwrap(ws_alerts_test)(hass, c, {"id": 4}); assert c.out == ("error", "no_target")
        c = Conn(); hass.data = {}; inspect.unwrap(ws_alerts_status)(hass, c, {"id": 5}); assert c.out == ("error", "not_ready")
    asyncio.run(run())


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, str(e)[:600])
    sys.exit(1 if fails else 0)
