"""Config flow for Pylontech Serial integration."""
import asyncio
import logging
import time

import serialx
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.selector import SerialPortSelector
from homeassistant.helpers.service_info.usb import UsbServiceInfo

from .const import (
    DOMAIN,
    CONF_SERIAL_PORT,
    CONF_BAUD_RATE,
    CONF_POLL_INTERVAL,
    CONF_MODULES,
    DEFAULT_BAUD_RATE,
    DEFAULT_POLL_INTERVAL,
)

from .parser import PylontechParser
from .structs import PylontechBattery

_LOGGER = logging.getLogger(__name__)


class NotPylontechError(Exception):
    """The device answered, but not like a Pylontech battery."""


def _read(ser, command: str, delay: float = 1.0) -> str:
    ser.write(command.encode("ascii") + b"\n")
    time.sleep(delay)
    return ser.readall().decode("ascii", errors="ignore")


def _probe_port(port: str, baud_rate: int) -> dict[str, float | None]:
    """Check that a Pylontech battery answers on the port (blocking).

    Returns {module id: nominal energy in kWh, or None if the module doesn't report it}.
    Raises NotPylontechError if the device answers but isn't a battery, and
    OSError/SerialException/TimeoutError if the port can't be used.
    """
    ser = serialx.serial_for_url(port, baudrate=baud_rate, read_timeout=2)
    ser.open()
    try:
        ser.reset_read_buffer()
        ser.write(b"\n")
        time.sleep(0.1)
        ser.readall()

        raw_pwr = _read(ser, "pwr")
        if "Power Volt" not in raw_pwr:
            # The BMS can be slow to answer: give it one more chance
            time.sleep(1.0)
            raw_pwr += ser.readall().decode("ascii", errors="ignore")
        if "Power Volt" not in raw_pwr:
            if not raw_pwr.strip():
                raise TimeoutError("No answer to 'pwr'")
            raise NotPylontechError(raw_pwr[:80])

        modules: dict[str, float | None] = {}
        for bat in PylontechParser.parse_pwr(raw_pwr).batteries:
            info = PylontechParser.parse_info(
                _read(ser, f"info {bat.sys_id}"),
                PylontechBattery(bat.sys_id, 0, 0, 0, 0, "", 0, "", 0),
            )
            modules[str(bat.sys_id)] = info.nominal_energy_kwh
        if not modules:
            raise NotPylontechError("No modules in 'pwr'")
        return modules
    finally:
        ser.close()


async def _async_validate(hass, port: str, baud_rate: int) -> tuple[str | None, dict | None]:
    """Return (error key, None) if the port can't be used, otherwise (None, modules)."""
    try:
        modules = await hass.async_add_executor_job(_probe_port, port, baud_rate)
    except NotPylontechError:
        return "not_pylontech", None
    except (OSError, TimeoutError, ValueError, serialx.SerialException):
        # ValueError: malformed URL; OSError: missing/busy device or unreachable host
        return "cannot_connect", None
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Unexpected error probing %s", port)
        return "unknown", None
    return None, modules


def _schema(port=None, baud=DEFAULT_BAUD_RATE, poll=DEFAULT_POLL_INTERVAL) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_SERIAL_PORT, default=port or vol.UNDEFINED): SerialPortSelector(),
            vol.Required(CONF_BAUD_RATE, default=baud): int,
            vol.Required(CONF_POLL_INTERVAL, default=poll): int,
        }
    )


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Pylontech Serial."""

    VERSION = 1

    def __init__(self) -> None:
        self._usb_device: str | None = None
        self._user_input: dict = {}
        self._probe_task: asyncio.Task | None = None
        self._probe_error: str | None = None
        self._modules: dict | None = None

    async def async_step_usb(self, discovery_info: UsbServiceInfo):
        """Handle USB discovery."""
        await self.async_set_unique_id(discovery_info.serial_number or discovery_info.device)
        self._abort_if_unique_id_configured(updates={CONF_SERIAL_PORT: discovery_info.device})
        self._async_abort_entries_match({CONF_SERIAL_PORT: discovery_info.device})

        self._usb_device = discovery_info.device
        self.context["title_placeholders"] = {"name": discovery_info.description or discovery_info.device}
        return await self.async_step_usb_confirm()

    async def async_step_usb_confirm(self, user_input=None):
        """Ask the user to confirm a discovered device before configuring it."""
        if user_input is not None:
            return await self.async_step_user()

        return self.async_show_form(
            step_id="usb_confirm",
            description_placeholders={"device": self._usb_device},
        )

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""
        errors = {}

        if user_input is not None:
            self._async_abort_entries_match({CONF_SERIAL_PORT: user_input[CONF_SERIAL_PORT]})
            self._user_input = user_input
            self._probe_task = None
            return await self.async_step_probe()

        if self._probe_error:
            # Coming back from a failed probe: keep what the user typed
            errors["base"] = self._probe_error
            self._probe_error = None
            user_input = self._user_input

        suggested = user_input or ({CONF_SERIAL_PORT: self._usb_device} if self._usb_device else {})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(_schema(), suggested),
            errors=errors,
        )

    async def async_step_probe(self, user_input=None):
        """Talk to the battery (progress screen): validate it and read each module's capacity."""
        if self._probe_task is None:
            self._probe_task = self.hass.async_create_task(
                _async_validate(
                    self.hass, self._user_input[CONF_SERIAL_PORT], self._user_input[CONF_BAUD_RATE]
                )
            )

        if not self._probe_task.done():
            return self.async_show_progress(
                step_id="probe",
                progress_action="probe",
                progress_task=self._probe_task,
            )

        error, modules = self._probe_task.result()
        self._probe_task = None
        if error is not None:
            self._probe_error = error
            return self.async_show_progress_done(next_step_id="user")
        self._modules = modules
        return self.async_show_progress_done(next_step_id="finish")

    async def async_step_finish(self, user_input=None):
        """Create the entry with what the battery reported."""
        port = self._user_input[CONF_SERIAL_PORT]
        if self.unique_id is None:
            await self.async_set_unique_id(port)
            self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title="Pylontech Battery",
            data={**self._user_input, CONF_MODULES: self._modules or {}},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OptionsFlowHandler()


class OptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options flow."""

    async def async_step_init(self, user_input=None):
        """Manage the options."""
        errors = {}
        entry = self.config_entry

        def current(key, default=None):
            return entry.options.get(key, entry.data.get(key, default))

        if user_input is not None:
            error, _modules = await _async_validate(
                self.hass, user_input[CONF_SERIAL_PORT], user_input[CONF_BAUD_RATE]
            )
            if error is None:
                return self.async_create_entry(title="", data=user_input)
            errors["base"] = error

        suggested = user_input or {
            CONF_SERIAL_PORT: current(CONF_SERIAL_PORT),
            CONF_BAUD_RATE: current(CONF_BAUD_RATE, DEFAULT_BAUD_RATE),
            CONF_POLL_INTERVAL: current(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
        }
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(_schema(), suggested),
            errors=errors,
        )
