"""Pruebas de los termostatos virtuales con un Home Assistant simulado.

Se ejecutan con `python tests/test_virtual.py` (hace falta `homeassistant` instalado) o con pytest.
"""
from __future__ import annotations

import asyncio
import types
from unittest.mock import patch

import homeassistant  # noqa: F401  (instala `probatio` como `voluptuous`, como hace HA antes de cargar cualquier integración)
from homeassistant.components.climate import HVACAction, HVACMode

from custom_components.casa_panel import climate, virtual

_real_sleep = asyncio.sleep


async def _fast_sleep(_d):
    await _real_sleep(0)


# ----------------------------------------------------------------------------- utilidades
class FakeRegistry:
    def __init__(self):
        self.ids, self.removed = {}, []

    def async_get_entity_id(self, domain, platform, uid):
        return self.ids.get((domain, platform, uid))

    def async_remove(self, eid):
        self.removed.append(eid)
        self.ids = {k: v for k, v in self.ids.items() if v != eid}


class FakeStore:
    def __init__(self, hass, *_a, **_k):
        self.hass = hass

    async def async_load(self):
        return self.hass.saved.get("data")

    async def async_save(self, data):
        self.hass.saved["data"] = data


def make_hass(temps=("20.0",), extra=None):
    """Home Assistant mínimo: estados editables y servicios que de verdad encienden y apagan."""
    h = types.SimpleNamespace(data={}, saved={}, service_calls=[], added=[], reg=FakeRegistry())
    h.config = types.SimpleNamespace(units=types.SimpleNamespace(temperature_unit="°C"))
    st = {
        "switch.caldera": ("off", {}), "switch.frio": ("off", {}), "switch.valvula": ("off", {}), "fan.ventilador": ("off", {}),
        "sensor.humedad": ("50", {"device_class": "humidity"}),
    }
    for i, t in enumerate(temps):
        st[f"sensor.sonda_{'ab'[i]}"] = (t, {"device_class": "temperature"})
    st.update(extra or {})
    h.st = st
    h.states = types.SimpleNamespace(get=lambda eid: types.SimpleNamespace(state=h.st[eid][0], attributes=h.st[eid][1]) if eid in h.st else None)

    async def call(domain, service, data, blocking=False):
        h.service_calls.append((domain, service, data["entity_id"]))
        if service in ("turn_on", "turn_off") and data["entity_id"] in h.st:
            h.st[data["entity_id"]] = ("on" if service == "turn_on" else "off", h.st[data["entity_id"]][1])

    h.services = types.SimpleNamespace(async_call=call)

    def add(entities):
        for e in entities:
            e.hass = h
            e.entity_id = f"climate.{e.name.lower().replace(' ', '_')}"
            e.async_write_ha_state = lambda: None
            h.added.append(e)
            h.reg.ids[("climate", virtual.DOMAIN, e.unique_id)] = e.entity_id

    h.data[f"{virtual.DOMAIN}_vt_add_entities"] = add
    return h


def run(hass, coro_fn, *args):
    patches = [
        patch.object(virtual, "Store", FakeStore),
        patch.object(virtual.er, "async_get", lambda h: hass.reg),
        patch("asyncio.sleep", _fast_sleep),
    ]
    for p in patches:
        p.start()
    try:
        return asyncio.run(coro_fn(hass, *args))
    finally:
        for p in reversed(patches):
            p.stop()


def thermostat(hass, **kw):
    """Crea la entidad con un reloj controlable; devuelve (entidad, reloj)."""
    clock = [1000.0]
    item = {"id": "abcd1234", "name": "Prueba", "sensors": ["sensor.sonda_a"], "heater": "switch.caldera", "cold_tolerance": 0.5, "hot_tolerance": 0.5, "min_cycle_s": 0, **kw}
    ent = climate.VirtualThermostat(hass, item)
    ent.hass, ent.entity_id, ent.async_write_ha_state = hass, "climate.prueba", lambda: None
    ent._last_change = None  # sin «recién arrancado»; los tests de ciclo lo fijan a propósito
    return ent, clock


def drive(ent, clock, coro):
    async def go():
        with patch.object(climate, "time", types.SimpleNamespace(monotonic=lambda: clock[0])):
            return await coro

    return asyncio.run(go())


def mode(ent, clock, m):
    return drive(ent, clock, ent.async_set_hvac_mode(m))


def control(ent, clock):
    return drive(ent, clock, ent._async_control())


# ----------------------------------------------------------------------------- tipos de instalación
def test_every_kind_has_exactly_its_modes():
    assert virtual.KINDS["radiator"]["modes"] == ["heat"]
    assert virtual.KINDS["floor"]["modes"] == ["heat", "cool"]
    assert virtual.KINDS["fancoil"]["modes"] == ["heat", "cool", "fan_only"]
    assert virtual.KINDS["ac"]["modes"] == ["heat", "cool"]


def test_resolve_applies_kind_defaults():
    r = virtual._resolve({"kind": "floor", "heater": "switch.caldera", "cooler": "switch.frio"})
    assert r["modes"] == ["heat", "cool"] and r["cold_tolerance"] == 0.5 and r["min_cycle_s"] == 600 and r["min_temp"] == 10 and r["target_heat"] == 21.0 and r["target_cool"] == 24.0
    r = virtual._resolve({"kind": "radiator", "heater": "switch.caldera"})
    assert r["modes"] == ["heat"] and r["cold_tolerance"] == 0.3 and r["min_cycle_s"] == 180
    r = virtual._resolve({"kind": "fancoil", "heater": "switch.valvula", "fan": "fan.ventilador", "modes": ["heat", "fan_only"]})
    assert r["modes"] == ["heat", "fan_only"] and r["fan"] == "fan.ventilador"


def test_a_kind_cannot_have_modes_it_does_not_offer():
    for kind, bad in (("radiator", "cool"), ("radiator", "fan_only"), ("floor", "fan_only"), ("ac", "fan_only")):
        try:
            virtual._resolve({"kind": kind, "modes": ["heat", bad], "heater": "switch.caldera", "cooler": "switch.frio", "fan": "fan.ventilador"})
            raise AssertionError(f"{kind} aceptó {bad}")
        except virtual.VirtualError as e:
            assert "no admite" in str(e), e


def test_outputs_must_match_the_modes():
    cases = [
        ({"kind": "radiator"}, "salida de calefacción"),
        ({"kind": "fancoil", "modes": ["fan_only"]}, "salida del ventilador"),
        ({"kind": "fancoil", "modes": ["heat"], "heater": "switch.caldera", "fan": "fan.ventilador"}, "pero no el modo ventilador"),
        ({"kind": "radiator", "heater": "switch.caldera", "cooler": "switch.frio"}, "pero no el modo refrigeración"),
        ({"kind": "fancoil", "heater": "switch.valvula", "fan": "switch.valvula"}, "distinta"),
        ({"kind": "floor", "modes": ["cool"]}, "refrigeración"),
    ]
    for spec, msg in cases:
        try:
            virtual._resolve(spec)
            raise AssertionError(f"debía fallar: {spec}")
        except virtual.VirtualError as e:
            assert msg in str(e), (spec, str(e))
    # una sola salida sirve para calor y frío (aire con un único relé)
    r = virtual._resolve({"kind": "ac", "heater": "switch.caldera"})
    assert r["heater"] == "switch.caldera" and r["cooler"] is None


def test_invalid_ranges_are_refused():
    base = {"kind": "radiator", "heater": "switch.caldera"}
    for extra, msg in (({"min_temp": 25, "max_temp": 20}, "mínima"), ({"target_heat": 40}, "consigna inicial"), ({"step": "0.3"}, "Paso"), ({"kind": "chimenea"}, "desconocido")):
        try:
            virtual._resolve({**base, **extra})
            raise AssertionError(f"debía fallar: {extra}")
        except virtual.VirtualError as e:
            assert msg in str(e), (extra, str(e))


# ----------------------------------------------------------------------------- entidad: calefacción
def test_new_thermostat_starts_off_and_touches_nothing():
    h = make_hass(("15.0",))
    ent, clock = thermostat(h)
    assert ent.hvac_mode == HVACMode.OFF and ent.hvac_modes == [HVACMode.HEAT, HVACMode.OFF]
    control(ent, clock)
    assert h.service_calls == [] and h.st["switch.caldera"][0] == "off"
    assert ent.hvac_action == HVACAction.OFF


def test_radiator_heats_when_cold_and_stops_when_reached():
    h = make_hass(("18.0",))
    ent, clock = thermostat(h)
    mode(ent, clock, HVACMode.HEAT)
    assert h.st["switch.caldera"][0] == "on" and ent.hvac_action == HVACAction.HEATING
    h.st["sensor.sonda_a"] = ("21.2", {"device_class": "temperature"})
    control(ent, clock)
    assert h.st["switch.caldera"][0] == "on"       # 21,2° aún está dentro de la banda (consigna 21° ± 0,5): no para
    h.st["sensor.sonda_a"] = ("21.6", {"device_class": "temperature"})
    control(ent, clock)
    assert h.st["switch.caldera"][0] == "off" and ent.hvac_action == HVACAction.IDLE
    assert ent.native_current_temperature == 21.6


def test_radiator_cannot_cool_or_fan():
    h = make_hass()
    ent, clock = thermostat(h)
    for m in (HVACMode.COOL, HVACMode.FAN_ONLY):
        try:
            mode(ent, clock, m)
            raise AssertionError(f"aceptó {m}")
        except ValueError:
            pass


def test_setpoint_is_clamped_and_kept_per_mode():
    h = make_hass(("20.0",))
    ent, clock = thermostat(h, modes=["heat", "cool"], cooler="switch.frio", min_temp=10, max_temp=30)
    drive(ent, clock, ent.async_set_temperature(temperature=99))
    assert ent.native_target_temperature == 30
    drive(ent, clock, ent.async_set_temperature(temperature=1))
    assert ent.native_target_temperature == 10
    mode(ent, clock, HVACMode.COOL)
    drive(ent, clock, ent.async_set_temperature(temperature=25))
    mode(ent, clock, HVACMode.HEAT)
    assert ent.native_target_temperature == 10          # cada modo conserva su consigna
    mode(ent, clock, HVACMode.COOL)
    assert ent.native_target_temperature == 25


# ----------------------------------------------------------------------------- entidad: frío
def test_floor_cools_with_its_own_output_and_never_heats_at_the_same_time():
    h = make_hass(("27.0",))
    ent, clock = thermostat(h, modes=["heat", "cool"], cooler="switch.frio", target_heat=21, target_cool=24)
    assert ent.hvac_modes == [HVACMode.HEAT, HVACMode.COOL, HVACMode.OFF]
    mode(ent, clock, HVACMode.COOL)
    assert h.st["switch.frio"][0] == "on" and h.st["switch.caldera"][0] == "off" and ent.hvac_action == HVACAction.COOLING
    h.st["sensor.sonda_a"] = ("23.0", {"device_class": "temperature"})
    control(ent, clock)
    assert h.st["switch.frio"][0] == "off" and ent.hvac_action == HVACAction.IDLE


def test_switching_modes_turns_the_previous_output_off():
    h = make_hass(("18.0",))
    ent, clock = thermostat(h, modes=["heat", "cool"], cooler="switch.frio")
    mode(ent, clock, HVACMode.HEAT)
    assert h.st["switch.caldera"][0] == "on"
    h.st["sensor.sonda_a"] = ("30.0", {"device_class": "temperature"})
    mode(ent, clock, HVACMode.COOL)
    assert h.st["switch.caldera"][0] == "off"     # el calor se apaga al pasar a frío
    mode(ent, clock, HVACMode.OFF)
    assert h.st["switch.caldera"][0] == "off" and h.st["switch.frio"][0] == "off"


def test_air_conditioner_with_one_relay_uses_it_for_both_modes():
    h = make_hass(("30.0",))
    ent, clock = thermostat(h, modes=["heat", "cool"], cooler=None)
    mode(ent, clock, HVACMode.COOL)
    assert h.st["switch.caldera"][0] == "on" and ent.hvac_action == HVACAction.COOLING
    h.st["sensor.sonda_a"] = ("15.0", {"device_class": "temperature"})
    mode(ent, clock, HVACMode.HEAT)               # pasa de frío a calor sobre el mismo relé
    assert h.st["switch.caldera"][0] == "on" and ent.hvac_action == HVACAction.HEATING


# ----------------------------------------------------------------------------- entidad: fancoil / ventilador
def test_fancoil_fan_only_runs_only_the_fan():
    h = make_hass(("25.0",))
    ent, clock = thermostat(h, modes=["heat", "cool", "fan_only"], cooler="switch.frio", fan="fan.ventilador")
    assert ent.hvac_modes == [HVACMode.HEAT, HVACMode.COOL, HVACMode.FAN_ONLY, HVACMode.OFF]
    mode(ent, clock, HVACMode.FAN_ONLY)
    assert h.st["fan.ventilador"][0] == "on" and h.st["switch.caldera"][0] == "off" and h.st["switch.frio"][0] == "off"
    assert ent.hvac_action == HVACAction.FAN
    mode(ent, clock, HVACMode.OFF)
    assert h.st["fan.ventilador"][0] == "off"


def test_fancoil_fan_follows_the_valve_in_heat_and_cool():
    h = make_hass(("18.0",))
    ent, clock = thermostat(h, modes=["heat", "cool", "fan_only"], cooler="switch.frio", fan="fan.ventilador")
    mode(ent, clock, HVACMode.HEAT)
    assert h.st["switch.caldera"][0] == "on" and h.st["fan.ventilador"][0] == "on"
    h.st["sensor.sonda_a"] = ("22.0", {"device_class": "temperature"})   # alcanzada
    control(ent, clock)
    assert h.st["switch.caldera"][0] == "off" and h.st["fan.ventilador"][0] == "off"   # sin válvula, sin ventilador


def test_fan_is_switched_off_when_leaving_fan_mode():
    h = make_hass(("21.0",))
    ent, clock = thermostat(h, modes=["heat", "fan_only"], fan="fan.ventilador")
    mode(ent, clock, HVACMode.FAN_ONLY)
    assert h.st["fan.ventilador"][0] == "on"
    mode(ent, clock, HVACMode.HEAT)               # 21° con consigna 21°: no hace falta calor, así que el ventilador se apaga
    assert h.st["fan.ventilador"][0] == "off" and h.st["switch.caldera"][0] == "off"
    h.st["sensor.sonda_a"] = ("19.0", {"device_class": "temperature"})
    control(ent, clock)                           # y cuando hace falta calor, el ventilador acompaña a la válvula
    assert h.st["switch.caldera"][0] == "on" and h.st["fan.ventilador"][0] == "on"


# ----------------------------------------------------------------------------- entidad: seguridad
def test_sensor_without_data_switches_the_output_off():
    h = make_hass(("18.0",))
    ent, clock = thermostat(h)
    mode(ent, clock, HVACMode.HEAT)
    assert h.st["switch.caldera"][0] == "on"
    h.st["sensor.sonda_a"] = ("unavailable", {"device_class": "temperature"})
    control(ent, clock)
    assert h.st["switch.caldera"][0] == "off" and ent.native_current_temperature is None


def test_several_probes_use_the_mean_and_ignore_a_dead_one():
    h = make_hass(("18.0", "20.0"))
    ent, clock = thermostat(h, sensors=["sensor.sonda_a", "sensor.sonda_b"])
    mode(ent, clock, HVACMode.HEAT)
    assert ent.native_current_temperature == 19.0 and h.st["switch.caldera"][0] == "on"
    h.st["sensor.sonda_b"] = ("unavailable", {"device_class": "temperature"})
    control(ent, clock)
    assert ent.native_current_temperature == 18.0       # sigue funcionando con la sonda que queda


def test_minimum_cycle_protects_a_compressor_at_startup_and_between_changes():
    h = make_hass(("30.0",))
    ent, clock = thermostat(h, modes=["heat", "cool"], cooler="switch.frio", min_cycle_s=300)
    ent._last_change = clock[0]                   # recién arrancado
    mode(ent, clock, HVACMode.COOL)               # cambiar de modo cuenta como cambio reciente
    assert h.st["switch.frio"][0] == "off"        # hace calor, pero espera al ciclo mínimo
    clock[0] += 301
    control(ent, clock)
    assert h.st["switch.frio"][0] == "on"
    h.st["sensor.sonda_a"] = ("20.0", {"device_class": "temperature"})
    clock[0] += 60
    control(ent, clock)
    assert h.st["switch.frio"][0] == "on"         # quiere parar pero no han pasado 300 s
    clock[0] += 300
    control(ent, clock)
    assert h.st["switch.frio"][0] == "off"


def test_turning_off_never_waits_for_the_cycle():
    h = make_hass(("18.0",))
    ent, clock = thermostat(h, min_cycle_s=3600)
    ent._last_change = clock[0]
    mode(ent, clock, HVACMode.HEAT)               # dentro del ciclo → no enciende
    h.st["switch.caldera"] = ("on", {})           # alguien la enciende a mano
    mode(ent, clock, HVACMode.OFF)
    assert h.st["switch.caldera"][0] == "off"


# ----------------------------------------------------------------------------- salidas Modbus / ESP32 que se caen
def test_an_unavailable_output_gets_no_orders_and_does_not_pretend_to_heat():
    """Relé de un ESP32 apagado o bus Modbus caído: la entidad llega como unavailable."""
    for dead in ("unavailable", "unknown"):
        h = make_hass(("18.0",))
        h.st["switch.caldera"] = (dead, {"friendly_name": "Relé ESP32 salón"})
        ent, clock = thermostat(h)
        mode(ent, clock, HVACMode.HEAT)
        assert h.service_calls == [], dead                       # no se le manda nada
        assert ent.hvac_action == HVACAction.IDLE                # y no aparenta que calienta
        assert "Relé ESP32 salón" in ent.extra_state_attributes["problem"] and "no está disponible" in ent.extra_state_attributes["problem"]
        # cuando vuelve la conexión, retoma el control y el aviso desaparece
        h.st["switch.caldera"] = ("off", {})
        control(ent, clock)
        assert h.st["switch.caldera"][0] == "on" and ent.extra_state_attributes["problem"] is None


def test_turning_the_thermostat_off_with_a_dead_output_is_not_a_problem():
    h = make_hass(("18.0",))
    h.st["switch.caldera"] = ("unavailable", {})
    ent, clock = thermostat(h)
    control(ent, clock)
    assert ent.extra_state_attributes["problem"] is None and h.service_calls == []


def test_an_order_the_output_never_reflects_is_reported_and_retried():
    """Una escritura Modbus que falla en silencio: el estado del relé no cambia."""
    h = make_hass(("18.0",))
    ent, clock = thermostat(h)

    async def deaf(domain, service, data, blocking=False):   # la orden «llega» pero el relé no cambia
        h.service_calls.append((domain, service, data["entity_id"]))

    h.services = types.SimpleNamespace(async_call=deaf)
    mode(ent, clock, HVACMode.HEAT)
    assert len(h.service_calls) == 1 and ent.extra_state_attributes["problem"] is None   # aún dentro del margen
    clock[0] += 30
    control(ent, clock)
    assert ent.extra_state_attributes["problem"] is None
    clock[0] += 100
    control(ent, clock)
    assert "no responde" in ent.extra_state_attributes["problem"]
    assert len(h.service_calls) >= 2                          # la orden se reenvía: la decisión parte del estado real


def test_a_confirmed_order_leaves_no_problem():
    h = make_hass(("18.0",))
    ent, clock = thermostat(h)
    mode(ent, clock, HVACMode.HEAT)                           # el relé sí obedece (el simulador lo enciende)
    clock[0] += 500
    control(ent, clock)
    assert ent.extra_state_attributes["problem"] is None and not ent._pending


def test_a_dead_fan_is_reported_but_the_valve_keeps_working():
    h = make_hass(("18.0",))
    h.st["fan.ventilador"] = ("unavailable", {"friendly_name": "Ventilador ESP32"})
    ent, clock = thermostat(h, modes=["heat", "fan_only"], fan="fan.ventilador")
    mode(ent, clock, HVACMode.HEAT)
    assert h.st["switch.caldera"][0] == "on"                   # la válvula funciona
    assert all(c[2] != "fan.ventilador" for c in h.service_calls)
    assert "Ventilador ESP32" in ent.extra_state_attributes["problem"]


def test_no_probe_reading_is_reported_as_a_problem():
    h = make_hass(("18.0",))
    ent, clock = thermostat(h)
    mode(ent, clock, HVACMode.HEAT)
    h.st["sensor.sonda_a"] = ("unavailable", {"device_class": "temperature"})
    control(ent, clock)
    assert h.st["switch.caldera"][0] == "off" and "Ninguna sonda" in ent.extra_state_attributes["problem"]
    h.st["sensor.sonda_a"] = ("18.0", {"device_class": "temperature"})
    control(ent, clock)
    assert ent.extra_state_attributes["problem"] is None


def test_modbus_probes_without_device_class_are_accepted_if_they_measure_temperature():
    h = make_hass(extra={
        "sensor.modbus_z1": ("21.5", {"unit_of_measurement": "°C"}),                    # sin device_class: típico de Modbus en YAML
        "sensor.modbus_f": ("70", {"unit_of_measurement": "°F"}),
        "sensor.modbus_hum": ("45", {"unit_of_measurement": "%"}),                      # sin clase pero no es temperatura
        "sensor.modbus_raw": ("215", {}),                                               # sin clase ni unidad: no se puede saber, se admite
        "sensor.modbus_off": ("unavailable", {}),
    })
    virtual._check_sources(h, ["switch.caldera"], ["sensor.modbus_z1", "sensor.modbus_f", "sensor.modbus_raw", "sensor.modbus_off"])
    try:
        virtual._check_sources(h, ["switch.caldera"], ["sensor.modbus_hum"])
        raise AssertionError("aceptó una humedad")
    except virtual.VirtualError as e:
        assert "temperatura" in str(e)
    try:
        virtual._check_sources(h, ["switch.caldera"], ["sensor.humedad"])
        raise AssertionError("aceptó una humedad con clase")
    except virtual.VirtualError:
        pass


# ----------------------------------------------------------------------------- alta, lista y baja
SPEC = {"name": "Suelo salón", "kind": "floor", "heater": "switch.caldera", "cooler": "switch.frio", "sensors": ["sensor.sonda_a"],
        "humidity": "sensor.humedad"}   # el suelo que refrigera necesita la humedad (protección contra condensación)


def test_create_registers_the_entity_and_remembers_it():
    h = make_hass()
    item = run(h, virtual.async_create, SPEC)
    assert item["climate"] == "climate.suelo_salón" and item["engine"] == "panel" and item["modes"] == ["heat", "cool"]
    assert len(h.added) == 1 and h.added[0].hvac_modes == [HVACMode.HEAT, HVACMode.COOL, HVACMode.OFF]
    assert h.added[0].hvac_mode == HVACMode.OFF                   # nace apagado
    assert h.service_calls == []                                   # y sin tocar ninguna salida
    listed = run(h, virtual.async_list)
    assert [i["id"] for i in listed] == [item["id"]]


def test_create_validation_errors_do_not_create_anything():
    h = make_hass()
    bad = [
        ({**SPEC, "name": "  "}, "nombre"),
        ({**SPEC, "heater": "switch.no_existe"}, "No existe"),
        ({**SPEC, "sensors": ["sensor.humedad"]}, "temperatura"),
        ({**SPEC, "sensors": ["sensor.sonda_a", "sensor.sonda_a"]}, "repetidas"),
        ({**SPEC, "kind": "radiator"}, "pero no el modo refrigeración"),
    ]
    for spec, msg in bad:
        try:
            run(h, virtual.async_create, spec)
            raise AssertionError(f"debía fallar: {spec}")
        except virtual.VirtualError as e:
            assert msg in str(e), (msg, str(e))
    assert h.added == [] and "data" not in h.saved


def test_duplicate_name_is_refused_case_insensitive():
    h = make_hass()
    run(h, virtual.async_create, SPEC)
    try:
        run(h, virtual.async_create, {**SPEC, "name": "SUELO SALÓN"})
        raise AssertionError("aceptó un nombre repetido")
    except virtual.VirtualError as e:
        assert "Ya existe" in str(e)


def test_not_ready_without_the_climate_platform():
    h = make_hass()
    h.data.pop(f"{virtual.DOMAIN}_vt_add_entities")
    try:
        run(h, virtual.async_create, SPEC)
        raise AssertionError("debía pedir reiniciar")
    except virtual.VirtualError as e:
        assert "reinicia" in str(e)


def test_delete_switches_the_outputs_off_and_removes_only_its_entity():
    h = make_hass(("18.0",))
    item = run(h, virtual.async_create, {**SPEC, "kind": "fancoil", "modes": ["heat", "fan_only"], "cooler": None, "heater": "switch.valvula", "fan": "fan.ventilador"})
    h.st["switch.valvula"] = ("on", {})
    h.st["fan.ventilador"] = ("on", {})
    h.st["switch.caldera"] = ("on", {})               # ajena: no debe tocarse
    assert run(h, virtual.async_delete, item["id"]) is True
    assert h.st["switch.valvula"][0] == "off" and h.st["fan.ventilador"][0] == "off"
    assert h.st["switch.caldera"][0] == "on"
    assert h.reg.removed == [item["climate"]]
    assert h.saved["data"]["items"] == []
    assert run(h, virtual.async_delete, item["id"]) is False       # ya no existe
    assert run(h, virtual.async_delete, "00000000") is False


def test_old_generic_thermostats_still_list_and_delete_safely():
    h = make_hass()
    entries = {"gt-1": types.SimpleNamespace(domain="generic_thermostat", entry_id="gt-1"), "mm-1": types.SimpleNamespace(domain="min_max", entry_id="mm-1"), "ajeno": types.SimpleNamespace(domain="otra", entry_id="ajeno")}
    removed = []

    async def remove(eid):
        removed.append(eid)

    h.config_entries = types.SimpleNamespace(async_get_entry=lambda e: entries.get(e), async_remove=remove)
    h.saved["data"] = {"items": [
        {"id": "a1a1a1a1", "name": "javier", "climate": "climate.x", "entry_id": "gt-1", "helper_entry_id": "mm-1"},
        {"id": "b2b2b2b2", "name": "raro", "climate": "climate.y", "entry_id": "ajeno", "helper_entry_id": None},
    ]}
    assert [i["name"] for i in run(h, virtual.async_list)] == ["javier", "raro"]
    assert run(h, virtual.async_delete, "a1a1a1a1") is True and removed == ["gt-1", "mm-1"]
    assert run(h, virtual.async_delete, "b2b2b2b2") is True and removed == ["gt-1", "mm-1"]   # una entrada de otro dominio no se toca
    assert h.saved["data"]["items"] == []


def test_the_platform_only_builds_entities_for_the_panel_engine():
    h = make_hass()
    h.saved["data"] = {"items": [
        {"id": "a1a1a1a1", "name": "antiguo", "climate": "climate.x", "entry_id": "gt-1"},
        {"id": "b2b2b2b2", "name": "nuevo", "engine": "panel", "sensors": ["sensor.sonda_a"], "heater": "switch.caldera", "modes": ["heat"]},
    ]}
    added = []
    with patch.object(virtual, "Store", FakeStore):
        asyncio.run(climate.async_setup_entry(h, None, lambda ents: added.extend(ents)))
    assert [e.name for e in added] == ["nuevo"]
    assert h.data[climate.ADD_KEY] is not None


# ----------------------------------------------------------------------------- panel y websocket
def test_panel_config_gets_name_and_room_and_cleans_up():
    """El termostato se muestra con el nombre y la estancia elegidos, y al borrarlo no quedan restos."""
    import custom_components.casa_panel as cp

    saved = []

    class St:
        async def async_save(self, cfg):
            saved.append(cfg)

    hass = types.SimpleNamespace(data={cp.DOMAIN: {"store": St(), "config": {"names": {"otro": "Otro"}, "rooms": {"otro": "salon"}, "title": "Casa"}}})
    cfg = asyncio.run(cp._vt_config(hass, "climate.suelo_salon", name="Suelo salón", room="cocina"))
    assert cfg["names"] == {"otro": "Otro", "climate.suelo_salon": "Suelo salón"}
    assert cfg["rooms"] == {"otro": "salon", "climate.suelo_salon": "cocina"} and cfg["title"] == "Casa"
    assert saved[-1] == cfg and hass.data[cp.DOMAIN]["config"] == cfg
    cfg = asyncio.run(cp._vt_config(hass, "climate.x", name="x"))
    assert "climate.x" not in cfg["rooms"] and cfg["names"]["climate.x"] == "x"
    cfg = asyncio.run(cp._vt_config(hass, "climate.suelo_salon"))
    assert "climate.suelo_salon" not in cfg["names"] and "climate.suelo_salon" not in cfg["rooms"]
    assert cfg["names"]["otro"] == "Otro" and cfg["rooms"]["otro"] == "salon"
    cp.CONFIG_SCHEMA_WS({"names": cfg["names"], "rooms": cfg["rooms"]})
    assert asyncio.run(cp._vt_config(types.SimpleNamespace(data={}), "climate.x", name="x")) is None


def test_every_websocket_command_accepts_a_realistic_message():
    """Cada comando del panel debe aceptar un mensaje como el que manda el navegador.

    Home Assistant añade a todo mensaje un `id` numérico propio: un campo del comando llamado `id`
    lo pisaría y el comando fallaría ("expected a string at 'id'. Got 52").
    """
    import custom_components.casa_panel as cp

    create = {"name": "Fancoil", "kind": "fancoil", "modes": ["heat", "cool", "fan_only"], "heater": "switch.a", "cooler": "switch.b", "fan": "fan.c", "sensors": ["sensor.d"], "room": "cocina", "min_cycle_s": 180, "target_heat": 22, "target_cool": 24, "min_temp": 16, "max_temp": 30, "step": "0.5", "cold_tolerance": 0.5, "hot_tolerance": 0.5}
    samples = {
        "get_config": {},
        "set_config": {"config": {"title": "Casa"}},
        "upload_bg": {"room": "salon", "data": "AAAA"},
        "delete_bg": {"room": "salon"},
        "services_status": {},
        "services_install": {"services": ["mosquitto"], "zigbee_port": "/dev/serial/by-id/usb-x"},
        "vt_list": {},
        "vt_create": create,
        "vt_delete": {"vt_id": "a139fe0f"},
        "heating_get": {},
        "heating_set": {"config": {"mode": "shadow", "profile": "haier_r290", "roles": {"power": "switch.x"}}, "base_rev": 3},
        "heating_import_learning": {},
        "heating_model_bootstrap": {"days": 10},
        "heating_audit": {"days": 7},
        "tsched_set": {"key": "climate.a", "entry": {"on": False, "comfort": 21, "eco": 17, "plan": []}},
        "tsched_mode": {"key": "climate.a", "mode": "eco"},
        "outputs_set": {"key": "climate.a", "entry": {"on": True, "switches": ["switch.rele_1"], "respect_off": True}},
        "outputs_global": {"mode": "cool", "margin": 0.5},
        "outputs_status": {},
        "machine_panel": {},
        "machine_detect": {"profile": "haier_r290"},
        "alerts_status": {},
        "alerts_test": {"notify": ["notify.mobile_app_javi"]},
        "zwave_status": {},
        "zwave_setup": {"action": "choose", "usb_path": "/dev/serial/by-id/usb-Zooz_800_Z-Wave_Stick-if00", "rf_region": "Europe"},
        "mixed_create": {"name": "Suelo y fancoil", "sensors": ["sensor.d"], "humidity": "sensor.h", "room": "salon", "min_temp": 10, "max_temp": 30,
                         "equipment": [{"kind": "floor", "heater": "switch.a"},
                                       {"kind": "fancoil", "heater": "switch.b", "fan": {"type": "relays", "relays": {"1": "switch.v1", "2": "switch.v2"}}}]},
        "mixed_update": {"mx_id": "a139fe0f", "name": "Suelo y fancoil", "sensors": ["sensor.d"], "equipment": [{"kind": "floor", "heater": "switch.a"}]},
        "mixed_set": {"entity": "climate.suelo_y_fancoil", "equipment": "fancoil", "on": True, "mode": "fan_only", "speed": "auto"},
        "heating_reset": {},
        "heating_arm": {"max_jump": 2.5, "force": False},
        "heating_disarm": {},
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
    # el salto del modo activo: un número, nunca texto ni un booleano disfrazado
    arm = cp.ws_heating_arm._ws_schema
    arm({"id": 1, "type": "casa_panel/heating_arm"})
    for bad in ({"max_jump": "3"}, {"force": "si"}, {"otro": 1}):
        try:
            arm({"id": 1, "type": "casa_panel/heating_arm", **bad})
        except Exception:  # noqa: BLE001
            continue
        raise AssertionError(f"heating_arm aceptó {bad}")
    # los días del historial: un entero entre 1 y 30 (por omisión 10), nunca texto ni fuera de rango
    for cmd in ("heating_model_bootstrap", "heating_audit"):
        sch = getattr(cp, "ws_" + cmd)._ws_schema
        assert sch({"id": 1, "type": f"casa_panel/{cmd}"})["days"] == 10
        for bad in ({"days": 0}, {"days": 31}, {"days": "10"}, {"days": 1.5}, {"otro": 1}):
            try:
                sch({"id": 1, "type": f"casa_panel/{cmd}", **bad})
            except Exception:  # noqa: BLE001
                continue
            raise AssertionError(f"{cmd} aceptó {bad}")
    # y el esquema rechaza lo que no debe
    schema = cp.ws_vt_create._ws_schema
    for bad in ({"modes": ["auto"]}, {"fan": "light.x"}, {"heater": "climate.x"}, {"kind": "chimenea"}, {"modes": []}):
        try:
            schema({"id": 1, "type": "casa_panel/vt_create", **{**create, **bad}})
        except Exception:  # noqa: BLE001
            continue
        raise AssertionError(f"aceptó {bad}")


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
