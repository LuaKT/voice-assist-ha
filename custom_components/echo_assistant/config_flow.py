"""Pair with a Dot, using the code from its settings page."""

from collections.abc import Mapping
from ipaddress import IPv4Address
from typing import Any

import voluptuous as vol
from homeassistant.components import network
from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_CODE, CONF_HOST, CONF_PORT
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .connection import Connection, Nearby, Refused, Unreachable, nearby
from .const import CONF_KEY, CONF_PIN, DOMAIN, PORT


def _address(text: str) -> tuple[str, int]:
    """Also takes the address as copied from the browser."""
    text = text.strip().removeprefix("https://").split("/")[0]
    host, _, port = text.partition(":")
    return host, int(port) if port.isdecimal() else PORT


class EchoFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    # Those found nearby, as shown in the form, with their addresses.
    _dots: dict[str, str] = {}

    async def _look(self) -> dict[str, str]:
        """The Dots on Home Assistant's own network that could be meant."""
        dots: dict[str, Nearby] = {}
        for address in await network.async_get_enabled_source_ips(self.hass):
            if isinstance(address, IPv4Address):
                dots |= {dot.pin: dot for dot in await nearby(address, PORT)}
        added = self._async_current_ids()
        return {
            f"{dot.room or 'Echo Dot'} ({dot.host})": dot.host
            for dot in dots.values()
            if dot.waiting or dot.pin not in added
        }

    def _host(self) -> tuple[vol.Required, Any]:
        """A choice of those found, where another address can be typed too."""
        if not self._dots:
            return vol.Required(CONF_HOST), str
        shown = list(self._dots)
        return vol.Required(CONF_HOST, default=shown[0]), SelectSelector(
            SelectSelectorConfig(options=shown, custom_value=True, mode=SelectSelectorMode.DROPDOWN)
        )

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
            host = self._dots.get(user_input[CONF_HOST], user_input[CONF_HOST])
            errors = await self._pair(*_address(host), user_input[CONF_CODE])
            if not errors:
                await self.async_set_unique_id(self._data[CONF_PIN])
                # Pairing the same Dot again only gives it a new key.
                self._abort_if_unique_id_configured(updates=self._data)
                return self.async_create_entry(title=self._title, data=self._data)
        else:
            self._dots = await self._look()
        field, kind = self._host()
        schema = vol.Schema({field: kind, vol.Required(CONF_CODE): str})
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
