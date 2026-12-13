"""Diagnostics download for Pylontech Serial.

Contains what the integration could and could not read from the BMS, with serial
numbers and the serial port identifiers removed. Measurements are included.
"""
import platform
import sys
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import CONF_SERIAL_PORT, DOMAIN
from .diagnostics_helpers import build_command_report, describe_modules, redact_port

TO_REDACT = {CONF_SERIAL_PORT, "unique_id", "title"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Return diagnostics for a config entry. Never touches the serial port."""
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    integration = await async_get_integration(hass, DOMAIN)

    result: dict[str, Any] = {
        "versions": {
            "integration": str(integration.version),
            "home_assistant": HA_VERSION,
            "python": sys.version.split()[0],
            "platform": platform.system(),
        },
        "config_entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
            "source": entry.source,
            "state": str(entry.state),
            "port": redact_port(entry.options.get(CONF_SERIAL_PORT, entry.data.get(CONF_SERIAL_PORT))),
        },
    }
    if coordinator is None:
        result["coordinator"] = "not loaded"
        return result

    data = coordinator.data
    secrets = [b.barcode for b in coordinator._module_info.values() if b.barcode]
    secrets += [b.barcode for b in (data.batteries if data else []) if b.barcode]

    result["coordinator"] = {
        "last_update_success": coordinator.last_update_success,
        "last_exception": repr(coordinator.last_exception) if coordinator.last_exception else None,
        "update_interval_s": coordinator.update_interval.total_seconds() if coordinator.update_interval else None,
        "baud_rate": coordinator.baud_rate,
        "auto_sync_time": coordinator.auto_sync_time,
        "default_capacity_kwh": coordinator.default_capacity,
        "stored_capacities_kwh": coordinator.stored_capacities,
        "modules_with_info": sorted(coordinator._module_info),
    }
    result["commands"] = build_command_report(coordinator.command_log, secrets)
    if data is not None:
        result["parsed"] = {
            "system": {k: v for k, v in data.__dict__.items() if k not in ("raw", "batteries")},
            "modules": describe_modules(data.batteries),
        }
    else:
        result["parsed"] = None
    return result
