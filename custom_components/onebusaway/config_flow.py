"""Config flow for OneBusAway."""

from collections.abc import Mapping
import logging
from typing import Any

from onebusaway import (
    APIConnectionError,
    APIError,
    AuthenticationError,
    NotFoundError,
    PermissionDeniedError,
)
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .client import create_client, normalize_url
from .const import (
    CONF_ROUTES,
    CONF_STOP_ID,
    CONF_STOP_NAME,
    DEFAULT_URL,
    DOMAIN,
    SUBENTRY_TYPE_STOP,
)
from .gate import get_gate

_LOGGER = logging.getLogger(__name__)

API_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _error_key(err: Exception) -> str:
    """Map an SDK exception to a translation key."""
    if isinstance(err, (AuthenticationError, PermissionDeniedError)):
        return "invalid_auth"
    if isinstance(err, NotFoundError):
        return "invalid_stop"
    if isinstance(err, APIConnectionError | APIError):
        return "cannot_connect"
    _LOGGER.error("Unexpected error talking to OneBusAway", exc_info=err)
    return "unknown"


class OneBusAwayConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the server and API key."""

    VERSION = 1

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the supported subentry types."""
        return {SUBENTRY_TYPE_STOP: StopSubentryFlow}

    async def _async_validate(self, url: str, api_key: str) -> str | None:
        """Return an error key if the server or key does not work."""
        await get_gate(self.hass, url, api_key).wait()
        try:
            await create_client(self.hass, url, api_key).current_time.retrieve()
        except NotFoundError:
            return "cannot_connect"  # Wrong server URL, no stop involved.
        except Exception as err:  # noqa: BLE001
            return _error_key(err)
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                CONF_URL: normalize_url(user_input[CONF_URL]),
                CONF_API_KEY: user_input[CONF_API_KEY].strip(),
            }
            self._async_abort_entries_match(data)
            if error := await self._async_validate(data[CONF_URL], data[CONF_API_KEY]):
                errors["base"] = error
            else:
                return self.async_create_entry(title="OneBusAway", data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_URL, default=DEFAULT_URL): TextSelector(
                            TextSelectorConfig(type=TextSelectorType.URL)
                        ),
                        vol.Required(CONF_API_KEY): API_KEY_SELECTOR,
                    }
                ),
                user_input,
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle a rejected API key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            entry = self._get_reauth_entry()
            api_key = user_input[CONF_API_KEY].strip()
            if error := await self._async_validate(entry.data[CONF_URL], api_key):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: api_key}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): API_KEY_SELECTOR}),
            errors=errors,
        )


class StopSubentryFlow(ConfigSubentryFlow):
    """Add a stop to an existing server entry."""

    def __init__(self) -> None:
        """Initialize the flow."""
        self.data: dict[str, Any] = {}
        self.route_options: list[SelectOptionDict] = []
        self.unique_id_for_stop = ""
        self.title = ""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Ask for the stop ID."""
        errors: dict[str, str] = {}
        if user_input is not None:
            stop_id = user_input[CONF_STOP_ID].strip()
            url = self._get_entry().data[CONF_URL]
            self.unique_id_for_stop = f"{url}_{stop_id}"
            if any(
                subentry.unique_id == self.unique_id_for_stop
                for entry in self.hass.config_entries.async_entries(DOMAIN)
                for subentry in entry.subentries.values()
            ):
                return self.async_abort(reason="already_configured")
            try:
                await self._async_load_stop(stop_id)
            except Exception as err:  # noqa: BLE001
                errors["base"] = _error_key(err)
            else:
                return await self.async_step_routes()

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_STOP_ID): TextSelector()}), user_input
            ),
            errors=errors,
        )

    async def _async_load_stop(self, stop_id: str) -> None:
        """Fetch the stop's name and routes."""
        entry = self._get_entry()
        client = create_client(
            self.hass, entry.data[CONF_URL], entry.data[CONF_API_KEY]
        )
        await get_gate(self.hass, entry.data[CONF_URL], entry.data[CONF_API_KEY]).wait()
        response = await client.stop.retrieve(stop_id)
        if response.data is None:
            raise ValueError(f"No data for stop {stop_id}: {response.text}")
        stop = response.data.entry
        direction = f" ({stop.direction})" if stop.direction else ""
        self.title = f"{stop.name}{direction}"
        self.data = {CONF_STOP_ID: stop_id, CONF_STOP_NAME: stop.name}
        references = response.data.references
        self.route_options = [
            SelectOptionDict(
                value=route.id,
                label=" - ".join(
                    filter(
                        None, (route.short_name, route.long_name or route.description)
                    )
                )
                or route.id,
            )
            for route in (references and references.routes) or []
            if route.id in (stop.route_ids or [])
        ]

    async def async_step_routes(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Optionally limit the stop to certain routes."""
        if user_input is not None:
            return self.async_create_entry(
                title=self.title,
                data={**self.data, CONF_ROUTES: user_input.get(CONF_ROUTES, [])},
                unique_id=self.unique_id_for_stop,
            )

        return self.async_show_form(
            step_id="routes",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_ROUTES, default=[]): SelectSelector(
                        SelectSelectorConfig(options=self.route_options, multiple=True)
                    )
                }
            ),
            description_placeholders={"stop": self.title},
        )
