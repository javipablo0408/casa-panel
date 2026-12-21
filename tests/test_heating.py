"""Modo sombra de la calefacción: configuración, lectura de entidades, comparación y, sobre todo, que no escribe nunca.

Necesita `homeassistant` instalado (usa un Home Assistant de pruebas en memoria). Se ejecuta con
`python tests/test_heating.py` o con pytest.
"""
from __future__ import annotations

import asyncio
import copy
import datetime as dt
import importlib.util
import random
import re
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import homeassistant  # noqa: F401
from homeassistant.core import HomeAssistant

from custom_components.casa_panel import brain, heating, profile

_spec = importlib.util.spec_from_file_location("golden_tests", Path(__file__).parent / "test_brain_golden.py")
golden = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(golden)

NOW = 1_800_000_000.0

# La instalación de referencia, tal como se configuraría en el Instalador.
REF = {
    "mode": "shadow", "profile": "haier_r290",
    "roles": {
        "power": "switch.haier_r290_on_off_control", "supply_setpoint": "number.haier_r290_set_temp_zona_1",
        "outdoor_temp": "sensor.haier_r290_temp_exterior_tao", "buffer_temp": "sensor.haier_r290_temp_deposito_inercia_volano",
        "zone_call": "switch.0x70d07efffe6efa17_l2",
    },
    "extras": {
        "winter": "input_boolean.modo_invierno", "learning": "input_boolean.aprendizaje_termico_activo",
        "occupancy_learning": "input_boolean.aprendizaje_ocupacion_activo", "restart_block": "input_boolean.haier_bloqueo_arranque",
        "machine_schedule": golden.AERO, "outdoor_forecast": "sensor.t_ext_prevista_3h", "curve_enabled": "input_boolean.curva_impulsion_activa",
        "curve_value": golden.CURVE_SENSOR, "applied_ts": "input_number.consigna_impulsion_ts",
        "curve_gain": "input_number.curva_gain", "curve_boost": "input_number.curva_boost_fase",
        "curve_min_winter": "input_number.curva_min_invierno", "curve_max_winter": "input_number.curva_max_invierno",
        "curve_min_summer": "input_number.curva_min_verano", "curve_max_summer": "input_number.curva_max_verano",
    },
    "zones": [
        {"name": z, "temp": f"sensor.modbus_roth_{z}_temperatura_actual", "setpoint": f"number.modbus_roth_{z}_setpoint",
         "overshoot": f"input_number.{z}_overshoot_c", "lag": f"input_number.{z}_lag_preheat_min", "occupied": f"binary_sensor.{z}_en_uso",
         "schedule": sched, "ramp_up": f"input_number.{z}_rampa_subida_cph", "slope": f"input_number.curva_slope_{z}",
         "offset": f"input_number.curva_offset_{z}", "cycle": f"input_boolean.{z}_ciclo_aprendizaje"}
        for z, sched in golden.ZONES.items()
    ],
}
PARAMS = profile.params_from_profile(profile.load("haier_r290"))


def fake(states: dict[str, tuple[str, dict]]):
    return lambda eid: states.get(eid, (None, {}))


def simple_states(**over):
    st = {
        "input_boolean.modo_invierno": ("on", {}), "switch.haier_r290_on_off_control": ("off", {}),
        "number.haier_r290_set_temp_zona_1": ("35", {}), "sensor.haier_r290_temp_exterior_tao": ("5", {}),
        "sensor.haier_r290_temp_deposito_inercia_volano": ("20", {}), golden.AERO: ("on", {}),
        "sensor.modbus_roth_z1_temperatura_actual": ("19", {}), "number.modbus_roth_z1_setpoint": ("21", {}),
        "sensor.modbus_roth_z2_temperatura_actual": ("21.5", {}), "number.modbus_roth_z2_setpoint": ("21", {}),
        "input_boolean.curva_impulsion_activa": ("off", {}),
    }
    st.update(over)
    return st


def cfg_ok(**kw):
    c = copy.deepcopy(REF)
    c.update(kw)
    return c


def raises(fn, text):
    try:
        fn()
    except heating.ConfigError as e:
        assert text in str(e), f"«{e}» no contiene «{text}»"
        return
    raise AssertionError(f"debía fallar con «{text}»")


# ----------------------------------------------------------------------------- configuración

def test_reference_installation_config_is_valid():
    out = heating.validate_config(REF)
    assert out["mode"] == "shadow" and len(out["zones"]) == 2 and out["roles"]["power"].startswith("switch.")


def test_off_config_needs_nothing_and_active_mode_does_not_exist():
    assert heating.validate_config({"mode": "off"})["zones"] == []
    raises(lambda: heating.validate_config({"mode": "active"}), "mode")
    raises(lambda: heating.validate_config({"mode": "auto"}), "mode")


def test_bad_configs_are_rejected_with_a_reason():
    def bad(fn, text):
        c = copy.deepcopy(REF); fn(c); raises(lambda: heating.validate_config(c), text)
    bad(lambda c: c.update(profile="no_existe"), "profile")
    bad(lambda c: c["roles"].pop("power"), "Máquina")
    bad(lambda c: c["roles"].update(power="sensor.x"), "tipo")
    bad(lambda c: c["extras"].update(inventado="sensor.x"), "campo desconocido")
    bad(lambda c: c["extras"].update(winter="sensor.x"), "debe ser de tipo")
    bad(lambda c: c["extras"].update(winter="NO"), "entity_id")
    bad(lambda c: c["zones"][0].pop("temp"), "obligatorio")
    bad(lambda c: c["zones"][0].update(temp="light.x"), "debe ser de tipo")
    bad(lambda c: c["zones"][0].update(extra="x"), "campos desconocidos")
    bad(lambda c: c["zones"][1].update(name=c["zones"][0]["name"]), "repetida")
    bad(lambda c: c["zones"][0].update(name=""), "obligatorio")
    bad(lambda c: c.update(zones=[]), "al menos una zona")
    bad(lambda c: c.update(zones=[copy.deepcopy(c["zones"][0]) | {"name": f"z{i}"} for i in range(13)]), "hasta 12")
    raises(lambda: heating.validate_config([]), "objeto")


# ----------------------------------------------------------------------------- cálculo y comparación

def test_cold_zone_would_start_the_machine_and_the_comparison_notices():
    cfg = heating.validate_config(cfg_ok())
    r = heating.evaluate(cfg, fake(simple_states()), NOW, PARAMS)
    assert r["valid"] and r["would"]["machine_on"] and r["would"]["demand"] and not r["actual"]["machine_on"]
    assert heating.compare(r)["machine"] is False
    r2 = heating.evaluate(cfg, fake(simple_states(**{"switch.haier_r290_on_off_control": ("on", {})})), NOW, PARAMS)
    assert heating.compare(r2)["machine"] is True and heating.compare(r2)["supply_delta"] == 0.0 - 0.0 + (r2["would"]["supply"] - 35.0 if r2["would"]["supply"] >= 35 else 35.0 - r2["would"]["supply"])


def test_missing_required_readings_are_reported_and_not_counted():
    cfg = heating.validate_config(cfg_ok())
    st = simple_states(**{"sensor.modbus_roth_z1_temperatura_actual": ("unavailable", {}), "sensor.haier_r290_temp_exterior_tao": ("unknown", {})})
    r = heating.evaluate(cfg, fake(st), NOW, PARAMS)
    assert not r["valid"] and any("z1 · temperatura" in p for p in r["problems"]) and any("exterior" in p for p in r["problems"])
    s = heating.Stats()
    s.add(r, heating.compare(r))
    assert s.cycles == 0 and s.skipped == 1
    del st["switch.haier_r290_on_off_control"]
    assert any("Marcha" in p for p in heating.evaluate(cfg, fake(st), NOW, PARAMS)["problems"])


def test_a_machine_with_few_roles_still_calculates():
    cfg = heating.validate_config({"mode": "shadow", "profile": "generic", "roles": {"power": "switch.caldera"},
                                   "zones": [{"name": "Casa", "temp": "sensor.t", "setpoint": "number.s"}]})
    st = {"switch.caldera": ("off", {}), "sensor.t": ("18", {}), "number.s": ("21", {})}
    r = heating.evaluate(cfg, fake(st), NOW, profile.params_from_profile(profile.load("generic")))
    assert r["valid"] and r["would"]["machine_on"] and r["would"]["supply"] == 40.0 and r["curve"] == {"own": None, "installation": None}


def test_stats_count_only_valid_cycles_and_keep_a_short_recent_list():
    cfg = heating.validate_config(cfg_ok())
    s = heating.Stats()
    for i in range(50):
        r = heating.evaluate(cfg, fake(simple_states(**{"switch.haier_r290_on_off_control": ("on" if i % 2 else "off", {})})), NOW + i, PARAMS)
        s.add(r, heating.compare(r))
    d = s.as_dict()
    assert d["cycles"] == 50 and d["machine_agree_pct"] == 50.0 and len(d["recent"]) <= heating.RECENT_MAX
    again = heating.Stats(s.dump())
    assert again.cycles == 50 and again.as_dict()["machine_agree_pct"] == 50.0  # sobrevive a un reinicio


# ----------------------------------------------------------------------------- variables propias de la casa

def _site_cfg(**over):
    """Una casa sin helpers de YAML: todo se indica en el panel."""
    c = {"mode": "shadow", "profile": "haier_r290",
         "roles": {"power": "switch.m", "supply_setpoint": "number.s", "outdoor_temp": "sensor.e", "buffer_temp": "sensor.d"},
         "zones": [{"name": "Salón", "temp": "sensor.t", "setpoint": "number.c"}]}
    c.update(over)
    return c


def _site_states(**kw):
    st = {"switch.m": ("off", {}), "number.s": ("35", {}), "sensor.e": ("5", {}), "sensor.d": ("20", {}), "sensor.t": ("19", {}), "number.c": ("21", {})}
    st.update(kw)
    return st


def _params_of(cfg):
    return profile.params_from_profile(heating.effective_profile(profile.load("haier_r290"), cfg))


def test_without_any_override_the_profile_values_are_used():
    cfg = heating.validate_config(_site_cfg())
    assert cfg["params"] == {} and cfg["curve"] == {} and cfg["season"] == "entity"
    assert _params_of(cfg) == brain.Params()
    d = heating.defaults_for(profile.load("haier_r290"))
    assert d["params"]["buffer_start_winter"] == 25 and d["curve"]["max_winter"] == 45 and d["demand"]["steps"] == [[0.3, 30], [1.0, 40], [2.0, 50]]


def test_house_values_override_the_profile_and_change_the_decision():
    cold_buffer = _site_states(**{"sensor.d": ("30", {})})  # 30 °C: por encima del umbral de arranque de 25
    base = heating.validate_config(_site_cfg())
    assert heating.evaluate(base, fake(cold_buffer), NOW, _params_of(base))["would"]["machine_on"] is False
    mine = heating.validate_config(_site_cfg(params={"buffer_start_winter": 32}))
    assert heating.evaluate(mine, fake(cold_buffer), NOW, _params_of(mine))["would"]["machine_on"] is True


def test_house_curve_values_are_used_without_any_helper_entity():
    cfg = heating.validate_config(_site_cfg(curve={"enabled": True, "gain": 2.0, "boost": 0.0, "min_winter": 30, "max_winter": 38}))
    r = heating.evaluate(cfg, fake(_site_states()), NOW, _params_of(cfg))
    assert r["curve"]["own"] is not None and 30 <= r["curve"]["own"] <= 38 and r["would"]["supply"] == r["curve"]["own"]
    capped = heating.validate_config(_site_cfg(curve={"enabled": True, "min_winter": 28, "max_winter": 30}))
    assert heating.evaluate(capped, fake(_site_states(**{"sensor.t": ("5", {})})), NOW, _params_of(capped))["would"]["supply"] <= 30
    off = heating.validate_config(_site_cfg(curve={"enabled": False}))
    assert heating.evaluate(off, fake(_site_states()), NOW, _params_of(off))["would"]["supply"] == 35.0  # impulsión fija del perfil


def test_an_entity_beats_the_house_value_only_when_it_is_available():
    cfg = heating.validate_config(_site_cfg(curve={"enabled": True, "max_winter": 40}, extras={"curve_max_winter": "input_number.techo"}))
    hot = _site_states(**{"sensor.t": ("5", {})})
    assert heating.evaluate(cfg, fake({**hot, "input_number.techo": ("33", {})}), NOW, _params_of(cfg))["would"]["supply"] <= 33
    assert 33 < heating.evaluate(cfg, fake({**hot, "input_number.techo": ("unavailable", {})}), NOW, _params_of(cfg))["would"]["supply"] <= 40


def test_season_can_be_fixed_or_come_from_an_entity():
    for season, winter in (("winter", True), ("summer", False)):
        cfg = heating.validate_config(_site_cfg(season=season, extras={"winter": "input_boolean.inv"}))
        assert heating.evaluate(cfg, fake(_site_states(**{"input_boolean.inv": ("off" if winter else "on", {})})), NOW, _params_of(cfg))["winter"] is winter
    ent = heating.validate_config(_site_cfg(extras={"winter": "input_boolean.inv"}))
    assert heating.evaluate(ent, fake(_site_states(**{"input_boolean.inv": ("off", {})})), NOW, _params_of(ent))["winter"] is False
    raises(lambda: heating.validate_config(_site_cfg(season="otoño")), "season")


def test_zone_slope_and_offset_values_are_used_when_there_is_no_entity():
    steep = heating.validate_config(_site_cfg(zones=[{"name": "Salón", "temp": "sensor.t", "setpoint": "number.c", "slope_value": 1.5, "offset_value": 2}], curve={"enabled": True}))
    flat = heating.validate_config(_site_cfg(zones=[{"name": "Salón", "temp": "sensor.t", "setpoint": "number.c", "slope_value": 0.2, "offset_value": 0}], curve={"enabled": True}))
    a = heating.evaluate(steep, fake(_site_states()), NOW, _params_of(steep))["curve"]["own"]
    b = heating.evaluate(flat, fake(_site_states()), NOW, _params_of(flat))["curve"]["own"]
    assert a > b


def test_invalid_house_values_are_rejected_with_a_reason():
    def bad(text, **over):
        raises(lambda: heating.validate_config(_site_cfg(**over)), text)
    bad("params.inventado", params={"inventado": 1})
    bad("fuera de", params={"buffer_start_winter": 500})
    bad("tiene que ser un número", params={"buffer_start_winter": "alto"})
    bad("tiene que ser un número", params={"write_interval_s": float("nan")})
    bad("tiene que ser un número", params={"write_interval_s": True})
    bad("menor que supply_max_winter", params={"supply_min_winter": 50, "supply_max_winter": 40})
    bad("fixed_supply_winter", params={"fixed_supply_winter": 80})
    bad("params: debe ser un objeto", params=[1])
    bad("curve.inventado", curve={"inventado": 1})
    bad("fuera de", curve={"gain": 99})
    bad("verdadero o falso", curve={"enabled": "sí"})
    bad("mínimo de invierno", curve={"min_winter": 45, "max_winter": 30})
    bad("demand.steps", demand={"steps": "mucho"})
    bad("cada fila", demand={"steps": [[1]]})
    bad("crecientes", demand={"steps": [[1, 40], [0.5, 30]]})
    bad("demand.min", demand={"min": 80})
    bad("demand.inventado", demand={"inventado": 1})
    bad("fuera de", zones=[{"name": "Z", "temp": "sensor.t", "setpoint": "number.c", "slope_value": 9}])
    bad("tiene que ser un número", zones=[{"name": "Z", "temp": "sensor.t", "setpoint": "number.c", "offset_value": "x"}])


def test_catalog_covers_every_limit_and_defaults_are_inside_their_ranges():
    cat = heating.catalog()
    assert {c["key"] for c in cat if c["scope"] == "params"} == set(profile.LIMITS)
    for prof_id in ("haier_r290", "generic"):
        d = heating.defaults_for(profile.load(prof_id))
        for c in cat:
            val = d[c["scope"]][c["key"]]
            assert c["min"] <= val <= c["max"], (prof_id, c["key"], val)
    assert all(c["group"] in heating._GROUPS and c["label"] and c["step"] > 0 for c in cat)


async def _overrides_roundtrip():
    hass = HomeAssistant(tempfile.mkdtemp())
    shadow = heating.Shadow(hass)
    await shadow.async_set_config(_site_cfg(params={"buffer_start_winter": 32}, curve={"max_winter": 40}))
    assert shadow.params.buffer_start_winter == 32 and shadow.status()["config"]["params"] == {"buffer_start_winter": 32.0}
    for k, v in _site_states().items():
        hass.states.async_set(k, v[0])
    shadow.run_once()
    assert shadow.last["valid"]
    await shadow.async_close()
    again = heating.Shadow(hass)
    await again.async_load()
    assert again.params.buffer_start_winter == 32 and again.cfg["curve"]["max_winter"] == 40
    await again.async_close()


def test_overrides_are_applied_saved_and_reloaded():
    asyncio.run(_overrides_roundtrip())


# ----------------------------------------------------------------------------- extremo a extremo con un HA real de pruebas

async def _run_scenarios(n: int, seed: int):
    hass = HomeAssistant(tempfile.mkdtemp())
    shadow = heating.Shadow(hass)
    shadow.cfg = heating.validate_config(REF)
    shadow._apply_profile()
    block_ts = [{k: golden.Template(str(v), hass) for k, v in b.items()} for b in golden.BLOCKS]
    start_t = golden.Template(golden.START_COND, hass)
    rng = random.Random(seed)
    compared, bad = 0, []
    with patch.object(heating.time, "time", lambda: golden.NOW_TS), patch.object(golden.dt_util, "utcnow", lambda: golden.NOW), \
            patch.object(golden.dt_util, "now", lambda time_zone=None: golden.NOW):
        for i in range(n):
            s = golden.scenario(rng)
            if s["curve_unavailable"]:
                continue  # con el sensor de la curva caído la instalación usa 35 °C; el cerebro sigue calculando la suya: diferencia deliberada
            curve_val = golden.Template(golden.CURVE_TPL, hass)
            golden.load_states(hass, s, None)
            cv = curve_val.async_render(parse_result=True)
            golden.load_states(hass, s, str(cv))
            hass.states.async_set("number.haier_r290_set_temp_zona_1", s["applied"])
            shadow.run_once()
            r = shadow.last
            var = {"trigger": {"id": s["trigger"]}}
            for block in block_ts:
                for name, t in block.items():
                    var[name] = t.async_render(var, parse_result=True)
            starts = start_t.async_render(var, parse_result=True)
            checks = {"machine_on": (starts, r["would"]["machine_on"]), "supply": (var["final_imp"], r["would"]["supply"]),
                      "demand": (var["demanda_activa"], r["would"]["demand"]), "weight": (var["demanda_peso"], r["would"]["weight"]),
                      "limit": (var["demand_limit"] if "demand_limit" in var else r["would"]["demand_limit"], r["would"]["demand_limit"]),
                      "curva": (cv, r["curve"]["own"])}
            if s["trigger"] != "marcha_l2" and s["flags"]["curve"] == "on":
                checks["write"] = (bool(starts) and bool(var["puede_escribir_consigna"]), r["would"]["write_supply"])
            if r["curve"]["own"] is None:
                checks.pop("curva")  # con la curva desactivada no hay curva propia que comparar
            for name, (want, got) in checks.items():
                compared += 1
                if not golden.same(want, got):
                    bad.append((i, name, want, got))
    return compared, bad


def test_adapter_end_to_end_matches_the_original_templates():
    compared, bad = asyncio.run(_run_scenarios(300, 777))
    assert not bad, f"{len(bad)} discrepancias de {compared}; primeras: {bad[:6]}"
    assert compared > 1000, compared


# ----------------------------------------------------------------------------- no escribe nunca

def test_the_module_has_no_way_to_call_services():
    src = (Path(heating.__file__)).read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.strip().startswith("#"))
    for banned in (r"\.services\b", r"\basync_call\(", r"\bservice_call\b", r"\bturn_on\b", r"\bturn_off\b", r"\bset_value\b", r"\bset_temperature\b", r"\bselect_option\b", r"async_set\("):
        assert not re.search(banned, code), f"heating.py contiene «{banned}»"


async def _never_writes():
    from homeassistant.core import ServiceRegistry, StateMachine

    def boom(*a, **k):
        raise AssertionError("el modo sombra llamó a un servicio")

    hass = HomeAssistant(tempfile.mkdtemp())
    shadow = heating.Shadow(hass)
    await shadow.async_set_config(REF)
    for k, v in simple_states().items():
        hass.states.async_set(k, v[0])
    writes: list = []
    real = StateMachine.async_set

    def spy(self, entity_id, *a, **k):
        writes.append(entity_id)
        return real(self, entity_id, *a, **k)

    with patch.object(ServiceRegistry, "async_call", boom), patch.object(StateMachine, "async_set", spy):
        for _ in range(5):
            shadow.run_once()
        await shadow.async_close()
    return writes, shadow


def test_shadow_run_changes_no_state_and_calls_no_service():
    writes, shadow = asyncio.run(_never_writes())
    assert writes == [], f"escribió estados: {writes}"
    assert shadow.last is not None and shadow.last["valid"] and shadow.last["would"]["machine_on"]


async def _config_roundtrip():
    hass = HomeAssistant(tempfile.mkdtemp())
    shadow = heating.Shadow(hass)
    await shadow.async_set_config(REF)
    st = shadow.status()
    assert st["profile_status"] == "verified" and st["capabilities"]["weather_curve"] and st["config"]["mode"] == "shadow"
    await shadow.async_set_config({**REF, "mode": "off"})
    assert shadow.status()["last"] is None and shadow.cfg["mode"] == "off"
    assert shadow.cfg["roles"] and shadow.cfg["zones"], "apagar debe conservar la configuración completa"
    await shadow.async_set_config({"mode": "off", "profile": "haier_r290", "roles": {}})  # incompleta: se apaga sin conservar
    assert shadow.cfg["mode"] == "off" and shadow.cfg["profile"] == "" and shadow.cfg["zones"] == []
    await shadow.async_set_config({**REF, "mode": "off"})
    shadow.run_once()  # apagado: no hace nada
    assert shadow.last is None
    try:
        await shadow.async_set_config({"mode": "active"})
    except heating.ConfigError:
        pass
    else:
        raise AssertionError("aceptó un modo que escribe")
    await shadow.async_close()


def test_config_roundtrip_and_off_mode():
    asyncio.run(_config_roundtrip())


async def _persistence():
    d = tempfile.mkdtemp()
    hass = HomeAssistant(d)
    a = heating.Shadow(hass)
    await a.async_set_config(REF)
    hass.states.async_set("switch.haier_r290_on_off_control", "off")
    for k, v in simple_states().items():
        hass.states.async_set(k, v[0])
    a.run_once(); a.run_once()
    cycles = a.stats.cycles
    await a.async_close()
    b = heating.Shadow(hass)
    await b.async_load()
    assert b.cfg["mode"] == "shadow", b.cfg
    assert cycles > 0, (cycles, a.stats.skipped, a.last and a.last["problems"])
    assert b.stats.cycles >= cycles and b.stats.since == a.stats.since, (b.stats.cycles, cycles)  # al cargar, el primer ciclo suma uno más
    await b.async_close()


async def _stale_protection():
    hass = HomeAssistant(tempfile.mkdtemp())
    a = heating.Shadow(hass)
    assert a.rev == 0
    await a.async_set_config(REF, base_rev=0)                # parte de lo que hay: se guarda
    assert a.rev == 1 and a.status()["rev"] == 1
    mine = dict(REF, zones=[dict(REF["zones"][0], name="Otra")])
    await a.async_set_config(mine, base_rev=1)               # otra sesion guarda sobre la version 1
    assert a.rev == 2 and a.cfg["zones"][0]["name"] == "Otra"
    # una pestaña vieja (abierta cuando rev era 1) intenta guardar la configuracion antigua
    try:
        await a.async_set_config(REF, base_rev=1)
        raise AssertionError("debio rechazarse un guardado sobre una version vieja")
    except heating.StaleConfig as e:
        assert "cambiado" in str(e)
    assert a.rev == 2 and a.cfg["zones"][0]["name"] == "Otra", "el rechazo no debe cambiar nada"
    # los contadores tampoco se reinician por un guardado rechazado
    cyc = a.stats.cycles
    try:
        await a.async_set_config(REF, base_rev=0)
    except heating.StaleConfig:
        pass
    assert a.stats.cycles == cyc
    # sin base_rev (llamadas de scripts antiguos) se guarda como siempre
    await a.async_set_config(REF)
    assert a.rev == 3
    # un guardado invalido no sube la version
    try:
        await a.async_set_config({"mode": "active"}, base_rev=3)
    except heating.ConfigError:
        pass
    assert a.rev == 3
    await a.async_close()
    # la version sobrevive a un reinicio
    b = heating.Shadow(hass)
    await b.async_load()
    assert b.rev == 3, b.rev
    await b.async_close()


def test_a_stale_save_is_rejected_and_changes_nothing():
    asyncio.run(_stale_protection())


def test_config_and_counters_survive_a_restart():
    asyncio.run(_persistence())


def test_a_thermostat_can_be_a_zone_and_its_temperatures_come_from_its_attributes():
    cfg = heating.validate_config({"mode": "shadow", "profile": "generic", "roles": {"power": "switch.caldera"},
                                   "zones": [{"name": "Salon", "temp": "climate.radiador_salon", "setpoint": "climate.radiador_salon"}]})
    prof = profile.params_from_profile(profile.load("generic"))
    st = {"switch.caldera": ("off", {}), "climate.radiador_salon": ("heat", {"current_temperature": 17.5, "temperature": 22})}
    r = heating.evaluate(cfg, fake(st), NOW, prof)
    z = r["zones"][0]
    assert r["valid"] and z["temp"] == 17.5 and z["setpoint"] == 22 and z["asks"], r
    # apagado: el estado es «off» pero la temperatura sigue ahí; sin conexion se avisa
    st["climate.radiador_salon"] = ("off", {"current_temperature": 21.0, "temperature": 7})
    assert heating.evaluate(cfg, fake(st), NOW, prof)["zones"][0]["temp"] == 21.0
    st["climate.radiador_salon"] = ("unavailable", {})
    r = heating.evaluate(cfg, fake(st), NOW, prof)
    assert not r["valid"] and any("temperatura" in p for p in r["problems"]), r["problems"]
    # sin el atributo tambien se avisa, no se inventa un valor
    st["climate.radiador_salon"] = ("heat", {"temperature": 22})
    r = heating.evaluate(cfg, fake(st), NOW, prof)
    assert not r["valid"] and any("current_temperature" in p for p in r["problems"]), r["problems"]
    # un sensor normal sigue leyendose por su estado
    cfg2 = heating.validate_config({"mode": "shadow", "profile": "generic", "roles": {"power": "switch.caldera"},
                                    "zones": [{"name": "Casa", "temp": "sensor.t", "setpoint": "number.s"}]})
    assert heating.evaluate(cfg2, fake({"switch.caldera": ("off", {}), "sensor.t": ("18", {"current_temperature": 99}), "number.s": ("21", {})}), NOW, prof)["zones"][0]["temp"] == 18


class _St:
    """Estado mínimo con lo que lee el aprendizaje de un evento de cambio de estado."""

    def __init__(self, state): self.state = state


def _learn_cfg(**extra):
    return {"mode": "shadow", "profile": "generic", "roles": {"power": "switch.caldera", "zone_call": "switch.demanda"},
            "extras": extra.pop("extras", {}), "season": extra.pop("season", "winter"),
            "zones": [dict({"name": "Sala", "temp": "sensor.t", "setpoint": "number.s"}, **extra)]}


async def _learning_in_shadow():
    from unittest.mock import patch

    hass = HomeAssistant(tempfile.mkdtemp())
    sh = heating.Shadow(hass)
    await sh.async_set_config(_learn_cfg())
    put = lambda eid, v: hass.states.async_set(eid, v)  # noqa: E731
    put("switch.caldera", "off"); put("sensor.t", "18.0"); put("number.s", "21.0"); put("switch.demanda", "off")
    t0 = 1_800_000_000
    # arranca la demanda con la zona fría: empieza un ciclo
    with patch.object(heating.time, "time", lambda: t0):
        sh._demand_changed(_St("off"), _St("on"))
    z = sh._learn_of("Sala")
    assert z.cycle_active and z.cycle_t0 == 18.0 and z.cycle_ts0 == t0, z
    # una hora despues la zona subio 1,5 grados y se corta la demanda: rampa 1,5 C/h y lag de 60 min
    put("sensor.t", "19.5")
    with patch.object(heating.time, "time", lambda: t0 + 3600):
        sh._demand_changed(_St("on"), _St("off"))
    z = sh._learn_of("Sala")
    assert (z.ramp_up, z.cycles, z.measuring, z.cycle_active, z.t_cut) == (1.5, 1, True, False, 19.5), z
    assert z.lag_min == 0.0  # no llego a la consigna (19,5 < 20,7): el lag no se toca
    # el monitor rastrea el pico durante 20 minutos y fija overshoot y rampa de bajada
    put("sensor.t", "20.3")
    with patch.object(heating.time, "time", lambda: t0 + 3600 + 600):
        sh._monitor_tick()
    assert sh._learn_of("Sala").t_peak == 20.3 and sh._learn_of("Sala").measuring
    put("sensor.t", "20.0")
    with patch.object(heating.time, "time", lambda: t0 + 3600 + 1200):
        sh._monitor_tick()
    z = sh._learn_of("Sala")
    assert not z.measuring and z.overshoot == 0.8 and z.ramp_down == 0.0, z  # pico 20,3 sobre 19,5; ya no cae por debajo del corte
    # lo aprendido gobierna la decision donde no hay una entidad enlazada
    seen = []
    real = heating.brain.decide
    def spy(zones, plant, params):
        seen.append(zones)
        return real(zones, plant, params)
    cfg = heating.validate_config(_learn_cfg())
    with patch.object(heating.brain, "decide", spy):
        heating.evaluate(cfg, sh._get, t0, PARAMS, sh.learn)
        heating.evaluate(cfg, sh._get, t0, PARAMS, None)
    assert seen[0][0].overshoot == 0.8 and seen[0][0].ramp_up == 1.5 and seen[1][0].overshoot == 0.0, [(s[0].overshoot, s[0].ramp_up) for s in seen]
    # con la entidad enlazada manda la entidad, aunque haya algo aprendido
    put("input_number.ov", "0.2")
    cfg_e = heating.validate_config(_learn_cfg(overshoot="input_number.ov"))
    seen.clear()
    with patch.object(heating.brain, "decide", spy):
        heating.evaluate(cfg_e, sh._get, t0, PARAMS, sh.learn)
    assert seen[0][0].overshoot == 0.2
    # lo aprendido sobrevive a un reinicio
    await sh.async_close()
    sh2 = heating.Shadow(hass)
    await sh2.async_load()
    assert sh2._learn_of("Sala").overshoot == 0.8 and sh2._learn_of("Sala").cycles == 1
    await sh2.async_close()


def test_the_shadow_learns_cycles_and_overshoot_on_its_own():
    asyncio.run(_learning_in_shadow())


async def _learning_guards():
    from unittest.mock import patch

    hass = HomeAssistant(tempfile.mkdtemp())
    sh = heating.Shadow(hass)
    await sh.async_set_config(_learn_cfg(extras={"learning": "input_boolean.aprende"}))
    put = lambda eid, v: hass.states.async_set(eid, v)  # noqa: E731
    put("switch.caldera", "off"); put("sensor.t", "18.0"); put("number.s", "21.0"); put("input_boolean.aprende", "off")
    t0 = 1_800_000_000
    with patch.object(heating.time, "time", lambda: t0):
        sh._demand_changed(_St("off"), _St("on"))
        assert not sh._learn_of("Sala").cycle_active, "con el aprendizaje apagado no se aprende"
        put("input_boolean.aprende", "on")
        sh._demand_changed(_St("unavailable"), _St("on"))
        assert not sh._learn_of("Sala").cycle_active, "un arranque desde «no disponible» no es un ciclo"
        sh._demand_changed(None, _St("on"))
        assert not sh._learn_of("Sala").cycle_active
        sh._demand_changed(_St("on"), _St("on"))
        assert not sh._learn_of("Sala").cycle_active, "sin cambio real no hay ciclo"
        put("sensor.t", "unavailable")
        sh._demand_changed(_St("off"), _St("on"))
        assert not sh._learn_of("Sala").cycle_active, "sin temperatura no se aprende"
        put("sensor.t", "18.0")
        sh._demand_changed(_St("off"), _St("on"))
        assert sh._learn_of("Sala").cycle_active
    # en verano un ciclo empieza cuando la zona esta POR ENCIMA de la consigna
    await sh.async_set_config(_learn_cfg(season="summer"))
    put("sensor.t", "24.0")
    with patch.object(heating.time, "time", lambda: t0):
        sh._demand_changed(_St("off"), _St("on"))
    assert sh._learn_of("Sala").cycle_t0 == 24.0
    # modo apagado: no aprende nada
    off = heating.Shadow(hass)
    await off.async_set_config({"mode": "off"})
    off._demand_changed(_St("off"), _St("on"))
    assert not off.learn
    # sin la entidad de demanda no hay ciclos: el estado lo dice
    await sh.async_set_config({**_learn_cfg(), "roles": {"power": "switch.caldera"}})
    assert sh.learning_status()["can_run"] is False
    await sh.async_close()


def test_learning_guards_ignore_bad_events_and_respect_the_switch():
    asyncio.run(_learning_guards())


async def _import_from_helpers():
    hass = HomeAssistant(tempfile.mkdtemp())
    sh = heating.Shadow(hass)
    zone = {"overshoot": "input_number.ov", "lag": "input_number.lag", "ramp_up": "input_number.ru", "ramp_down": "input_number.rd", "cycles": "input_number.n"}
    await sh.async_set_config(_learn_cfg(**zone))
    for k, v in {"input_number.ov": "0.06", "input_number.lag": "49", "input_number.ru": "0.24", "input_number.rd": "0.19", "input_number.n": "37"}.items():
        hass.states.async_set(k, v)
    st = sh.learning_status()["zones"]["Sala"]
    assert st["helpers"] == {"overshoot": 0.06, "lag_min": 49.0, "ramp_up": 0.24, "ramp_down": 0.19, "cycles": 37.0} and st["uses"]["overshoot"] == "entity"
    done = await sh.async_import_learning()
    z = sh._learn_of("Sala")
    assert done == {"Sala": ["cycles", "lag_min", "overshoot", "ramp_down", "ramp_up"]}, done
    assert (z.overshoot, z.lag_min, z.ramp_up, z.ramp_down, z.cycles) == (0.06, 49.0, 0.24, 0.19, 37), z
    # un helper no disponible no se importa, y un valor fuera de rango se acota
    hass.states.async_set("input_number.ov", "unavailable"); hass.states.async_set("input_number.lag", "999")
    await sh.async_import_learning()
    z = sh._learn_of("Sala")
    assert z.overshoot == 0.06 and z.lag_min == 180.0, z
    await sh.async_close()


def test_learned_values_can_be_imported_from_the_helpers():
    asyncio.run(_import_from_helpers())


def test_stored_learning_is_never_trusted_blindly():
    from custom_components.casa_panel import learning
    z = learning.ZoneLearn.from_dict({"overshoot": 99, "lag_min": "x", "ramp_up": float("nan"), "cycles": -4, "cycle_active": "yes", "measuring": True, "otro": 1})
    assert (z.overshoot, z.lag_min, z.ramp_up, z.cycles, z.cycle_active, z.measuring) == (1.5, 0.0, 0.0, 0, False, True), z
    assert learning.ZoneLearn.from_dict("basura") == learning.ZoneLearn() and learning.ZoneLearn.from_dict(None) == learning.ZoneLearn()


class _Ev:
    """Estado con atributos, como el que llega en un evento de cambio de estado."""

    def __init__(self, state, **attrs):
        self.state, self.attributes = state, attrs


async def _autonomy_in_shadow():
    import datetime as dtm
    from unittest.mock import patch

    from homeassistant.util import dt as dt_util

    hass = HomeAssistant(tempfile.mkdtemp())
    sh = heating.Shadow(hass)
    cfg = {**_learn_cfg(schedule="schedule.s", slope_value=0.6, offset_value=0.0), "curve": {"enabled": True}}  # la autocalibración exige la curva propia activada
    await sh.async_set_config(cfg)
    put = lambda eid, v: hass.states.async_set(eid, v)  # noqa: E731
    put("switch.caldera", "off"); put("sensor.t", "19.0"); put("number.s", "21.0"); put("schedule.s", "on")
    t0 = 1_800_000_000

    # --- error de confort: cada 5 min, una vez ---
    with patch.object(heating.time, "time", lambda: t0):
        sh._monitor_tick()
    assert sh._learn_of("Sala").err_ema == -0.06, sh._learn_of("Sala")           # 0 + 0,03 * (-2 - 0)
    with patch.object(heating.time, "time", lambda: t0 + 60):
        sh._monitor_tick()
    assert sh._learn_of("Sala").err_ema == -0.06, "antes de 5 min no vuelve a medir"
    put("schedule.s", "off")
    with patch.object(heating.time, "time", lambda: t0 + 400):
        sh._monitor_tick()
    assert sh._learn_of("Sala").err_ema == -0.06, "fuera de horario no mide"
    put("schedule.s", "on")

    # --- autocalibración: solo a las 00:07/06:07/12:07/18:07, una vez por franja ---
    sh.learn["Sala"] = learning_zone(err_ema=-0.9)
    def at(h, m):
        return dtm.datetime(2026, 12, 15, h, m, tzinfo=dtm.UTC)
    for h, m, expect in ((9, 7, 0), (12, 8, 0), (12, 7, 1)):
        with patch.object(dt_util, "now", lambda tz=None, _h=h, _m=m: at(_h, _m)), patch.object(heating.time, "time", lambda: t0 + 3600):
            sh._monitor_tick()
        assert sh._learn_of("Sala").adjustments == expect, (h, m, sh._learn_of("Sala"))
    z = sh._learn_of("Sala")
    assert (z.slope, z.offset) == (0.65, 0.5), z   # parte de 0,6 / 0 y sube un paso por tener frío
    assert sh.last_autocal["zones"]["Sala"]["slope"] == [0.6, 0.65]
    with patch.object(dt_util, "now", lambda tz=None: at(12, 7)), patch.object(heating.time, "time", lambda: t0 + 3700):
        sh._monitor_tick()
    assert sh._learn_of("Sala").adjustments == 1, "la misma franja no se calibra dos veces"
    # la curva calibrada gobierna donde no hay entidad enlazada
    seen = []
    real = heating.brain.decide
    def spy(zones, plant, params):
        seen.append(zones); return real(zones, plant, params)
    cfg_v = heating.validate_config(cfg)
    with patch.object(heating.brain, "decide", spy):
        heating.evaluate(cfg_v, sh._get, t0, PARAMS, sh.learn)
    assert (seen[0][0].slope, seen[0][0].offset) == (0.65, 0.5)
    # con las puertas cerradas, no calibra
    sh.learn["Sala"] = learning_zone(err_ema=-0.9)
    await sh.async_set_config({**_learn_cfg(schedule="schedule.s", extras={"curve_autocal": "input_boolean.cal"}), "curve": {"enabled": True}})
    put("input_boolean.cal", "off")
    with patch.object(dt_util, "now", lambda tz=None: at(18, 7)), patch.object(heating.time, "time", lambda: t0 + 99999):
        sh._monitor_tick()
    assert sh._learn_of("Sala").slope is None and sh._learn_of("Sala").adjustments == 0
    # en verano no calibra ni mide el error
    await sh.async_set_config({**_learn_cfg(schedule="schedule.s", season="summer"), "curve": {"enabled": True}})
    with patch.object(dt_util, "now", lambda tz=None: at(0, 7)), patch.object(heating.time, "time", lambda: t0 + 200000):
        sh._monitor_tick()
    assert sh._learn_of("Sala").slope is None
    await sh.async_close()


def learning_zone(**kw):
    from custom_components.casa_panel import learning
    return learning.ZoneLearn(**kw)


def test_the_shadow_measures_comfort_error_and_calibrates_the_curve():
    asyncio.run(_autonomy_in_shadow())


async def _inertia_in_shadow():
    from unittest.mock import patch

    hass = HomeAssistant(tempfile.mkdtemp())
    sh = heating.Shadow(hass)
    await sh.async_set_config(_learn_cfg())
    put = lambda eid, v: hass.states.async_set(eid, v)  # noqa: E731
    put("switch.caldera", "off"); put("sensor.t", "19.0"); put("number.s", "21.0")
    t0 = 1_800_000_000
    # subir la consigna empieza la medición; bajarla o dejarla igual no
    with patch.object(heating.time, "time", lambda: t0):
        sh._setpoint_changed("number.s", _Ev("21"), _Ev("20"))
        sh._setpoint_changed("number.s", _Ev("21"), _Ev("21"))
        sh._setpoint_changed("number.s", _Ev("unavailable"), _Ev("22"))
        sh._setpoint_changed("number.otra", _Ev("20"), _Ev("22"))
        assert not sh._learn_of("Sala").inertia_pending
        sh._setpoint_changed("number.s", _Ev("21"), _Ev("22"))
    z = sh._learn_of("Sala")
    assert z.inertia_pending and z.inertia_t0 == 19.0 and z.inertia_ts0 == t0
    # la zona llega a la consigna (22) tras 90 min y 3 grados: 30 min por grado; media 7/8 con los 600 de partida
    with patch.object(heating.time, "time", lambda: t0):
        put("number.s", "22")  # el oyente real de la consigna también arranca la medición (los avisos @callback son síncronos)
    put("sensor.t", "21.9")
    with patch.object(heating.time, "time", lambda: t0 + 3000):
        sh._monitor_tick()
    assert sh._learn_of("Sala").inertia_pending
    put("sensor.t", "22.0")
    with patch.object(heating.time, "time", lambda: t0 + 5400):
        sh._monitor_tick()
    z = sh._learn_of("Sala")
    assert not z.inertia_pending and z.inertia_hs == round((600 * 7 + round(90 / 3)) / 8) == 529, z
    # un termostato (climate) también sirve como consigna
    hass.states.async_set("climate.sala", "heat", {"temperature": 22.0, "current_temperature": 19.0})
    await sh.async_set_config(_learn_cfg(extras={}))
    sh.cfg["zones"][0].update(setpoint="climate.sala", temp="climate.sala")
    with patch.object(heating.time, "time", lambda: t0):
        sh._setpoint_changed("climate.sala", _Ev("heat", temperature=21.0), _Ev("heat", temperature=22.0))
    assert sh._learn_of("Sala").inertia_pending
    await sh.async_close()


def test_the_shadow_measures_floor_inertia_after_a_setpoint_rise():
    asyncio.run(_inertia_in_shadow())


async def _autonomy_persistence_and_import():
    hass = HomeAssistant(tempfile.mkdtemp())
    sh = heating.Shadow(hass)
    zone = {"err_ema": "input_number.e", "slope": "input_number.sl", "offset": "input_number.of", "inertia": "input_number.i"}
    await sh.async_set_config(_learn_cfg(**zone))
    for k, v in {"input_number.e": "-0.33", "input_number.sl": "0.85", "input_number.of": "1.5", "input_number.i": "420"}.items():
        hass.states.async_set(k, v)
    assert (await sh.async_import_learning()) == {"Sala": ["err_ema", "inertia_hs", "offset", "slope"]}
    z = sh._learn_of("Sala")
    assert (z.err_ema, z.slope, z.offset, z.inertia_hs) == (-0.33, 0.85, 1.5, 420.0), z
    await sh.async_close()
    sh2 = heating.Shadow(hass)
    await sh2.async_load()
    z = sh2._learn_of("Sala")
    assert (z.err_ema, z.slope, z.offset, z.inertia_hs) == (-0.33, 0.85, 1.5, 420.0), "sobrevive a un reinicio"
    await sh2.async_close()


def test_autonomy_values_import_and_survive_a_restart():
    asyncio.run(_autonomy_persistence_and_import())


def test_stored_curve_values_are_bounded():
    from custom_components.casa_panel import learning
    z = learning.ZoneLearn.from_dict({"slope": 9, "offset": -9, "err_ema": 99, "inertia_hs": -5, "adjustments": "x"})
    assert (z.slope, z.offset, z.err_ema, z.inertia_hs, z.adjustments) == (1.2, -3.0, 10.0, 0.0, 0), z
    assert learning.ZoneLearn.from_dict({"slope": None}).slope is None


async def _own_plans_and_settings():
    import datetime as dtm
    from unittest.mock import patch

    hass = HomeAssistant(tempfile.mkdtemp())
    sh = heating.Shadow(hass)
    plan_z = [{"days": [0, 1, 2, 3, 4], "start": "09:00", "end": "17:00"}]
    plan_m = [{"days": [0, 1, 2, 3, 4], "start": "06:00", "end": "22:00"}]
    cfg = {**_learn_cfg(plan=plan_z), "machine_plan": plan_m}
    saved = await sh.async_set_config(cfg)
    assert sh.cfg["zones"][0]["plan"] == plan_z and sh.cfg["machine_plan"] == plan_m
    assert sh.cfg["settings"] == {"learning": True, "occupancy_learning": True, "autocal": True}
    put = lambda eid, v: hass.states.async_set(eid, v)  # noqa: E731
    put("switch.caldera", "off"); put("sensor.t", "19.0"); put("number.s", "21.0")
    mon = dtm.datetime(2026, 12, 14, tzinfo=dtm.UTC)  # lunes
    seen = []
    real = heating.brain.decide
    def spy(zones, plant, params):
        seen.append((zones[0], plant)); return real(zones, plant, params)
    def run(cfg_, hour, minute=0, learn=None):
        seen.clear()
        ts = (mon + dtm.timedelta(hours=hour, minutes=minute)).timestamp()
        with patch.object(heating.brain, "decide", spy):
            heating.evaluate(heating.validate_config(cfg_), sh._get, ts, PARAMS, learn)
        return seen[0]
    # 08:30, antes del horario de la zona: apagada, faltan 30 min y no está «en uso»
    z, plant = run(cfg, 8, 30)
    assert z.mins_to_start == 30 and z.occupied is False and plant.schedule_state == "on" and plant.learning_on and plant.occupancy_learning_on
    # 10:00, dentro: en uso y sin cuenta atrás
    z, _ = run(cfg, 10)
    assert z.occupied is True and z.mins_to_start == brain_no_schedule()
    # 05:00, la máquina aún no debe estar encendida: su horario propio manda
    _, plant = run(cfg, 5)
    assert plant.schedule_state == "off" and plant.mins_to_schedule == 60
    # sábado: ninguna franja
    z, plant = run(cfg, 5 * 24 + 10)
    assert z.occupied is False and plant.schedule_state == "off"
    # sin horario de ningún tipo: siempre en confort y la máquina sin horario
    z, plant = run(_learn_cfg(), 3)
    assert z.occupied is True and plant.schedule_state == "on" and z.mins_to_start == brain_no_schedule()
    # una entidad de horario enlazada manda sobre el horario propio
    put("schedule.zona", "on")
    z, _ = run({**cfg, "zones": [{**cfg["zones"][0], "schedule": "schedule.zona"}]}, 8, 30)
    assert z.occupied is True
    # una entidad «en uso» enlazada manda sobre el horario
    put("binary_sensor.uso", "off")
    z, _ = run({**cfg, "zones": [{**cfg["zones"][0], "occupied": "binary_sensor.uso"}]}, 10)
    assert z.occupied is False
    # los interruptores propios y la entidad enlazada
    z, plant = run({**cfg, "settings": {"learning": False, "occupancy_learning": False}}, 10)
    assert not plant.learning_on and not plant.occupancy_learning_on
    put("input_boolean.ap", "on")
    _, plant = run({**cfg, "settings": {"learning": False}, "extras": {"learning": "input_boolean.ap"}}, 10)
    assert plant.learning_on, "la entidad enlazada manda sobre el ajuste propio"
    # el aprendizaje respeta el ajuste propio y la entidad
    await sh.async_set_config({**cfg, "settings": {"learning": False}})
    assert not sh.learning_enabled()
    await sh.async_set_config({**cfg, "settings": {"learning": False}, "extras": {"learning": "input_boolean.ap"}})
    assert sh.learning_enabled()
    # el horario propio de la zona manda en la autocalibración y en el error de confort
    await sh.async_set_config({**cfg, "curve": {"enabled": True}})
    with patch.object(heating.dt_util, "now", lambda tz=None: (mon + dtm.timedelta(hours=8)).replace(tzinfo=dtm.UTC)):
        assert sh._in_schedule(sh.cfg["zones"][0]) is False
    with patch.object(heating.dt_util, "now", lambda tz=None: (mon + dtm.timedelta(hours=10)).replace(tzinfo=dtm.UTC)):
        assert sh._in_schedule(sh.cfg["zones"][0]) is True
    # el ajuste de autocalibración y de curva propios
    assert sh._gate("curve_autocal") and sh._gate("curve_enabled")
    await sh.async_set_config({**cfg, "settings": {"autocal": False}, "curve": {"enabled": True}})
    assert not sh._gate("curve_autocal")
    await sh.async_set_config({**cfg, "curve": {"enabled": False}})
    assert not sh._gate("curve_enabled")
    await sh.async_close()


def brain_no_schedule():
    return heating.brain.NO_SCHEDULE


def test_own_weekly_plans_and_settings_replace_ha_helpers():
    asyncio.run(_own_plans_and_settings())


def test_invalid_plans_and_settings_are_rejected():
    base = _learn_cfg()
    for bad, reason in (
        ({**base, "settings": {"nope": True}}, "ajuste desconocido"), ({**base, "settings": {"learning": "si"}}, "verdadero o falso"),
        ({**base, "settings": []}, "objeto"), ({**base, "machine_plan": [{"days": [9], "start": "08:00", "end": "09:00"}]}, "días"),
        ({**base, "machine_plan": "x"}, "lista"),
        ({**base, "zones": [{**base["zones"][0], "plan": [{"days": [0], "start": "10:00", "end": "09:00"}]}]}, "anterior"),
    ):
        try:
            heating.validate_config(bad)
        except heating.ConfigError as e:
            assert reason in str(e), (bad, str(e))
        else:
            raise AssertionError(f"debía rechazar {bad!r}")
    ok = heating.validate_config({**base, "zones": [{**base["zones"][0], "plan": [{"days": [3, 1], "start": "7:30", "end": "9:00"}]}]})
    assert ok["zones"][0]["plan"] == [{"days": [1, 3], "start": "07:30", "end": "09:00"}]


def test_a_zone_can_carry_the_id_of_the_thermostat_it_comes_from_without_changing_anything_else():
    """El vínculo zona-termostato es solo un dato: se guarda tal cual y no entra en el cálculo."""
    c = copy.deepcopy(REF)
    base = heating.validate_config(c)
    c["zones"][0]["therm"] = "therm:tmxp7iy001"
    out = heating.validate_config(c)
    assert out["zones"][0]["therm"] == "therm:tmxp7iy001"
    assert {k: v for k, v in out["zones"][0].items() if k != "therm"} == base["zones"][0]
    assert out["zones"][1:] == base["zones"][1:]
    c["zones"][0]["therm"] = ""
    assert "therm" not in heating.validate_config(c)["zones"][0]          # vacío = sin vínculo
    for bad in (5, ["a"], "x" * 81):
        c["zones"][0]["therm"] = bad
        raises(lambda: heating.validate_config(c), "therm")


# ----------------------------------------------------------------------------- previsión del tiempo

def _fc(**kw):
    d = {"t3": -3.0, "t6": -5.0, "tmin": -6.0, "tmax": 4.0, "cloud6": 80.0, "solar6": 0.1, "fetched": NOW - 600.0, "entity": "weather.casa"}
    d.update(kw)
    return d


def _fcast_cfg(use=False, weight=0.5, **over):
    return heating.validate_config(_site_cfg(extras={"weather": "weather.casa"}, forecast={"use": use, "weight": weight}, **over))


def test_forecast_settings_are_validated_and_off_by_default():
    base = heating.validate_config(_site_cfg())
    assert base["forecast"] == {"use": False, "weight": 0.5, "preheat": False, "solar": False}
    ok = _fcast_cfg(use=True, weight=0.8)
    assert ok["forecast"] == {"use": True, "weight": 0.8, "preheat": False, "solar": False} and ok["extras"]["weather"] == "weather.casa"
    raises(lambda: heating.validate_config(_site_cfg(forecast={"use": True})), "entidad de tiempo")        # activarla exige elegir la fuente
    raises(lambda: heating.validate_config(_site_cfg(extras={"weather": "weather.casa"}, forecast={"use": "si"})), "verdadero o falso")
    raises(lambda: heating.validate_config(_site_cfg(extras={"weather": "weather.casa"}, forecast={"weight": 2})), "weight")
    raises(lambda: heating.validate_config(_site_cfg(extras={"weather": "weather.casa"}, forecast={"otro": 1})), "desconocido")
    raises(lambda: heating.validate_config(_site_cfg(forecast=[])), "objeto")
    raises(lambda: heating.validate_config(_site_cfg(extras={"weather": "sensor.no_es_tiempo"})), "weather")  # solo entidades de tiempo


def test_with_the_switch_off_the_forecast_changes_nothing_but_is_shown_for_comparison():
    cfg = _fcast_cfg(use=False)
    plain = heating.evaluate(cfg, fake(_site_states()), NOW, _params_of(cfg))
    seen = heating.evaluate(cfg, fake(_site_states()), NOW, _params_of(cfg), forecast_data=_fc())
    assert seen["would"] == plain["would"] and seen["curve"] == plain["curve"]          # apagada, el cálculo es idéntico
    f = seen["forecast"]
    assert f["available"] and not f["used"] and f["t3"] == -3.0 and f["t6"] == -5.0 and f["age_s"] == 600
    assert f["curve_with"] > f["curve_without"], f                                      # más frío por delante: una curva más alta
    assert f["curve_without"] == plain["curve"]["own"]
    assert plain["forecast"]["available"] is False and plain["forecast"]["curve_with"] is None


def test_with_the_switch_on_the_curve_and_the_three_hour_forecast_use_it():
    seen = {}
    real = brain.decide

    def spy(zones, plant, params):
        seen["t3"] = plant.t_outdoor_3h
        return real(zones, plant, params)

    off, on = _fcast_cfg(use=False), _fcast_cfg(use=True)
    with patch.object(brain, "decide", spy):
        a = heating.evaluate(off, fake(_site_states()), NOW, _params_of(off), forecast_data=_fc())
        assert seen["t3"] is None
        b = heating.evaluate(on, fake(_site_states()), NOW, _params_of(on), forecast_data=_fc())
        assert seen["t3"] == -3.0
        manual = _site_states(**{"sensor.t_man": ("7", {})})
        c = heating.evaluate(heating.validate_config(_site_cfg(extras={"weather": "weather.casa", "outdoor_forecast": "sensor.t_man"}, forecast={"use": True})),
                             fake(manual), NOW, _params_of(on), forecast_data=_fc())
        assert seen["t3"] == 7.0                                                         # la entidad enlazada a mano manda sobre la del tiempo
    assert b["forecast"]["used"] and b["curve"]["own"] == b["forecast"]["curve_with"] and b["curve"]["own"] > a["curve"]["own"]
    assert b["forecast"]["t_curve"] == 0.5 and c["forecast"]["used"]                     # 0,5 · 5 + 0,5 · media(-3, -5) = 0,5
    w0 = heating.validate_config(_site_cfg(extras={"weather": "weather.casa"}, forecast={"use": True, "weight": 0.0}))
    z = heating.evaluate(w0, fake(_site_states()), NOW, _params_of(w0), forecast_data=_fc())
    assert z["curve"]["own"] == z["forecast"]["curve_without"]                           # peso 0: como sin previsión


def test_an_old_or_unusable_forecast_is_ignored():
    on = _fcast_cfg(use=True)
    plain = heating.evaluate(on, fake(_site_states()), NOW, _params_of(on))
    for bad in (_fc(fetched=NOW - 4 * 3600), _fc(t3=None), {}, None):
        r = heating.evaluate(on, fake(_site_states()), NOW, _params_of(on), forecast_data=bad)
        assert not r["forecast"]["used"] and r["curve"] == plain["curve"] and r["would"] == plain["would"], bad


async def _forecast_flow():
    from homeassistant.core import SupportsResponse

    hass = HomeAssistant(tempfile.mkdtemp())
    state = {"items": None, "fail": False, "calls": []}
    start = (int(time.time()) // 3600 + 1) * 3600

    def handler(call):
        state["calls"].append(dict(call.data))
        if state["fail"]:
            raise RuntimeError("el servicio del tiempo no responde")
        items = state["items"] if state["items"] is not None else [
            {"datetime": dt.datetime.fromtimestamp(start + h * 3600, dt.timezone.utc).isoformat(), "temperature": 8.0 - h, "condition": "cloudy"} for h in range(13)]
        return {call.data["entity_id"]: {"forecast": items}}

    hass.services.async_register("weather", "get_forecasts", handler, supports_response=SupportsResponse.ONLY)
    shadow = heating.Shadow(hass)
    cfg = {**REF, "extras": {**REF["extras"], "weather": "weather.casa"}, "forecast": {"use": True, "weight": 0.5}}
    await shadow.async_set_config(cfg)
    for k, v in simple_states().items():
        hass.states.async_set(k, v[0])
    await shadow._forecast_refresh()
    st = shadow.status()["forecast"]
    assert state["calls"][0] == {"entity_id": "weather.casa", "type": "hourly"}
    assert st["entity"] == "weather.casa" and st["use"] and st["error"] is None and st["data"]["t3"] is not None and not st["stale"]
    assert shadow.last["forecast"]["available"] and shadow.last["forecast"]["used"]
    state["fail"] = True                                      # el servicio falla: se avisa, el cerebro sigue y conserva lo último leído
    await shadow._forecast_refresh()
    st = shadow.status()["forecast"]
    assert "no responde" in st["error"] and st["data"] is not None and shadow.last["valid"]
    state["fail"], state["items"] = False, [{"datetime": "x", "temperature": 1}]
    await shadow._forecast_refresh()
    assert "utilizable" in shadow.status()["forecast"]["error"]
    await shadow.async_set_config({**cfg, "extras": {k: v for k, v in cfg["extras"].items() if k != "weather"}, "forecast": {"use": False, "weight": 0.5}})
    assert shadow.status()["forecast"]["data"] is None and shadow.status()["forecast"]["entity"] is None      # quitar la entidad la olvida
    await shadow.async_close()


def test_the_forecast_is_read_with_the_weather_service_and_failures_do_not_stop_the_brain():
    asyncio.run(_forecast_flow())


# ----------------------------------------------------------------------------- precalentado con previsión, sol por orientación y ahorro

SUN_S = [[20.0, 180.0, 1.0]] * 6            # sol de cara al sur y cielo despejado, seis horas seguidas


def _pre_cfg(preheat=True, solar=False, orientation="S", glazing=None, **fc):
    zone = {"name": "Salón", "temp": "sensor.t", "setpoint": "number.c", "orientation": orientation}
    if glazing:
        zone["glazing"] = glazing
    return heating.validate_config(_site_cfg(extras={"weather": "weather.casa"}, zones=[zone], forecast={"use": False, "preheat": preheat, "solar": solar, **fc}))


def _lag_seen(cfg, fc, lag=60.0):
    """Adelanto de precalentado con el que decide el cerebro."""
    from custom_components.casa_panel import learning

    seen = {}
    real = brain.decide

    def spy(zones, plant, params):
        seen["lag"] = zones[0].lag_min
        return real(zones, plant, params)

    learned = {"Salón": learning.ZoneLearn(lag_min=lag)}
    with patch.object(brain, "decide", spy):
        res = heating.evaluate(cfg, fake(_site_states()), NOW, _params_of(cfg), learned, forecast_data=fc)
    return seen["lag"], res


def test_zone_orientation_and_glazing_are_validated():
    ok = _pre_cfg(orientation="SO", glazing="large")
    assert ok["zones"][0]["orientation"] == "SO" and ok["zones"][0]["glazing"] == "large"
    raises(lambda: _pre_cfg(orientation="arriba"), "orientation")
    raises(lambda: _pre_cfg(glazing="enorme"), "glazing")
    raises(lambda: heating.validate_config(_site_cfg(forecast={"preheat": True})), "entidad de tiempo")           # sin fuente no se puede activar
    raises(lambda: _pre_cfg(preheat=False, solar=True), "activa antes")                                          # el sol solo ajusta el precalentado
    raises(lambda: _pre_cfg(preheat="si"), "verdadero o falso")
    assert heating.validate_config(_site_cfg(extras={"energy_meter": "sensor.contador"}))["extras"]["energy_meter"] == "sensor.contador"
    raises(lambda: heating.validate_config(_site_cfg(extras={"energy_meter": "light.x"})), "energy_meter")


def test_the_preheat_lag_is_only_changed_when_the_switch_is_on():
    colder = _fc(t3=-3.0, t6=-5.0, sun_hours=SUN_S)
    lag_off, res = _lag_seen(_pre_cfg(preheat=False), colder)
    assert lag_off == 60.0
    z = res["forecast"]["zones"][0]                                   # aun apagado se enseña lo que cambiaría
    assert z["lag"] == 60.0 and z["factor_temp"] > 1 and z["lag_with"] > 60.0 and z["factor"] == 1.0
    lag_on, res = _lag_seen(_pre_cfg(preheat=True), colder)
    assert lag_on > 60.0 and res["forecast"]["preheat"] and res["forecast"]["active"] and res["forecast"]["zones"][0]["factor"] == z["factor_temp"]
    warmer = _fc(t3=12.0, t6=14.0, sun_hours=SUN_S)
    assert _lag_seen(_pre_cfg(preheat=True), warmer)[0] < 60.0        # más calor por delante: se puede empezar más tarde
    assert _lag_seen(_pre_cfg(preheat=True), _fc(fetched=NOW - 4 * 3600))[0] == 60.0   # previsión vieja: no se toca
    assert _lag_seen(_pre_cfg(preheat=True), None)[0] == 60.0


def test_sun_through_the_windows_shortens_the_preheat_only_where_it_shines():
    fc = _fc(t3=5.0, t6=5.0, sun_hours=SUN_S)
    no_sun, _ = _lag_seen(_pre_cfg(preheat=True, solar=False), fc)
    south, res_s = _lag_seen(_pre_cfg(preheat=True, solar=True, orientation="S"), fc)
    north, res_n = _lag_seen(_pre_cfg(preheat=True, solar=True, orientation="N"), fc)
    assert south < no_sun and north == no_sun, (south, north, no_sun)
    assert res_s["forecast"]["zones"][0]["sun"] > 0.5 and res_n["forecast"]["zones"][0]["sun"] == 0
    assert res_s["forecast"]["solar"] and not _lag_seen(_pre_cfg(preheat=True, solar=False), fc)[1]["forecast"]["solar"]
    assert _lag_seen(_pre_cfg(preheat=True, solar=True, orientation=""), fc)[0] == no_sun   # sin orientación: sin efecto del sol


def test_a_zone_that_has_not_learned_a_lag_is_not_invented_one():
    assert _lag_seen(_pre_cfg(preheat=True, solar=True), _fc(t3=-3.0, t6=-5.0, sun_hours=SUN_S), lag=0.0)[0] == 0.0


def _meter_cfg(**fc):
    return {**_site_cfg(extras={"weather": "weather.casa", "energy_meter": "sensor.contador"}), "forecast": {"use": False, **fc}}


async def _savings_flow():
    hass = HomeAssistant(tempfile.mkdtemp())
    shadow = heating.Shadow(hass)
    await shadow.async_set_config(_meter_cfg())
    for k, v in _site_states().items():
        hass.states.async_set(k, v[0])
    res = {"forecast": {"active": False}}
    day = 1_800_000_000.0 - (1_800_000_000 % 86400) + 6 * 3600       # 06:00 UTC: dentro del mismo día local en la mayoría de zonas
    hass.states.async_set("sensor.contador", "100", {"unit_of_measurement": "kWh"})
    shadow._savings_sample(res, day)
    assert shadow.savings_status()["error"] is None and shadow.savings["day"] is not None
    hass.states.async_set("sensor.contador", "112500", {"unit_of_measurement": "Wh"})     # los Wh se convierten a kWh
    shadow._savings_sample(res, day + 600)
    assert shadow.savings["last_kwh"] == 112.5
    hass.states.async_set("sensor.contador", "5", {"unit_of_measurement": "°C"})
    shadow._savings_sample(res, day + 1200)
    assert "no da la energía" in shadow.savings_status()["error"] and shadow.savings["last_kwh"] == 112.5   # unidad rara: no se anota
    hass.states.async_set("sensor.contador", "unavailable")
    shadow._savings_sample(res, day + 1800)
    assert "no está disponible" in shadow.savings_status()["error"]
    data = shadow._data()
    assert data["savings"] is shadow.savings and "savings" in shadow.status()
    other = heating.Shadow(hass)                                     # lo medido sobrevive a un reinicio
    other.savings = __import__("custom_components.casa_panel.savings", fromlist=["load"]).load(__import__("json").loads(__import__("json").dumps(data["savings"])))
    assert other.savings["last_kwh"] == 112.5
    assert "sensor.contador" not in shadow._entities() and "weather.casa" in shadow._entities()   # el contador se lee en cada ciclo, no se escucha
    await shadow.async_set_config(_site_cfg())                      # sin contador enlazado no se mide nada
    shadow._savings_sample(res, day + 2400)
    assert shadow.savings_status()["error"] is None and shadow.savings["last_ts"] == day + 600
    await shadow.async_close()


def test_the_energy_meter_is_read_each_cycle_and_survives_a_restart():
    asyncio.run(_savings_flow())


# ----------------------------------------------------------------------------- modelo térmico por habitación

def _trained_model(a=0.05, b=0.045, t_out=7.0, days=60):
    from custom_components.casa_panel import model as tm
    import importlib.util as iu
    spec = iu.spec_from_file_location("model_tests", Path(__file__).parent / "test_model.py")
    mod = iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    m = tm.new("floor")
    mod.simulate(m, a, b, days=days, t_out=t_out, swing=0.4)
    assert tm.confident(m, t_out)
    return m


def _model_cfg(**kw):
    model = {"learn": True, "use": True, "preheat": False}
    model.update(kw.pop("model", {}))
    zone = {"name": "Salón", "temp": "sensor.t", "setpoint": "number.c", "use_model": kw.pop("use_model", True)}
    return heating.validate_config(_site_cfg(zones=[zone], model=model, **kw))


def test_model_settings_are_validated_and_learning_never_decides_by_default():
    base = heating.validate_config(_site_cfg())
    assert base["model"] == {"learn": True, "use": False, "preheat": False}
    ok = _model_cfg()
    assert ok["model"]["use"] and ok["zones"][0]["use_model"] is True
    raises(lambda: heating.validate_config(_site_cfg(model={"use": "si"})), "verdadero o falso")
    raises(lambda: heating.validate_config(_site_cfg(model={"otro": True})), "desconocido")
    raises(lambda: heating.validate_config(_site_cfg(model=[])), "objeto")
    raises(lambda: heating.validate_config(_site_cfg(model={"learn": False, "use": True})), "aprendiendo")
    raises(lambda: heating.validate_config(_site_cfg(roles={"power": "switch.m", "supply_setpoint": "number.s"}, model={"use": True})), "Máquina")   # sin la exterior ya falla el perfil
    z = {"name": "Salón", "temp": "sensor.t", "setpoint": "number.c"}
    raises(lambda: heating.validate_config(_site_cfg(zones=[{**z, "emitter": "bomba"}])), "emitter")
    raises(lambda: heating.validate_config(_site_cfg(zones=[{**z, "use_model": "si"}])), "use_model")
    assert heating.validate_config(_site_cfg(zones=[{**z, "emitter": "radiator"}]))["zones"][0]["emitter"] == "radiator"


def test_with_the_model_off_or_unproven_the_decision_is_identical():
    states = _site_states(**{"sensor.e": ("7", {})})
    off = heating.validate_config(_site_cfg())
    plain = heating.evaluate(off, fake(states), NOW, _params_of(off))
    trained = _trained_model()
    seen = heating.evaluate(off, fake(states), NOW, _params_of(off), model_states={"Salón": trained})
    assert seen["would"] == plain["would"] and seen["curve"] == plain["curve"]
    z = seen["model"]["zones"][0]
    assert z["confident"] and z["min_supply"] is not None and not z["using_supply"] and not seen["model"]["active"]
    on = _model_cfg()
    fresh = heating.evaluate(on, fake(states), NOW, _params_of(on), model_states={})       # sin historia no se fía: sigue la curva
    assert not fresh["model"]["zones"][0]["confident"] and not fresh["model"]["active"] and fresh["curve"] == plain["curve"]
    no_zone = _model_cfg(use_model=False)                                                    # la habitación no lo ha activado
    r = heating.evaluate(no_zone, fake(states), NOW, _params_of(no_zone), model_states={"Salón": trained})
    assert not r["model"]["zones"][0]["using_supply"] and r["curve"] == plain["curve"]
    asleep = heating.validate_config(_site_cfg(model={"learn": False}))
    assert heating.evaluate(asleep, fake(states), NOW, _params_of(asleep), model_states={"Salón": trained})["model"]["zones"] == []


def test_the_model_commands_the_supply_only_with_every_switch_on_and_a_proven_room():
    states = _site_states(**{"sensor.e": ("7", {})})
    trained = _trained_model()
    on = _model_cfg()
    base = heating.validate_config(_site_cfg())
    plain = heating.evaluate(base, fake(states), NOW, _params_of(base))
    r = heating.evaluate(on, fake(states), NOW, _params_of(on), model_states={"Salón": trained})
    z = r["model"]["zones"][0]
    assert z["using_supply"] and r["model"]["active"] and z["min_supply"] is not None
    want = max(28.0, min(45.0, round(z["min_supply"] * 2) / 2))                                # el mismo recorte de la curva
    assert r["curve"]["own"] == want, (r["curve"], z)
    assert r["curve"]["own"] != plain["curve"]["own"] and z["curve"] == plain["curve"]["own"], "la curva de la zona se sigue enseñando al lado"
    # en verano el modelo no manda: solo sabe calentar
    summer = heating.validate_config(_site_cfg(season="summer", zones=[{"name": "Salón", "temp": "sensor.t", "setpoint": "number.c", "use_model": True}],
                                               model={"use": True}))
    s = heating.evaluate(summer, fake(states), NOW, _params_of(summer), model_states={"Salón": trained})
    assert not s["model"]["zones"][0]["using_supply"]
    # una habitación que ya está en su consigna no pide: el modelo no sube la impulsión de las demás
    warm = _site_states(**{"sensor.e": ("7", {}), "sensor.t": ("21.5", {})})
    w = heating.evaluate(on, fake(warm), NOW, _params_of(on), model_states={"Salón": trained})
    assert w["curve"]["own"] == 28.0, w["curve"]


def test_the_model_can_set_the_preheat_lead_but_only_when_asked():
    states = _site_states(**{"sensor.e": ("7", {})})
    trained = _trained_model()
    lags = {}
    real = brain.decide

    def spy(zones, plant, params):
        lags["lag"] = zones[0].lag_min
        return real(zones, plant, params)

    off, on = _model_cfg(model={"use": False}), _model_cfg(model={"use": False, "preheat": True})
    with patch.object(brain, "decide", spy):
        a = heating.evaluate(off, fake(states), NOW, _params_of(off), model_states={"Salón": trained})
        assert lags["lag"] == 0.0 and not a["model"]["zones"][0]["using_lag"]
        b = heating.evaluate(on, fake(states), NOW, _params_of(on), model_states={"Salón": trained})
    z = b["model"]["zones"][0]
    assert z["using_lag"] and z["lag_model"] is not None and lags["lag"] == z["lag_model"] and 0 <= lags["lag"] <= 180


async def _model_flow():
    hass = HomeAssistant(tempfile.mkdtemp())
    shadow = heating.Shadow(hass)
    await shadow.async_set_config(_site_cfg())
    for k, v in _site_states(**{"switch.m": ("on", {})}).items():
        hass.states.async_set(k, v[0])
    shadow.run_once()
    assert shadow.last["valid"] and "Salón" in shadow.models and shadow.models["Salón"]["last"] is not None
    assert shadow.status()["model"]["zones"]["Salón"]["emitter"] in ("unknown", "floor", "radiator")
    import json as _json
    _json.dumps(shadow._data())                                                             # lo que se guarda es JSON
    await shadow._store.async_save(shadow._data())
    await shadow.async_close()
    again = heating.Shadow(hass)
    await again.async_load()
    assert again.models["Salón"]["last"] == shadow.models["Salón"]["last"]                    # lo aprendido sobrevive a un reinicio
    await again.async_close()
    summer = heating.Shadow(HomeAssistant(tempfile.mkdtemp()))
    await summer.async_set_config(_site_cfg(season="summer"))
    for k, v in _site_states().items():
        summer.hass.states.async_set(k, v[0])
    summer.run_once()
    assert summer.models == {}, "en verano no se aprende el modelo de calefacción"
    await summer.async_close()
    asleep = heating.Shadow(HomeAssistant(tempfile.mkdtemp()))
    await asleep.async_set_config(_site_cfg(model={"learn": False}))
    for k, v in _site_states().items():
        asleep.hass.states.async_set(k, v[0])
    asleep.run_once()
    assert asleep.models == {}
    await asleep.async_close()


def test_the_shadow_learns_each_room_saves_it_and_never_in_summer_or_when_switched_off():
    asyncio.run(_model_flow())


def _cop_cfg(**roles):
    c = _site_cfg()
    c["roles"] = {**c["roles"], "thermal_power": "sensor.th", "electrical_power": "sensor.el", **roles}
    return c


async def _cop_flow():
    import json as _json
    hass = HomeAssistant(tempfile.mkdtemp())
    shadow = heating.Shadow(hass)
    await shadow.async_set_config(_cop_cfg())
    for k, v in _site_states(**{"switch.m": ("on", {})}).items():
        hass.states.async_set(k, v[0])
    hass.states.async_set("sensor.th", "3.0", {"unit_of_measurement": "kW"})
    hass.states.async_set("sensor.el", "1000", {"unit_of_measurement": "W"})
    shadow.run_once()
    res, t0 = shadow.last, 1_800_000_000.0
    for i in range(241):                                       # dos horas de lecturas cada 30 s
        shadow._cop_sample(res, t0 + i * 30)
    c = shadow.status()["cop"]
    assert c["linked"] and c["error"] is None and c["now"] == 3.0, c
    assert c["today"]["cop"] == 3.0 and c["today"]["th"] == 6.0 and c["today"]["el"] == 2.0, c["today"]
    assert "sensor.th" not in shadow._entities() and "sensor.el" not in shadow._entities(), "las potencias se leen, no se escuchan"
    assert "switch.m" in shadow._entities()
    hass.states.async_set("sensor.el", "1000", {"unit_of_measurement": "kWh"})
    shadow._cop_sample(res, t0 + 9000)
    assert "no da la potencia" in shadow.status()["cop"]["error"] and shadow.status()["cop"]["now"] is None
    hass.states.async_set("sensor.el", "1000", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.th", "unavailable")
    shadow._cop_sample(res, t0 + 9030)
    assert "no está disponible" in shadow.status()["cop"]["error"]
    hass.states.async_set("sensor.th", "3.0", {"unit_of_measurement": "kW"})
    shadow._cop_sample(res, t0 + 9060)
    assert shadow.status()["cop"]["error"] is None and shadow.status()["cop"]["now"] == 3.0
    _json.dumps(shadow._data())
    await shadow._store.async_save(shadow._data())
    await shadow.async_close()
    again = heating.Shadow(hass)
    await again.async_load()
    ac = again.status()["cop"]       # al recargar, el primer ciclo con la hora real cierra el día de prueba (que es del futuro): sigue estando
    assert sum(d["el"] for d in ac["days"]) + (ac["today"]["el"] if ac["today"] else 0) == 2.0, "el COP acumulado sobrevive a un reinicio"
    await again.async_close()
    plain = heating.Shadow(HomeAssistant(tempfile.mkdtemp()))
    await plain.async_set_config(_site_cfg())
    for k, v in _site_states().items():
        plain.hass.states.async_set(k, v[0])
    plain.run_once()
    pc = plain.status()["cop"]
    assert pc["linked"] is False and pc["today"] is None and pc["error"] is None
    await plain.async_close()


def test_the_cop_is_measured_from_the_two_power_sensors_and_never_listened_to():
    asyncio.run(_cop_flow())
    from custom_components.casa_panel import profile as _p
    assert _p.capabilities({"modes": ["heat"]}, {"roles": {"thermal_power": "sensor.a"}})["cop"] is False
    assert _p.capabilities({"modes": ["heat"]}, {"roles": {"thermal_power": "sensor.a", "electrical_power": "sensor.b"}})["cop"] is True
    ok = heating.validate_config(_cop_cfg())
    assert ok["roles"]["thermal_power"] == "sensor.th"
    raises(lambda: heating.validate_config(_cop_cfg(thermal_power="switch.x")), "debe ser de tipo")


if __name__ == "__main__":
    import sys

    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, str(e)[:1200])
    sys.exit(1 if fails else 0)
