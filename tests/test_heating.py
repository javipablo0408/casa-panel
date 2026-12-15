"""Modo sombra de la calefacción: configuración, lectura de entidades, comparación y, sobre todo, que no escribe nunca.

Necesita `homeassistant` instalado (usa un Home Assistant de pruebas en memoria). Se ejecuta con
`python tests/test_heating.py` o con pytest.
"""
from __future__ import annotations

import asyncio
import copy
import importlib.util
import random
import re
import tempfile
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
    for banned in (r"\.services\b", r"\basync_call\(", r"\bservice_call\b", r"turn_on", r"turn_off", r"set_value", r"async_set\("):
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


def test_config_and_counters_survive_a_restart():
    asyncio.run(_persistence())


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
