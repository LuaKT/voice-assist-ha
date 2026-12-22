"""Pair with a Dot, using the code from its settings page."""

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_CODE, CONF_HOST, CONF_PORT

from .connection import Connection, Refused, Unreachable
from .const import CONF_KEY, CONF_PIN, DOMAIN, PORT


def _address(text: str) -> tuple[str, int]:
    """Also takes the address as copied from the browser."""
    text = text.strip().removeprefix("https://").split("/")[0]
    host, _, port = text.partition(":")
    return host, int(port) if port.isdecimal() else PORT


class EchoFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _pair(self, host: str, port: int, code: str) -> dict[str, str]:
        """Finish the flow by returning no errors, with the data kept."""
        try:
            connection = await Connection.open(host, port)
        except Unreachable:
            return {"base": "cannot_connect"}
        try:
            code = "".join(c for c in code if c.isdecimal())
            reply = await connection.pair(code, self.hass.config.location_name)
        except Refused:
            return {CONF_CODE: "invalid_code"}
        except (OSError, EOFError, TimeoutError, ValueError):
            return {"base": "cannot_connect"}
        finally:
            await connection.close()
        self._title = f"Echo Dot ({reply.get('room') or host})"
        self._data = {
            CONF_HOST: host, CONF_PORT: port, CONF_KEY: reply["key"], CONF_PIN: connection.pin,
        }
        return {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            errors = await self._pair(*_address(user_input[CONF_HOST]), user_input[CONF_CODE])
            if not errors:
                await self.async_set_unique_id(self._data[CONF_PIN])
                # Pairing the same Dot again only gives it a new key.
                self._abort_if_unique_id_configured(updates=self._data)
                return self.async_create_entry(title=self._title, data=self._data)
        schema = vol.Schema({vol.Required(CONF_HOST): str, vol.Required(CONF_CODE): str})
        return self.async_show_form(
            step_id="user", errors=errors,
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}),
        )

    async def async_step_reauth(self, _data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_again()

    async def async_step_reconfigure(self, _input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self.async_step_again()

    async def async_step_again(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A new code, and a new address if it has one."""
        again = self.source == SOURCE_REAUTH
        entry = self._get_reauth_entry() if again else self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            errors = await self._pair(*_address(user_input[CONF_HOST]), user_input[CONF_CODE])
            if not errors:
                await self.async_set_unique_id(self._data[CONF_PIN])
                self._abort_if_unique_id_mismatch(reason="another_dot")
                return self.async_update_reload_and_abort(entry, data=self._data)
        schema = vol.Schema({vol.Required(CONF_HOST): str, vol.Required(CONF_CODE): str})
        return self.async_show_form(
            step_id="again", errors=errors,
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input or {CONF_HOST: entry.data[CONF_HOST]}
            ),
        )
