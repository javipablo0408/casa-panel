"""Prueba dorada: `brain.py` contra las plantillas originales ejecutadas por Home Assistant.

Se leen las automatizaciones reales (tests/fixtures), se renderizan sus `variables:` y condiciones con el motor
de plantillas de HA sobre cientos de escenarios aleatorios (con semilla fija), y se compara cada valor con lo
que calcula el cerebro en Python con los parámetros del perfil de la Haier. Cualquier diferencia falla la prueba.

Se ejecuta con `python tests/test_brain_golden.py` (hace falta `homeassistant` instalado) o con pytest.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import math
import random
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

import yaml

import homeassistant  # noqa: F401
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util

from custom_components.casa_panel import brain, profile
from custom_components.casa_panel.brain import fnum

FIX = Path(__file__).parent / "fixtures"
NOW = dt.datetime(2026, 12, 15, 9, 30, tzinfo=dt.UTC)
NOW_TS = NOW.timestamp()

_cerebro = yaml.safe_load((FIX / "calefaccion_cerebro.yaml").read_text(encoding="utf-8"))
_curva = yaml.safe_load((FIX / "cerebro_curva_impulsion.yaml").read_text(encoding="utf-8"))
_auto = next(a for a in _cerebro["automation"] if a["alias"] == "Calefaccion · Cerebro termico")
_cycle = _auto["actions"][0]["choose"][1]["sequence"]            # rama «Ciclo normal»
BLOCKS = [s["variables"] for s in _cycle if "variables" in s]
_start_if = [s for s in _cycle if "if" in s][1]                   # arranque / paro de la Haier
START_COND = _start_if["if"][0]["value_template"]
BLOCK_COND = _start_if["else"][1]["if"][0]["value_template"]      # bloquear rearranque
CURVE_TPL = _curva["template"][0]["sensor"][0]["state"]

ZONES = {"z1": "schedule.horario_calefaccion_showroom", "z2": "schedule.horario_calefaccion_bano"}
AERO = "schedule.horario_calefaccion_on_off_aerotermi"
CURVE_SENSOR = "sensor.consigna_impulsion_calculada"


def scenario(rng: random.Random) -> dict:
    """Un estado completo de la instalación, con valores no disponibles y casos límite incluidos."""
    def maybe(v, p=0.04, bad="unavailable"):
        return bad if rng.random() < p else v

    def onoff():
        return rng.choice(["on", "off"])

    s: dict = {"winter": rng.random() < 0.75}
    for z in ZONES:
        cons = round(rng.uniform(17, 25) * 2) / 2
        ov = round(rng.uniform(0, 2.0), 2)
        r = rng.random()
        if r < 0.15:      # casos límite: justo en la consigna o en el borde de la histéresis
            temp = cons + rng.choice([0, -0.3, 0.3, -ov, ov, -1.5, 1.5, -1.51])
        else:
            temp = rng.uniform(14, 26)
        s[z] = {
            "temp": maybe(str(round(temp, 2))), "cons": maybe(str(cons)),
            "ov": maybe(str(rng.choice([0, 0.05, 0.06, ov])), 0.05, "unknown"), "lag": maybe(str(rng.choice([0, 0, 5, 40, 90, 179, 200, 250])), 0.05, "unknown"),
            "occ": onoff(), "sched": onoff(), "next": (NOW + dt.timedelta(minutes=rng.randint(1, 500))).isoformat() if rng.random() < 0.75 else None,
            "slope": str(round(rng.randrange(6, 25) * 0.05, 2)), "offset": str(rng.randrange(-6, 7) * 0.5),
            "ramp": str(rng.choice([0, 0.1, 0.24, 0.25, 0.5, 2])), "cycle": onoff(),
        }
    s["aero"] = {"state": onoff(), "next": (NOW + dt.timedelta(minutes=rng.randint(1, 400))).isoformat() if rng.random() < 0.8 else None}
    s["flags"] = {k: onoff() for k in ("learn", "occ_learn", "block", "curve", "l2", "machine")}
    s["t_dep"] = maybe(str(round(rng.uniform(5, 60), 1)), 0.03)
    s["tao"] = maybe(str(round(rng.uniform(-20, 45), 1)), 0.03, "unknown")
    s["tao3h"] = "unknown" if rng.random() < 0.25 else str(round(rng.uniform(-6, 6) + (float(s["tao"]) if s["tao"] not in ("unknown", "unavailable") else 10), 1))
    s["applied"] = str(round(rng.uniform(25, 50) * 2) / 2)
    s["applied_ts"] = "0" if rng.random() < 0.2 else str(int(NOW_TS - rng.uniform(0, 4000)))
    s["trigger"] = rng.choice(["monitor_continuo", "monitor_continuo", "marcha_l2"])
    s["g"] = str(round(rng.randrange(0, 31) * 0.1, 1))
    s["boost"] = str(rng.randrange(0, 11) * 0.5)
    s["lim"] = {"min_inv": str(rng.randrange(40, 81) * 0.5), "max_inv": str(rng.randrange(60, 111) * 0.5),
                "min_ver": str(rng.randrange(10, 37) * 0.5), "max_ver": str(rng.randrange(28, 49) * 0.5)}
    s["curve_unavailable"] = rng.random() < 0.08
    return s


def load_states(hass, s: dict, curve_state: str | None) -> None:
    put = hass.states.async_set
    put("input_boolean.modo_invierno", "on" if s["winter"] else "off")
    f = s["flags"]
    put("input_boolean.aprendizaje_termico_activo", f["learn"])
    put("input_boolean.aprendizaje_ocupacion_activo", f["occ_learn"])
    put("input_boolean.haier_bloqueo_arranque", f["block"])
    put("input_boolean.curva_impulsion_activa", f["curve"])
    put("switch.0x70d07efffe6efa17_l2", f["l2"])
    put("switch.haier_r290_on_off_control", f["machine"])
    put(AERO, s["aero"]["state"], {"next_event": s["aero"]["next"]} if s["aero"]["next"] else {})
    for z, sched in ZONES.items():
        d, n = s[z], z[1]
        put(sched, d["sched"], {"next_event": d["next"]} if d["next"] else {})
        put(f"binary_sensor.{z}_en_uso", d["occ"])
        put(f"input_number.{z}_overshoot_c", d["ov"])
        put(f"input_number.{z}_lag_preheat_min", d["lag"])
        put(f"sensor.modbus_roth_{z}_temperatura_actual", d["temp"])
        put(f"number.modbus_roth_{z}_setpoint", d["cons"])
        put(f"input_number.curva_slope_{z}", d["slope"])
        put(f"input_number.curva_offset_{z}", d["offset"])
        put(f"input_number.{z}_rampa_subida_cph", d["ramp"])
        put(f"input_boolean.{z}_ciclo_aprendizaje", d["cycle"])
    put("sensor.haier_r290_temp_deposito_inercia_volano", s["t_dep"])
    put("sensor.haier_r290_temp_entrada_agua_twi", "30")
    put("sensor.haier_r290_temp_salida_agua_two", "35")
    put("sensor.haier_r290_temp_exterior_tao", s["tao"])
    put("sensor.t_ext_prevista_3h", s["tao3h"])
    put("input_number.consigna_impulsion_aplicada", s["applied"])
    put("input_number.consigna_impulsion_ts", s["applied_ts"])
    put("input_number.curva_gain", s["g"])
    put("input_number.curva_boost_fase", s["boost"])
    put("input_number.curva_min_invierno", s["lim"]["min_inv"])
    put("input_number.curva_max_invierno", s["lim"]["max_inv"])
    put("input_number.curva_min_verano", s["lim"]["min_ver"])
    put("input_number.curva_max_verano", s["lim"]["max_ver"])
    if curve_state is not None:
        put(CURVE_SENSOR, curve_state)


def brain_inputs(s: dict, curve_state: str):
    """Lo que haría el adaptador: pasar las lecturas de HA al cerebro con los mismos valores por defecto que las plantillas."""
    zones, zones_curve = [], []
    for z in ZONES:
        d = s[z]
        nxt = dt.datetime.fromisoformat(d["next"]).timestamp() if d["next"] else None
        base = dict(name=z, temp=fnum(d["temp"], brain.D_TEMP), setpoint=fnum(d["cons"], brain.D_SETPOINT),
                    overshoot=fnum(d["ov"], 0), lag_min=fnum(d["lag"], 0), occupied=d["occ"] == "on", learning_cycle=d["cycle"] == "on",
                    ramp_up=fnum(d["ramp"], 0), slope=fnum(d["slope"], 0.6), offset=fnum(d["offset"], 0))
        zones.append(brain.Zone(**base, mins_to_start=brain.minutes_to_next(d["sched"], nxt, NOW_TS)))
        zones_curve.append(brain.Zone(**base))
    f = s["flags"]
    aero_next = dt.datetime.fromisoformat(s["aero"]["next"]).timestamp() if s["aero"]["next"] else None
    curve_ok = f["curve"] == "on" and curve_state not in ("unknown", "unavailable")
    plant = brain.Plant(
        winter=s["winter"], machine_on=f["machine"] == "on", block_active=f["block"] == "on", zone_call_on=f["l2"] == "on",
        learning_on=f["learn"] == "on", occupancy_learning_on=f["occ_learn"] == "on", schedule_state=s["aero"]["state"],
        mins_to_schedule=brain.minutes_to_next(s["aero"]["state"], aero_next, NOW_TS),
        t_buffer=fnum(s["t_dep"], brain.D_BUFFER), t_outdoor=fnum(s["tao"], brain.D_OUTDOOR),
        t_outdoor_3h=None if s["tao3h"] in ("unknown", "unavailable") else fnum(s["tao3h"], None),
        curve_value=fnum(curve_state, 35.0) if curve_ok else None,
        applied_supply=fnum(s["applied"], brain.D_APPLIED), applied_ts=fnum(s["applied_ts"], 0), now_ts=NOW_TS,
        force_write=s["trigger"] == "marcha_l2",
    )
    site = brain.CurveSite(gain=fnum(s["g"], 1), boost=fnum(s["boost"], 2), min_winter=fnum(s["lim"]["min_inv"], 28), max_winter=fnum(s["lim"]["max_inv"], 45),
                           min_summer=fnum(s["lim"]["min_ver"], 12), max_summer=fnum(s["lim"]["max_ver"], 18))
    return zones, zones_curve, plant, site


def same(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b) and isinstance(a, bool) == isinstance(b, bool)
    return math.isclose(float(a), float(b), abs_tol=1e-9)


async def run_golden(params: brain.Params, n: int = 500, seed: int = 20261215):
    """Devuelve (valores comparados, discrepancias)."""
    hass = HomeAssistant(tempfile.mkdtemp())
    curve_t = Template(CURVE_TPL, hass)
    block_ts = [{k: Template(str(v), hass) for k, v in b.items()} for b in BLOCKS]
    start_t, block_t = Template(START_COND, hass), Template(BLOCK_COND, hass)
    rng = random.Random(seed)
    compared, bad = 0, []
    with patch.object(dt_util, "utcnow", lambda: NOW), patch.object(dt_util, "now", lambda time_zone=None: NOW):
        for i in range(n):
            s = scenario(rng)
            # 1) Curva de impulsión: la plantilla vs flow_temperature()
            load_states(hass, s, None)
            curve_val = curve_t.async_render(parse_result=True)
            zones, zones_curve, plant, site = brain_inputs(s, str(curve_val))
            mine = brain.flow_temperature(zones_curve, s["winter"], fnum(s["tao"], brain.D_OUTDOOR), site, params)
            compared += 1
            if not same(curve_val, mine):
                bad.append((i, "curva", curve_val, mine))
            # 2) Cerebro: el sensor de la curva puede no estar disponible
            curve_state = "unavailable" if s["curve_unavailable"] else str(curve_val)
            load_states(hass, s, curve_state)
            zones, _zc, plant, _site = brain_inputs(s, curve_state)
            d = brain.decide(zones, plant, params)
            var = {"trigger": {"id": s["trigger"]}}
            for block in block_ts:
                for name, t in block.items():
                    var[name] = t.async_render(var, parse_result=True)
            want = {"precalentar_ventana": d.precalentar_ventana, "horario_ok": d.horario_ok, "demanda_activa": d.demanda_activa,
                    "demanda_peso": d.demanda_peso, "demanda_urgente": d.demanda_urgente, "deposito_pide_arranque": d.deposito_pide_arranque,
                    "deposito_dentro_de_ciclo": d.deposito_dentro_de_ciclo, "dep_ok_espera": d.dep_ok_espera, "delta_cop": d.delta_cop,
                    "margen_extra": d.margen_extra, "margen_espera": d.margen_espera, "final_imp": d.final_imp,
                    "puede_escribir_consigna": d.puede_escribir_consigna, "demand_limit": d.demand_limit,
                    "mins_a_aero": plant.mins_to_schedule}
            for z, r in zip(ZONES, d.zones):
                want.update({f"{z}_ov": r.overshoot, f"{z}_lag": r.lag_min, f"mins_a_{z}": zones[int(z[1]) - 1].mins_to_start, f"{z}_en_uso": r.in_use,
                             f"{z}_pide_calor_raw": r.wants_heat_raw, f"{z}_pide_frio_raw": r.wants_cool_raw, f"{z}_deficit": r.deficit,
                             f"{z}_urgente": r.urgent, f"{z}_pide": r.asks})
            for name, mine_v in want.items():
                compared += 1
                if not same(var[name], mine_v):
                    bad.append((i, name, var[name], mine_v))
            # 3) Las condiciones de las acciones (arrancar la máquina y bloquear el rearranque)
            starts = start_t.async_render(var, parse_result=True)
            compared += 1
            if not same(starts, d.machine_on):
                bad.append((i, "arrancar", starts, d.machine_on))
            # «Bloquear rearranque» solo se evalúa en la rama «else» (cuando la máquina NO arranca).
            blocks = bool(block_t.async_render(var, parse_result=True)) and not starts
            compared += 1
            if not same(blocks, d.block_restart):
                bad.append((i, "bloquear_rearranque", blocks, d.block_restart))
    return compared, bad


def _run(params: brain.Params, n: int = 500):
    return asyncio.run(run_golden(params, n))


def test_brain_matches_the_original_templates_with_the_haier_profile():
    params = profile.params_from_profile(profile.load("haier_r290"))
    compared, bad = _run(params)
    assert not bad, f"{len(bad)} discrepancias de {compared}; primeras: {bad[:6]}"
    assert compared >= 18000, compared


def test_the_golden_harness_really_detects_differences():
    """Si se cambia un umbral de la máquina, la prueba tiene que fallar: si no, no estaría comprobando nada."""
    for wrong in (brain.Params(buffer_start_winter=26.0), brain.Params(write_interval_s=600.0), brain.Params(urgent_deficit=1.4),
                  brain.Params(demand_steps=((0.3, 30), (1.0, 40), (2.0, 55)))):
        _compared, bad = _run(wrong, 250)
        assert bad, f"no detectó el cambio {wrong}"


if __name__ == "__main__":
    import sys

    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, str(e)[:1500])
    sys.exit(1 if fails else 0)
