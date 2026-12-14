"""Pruebas de los termostatos virtuales con un Home Assistant simulado.

Se ejecutan con `python tests/test_virtual.py` (hace falta `homeassistant` instalado) o con pytest.
"""
from __future__ import annotations

import asyncio
import types
from unittest.mock import patch

import homeassistant  # noqa: F401  (instala `probatio` como `voluptuous`, como hace HA antes de cargar cualquier integración)

from custom_components.casa_panel import virtual

_real_sleep = asyncio.sleep


async def _fast_sleep(_d):
    await _real_sleep(0)


class Entry:
    def __init__(self, domain, n):
        self.domain, self.entry_id = domain, f"{domain}-{n}"


class FakeFlows:
    """Imita el flujo de configuración de HA: cada integración crea una entrada con su dominio."""

    def __init__(self, hass, reject=None):
        self.hass, self.reject, self.calls, self.aborted, self.pending = hass, reject, [], [], {}

    async def async_init(self, domain, context=None):
        fid = f"f{len(self.pending) + len(self.calls)}"
        self.pending[fid] = {"domain": domain, "step": "user"}
        return {"type": "form", "flow_id": fid, "step_id": "user", "errors": None}

    async def async_configure(self, fid, data):
        f = self.pending[fid]
        self.calls.append((f["domain"], f["step"], dict(data)))
        if self.reject == f["domain"]:
            return {"type": "form", "flow_id": fid, "step_id": f["step"], "errors": {"base": "min_max_temp"}}
        if f["domain"] == "generic_thermostat" and f["step"] == "user":
            f["step"] = "presets"
            return {"type": "form", "flow_id": fid, "step_id": "presets", "errors": None}
        del self.pending[fid]
        entry = Entry(f["domain"], sum(1 for c in self.calls if c[0] == f["domain"] and c[1] == "user"))
        self.hass.config_entries.entries[entry.entry_id] = entry
        domain = "climate" if f["domain"] == "generic_thermostat" else "sensor"
        self.hass.registry.append(types.SimpleNamespace(entry_id=entry.entry_id, domain=domain, entity_id=f"{domain}.{f['domain']}_{len(self.hass.registry)}"))
        return {"type": "create_entry", "flow_id": fid, "result": entry}

    def async_abort(self, fid):
        self.aborted.append(fid)
        self.pending.pop(fid, None)


def make_hass(reject=None, states=None):
    h = types.SimpleNamespace(data={}, registry=[], removed=[], saved={}, service_calls=[], service_fail=False)
    h.config_entries = types.SimpleNamespace(entries={}, flow=FakeFlows(h, reject))
    h.config_entries.async_get_entry = lambda eid: h.config_entries.entries.get(eid)

    async def call(domain, service, data, blocking=False):
        if h.service_fail:
            raise RuntimeError("fallo simulado del servicio")
        h.service_calls.append((domain, service, dict(data)))

    h.services = types.SimpleNamespace(async_call=call)

    async def remove(eid):
        h.removed.append(eid)
        h.config_entries.entries.pop(eid, None)

    h.config_entries.async_remove = remove
    st = states if states is not None else {
        "switch.caldera": {}, "sensor.sonda_a": {"device_class": "temperature"}, "sensor.sonda_b": {"device_class": "temperature"},
        "sensor.humedad": {"device_class": "humidity"}, "fan.ventilador": {},
    }
    h.states = types.SimpleNamespace(get=lambda eid: types.SimpleNamespace(state="off", attributes=st[eid]) if eid in st else None)
    return h


class FakeStore:
    def __init__(self, hass, *_a, **_k):
        self.hass = hass

    async def async_load(self):
        return self.hass.saved.get("data")

    async def async_save(self, data):
        self.hass.saved["data"] = data


def run(hass, coro_fn, *args):
    reg = types.SimpleNamespace()
    patches = [
        patch.object(virtual, "Store", FakeStore),
        patch.object(virtual.er, "async_get", lambda h: reg),
        patch.object(virtual.er, "async_entries_for_config_entry", lambda r, eid: [e for e in hass.registry if e.entry_id == eid]),
        patch("asyncio.sleep", _fast_sleep),
    ]
    for p in patches:
        p.start()
    try:
        return asyncio.run(coro_fn(hass, *args))
    finally:
        for p in reversed(patches):
            p.stop()


SPEC = {"name": "Radiador salón", "heater": "switch.caldera", "sensors": ["sensor.sonda_a"], "ac_mode": False}


def test_one_probe_creates_only_the_thermostat():
    hass = make_hass()
    item = run(hass, virtual.async_create, SPEC)
    domains = [c[0] for c in hass.config_entries.flow.calls]
    assert "min_max" not in domains and domains.count("generic_thermostat") == 2  # user + presets
    conf = next(c[2] for c in hass.config_entries.flow.calls if c[1] == "user")
    assert conf["target_sensor"] == "sensor.sonda_a" and conf["heater"] == "switch.caldera"
    assert conf["cold_tolerance"] == 0.3 and conf["hot_tolerance"] == 0.3 and conf["ac_mode"] is False
    # sin indicar tipo se aplica «radiador»: ciclo mínimo de 3 min, rango 7-30°, paso de 0,5° (no el 0,1° de HA)
    assert conf["min_cycle_duration"] == {"hours": 0, "minutes": 3, "seconds": 0}
    assert (conf["min_temp"], conf["max_temp"], conf["target_temp_step"]) == (7.0, 30.0, "0.5")
    assert item["climate"].startswith("climate.") and item["helper_entry_id"] is None and item["kind"] == "radiator"
    # consigna inicial fijada con el termostato apagado (HA lo crea en el mínimo)
    assert hass.service_calls == [("climate", "set_temperature", {"entity_id": item["climate"], "temperature": 21.0})]
    assert hass.saved["data"]["items"][0]["id"] == item["id"]


def test_several_probes_create_a_mean_helper_used_as_probe():
    hass = make_hass()
    spec = {**SPEC, "sensors": ["sensor.sonda_a", "sensor.sonda_b"], "min_cycle_s": 330, "cold_tolerance": 0.5}
    item = run(hass, virtual.async_create, spec)
    helper = next(c[2] for c in hass.config_entries.flow.calls if c[0] == "min_max")
    assert helper["entity_ids"] == ["sensor.sonda_a", "sensor.sonda_b"] and helper["type"] == "mean"
    thermo = next(c[2] for c in hass.config_entries.flow.calls if c[0] == "generic_thermostat" and c[1] == "user")
    assert thermo["target_sensor"].startswith("sensor.min_max_")  # la media, no una sonda suelta
    assert thermo["min_cycle_duration"] == {"hours": 0, "minutes": 5, "seconds": 30} and thermo["cold_tolerance"] == 0.5
    assert item["helper_entry_id"] == "min_max-1"


def test_rejected_by_ha_cleans_up_the_helper():
    hass = make_hass(reject="generic_thermostat")
    try:
        run(hass, virtual.async_create, {**SPEC, "sensors": ["sensor.sonda_a", "sensor.sonda_b"]})
        raise AssertionError("debía fallar")
    except virtual.VirtualError as e:
        assert "no ha aceptado" in str(e) and "min_max_temp" in str(e)
    assert hass.removed == ["min_max-1"]          # no queda el auxiliar de media huérfano
    assert hass.saved == {}                        # y no se guarda nada
    assert hass.config_entries.flow.aborted        # el flujo pendiente se cierra


def test_validation_errors():
    for spec, text in (
        ({**SPEC, "sensors": ["sensor.no_existe"]}, "No existe"),
        ({**SPEC, "sensors": ["sensor.humedad"]}, "no es una sonda de temperatura"),
        ({**SPEC, "sensors": ["sensor.sonda_a", "sensor.sonda_a"]}, "repetidas"),
        ({**SPEC, "heater": "switch.no_existe"}, "No existe"),
    ):
        hass = make_hass()
        try:
            run(hass, virtual.async_create, spec)
            raise AssertionError("debía fallar: " + text)
        except virtual.VirtualError as e:
            assert text in str(e), (text, str(e))
        assert hass.config_entries.flow.calls == [] and hass.saved == {}


def test_duplicate_name_is_refused_case_insensitive():
    hass = make_hass()
    run(hass, virtual.async_create, SPEC)
    try:
        run(hass, virtual.async_create, {**SPEC, "name": "  RADIADOR SALÓN".replace("Ó", "ó")})
        raise AssertionError("debía fallar")
    except virtual.VirtualError as e:
        assert "Ya existe" in str(e)


def test_delete_removes_only_what_it_created():
    hass = make_hass()
    item = run(hass, virtual.async_create, {**SPEC, "sensors": ["sensor.sonda_a", "sensor.sonda_b"]})
    # una entrada ajena con el mismo id que el auxiliar NO se toca si el dominio no coincide
    hass.config_entries.entries[item["helper_entry_id"]].domain = "otra_cosa"
    assert run(hass, virtual.async_delete, item["id"]) is True
    assert hass.removed == [item["entry_id"]]
    assert hass.saved["data"]["items"] == []


def test_delete_both_pieces_and_unknown_id():
    hass = make_hass()
    item = run(hass, virtual.async_create, {**SPEC, "sensors": ["sensor.sonda_a", "sensor.sonda_b"]})
    assert run(hass, virtual.async_delete, item["id"]) is True
    assert sorted(hass.removed) == sorted([item["entry_id"], item["helper_entry_id"]])
    assert run(hass, virtual.async_delete, "deadbeef") is False


def test_list_reports_live_state():
    hass = make_hass()
    item = run(hass, virtual.async_create, SPEC)
    hass.states = types.SimpleNamespace(get=lambda eid: types.SimpleNamespace(state="heat", attributes={}) if eid == item["climate"] else None)
    rows = run(hass, virtual.async_list)
    assert rows[0]["state"] == "heat" and rows[0]["name"] == "Radiador salón"


def _conf(hass):
    return next(c[2] for c in hass.config_entries.flow.calls if c[0] == "generic_thermostat" and c[1] == "user")


def test_kinds_apply_their_own_defaults():
    expected = {
        # tipo: (ac_mode, tolerancia, ciclo_s, min, max, consigna_inicial)
        "radiator": (False, 0.3, 180, 7.0, 30.0, 21.0),
        "floor": (False, 0.5, 600, 10.0, 30.0, 21.0),       # inercia alta: ciclo de 10 min
        "fancoil": (False, 0.5, 180, 16.0, 30.0, 22.0),
        "ac": (True, 0.5, 300, 16.0, 30.0, 24.0),            # frío por defecto y 5 min de protección del compresor
    }
    assert set(expected) == set(virtual.KINDS)
    for kind, (ac, tol, cycle, t_min, t_max, target) in expected.items():
        hass = make_hass()
        spec = {k: v for k, v in SPEC.items() if k != "ac_mode"}      # sin modo explícito manda el del tipo
        item = run(hass, virtual.async_create, {**spec, "kind": kind})
        c = _conf(hass)
        assert c["ac_mode"] is ac, kind
        assert c["cold_tolerance"] == tol and c["hot_tolerance"] == tol, kind
        assert c["min_cycle_duration"] == {"hours": 0, "minutes": cycle // 60, "seconds": 0}, kind
        assert (c["min_temp"], c["max_temp"]) == (t_min, t_max), kind
        assert hass.service_calls[0][2]["temperature"] == target, kind
        assert item["kind"] == kind and item["ac_mode"] is ac and item["target"] == target


def test_explicit_values_override_the_kind_and_mode_changes_the_target():
    hass = make_hass()
    run(hass, virtual.async_create, {**SPEC, "kind": "floor", "cold_tolerance": 0.8, "min_cycle_s": 0, "target": 19.5, "min_temp": 12, "max_temp": 28, "step": "1"})
    c = _conf(hass)
    assert c["cold_tolerance"] == 0.8 and c["hot_tolerance"] == 0.5       # solo lo indicado se pisa
    assert "min_cycle_duration" not in c                                  # 0 = sin ciclo mínimo, aunque el tipo tenga uno
    assert (c["min_temp"], c["max_temp"], c["target_temp_step"]) == (12.0, 28.0, "1")
    assert hass.service_calls[0][2]["temperature"] == 19.5
    # un fancoil en modo frío arranca en la consigna de frío
    hass = make_hass()
    run(hass, virtual.async_create, {**SPEC, "kind": "fancoil", "ac_mode": True})
    assert _conf(hass)["ac_mode"] is True and hass.service_calls[0][2]["temperature"] == 24.0
    # y un aire acondicionado en modo calefacción, en la de calefacción
    hass = make_hass()
    run(hass, virtual.async_create, {**SPEC, "kind": "ac", "ac_mode": False})
    assert _conf(hass)["ac_mode"] is False and hass.service_calls[0][2]["temperature"] == 21.0


def test_invalid_ranges_are_refused_before_touching_ha():
    for extra, text in (
        ({"min_temp": 25, "max_temp": 20}, "mínima debe ser menor"),
        ({"min_temp": 20, "max_temp": 20}, "mínima debe ser menor"),
        ({"target": 40}, "consigna inicial"),
        ({"target": 5}, "consigna inicial"),
        ({"kind": "chimenea"}, "Tipo de instalación"),
        ({"step": "0.25"}, "Paso"),
    ):
        hass = make_hass()
        try:
            run(hass, virtual.async_create, {**SPEC, **extra})
            raise AssertionError("debía fallar: " + text)
        except virtual.VirtualError as e:
            assert text in str(e), (text, str(e))
        assert hass.config_entries.flow.calls == [] and hass.saved == {}, extra


def test_failing_to_set_the_initial_target_does_not_undo_the_thermostat():
    hass = make_hass()
    hass.service_fail = True
    item = run(hass, virtual.async_create, SPEC)       # el termostato ya existe: es un detalle de comodidad
    assert item["climate"].startswith("climate.") and hass.saved["data"]["items"][0]["id"] == item["id"]
    assert hass.removed == []


def test_panel_config_gets_name_and_room_and_cleans_up():
    """El termostato se muestra con el nombre y la estancia elegidos, y al borrarlo no quedan restos."""
    import custom_components.casa_panel as cp

    saved = []

    class St:
        async def async_save(self, cfg):
            saved.append(cfg)

    hass = types.SimpleNamespace(data={cp.DOMAIN: {"store": St(), "config": {"names": {"otro": "Otro"}, "rooms": {"otro": "salon"}, "title": "Casa"}}})
    cfg = asyncio.run(cp._vt_config(hass, "climate.luz_techo_javier", name="javier", room="cocina"))
    assert cfg["names"] == {"otro": "Otro", "climate.luz_techo_javier": "javier"}
    assert cfg["rooms"] == {"otro": "salon", "climate.luz_techo_javier": "cocina"} and cfg["title"] == "Casa"
    assert saved[-1] == cfg and hass.data[cp.DOMAIN]["config"] == cfg
    # sin estancia no se inventa una
    cfg = asyncio.run(cp._vt_config(hass, "climate.x", name="x"))
    assert "climate.x" not in cfg["rooms"] and cfg["names"]["climate.x"] == "x"
    # al borrar se retira solo lo suyo
    cfg = asyncio.run(cp._vt_config(hass, "climate.luz_techo_javier"))
    assert "climate.luz_techo_javier" not in cfg["names"] and "climate.luz_techo_javier" not in cfg["rooms"]
    assert cfg["names"]["otro"] == "Otro" and cfg["rooms"]["otro"] == "salon"
    # lo guardado sigue siendo válido para set_config (nombres y estancias dentro de los límites)
    cp.CONFIG_SCHEMA_WS({"names": cfg["names"], "rooms": cfg["rooms"]})
    # sin Casa Panel cargado no falla
    assert asyncio.run(cp._vt_config(types.SimpleNamespace(data={}), "climate.x", name="x")) is None


def test_every_websocket_command_accepts_a_realistic_message():
    """Cada comando del panel debe aceptar un mensaje como el que manda el navegador.

    Home Assistant añade a todo mensaje un `id` numérico propio: un campo del comando llamado `id`
    lo pisaría y el comando fallaría ("expected a string at 'id'. Got 52").
    """
    import custom_components.casa_panel as cp

    samples = {
        "get_config": {},
        "set_config": {"config": {"title": "Casa"}},
        "upload_bg": {"room": "salon", "data": "AAAA"},
        "delete_bg": {"room": "salon"},
        "services_status": {},
        "services_install": {"services": ["mosquitto"], "zigbee_port": "/dev/serial/by-id/usb-x"},
        "vt_list": {},
        "vt_create": {"name": "javier", "kind": "floor", "heater": "switch.a", "sensors": ["sensor.b"], "room": "cocina", "min_cycle_s": 600, "target": 21, "min_temp": 10, "max_temp": 30, "step": "0.5", "ac_mode": False, "cold_tolerance": 0.5, "hot_tolerance": 0.5},
        "vt_delete": {"vt_id": "a139fe0f"},
    }
    seen = set()
    for name in dir(cp):
        if not name.startswith("ws_"):
            continue
        schema = getattr(getattr(cp, name), "_ws_schema", None)
        short = name[3:]
        if schema is False:  # comando sin parámetros: HA no valida nada
            assert samples[short] == {}, f"{name} debería tener esquema"
            seen.add(short)
            continue
        assert short in samples, f"comando sin muestra de prueba: {short}"
        schema({"id": 52, "type": f"casa_panel/{short}", **samples[short]})  # id numérico, como en el navegador
        seen.add(short)
    assert seen == set(samples), set(samples) ^ seen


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
