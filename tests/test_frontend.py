"""Comprobaciones estáticas del frontend (no necesitan navegador ni Home Assistant)."""
from __future__ import annotations

import re
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "custom_components" / "casa_panel" / "frontend" / "casa-panel.js"


def _source() -> str:
    return JS.read_text(encoding="utf-8")


def test_no_property_shadows_a_method():
    """Una propiedad con el nombre de un método lo tapa y rompe todas sus llamadas.

    Pasó de verdad: el estado de la pestaña Servicios se llamaba `this._svc`, igual que el método que
    ejecuta las acciones sobre dispositivos; tras asignarlo, encender una luz o subir la consigna
    lanzaba «this._svc is not a function».
    """
    src = _source()
    methods = set(re.findall(r"^  (?:async |static )?(?:get |set )?([A-Za-z_$][\w$]*)\([^)]*\)\s*\{", src, re.M)) - {"if", "for", "while", "switch", "catch", "function"}
    assigned = set(re.findall(r"this\.([A-Za-z_$][\w$]*)\s*(?:\?\?|\|\||&&)?=(?!=)", src))
    clash = sorted(methods & assigned)
    assert not clash, f"propiedades que tapan métodos: {clash}"
    assert len(methods) > 60, "el análisis no ha encontrado los métodos de la clase"   # evita un falso verde


def test_device_actions_still_call_the_service_helper():
    src = _source()
    assert re.search(r"^  _svc\(d, s, data\)", src, re.M), "falta el método que ejecuta las acciones"
    assert len(re.findall(r"this\._svc\(", src)) >= 8


def _run_generator(items, name):
    """Ejecuta la función pura buildMachinePanel del frontend con node. None si node no está instalado."""
    import json, shutil, subprocess
    node = shutil.which("node")
    if not node:
        return None
    src = _source()
    a, b = src.index("/*MPGEN-START*/"), src.index("/*MPGEN-END*/")
    # el código y los datos van por la entrada estándar en UTF-8: por la línea de comandos de Windows se estropean los acentos
    code = src[a:b] + f"\nconsole.log(JSON.stringify(buildMachinePanel({json.dumps(items)}, {json.dumps(name)})));"
    out = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
    out.stdout, out.stderr = out.stdout.decode("utf-8"), out.stderr.decode("utf-8", "replace")
    assert out.returncode == 0, out.stderr[:500]
    return json.loads(out.stdout)


def _item(id, name, unit="", dc="", state="1", options=None):
    return {"id": id, "name": name, "unit": unit, "dc": dc, "state": state, "options": options}


def test_machine_generator_groups_entities_by_type_and_the_result_is_a_valid_panel():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from custom_components.casa_panel import profile
    items = [
        _item("sensor.mi_bomba_temp_ida", "Mi bomba Temp ida", "°C", "temperature", "34.2"),
        _item("sensor.mi_bomba_temp_retorno", "Mi bomba Temp retorno", "°C", "temperature", "29.1"),
        _item("sensor.mi_bomba_consigna_ida", "Mi bomba Consigna ida", "°C", "temperature", "35"),
        _item("sensor.mi_bomba_potencia", "Mi bomba Potencia", "W", "power", "1450"),
        _item("sensor.mi_bomba_presion", "Mi bomba Presión", "bar", "pressure", "1.7"),
        _item("sensor.mi_bomba_modo_actual", "Mi bomba Modo actual", "", "", "Calefacción"),
        _item("sensor.mi_bomba_rpm", "Mi bomba Ventilador", "rpm", "", "820"),
        _item("binary_sensor.mi_bomba_marcha", "Mi bomba Marcha", "", "", "on"),
        _item("switch.mi_bomba_encendido", "Mi bomba Encendido", "", "", "on"),
        _item("number.mi_bomba_consigna", "Mi bomba Consigna", "°C", "", "35"),
        _item("select.mi_bomba_modo", "Mi bomba Modo", "", "", "heat", ["heat", "cool"]),
        _item("button.mi_bomba_reset", "Mi bomba Reset", "", "", "unknown"),
        _item("climate.mi_bomba", "Mi bomba", "", "", "heat"),
    ]
    r = _run_generator(items, "Mi bomba")
    if r is None:
        return   # sin node no se puede ejecutar el frontend; el resto de pruebas sigue valiendo
    panel = r["panel"]
    assert r["skipped"] == 2 and r["total"] == 11                       # el botón y el climate no se pintan
    assert panel["prefix"] == "mi_bomba" and panel["nav"] == "Mi bomba"
    by = {s["title"]: s for s in panel["sections"]}
    assert [s["title"] for s in panel["sections"]] == ["Estado", "Temperaturas", "Electricidad", "Circuito hidráulico", "Otras lecturas", "Salidas y estados", "Control", "Operación"]
    assert [i["e"] for i in by["Temperaturas"]["items"]] == ["sensor.temp_ida", "sensor.temp_retorno", "sensor.consigna_ida"]
    assert by["Temperaturas"]["items"][1]["tone"] == "blue" and by["Temperaturas"]["items"][2]["tone"] == "accent"
    assert by["Electricidad"]["items"][0]["dec"] == 0
    assert by["Estado"]["items"][0]["type"] == "text" and panel["header"] == {"mode": "sensor.modo_actual", "on": "binary_sensor.marcha"}
    assert [i["type"] for i in by["Control"]["items"]] == ["number", "choice"] and by["Control"]["items"][1]["options"] == {"heat": "heat", "cool": "cool"}
    assert [i["label"] for i in by["Temperaturas"]["items"]][0] == "Temp ida"            # sin el nombre del dispositivo delante
    profile.validate_panel(panel)                                                          # el servidor aceptaría lo generado
    prof = {"id": "mi_bomba", "name": "Mi bomba", "kind": "heat_pump", "status": "theoretical", "panel_only": True, "panel": panel}
    assert profile.validate(prof)["id"] == "mi_bomba"


def test_machine_generator_falls_back_to_full_ids_when_nothing_is_shared():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from custom_components.casa_panel import profile
    r = _run_generator([_item("sensor.alfa_temp", "Alfa temp", "°C", "temperature", "20"), _item("sensor.beta_pres", "Beta presión", "bar", "pressure", "2"), _item("switch.gamma_on", "Gamma on")], "Equipo raro")
    if r is None:
        return
    assert r["panel"]["prefix"] == "" and r["panel"]["sections"][0]["items"][0]["e"] == "sensor.alfa_temp"
    profile.validate_panel(r["panel"])
    assert _run_generator([_item("light.sala", "Sala")], "Nada")["total"] == 0                 # nada que mostrar


def test_color_by_value_picks_the_first_range_that_reaches_the_value():
    """mpTone, la función pura que elige el color de una tarjeta según su valor, con los mismos tramos que valida el servidor."""
    import json, shutil, subprocess
    node = shutil.which("node")
    if not node:
        return
    src = _source()
    a, b = src.index("/*MPGEN-START*/"), src.index("/*MPGEN-END*/")
    ranges = [{"to": 40, "tone": "blue"}, {"to": 60, "tone": "accent"}, {"tone": "warm"}]
    cases = [("10", "blue"), ("40", "blue"), ("40.1", "accent"), ("60", "accent"), ("60.5", "warm"), ("999", "warm"), ("-5", "blue"),
             ("unavailable", "neutral"), ("unknown", "neutral"), ("", "neutral"), (None, "neutral"), ("on", "neutral")]
    code = src[a:b] + f"""
const item = {json.dumps({"tone": "neutral", "ranges": ranges})}, plain = {json.dumps({"tone": "warm"})};
const got = {json.dumps([c[0] for c in cases])}.map((v) => mpTone(item, v));
console.log(JSON.stringify({{got, plain: mpTone(plain, "50"), closed: mpTone({{tone: "accent", ranges: [{{to: 10, tone: "blue"}}]}}, "11")}}));"""
    out = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")[:500]
    r = json.loads(out.stdout.decode("utf-8"))
    assert r["got"] == [c[1] for c in cases], r
    assert r["plain"] == "warm"          # sin tramos manda el color fijo del elemento
    assert r["closed"] == "accent"       # por encima de un último tramo con «to» vuelve al color base


def test_a_room_is_proposed_only_when_the_device_name_clearly_mentions_one():
    """guessRoom, la función pura que propone estancia por el nombre; ante la duda no propone nada."""
    import json, shutil, subprocess
    node = shutil.which("node")
    if not node:
        return
    src = _source()
    a, b = src.index("/*ROOMGUESS-START*/"), src.index("/*ROOMGUESS-END*/")
    rooms = [["salon", "Salón"], ["cocina", "Cocina"], ["bano", "Baño"], ["bano_p", "Baño principal"], ["pa", "Planta alta"], ["", ""]]
    cases = [
        ("Luz salón", "salon"), ("LUZ SALON", "salon"), ("light.luz_techo_salon", "salon"), ("Luz techo salon", "salon"),    # acentos, mayúsculas y el id
        ("Luces cocinas", "cocina"),                                           # plural sencillo
        ("Luz baño principal", "bano_p"), ("Luz baño", "bano"),                # gana la más específica
        ("Lámpara cocina comedor", "cocina"),                                  # una sola estancia mencionada
        ("Termostato", None), ("", None), (None, None),                         # nada que proponer
        ("Luz cocinita", None), ("Luz micrococina", None),                      # solo palabras enteras
        ("Luz planta alta", "pa"), ("Luz alta", None), ("Planta baja", None),   # la estancia de varias palabras va entera
        ("Cocina y salón", None),                                              # dos estancias distintas: duda
    ]
    code = src[a:b] + f"""
const rooms = {json.dumps(rooms)}, cases = {json.dumps([c[0] for c in cases])};
console.log(JSON.stringify(cases.map((t) => guessRoom(t, rooms))));
console.log(JSON.stringify(guessRoom("Luz salón", [])));"""
    out = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")[:500]
    lines = out.stdout.decode("utf-8").strip().splitlines()
    got = json.loads(lines[0])
    assert got == [c[1] for c in cases], [(c[0], g, c[1]) for c, g in zip(cases, got) if g != c[1]]
    assert json.loads(lines[1]) is None


def test_the_panel_and_the_server_decide_the_outputs_the_same_way():
    """ouDecide (lo que el panel enseña como «toca encender») debe coincidir con outputs.decide (lo que hace el servidor)."""
    import json, random, shutil, subprocess
    node = shutil.which("node")
    if not node:
        return
    from custom_components.casa_panel import outputs
    src = _source()
    a, b = src.index("/*OUTPUTS-START*/"), src.index("/*OUTPUTS-END*/")
    rnd = random.Random(11)
    cases = []
    for _ in range(300):
        sp = round(rnd.uniform(10, 30) * 2) / 2
        cases.append((rnd.choice(["heat", "cool"]), round(rnd.uniform(sp - 3, sp + 3), 1), sp, round(rnd.uniform(0.1, 2.0), 1)))
    for sp in (19.0, 21.5):
        for mar in (0.1, 0.3, 1.0):
            for d in (-mar, mar, 0.0):
                cases += [("heat", round(sp + d, 1), sp, mar), ("cool", round(sp + d, 1), sp, mar)]
    code = src[a:b] + f"""
const cases = {json.dumps(cases)};
console.log(JSON.stringify(cases.map(([m, a, s, g]) => ouDecide(m, a, s, g))));
console.log(JSON.stringify([ouDecide("heat", null, 21, 0.3), ouDecide("heat", 20, NaN, 0.3), ouDecide("heat", "20", 21, 0.3)]));"""
    out = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")[:500]
    lines = out.stdout.decode("utf-8").strip().splitlines()
    got = json.loads(lines[0])
    want = [outputs.decide(m, a_, s_, g) for m, a_, s_, g in cases]
    assert got == want, [(c, g, w) for c, g, w in zip(cases, got, want) if g != w][:5]
    assert json.loads(lines[1]) == [None, None, None]     # sin lectura válida no decide nada


def test_the_fan_speed_guess_pairs_options_only_when_it_is_unambiguous():
    """mxGuess reconoce apagado y auto por el nombre y reparte las demás en orden solo si hay tantas como velocidades."""
    import json, shutil, subprocess
    node = shutil.which("node")
    if not node:
        return
    src = _source()
    a, b = src.index("/*MXGUESS-START*/"), src.index("/*MXGUESS-END*/")
    cases = [
        (["Apagado", "Baja", "Media", "Alta", "Auto"], 3), (["off", "low", "medium", "high"], 3), (["Off", "Auto", "1", "2", "3"], 3),
        (["Parado", "Lenta", "Rápida"], 2), (["Baja", "Media", "Alta"], 2), (["Apagado", "Baja", "Media", "Alta", "Turbo"], 3), ([], 3), (["Off", "Baja"], 1),
    ]
    code = src[a:b] + f"""
const cases = {json.dumps(cases)};
console.log(JSON.stringify(cases.map(([o, n]) => mxGuess(o, n))));"""
    out = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")[:500]
    got = json.loads(out.stdout.decode("utf-8").strip().splitlines()[0])
    assert got[0] == {"off": "Apagado", "auto": "Auto", "1": "Baja", "2": "Media", "3": "Alta"}
    assert got[1] == {"off": "off", "1": "low", "2": "medium", "3": "high"}
    assert got[2] == {"off": "Off", "auto": "Auto", "1": "1", "2": "2", "3": "3"}
    assert got[3] == {"off": "Parado", "1": "Lenta", "2": "Rápida"}
    assert got[4] == {}                              # 3 opciones y 2 velocidades: no se adivina
    assert got[5] == {"off": "Apagado"}              # 4 opciones para 3 velocidades: solo el apagado, el resto no se adivina
    assert got[6] == {}
    assert got[7] == {"off": "Off", "1": "Baja"}


def test_zwave_nodes_are_joined_with_their_ha_devices_and_events_drive_the_screen():
    """zwNodeRows, zwInclusion y zwExclusion: funciones puras que no tocan Home Assistant."""
    import json, shutil, subprocess
    node = shutil.which("node")
    if not node:
        return
    src = _source()
    a, b = src.index("/*ZWAVE-START*/"), src.index("/*ZWAVE-END*/")
    nodes = [
        {"node_id": 5, "status": 4, "ready": True, "is_secure": True, "highest_security_class": 1, "is_controller_node": False},
        {"node_id": 1, "status": 4, "ready": True, "is_secure": False, "highest_security_class": None, "is_controller_node": True},
        {"node_id": 7, "status": 3, "ready": True, "is_secure": False, "highest_security_class": -1, "is_controller_node": False},
        {"node_id": 9, "status": 1, "ready": False, "is_secure": True, "highest_security_class": 7, "is_controller_node": False},
        {"node_id": 12, "status": 2, "ready": True, "is_secure": True, "highest_security_class": 2, "is_controller_node": False},
    ]
    devices = [
        {"id": "d5", "name": "Dimmer", "name_by_user": "Luz salon", "manufacturer": "Fibaro", "model": "FGD-212", "area_id": "salon", "identifiers": [["zwave_js", "3128477405-5"], ["zwave_js", "3128477405-5-271:4096:4098"]]},
        {"id": "d7", "name": "Sensor viejo", "identifiers": [["zwave_js", "3128477405-7"]]},
        {"id": "dx", "name": "De otra red", "identifiers": [["zwave_js", "999-9"]]},       # otra red: no se usa
        {"id": "dz", "name": "Zigbee", "identifiers": [["mqtt", "3128477405-12"]]},        # otra integracion: no se usa
    ]
    code = src[a:b] + f"""
const rows = zwNodeRows({json.dumps(nodes)}, {json.dumps(devices)}, 3128477405);
console.log(JSON.stringify(rows.map((r) => [r.id, r.name, r.status, r.tone, r.security, r.model, r.deviceId, r.dead, r.controller])));
console.log(JSON.stringify(zwNodeRows(null, null, 1)));
let s = null;
const seen = [];
for (const ev of [
  {{event: "inclusion started"}},
  {{event: "grant security classes", requested_grant: {{securityClasses: [2, 1, 0], clientSideAuth: false}}}},
  {{event: "validate dsk and enter pin", dsk: "-----12345"}},
  {{event: "node found", node: {{node_id: 14}}}},
  {{event: "node added", node: {{node_id: 14, low_security: true, low_security_reason: "S2 no soportado"}}}},
  {{event: "interview progress", stage: "NodeInfo", progress: 40}},
  {{event: "interview completed"}},
  {{event: "inclusion stopped"}},
  {{event: "device registered", device: {{id: "dev", name: "Dimmer"}}}},
]) {{ s = zwInclusion(s, ev); seen.push([s.phase, s.nodeId, s.stage, s.progress, s.low, s.lowReason, s.dsk, (s.grant||{{}}).classes]); }}
console.log(JSON.stringify(seen));
const f = zwInclusion(null, {{event: "inclusion failed"}});
const i = zwInclusion(zwInclusion(null, {{event: "node added", node: {{node_id: 3}}}}), {{event: "interview failed"}});
const st = zwInclusion(zwInclusion(null, {{event: "inclusion started"}}), {{event: "inclusion stopped"}});
console.log(JSON.stringify([f.phase, !!f.msg, i.phase, !!i.msg, st.phase]));
let x = null; const xs = [];
for (const ev of [{{event: "exclusion started"}}, {{event: "node removed", node: {{node_id: 7, reason: 0}}}}, {{event: "exclusion stopped"}}]) {{ x = zwExclusion(x, ev); xs.push([x.phase, x.nodeId]); }}
console.log(JSON.stringify(xs));
console.log(JSON.stringify([zwExclusion(null, {{event: "exclusion failed"}}).phase, zwExclusion(zwExclusion(null, {{event: "exclusion started"}}), {{event: "exclusion stopped"}}).phase]));
const orig = {{event: "inclusion started"}}; const before = JSON.stringify(orig); zwInclusion(null, orig); console.log(before === JSON.stringify(orig));
"""
    out = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")[:600]
    L = [json.loads(x) for x in out.stdout.decode("utf-8").strip().splitlines()]
    rows = L[0]
    assert [r[0] for r in rows] == [1, 5, 7, 9, 12], rows                         # el controlador primero, luego por nodo
    assert rows[0][1:5] == ["Controlador", "En línea", "ok", "Sin seguridad"], rows[0]
    assert rows[1] == [5, "Luz salon", "En línea", "ok", "S2 autenticado", "Fibaro FGD-212", "d5", False, False], rows[1]
    assert rows[2][1:5] == ["Sensor viejo", "No responde", "todo", "Sin seguridad"] and rows[2][7] is True, rows[2]   # sin respuesta: se puede eliminar
    assert rows[3][1:5] == ["Nodo 9", "Dormido", "ok", "S0 heredado"], rows[3]    # sin dispositivo: nombre por número, y dormido no es un fallo
    assert rows[4][4] == "S2 control de acceso" and rows[4][6] is None, rows[4]   # otra red / otra integración no se mezclan
    assert L[1] == []
    seen = L[2]
    assert [x[0] for x in seen] == ["listening", "grant", "pin", "found", "interview", "interview", "interview", "interview", "done"], seen
    assert seen[1][7] == [2, 1, 0] and seen[2][6] == "-----12345" and seen[3][1] == 14 and seen[4][4:6] == [True, "S2 no soportado"] and seen[5][2:4] == ["NodeInfo", 40], seen
    assert L[3] == ["failed", True, "failed", True, "stopped"], L[3]
    assert L[4] == [["listening", None], ["done", 7], ["done", 7]], L[4]           # «stopped» no pisa un «done»
    assert L[5] == ["failed", "stopped"] and L[6] is True                           # y los reductores no modifican el evento


def test_a_sensor_that_reads_the_setpoint_is_never_taken_as_the_room_temperature():
    """Caso real: «..._setpoint_leido» es más corto que la sonda de ambiente y ganaba el emparejamiento. Ya no se propone, y si ya está guardado se avisa."""
    import json, shutil, subprocess
    node = shutil.which("node")
    if not node:
        return
    src = _source()
    a = src.index("  _thermDetect(d) {")
    b = src.index("  /** De dónde viene cada termostato")
    states = {
        "sensor.modbus_roth_z1_setpoint_leido": {"state": "23.0", "attributes": {"device_class": "temperature", "unit_of_measurement": "°C"}},
        "sensor.modbus_roth_z1_temperatura_ambiente": {"state": "22.8", "attributes": {"device_class": "temperature", "unit_of_measurement": "°C"}},
        "number.modbus_roth_z1_setpoint": {"state": "23.0", "attributes": {}},
        "sensor.modbus_roth_z2_consigna_actual": {"state": "21.0", "attributes": {"unit_of_measurement": "°C"}},
        "number.modbus_roth_z2_setpoint": {"state": "21.0", "attributes": {}},
        "sensor.eco_sin_nombre": {"state": "19.0", "attributes": {"friendly_name": "Consigna eco", "device_class": "temperature"}},
    }
    code = f"""
class P {{
  constructor(h) {{ this._hass = h; }}
  _area() {{ return ""; }}
{src[a:b]}
}}
const p = new P({{ states: {json.dumps(states)}, entities: {{}} }});
const found = p._thermDetect({{ therms: [] }});
console.log(JSON.stringify(found.map((x) => [x.temp, x.setpoint])));
console.log(JSON.stringify([
  p._echoSensor({{ temp: "sensor.modbus_roth_z1_setpoint_leido" }}),
  p._echoSensor({{ temp: "sensor.modbus_roth_z1_temperatura_ambiente" }}),
  p._echoSensor({{ temp: "sensor.eco_sin_nombre" }}),
  p._echoSensor({{ temp: "" }}), p._echoSensor(null),
]));"""
    out = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")[:600]
    lines = out.stdout.decode("utf-8").strip().splitlines()
    found = json.loads(lines[0])
    assert ["sensor.modbus_roth_z1_temperatura_ambiente", "number.modbus_roth_z1_setpoint"] in found, found
    assert not any("setpoint_leido" in t or "consigna" in t for t, _ in found), found       # nunca una lectura de consigna como sonda
    assert json.loads(lines[1]) == [True, False, True, False, False]


def test_each_thermostat_finds_its_brain_zone_by_link_or_by_the_setpoint_it_shares():
    """Las zonas anteriores al vínculo se reconocen por compartir la consigna con el termostato; con vínculo manda el vínculo."""
    import json, shutil, subprocess
    node = shutil.which("node")
    if not node:
        return
    src = _source()
    a = src.index("  _zoneOf(e, zones) {")
    b = src.index("  /** Activa o quita «Pide calor a la máquina»")
    zones = [
        {"name": "Z1", "temp": "sensor.a", "setpoint": "number.z1"},                       # anterior al vínculo
        {"name": "Linked", "temp": "sensor.b", "setpoint": "number.z2", "therm": "therm:t2"},
        {"name": "Clima", "temp": "climate.sala", "setpoint": "climate.sala"},
    ]
    code = f"""
class P {{
{src[a:b]}
}}
const p = new P(), zones = {json.dumps(zones)};
const name = (e) => {{ const z = p._zoneOf(e, zones); return z ? z.name : null; }};
console.log(JSON.stringify([
  name({{ id: "therm:t1", dom: "thermo", therm: {{ setpoint: "number.z1" }} }}),
  name({{ id: "therm:t2", dom: "thermo", therm: {{ setpoint: "number.otra" }} }}),
  name({{ id: "therm:t3", dom: "thermo", therm: {{ setpoint: "number.nada" }} }}),
  name({{ id: "climate.sala", dom: "climate" }}), name({{ id: "climate.otra", dom: "climate" }}),
  p._zoneOf({{ id: "x", dom: "thermo", therm: {{ setpoint: "number.z1" }} }}, undefined),
]));"""
    out = subprocess.run([node, "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")[:600]
    assert json.loads(out.stdout.decode("utf-8").strip().splitlines()[0]) == ["Z1", "Linked", None, "Clima", None, None]


def _switch_block(src: str, start_marker: str) -> str:
    """Texto del `switch` que empieza en `start_marker`, hasta su llave de cierre."""
    i = src.index(start_marker)
    j = src.index("{", i)
    depth, k = 0, j
    while k < len(src):
        ch = src[k]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[j:k + 1]
        k += 1
    raise AssertionError("switch sin cerrar")


def test_every_click_action_has_one_handler():
    """Dos `case` con la misma acción en el mismo `switch`: solo se ejecuta el primero y el otro nunca.

    Pasó de verdad dos veces: «Quitar» un termostato de sonda y consigna compartía acción con borrar un tipo
    (`tdel`), y «Detectar zonas» con «Detectar entidades» de la máquina (`htdetect`). Los botones se veían y no
    hacían lo suyo. El `switch` de acciones no está anidado en otro, así que basta con contar sus etiquetas de primer nivel.
    """
    block = _switch_block(_source(), "switch (act) {")
    labels, depth = [], 0
    for line in block.splitlines():
        depth += line.count("{") - line.count("}")
        m = re.match(r'\s*case "([A-Za-z0-9_]+)":', line)
        if m and depth <= 1:
            labels.append(m.group(1))
    dup = sorted({a for a in labels if labels.count(a) > 1})
    assert len(labels) > 100 and not dup, f"acciones con más de un manejador: {dup}"


def test_the_model_tab_and_the_proportional_cycle_are_wired_to_handlers_and_saved():
    """Cada control nuevo tiene quien lo atienda y la configuración del modelo y del ciclo proporcional llega al servidor al guardar."""
    src = _source()
    for act in ("htmodset", "htzem", "htzmodel", "htmodboot", "htaudit", "ouprop", "oupper", "oupband"):
        assert f'data-act="{act}"' in src, f"{act}: el control no está en la pantalla"
        assert f'case "{act}"' in src or f'act === "{act}"' in src, f"{act}: no tiene manejador"
    assert 'type: "casa_panel/heating_model_bootstrap"' in src and 'type: "casa_panel/heating_audit"' in src
    save = src[src.index("async _htSave(mode) {"):]
    save = save[:save.index("S.busy = false")]
    assert "model: S.cfg.model" in save and "forecast: S.cfg.forecast" in save, "al guardar se pierde la configuración del modelo"
    assert "c.model = { learn: true, use: false, preheat: false" in src, "la configuración del modelo no se normaliza al cargar"
    assert "prop: { on: !!U.prop.on" in src, "las salidas no mandan el ciclo proporcional"


def test_the_cop_card_is_shown_in_the_live_tab_and_reads_the_server_status():
    """La tarjeta del COP está en En vivo (se refresca con ella) y lee `status.cop`, que el servidor entrega con esas claves."""
    src = _source()
    live = src[src.index("  _htLiveHtml() {"):]
    live = live[:live.index("  _htShadowHtml() {")]
    assert "this._htCopCard(st)" in live, "el COP no está en la pestaña En vivo"
    card = src[src.index("  _htCopCard(st) {"):]
    card = card[:card.index("  _htSavingsCard(st, cfg) {")]
    for key in ("C.linked", "C.error", "C.now", "C.today", "C.winter_30", "C.compare", "C.bins", "C.days", "C.min_run_w"):
        assert key in card, key
    from pathlib import Path
    heating = (Path(__file__).resolve().parent.parent / "custom_components" / "casa_panel" / "heating.py").read_text(encoding="utf-8")
    status = heating[heating.index("    def cop_status(self)"):]
    status = status[:status.index("    def savings_status(self)")]
    for key in ('"linked"', '"error"', '"now"', '"min_run_w"'):
        assert key in status, key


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
