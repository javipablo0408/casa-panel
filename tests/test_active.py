"""Modo activo de la calefacción: lo único que escribe en la máquina. Reglas puras y un Home Assistant de pruebas con un
servicio de escritura simulado. Se ejecuta con `python tests/test_active.py` o con pytest.

Lo que se garantiza: solo escribe la consigna de impulsión, dentro de los límites, con la máquina en marcha, sin saltos
grandes, nunca arranca armado y se para solo ante lecturas que faltan, escrituras que fallan o un conflicto.
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import homeassistant  # noqa: F401, E402
from homeassistant.core import HomeAssistant  # noqa: E402

from custom_components.casa_panel import active, heating  # noqa: E402

NOW = 1_800_000_000.0


def _would(**over):
    w = {"machine_on": True, "supply": 38.0, "write_supply": True}
    w.update(over)
    return w


def _armed(**kw):
    g = active.Governor()
    g.arm(NOW, kw.pop("max_jump", 3.0), False)
    return g


def _step(g, **over):
    args = dict(now=NOW + 1800, valid=True, would=_would(), actual=35.0, machine_on=True, mode_ok=None, lo=20.0, hi=55.0, step=0.5)
    args.update(over)
    return g.step(**args)


# ----------------------------------------------------------------------------- evidencia previa y requisitos

def test_readiness_asks_for_enough_comparison_in_shadow():
    good = {"cycles": 500, "machine_agree_pct": 96.0, "supply_cycles": 200, "supply_within_1_pct": 90.0}
    assert active.readiness(good) == []
    assert len(active.readiness({"cycles": 10, "machine_agree_pct": None, "supply_cycles": 0, "supply_within_1_pct": None})) == 2
    low_machine = active.readiness({**good, "machine_agree_pct": 60.0})
    assert len(low_machine) == 1 and "60" in low_machine[0]
    low_supply = active.readiness({**good, "supply_within_1_pct": 40.0})
    assert len(low_supply) == 1 and "40" in low_supply[0]
    few_supply = active.readiness({**good, "supply_cycles": 5})
    assert len(few_supply) == 1 and "5 ciclos" in few_supply[0]


def test_prerequisites_block_what_cannot_be_forced():
    cfg = {"mode": "shadow", "roles": {"power": "switch.m", "supply_setpoint": "number.s"}, "extras": {}}
    ok_last = {"valid": True}
    assert active.prerequisites(cfg, "verified", ok_last, "35") == ([], [])

    def blockers(c=cfg, status="verified", last=ok_last, state="35"):
        return active.prerequisites(c, status, last, state)[0]

    assert blockers(c={**cfg, "mode": "off"})
    assert blockers(status="theoretical") and blockers(status=None)
    assert blockers(c={**cfg, "roles": {"power": "switch.m"}})                                    # sin consigna enlazada
    assert blockers(c={**cfg, "roles": {"power": "switch.m", "supply_setpoint": "sensor.s"}})      # un sensor no se puede escribir
    assert blockers(c={**cfg, "roles": {"supply_setpoint": "number.s"}})                         # sin marcha y paro
    assert blockers(state="unavailable") and blockers(last=None) and blockers(last={"valid": False})
    w = active.prerequisites({**cfg, "extras": {"applied_ts": "input_number.ts"}}, "verified", ok_last, "35")[1]
    assert w and "pelearán" in w[0]                                                              # su automatización también escribe


def test_limits_are_the_profile_ones_cut_by_the_entity():
    assert active.write_limits(20, 55, {}) == (20, 55, None)
    assert active.write_limits(20, 55, {"min": 25, "max": 50, "step": 0.5}) == (25, 50, 0.5)
    assert active.write_limits(20, 55, {"min": 5, "max": 90, "step": "x"}) == (20, 55, None)
    assert active.write_limits(20, 55, {"min": "nan", "max": None}) == (20, 55, None)


# ----------------------------------------------------------------------------- las reglas

def test_it_never_starts_armed_and_arm_validates_the_jump():
    g = active.Governor()
    assert not g.armed and _step(g) is None
    for bad in (0.1, 11, True, "3", float("nan")):
        try:
            g.arm(NOW, bad, False)
        except active.ActiveError:
            pass
        else:
            raise AssertionError(f"aceptó un salto de {bad!r}")
    assert not g.armed
    g.arm(NOW, None, False)
    assert g.armed and g.max_jump == active.MAX_JUMP_DEFAULT and g.last_write_ts == NOW   # la primera escritura espera al intervalo


def test_it_writes_a_clamped_quantised_step_towards_the_target():
    g = _armed()
    a = _step(g)
    assert a.kind == "write" and a.value == 38.0 and a.old == 35.0               # 3 °C de salto permitidos
    g = _armed()
    a = _step(g, would=_would(supply=44.0))
    assert a.value == 38.0                                                       # el salto máximo recorta
    g = _armed(max_jump=10.0)
    assert _step(g, would=_would(supply=44.0)).value == 44.0
    g = _armed(max_jump=10.0)
    assert _step(g, would=_would(supply=70.0), hi=55.0).value == 45.0            # fuera del límite: 55 recortado a 35 + 10
    g = _armed(max_jump=10.0)
    assert _step(g, would=_would(supply=70.0), actual=50.0, hi=55.0).value == 55.0   # nunca por encima del límite
    g = _armed(max_jump=10.0)
    assert _step(g, would=_would(supply=10.0), actual=24.0, lo=20.0).value == 20.0    # ni por debajo
    g = _armed()
    assert _step(g, would=_would(supply=36.3), step=0.5).value == 36.5          # al paso de la entidad
    g = _armed()
    assert _step(g, would=_would(supply=36.3), step=1.0).value == 36.0
    g = _armed()
    assert _step(g, would=_would(supply=30.0)).value == 32.0                    # también hacia abajo
    for bad in (float("nan"), float("inf"), None, "x", True):
        assert _step(_armed(), would=_would(supply=bad)) is None


def test_it_stays_quiet_when_it_should():
    cases = [
        dict(machine_on=False), dict(would=_would(machine_on=False)), dict(would=_would(write_supply=False)),
        dict(mode_ok=False), dict(would=_would(supply=35.2)),
    ]
    for over in cases:
        g = _armed()
        assert _step(g, **over) is None, over
        assert g.armed and g.note, over                                          # sigue armado y dice qué espera
    g = _armed()
    assert _step(g, mode_ok=True).kind == "write"


def test_it_stops_by_itself_when_readings_are_missing():
    g = _armed()
    for i in range(active.INVALID_LIMIT - 1):
        assert _step(g, valid=False) is None and g.armed
    stop = _step(g, valid=False)
    assert stop.kind == "disarm" and not g.armed and "lecturas" in g.reason
    g = _armed()
    _step(g, valid=False); _step(g, valid=False)
    assert _step(g).kind == "write"                                              # una lectura buena reinicia la cuenta
    assert g.invalid == 0
    g = _armed()
    for _ in range(active.INVALID_LIMIT):
        stop = _step(g, actual=None)                                             # la consigna misma sin lectura cuenta igual
    assert stop.kind == "disarm"


def test_it_stops_when_the_setpoint_read_is_not_the_one_written():
    g = _armed()
    a = _step(g)
    assert a.kind == "write"
    t = NOW + 1800
    for i in range(active.CONFLICT_LIMIT - 1):
        t += 60
        assert _step(g, now=t, actual=40.0, would=_would(write_supply=False)) is None and g.armed
    t += 60
    stop = _step(g, now=t, actual=40.0, would=_would(write_supply=False))
    assert stop.kind == "disarm" and not g.armed and "otro sistema" in g.reason
    # lo escrito se refleja: no hay conflicto y se puede seguir
    g = _armed()
    _step(g)
    t = NOW + 1800 + 120
    assert _step(g, now=t, actual=38.0, would=_would(write_supply=False)) is None and g.conflicts == 0
    # un valor que aún no ha llegado a la máquina (menos de un minuto) no cuenta como conflicto
    g = _armed()
    _step(g)
    assert _step(g, now=NOW + 1800 + 10, actual=35.0, would=_would(write_supply=False)) is None and g.conflicts == 0


def test_only_automatic_stops_are_flagged_as_such():
    g = _armed()
    for _ in range(active.INVALID_LIMIT):
        _step(g, valid=False)
    assert not g.armed and g.auto_stop and g.public()["auto_stop"] is True
    g.arm(NOW, 3.0, False)
    assert g.auto_stop is False, "armar de nuevo limpia la marca"
    g.disarm("parada manual", NOW + 10)
    assert g.auto_stop is False, "una parada manual no es automática"
    assert active.Governor().public()["auto_stop"] is False


def test_log_is_bounded_and_json_safe():
    g = _armed()
    for i in range(active.LOG_MAX * 2):
        g.log.append({"ts": NOW + i, "kind": "write", "old": 1.0, "new": 2.0})
    assert len(g.log) == active.LOG_MAX
    json.dumps(g.public())
    again = active.Governor(list(g.log) + ["basura", 3, None])
    assert len(again.log) == active.LOG_MAX and all(isinstance(e, dict) for e in again.log) and not again.armed
    assert active.Governor("no es una lista").log == type(g.log)([], maxlen=active.LOG_MAX)


# ----------------------------------------------------------------------------- contra un Home Assistant de pruebas

CFG = {"mode": "shadow", "profile": "haier_r290",
       "roles": {"power": "switch.m", "supply_setpoint": "number.s", "outdoor_temp": "sensor.e", "buffer_temp": "sensor.d"},
       "zones": [{"name": "Salón", "temp": "sensor.t", "setpoint": "number.c"}]}


def _states(hass, **over):
    st = {"switch.m": ("on", {}), "number.s": ("30", {"min": 20, "max": 55, "step": 0.5}), "sensor.e": ("5", {}), "sensor.d": ("20", {}),
          "sensor.t": ("19", {}), "number.c": ("21", {})}
    st.update(over)
    for k, (v, a) in st.items():
        hass.states.async_set(k, v, a)


async def _env(*, accept=True, fail=False, cfg=None):
    hass = HomeAssistant(tempfile.mkdtemp())
    calls: list = []

    async def handler(call):
        calls.append((call.domain, call.service, call.data["entity_id"], call.data["value"]))
        if fail:
            raise RuntimeError("la máquina no responde")
        if accept:
            cur = hass.states.get(call.data["entity_id"])
            hass.states.async_set(call.data["entity_id"], str(call.data["value"]), dict(cur.attributes))
    hass.services.async_register("number", "set_value", handler)
    hass.services.async_register("input_number", "set_value", handler)
    sh = heating.Shadow(hass)
    await sh.async_set_config(cfg or CFG)
    _states(hass)
    return hass, sh, calls


def _evidence(sh):
    sh.stats.cycles, sh.stats.machine_agree, sh.stats.supply_cycles, sh.stats.supply_within_1 = 500, 480, 200, 190


async def _flow():
    hass, sh, calls = await _env()
    sh.run_once()
    assert sh.last["valid"] and sh.last["would"]["machine_on"], sh.last
    st = sh.status()["active"]
    assert not st["armed"] and st["gaps"] and not st["blockers"] and not st["can_arm"] and st["can_force"]
    try:
        await sh.async_arm()
    except active.ActiveError as err:
        assert err.needs_force and err.reasons
    else:
        raise AssertionError("armó sin evidencia")
    _evidence(sh)
    st = await sh.async_arm(3.0)
    assert st["armed"] and not st["forced"] and st["max_jump"] == 3.0
    # nada más armar: la primera escritura espera al intervalo mínimo del perfil
    sh.run_once(); await hass.async_block_till_done()
    assert calls == [], calls
    # pasado el intervalo, escribe un solo salto hacia lo que el cerebro quiere
    sh.gov.last_write_ts -= 5000
    sh.run_once(); await hass.async_block_till_done()
    assert len(calls) == 1 and calls[0][:3] == ("number", "set_value", "number.s"), calls
    first = calls[0][3]
    assert 30.0 < first <= 33.0, calls
    assert sh.gov.public()["log"][-1]["kind"] == "write" and sh.gov.last_written == first
    # el intervalo mínimo impide una segunda escritura inmediata
    sh.run_once(); await hass.async_block_till_done()
    assert len(calls) == 1
    # y al cabo del intervalo sigue acercándose, sin pasarse del límite de la entidad
    sh.gov.last_write_ts -= 5000
    sh.run_once(); await hass.async_block_till_done()
    assert len(calls) == 2 and calls[1][3] > first and calls[1][3] <= first + 3.0, calls
    assert sh.gov.armed
    # parar a mano
    st = await sh.async_disarm()
    assert not st["armed"] and st["reason"] == "parada manual"
    sh.gov.last_write_ts = 0
    sh.run_once(); await hass.async_block_till_done()
    assert len(calls) == 2, "parado no escribe"
    await sh.async_close()


def test_it_writes_only_the_supply_setpoint_in_steps_and_stops_on_demand():
    asyncio.run(_flow())


async def _limits():
    hass, sh, calls = await _env()
    _states(hass, **{"number.s": ("30", {"min": 20, "max": 31, "step": 1})})
    _evidence(sh); sh.run_once()
    await sh.async_arm(10.0)
    sh.gov.last_write_ts -= 5000
    sh.run_once(); await hass.async_block_till_done()
    assert calls and calls[0][3] == 31.0, calls                                   # el máximo de la propia entidad manda
    await sh.async_close()


def test_the_entity_limits_win():
    asyncio.run(_limits())


async def _quiet_cases():
    # máquina parada: no se escribe
    hass, sh, calls = await _env()
    _states(hass, **{"switch.m": ("off", {})})
    _evidence(sh); sh.run_once()
    await sh.async_arm(); sh.gov.last_write_ts -= 5000
    sh.run_once(); await hass.async_block_till_done()
    assert calls == [] and sh.gov.armed and "parada" in sh.gov.note
    await sh.async_close()
    # el modo de la máquina no es el de la estación (invierno con la máquina en refrigeración)
    cfg = {**CFG, "roles": {**CFG["roles"], "mode": "select.modo"}}
    hass, sh, calls = await _env(cfg=cfg)
    _states(hass, **{"select.modo": ("Enfriamiento", {})})
    _evidence(sh); sh.run_once()
    await sh.async_arm(); sh.gov.last_write_ts -= 5000
    sh.run_once(); await hass.async_block_till_done()
    assert calls == [] and "modo" in sh.gov.note
    _states(hass, **{"select.modo": ("Calefaccion", {})})
    sh.gov.last_write_ts -= 5000
    sh.run_once(); await hass.async_block_till_done()
    assert len(calls) == 1, "con el modo correcto sí escribe"
    # el selector sin lectura tampoco deja escribir
    hass.states.async_set("select.modo", "unavailable")
    sh.gov.last_write_ts -= 5000
    sh.run_once(); await hass.async_block_till_done()
    assert len(calls) == 1
    await sh.async_close()


def test_it_does_not_write_with_the_machine_stopped_or_in_the_wrong_mode():
    asyncio.run(_quiet_cases())


async def _auto_stops():
    # lecturas que faltan
    hass, sh, calls = await _env()
    _evidence(sh); sh.run_once()
    await sh.async_arm()
    hass.states.async_set("sensor.t", "unavailable")
    for _ in range(active.INVALID_LIMIT):
        sh.run_once()
    assert not sh.gov.armed and "lecturas" in sh.gov.reason and calls == []
    await sh.async_close()
    # la escritura falla
    hass, sh, calls = await _env(fail=True)
    _evidence(sh); sh.run_once()
    await sh.async_arm(); sh.gov.last_write_ts -= 5000
    sh.run_once(); await hass.async_block_till_done()
    assert len(calls) == 1 and not sh.gov.armed and "falló la escritura" in sh.gov.reason and sh.gov.auto_stop
    sh.gov.last_write_ts = 0
    sh.run_once(); await hass.async_block_till_done()
    assert len(calls) == 1, "tras fallar no vuelve a intentarlo"
    await sh.async_close()
    # otra automatización pisa la consigna: la máquina no refleja lo escrito
    hass, sh, calls = await _env(accept=False)
    _evidence(sh); sh.run_once()
    await sh.async_arm(); sh.gov.last_write_ts -= 5000
    sh.run_once(); await hass.async_block_till_done()
    assert len(calls) == 1 and sh.gov.armed
    for _ in range(active.CONFLICT_LIMIT):
        sh.gov.last_write_ts -= 200
        sh.run_once(); await hass.async_block_till_done()
    assert not sh.gov.armed and "otro sistema" in sh.gov.reason and len(calls) == 1
    await sh.async_close()


def test_it_stops_by_itself():
    asyncio.run(_auto_stops())


async def _restarts_in_shadow():
    d = tempfile.mkdtemp()
    hass = HomeAssistant(d)
    hass.services.async_register("number", "set_value", lambda call: None)
    a = heating.Shadow(hass)
    await a.async_set_config(CFG)
    _states(hass)
    _evidence(a); a.run_once()
    await a.async_arm()
    assert a.gov.armed
    # cambiar la configuración de la calefacción desarma
    await a.async_set_config({**CFG, "params": {"buffer_start_winter": 30}})
    assert not a.gov.armed and "configuración" in a.gov.reason and not a.gov.auto_stop
    _evidence(a); a.run_once()
    await a.async_arm()
    await a.async_close()                                                        # parar o recargar la integración
    assert not a.gov.armed and "se para" in a.gov.reason
    b = heating.Shadow(hass)
    await b.async_load()                                                         # tras reiniciar: sombra, con el registro a la vista
    assert not b.gov.armed and any(e["kind"] == "arm" for e in b.gov.log) and any(e["kind"] == "disarm" for e in b.gov.log)
    # apagar el cerebro también desarma
    _evidence(b); b.run_once()
    c = heating.Shadow(hass)
    await c.async_set_config(CFG); _states(hass); _evidence(c); c.run_once()
    await c.async_arm()
    await c.async_set_config({**CFG, "mode": "off"})
    assert not c.gov.armed
    await c.async_close(); await b.async_close()


def test_it_never_survives_a_restart_a_reconfiguration_or_switching_off():
    asyncio.run(_restarts_in_shadow())


async def _force_and_blockers():
    hass, sh, calls = await _env()
    sh.run_once()
    st = await sh.async_arm(force=True)                                           # sin evidencia, forzado y a la vista
    assert st["armed"] and st["forced"]
    await sh.async_close()
    # un perfil teórico nunca se arma, ni forzando
    hass, sh, calls = await _env(cfg={**CFG, "profile": "generic"})
    _evidence(sh); sh.run_once()
    try:
        await sh.async_arm(force=True)
    except active.ActiveError as err:
        assert not err.needs_force and any("verificado" in r for r in err.reasons)
    else:
        raise AssertionError("armó un perfil sin verificar")
    # una consigna de solo lectura ni siquiera se acepta en la configuración (y arm la rechazaría igualmente)
    try:
        await _env(cfg={**CFG, "roles": {**CFG["roles"], "supply_setpoint": "sensor.s"}})
    except heating.ConfigError as err:
        assert "number" in str(err)
    else:
        raise AssertionError("aceptó un sensor como consigna de impulsión")
    cfg = {"mode": "shadow", "roles": {"power": "switch.m", "supply_setpoint": "sensor.s"}, "extras": {}}
    assert any("number" in b for b in active.prerequisites(cfg, "verified", {"valid": True}, "30")[0])
    await sh.async_close()


def test_force_only_skips_the_evidence_never_the_blockers():
    asyncio.run(_force_and_blockers())


async def _write_helper():
    hass = HomeAssistant(tempfile.mkdtemp())
    seen: list = []

    async def handler(call):
        seen.append((call.domain, call.service, dict(call.data)))
    hass.services.async_register("number", "set_value", handler)
    hass.services.async_register("switch", "turn_off", handler)
    await active.async_write(hass, "number.s", 36.5)
    assert seen == [("number", "set_value", {"entity_id": "number.s", "value": 36.5})]
    for entity, value in (("switch.m", 1.0), ("climate.x", 20.0), ("number.s", float("nan")), ("number.s", True)):
        try:
            await active.async_write(hass, entity, value)
        except active.ActiveError:
            pass
        else:
            raise AssertionError(f"escribió {value!r} en {entity}")
    assert len(seen) == 1


def test_the_only_write_is_set_value_on_a_number():
    asyncio.run(_write_helper())


def test_only_active_py_can_call_a_service():
    """Ningún otro módulo del cerebro llama a servicios: lo que escribe en la máquina está todo en active.py."""
    root = Path(active.__file__).parent
    pat = re.compile(r"\.services\b|\basync_call\(|\bturn_on\b|\bturn_off\b|\bselect_option\b|\bset_temperature\b|\bpress\b")
    for name in ("heating.py", "brain.py", "profile.py", "learning.py", "plan.py", "forecast.py"):
        code = "\n".join(l for l in (root / name).read_text(encoding="utf-8").splitlines() if not l.strip().startswith("#"))
        assert not pat.search(code), f"{name} puede llamar a un servicio"
    src = (root / "active.py").read_text(encoding="utf-8")
    assert src.count("async_call(") == 1 and src.count('"set_value"') == 1
    assert not re.search(r"turn_on|turn_off|select_option|set_temperature|\bpress\b", src.replace("\n", " ").split('"""', 2)[2])
    # la única otra llamada a un servicio es la lectura de la previsión: devuelve datos y no cambia nada en ningún equipo
    wr = (root / "weather_read.py").read_text(encoding="utf-8")
    assert wr.count("async_call(") == 1 and '"weather", "get_forecasts"' in wr and "return_response=True" in wr
    assert not re.search(r"turn_on|turn_off|select_option|set_temperature|set_value|\bpress\b", wr.split('"""', 2)[2])


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, str(e)[:1200])
    sys.exit(1 if fails else 0)
