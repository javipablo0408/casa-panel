"""Alta de Casa Panel: un solo paso, sin datos."""
from homeassistant import config_entries

from .const import DOMAIN


class CasaPanelConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Casa Panel", data={})
        return self.async_show_form(step_id="user")
