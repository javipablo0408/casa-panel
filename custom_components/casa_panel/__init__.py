"""Casa Panel: panel propio (usuario + instalador) sobre Home Assistant.

El panel se autodescubre desde las entidades/áreas de la instalación; lo único que
guarda el backend es lo que el instalador personaliza (visibilidad, nombres, estancias).
"""
from __future__ import annotations

import logging
from pathlib import Path

import voluptuous as vol

from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.frontend import async_remove_panel
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration

from .const import (
    DEFAULT_CONFIG,
    DOMAIN,
    PANEL_URL,
    STATIC_URL,
    STORAGE_KEY,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)

_OPT_STR = vol.Any(str, None)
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
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
    saved = await store.async_load() or {}
    hass.data[DOMAIN] = {"store": store, "config": {**DEFAULT_CONFIG, **saved}}

    if not hass.data.get(f"{DOMAIN}_static"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
        )
        hass.data[f"{DOMAIN}_static"] = True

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
    hass.data.pop(DOMAIN, None)
    return True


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
    data["config"] = {**DEFAULT_CONFIG, **clean}
    await data["store"].async_save(data["config"])
    connection.send_result(msg["id"], {"config": data["config"]})
