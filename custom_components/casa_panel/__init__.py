"""Casa Panel: panel propio (usuario + instalador) sobre Home Assistant.

El panel se autodescubre desde las entidades/áreas de la instalación; lo único que
guarda el backend es lo que el instalador personaliza (visibilidad, nombres, estancias).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import logging
import re
import time
from pathlib import Path

import voluptuous as vol

from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.frontend import async_remove_panel
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration

from . import active, alerts, heating, history_read, mixed, outputs, profile, services, tsched, virtual, zwave
from .const import (
    BG_DIR,
    BG_MAX_BYTES,
    BG_URL,
    DEFAULT_CONFIG,
    DOMAIN,
    PANEL_URL,
    STATIC_URL,
    STORAGE_KEY,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)

_OPT_STR = vol.Any(str, None)
def _tsched_schema(value):
    try:
        return tsched.validate(value)
    except ValueError as err:
        raise vol.Invalid(str(err)) from err


def _outputs_schema(value):
    try:
        return outputs.validate(value)
    except ValueError as err:
        raise vol.Invalid(str(err)) from err


_ENTITY_RE = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
_TEMP_DOMAINS = ("sensor", "number", "input_number")
_SETPOINT_DOMAINS = ("number", "input_number")


def _entity_in(domains):
    """Un entity_id de uno de esos dominios."""
    def check(value):
        if not isinstance(value, str) or not _ENTITY_RE.match(value) or value.split(".")[0] not in domains:
            raise vol.Invalid(f"debe ser una entidad de {', '.join(domains)}")
        return value
    return check


_BG_URL_RE = re.compile(r"^/casa_panel_bg/[0-9a-f]{12}\.jpg(\?v=\d{1,12})?$")


def _bg_name(room: str) -> str:
    """Nombre de archivo estable y seguro para una estancia (nunca se usa el texto del usuario como ruta)."""
    return hashlib.sha1(room.strip().casefold().encode("utf-8")).hexdigest()[:12] + ".jpg"


def _panel_valid(value):
    """Valida una vista de máquina propia con las mismas reglas que la de un perfil."""
    try:
        return profile.validate_panel(value)
    except profile.ProfileError as err:
        raise vol.Invalid(f"Vista de máquina: {err}") from err


def _unique_ids(items):
    ids = [m["id"] for m in items]
    if len(set(ids)) != len(ids):
        raise vol.Invalid("Vistas de máquina: hay dos con el mismo id")
    return items


_MACHINE_VIEW = vol.Schema(
    {vol.Required("id"): vol.All(str, vol.Match(r"^[a-z0-9_]{1,20}$")),
     vol.Optional("profile"): vol.All(str, vol.Match(r"^[a-z0-9_]{0,40}$")),
     vol.Optional("prefix"): vol.All(str, vol.Match(r"^[a-z0-9_]{0,60}$")),
     vol.Optional("name"): vol.All(str, vol.Length(max=40)),
     vol.Optional("panel"): _panel_valid},   # vista propia (generada desde un dispositivo o importada): manda sobre la del perfil
    extra=vol.PREVENT_EXTRA,
)


def _int_in(lo, hi):
    def check(v):
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise vol.Invalid(f"debe ser un entero de {lo} a {hi}")
        return v
    return check


_ALERTS_SCHEMA = vol.Schema(
    {vol.Optional("on"): bool,
     vol.Optional("notify"): vol.All([vol.All(str, vol.Match(alerts.NOTIFY_RE))], vol.Length(max=5)),
     vol.Optional("kinds"): vol.Schema({vol.Optional(k): bool for k in alerts.KINDS}, extra=vol.PREVENT_EXTRA),
     vol.Optional("offline_min"): _int_in(1, 1440), vol.Optional("disagree_min"): _int_in(5, 1440), vol.Optional("repeat_hours"): _int_in(1, 168)},
    extra=vol.PREVENT_EXTRA,
)


CONFIG_SCHEMA_WS = vol.Schema(
    {
        vol.Optional("title"): vol.All(str, vol.Length(max=60)),
        vol.Optional("hidden"): [str],
        vol.Optional("shown"): [str],
        vol.Optional("names"): {str: vol.All(str, vol.Length(max=80))},
        vol.Optional("rooms"): {str: vol.All(str, vol.Length(max=80))},
        vol.Optional("energy"): {vol.Optional("consumo"): _OPT_STR, vol.Optional("solar"): _OPT_STR},
        vol.Optional("types"): vol.All(
            [
                vol.Schema(
                    {
                        vol.Required("id"): vol.All(str, vol.Length(min=1, max=40)),
                        vol.Required("name"): vol.All(str, vol.Length(min=1, max=40)),
                        vol.Optional("icon"): vol.All(str, vol.Length(max=8)),
                    },
                    extra=vol.PREVENT_EXTRA,
                )
            ],
            vol.Length(max=50),
        ),
        vol.Optional("cats"): {str: vol.All(str, vol.Length(max=40))},
        vol.Optional("bg"): {vol.All(str, vol.Length(min=1, max=80)): vol.All(str, vol.Match(_BG_URL_RE))},
        vol.Optional("tsched"): _tsched_schema,
        vol.Optional("outputs"): _outputs_schema,
        vol.Optional("machines"): vol.All([_MACHINE_VIEW], vol.Length(max=6), _unique_ids),
        vol.Optional("alerts"): _ALERTS_SCHEMA,
        vol.Optional("machine"): vol.Schema(
            {vol.Optional("profile"): vol.All(str, vol.Match(r"^[a-z0-9_]{0,40}$")), vol.Optional("prefix"): vol.All(str, vol.Match(r"^[a-z0-9_]{0,60}$")),
             vol.Optional("panel"): _panel_valid},   # vista propia (generada desde un dispositivo o importada): manda sobre la del perfil
            extra=vol.PREVENT_EXTRA,
        ),
        vol.Optional("therms"): vol.All(
            [
                vol.Schema(
                    {
                        vol.Required("id"): vol.All(str, vol.Length(min=1, max=40)),
                        vol.Required("name"): vol.All(str, vol.Length(max=80)),
                        vol.Required("temp"): _entity_in(_TEMP_DOMAINS),
                        vol.Optional("setpoint"): _entity_in(_SETPOINT_DOMAINS),
                        vol.Optional("room"): vol.All(str, vol.Length(max=80)),
                    },
                    extra=vol.PREVENT_EXTRA,
                )
            ],
            vol.Length(max=200),
        ),
        vol.Optional("groups"): vol.All(
            [
                vol.Schema(
                    {
                        vol.Required("id"): vol.All(str, vol.Length(min=1, max=40)),
                        vol.Required("name"): vol.All(str, vol.Length(max=80)),
                        vol.Required("members"): vol.All([str], vol.Length(max=50)),
                        vol.Optional("room"): vol.All(str, vol.Length(max=80)),
                    },
                    extra=vol.PREVENT_EXTRA,
                )
            ],
            vol.Length(max=100),
        ),
    },
    extra=vol.PREVENT_EXTRA,
)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    websocket_api.async_register_command(hass, ws_get_config)
    websocket_api.async_register_command(hass, ws_set_config)
    websocket_api.async_register_command(hass, ws_tsched_set)
    websocket_api.async_register_command(hass, ws_outputs_set)
    websocket_api.async_register_command(hass, ws_outputs_global)
    websocket_api.async_register_command(hass, ws_outputs_status)
    websocket_api.async_register_command(hass, ws_machine_panel)
    websocket_api.async_register_command(hass, ws_machine_detect)
    websocket_api.async_register_command(hass, ws_alerts_status)
    websocket_api.async_register_command(hass, ws_alerts_test)
    websocket_api.async_register_command(hass, ws_tsched_mode)
    websocket_api.async_register_command(hass, ws_upload_bg)
    websocket_api.async_register_command(hass, ws_delete_bg)
    websocket_api.async_register_command(hass, ws_services_status)
    websocket_api.async_register_command(hass, ws_services_install)
    websocket_api.async_register_command(hass, ws_zwave_status)
    websocket_api.async_register_command(hass, ws_zwave_setup)
    websocket_api.async_register_command(hass, ws_vt_list)
    websocket_api.async_register_command(hass, ws_vt_create)
    websocket_api.async_register_command(hass, ws_vt_delete)
    websocket_api.async_register_command(hass, ws_mixed_create)
    websocket_api.async_register_command(hass, ws_mixed_update)
    websocket_api.async_register_command(hass, ws_mixed_set)
    websocket_api.async_register_command(hass, ws_heating_get)
    websocket_api.async_register_command(hass, ws_heating_set)
    websocket_api.async_register_command(hass, ws_heating_reset)
    websocket_api.async_register_command(hass, ws_heating_arm)
    websocket_api.async_register_command(hass, ws_heating_disarm)
    websocket_api.async_register_command(hass, ws_heating_import_learning)
    websocket_api.async_register_command(hass, ws_heating_model_bootstrap)
    websocket_api.async_register_command(hass, ws_heating_audit)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
    saved = await store.async_load() or {}
    hass.data[DOMAIN] = {"store": store, "config": {**DEFAULT_CONFIG, **saved}}
    # La plataforma climate crea las entidades de los termostatos virtuales guardados.
    await hass.config_entries.async_forward_entry_setups(entry, ["climate"])
    # Cerebro de calefacción en modo sombra: solo lee y compara, no escribe en ningún dispositivo.
    shadow = heating.Shadow(hass)
    await shadow.async_load()
    hass.data[DOMAIN]["heating"] = shadow
    runner = tsched.Runner(hass, lambda: hass.data[DOMAIN]["config"])
    runner.start()
    hass.data[DOMAIN]["tsched"] = runner
    out_runner = outputs.Runner(hass, lambda: hass.data[DOMAIN]["config"])
    out_runner.start()
    hass.data[DOMAIN]["outputs"] = out_runner
    alert_runner = alerts.Runner(
        hass, lambda: hass.data[DOMAIN]["config"],
        lambda: {"mode": shadow.cfg.get("mode"), "cmp": shadow.last_cmp, "roles": shadow.cfg.get("roles") or {},
                 "active_stop": shadow.gov.reason if shadow.gov.auto_stop and not shadow.gov.armed else None},
        lambda cfg: _load_views(hass, cfg),
    )
    alert_runner.start()
    hass.data[DOMAIN]["alerts"] = alert_runner

    if not hass.data.get(f"{DOMAIN}_static"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
        )
        hass.data[f"{DOMAIN}_static"] = True

    bg_dir = Path(hass.config.path(BG_DIR))
    await hass.async_add_executor_job(lambda: bg_dir.mkdir(parents=True, exist_ok=True))
    if not hass.data.get(f"{DOMAIN}_bg_static"):
        await hass.http.async_register_static_paths([StaticPathConfig(BG_URL, str(bg_dir), False)])
        hass.data[f"{DOMAIN}_bg_static"] = True

    version = (await async_get_integration(hass, DOMAIN)).version
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name="casa-panel",
        frontend_url_path=PANEL_URL,
        module_url=f"{STATIC_URL}/casa-panel.js?v={version}",
        sidebar_title="Casa",
        sidebar_icon="mdi:home-variant",
        require_admin=False,
        config={"version": str(version)},
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    async_remove_panel(hass, PANEL_URL)
    runner = hass.data.get(DOMAIN, {}).get("tsched")
    if runner is not None:
        runner.stop()
    out_runner = hass.data.get(DOMAIN, {}).get("outputs")
    if out_runner is not None:
        out_runner.stop()
    alert_runner = hass.data.get(DOMAIN, {}).get("alerts")
    if alert_runner is not None:
        alert_runner.stop()
    shadow = hass.data.get(DOMAIN, {}).get("heating")
    if shadow is not None:
        await shadow.async_close()
    ok = await hass.config_entries.async_unload_platforms(entry, ["climate"])
    hass.data.pop(f"{DOMAIN}_vt_add_entities", None)
    hass.data.pop(DOMAIN, None)
    return ok


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/tsched_set", vol.Required("key"): vol.All(str, vol.Length(min=1, max=80)), vol.Required("entry"): dict}
)
@websocket_api.async_response
async def ws_tsched_set(hass, connection, msg):
    """Guarda el horario de un termostato (lo puede hacer cualquier usuario del panel)."""
    data = hass.data.get(DOMAIN)
    if data is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    key = msg["key"]
    if not tsched.known(hass, data["config"], key):
        connection.send_error(msg["id"], "unknown_thermostat", "Ese termostato no existe")
        return
    try:
        entry = tsched.validate({key: msg["entry"]})[key]
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_config", str(err))
        return
    old = dict(data["config"].get("tsched", {}))
    data["config"]["tsched"] = {**old, key: entry}
    await data["store"].async_save(data["config"])
    data["tsched"].config_changed(old, data["config"]["tsched"])
    connection.send_result(msg["id"], {"entry": entry})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/tsched_mode", vol.Required("key"): vol.All(str, vol.Length(min=1, max=80)), vol.Required("mode"): vol.In(["comfort", "eco", "auto"])}
)
@websocket_api.async_response
async def ws_tsched_mode(hass, connection, msg):
    """Confort y Eco fijan la consigna ya y dejan el horario en pausa; Auto retoma el horario."""
    data = hass.data.get(DOMAIN)
    if data is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    key, mode = msg["key"], msg["mode"]
    old = dict(data["config"].get("tsched", {}))
    cur = dict(old.get(key) or {})
    if not tsched.known(hass, data["config"], key):
        connection.send_error(msg["id"], "unknown_thermostat", "Ese termostato no existe")
        return
    if "comfort" not in cur or "eco" not in cur:
        connection.send_error(msg["id"], "invalid_config", "Configura primero las consignas de confort y ahorro en la programación horaria")
        return
    if mode == "auto" and not cur.get("plan"):
        connection.send_error(msg["id"], "invalid_config", "Pinta al menos una franja de confort para usar el modo automático")
        return
    cur["on"] = mode == "auto"
    data["config"]["tsched"] = {**old, key: cur}
    await data["store"].async_save(data["config"])
    runner = data["tsched"]
    if mode == "auto":
        runner.config_changed(old, data["config"]["tsched"])
    else:
        await runner.apply_now(key, "on" if mode == "comfort" else "off", cur["comfort"] if mode == "comfort" else cur["eco"])
    connection.send_result(msg["id"], {"entry": cur})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/outputs_set", vol.Required("key"): vol.All(str, vol.Length(min=1, max=80)), vol.Required("entry"): dict}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_outputs_set(hass, connection, msg):
    """Guarda los relés que sigue un termostato. Escribe en equipos reales, así que solo lo hace el instalador."""
    data = hass.data.get(DOMAIN)
    if data is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    key = msg["key"]
    if not outputs.known(hass, data["config"], key):
        connection.send_error(msg["id"], "unknown_thermostat", "Ese termostato no existe o no tiene temperatura y consigna propias")
        return
    cur = data["config"].get("outputs") or outputs.DEFAULT
    try:
        new = outputs.validate({"mode": cur.get("mode", "heat"), "margin": cur.get("margin", outputs.DEFAULT_MARGIN),
                                "dew": cur.get("dew"), "items": {**(cur.get("items") or {}), key: msg["entry"]}})
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_config", str(err))
        return
    e = new["items"][key]
    if not e["on"] and not e["switches"]:
        del new["items"][key]
    data["config"]["outputs"] = new
    await data["store"].async_save(data["config"])
    data["outputs"].config_changed()
    connection.send_result(msg["id"], {"outputs": new})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/outputs_global", vol.Optional("mode"): vol.In(list(outputs.MODES)), vol.Optional("margin"): vol.Any(int, float),
     vol.Optional("dew"): dict}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_outputs_global(hass, connection, msg):
    """Modo global (calor o frío) y margen de histéresis de todas las salidas."""
    data = hass.data.get(DOMAIN)
    if data is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    cur = data["config"].get("outputs") or outputs.DEFAULT
    try:
        new = outputs.validate({"mode": msg.get("mode", cur.get("mode", "heat")), "margin": msg.get("margin", cur.get("margin", outputs.DEFAULT_MARGIN)),
                                "dew": msg.get("dew", cur.get("dew")), "items": cur.get("items") or {}})
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_config", str(err))
        return
    data["config"]["outputs"] = new
    await data["store"].async_save(data["config"])
    data["outputs"].config_changed()
    connection.send_result(msg["id"], {"outputs": new})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/outputs_status"})
@websocket_api.require_admin
@callback
def ws_outputs_status(hass, connection, msg):
    data = hass.data.get(DOMAIN)
    if data is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    connection.send_result(msg["id"], data["outputs"].status())


def _configured_machines(cfg: dict) -> list[dict]:
    """Las vistas de máquina de la casa. Una casa guardada con la versión de una sola vista se lee como una."""
    if cfg.get("machines"):
        return list(cfg["machines"])
    old = cfg.get("machine") or {}
    return [{"id": "main", **old}] if (old.get("profile") or old.get("panel")) else []


async def _load_views(hass, cfg: dict) -> list[dict]:
    """Las vistas de máquina de la casa con su diseño y su prefijo ya resueltos. Una que no se pueda cargar se salta."""
    views = []
    for m in _configured_machines(cfg):
        pid, panel = m.get("profile", ""), m.get("panel")
        if panel is None and pid:
            try:
                panel = (await hass.async_add_executor_job(profile.load, pid)).get("panel")
            except profile.ProfileError as err:
                _LOGGER.warning("Vista de máquina: %s", err)
        if panel is None:
            continue
        ppre = panel.get("prefix", "")
        prefix = "" if ppre == "" else (m.get("prefix") or ppre)   # una vista de ids completos no lleva prefijo
        views.append({"id": m["id"], "name": m.get("name") or panel.get("nav", ""), "profile": pid, "panel": panel, "prefix": prefix})
    return views


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/machine_panel"})
@websocket_api.async_response
async def ws_machine_panel(hass, connection, msg):
    """Vistas de máquina de la casa (cualquier usuario) y, para el instalador, los diseños disponibles."""
    data = hass.data.get(DOMAIN)
    if data is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    views = await _load_views(hass, data["config"])
    available = await hass.async_add_executor_job(profile.panels) if connection.user.is_admin else []
    first = views[0] if views else {"profile": "", "panel": None, "prefix": ""}
    connection.send_result(msg["id"], {"views": views, "profile": first["profile"], "panel": first["panel"], "prefix": first["prefix"], "available": available})


def _detect_machines(ids: list[str], taken: set[tuple[str, str]], wanted_profile: str) -> dict:
    """Equipos conocidos que hay en la casa (por el prefijo de sus entidades) y, si se pide, los roles del cerebro."""
    found = []
    for item in profile.panels():
        try:
            panel = profile.load(item["id"])["panel"]
        except (profile.ProfileError, KeyError):
            continue
        for hit in profile.detect_prefixes(profile.panel_items(panel), ids):
            if hit["prefix"] and (item["id"], hit["prefix"]) not in taken:
                found.append({"profile": item["id"], "name": item["name"], "nav": item["nav"], **hit})
    found.sort(key=lambda x: (-x["found"] / max(x["total"], 1), x["name"]))
    roles = []
    if wanted_profile:
        try:
            roles = profile.detect_roles(profile.load(wanted_profile), ids)
        except profile.ProfileError:
            roles = []
    return {"machines": found, "roles": roles}


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/machine_detect", vol.Optional("profile"): vol.All(str, vol.Match(r"^[a-z0-9_]{0,40}$"))})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_machine_detect(hass, connection, msg):
    """Busca en la casa los equipos que Casa Panel conoce, sin que el instalador escriba ningún prefijo."""
    data = hass.data.get(DOMAIN)
    if data is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    ids = list(hass.states.async_entity_ids())
    taken = set()
    for m in _configured_machines(data["config"]):
        if m.get("profile"):
            taken.add((m["profile"], m.get("prefix") or ""))
    result = await hass.async_add_executor_job(_detect_machines, ids, taken, msg.get("profile", ""))
    connection.send_result(msg["id"], result)


def _notify_services(hass) -> list[str]:
    """Servicios de notificación que existen en esta casa (los móviles primero)."""
    names = [f"notify.{k}" for k in hass.services.async_services().get("notify", {}) if k != "send_message"]
    return sorted(names, key=lambda n: (not n.startswith("notify.mobile_app_"), n))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/alerts_status"})
@websocket_api.require_admin
@callback
def ws_alerts_status(hass, connection, msg):
    """Servicios de notificación disponibles y lo último que se ha avisado."""
    data = hass.data.get(DOMAIN)
    runner = data.get("alerts") if data else None
    if runner is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    connection.send_result(msg["id"], {**runner.status(), "services": _notify_services(hass)})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/alerts_test", vol.Optional("notify"): vol.All([vol.All(str, vol.Match(alerts.NOTIFY_RE))], vol.Length(max=5))})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_alerts_test(hass, connection, msg):
    """Manda un aviso de prueba a los servicios elegidos (o a los guardados) para comprobar que llegan."""
    data = hass.data.get(DOMAIN)
    runner = data.get("alerts") if data else None
    if runner is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    services = msg.get("notify") or alerts.normalize(data["config"].get("alerts"))["notify"]
    if not services:
        connection.send_error(msg["id"], "no_target", "Elige primero a qué dispositivo avisar")
        return
    connection.send_result(msg["id"], await runner.send_test(services, data["config"].get("title") or "Casa"))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/get_config"})
@callback
def ws_get_config(hass, connection, msg):
    data = hass.data.get(DOMAIN)
    if data is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    connection.send_result(
        msg["id"], {"config": data["config"], "is_admin": connection.user.is_admin}
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/set_config", vol.Required("config"): dict}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_set_config(hass, connection, msg):
    data = hass.data.get(DOMAIN)
    if data is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel no está cargado")
        return
    try:
        clean = CONFIG_SCHEMA_WS(msg["config"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_config", str(err))
        return
    # Los horarios de los termostatos los guardan sus propios comandos: el borrador del Instalador no los pisa.
    clean["tsched"] = data["config"].get("tsched", {})
    # Igual con las salidas de los termostatos: las guardan sus propios comandos.
    clean["outputs"] = data["config"].get("outputs", outputs.DEFAULT)
    data["config"] = {**DEFAULT_CONFIG, **clean}
    await data["store"].async_save(data["config"])
    connection.send_result(msg["id"], {"config": data["config"]})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/upload_bg",
        vol.Required("room"): vol.All(str, vol.Length(min=1, max=80)),
        vol.Required("data"): vol.All(str, vol.Length(max=BG_MAX_BYTES * 4 // 3 + 16)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_upload_bg(hass, connection, msg):
    """Guarda el fondo de una estancia (JPEG en base64, ya reducido por el panel)."""
    try:
        raw = base64.b64decode(msg["data"], validate=True)
    except (binascii.Error, ValueError):
        connection.send_error(msg["id"], "invalid_image", "La imagen no es válida")
        return
    if len(raw) > BG_MAX_BYTES:
        connection.send_error(msg["id"], "too_large", "La imagen es demasiado grande")
        return
    if not raw.startswith(b"\xff\xd8\xff"):
        connection.send_error(msg["id"], "invalid_image", "Solo se admiten imágenes JPEG")
        return
    name = _bg_name(msg["room"])
    path = Path(hass.config.path(BG_DIR)) / name
    await hass.async_add_executor_job(path.write_bytes, raw)
    connection.send_result(msg["id"], {"url": f"{BG_URL}/{name}?v={int(time.time())}"})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/delete_bg", vol.Required("room"): vol.All(str, vol.Length(min=1, max=80))}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_bg(hass, connection, msg):
    path = Path(hass.config.path(BG_DIR)) / _bg_name(msg["room"])
    await hass.async_add_executor_job(lambda: path.unlink(missing_ok=True))
    connection.send_result(msg["id"], {})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/services_status"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_services_status(hass, connection, msg):
    """Estado de Mosquitto, Zigbee2MQTT y Tailscale (solo con Supervisor)."""
    try:
        connection.send_result(msg["id"], await services.async_status(hass))
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("No se pudo consultar Supervisor: %s", err)
        connection.send_error(msg["id"], "supervisor_error", str(err) or type(err).__name__)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/services_install",
        vol.Required("services"): vol.All([vol.In(list(services.SERVICES))], vol.Length(min=1, max=3)),
        vol.Optional("zigbee_port"): vol.All(str, vol.Match(r"^/dev/serial/by-id/[\w:+\-][\w.:+\-]*$")),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_services_install(hass, connection, msg):
    """Instala (en segundo plano) los servicios pedidos. El progreso se consulta con services_status."""
    if not services.is_hassio(hass):
        connection.send_error(msg["id"], "no_supervisor", "Esta instalación no tiene Supervisor")
        return
    started = services.async_start_install(hass, msg["services"], msg.get("zigbee_port"))
    connection.send_result(msg["id"], {"started": started})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/zwave_status"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_zwave_status(hass, connection, msg):
    """Entradas Z-Wave JS de la casa y estado del alta guiada."""
    connection.send_result(msg["id"], zwave.async_status(hass))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/zwave_setup",
        vol.Required("action"): vol.In(["start", "choose", "cancel"]),
        vol.Optional("usb_path"): vol.All(str, vol.Match(r"^/dev/[\w.:+\-/]{1,200}$")),
        vol.Optional("rf_region"): vol.In(zwave.REGIONS),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_zwave_setup(hass, connection, msg):
    """Alta guiada de Z-Wave JS: start abre el asistente, choose elige adaptador y región, cancel lo cierra."""
    action = msg["action"]
    if action == "cancel":
        await zwave.async_cancel(hass)
        connection.send_result(msg["id"], {"ok": True})
        return
    if not zwave.is_hassio(hass):
        connection.send_error(msg["id"], "no_supervisor", "Esta instalación no tiene Supervisor")
        return
    if action == "start":
        connection.send_result(msg["id"], {"result": zwave.async_start(hass)})
        return
    if "usb_path" not in msg:
        connection.send_error(msg["id"], "invalid_format", "Falta el adaptador")
        return
    try:
        done = zwave.async_choose(hass, msg["usb_path"], msg.get("rf_region") or zwave.DEFAULT_REGION)
    except zwave.ZwaveError as err:
        connection.send_error(msg["id"], "invalid_choice", str(err))
        return
    connection.send_result(msg["id"], {"result": "started" if done else "not_waiting"})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/vt_list"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_vt_list(hass, connection, msg):
    """Termostatos virtuales creados por Casa Panel."""
    connection.send_result(msg["id"], await virtual.async_list(hass))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/vt_create",
        vol.Required("name"): vol.All(str, vol.Length(min=1, max=60)),
        vol.Optional("heater"): vol.Any(None, vol.Match(r"^(switch|fan|input_boolean)\.[a-z0-9_]+$")),
        vol.Optional("cooler"): vol.Any(None, vol.Match(r"^(switch|fan|input_boolean)\.[a-z0-9_]+$")),
        vol.Optional("fan"): vol.Any(None, vol.Match(r"^(switch|fan|input_boolean)\.[a-z0-9_]+$")),
        vol.Required("sensors"): vol.All([vol.Match(r"^sensor\.[a-z0-9_]+$")], vol.Length(min=1, max=6)),
        vol.Optional("kind"): vol.In(list(virtual.KINDS)),
        vol.Optional("humidity"): vol.Any(None, "", vol.Match(r"^sensor\.[a-z0-9_]+$")),
        vol.Optional("dew"): vol.Any(None, dict),
        vol.Optional("modes"): vol.All([vol.In(list(virtual.ALL_MODES))], vol.Length(min=1, max=3)),
        vol.Optional("cold_tolerance"): vol.All(vol.Coerce(float), vol.Range(min=0, max=5)),
        vol.Optional("hot_tolerance"): vol.All(vol.Coerce(float), vol.Range(min=0, max=5)),
        vol.Optional("min_cycle_s"): vol.All(int, vol.Range(min=0, max=3600)),
        vol.Optional("target_heat"): vol.All(vol.Coerce(float), vol.Range(min=0, max=45)),
        vol.Optional("target_cool"): vol.All(vol.Coerce(float), vol.Range(min=0, max=45)),
        vol.Optional("min_temp"): vol.All(vol.Coerce(float), vol.Range(min=0, max=40)),
        vol.Optional("max_temp"): vol.All(vol.Coerce(float), vol.Range(min=5, max=45)),
        vol.Optional("step"): vol.In(list(virtual.STEPS)),
        vol.Optional("room"): vol.All(str, vol.Length(max=80)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_vt_create(hass, connection, msg):
    """Crea un termostato virtual (salidas de calor, frío y ventilador + sondas) con el motor propio de Casa Panel."""
    spec = {k: v for k, v in msg.items() if k not in ("id", "type", "room")}
    try:
        item = await virtual.async_create(hass, spec)
    except virtual.VirtualError as err:
        connection.send_error(msg["id"], "vt_error", str(err))
        return
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("No se pudo crear el termostato virtual: %s", err)
        connection.send_error(msg["id"], "vt_error", str(err) or type(err).__name__)
        return
    # HA cuelga el termostato del dispositivo del interruptor y le antepone su nombre
    # («luz_techo javier»): el panel lo muestra con el nombre elegido y en la estancia elegida.
    cfg = await _vt_config(hass, item["climate"], name=item["name"], room=msg.get("room"))
    connection.send_result(msg["id"], {**item, "config": cfg})


# OJO: `id` lo usa Home Assistant para numerar cada mensaje; el identificador del termostato va en `vt_id`.
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/vt_delete", vol.Required("vt_id"): vol.Match(r"^[0-9a-f]{8}$")})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_vt_delete(hass, connection, msg):
    """Borra un termostato virtual creado por Casa Panel."""
    item = next((i for i in await virtual.async_list(hass) if i["id"] == msg["vt_id"]), None)
    deleted = await virtual.async_delete(hass, msg["vt_id"])
    cfg = await _vt_config(hass, item["climate"]) if deleted and item else None
    connection.send_result(msg["id"], {"deleted": deleted, "config": cfg})


_MIXED_FIELDS = {
    vol.Required("name"): vol.All(str, vol.Length(min=1, max=60)),
    vol.Required("sensors"): vol.All([vol.Match(r"^sensor\.[a-z0-9_]+$")], vol.Length(min=1, max=6)),
    vol.Optional("humidity"): vol.Any(None, "", vol.Match(r"^sensor\.[a-z0-9_]+$")),
    vol.Optional("dew"): vol.Any(None, dict),
    vol.Required("equipment"): vol.All([dict], vol.Length(min=1, max=mixed.MAX_EQUIPMENT)),
    vol.Optional("min_temp"): vol.All(vol.Coerce(float), vol.Range(min=0, max=40)),
    vol.Optional("max_temp"): vol.All(vol.Coerce(float), vol.Range(min=5, max=45)),
    vol.Optional("target_heat"): vol.All(vol.Coerce(float), vol.Range(min=0, max=45)),
    vol.Optional("target_cool"): vol.All(vol.Coerce(float), vol.Range(min=0, max=45)),
    vol.Optional("step"): vol.In(list(mixed.STEPS)),
    vol.Optional("room"): vol.All(str, vol.Length(max=80)),
}


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/mixed_create", **_MIXED_FIELDS})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_mixed_create(hass, connection, msg):
    """Crea un termostato mixto: una temperatura y una consigna que gobiernan varios equipos."""
    spec = {k: v for k, v in msg.items() if k not in ("id", "type", "room")}
    try:
        item = await mixed.async_create(hass, spec)
    except mixed.MixedError as err:
        connection.send_error(msg["id"], "mixed_error", str(err))
        return
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("No se pudo crear el termostato mixto: %s", err)
        connection.send_error(msg["id"], "mixed_error", str(err) or type(err).__name__)
        return
    cfg = await _vt_config(hass, item["climate"], name=item["name"], room=msg.get("room"))
    connection.send_result(msg["id"], {**item, "config": cfg})


# OJO: `id` lo usa Home Assistant para numerar cada mensaje; el identificador del termostato va en `mx_id`.
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/mixed_update", vol.Required("mx_id"): vol.Match(r"^[0-9a-f]{8}$"), **_MIXED_FIELDS})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_mixed_update(hass, connection, msg):
    """Cambia la configuración de un termostato mixto sin perder su entidad."""
    spec = {k: v for k, v in msg.items() if k not in ("id", "type", "mx_id", "room")}
    try:
        item = await mixed.async_update(hass, msg["mx_id"], spec)
    except mixed.MixedError as err:
        connection.send_error(msg["id"], "mixed_error", str(err))
        return
    cfg = await _vt_config(hass, item["climate"], name=item["name"], room=msg.get("room"))
    connection.send_result(msg["id"], {**item, "config": cfg})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/mixed_set",
        vol.Required("entity"): vol.Match(r"^climate\.[a-z0-9_]+$"),
        vol.Required("equipment"): vol.All(str, vol.Match(r"^[a-z0-9_]{1,16}$")),
        vol.Optional("on"): bool,
        vol.Optional("mode"): vol.In(["heat", "cool", "fan_only"]),
        vol.Optional("speed"): vol.In(["off", "auto", *mixed.SPEED_KEYS]),
        vol.Optional("target_heat"): vol.All(vol.Coerce(float), vol.Range(min=0, max=45)),
        vol.Optional("target_cool"): vol.All(vol.Coerce(float), vol.Range(min=0, max=45)),
    }
)
@websocket_api.async_response
async def ws_mixed_set(hass, connection, msg):
    """Enciende, apaga o cambia el modo o la velocidad de un equipo de un termostato mixto. Lo puede usar cualquier usuario del panel."""
    ent = next((e for e in hass.data.get(mixed.MIXED_KEY, {}).values() if e.entity_id == msg["entity"]), None)
    if ent is None:
        connection.send_error(msg["id"], "not_found", "Ese termostato mixto no existe")
        return
    try:
        await ent.async_set_equipment(msg["equipment"], on=msg.get("on"), mode=msg.get("mode"), speed=msg.get("speed"),
                                      target_heat=msg.get("target_heat"), target_cool=msg.get("target_cool"))
    except ValueError as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(msg["id"], {"ok": True})


async def _vt_config(hass, climate, name=None, room=None):
    """Pone (o, sin nombre, quita) el nombre y la estancia de un termostato virtual en la configuración del panel."""
    data = hass.data.get(DOMAIN)
    if data is None:
        return None
    cfg = {**data["config"], "names": dict(data["config"].get("names", {})), "rooms": dict(data["config"].get("rooms", {}))}
    if name is None:
        cfg["names"].pop(climate, None)
        cfg["rooms"].pop(climate, None)
    else:
        cfg["names"][climate] = name[:80]
        if room:
            cfg["rooms"][climate] = room
    data["config"] = cfg
    await data["store"].async_save(cfg)
    return cfg


def _shadow(hass, connection, msg):
    shadow = hass.data.get(DOMAIN, {}).get("heating")
    if shadow is None:
        connection.send_error(msg["id"], "not_ready", "Casa Panel aún no ha arrancado")
    return shadow


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/heating_get"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_heating_get(hass, connection, msg):
    """Estado del cerebro en sombra, su configuración y los perfiles de máquina disponibles."""
    shadow = _shadow(hass, connection, msg)
    if shadow is None:
        return
    profiles = await hass.async_add_executor_job(profile.available)
    defaults = await hass.async_add_executor_job(lambda: {p["id"]: heating.defaults_for(profile.load(p["id"])) for p in profiles})
    roles = {k: {"label": r.label, "domains": list(r.domains)} for k, r in profile.ROLES.items()}
    connection.send_result(msg["id"], {
        **shadow.status(), "profiles": profiles, "roles": roles, "defaults": defaults, "catalog": heating.catalog(), "groups": heating._GROUPS,
        "zone_values": {k: {"min": lo, "max": hi, "default": d} for k, (lo, hi, d) in heating.ZONE_VALUES.items()},
        "zone_fields": {k: {"domains": list(d), "required": req} for k, (d, req) in heating.ZONE_FIELDS.items()},
        "extras": {k: list(d) for k, d in heating.EXTRAS.items()},
    })


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/heating_set", vol.Required("config"): dict, vol.Optional("base_rev"): int})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_heating_set(hass, connection, msg):
    """Guarda la configuración del cerebro (solo «off» o «shadow»; el modo activo se arma aparte con heating_arm)."""
    shadow = _shadow(hass, connection, msg)
    if shadow is None:
        return
    try:
        await shadow.async_set_config(msg["config"], msg.get("base_rev"))
    except heating.StaleConfig as err:
        connection.send_error(msg["id"], "stale_config", str(err))
        return
    except (heating.ConfigError, profile.ProfileError) as err:
        connection.send_error(msg["id"], "invalid_config", str(err))
        return
    connection.send_result(msg["id"], shadow.status())


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/heating_import_learning"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_heating_import_learning(hass, connection, msg):
    """Copia lo aprendido por los helpers enlazados al aprendizaje propio de Casa Panel."""
    shadow = _shadow(hass, connection, msg)
    if shadow is None:
        return
    done = await shadow.async_import_learning()
    connection.send_result(msg["id"], {**shadow.status(), "imported": done})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/heating_model_bootstrap", vol.Optional("days", default=10): vol.All(int, vol.Range(min=1, max=30))})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_heating_model_bootstrap(hass, connection, msg):
    """Arranca el modelo de cada habitación con el historial de Home Assistant (solo lectura; las que ya tienen datos propios no se tocan)."""
    shadow = _shadow(hass, connection, msg)
    if shadow is None:
        return
    try:
        done = await shadow.async_model_bootstrap(msg["days"])
    except history_read.HistoryError as err:
        connection.send_error(msg["id"], "history_error", str(err))
        return
    connection.send_result(msg["id"], {**shadow.status(), "bootstrap": done})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/heating_audit", vol.Optional("days", default=10): vol.All(int, vol.Range(min=1, max=30))})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_heating_audit(hass, connection, msg):
    """Revisa el historial (solo lectura): dónde la impulsión fue más alta de lo que pedían las habitaciones."""
    shadow = _shadow(hass, connection, msg)
    if shadow is None:
        return
    try:
        res = await shadow.async_audit(msg["days"])
    except history_read.HistoryError as err:
        connection.send_error(msg["id"], "history_error", str(err))
        return
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/heating_reset"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_heating_reset(hass, connection, msg):
    """Pone a cero los contadores de la comparación."""
    shadow = _shadow(hass, connection, msg)
    if shadow is None:
        return
    await shadow.async_reset_stats()
    connection.send_result(msg["id"], shadow.status())


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/heating_arm", vol.Optional("max_jump"): vol.Any(int, float), vol.Optional("force", default=False): bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_heating_arm(hass, connection, msg):
    """Arma el modo activo: el cerebro pasa a escribir la consigna de impulsión. Sin evidencia suficiente hace falta `force`."""
    shadow = _shadow(hass, connection, msg)
    if shadow is None:
        return
    try:
        await shadow.async_arm(msg.get("max_jump"), msg["force"])
    except active.ActiveError as err:
        connection.send_error(msg["id"], "needs_force" if err.needs_force else "active_blocked", str(err))
        return
    connection.send_result(msg["id"], shadow.status())


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/heating_disarm"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_heating_disarm(hass, connection, msg):
    """Vuelve a sombra: el cerebro deja de escribir."""
    shadow = _shadow(hass, connection, msg)
    if shadow is None:
        return
    await shadow.async_disarm()
    connection.send_result(msg["id"], shadow.status())

