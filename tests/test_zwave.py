"""Pruebas del alta guiada de Z-Wave JS con un asistente de Home Assistant simulado.

El simulador reproduce los pasos reales del asistente de la integración `zwave_js`
(menú de instalación, progreso de instalar el complemento, formulario del adaptador,
región de radio, progreso de arranque y entrada creada). Se ejecutan con
`python tests/test_zwave.py` (hace falta tener `homeassistant` instalado).
"""
from __future__ import annotations

import asyncio
import types
from unittest.mock import patch

from homeassistant.data_entry_flow import FlowResultType

from custom_components.casa_panel import zwave

_real_sleep = asyncio.sleep


async def _fast_sleep(_delay):
    await _real_sleep(0)


PORTS = {"/dev/serial/by-id/usb-Zooz_800_Z-Wave_Stick-if00": "Zooz 800 Z-Wave Stick", "/dev/ttyUSB1": "Otro"}


class _Key:
    """Clave de formulario como las de la librería de esquemas: hashable y con `.schema`."""
    def __init__(self, name):
        self.schema = name


def _schema(ports):
    return types.SimpleNamespace(schema={_Key("usb_path"): types.SimpleNamespace(container=ports), _Key("socket_path"): str})


class FakeFlow:
    """Asistente mínimo con el mismo orden de pasos que el de Home Assistant."""

    def __init__(self, ports=None, ask_region=True, fail_at=None, abort_at=None):
        self.ports = PORTS if ports is None else ports
        self.ask_region, self.fail_at, self.abort_at = ask_region, fail_at, abort_at
        self.calls, self.step, self.progress_left, self.aborted = [], None, 2, []
        self.entries = []

    def _r(self, type_, **kw):
        return {"type": type_, "flow_id": "f1", **kw}

    async def async_init(self, handler, context=None):
        self.calls.append(("init", handler, context))
        self.step = "menu"
        return self._r(FlowResultType.MENU, step_id="installation_type", menu_options=["intent_recommended", "intent_custom"])

    def async_abort(self, flow_id):
        self.aborted.append(flow_id)

    async def async_configure(self, flow_id, user_input=None):
        self.calls.append(("configure", self.step, user_input))
        if self.abort_at == self.step:
            return self._r(FlowResultType.ABORT, reason="addon_install_failed")
        if self.step == "menu":
            assert user_input == {"next_step_id": "intent_recommended"}
            self.step = "install"
            return self._r(FlowResultType.SHOW_PROGRESS, step_id="install_addon", progress_action="install_addon")
        if self.step == "install":
            if self.progress_left:
                self.progress_left -= 1
                return self._r(FlowResultType.SHOW_PROGRESS, step_id="install_addon", progress_action="install_addon")
            self.step = "port"
            return self._r(FlowResultType.FORM, step_id="configure_addon_user", data_schema=_schema(self.ports))
        if self.step == "port":
            assert user_input["usb_path"] in self.ports
            self.step = "region" if self.ask_region else "start"
            if self.ask_region:
                return self._r(FlowResultType.FORM, step_id="rf_region", data_schema=None)
            return self._r(FlowResultType.SHOW_PROGRESS, step_id="start_addon", progress_action="start_addon")
        if self.step == "region":
            assert user_input == {"rf_region": "Europe"}
            self.step = "start"
            return self._r(FlowResultType.SHOW_PROGRESS, step_id="start_addon", progress_action="start_addon")
        if self.step == "start":
            if self.fail_at == "start":
                return self._r(FlowResultType.ABORT, reason="addon_start_failed")
            entry = types.SimpleNamespace(entry_id="e1")
            self.entries.append(entry)
            return self._r(FlowResultType.CREATE_ENTRY, title="Z-Wave JS", result=entry)
        raise AssertionError(self.step)


class FakeHass:
    def __init__(self, flow, entries=()):
        self.flow = flow
        self.data = {}
        self._entries = list(entries)
        self.config_entries = types.SimpleNamespace(flow=flow, async_entries=lambda domain=None: self._entries + flow.entries)
        self.config = types.SimpleNamespace()

    def async_create_task(self, coro):
        return asyncio.get_event_loop().create_task(coro)


async def _settle(hass, states, n=60):
    for _ in range(n):
        if zwave.snapshot(hass)["state"] in states:
            return zwave.snapshot(hass)
        await _real_sleep(0)
    raise AssertionError(f"no llegó a {states}: {zwave.snapshot(hass)}")


def test_the_whole_flow_installs_waits_for_the_adapter_and_creates_the_entry():
    async def run():
        flow = FakeFlow()
        hass = FakeHass(flow)
        with patch("asyncio.sleep", _fast_sleep):
            assert zwave.async_start(hass) == "started"
            assert zwave.async_start(hass) == "busy"  # no se abren dos asistentes
            snap = await _settle(hass, {"choose"})
            # los adaptadores son exactamente los que acepta el formulario de Home Assistant
            assert snap["adapters"] == [{"path": p, "name": n} for p, n in PORTS.items()], snap
            assert flow.calls[0][1:] == ("zwave_js", {"source": "user"})
            assert zwave.async_choose(hass, "/dev/serial/by-id/usb-Zooz_800_Z-Wave_Stick-if00", "Europe")
            assert zwave.snapshot(hass)["state"] == "starting"
            snap = await _settle(hass, {"done", "error"})
        assert snap["state"] == "done" and snap["entry_id"] == "e1", snap
        sent = [c[2] for c in flow.calls if c[0] == "configure" and c[2]]
        assert {"usb_path": "/dev/serial/by-id/usb-Zooz_800_Z-Wave_Stick-if00"} in sent and {"rf_region": "Europe"} in sent
        # con una entrada ya creada no se vuelve a abrir
        assert zwave.async_start(hass) == "configured"
    asyncio.run(run())


def test_the_region_step_is_optional_and_a_second_choose_is_ignored():
    async def run():
        flow = FakeFlow(ask_region=False)
        hass = FakeHass(flow)
        with patch("asyncio.sleep", _fast_sleep):
            zwave.async_start(hass)
            await _settle(hass, {"choose"})
            assert zwave.async_choose(hass, "/dev/ttyUSB1", "Europe") is True
            assert zwave.async_choose(hass, "/dev/ttyUSB1", "Europe") is False  # ya no se está esperando
            assert (await _settle(hass, {"done", "error"}))["state"] == "done"
    asyncio.run(run())


def test_choices_that_the_wizard_did_not_offer_are_rejected():
    async def run():
        flow = FakeFlow()
        hass = FakeHass(flow)
        with patch("asyncio.sleep", _fast_sleep):
            assert zwave.async_choose(hass, "/dev/ttyUSB1", "Europe") is False  # nada que elegir todavía
            zwave.async_start(hass)
            await _settle(hass, {"choose"})
            for path, region in (("/dev/ttyACM9", "Europe"), ("/dev/ttyUSB1", "Marte")):
                try:
                    zwave.async_choose(hass, path, region)
                except zwave.ZwaveError:
                    continue
                raise AssertionError(f"aceptó {path} {region}")
            assert zwave.snapshot(hass)["state"] == "choose"  # sigue esperando
    asyncio.run(run())


def test_failures_are_reported_and_the_wizard_is_closed():
    async def run():
        # sin adaptador: no se puede continuar y se cierra el asistente
        flow = FakeFlow(ports={})
        hass = FakeHass(flow)
        with patch("asyncio.sleep", _fast_sleep):
            zwave.async_start(hass)
            snap = await _settle(hass, {"error"})
            assert "adaptador" in snap["detail"] and flow.aborted == ["f1"], (snap, flow.aborted)
            # el arranque del complemento falla: mensaje en castellano, sin repetir el texto técnico
            flow = FakeFlow(fail_at="start")
            hass = FakeHass(flow)
            zwave.async_start(hass)
            await _settle(hass, {"choose"})
            zwave.async_choose(hass, "/dev/ttyUSB1", "Europe")
            snap = await _settle(hass, {"error"})
            assert "no arranca" in snap["detail"], snap
            # tras un error se puede volver a intentar
            assert zwave.async_start(hass) == "started"
            # abortar al instalar
            flow = FakeFlow(abort_at="menu")
            hass = FakeHass(flow)
            zwave.async_start(hass)
            assert "instalar" in (await _settle(hass, {"error"}))["detail"]
    asyncio.run(run())


def test_cancel_closes_the_wizard_and_resets_the_state():
    async def run():
        flow = FakeFlow()
        hass = FakeHass(flow)
        with patch("asyncio.sleep", _fast_sleep):
            zwave.async_start(hass)
            await _settle(hass, {"choose"})
            await zwave.async_cancel(hass)
        assert flow.aborted == ["f1"] and zwave.snapshot(hass)["state"] == "idle" and not zwave.snapshot(hass)["adapters"]
        assert zwave.async_start(hass) == "started"  # se puede volver a empezar
        await zwave.async_cancel(hass)
    asyncio.run(run())


def test_status_lists_entries_and_never_leaks_internal_ids():
    flow = FakeFlow()
    entry = types.SimpleNamespace(entry_id="abc", title="Z-Wave JS", state=types.SimpleNamespace(value="loaded"))
    hass = FakeHass(flow, entries=[entry])
    with patch.object(zwave, "is_hassio", lambda _h: True):
        st = zwave.async_status(hass)
    assert st["supervisor"] and st["entries"] == [{"entry_id": "abc", "title": "Z-Wave JS", "state": "loaded"}], st
    assert "Europe" in st["regions"] and st["default_region"] == "Europe"
    assert set(st["setup"]) == {"state", "detail", "adapters", "entry_id", "finished"}  # sin flow_id ni formulario


def test_unknown_steps_and_an_unrecognised_menu_stop_with_a_clear_message():
    async def run():
        class OddMenu(FakeFlow):
            async def async_init(self, handler, context=None):
                return self._r(FlowResultType.MENU, step_id="installation_type", menu_options=["otra_cosa"])

        class OddForm(FakeFlow):
            async def async_configure(self, flow_id, user_input=None):
                return self._r(FlowResultType.FORM, step_id="algo_nuevo", data_schema=None)

        for cls, text in ((OddMenu, "ha cambiado"), (OddForm, "paso desconocido")):
            hass = FakeHass(cls())
            with patch("asyncio.sleep", _fast_sleep):
                zwave.async_start(hass)
                assert text in (await _settle(hass, {"error"}))["detail"], text
    asyncio.run(run())


def test_the_fields_the_panel_sends_are_the_ones_home_assistant_declares():
    """El panel habla con la API de Z-Wave de Home Assistant (zwave_js/...). Un nombre de campo mal escrito solo falla
    con el controlador delante («not a valid option, did you mean securityClasses»), así que se compara con el código
    real de Home Assistant: cada campo enviado debe existir y todos los obligatorios deben ir."""
    import importlib.util
    import re
    from pathlib import Path

    spec = importlib.util.find_spec("homeassistant.components.zwave_js")
    api = Path(spec.submodule_search_locations[0], "api.py")
    if not api.exists():
        return
    src = api.read_text(encoding="utf-8")
    consts = dict(re.findall(r'^([A-Z_]+) = "([^"]+)"$', src, re.M))
    panel = (Path(__file__).parent.parent / "custom_components" / "casa_panel" / "frontend" / "casa-panel.js").read_text(encoding="utf-8")

    def declared(command):
        i = src.index(f'Required(TYPE): "zwave_js/{command}"')
        block = src[src.rfind("@websocket_api.websocket_command", 0, i):src.index("async def", i)]
        out = {}
        for kind, key in re.findall(r"(Required|Optional|Exclusive)\(\s*([A-Za-z_\"]+)", block):
            key = key.strip('"')
            out[consts.get(key, key)] = kind == "Required"
        return out

    # Los campos que lleva cada mensaje con type: "zwave_js/..." dentro del panel, y los que el esquema real declara.
    seen = 0
    for m in re.finditer(r'\{ type: "zwave_js/([a-z_]+)"([^{}]*)\}', panel):
        command, rest = m.group(1), m.group(2)
        sent = set()
        for part in rest.split(","):
            if ":" in part:
                key = part.split(":", 1)[0].strip()
            else:
                key = part.strip()          # propiedad abreviada, p. ej. { type, pin }
            if re.fullmatch(r"[A-Za-z_]+", key):
                sent.add(key)
        want = declared(command)
        unknown = sorted(k for k in sent if k not in want)
        assert not unknown, f"zwave_js/{command}: campos que Home Assistant no conoce {unknown}; declara {sorted(want)}"
        missing = sorted(k for k, required in want.items() if required and k not in sent and k != "type")
        # entry_id/device_id pueden ir en una variable aparte (op.entry): solo se exige lo demás
        missing = [k for k in missing if k not in ("entry_id", "device_id", "id")]
        assert not missing, f"zwave_js/{command}: faltan campos obligatorios {missing}"
        seen += 1
    assert seen >= 6, f"se esperaban al menos 6 mensajes zwave_js/ en el panel, hay {seen}"


if __name__ == "__main__":
    import sys
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FALLA", name, "->", type(e).__name__, str(e)[:600])
    sys.exit(1 if fails else 0)
