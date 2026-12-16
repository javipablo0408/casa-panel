"""Pruebas del contrato de perfil de máquina y de los casos concretos del cerebro (sin Home Assistant)."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "custom_components" / "casa_panel"
pkg = types.ModuleType("casa_panel_t")
pkg.__path__ = [str(ROOT)]
sys.modules["casa_panel_t"] = pkg
for _n in ("brain", "profile"):
    _spec = importlib.util.spec_from_file_location(f"casa_panel_t.{_n}", ROOT / f"{_n}.py")
    _m = importlib.util.module_from_spec(_spec)
    sys.modules[f"casa_panel_t.{_n}"] = _m
    _spec.loader.exec_module(_m)
brain, profile = sys.modules["casa_panel_t.brain"], sys.modules["casa_panel_t.profile"]

HAIER = profile.load("haier_r290", ROOT / "profiles")
NOW = 1_800_000_000.0


def raises(fn, text: str) -> None:
    try:
        fn()
    except profile.ProfileError as e:
        assert text in str(e), f"«{e}» no contiene «{text}»"
        return
    raise AssertionError(f"debía fallar con «{text}»")


def plant(**kw):
    base = dict(winter=True, machine_on=False, block_active=False, zone_call_on=False, learning_on=False, occupancy_learning_on=False,
                schedule_state="on", mins_to_schedule=brain.NO_SCHEDULE, t_buffer=20.0, t_outdoor=5.0, t_outdoor_3h=None, curve_value=None,
                applied_supply=35.0, applied_ts=0.0, now_ts=NOW)
    base.update(kw)
    return brain.Plant(**base)


# ----------------------------------------------------------------------------- contrato

def test_shipped_profiles_are_valid_and_listed():
    ids = {p["id"]: p for p in profile.available(ROOT / "profiles")}
    assert set(ids) >= {"haier_r290", "generic"}
    assert ids["haier_r290"]["status"] == "verified" and ids["generic"]["status"] == "theoretical"


def test_haier_profile_gives_the_reference_parameters():
    assert profile.params_from_profile(HAIER) == brain.Params()


def test_generic_profile_is_more_conservative_and_needs_only_power():
    g = profile.load("generic", ROOT / "profiles")
    assert [r for r, s in g["roles"].items() if not s.get("optional")] == ["power"]
    p = profile.params_from_profile(g)
    assert p.fixed_supply_winter == 40 and p.supply_max_winter == 60 and p.write_interval_s == 600


def test_invalid_profiles_are_rejected_with_a_reason():
    def mod(fn):
        p = copy.deepcopy(HAIER); fn(p); return p
    cases = [
        (lambda p: p.pop("roles"), "Falta el campo «roles»"),
        (lambda p: p.update(status="verificado"), "status"),
        (lambda p: p.update(kind="nuclear"), "kind"),
        (lambda p: p.update(id="Mala Id"), "id:"),
        (lambda p: p["roles"].pop("power"), "roles.power"),
        (lambda p: p["roles"].update(power={"optional": True}), "obligatorio"),
        (lambda p: p["roles"].update(inventado={}), "rol desconocido"),
        (lambda p: p["roles"]["power"].update(example="sensor.x"), "dominio válido"),
        (lambda p: p["roles"]["power"].update(example="NO ES"), "entity_id"),
        (lambda p: p["roles"]["mode"].update(options={"heat": "Calor"}), "roles.mode.options"),
        (lambda p: p["roles"]["power"].update(options={"a": "b"}), "solo se usa en el rol mode"),
        (lambda p: p["limits"].update(inventado=1), "límite desconocido"),
        (lambda p: p["limits"].update(write_interval_s="mucho"), "número"),
        (lambda p: p["limits"].update(write_interval_s=-5), "fuera de"),
        (lambda p: p["limits"].update(write_interval_s=float("nan")), "número"),
        (lambda p: p["limits"].update(supply_min_winter=60), "menor que supply_max_winter"),
        (lambda p: p["limits"].update(fixed_supply_winter=70), "fixed_supply_winter"),
        (lambda p: p["demand"].update(steps=[[1, 40], [0.5, 30]]), "crecientes"),
        (lambda p: p["demand"].update(steps=[[0.3, 99]]), "entre min y max"),
        (lambda p: p["demand"].update(min=70), "demand.min"),
        (lambda p: p["demand"].update(otra=1), "solo admite"),
        (lambda p: p.update(modes=["heat", "turbo"]), "modes"),
    ]
    for fn, text in cases:
        raises(lambda fn=fn: profile.validate(mod(fn)), text)
    raises(lambda: profile.validate([]), "objeto JSON")
    raises(lambda: profile.load("../secretos", ROOT / "profiles"), "no válido")
    raises(lambda: profile.load("no_existe", ROOT / "profiles"), "No existe")


def test_a_profile_file_must_match_its_name_and_be_json():
    import tempfile
    d = Path(tempfile.mkdtemp())
    (d / "uno.json").write_text(json.dumps({**HAIER, "id": "otro"}), encoding="utf-8")
    raises(lambda: profile.load("uno", d), "no coincide")
    (d / "roto.json").write_text("{ no es json", encoding="utf-8")
    raises(lambda: profile.load("roto", d), "JSON no válido")


def test_mapping_is_checked_against_the_profile():
    ok = {"roles": {"power": "switch.m", "supply_setpoint": "number.s", "outdoor_temp": "sensor.e", "buffer_temp": "sensor.d"}}
    assert profile.check_mapping(HAIER, ok) == []
    assert any("falta" in x for x in profile.check_mapping(HAIER, {"roles": {"power": "switch.m"}}))
    assert any("tipo" in x for x in profile.check_mapping(HAIER, {"roles": {**ok["roles"], "power": "sensor.m"}}))
    assert any("dos roles" in x for x in profile.check_mapping(HAIER, {"roles": {**ok["roles"], "outdoor_temp": "sensor.d"}}))
    assert any("no usa" in x for x in profile.check_mapping(profile.load("generic", ROOT / "profiles"), {"roles": {"power": "switch.m", "eco": "switch.e"}}))
    assert profile.check_mapping(HAIER, {}) and profile.check_mapping(HAIER, {"roles": "x"})


def test_capabilities_degrade_with_the_mapped_roles():
    full = profile.capabilities(HAIER, {"roles": {r: "x.y" for r in HAIER["roles"]}})
    assert full["weather_curve"] and full["buffer_logic"] and full["season_mode"] and full["eco"]
    bare = profile.capabilities(HAIER, {"roles": {"power": "switch.m"}})
    assert not any(bare.values())
    no_out = profile.capabilities(HAIER, {"roles": {"power": "switch.m", "supply_setpoint": "number.s"}})
    assert no_out["write_supply"] and not no_out["weather_curve"]
    gen = profile.capabilities(profile.load("generic", ROOT / "profiles"), {"roles": {"power": "switch.m", "mode": "select.m"}})
    assert not gen["season_mode"]  # un perfil de un solo modo no cambia de estación


# ----------------------------------------------------------------------------- cerebro, casos concretos

def zone(**kw):
    base = dict(name="z", temp=19.0, setpoint=21.0, occupied=True)
    base.update(kw)
    return brain.Zone(**base)


def test_cold_zone_starts_the_machine_and_writes_the_supply():
    d = brain.decide([zone()], plant(curve_value=40.0))
    assert d.demanda_activa and d.machine_on and d.write_supply and d.final_imp == 40.0
    assert not d.eco_on


def test_no_demand_stops_the_machine():
    d = brain.decide([zone(temp=22.0)], plant(machine_on=True))
    assert not d.demanda_activa and not d.machine_on and not d.write_supply


def test_hot_buffer_blocks_restart_in_winter_only_once():
    hot = plant(t_buffer=40.0)
    d = brain.decide([zone()], hot)
    assert not d.machine_on and d.block_restart
    assert not brain.decide([zone()], plant(t_buffer=40.0, block_active=True)).block_restart
    assert not brain.decide([zone()], plant(t_buffer=40.0, winter=False)).block_restart


def test_a_running_machine_keeps_going_until_the_buffer_is_warm():
    assert brain.decide([zone()], plant(machine_on=True, t_buffer=45.0)).machine_on
    assert not brain.decide([zone()], plant(machine_on=True, t_buffer=51.0)).machine_on


def test_summer_cooling_logic_and_eco():
    d = brain.decide([zone(temp=25.0)], plant(winter=False, t_buffer=16.0, curve_value=15.0))
    assert d.demanda_activa and d.machine_on and d.eco_on and d.final_imp == 15.0


def test_supply_is_always_inside_the_profile_limits():
    p = brain.Params()
    assert brain.decide([zone()], plant(curve_value=200.0), p).final_imp == p.supply_max_winter
    assert brain.decide([zone()], plant(curve_value=-50.0), p).final_imp == p.supply_min_winter
    assert brain.decide([zone(temp=26)], plant(winter=False, curve_value=99.0), p).final_imp == p.supply_max_summer
    assert brain.decide([zone()], plant(curve_value=float("nan")), p).final_imp == p.fixed_supply_winter  # una lectura rota nunca llega a la máquina
    assert brain.decide([zone()], plant(curve_value=float("inf")), p).final_imp == p.fixed_supply_winter
    for v in (-1e9, 1e9, 33.3, 33.74):
        d = brain.decide([zone()], plant(curve_value=v), p)
        assert p.supply_min_winter <= d.final_imp <= p.supply_max_winter and d.final_imp * 2 == int(d.final_imp * 2)


def test_without_curve_the_fixed_supply_of_the_profile_is_used():
    assert brain.decide([zone()], plant(curve_value=None)).final_imp == 35.0
    g = profile.params_from_profile(profile.load("generic", ROOT / "profiles"))
    assert brain.decide([zone()], plant(curve_value=None), g).final_imp == 40.0
    assert brain.decide([zone()], plant(winter=False, curve_value=None)).final_imp == 14.0


def test_writes_are_rate_limited_but_never_the_first_or_a_forced_one():
    base = dict(curve_value=40.0, applied_supply=35.0)
    assert brain.decide([zone()], plant(applied_ts=NOW - 100, **base)).write_supply is False
    assert brain.decide([zone()], plant(applied_ts=NOW - 100, force_write=True, **base)).write_supply is True
    assert brain.decide([zone()], plant(applied_ts=NOW - 2000, **base)).write_supply is True
    assert brain.decide([zone()], plant(applied_ts=NOW - 2000, curve_value=35.2, applied_supply=35.0)).write_supply is False  # menos de un paso


def test_machine_without_buffer_sensor_is_not_restricted_by_buffer():
    d = brain.decide([zone()], plant(t_buffer=None))
    assert d.machine_on and not d.block_restart


def test_many_zones_any_one_can_ask_and_weights_add_up():
    zs = [zone(name=f"z{i}", temp=21.0 - (0.5 if i % 2 else 0), setpoint=21.0) for i in range(8)]
    d = brain.decide(zs, plant())
    assert d.demanda_activa and d.demanda_peso == 2.0 and sum(r.asks for r in d.zones) == 4
    assert not brain.decide([], plant()).demanda_activa  # una casa sin zonas no arranca nada


def test_unoccupied_zone_only_asks_when_urgent():
    cfg = dict(occupied=False)
    base = plant(occupancy_learning_on=True)
    assert not brain.decide([zone(temp=20.5, **cfg)], base).demanda_activa
    assert brain.decide([zone(temp=18.0, **cfg)], base).demanda_activa  # déficit 3 > 1.5


def test_garbage_readings_use_the_documented_defaults():
    assert brain.fnum("unavailable", 7) == 7 and brain.fnum(None, 7) == 7 and brain.fnum("12.5", 7) == 12.5 and brain.fnum("x", 7) == 7


def test_curve_picks_the_most_demanding_zone_and_handles_no_demand():
    site = brain.CurveSite()
    cold = zone(name="a", temp=15.0, setpoint=21.0)
    mild = zone(name="b", temp=20.8, setpoint=21.0)
    alone = brain.flow_temperature([mild], True, 5.0, site)
    both = brain.flow_temperature([mild, cold], True, 5.0, site)
    assert both > alone
    assert brain.flow_temperature([zone(temp=22.0)], True, 5.0, site) == site.min_winter
    assert brain.flow_temperature([zone(temp=20.0)], False, 30.0, site) == site.max_summer
    assert brain.flow_temperature([], True, 5.0, site) == site.min_winter


def test_minutes_to_next_matches_the_template_rule():
    assert brain.minutes_to_next("off", NOW + 600, NOW) == 10
    assert brain.minutes_to_next("on", NOW + 600, NOW) == brain.NO_SCHEDULE
    assert brain.minutes_to_next("off", None, NOW) == brain.NO_SCHEDULE


def test_block_release_uses_the_real_age():
    assert not brain.block_expired(True, 1199)
    assert brain.block_expired(True, 1200)
    assert not brain.block_expired(False, 99999)


# ----------------------------------------------------------------------------- vista de máquina

def test_the_haier_profile_ships_a_valid_machine_panel():
    prof = profile.load("haier_r290", ROOT / "profiles")
    panel = profile.validate_panel(prof["panel"])
    titles = [s["title"] for s in panel["sections"]]
    assert titles[:6] == ["Temperaturas", "Compresor", "Circuito hidráulico", "Salidas activas", "Modos activos", "Control"]
    assert {p["id"]: p["prefix"] for p in profile.panels(ROOT / "profiles")} == {"haier_r290": "haier_r290"}
    ents = [i["e"] for sec in panel["sections"] for i in sec["items"]]
    assert len(ents) >= 50  # el diseño completo de la aerotermia (una lectura puede salir en dos secciones, como en el panel original)


def test_machine_panel_rejects_bad_layouts():
    import copy
    good = profile.load("haier_r290", ROOT / "profiles")["panel"]

    def bad(mutate, expect):
        p = copy.deepcopy(good); mutate(p)
        try:
            profile.validate_panel(p)
        except profile.ProfileError as err:
            assert expect in str(err), str(err)
        else:
            raise AssertionError(f"debía rechazarse: {expect}")

    bad(lambda p: p["sections"][0]["items"][0].update(e="light.sala"), "dominio.sufijo")
    bad(lambda p: p["sections"][0]["items"][0].update(e="sensor.Bad Name"), "dominio.sufijo")
    bad(lambda p: p["sections"][0]["items"][0].update(type="grafico"), "type")
    bad(lambda p: p["sections"][0]["items"][0].update(tone="rojo"), "tone")
    bad(lambda p: p["sections"][0]["items"][0].update(dec=True), "dec")
    bad(lambda p: p["sections"][0]["items"][0].update(dec=9), "dec")
    bad(lambda p: p["sections"][0].update(cols=7), "cols")
    bad(lambda p: p["sections"][3]["items"][0].update(e="sensor.x_y"), "binary_sensor")  # una píldora exige binary_sensor
    bad(lambda p: p["sections"][5]["items"][0].update(options={}), "options")
    bad(lambda p: p.update(prefix="Mal Prefijo"), "prefix")
    bad(lambda p: p.update(sections=[]), "sections")
    bad(lambda p: p.update(header={"on": "sensor.a_b", "otro": "sensor.a_b"}), "header")
    bad(lambda p: p.update(nav=""), "nav")
    bad(lambda p: p["sections"][0].update(items=p["sections"][0]["items"] * 30), "demasiados")


def test_a_profile_with_a_broken_panel_does_not_load_but_the_brain_profile_alone_is_fine():
    import json, tempfile
    from pathlib import Path
    prof = json.loads((ROOT / "profiles" / "haier_r290.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as d:
        prof["panel"]["sections"][0]["cols"] = 9
        (Path(d) / "haier_r290.json").write_text(json.dumps(prof), encoding="utf-8")
        try:
            profile.load("haier_r290", Path(d))
        except profile.ProfileError as err:
            assert "cols" in str(err)
        else:
            raise AssertionError("un panel roto debe rechazarse al cargar")
        assert profile.panels(Path(d)) == []  # y no se ofrece en el asistente
        del prof["panel"]
        (Path(d) / "haier_r290.json").write_text(json.dumps(prof), encoding="utf-8")
        assert profile.load("haier_r290", Path(d))["id"] == "haier_r290"  # sin panel sigue valiendo para el cerebro


def test_panel_only_profiles_carry_a_view_but_never_reach_the_heating_brain():
    import copy, json, tempfile
    from pathlib import Path
    from custom_components.casa_panel import heating
    panel = {"nav": "Otra bomba", "title": "Otra bomba", "prefix": "otra_bomba", "header": {}, "metrics": [],
             "sections": [{"title": "Temperaturas", "cols": 2, "items": [{"type": "metric", "e": "sensor.temp_ida", "label": "Ida"}]}]}
    prof = {"id": "otra_bomba", "name": "Otra bomba", "kind": "heat_pump", "status": "theoretical", "panel_only": True, "panel": panel}
    assert profile.validate(copy.deepcopy(prof))["panel_only"] is True
    for extra, why in (({"roles": {}}, "roles"), ({"limits": {}}, "limits"), ({"demand": {}}, "demand")):
        try:
            profile.validate({**prof, **extra})
        except profile.ProfileError as err:
            assert why in str(err)
        else:
            raise AssertionError("un perfil solo de vista no lleva " + why)
    bad = {k: v for k, v in prof.items() if k != "panel"}
    try:
        profile.validate(bad)
    except profile.ProfileError as err:
        assert "panel" in str(err)
    else:
        raise AssertionError("un perfil solo de vista necesita su panel")
    try:
        profile.validate({**prof, "panel_only": "si"})
    except profile.ProfileError:
        pass
    else:
        raise AssertionError("panel_only debe ser booleano")
    with tempfile.TemporaryDirectory() as d:
        shutil_dir = Path(d)
        for f in (ROOT / "profiles").glob("*.json"):
            (shutil_dir / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
        (shutil_dir / "otra_bomba.json").write_text(json.dumps(prof), encoding="utf-8")
        assert "otra_bomba" not in {p["id"] for p in profile.available(shutil_dir)}          # no sale en el asistente del cerebro
        assert "otra_bomba" in {p["id"] for p in profile.panels(shutil_dir)}                  # sí como vista de máquina
        try:
            heating.validate_config({"mode": "shadow", "profile": "otra_bomba", "roles": {"power": "switch.x"}}, shutil_dir)
        except heating.ConfigError as err:
            assert "solo trae la vista" in str(err)
        else:
            raise AssertionError("no debe poder usarse como perfil del cerebro")


def test_a_panel_may_use_full_entity_ids_with_an_empty_prefix():
    good = {"nav": "X", "title": "X", "prefix": "", "sections": [{"title": "T", "items": [{"type": "metric", "e": "sensor.cualquier_cosa", "label": "A"}]}]}
    assert profile.validate_panel(good)["prefix"] == ""
    for bad_prefix in ("Mal", "x", "con espacio", None, 5):
        try:
            profile.validate_panel({**good, "prefix": bad_prefix})
        except profile.ProfileError:
            continue
        raise AssertionError(f"prefijo no válido aceptado: {bad_prefix!r}")


def _haier():
    return profile.load("haier_r290")


def test_color_ranges_are_validated():
    base = {"nav": "X", "title": "X", "prefix": "x_y", "sections": [{"title": "T", "items": [{"type": "metric", "e": "sensor.a", "label": "A"}]}]}
    def with_ranges(r):
        p = copy.deepcopy(base); p["sections"][0]["items"][0]["ranges"] = r; return p
    ok = [{"to": 40, "tone": "blue"}, {"to": 60, "tone": "accent"}, {"tone": "warm"}]
    assert profile.validate_panel(with_ranges(ok))
    bad = [[], "x", [{"to": 40}], [{"to": 40, "tone": "rojo"}], [{"to": 60, "tone": "blue"}, {"to": 40, "tone": "warm"}], [{"to": 40, "tone": "blue"}, {"to": 40, "tone": "warm"}],
           [{"tone": "blue"}, {"to": 40, "tone": "warm"}], [{"to": True, "tone": "blue"}], [{"to": float("nan"), "tone": "blue"}], [{"to": 1, "tone": "blue", "x": 1}],
           [{"to": i, "tone": "blue"} for i in range(7)]]
    for r in bad:
        try:
            profile.validate_panel(with_ranges(r))
        except profile.ProfileError:
            continue
        raise AssertionError(f"rangos no válidos aceptados: {r!r}")


def test_a_machine_is_found_by_the_names_of_its_entities_whatever_its_prefix():
    items = profile.panel_items(_haier()["panel"])
    assert len(items) >= 50 and len(items) == len(set(items))
    sufs = [i.split(".", 1) for i in items]
    ids = [f"{d}.otra_casa_{s}" for d, s in sufs[:30]] + ["sensor.nada_que_ver", "light.salon", "sensor.temp"]
    got = profile.detect_prefixes(items, ids)
    assert got and got[0]["prefix"] == "otra_casa" and got[0]["found"] == 30 and got[0]["total"] == len(items)
    # con otro prefijo en la misma casa salen los dos, el más completo primero
    ids2 = ids + [f"{d}.haier_r290_{s}" for d, s in sufs[:5]]
    assert [g["prefix"] for g in profile.detect_prefixes(items, ids2)] == ["otra_casa", "haier_r290"]
    # menos de tres no es un equipo
    assert profile.detect_prefixes(items, [f"{d}.x_{s}" for d, s in sufs[:2]]) == []
    # una entidad con el sufijo suelto (sin prefijo) cuenta con prefijo vacío
    assert profile.detect_prefixes(items, [f"{d}.{s}" for d, s in sufs[:4]])[0]["prefix"] == ""


def test_the_brain_roles_are_proposed_from_the_entities_that_exist():
    prof = _haier()
    ids = [e for spec in prof["roles"].values() for e in [spec.get("example")] if e]
    # tal cual el perfil: encuentra todo con su prefijo
    got = profile.detect_roles(prof, ids)
    assert got[0]["prefix"] == "haier_r290" and got[0]["found"] == len(ids) and got[0]["missing"] == []
    assert got[0]["roles"]["power"] == "switch.haier_r290_on_off_control"
    # con otro prefijo: mismas entidades con otro nombre
    moved = [e.replace("haier_r290_", "bomba_casa_") for e in ids]
    got = profile.detect_roles(prof, moved)
    assert got[0]["prefix"] == "bomba_casa" and got[0]["roles"]["outdoor_temp"] == "sensor.bomba_casa_temp_exterior_tao"
    # sin el rol de marcha y paro no se propone nada: el cerebro no sabría encender la máquina
    assert profile.detect_roles(prof, [e for e in moved if not e.startswith("switch.")]) == []
    # entidades que faltan se avisan
    partial = profile.detect_roles(prof, [e for e in moved if "temp_exterior" not in e])
    assert "outdoor_temp" in partial[0]["missing"]
    assert profile.detect_roles(prof, ["light.salon", "sensor.x"]) == []


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, str(e)[:600])
    sys.exit(1 if fails else 0)
