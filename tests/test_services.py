"""Pruebas de la instalación guiada de servicios con un Supervisor simulado.

No necesitan el plugin de Home Assistant: se ejecutan con `pytest` o directamente con
`python tests/test_services.py` (hace falta tener `homeassistant` instalado).
"""
from __future__ import annotations

import asyncio
import types
from unittest.mock import patch

from aiohasupervisor.models import AddonBoot, AddonState

from custom_components.casa_panel import services

_real_sleep = asyncio.sleep


async def _fast_sleep(_delay):
    await _real_sleep(0)


class Addon:
    def __init__(self, slug, state=AddonState.STOPPED, options=None, boot=AddonBoot.MANUAL):
        self.slug, self.state, self.version, self.options, self.boot = slug, state, "1.0", options or {}, boot


class FakeSupervisor:
    """Cliente de Supervisor mínimo que registra las operaciones realizadas."""

    def __init__(self, installed=(), store=("core_mosquitto",), fail_install=()):
        self.installed = {a.slug: a for a in installed}
        self.store = set(store)
        self.fail_install, self.calls = set(fail_install), []
        self.addons = types.SimpleNamespace(list=self._list, addon_info=self._info, start_addon=self._start, set_addon_options=self._set)
        self.store_api = types.SimpleNamespace(addons_list=self._store_list, add_repository=self._add_repo, reload=self._reload, install_addon=self._install)

    # el servicio usa client.store.*; se expone con ese nombre
    @property
    def store_(self):
        return self.store_api

    async def _list(self):
        return list(self.installed.values())

    async def _info(self, slug):
        return self.installed[slug]

    async def _start(self, slug):
        self.calls.append(("start", slug))
        self.installed[slug].state = AddonState.STARTED

    async def _set(self, slug, options):
        self.calls.append(("options", slug, options))
        if isinstance(options.config, dict):
            self.installed[slug].options = dict(options.config)
        if options.boot is not None:
            self.installed[slug].boot = options.boot

    async def _store_list(self):
        return [types.SimpleNamespace(slug=s) for s in self.store]

    async def _add_repo(self, options):
        self.calls.append(("add_repo", options.repository))
        self.store |= {slug for slug, meta in ((m["slug"], m) for m in services.SERVICES.values()) if meta["repo"] == options.repository}

    async def _reload(self):
        self.calls.append(("reload",))

    async def _install(self, slug):
        self.calls.append(("install", slug))
        if slug in self.fail_install:
            raise RuntimeError("fallo simulado")
        self.installed[slug] = Addon(slug, AddonState.STOPPED, options=_DEFAULT_OPTIONS.get(slug, {}))


_DEFAULT_OPTIONS = {"45df7312_zigbee2mqtt": {"data_path": "/config/zigbee2mqtt", "mqtt": {"base_topic": "zigbee2mqtt", "server": "mqtt://core-mosquitto:1883"}, "serial": {}}}


class Flows:
    def __init__(self, entries):
        self.entries, self.pending, self.configured = entries, [{"flow_id": "f1"}], []

    def async_progress_by_handler(self, handler):
        return list(self.pending)

    async def async_configure(self, flow_id, data):
        self.configured.append((flow_id, data))
        self.pending.clear()
        self.entries.append(object())


def make_hass(mqtt_entries=False):
    entries = [object()] if mqtt_entries else []
    hass = types.SimpleNamespace(data={})
    hass.config_entries = types.SimpleNamespace(async_entries=lambda domain=None: list(entries), flow=Flows(entries))
    hass.async_create_task = lambda coro: asyncio.ensure_future(coro)
    return hass


def run(hass, sup, services_list, port=None, creds=None, raw_extra=None):
    """Ejecuta una instalación completa y devuelve el trabajo terminado."""
    creds = {"host": "core-mosquitto", "port": 1883, "username": "addons", "password": "s3cret", "ssl": False} if creds is None else creds

    async def raw_send(path, method="get"):
        if path == "/services/mqtt":
            if not creds:
                raise RuntimeError("sin servicio")
            return {"data": creds}
        if path == "/hardware/info":
            return {"data": {"devices": raw_extra or []}}
        raise AssertionError(path)

    client = types.SimpleNamespace(addons=sup.addons, store=sup.store_api)
    patches = [
        patch.object(services, "_client", lambda h: client),
        patch.object(services, "_raw", lambda h: types.SimpleNamespace(send_command=raw_send)),
        patch.object(services, "is_hassio", lambda h: True),
        patch("asyncio.sleep", _fast_sleep),
    ]

    async def go():
        assert services.async_start_install(hass, services_list, port) is True
        await hass.data[services._TASK_KEY]
        return services.job_snapshot(hass)

    for p in patches:
        p.start()
    try:
        return asyncio.run(go())
    finally:
        for p in reversed(patches):
            p.stop()


def states(job):
    return {s["key"]: s["state"] for s in job["steps"]}


PORT = "/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0"


def test_fresh_install_all_three():
    hass, sup = make_hass(), FakeSupervisor()
    job = run(hass, sup, ["tailscale", "zigbee2mqtt", "mosquitto"], port=PORT)
    # siempre en orden: Mosquitto antes que Zigbee2MQTT
    assert [s["key"] for s in job["steps"]] == ["mosquitto", "zigbee2mqtt", "tailscale"]
    assert states(job) == {"mosquitto": "done", "zigbee2mqtt": "done", "tailscale": "attention"}
    assert not job["running"] and job["finished"]
    assert [c[1] for c in sup.calls if c[0] == "install"] == ["core_mosquitto", "45df7312_zigbee2mqtt", "a0d7b954_tailscale"]
    assert [c[1] for c in sup.calls if c[0] == "add_repo"] == ["https://github.com/zigbee2mqtt/hassio-zigbee2mqtt", "https://github.com/hassio-addons/repository"]
    assert all(a.state == AddonState.STARTED for a in sup.installed.values())
    z = sup.installed["45df7312_zigbee2mqtt"].options
    assert z["serial"]["port"] == PORT
    assert z["mqtt"]["server"] == "mqtt://core-mosquitto:1883" and z["mqtt"]["user"] == "addons" and z["mqtt"]["password"] == "s3cret"
    assert hass.config_entries.flow.configured == [("f1", {})]  # MQTT confirmado


def test_already_installed_changes_nothing():
    hass = make_hass(mqtt_entries=True)
    sup = FakeSupervisor(installed=[
        Addon("core_mosquitto", AddonState.STARTED, boot=AddonBoot.AUTO),
        Addon("45df7312_zigbee2mqtt", AddonState.STARTED, boot=AddonBoot.AUTO, options={"mqtt": {"user": "x", "server": "mqtt://h:1"}, "serial": {"port": "/dev/serial/by-id/mi-adaptador"}}),
        Addon("a0d7b954_tailscale", AddonState.STARTED, boot=AddonBoot.AUTO),
    ])
    before = {k: dict(a.options) for k, a in sup.installed.items()}
    job = run(hass, sup, ["mosquitto", "zigbee2mqtt", "tailscale"], port=PORT)
    assert states(job) == {"mosquitto": "done", "zigbee2mqtt": "done", "tailscale": "done"}
    assert sup.calls == []  # ni instala, ni toca opciones, ni reinicia nada
    assert {k: dict(a.options) for k, a in sup.installed.items()} == before
    assert hass.config_entries.flow.configured == []


def test_z2m_without_adapter_is_not_started():
    hass, sup = make_hass(mqtt_entries=True), FakeSupervisor(installed=[Addon("core_mosquitto", AddonState.STARTED, boot=AddonBoot.AUTO)])
    job = run(hass, sup, ["zigbee2mqtt"], port=None)
    assert states(job) == {"zigbee2mqtt": "attention"}
    assert sup.installed["45df7312_zigbee2mqtt"].state == AddonState.STOPPED
    assert "adaptador" in job["steps"][0]["detail"].lower()
    assert sup.installed["45df7312_zigbee2mqtt"].options["mqtt"]["user"] == "addons"  # las credenciales sí quedan listas


def test_existing_z2m_config_is_never_overwritten():
    hass = make_hass(mqtt_entries=True)
    sup = FakeSupervisor(installed=[Addon("45df7312_zigbee2mqtt", AddonState.STOPPED, boot=AddonBoot.AUTO,
                                          options={"mqtt": {"user": "otro", "password": "p", "server": "mqtt://otro:1"}, "serial": {"port": "/dev/serial/by-id/viejo"}})])
    job = run(hass, sup, ["zigbee2mqtt"], port=PORT)
    o = sup.installed["45df7312_zigbee2mqtt"].options
    assert o["serial"]["port"] == "/dev/serial/by-id/viejo" and o["mqtt"]["user"] == "otro"
    assert not any(c[0] == "options" and isinstance(c[2].config, dict) for c in sup.calls)
    assert states(job) == {"zigbee2mqtt": "done"}


def test_failure_in_mosquitto_skips_zigbee_but_continues_tailscale():
    hass, sup = make_hass(), FakeSupervisor(fail_install={"core_mosquitto"})
    job = run(hass, sup, ["mosquitto", "zigbee2mqtt", "tailscale"], port=PORT)
    assert states(job) == {"mosquitto": "error", "zigbee2mqtt": "skipped", "tailscale": "attention"}
    assert "fallo simulado" in job["steps"][0]["detail"]
    assert not job["running"]


def test_z2m_fails_clearly_without_a_broker():
    hass, sup = make_hass(mqtt_entries=True), FakeSupervisor()
    job = run(hass, sup, ["zigbee2mqtt"], port=PORT, creds={})
    assert states(job) == {"zigbee2mqtt": "error"} and "Mosquitto" in job["steps"][0]["detail"]


def test_second_install_is_refused_while_running():
    hass = make_hass()
    hass.data[services._JOB_KEY] = {"running": True, "finished": None, "steps": []}
    assert services.async_start_install(hass, ["mosquitto"]) is False


def test_status_without_supervisor():
    with patch.object(services, "is_hassio", lambda h: False):
        res = asyncio.run(services.async_status(make_hass()))
    assert res["supervisor"] is False and res["services"] == {}


def test_serial_devices_only_stable_paths():
    async def raw_send(path, method="get"):
        return {"data": {"devices": [
            {"subsystem": "tty", "by_id": PORT, "dev_path": "/dev/ttyUSB0"},
            {"subsystem": "tty", "by_id": "", "dev_path": "/dev/ttyS0"},
            {"subsystem": "usb", "by_id": "/dev/serial/by-id/otra", "dev_path": "/dev/x"},
        ]}}
    with patch.object(services, "_raw", lambda h: types.SimpleNamespace(send_command=raw_send)):
        res = asyncio.run(services._serial_devices(make_hass()))
    assert res == [{"path": PORT, "name": "usb-1a86_USB_Serial-if00-port0"}]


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
