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
    r._now = lambda: at(22, 1)                    # el reloj de la prueba, no el de la máquina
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
    from custom_components.casa_panel import ws_tsched_mode, ws_tsched_set  # noqa: PLC0415
    from custom_components.casa_panel.const import DEFAULT_CONFIG, DOMAIN  # noqa: PLC0415
    cfg = {**DEFAULT_CONFIG, "groups": [{"id": "g1", "name": "G", "members": ["climate.a"]}]}
    hass, calls, r = await _env(cfg)
    st = _Store()
    hass.data[DOMAIN] = {"store": st, "config": cfg, "tsched": r}
    call_set, call_mode = ws_tsched_set.__wrapped__, ws_tsched_mode.__wrapped__

    async def go(fn, **msg):
        c = _Conn(); await fn(hass, c, {"id": 1, **msg}); return c

    c = await go(call_set, key="climate.nope", entry={"on": False})
    assert c.err and c.err[0] == "unknown_thermostat", c.err
    c = await go(call_set, key="climate.a", entry={"on": True, "comfort": 21, "plan": PLAN})
    assert c.err and c.err[0] == "invalid_config", c.err          # activar sin la consigna de ahorro
    assert "tsched" not in (st.saved or {}) or "climate.a" not in st.saved["tsched"]
    c = await go(call_mode, key="climate.a", mode="comfort")
    assert c.err and "Configura primero" in c.err[1], c.err        # sin consignas no hay modos
    c = await go(call_set, key="climate.a", entry={"on": False, "comfort": 22, "eco": 16, "plan": PLAN})
    assert c.res["entry"]["comfort"] == 22.0 and st.saved["tsched"]["climate.a"]["eco"] == 16.0
    c = await go(call_mode, key="climate.a", mode="comfort")       # Confort: escribe ya y deja el horario en pausa
    assert c.res["entry"]["on"] is False and calls[-1][2]["temperature"] == 22.0, calls
    c = await go(call_mode, key="climate.a", mode="eco")
    assert calls[-1][2]["temperature"] == 16.0
    calls.clear()
    c = await go(call_mode, key="climate.a", mode="auto")          # Auto: retoma el horario y lo aplica al momento
    assert c.res["entry"]["on"] is True and st.saved["tsched"]["climate.a"]["on"] is True
    await asyncio.sleep(0)
    await r.async_evaluate(at(8))
    assert any(x[2]["entity_id"] == "climate.a" for x in calls), calls
    c = await go(call_set, key="group:g1", entry={"on": False})    # los grupos también se pueden programar
    assert c.res is not None, c.err
    c = await go(call_set, key="climate.a", entry={"on": False, "comfort": 22, "eco": 16, "plan": []})
    c = await go(call_mode, key="climate.a", mode="auto")
    assert c.err and "al menos una franja" in c.err[1], c.err


async def _setconfig_flow():
    from custom_components.casa_panel import ws_set_config  # noqa: PLC0415
    from custom_components.casa_panel.const import DEFAULT_CONFIG, DOMAIN  # noqa: PLC0415
    cfg = {**DEFAULT_CONFIG, "tsched": {"climate.a": {**ENTRY, "plan": PLAN}}}
    hass, _calls, r = await _env(cfg)
    st = _Store(); hass.data[DOMAIN] = {"store": st, "config": cfg, "tsched": r}
    import inspect  # noqa: PLC0415
    fn = inspect.unwrap(ws_set_config)
    c = _Conn()
    # el borrador del Instalador trae una copia vieja (o vacía) de los horarios: no debe pisar los guardados
    await fn(hass, c, {"id": 1, "config": {"hidden": ["light.x"], "tsched": {}}})
    assert c.err is None, c.err
    assert hass.data[DOMAIN]["config"]["tsched"]["climate.a"]["comfort"] == 21.0
    assert hass.data[DOMAIN]["config"]["hidden"] == ["light.x"] and st.saved["tsched"]["climate.a"]["on"] is True


def test_set_config_conserva_horarios():
    asyncio.run(_setconfig_flow())


def test_ws():
    asyncio.run(_ws_flow())


def test_machine_panel_command_serves_the_layout_and_hides_the_catalogue_from_non_admins():
    import asyncio, inspect
    from custom_components.casa_panel import ws_machine_panel, DOMAIN
    fn = inspect.unwrap(ws_machine_panel)

    class Conn:
        def __init__(self, admin): self.user = type("U", (), {"is_admin": admin})(); self.out = None
        def send_result(self, _id, r): self.out = ("ok", r)
        def send_error(self, _id, code, msg): self.out = ("error", code)

    class Hass:
        def __init__(self, cfg): self.data = {DOMAIN: {"config": cfg}} if cfg is not None else {}
        async def async_add_executor_job(self, f, *a): return f(*a)

    async def run(cfg, admin):
        c = Conn(admin); await fn(Hass(cfg), c, {"id": 1}); return c.out

    # sin equipo elegido: sin diseño
    kind, r = asyncio.run(run({"machine": {}}, True)); assert kind == "ok" and r["panel"] is None and r["available"][0]["id"] == "haier_r290"
    # con equipo: diseño y prefijo; el catálogo solo lo ve el instalador
    cfg = {"machine": {"profile": "haier_r290", "prefix": "mi_haier"}}
    kind, r = asyncio.run(run(cfg, False)); assert kind == "ok" and r["panel"]["nav"] == "Aerotermia" and r["prefix"] == "mi_haier" and r["available"] == []
    # prefijo vacío: el del perfil
    kind, r = asyncio.run(run({"machine": {"profile": "haier_r290"}}, False)); assert r["prefix"] == "haier_r290"
    # un equipo que no existe no rompe el panel
    kind, r = asyncio.run(run({"machine": {"profile": "no_existe"}}, False)); assert kind == "ok" and r["panel"] is None
    # integración no cargada
    kind, r = asyncio.run(run(None, True)); assert kind == "error" and r == "not_ready"


def test_a_custom_machine_view_is_validated_by_the_schema_and_served_without_a_prefix_when_it_has_none():
    import asyncio, inspect
    from custom_components.casa_panel import ws_machine_panel, CONFIG_SCHEMA_WS, DOMAIN
    from custom_components.casa_panel.const import DEFAULT_CONFIG
    panel = {"nav": "Mi bomba", "title": "Mi bomba", "prefix": "", "header": {}, "metrics": [],
             "sections": [{"title": "T", "cols": 2, "items": [{"type": "metric", "e": "sensor.mi_bomba_temp", "label": "Temp"}]}]}
    ok = CONFIG_SCHEMA_WS({**DEFAULT_CONFIG, "machine": {"profile": "", "panel": panel}})
    assert ok["machine"]["panel"]["nav"] == "Mi bomba"
    for mutate in (lambda p: p.update(prefix="Mal Prefijo"), lambda p: p["sections"][0]["items"][0].update(e="light.sala"), lambda p: p.update(sections=[])):
        import copy
        bad = copy.deepcopy(panel); mutate(bad)
        try:
            CONFIG_SCHEMA_WS({**DEFAULT_CONFIG, "machine": {"panel": bad}})
        except Exception as err:  # noqa: BLE001
            assert "Vista de máquina" in str(err), str(err)
        else:
            raise AssertionError("una vista inválida debe rechazarse al guardar")
    fn = inspect.unwrap(ws_machine_panel)

    class Conn:
        user = type("U", (), {"is_admin": False})()
        out = None
        def send_result(self, _id, r): self.out = r
        def send_error(self, *a): raise AssertionError(a)

    class Hass:
        def __init__(self, machine): self.data = {DOMAIN: {"config": {"machine": machine}}}
        async def async_add_executor_job(self, f, *a): return f(*a)

    async def run(machine):
        c = Conn(); await fn(Hass(machine), c, {"id": 1}); return c.out
    r = asyncio.run(run({"panel": panel, "prefix": "ignorado"}))                # ids completos: el prefijo de la casa no se aplica
    assert r["panel"]["nav"] == "Mi bomba" and r["prefix"] == ""
    pre = {**panel, "prefix": "mi_bomba"}
    assert asyncio.run(run({"panel": pre}))["prefix"] == "mi_bomba"
    assert asyncio.run(run({"panel": pre, "prefix": "otra_casa"}))["prefix"] == "otra_casa"   # con prefijo, la casa puede poner el suyo
    assert asyncio.run(run({"profile": "haier_r290", "panel": pre}))["panel"]["nav"] == "Mi bomba"   # la vista propia manda sobre el perfil


def _conn(admin=True):
    class Conn:
        def __init__(self): self.user = type("U", (), {"is_admin": admin})(); self.out = None
        def send_result(self, _id, r): self.out = ("ok", r)
        def send_error(self, _id, code, msg): self.out = ("error", code)
    return Conn()


def test_a_house_can_have_several_machine_views_and_old_ones_still_load():
    import asyncio, inspect
    from custom_components.casa_panel import ws_machine_panel, CONFIG_SCHEMA_WS, DOMAIN
    from custom_components.casa_panel.const import DEFAULT_CONFIG
    fn = inspect.unwrap(ws_machine_panel)

    class Hass:
        def __init__(self, cfg): self.data = {DOMAIN: {"config": cfg}}
        async def async_add_executor_job(self, f, *a): return f(*a)

    async def run(cfg, admin=False):
        c = _conn(admin); await fn(Hass(cfg), c, {"id": 1}); return c.out

    two = {"machines": [{"id": "m1", "profile": "haier_r290", "prefix": "haier_planta_0"}, {"id": "m2", "profile": "haier_r290", "prefix": "haier_planta_1", "name": "Planta 1"}]}
    kind, r = asyncio.run(run(two))
    assert kind == "ok" and [v["id"] for v in r["views"]] == ["m1", "m2"]
    assert [v["prefix"] for v in r["views"]] == ["haier_planta_0", "haier_planta_1"] and r["views"][1]["name"] == "Planta 1" and r["views"][0]["name"] == "Aerotermia"
    assert r["panel"]["nav"] == "Aerotermia" and r["prefix"] == "haier_planta_0"   # campos de la primera, para quien lea la forma antigua
    # una casa guardada con una sola vista (formato antiguo) sigue sirviendo su vista
    kind, r = asyncio.run(run({"machine": {"profile": "haier_r290", "prefix": "mi_haier"}}))
    assert [v["id"] for v in r["views"]] == ["main"] and r["views"][0]["prefix"] == "mi_haier"
    # una vista rota no tumba a las demás
    kind, r = asyncio.run(run({"machines": [{"id": "a", "profile": "no_existe"}, {"id": "b", "profile": "haier_r290"}]}))
    assert [v["id"] for v in r["views"]] == ["b"]
    # el esquema: ids únicos, como mucho 6, y cada vista validada como las de un perfil
    ok = CONFIG_SCHEMA_WS({**DEFAULT_CONFIG, **two}); assert len(ok["machines"]) == 2
    import voluptuous as vol
    for bad in ([{"id": "a"}, {"id": "a"}], [{"id": f"m{i}"} for i in range(7)], [{"id": "Mal Id"}], [{"id": "a", "panel": {"nav": "x"}}]):
        try:
            CONFIG_SCHEMA_WS({**DEFAULT_CONFIG, "machines": bad})
        except vol.Invalid:
            continue
        raise AssertionError(f"vistas no válidas aceptadas: {bad!r}")


def test_machine_detect_finds_known_machines_and_proposes_the_brain_roles():
    import asyncio, inspect
    from custom_components.casa_panel import ws_machine_detect, DOMAIN
    from custom_components.casa_panel import profile as prof
    fn = inspect.unwrap(ws_machine_detect)
    ids = [e.replace("haier_r290_", "bomba_casa_") for spec in prof.load("haier_r290")["roles"].values() for e in [spec.get("example")] if e]
    ids += [f"{i.split('.')[0]}.bomba_casa_{i.split('.', 1)[1]}" for i in prof.panel_items(prof.load("haier_r290")["panel"])[:20]] + ["light.salon"]

    class States:
        def async_entity_ids(self): return list(ids)

    class Hass:
        def __init__(self, cfg): self.data = {DOMAIN: {"config": cfg}} if cfg is not None else {}; self.states = States()
        async def async_add_executor_job(self, f, *a): return f(*a)

    async def run(cfg, msg, admin=True):
        c = _conn(admin); await fn(Hass(cfg), c, {"id": 1, **msg}); return c.out

    kind, r = asyncio.run(run({}, {"profile": "haier_r290"}))
    assert kind == "ok" and r["machines"][0]["profile"] == "haier_r290" and r["machines"][0]["prefix"] == "bomba_casa" and r["machines"][0]["found"] >= 3
    assert r["roles"][0]["prefix"] == "bomba_casa" and r["roles"][0]["roles"]["power"] == "switch.bomba_casa_on_off_control"
    # lo que ya está añadido no se vuelve a proponer
    kind, r = asyncio.run(run({"machines": [{"id": "m1", "profile": "haier_r290", "prefix": "bomba_casa"}]}, {}))
    assert r["machines"] == [] and r["roles"] == []
    # sin pedir el cerebro no se calculan los roles; un perfil que no existe no rompe nada
    kind, r = asyncio.run(run({}, {"profile": "no_existe"})); assert kind == "ok" and r["roles"] == []
    assert asyncio.run(run(None, {}))[0] == "error"


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, str(e)[:600])
    sys.exit(1 if fails else 0)
