"""Termostato mixto: varios equipos (suelo radiante, radiadores, fancoil) con una sola temperatura y consigna.

Lo más importante son las seis formas de controlar la velocidad del ventilador. Cada una se prueba de ida y vuelta:
la orden que se manda deja el equipo exactamente en esa velocidad y `read_speed` la lee igual. Además se prueba el
control térmico de cada equipo, la validación, la entidad y los comandos del servidor.

Se ejecutan con `python tests/test_mixed.py` (hace falta `homeassistant` instalado) o con pytest.
"""
from __future__ import annotations

import asyncio
import inspect
import itertools
import random
import sys
import types
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import homeassistant  # noqa: F401, E402  (instala `probatio` como `voluptuous`, como hace HA antes de cargar una integración)
from homeassistant.components.climate import HVACAction, HVACMode  # noqa: E402

from custom_components.casa_panel import climate, climate_mixed, mixed, virtual  # noqa: E402
from custom_components.casa_panel.mixed import EqState, MixedError  # noqa: E402

_real_sleep = asyncio.sleep


async def _fast_sleep(_d):
    await _real_sleep(0)


# ----------------------------------------------------------------------------- Home Assistant simulado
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


def apply_action(st: dict, action):
    """Efecto de una orden sobre un almacén de estados, como lo haría Home Assistant."""
    domain, service, data = action
    e = data["entity_id"]
    state, attrs = st[e]
    attrs = dict(attrs)
    if service in ("turn_on", "open_valve"):
        st[e] = ("open" if domain == "valve" else "on", attrs)
    elif service in ("turn_off", "close_valve"):
        if domain == "fan":
            attrs["percentage"] = 0
            attrs.pop("preset_mode", None)
        st[e] = ("closed" if domain == "valve" else "off", attrs)
    elif service == "select_option":
        st[e] = (data["option"], attrs)
    elif service == "set_value":
        st[e] = (str(data["value"]), attrs)
    elif service == "set_fan_mode":
        attrs["fan_mode"] = data["fan_mode"]
        st[e] = (state, attrs)
    elif service == "set_preset_mode":
        attrs["preset_mode"] = data["preset_mode"]
        attrs["percentage"] = 50
        st[e] = ("on", attrs)
    elif service == "set_percentage":
        n = attrs.get("_n", 3)                      # un ventilador de n velocidades redondea al escalón más cercano
        k = round(data["percentage"] * n / 100)
        attrs["percentage"] = int(k * 100 / n)
        st[e] = ("on" if k else "off", attrs)
    else:
        raise AssertionError(f"servicio inesperado {domain}.{service}")


def make_hass(extra=None, temps=("20.0",)):
    h = types.SimpleNamespace(data={}, saved={}, service_calls=[], added=[], reg=FakeRegistry(), tasks=[])
    h.config = types.SimpleNamespace(units=types.SimpleNamespace(temperature_unit="°C"))
    st = {"switch.suelo": ("off", {}), "switch.fan_valve": ("off", {}), "switch.fan_frio": ("off", {}), "switch.ev": ("off", {}),
          "sensor.humedad": ("47", {"device_class": "humidity"})}
    for i, t in enumerate(temps):
        st[f"sensor.sonda_{'ab'[i]}"] = (t, {"device_class": "temperature"})
    st.update(extra or {})
    h.st = st
    h.states = types.SimpleNamespace(get=lambda eid: types.SimpleNamespace(state=h.st[eid][0], attributes=h.st[eid][1]) if eid in h.st else None)

    async def call(domain, service, data, blocking=False):
        h.service_calls.append((domain, service, data["entity_id"]))
        apply_action(h.st, (domain, service, data))

    h.services = types.SimpleNamespace(async_call=call)
    h.async_create_task = lambda coro: h.tasks.append(coro)

    def add(entities):
        for e in entities:
            e.hass = h
            e.entity_id = f"climate.{e.name.lower().replace(' ', '_')}"
            e.async_write_ha_state = lambda: None
            e._last_change = {k: None for k in e._last_change}
            h.added.append(e)
            h.reg.ids[("climate", virtual.DOMAIN, e.unique_id)] = e.entity_id
            h.data.setdefault(mixed.MIXED_KEY, {})[e._item_id] = e

    h.data[f"{virtual.DOMAIN}_vt_add_entities"] = add
    return h


def sfn(store: dict):
    return lambda e: store.get(e)


# ----------------------------------------------------------------------------- las seis formas de controlar la velocidad
def drivers():
    """Un ejemplo de cada forma, con el almacén de estados de sus entidades."""
    def box(extra):
        return {k: v for k, v in extra.items()}
    out = {}
    out["relays"] = ({"type": "relays", "auto_band": 1.0, "relays": {"1": "switch.v1", "2": "switch.v2", "3": "switch.v3"}},
                     box({"switch.v1": ("off", {}), "switch.v2": ("off", {}), "switch.v3": ("off", {})}))
    out["switch"] = ({"type": "switch", "auto_band": 1.0, "entity": "switch.vent"}, box({"switch.vent": ("off", {})}))
    out["select"] = ({"type": "select", "auto_band": 1.0, "entity": "select.vel",
                      "map": {"off": "Apagado", "1": "Baja", "2": "Media", "3": "Alta"}},
                     box({"select.vel": ("Apagado", {"options": ["Apagado", "Baja", "Media", "Alta", "Auto"]})}))
    out["select_auto"] = ({"type": "select", "auto_band": 1.0, "entity": "select.vel",
                           "map": {"off": "Apagado", "1": "Baja", "2": "Media", "3": "Alta", "auto": "Auto"}},
                          box({"select.vel": ("Apagado", {"options": ["Apagado", "Baja", "Media", "Alta", "Auto"]})}))
    out["number"] = ({"type": "number", "auto_band": 1.0, "entity": "number.vel", "map": {"off": 0, "1": 40, "2": 70, "3": 100}},
                     box({"number.vel": ("0", {"min": 0, "max": 100})}))
    out["fan_pct"] = ({"type": "fan", "auto_band": 1.0, "entity": "fan.vent", "speeds": 3}, box({"fan.vent": ("off", {"percentage": 0, "percentage_step": 33.33, "_n": 3})}))
    out["fan_pct4"] = ({"type": "fan", "auto_band": 1.0, "entity": "fan.vent", "speeds": 4}, box({"fan.vent": ("off", {"percentage": 0, "percentage_step": 25, "_n": 4})}))
    out["fan_preset"] = ({"type": "fan", "auto_band": 1.0, "entity": "fan.vent", "speeds": 3, "map": {"1": "low", "2": "medium", "3": "high", "auto": "auto"}},
                         box({"fan.vent": ("off", {"preset_modes": ["low", "medium", "high", "auto"], "percentage": 0})}))
    out["climate"] = ({"type": "climate", "auto_band": 1.0, "entity": "climate.fc",
                       "map": {"off": "off", "1": "low", "2": "medium", "3": "high", "auto": "auto"}},
                      box({"climate.fc": ("fan_only", {"fan_modes": ["off", "low", "medium", "high", "auto"], "fan_mode": "off"})}))
    return out


def test_speed_lists_of_each_driver():
    d = drivers()
    assert mixed.ui_speeds(d["relays"][0]) == ["off", "auto", "1", "2", "3"]
    assert mixed.ui_speeds(d["switch"][0]) == ["off", "auto", "1"]
    assert mixed.ui_speeds(d["select"][0]) == ["off", "auto", "1", "2", "3"] and not mixed.native_auto(d["select"][0])
    assert mixed.native_auto(d["select_auto"][0]) and mixed.speed_keys(d["select_auto"][0]) == ["1", "2", "3"]   # «auto» nativo no es una velocidad más
    assert mixed.speed_keys(d["number"][0]) == ["1", "2", "3"]
    assert mixed.speed_keys(d["fan_pct4"][0]) == ["1", "2", "3", "4"]
    assert mixed.speed_keys(d["fan_preset"][0]) == ["1", "2", "3"] and mixed.native_auto(d["fan_preset"][0])
    assert mixed.speed_keys(d["climate"][0]) == ["1", "2", "3"]
    assert mixed.ui_speeds({"type": "none"}) == [] and mixed.speed_keys({"type": "none"}) == []


def _wanted(fan):
    return ["off", *mixed.speed_keys(fan), *(["auto"] if mixed.native_auto(fan) else [])]


def test_every_driver_leaves_the_fan_exactly_in_the_wanted_speed_from_any_starting_state():
    """La prueba central: para cada forma de conectar el ventilador, cada velocidad y cada estado de partida,
    las órdenes dejan el equipo en esa velocidad y read_speed lo lee igual. Con un relé por velocidad, nunca hay dos a la vez."""
    rnd = random.Random(5)
    for name, (fan, base) in drivers().items():
        for target in _wanted(fan):
            for _ in range(12):
                st = dict(base)
                # estado de partida cualquiera: cada entidad en un estado válido al azar
                for e in mixed.fan_entities(fan):
                    s, a = st[e]
                    if fan["type"] == "switch":
                        st[e] = (rnd.choice(["on", "off"]), a)
                    elif fan["type"] == "relays":
                        st[e] = ("off", a)
                    elif fan["type"] == "select":
                        st[e] = (rnd.choice(a["options"]), a)
                    elif fan["type"] == "number":
                        st[e] = (str(rnd.choice([0, 40, 70, 100, 55])), a)
                    elif fan["type"] == "climate":
                        st[e] = (s, {**a, "fan_mode": rnd.choice(a["fan_modes"])})
                    elif fan["type"] == "fan":
                        k = rnd.randint(0, a.get("_n", 3))
                        st[e] = ("on" if k else "off", {**a, "percentage": int(k * 100 / a.get("_n", 3)), **({"preset_mode": rnd.choice(a["preset_modes"])} if "preset_modes" in a else {})})
                if fan["type"] == "relays":              # como mucho una velocidad activa al empezar: es lo que deja el enclavamiento
                    one = rnd.choice([None, *fan["relays"].values()])
                    if one:
                        st[one] = ("on", st[one][1])
                for act in mixed.fan_actions(fan, target, sfn(st)):
                    apply_action(st, act)
                    if fan["type"] == "relays":
                        assert sum(mixed._is_on(st[e]) for e in fan["relays"].values()) <= 1, (name, target, act)   # nunca dos velocidades juntas
                assert mixed.read_speed(fan, sfn(st)) == target, (name, target, mixed.read_speed(fan, sfn(st)))
                assert mixed.fan_actions(fan, target, sfn(st)) == [], (name, target, "debería quedarse sin órdenes")     # y no repite órdenes


def test_relays_turn_the_old_speed_off_before_turning_the_new_one_on():
    fan, base = drivers()["relays"]
    st = {**base, "switch.v1": ("on", {})}
    acts = mixed.fan_actions(fan, "3", sfn(st))
    assert [(a[1], a[2]["entity_id"]) for a in acts] == [("turn_off", "switch.v1"), ("turn_on", "switch.v3")]
    assert [(a[1], a[2]["entity_id"]) for a in mixed.fan_actions(fan, "off", sfn(st))] == [("turn_off", "switch.v1")]


def test_a_single_relay_is_on_or_off_and_every_speed_means_on():
    fan, base = drivers()["switch"]
    assert mixed.fan_actions(fan, "1", sfn(base))[0][1] == "turn_on" and mixed.fan_actions(fan, "off", sfn(base)) == []


def test_percentage_fans_tolerate_the_rounding_of_the_device():
    fan, base = drivers()["fan_pct"]                              # tres velocidades: 33, 67, 100 → el equipo contesta 33, 66, 100
    st = {"fan.vent": ("on", {"percentage": 66, "percentage_step": 33.33, "_n": 3})}
    assert mixed.fan_actions(fan, "2", sfn(st)) == [] and mixed.read_speed(fan, sfn(st)) == "2"
    assert mixed.fan_percentage(fan, "1") == 33 and mixed.fan_percentage(fan, "3") == 100


def test_unknown_or_native_only_speeds_are_refused():
    fan, base = drivers()["relays"]
    for bad in ("4", "auto", "x"):
        try:
            mixed.fan_actions(fan, bad, sfn(base))
        except ValueError:
            continue
        raise AssertionError(f"aceptó {bad}")
    native, base2 = drivers()["select_auto"]
    assert mixed.fan_actions(native, "auto", sfn(base2))[0][2]["option"] == "Auto"


def test_a_fan_that_is_unreachable_reads_as_unknown():
    for name in ("select", "number", "climate", "fan_pct"):
        fan, base = drivers()[name]
        e = fan["entity"]
        assert mixed.read_speed(fan, sfn({e: ("unavailable", {})})) is None, name
        assert mixed.read_speed(fan, sfn({})) is None, name


def test_auto_speed_goes_up_one_step_per_band_of_error():
    keys = ["1", "2", "3"]
    assert [mixed.auto_speed(keys, e) for e in (0.0, 0.4, 0.99, 1.0, 1.9, 2.0, 5.0)] == ["1", "1", "1", "2", "2", "3", "3"]
    assert mixed.auto_speed(keys, -2.5) == "3" and mixed.auto_speed(["1"], 4) == "1" and mixed.auto_speed(keys, 1.0, band=0.5) == "3"


# ----------------------------------------------------------------------------- validación
SENSOR = {"sensor.sonda_a": ("20", {"device_class": "temperature"}), "sensor.humedad": ("47", {"device_class": "humidity"})}


def vst(extra=None):
    h = make_hass(extra)
    return sfn({k: v for k, v in h.st.items()})


def test_valid_fan_configurations_are_accepted_and_normalised():
    for name, (fan, base) in drivers().items():
        st = sfn({**base, **SENSOR})
        out = mixed.validate_fan({k: v for k, v in fan.items() if k != "auto_band"}, st, "x")
        assert out["type"] == fan["type"] and out["auto_band"] == 1.0, name
    assert mixed.validate_fan(None, vst(), "x") == {"type": "none"} and mixed.validate_fan({"type": "none", "relays": {"1": "x"}}, vst(), "x") == {"type": "none"}


def test_invalid_fan_configurations_are_refused_with_a_reason():
    d = drivers()
    rel, relb = d["relays"]; sel, selb = d["select"]; num, numb = d["number"]; fp, fpb = d["fan_preset"]; cl, clb = d["climate"]; fx, fxb = d["fan_pct"]
    cases = [
        ({"type": "magia"}, {}, "desconocido"),
        ({**rel, "relays": {}}, relb, "entre 1 y 5"),
        ({**rel, "relays": {"1": "switch.v1", "3": "switch.v3"}}, relb, "sin saltos"),
        ({**rel, "relays": {"1": "switch.v1", "2": "switch.v1"}}, relb, "dos velocidades"),
        ({**rel, "relays": {"1": "switch.v1", "2": "switch.noexiste"}}, relb, "no existe"),
        ({**rel, "relays": {"1": "sensor.humedad"}}, {**relb, "sensor.humedad": ("1", {})}, "no es una entidad"),
        ({**rel, "relays": {"7": "switch.v1"}}, relb, "no válida"),
        ({**sel, "map": {"1": "Baja"}}, selb, "apagado"),
        ({**sel, "map": {"off": "Apagado"}}, selb, "al menos una velocidad"),
        ({**sel, "map": {"off": "Apagado", "1": "Baja", "3": "Alta"}}, selb, "sin saltos"),
        ({**sel, "map": {"off": "Apagado", "1": "Rápida"}}, selb, "no es una opción"),
        ({**sel, "map": {"off": "Baja", "1": "Baja"}}, selb, "mismo valor"),
        ({**sel, "entity": "light.x"}, {**selb, "light.x": ("on", {})}, "no es una entidad"),
        ({**num, "map": {"off": 0, "1": 150}}, numb, "fuera del rango"),
        ({**num, "map": {"off": 0, "1": "mucho"}}, numb, "números"),
        ({**num, "map": {"off": 0, "1": 40, "2": 40}}, numb, "mismo valor"),
        ({**fx, "speeds": 9}, fxb, "entre 1 y 5"),
        ({**fx, "speeds": True}, fxb, "entre 1 y 5"),
        ({**fp, "map": {"1": "turbo"}}, fpb, "modo predefinido"),
        ({**fp, "map": {"off": "low", "1": "medium"}}, fpb, "turn_off"),
        ({**cl, "map": {"off": "off", "1": "supersonico"}}, clb, "no es una opción"),
        ({**rel, "auto_band": 0.01}, relb, "banda"),
        ({**rel, "auto_band": True}, relb, "banda"),
    ]
    for raw, store, expect in cases:
        try:
            mixed.validate_fan(raw, sfn({**store, **SENSOR}), "Fancoil")
        except MixedError as e:
            assert expect in str(e), (raw, str(e))
            continue
        raise AssertionError(f"aceptó {raw} (esperaba «{expect}»)")


def spec(**kw):
    fan, base = drivers()["relays"]
    s = {"name": "Dormitorio", "sensors": ["sensor.sonda_a"], "humidity": "sensor.humedad",
         "equipment": [{"kind": "floor", "heater": "switch.suelo"},
                       {"kind": "fancoil", "heater": "switch.fan_valve", "fan": {k: v for k, v in fan.items() if k != "auto_band"}}]}
    s.update(kw)
    return s


def mstate():
    h = make_hass(drivers()["relays"][1])
    return sfn(h.st)


def test_a_valid_mixed_thermostat_is_normalised():
    out = mixed.validate(spec(), mstate())
    floor, fc = out["equipment"]
    assert floor["id"] == "floor" and floor["modes"] == ["heat", "cool"] and floor["min_cycle_s"] == 600 and floor["fan"] == {"type": "none"}
    assert fc["id"] == "fancoil" and fc["modes"] == ["heat", "cool", "fan_only"] and fc["min_cycle_s"] == 180 and fc["fan"]["type"] == "relays"
    assert (out["min_temp"], out["max_temp"], out["target_heat"], out["target_cool"], out["step"]) == (10.0, 30.0, 21.0, 24.0, 0.5)
    assert out["humidity"] == "sensor.humedad"


def test_two_pipe_and_four_pipe_valves_are_both_valid():
    st = mstate()
    two = mixed.validate(spec(equipment=[{"kind": "fancoil", "heater": "switch.fan_valve", "modes": ["heat", "cool"]}]), st)["equipment"][0]
    assert mixed.valve_outputs(two) == {"heat": "switch.fan_valve", "cool": "switch.fan_valve"}          # una válvula para los dos modos
    four = mixed.validate(spec(equipment=[{"kind": "fancoil", "heater": "switch.fan_valve", "cooler": "switch.fan_frio", "modes": ["heat", "cool"]}]), st)["equipment"][0]
    assert mixed.valve_outputs(four) == {"heat": "switch.fan_valve", "cool": "switch.fan_frio"}          # una por modo


def test_invalid_mixed_thermostats_are_refused_with_a_reason():
    st = mstate()
    fan = {"type": "relays", "relays": {"1": "switch.v1"}}
    cases = [
        ({"name": " "}, "nombre"), ({"sensors": []}, "sondas"), ({"sensors": ["sensor.sonda_a", "sensor.sonda_a"]}, "repetidas"),
        ({"sensors": ["sensor.humedad"]}, "no es una sonda de temperatura"), ({"humidity": "sensor.noexiste"}, "no existe"),
        ({"min_temp": 30, "max_temp": 10}, "mínima"), ({"target_heat": 50}, "consignas"), ({"step": "2"}, "Paso"),
        ({"equipment": []}, "entre 1 y 4"), ({"equipment": [{"kind": "floor", "heater": "switch.suelo"}] * 5}, "entre 1 y 4"),
        ({"equipment": [{"kind": "chimenea"}]}, "desconocido"),
        ({"equipment": [{"kind": "floor"}]}, "calefacción"),
        ({"equipment": [{"kind": "floor", "heater": "switch.suelo", "modes": ["fan_only"]}]}, "no admite"),
        ({"equipment": [{"kind": "radiator", "heater": "switch.suelo", "modes": ["cool"]}]}, "no admite"),
        ({"equipment": [{"kind": "floor", "cooler": "switch.suelo", "modes": ["heat"]}]}, "refrigeración pero"),
        ({"equipment": [{"kind": "floor", "heater": "switch.noexiste"}]}, "no existe"),
        ({"equipment": [{"kind": "radiator", "heater": "switch.suelo", "fan": fan}]}, "no lleva ventilador"),
        ({"equipment": [{"kind": "fancoil", "modes": ["fan_only"]}]}, "solo ventilador"),
        ({"equipment": [{"kind": "floor", "heater": "switch.suelo"}, {"kind": "radiator", "heater": "switch.suelo"}]}, "se usa en dos sitios"),
        ({"equipment": [{"kind": "fancoil", "heater": "switch.v1", "fan": fan}]}, "se usa en dos sitios"),
        ({"equipment": [{"kind": "floor", "heater": "switch.suelo", "cold_tolerance": 9}]}, "tolerancias"),
        ({"equipment": [{"kind": "floor", "heater": "switch.suelo", "min_cycle_s": 99999}]}, "ciclo"),
        ({"equipment": [{"kind": "floor", "heater": "switch.suelo", "min_cycle_s": True}]}, "ciclo"),
        ({"equipment": [{"kind": "floor", "id": "Mal Id", "heater": "switch.suelo"}]}, "Identificador"),
        ({"equipment": [{"kind": "floor", "id": "a", "heater": "switch.suelo"}, {"kind": "radiator", "id": "a", "heater": "switch.ev"}]}, "repetido"),
    ]
    for patch_, expect in cases:
        try:
            mixed.validate(spec(**patch_), st)
        except MixedError as e:
            assert expect in str(e), (patch_, str(e))
            continue
        raise AssertionError(f"aceptó {patch_} (esperaba «{expect}»)")


def test_two_equipment_of_the_same_kind_get_distinct_ids():
    out = mixed.validate(spec(equipment=[{"kind": "floor", "heater": "switch.suelo"}, {"kind": "floor", "heater": "switch.ev"}]), mstate())
    assert [e["id"] for e in out["equipment"]] == ["floor", "floor2"]


# ----------------------------------------------------------------------------- control térmico por equipo
def item_with(fan_name="relays", **fkw):
    fan, base = drivers()[fan_name]
    h = make_hass(base)
    item = mixed.validate(spec(equipment=[{"kind": "floor", "heater": "switch.suelo"},
                                          {"kind": "fancoil", "heater": "switch.fan_valve", "cooler": "switch.fan_frio",
                                           "fan": {k: v for k, v in fan.items() if k != "auto_band"}}]), sfn(h.st))
    return item, h


def plan(item, h, cur, eqs, targets=None, since=None):
    t = targets or {"heat": 21.0, "cool": 24.0}
    return mixed.control(item, eqs, t, cur, sfn(h.st), since or {})


def acts(p):
    return [(a[1], a[2]["entity_id"]) if a[0] != "homeassistant" else (a[1], a[2]["entity_id"]) for a in p.actions]


def test_each_equipment_is_independent_the_floor_heats_while_the_fancoil_stays_off():
    item, h = item_with()
    p = plan(item, h, 18.0, {"floor": EqState(True, "heat"), "fancoil": EqState(False, "heat")})
    assert acts(p) == [("turn_on", "switch.suelo")] and p.equip["floor"]["action"] == "heating" and p.equip["fancoil"]["action"] == "off"
    assert p.valve_changed == {"floor"}


def test_the_fancoil_fan_follows_the_valve_at_the_chosen_speed():
    item, h = item_with()
    eqs = {"floor": EqState(False), "fancoil": EqState(True, "heat", "2")}
    p = plan(item, h, 18.0, eqs)
    assert acts(p) == [("turn_on", "switch.fan_valve")] and p.equip["fancoil"]["fan_now"] == "off"     # la válvula aún no está abierta: el ventilador espera
    h.st["switch.fan_valve"] = ("on", {})
    p = plan(item, h, 18.0, eqs)
    assert acts(p) == [("turn_on", "switch.v2")] and p.equip["fancoil"]["fan_now"] == "2"               # válvula abierta: gira a la velocidad elegida
    h.st["switch.v2"] = ("on", {})
    p = plan(item, h, 22.0, eqs)                                                                       # temperatura alcanzada: cierra la válvula y para el ventilador
    assert sorted(acts(p)) == [("turn_off", "switch.fan_valve"), ("turn_off", "switch.v2")]


def test_automatic_speed_grows_with_the_distance_to_the_setpoint():
    item, h = item_with()
    h.st["switch.fan_valve"] = ("on", {})
    eqs = {"floor": EqState(False), "fancoil": EqState(True, "heat", "auto")}
    seen = {}
    for cur in (20.8, 19.8, 18.5):                # error 0,2 · 1,2 · 2,5 con consigna 21
        p = plan(item, h, cur, eqs)
        seen[cur] = p.equip["fancoil"]["fan_now"]
    assert seen == {20.8: "1", 19.8: "2", 18.5: "3"}, seen


def test_a_native_auto_is_sent_to_the_device_instead_of_calculated():
    item, h = item_with("select_auto")
    h.st["switch.fan_valve"] = ("on", {})
    p = plan(item, h, 18.0, {"floor": EqState(False), "fancoil": EqState(True, "heat", "auto")})
    assert p.equip["fancoil"]["fan_now"] == "auto" and p.actions[-1][2]["option"] == "Auto"


def test_fan_only_runs_the_fan_without_any_valve_and_without_a_probe():
    item, h = item_with()
    h.st["switch.fan_valve"] = ("on", {})                      # una válvula abierta se cierra al pasar a solo ventilador
    p = plan(item, h, None, {"floor": EqState(False), "fancoil": EqState(True, "fan_only", "3")})
    assert ("turn_off", "switch.fan_valve") in acts(p) and ("turn_on", "switch.v3") in acts(p) and p.equip["fancoil"]["action"] == "fan"
    assert p.problems == []                                      # sin sonda no es un problema si solo ventila
    p = plan(item, h, None, {"floor": EqState(False), "fancoil": EqState(True, "fan_only", "auto")})
    assert p.equip["fancoil"]["fan_now"] == "2"                  # «auto» sin temperatura que seguir: velocidad media


def test_fan_off_means_no_fan_even_with_the_valve_open():
    item, h = item_with()
    h.st["switch.fan_valve"] = ("on", {})
    p = plan(item, h, 18.0, {"floor": EqState(False), "fancoil": EqState(True, "heat", "off")})
    assert p.equip["fancoil"]["fan_now"] == "off" and acts(p) == []


def test_a_disabled_equipment_switches_everything_off_including_the_fan():
    item, h = item_with()
    h.st.update({"switch.fan_valve": ("on", {}), "switch.v2": ("on", {}), "switch.suelo": ("on", {})})
    p = plan(item, h, 18.0, {"floor": EqState(False), "fancoil": EqState(False, "heat", "2")})
    assert sorted(acts(p)) == [("turn_off", "switch.fan_valve"), ("turn_off", "switch.suelo"), ("turn_off", "switch.v2")]


def test_four_pipe_fancoil_closes_the_valve_of_the_other_mode():
    item, h = item_with()
    h.st["switch.fan_valve"] = ("on", {})                       # estaba calentando y se pasa a refrigerar
    p = plan(item, h, 26.0, {"floor": EqState(False), "fancoil": EqState(True, "cool", "1")})
    assert ("turn_off", "switch.fan_valve") in acts(p) and ("turn_on", "switch.fan_frio") in acts(p)


def test_two_pipe_fancoil_uses_the_same_valve_for_cooling():
    fan, base = drivers()["relays"]
    h = make_hass(base)
    item = mixed.validate(spec(equipment=[{"kind": "fancoil", "heater": "switch.fan_valve", "modes": ["heat", "cool"], "fan": {"type": "none"}}]), sfn(h.st))
    p = mixed.control(item, {"fancoil": EqState(True, "cool")}, {"heat": 21, "cool": 24}, 26.0, sfn(h.st), {})
    assert acts(p) == [("turn_on", "switch.fan_valve")] and p.equip["fancoil"]["action"] == "cooling"


def test_the_minimum_cycle_is_per_equipment():
    item, h = item_with()
    eqs = {"floor": EqState(True, "heat"), "fancoil": EqState(True, "heat", "1")}
    p = plan(item, h, 18.0, eqs, since={"floor": 100, "fancoil": 200})
    assert acts(p) == [("turn_on", "switch.fan_valve")]            # el fancoil (3 min) ya puede; el suelo (10 min) todavía no
    p = plan(item, h, 18.0, eqs, since={"floor": 700, "fancoil": 100})
    assert ("turn_on", "switch.suelo") in acts(p)


def test_dead_outputs_are_reported_and_never_commanded():
    item, h = item_with()
    h.st["switch.suelo"] = ("unavailable", {})
    p = plan(item, h, 18.0, {"floor": EqState(True, "heat"), "fancoil": EqState(False)})
    assert acts(p) == [] and any("no está disponible" in x for x in p.problems) and p.equip["floor"]["valve"] is None
    h.st["switch.suelo"] = ("off", {}); h.st["switch.v1"] = ("unavailable", {})
    p = plan(item, h, 18.0, {"floor": EqState(False), "fancoil": EqState(True, "heat", "1")})
    assert ("turn_on", "switch.fan_valve") in acts(p) and any("ventilador" in x for x in p.problems)     # la válvula sigue funcionando


def test_no_probe_reading_switches_the_valve_off_and_says_so():
    item, h = item_with()
    h.st["switch.suelo"] = ("on", {})
    p = plan(item, h, None, {"floor": EqState(True, "heat"), "fancoil": EqState(False)})
    assert acts(p) == [("turn_off", "switch.suelo")] and any("ninguna sonda" in x for x in p.problems)


def test_valves_of_the_home_assistant_valve_domain_open_and_close():
    h = make_hass({"valve.ev": ("closed", {})})
    item = mixed.validate(spec(equipment=[{"kind": "floor", "heater": "valve.ev"}]), sfn(h.st))
    p = mixed.control(item, {"floor": EqState(True, "heat")}, {"heat": 21, "cool": 24}, 18.0, sfn(h.st), {})
    assert [(a[0], a[1]) for a in p.actions] == [("valve", "open_valve")]
    h.st["valve.ev"] = ("open", {})
    p = mixed.control(item, {"floor": EqState(True, "heat")}, {"heat": 21, "cool": 24}, 25.0, sfn(h.st), {})
    assert [(a[0], a[1]) for a in p.actions] == [("valve", "close_valve")]


def test_shutdown_leaves_every_driver_off():
    for name, (fan, base) in drivers().items():
        h = make_hass(base)
        item = mixed.validate(spec(equipment=[{"kind": "fancoil", "heater": "switch.fan_valve", "fan": {k: v for k, v in fan.items() if k != "auto_band"}}]), sfn(h.st))
        h.st["switch.fan_valve"] = ("on", {})
        for e in mixed.fan_entities(fan):          # ventilador funcionando a la velocidad más alta
            top = mixed.speed_keys(fan)[-1]
            for a in mixed.fan_actions(fan, top, sfn(h.st)):
                apply_action(h.st, a)
        for a in mixed.shutdown_actions(item, sfn(h.st)):
            apply_action(h.st, a)
        assert not mixed._is_on(h.st["switch.fan_valve"]) and mixed.read_speed(fan, sfn(h.st)) == "off", name


# ----------------------------------------------------------------------------- la entidad
def entity(h, **kw):
    fan, base = drivers()["relays"]
    h.st.update(base)
    item = mixed.validate(spec(**kw), sfn(h.st))
    item = {"id": "abcd1234", **item}
    ent = climate_mixed.MixedThermostat(h, item)
    ent.hass, ent.entity_id, ent.async_write_ha_state = h, "climate.dormitorio", lambda: None
    ent._last_change = {k: None for k in ent._last_change}
    return ent


def drive(coro, clock=None):
    clock = clock or [1000.0]

    async def go():
        with patch.object(climate_mixed, "time", types.SimpleNamespace(monotonic=lambda: clock[0])):
            return await coro
    return asyncio.run(go())


def test_the_entity_is_born_off_and_touches_nothing():
    h = make_hass()
    ent = entity(h)
    drive(ent._async_control())
    assert h.service_calls == [] and ent.hvac_mode == HVACMode.OFF and ent.hvac_action == HVACAction.OFF
    assert ent.hvac_modes == [HVACMode.HEAT, HVACMode.COOL, HVACMode.FAN_ONLY, HVACMode.OFF]
    a = ent.extra_state_attributes
    assert a["casa_mixed"] is True and [e["id"] for e in a["equipment"]] == ["floor", "fancoil"]
    assert a["equipment"][1]["speeds"] == ["off", "auto", "1", "2", "3"] and a["equipment"][0]["speeds"] == [] and ent.current_humidity == 47.0


def test_turning_an_equipment_on_makes_only_that_equipment_work():
    h = make_hass(temps=("18.0",))
    ent = entity(h)
    drive(ent.async_set_equipment("floor", on=True))
    assert h.service_calls == [("homeassistant", "turn_on", "switch.suelo")]
    assert ent.hvac_mode == HVACMode.HEAT and ent.hvac_action == HVACAction.HEATING and ent.target_temperature == 21.0
    assert ent.extra_state_attributes["equipment"][0]["valve"] is True and ent.extra_state_attributes["equipment"][1]["on"] is False


def test_setting_the_fancoil_mode_and_speed_from_the_panel():
    h = make_hass(temps=("18.0",))
    ent = entity(h)
    drive(ent.async_set_equipment("fancoil", on=True, mode="heat", speed="3"))
    assert ("homeassistant", "turn_on", "switch.fan_valve") in h.service_calls
    drive(ent._async_control())                                  # con la válvula ya abierta, el ventilador pasa a velocidad 3
    assert h.st["switch.v3"][0] == "on" and h.st["switch.v1"][0] == "off"
    drive(ent.async_set_equipment("fancoil", speed="1"))
    assert h.st["switch.v1"][0] == "on" and h.st["switch.v3"][0] == "off"        # cambia de velocidad sin dos a la vez
    drive(ent.async_set_equipment("fancoil", mode="fan_only"))
    assert h.st["switch.fan_valve"][0] == "off" and h.st["switch.v1"][0] == "on"
    assert ent.hvac_mode == HVACMode.FAN_ONLY and ent.hvac_action == HVACAction.FAN
    drive(ent.async_set_equipment("fancoil", on=False))
    assert h.st["switch.v1"][0] == "off" and ent.hvac_mode == HVACMode.OFF


def test_changing_mode_closes_the_valve_and_starts_a_new_cycle():
    h = make_hass(temps=("26.0",))
    ent = entity(h)
    drive(ent.async_set_equipment("fancoil", on=True, mode="heat"))
    h.st["switch.fan_valve"] = ("on", {})                         # estaba calentando
    clock = [1000.0]
    drive(ent.async_set_equipment("fancoil", mode="cool"), clock)
    assert h.st["switch.fan_valve"][0] == "off" and ("homeassistant", "turn_on", "switch.fan_valve") not in h.service_calls   # no la reabre dentro del ciclo mínimo
    clock[0] = 1000.0 + 200                                       # pasado el ciclo mínimo del fancoil (180 s) ya enfría (a dos tubos: misma válvula)
    drive(ent._async_control(), clock)
    assert h.st["switch.fan_valve"][0] == "on"


def test_invalid_orders_from_the_panel_are_refused():
    h = make_hass()
    ent = entity(h)
    for kw, expect in (({"mode": "heat"}, None),):
        pass
    for eq, kw, expect in (("nada", {"on": True}, "no existe"), ("floor", {"mode": "fan_only"}, "no admite"), ("floor", {"speed": "2"}, "no tiene ventilador"),
                           ("fancoil", {"speed": "9"}, "no tiene la velocidad")):
        try:
            drive(ent.async_set_equipment(eq, **kw))
        except ValueError as e:
            assert expect in str(e), (eq, kw, str(e))
            continue
        raise AssertionError(f"aceptó {eq} {kw}")


def test_the_setpoint_belongs_to_the_mode_in_use():
    h = make_hass(temps=("20.0",))
    ent = entity(h)
    drive(ent.async_set_equipment("floor", on=True, mode="cool"))
    drive(ent.async_set_temperature(temperature=25.5))
    assert ent.target_temperature == 25.5 and ent.extra_state_attributes["target_cool"] == 25.5 and ent.extra_state_attributes["target_heat"] == 21.0
    drive(ent.async_set_equipment("floor", mode="heat"))
    assert ent.target_temperature == 21.0
    drive(ent.async_set_temperature(temperature=99))
    assert ent.target_temperature == 30.0                         # se recorta al máximo


def test_the_home_assistant_mode_switch_turns_on_the_equipment_that_can():
    h = make_hass(temps=("18.0",))
    ent = entity(h, equipment=[{"kind": "radiator", "heater": "switch.ev"}, {"kind": "floor", "heater": "switch.suelo"}])
    drive(ent.async_set_hvac_mode(HVACMode.COOL))
    assert ent.hvac_mode == HVACMode.COOL
    s = ent.extra_state_attributes["equipment"]
    assert [e["on"] for e in s] == [False, True]                  # los radiadores no enfrían: quedan apagados
    drive(ent.async_set_hvac_mode(HVACMode.HEAT))
    assert [e["on"] for e in ent.extra_state_attributes["equipment"]] == [True, True]
    drive(ent.async_set_hvac_mode(HVACMode.OFF))
    assert [e["on"] for e in ent.extra_state_attributes["equipment"]] == [False, False] and ent.hvac_mode == HVACMode.OFF
    try:
        drive(ent.async_set_hvac_mode(HVACMode.FAN_ONLY))
    except ValueError:
        pass
    else:
        raise AssertionError("aceptó un modo que ningún equipo tiene")


def test_reconfiguring_keeps_what_the_user_had_set():
    h = make_hass(temps=("18.0",))
    ent = entity(h)
    drive(ent.async_set_equipment("fancoil", on=True, mode="cool", speed="2"))
    drive(ent.async_set_temperature(temperature=26.5))
    new = {**ent._item, "equipment": [{**e, "fan": {**e["fan"], "relays": {"1": "switch.v1", "2": "switch.v2"}} if e["kind"] == "fancoil" else e["fan"]} for e in ent._item["equipment"]]}
    drive(ent.async_reconfigure(new))
    s = ent.extra_state_attributes["equipment"][1]
    assert (s["on"], s["mode"], s["speed"], s["speeds"]) == (True, "cool", "2", ["off", "auto", "1", "2"])
    assert ent.extra_state_attributes["target_cool"] == 26.5
    new2 = {**new, "equipment": [{**e, "fan": {"type": "none"}} if e["kind"] == "fancoil" else e for e in new["equipment"]]}
    new2["equipment"][1]["modes"] = ["heat", "cool"]
    drive(ent.async_reconfigure(new2))
    assert ent.extra_state_attributes["equipment"][1]["speed"] == "auto"        # la velocidad guardada ya no existe: vuelve a automático


# ----------------------------------------------------------------------------- alta, edición, baja y servidor
def run(h, fn, *a):
    patches = [patch.object(virtual, "Store", FakeStore), patch.object(virtual.er, "async_get", lambda hass: h.reg), patch("asyncio.sleep", _fast_sleep)]
    for p in patches:
        p.start()
    try:
        return asyncio.run(fn(h, *a))
    finally:
        for p in reversed(patches):
            p.stop()


def test_create_update_and_delete():
    h = make_hass(drivers()["relays"][1])
    item = run(h, mixed.async_create, spec())
    assert item["engine"] == "mixed" and item["climate"] == "climate.dormitorio" and h.service_calls == []      # nace sin tocar nada
    assert len(h.added) == 1 and h.added[0].hvac_mode == HVACMode.OFF
    listed = run(h, virtual.async_list)
    assert [i["id"] for i in listed] == [item["id"]] and listed[0]["engine"] == "mixed"
    try:
        run(h, mixed.async_create, spec())
    except MixedError as e:
        assert "Ya existe" in str(e)
    else:
        raise AssertionError("aceptó un nombre repetido")
    ent = h.added[0]
    asyncio.run(ent.async_set_equipment("fancoil", on=True, mode="heat", speed="2"))
    new = run(h, mixed.async_update, item["id"], spec(name="Dormitorio principal", target_heat=22))
    assert new["name"] == "Dormitorio principal" and new["id"] == item["id"] and h.added[0] is ent and len(h.added) == 1     # misma entidad
    assert ent.extra_state_attributes["equipment"][1]["speed"] == "2"
    try:
        run(h, mixed.async_update, "00000000", spec())
    except MixedError as e:
        assert "No existe" in str(e)
    h.st.update({"switch.fan_valve": ("on", {}), "switch.v2": ("on", {}), "switch.suelo": ("on", {})})
    assert run(h, virtual.async_delete, item["id"]) is True
    assert all(h.st[e][0] == "off" for e in ("switch.fan_valve", "switch.v2", "switch.suelo"))      # al borrar se deja todo apagado
    assert h.reg.removed == ["climate.dormitorio"] and mixed.MIXED_KEY in h.data and item["id"] not in h.data[mixed.MIXED_KEY]
    assert run(h, virtual.async_list) == []


def test_the_platform_builds_mixed_entities_too():
    h = make_hass(drivers()["relays"][1])
    conf = mixed.validate(spec(), sfn(h.st))
    h.saved["data"] = {"items": [
        {"id": "a1a1a1a1", "name": "viejo", "climate": "climate.x", "entry_id": "gt-1"},
        {"id": "b2b2b2b2", "name": "nuevo", "engine": "panel", "sensors": ["sensor.sonda_a"], "heater": "switch.suelo", "modes": ["heat"]},
        {"id": "c3c3c3c3", "engine": "mixed", "kind": "mixed", "climate": "climate.d", **conf},
    ]}
    added = []
    with patch.object(virtual, "Store", FakeStore):
        asyncio.run(climate.async_setup_entry(h, None, lambda ents: added.extend(ents)))
    assert sorted((type(e).__name__, e.name) for e in added) == [("MixedThermostat", "Dormitorio"), ("VirtualThermostat", "nuevo")]


class _Conn:
    def __init__(self):
        self.res, self.err = None, None

    def send_result(self, _id, r):
        self.res = r

    def send_error(self, _id, code, msg):
        self.err = (code, msg)


def test_websocket_commands():
    import custom_components.casa_panel as cp
    h = make_hass(drivers()["relays"][1])
    h.data[cp.DOMAIN] = {"store": types.SimpleNamespace(async_save=lambda c: asyncio.sleep(0)), "config": {"names": {}, "rooms": {}}}
    f_create, f_update, f_set = (inspect.unwrap(x) for x in (cp.ws_mixed_create, cp.ws_mixed_update, cp.ws_mixed_set))

    async def go(fn, **msg):
        c = _Conn()
        with patch.object(virtual, "Store", FakeStore), patch.object(virtual.er, "async_get", lambda hass: h.reg), patch("asyncio.sleep", _fast_sleep):
            await fn(h, c, {"id": 1, **msg})
        return c

    def call(fn, **msg):
        return asyncio.run(go(fn, **msg))

    c = call(f_create, **{**spec(), "room": "salon", "equipment": [{"kind": "floor"}]})
    assert c.err and c.err[0] == "mixed_error" and "calefacción" in c.err[1], c.err
    c = call(f_create, **{**spec(), "room": "salon"})
    assert c.err is None and c.res["climate"] == "climate.dormitorio" and h.data[cp.DOMAIN]["config"]["rooms"]["climate.dormitorio"] == "salon"
    mx = c.res["id"]
    c = call(f_update, mx_id=mx, **{**spec(), "name": "Otro nombre"})
    assert c.err is None and c.res["name"] == "Otro nombre"
    c = call(f_update, mx_id="00000000", **spec())
    assert c.err and c.err[0] == "mixed_error"
    c = call(f_set, entity="climate.nada", equipment="floor", on=True)
    assert c.err and c.err[0] == "not_found"
    c = call(f_set, entity="climate.dormitorio", equipment="nada", on=True)
    assert c.err and c.err[0] == "invalid" and "no existe" in c.err[1]
    c = call(f_set, entity="climate.dormitorio", equipment="fancoil", on=True, mode="heat", speed="2")
    assert c.err is None and c.res == {"ok": True}
    st = h.added[0].extra_state_attributes["equipment"][1]
    assert (st["on"], st["mode"], st["speed"]) == (True, "heat", "2")
    assert not getattr(cp.ws_mixed_set, "_ws_require_admin", False) if hasattr(cp.ws_mixed_set, "_ws_require_admin") else True
    c = call(f_set, entity="climate.dormitorio", equipment="floor", speed="2")
    assert c.err and "no tiene ventilador" in c.err[1], c.err


def test_the_control_command_is_open_to_every_user_but_creating_is_admin_only():
    """Cualquier usuario del panel debe poder encender el fancoil; solo el instalador crea, edita o borra."""
    import custom_components.casa_panel as cp
    src = (Path(cp.__file__)).read_text(encoding="utf-8")
    def block(name):
        a = src.index(f"async def {name}(")
        return src[max(0, a - 400):a]
    assert "require_admin" not in block("ws_mixed_set")
    assert "require_admin" in block("ws_mixed_create") and "require_admin" in block("ws_mixed_update")


def _panel_node(js_after: str):
    """Ejecuta con node el código real del asistente del panel (sin navegador). None si node no está instalado."""
    import shutil, subprocess
    node = shutil.which("node")
    if not node:
        return None
    src = (Path(__file__).resolve().parents[1] / "custom_components" / "casa_panel" / "frontend" / "casa-panel.js").read_text(encoding="utf-8")
    kinds = src[src.index("const MX_KINDS"):src.index("const MX_MODES")]
    methods = src[src.index("  _mxNew() {"):src.index("  _mxSetPath(t) {")]
    code = f"{kinds}\nclass T {{\n{methods}\n}}\nconst t = new T(); t._cfg = {{ rooms: {{}} }};\n{js_after}"
    out = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")[:600]
    return out.stdout.decode("utf-8").strip()


def _panel_states():
    return sfn({
        "sensor.sonda": ("22", {"device_class": "temperature"}), "sensor.humedad": ("47", {"device_class": "humidity"}),
        "switch.suelo": ("off", {}), "switch.ev": ("off", {}), "switch.v1": ("off", {}), "switch.v2": ("off", {}), "switch.v3": ("off", {}),
        "select.vel": ("Apagado", {"options": ["Apagado", "Baja", "Media", "Alta", "Auto"]}), "number.vel": ("0", {"min": 0, "max": 100}),
        "fan.vent": ("off", {"preset_modes": ["low", "medium", "high"], "percentage": 0}),
        "climate.otro": ("heat", {"fan_modes": ["off", "low", "medium", "high"]}),
    })


def test_what_the_panel_wizard_builds_is_accepted_by_the_server_and_survives_an_edit():
    """El asistente del panel genera, para cada forma de controlar el ventilador, un mensaje que el servidor acepta, y editarlo sin tocar nada no cambia nada."""
    import json
    fans = {
        "relays": {"type": "relays", "n": 3, "relays": {"1": "switch.v1", "2": "switch.v2", "3": "switch.v3"}},
        "switch": {"type": "switch", "entity": "switch.v1"},
        "select": {"type": "select", "n": 3, "entity": "select.vel", "map": {"off": "Apagado", "1": "Baja", "2": "Media", "3": "Alta", "auto": "Auto"}},
        "select_sin_auto": {"type": "select", "n": 3, "entity": "select.vel", "map": {"off": "Apagado", "1": "Baja", "2": "Media", "3": "Alta"}},
        "number": {"type": "number", "n": 3, "entity": "number.vel", "map": {"off": "0", "1": "40", "2": "70", "3": "100"}},
        "fan_porcentaje": {"type": "fan", "n": 4, "entity": "fan.vent"},
        "fan_modos": {"type": "fan", "n": 3, "entity": "fan.vent", "preset": True, "map": {"1": "low", "2": "medium", "3": "high"}},
        "climate": {"type": "climate", "n": 3, "entity": "climate.otro", "map": {"off": "off", "1": "low", "2": "medium", "3": "high"}},
        "ninguno": {"type": "none"},
    }
    js = f"""
const fans = {json.dumps(fans)};
const out = {{}};
for (const [name, fan] of Object.entries(fans)) {{
  const f = t._mxNew();
  Object.assign(f, {{ name: "Comedor " + name, sensors: ["sensor.sonda"], humidity: "sensor.humedad" }});
  f.equip[0].heater = "switch.suelo";
  const q = t._mxEq("fancoil"); q.heater = "switch.ev"; q.modes = fan.type === "none" ? ["heat", "cool"] : ["heat", "cool", "fan_only"];
  q.fan = {{ ...q.fan, band: 1.5, ...fan }}; f.equip.push(q);
  out[name] = t._mxPayload(f);
}}
console.log(JSON.stringify(out));"""
    got = _panel_node(js)
    if got is None:
        return
    st = _panel_states()
    payloads = json.loads(got)
    assert set(payloads) == set(fans)
    cleaned = {}
    for name, p in payloads.items():
        cleaned[name] = mixed.validate(p, st)                         # lo que el panel manda lo acepta el servidor
        fan = cleaned[name]["equipment"][1]["fan"]
        assert fan["type"] == fans[name]["type"], name
    # editar: cargar lo guardado en el formulario y volver a generar el mensaje debe dar la misma configuración
    back = _panel_node(f"""
const items = {json.dumps({k: {**v, "climate": "climate.x"} for k, v in cleaned.items()})};
const out = {{}};
for (const [name, it] of Object.entries(items)) out[name] = t._mxPayload(t._mxFromItem(it));
console.log(JSON.stringify(out));""")
    for name, p in json.loads(back).items():
        assert mixed.validate(p, st) == cleaned[name], (name, mixed.validate(p, st)["equipment"][1]["fan"], cleaned[name]["equipment"][1]["fan"])
    # y los valores numéricos llegan como números, no como texto
    assert cleaned["number"]["equipment"][1]["fan"]["map"] == {"off": 0.0, "1": 40.0, "2": 70.0, "3": 100.0}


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
