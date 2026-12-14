"""Alta de Casa Panel: un paso inicial y, si hay Supervisor, la elección de servicios a instalar."""
from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries

from . import services
from .const import DOMAIN


class CasaPanelConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._status: dict = {}
        self._choice: list[str] = []

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is None:
            return self.async_show_form(step_id="user")
        try:
            self._status = await services.async_status(self.hass)
        except Exception:  # noqa: BLE001 - sin Supervisor o sin acceso: se omite el paso de servicios
            self._status = {"supervisor": False}
        missing = [k for k in services.ORDER if self._status.get("services", {}).get(k, {}).get("installed") is False]
        if self._status.get("supervisor") and missing:
            return await self.async_step_servicios()
        return self.async_create_entry(title="Casa Panel", data={})

    async def async_step_servicios(self, user_input=None):
        missing = [k for k in services.ORDER if self._status["services"][k]["installed"] is False]
        if user_input is not None:
            self._choice = [k for k in missing if user_input.get(k)]
            serial = self._status.get("serial", [])
            if "zigbee2mqtt" in self._choice and len(serial) > 1:
                return await self.async_step_adaptador()
            port = serial[0]["path"] if "zigbee2mqtt" in self._choice and len(serial) == 1 else None
            return self._finish(port)
        schema = vol.Schema({vol.Optional(k, default=True): bool for k in missing})
        return self.async_show_form(step_id="servicios", data_schema=schema)

    async def async_step_adaptador(self, user_input=None):
        serial = self._status.get("serial", [])
        if user_input is not None:
            return self._finish(user_input.get("port") or None)
        options = {s["path"]: s["name"] for s in serial} | {"": "Elegir después"}
        return self.async_show_form(step_id="adaptador", data_schema=vol.Schema({vol.Required("port", default=serial[0]["path"]): vol.In(options)}))

    def _finish(self, port):
        if self._choice:
            services.async_start_install(self.hass, self._choice, port)
        return self.async_create_entry(title="Casa Panel", data={})
