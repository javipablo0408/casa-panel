"""Pruebas del backend de Casa Panel contra Home Assistant real."""
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.casa_panel.const import DEFAULT_CONFIG, DOMAIN, PANEL_URL


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow_single_instance(hass: HomeAssistant):
    assert await async_setup_component(hass, "http", {})
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] == "form"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] == "create_entry"
    r2 = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r2["type"] == "abort"


async def test_panel_registered_and_removed(hass: HomeAssistant):
    entry = await _setup(hass)
    assert PANEL_URL in hass.data["frontend_panels"]
    panel = hass.data["frontend_panels"][PANEL_URL]
    assert panel.require_admin is False
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert PANEL_URL not in hass.data["frontend_panels"]
    # recarga sin error (la ruta estática no se registra dos veces)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert PANEL_URL in hass.data["frontend_panels"]


async def test_get_default_config_any_user(hass: HomeAssistant, hass_ws_client, hass_read_only_user):
    await _setup(hass)
    token = hass.auth.async_create_access_token(
        await hass.auth.async_create_refresh_token(hass_read_only_user, "http://x")
    )
    ws = await hass_ws_client(hass, token)
    await ws.send_json({"id": 1, "type": "casa_panel/get_config"})
    msg = await ws.receive_json()
    assert msg["success"]
    assert msg["result"]["config"] == DEFAULT_CONFIG
    assert msg["result"]["is_admin"] is False


async def test_set_config_admin_persists(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    cfg = {"title": "Mi casa", "hidden": ["light.a"], "names": {"light.b": "Foco"}, "rooms": {"light.b": "salon"},
           "energy": {"consumo": "sensor.p", "solar": None}}
    await ws.send_json({"id": 1, "type": "casa_panel/set_config", "config": cfg})
    assert (await ws.receive_json())["success"]
    await ws.send_json({"id": 2, "type": "casa_panel/get_config"})
    res = (await ws.receive_json())["result"]
    assert res["is_admin"] is True
    assert res["config"]["title"] == "Mi casa"
    assert res["config"]["names"] == {"light.b": "Foco"}
    assert res["config"]["shown"] == []  # lo no enviado vuelve al valor por defecto


async def test_set_config_rejected_for_non_admin(hass: HomeAssistant, hass_ws_client, hass_read_only_user):
    await _setup(hass)
    token = hass.auth.async_create_access_token(
        await hass.auth.async_create_refresh_token(hass_read_only_user, "http://x")
    )
    ws = await hass_ws_client(hass, token)
    await ws.send_json({"id": 1, "type": "casa_panel/set_config", "config": {"title": "hack"}})
    msg = await ws.receive_json()
    assert not msg["success"]
    assert msg["error"]["code"] == "unauthorized"
    assert hass.data[DOMAIN]["config"]["title"] == DEFAULT_CONFIG["title"]


async def test_set_config_invalid_rejected(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "casa_panel/set_config", "config": {"hidden": "no-es-lista"}})
    msg = await ws.receive_json()
    assert not msg["success"]
    await ws.send_json({"id": 2, "type": "casa_panel/set_config", "config": {"inventado": 1}})
    assert not (await ws.receive_json())["success"]


async def test_groups_saved_and_validated(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    grp = {"id": "g1", "name": "Radiadores", "members": ["climate.a", "climate.b"], "room": "salon"}
    await ws.send_json({"id": 1, "type": "casa_panel/set_config", "config": {"groups": [grp]}})
    assert (await ws.receive_json())["success"]
    assert hass.data[DOMAIN]["config"]["groups"] == [grp]
    # sin members -> inválido; campo desconocido -> inválido
    await ws.send_json({"id": 2, "type": "casa_panel/set_config", "config": {"groups": [{"id": "x", "name": "n"}]}})
    assert not (await ws.receive_json())["success"]
    await ws.send_json({"id": 3, "type": "casa_panel/set_config", "config": {"groups": [{**grp, "raro": 1}]}})
    assert not (await ws.receive_json())["success"]
    assert hass.data[DOMAIN]["config"]["groups"] == [grp]  # lo inválido no pisó lo bueno


async def test_types_and_cats_saved_and_validated(hass: HomeAssistant, hass_ws_client):
    await _setup(hass)
    ws = await hass_ws_client(hass)
    cfg = {"types": [{"id": "t_rad", "name": "Radiadores", "icon": "🔥"}], "cats": {"climate.a": "t_rad", "sensor.x": "energia"}}
    await ws.send_json({"id": 1, "type": "casa_panel/set_config", "config": cfg})
    assert (await ws.receive_json())["success"]
    assert hass.data[DOMAIN]["config"]["types"] == cfg["types"]
    assert hass.data[DOMAIN]["config"]["cats"] == cfg["cats"]
    await ws.send_json({"id": 2, "type": "casa_panel/set_config", "config": {"types": [{"id": "t", "name": ""}]}})
    assert not (await ws.receive_json())["success"]
    await ws.send_json({"id": 3, "type": "casa_panel/set_config", "config": {"cats": {"climate.a": 5}}})
    assert not (await ws.receive_json())["success"]
