"""Illuminance Sensor."""

import asyncio
from collections.abc import Coroutine
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.const import (
    CONF_UNIQUE_ID,
    EVENT_CORE_CONFIG_UPDATE,
    SERVICE_RELOAD,
    Platform,
)
from homeassistant.core import Event, HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.issue_registry import IssueSeverity, async_create_issue
from homeassistant.helpers.reload import async_integration_yaml_config
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.sun import get_astral_observer
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .sensor import ILLUMINANCE_SCHEMA, OBSERVER

_ILLUMINANCE_SCHEMA = vol.Schema(
    ILLUMINANCE_SCHEMA
    | {
        vol.Required(CONF_UNIQUE_ID): cv.string,
    }
)

CONFIG_SCHEMA = vol.Schema(
    {vol.Optional(DOMAIN): vol.All(cv.ensure_list, [_ILLUMINANCE_SCHEMA])},
    extra=vol.ALLOW_EXTRA,
)

PLATFORMS = [Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up composite integration."""
    # Warn users that this integration is no longer being maintained and suggest they
    # use solar_illuminance by sibartlett instead.
    async_create_issue(
        hass,
        DOMAIN,
        "obsolete",
        is_fixable=False,
        severity=IssueSeverity.WARNING,
        translation_key="obsolete",
        learn_more_url=(
            "https://my.home-assistant.io/redirect/hacs_repository/"
            "?owner=sibartlett&repository=ha-solar-illuminance&category=integration"
        ),
    )

    # An Illuminance service was created in previous versions. Remove it if it exists,
    # since it is no longer useful and it is not created anymore.
    dev_reg = dr.async_get(hass)
    identifier = (DOMAIN, DOMAIN)
    for entry in hass.config_entries.async_entries(DOMAIN):
        if device := dev_reg.async_get_device_by_identifier(identifier, entry.entry_id):
            dev_reg.async_remove_device(device.id)

    async def async_get_observer(event: Event | None = None) -> None:
        """Get an astral observer for the current Home Assistant configuration."""
        if event is not None and not event.data:
            return

        hass.data[OBSERVER] = get_astral_observer(hass)

    async def process_config(
        config: ConfigType | None, run_immediately: bool = True
    ) -> None:
        """Process illuminance config."""
        if not config or not (configs := config.get(DOMAIN)):
            configs = []
        unique_ids = [config[CONF_UNIQUE_ID] for config in configs]
        tasks: list[Coroutine[Any, Any, Any]] = []

        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.source != SOURCE_IMPORT:
                continue
            if entry.unique_id not in unique_ids:
                tasks.append(hass.config_entries.async_remove(entry.entry_id))

        for conf in configs:
            tasks.append(  # noqa: PERF401
                hass.config_entries.flow.async_init(
                    DOMAIN, context={"source": SOURCE_IMPORT}, data=conf.copy()
                )
            )

        if not tasks:
            return

        if run_immediately:
            await asyncio.gather(*tasks)
        else:
            for task in tasks:
                hass.async_create_task(task)

    async def reload_config(call: ServiceCall | None = None) -> None:
        """Reload configuration."""
        await process_config(await async_integration_yaml_config(hass, DOMAIN))

    await async_get_observer()
    await process_config(config, run_immediately=False)
    async_register_admin_service(hass, DOMAIN, SERVICE_RELOAD, reload_config)
    hass.bus.async_listen(EVENT_CORE_CONFIG_UPDATE, async_get_observer)

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up config entry."""
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
