"""DataUpdateCoordinator for Pylontech Serial."""
import logging
import serialx
import time
import threading
from datetime import datetime, timedelta, timezone

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .const import DOMAIN, DEFAULT_BATTERY_CAPACITY
from .structs import PylontechBattery, PylontechSystem
from .parser import PylontechParser

_LOGGER = logging.getLogger(__name__)

class PylontechCoordinator(DataUpdateCoordinator):
    """Class to manage fetching data from the Pylontech battery."""

    def __init__(self, hass: HomeAssistant, port, baud_rate, poll_interval, stored_capacities=None):
        """Initialize."""
        self.port = port
        self.baud_rate = baud_rate
        self.default_capacity = DEFAULT_BATTERY_CAPACITY
        # Capacities detected by the config flow, used until the module answers 'info'
        self.stored_capacities = {
            int(k): v for k, v in (stored_capacities or {}).items() if v
        }
        self.serial = None
        self._lock = threading.Lock()
        
        # Energy calculation state
        self.last_update_time = None
        self.command_log = {}  # key -> last raw response of each command, for diagnostics
        self._module_info = {}  # sys_id -> PylontechBattery with 'info <id>' data
        self.system_energy_in = 0.0
        self.system_energy_out = 0.0
        
        self.auto_sync_time = False # Configurable via switch/options

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=poll_interval),
        )

    def _record(self, key: str, command: str, raw: str):
        """Remember the last raw response of a command (exposed by diagnostics)."""
        self.command_log[key] = {
            "command": command,
            "raw": raw,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    def _open_serial(self):
        if self.serial is None:
            _LOGGER.debug(f"Opening serial port {self.port} at {self.baud_rate}")
            self.serial = serialx.serial_for_url(self.port, baudrate=self.baud_rate, read_timeout=2)
            self.serial.open()
        elif not self.serial.is_open:
             self.serial.open()

    def _get_ready_serial(self):
        """Return an open serial handle, reopening once if needed."""
        self._open_serial()
        ser = self.serial
        if ser is None:
            raise UpdateFailed("Could not open serial port")

        if not ser.is_open:
            _LOGGER.debug("Serial handle not ready, reopening %s", self.port)
            self._close_serial()
            self._open_serial()
            ser = self.serial

        if ser is None or not ser.is_open:
            raise serialx.SerialException(f"Serial port {self.port} not ready")

        return ser

    def _prime_serial_channel(self):
        """Clear pending input with one recovery attempt for transient serialx state."""
        ser = self._get_ready_serial()
        try:
            ser.reset_read_buffer()
        except AssertionError:
            _LOGGER.debug("reset_read_buffer assertion, reopening serial %s", self.port)
            self._close_serial()
            ser = self._get_ready_serial()
            ser.reset_read_buffer()

        ser.write(b"\n")
        time.sleep(0.1)
        ser.readall()
        return ser

    def _close_serial(self):
        if self.serial:
            try:
                if self.serial.is_open:
                    self.serial.close()
            finally:
                self.serial = None

    async def _async_update_data(self):
        """Fetch data from the device."""
        # On first run, we might want to read info
        if self.data is None:
             await self.hass.async_add_executor_job(self._read_info_data)
             
             # Check auto-sync on first connection?
             if self.auto_sync_time:
                 await self.hass.async_add_executor_job(self.sync_time)

        return await self.hass.async_add_executor_job(self._read_full_data)

    def _read_info_data(self):
        """Read the per-module 'info <id>' data once for every module."""
        with self._lock:
            try:
                ser = self._prime_serial_channel()
                self._read_missing_module_info(ser)
            except (OSError, serialx.SerialException, AssertionError) as e:
                _LOGGER.warning(f"Failed to fetch device info due to serial error: {e}")
            except Exception as e:
                _LOGGER.warning(f"Failed to fetch device info: {e}")
            finally:
                # Always release the port so other processes/integrations can use it.
                self._close_serial()

    def _read_missing_module_info(self, ser, module_ids=None):
        """Query 'info <id>' for modules not cached yet (caller holds the lock)."""
        if module_ids is None:
            ser.write(b"pwr\n")
            time.sleep(1.0)
            raw_pwr = ser.readall().decode('ascii', errors='ignore')
            module_ids = [b.sys_id for b in PylontechParser.parse_pwr(raw_pwr).batteries]
        for bat_id in module_ids:
            if bat_id in self._module_info:
                continue
            _LOGGER.debug(f"Sending 'info {bat_id}' command")
            ser.write(f"info {bat_id}\n".encode("ascii"))
            time.sleep(1.0)
            raw = ser.readall().decode('ascii', errors='ignore')
            self._record(f"info_{bat_id}", f"info {bat_id}", raw)
            info = PylontechParser.parse_info(raw, PylontechBattery(bat_id, 0, 0, 0, 0, "", 0, "", 0))
            if info.barcode or info.model:
                self._module_info[bat_id] = info
                _LOGGER.info(f"Module {bat_id}: Model={info.model}, Serial={info.barcode}, Ver={info.fw_version}")

    def _read_full_data(self):
        """Read data from serial synchronously."""
        with self._lock:
            try:
                ser = self._prime_serial_channel()

                bat_capacity = {}
                bat_cells = {}

                # 1. PWR
                _LOGGER.debug("Sending 'pwr' command")
                ser.write(b"pwr\n")
                time.sleep(1.0)
                raw_data_pwr = ser.readall().decode('ascii', errors='ignore')
                
                if "Power Volt" not in raw_data_pwr:
                    # Retry once
                    time.sleep(1.0)
                    raw_data_pwr = ser.readall().decode('ascii', errors='ignore')

                self._record("pwr", "pwr", raw_data_pwr)

                if "Power Volt" not in raw_data_pwr:
                     raise UpdateFailed("Did not receive valid 'pwr' response.")

                # 1b. BAT (remaining capacity, one query per module)
                for bat in PylontechParser.parse_pwr(raw_data_pwr).batteries:
                    try:
                        ser.write(f"bat {bat.sys_id}\n".encode("ascii"))
                        time.sleep(1.0)
                        raw_data_bat = ser.readall().decode('ascii', errors='ignore')
                        self._record(f"bat_{bat.sys_id}", f"bat {bat.sys_id}", raw_data_bat)
                        bat_capacity[bat.sys_id] = PylontechParser.parse_bat(raw_data_bat)
                        bat_cells[bat.sys_id] = PylontechParser.parse_bat_cells(raw_data_bat)
                    except (OSError, serialx.SerialException, AssertionError):
                        raise
                    except Exception as e:
                        _LOGGER.debug(f"Could not read 'bat {bat.sys_id}': {e}")

                # 2. STAT
                _LOGGER.debug("Sending 'stat' command")
                ser.write(b"stat\n")
                time.sleep(1.0)
                raw_data_stat = ser.readall().decode('ascii', errors='ignore')
                self._record("stat", "stat", raw_data_stat)

                # 3. TIME
                _LOGGER.debug("Sending 'time' command")
                ser.write(b"time\n")
                time.sleep(0.5)
                raw_data_time = ser.readall().decode('ascii', errors='ignore')
                self._record("time", "time", raw_data_time)

                # Prepare System Object
                # Reuse existing if possible to keep energy counters? 
                # Actually energy counters are stored in self.system_energy_in/out variables in init.
                # So we can create a fresh object and populate it.
                
                system = PylontechSystem(0, 0, 0, 0, self.system_energy_in, self.system_energy_out, 0)

                # Parse
                PylontechParser.parse_pwr(raw_data_pwr, system)
                PylontechParser.parse_stat(raw_data_stat, system)
                PylontechParser.parse_time(raw_data_time, system)
                
                # Retry info for modules that did not answer earlier
                try:
                    self._read_missing_module_info(ser, [b.sys_id for b in system.batteries])
                except (OSError, serialx.SerialException, AssertionError):
                    raise
                except Exception as e:
                    _LOGGER.debug(f"Could not read module info: {e}")

                for bat in system.batteries:
                    bat.remaining_capacity = bat_capacity.get(bat.sys_id)
                    bat.cell_voltages = bat_cells.get(bat.sys_id)
                    info = self._module_info.get(bat.sys_id)
                    if info:
                        for f in ("manufacturer", "model", "barcode", "fw_version", "hw_version",
                                  "spec", "cell_count", "max_charge_current", "max_discharge_current"):
                            setattr(bat, f, getattr(info, f))

                # Update Energy Integration
                self._update_energy(system)
                
                # Update Energy Stored
                system.energy_stored = 0.0
                for bat in system.batteries:
                    cap = bat.nominal_energy_kwh or self.stored_capacities.get(bat.sys_id, self.default_capacity)
                    bat_energy = cap * (bat.soc / 100.0)
                    bat.energy_stored = round(bat_energy, 3)
                    system.energy_stored += bat_energy
                
                system.energy_stored = round(system.energy_stored, 3)

                return system

            except (OSError, serialx.SerialException, AssertionError) as e:
                self._close_serial()
                raise UpdateFailed(f"Serial Error: {e}")
            except UpdateFailed:
                # Logic error raised above, do not close serial
                raise
            except Exception as e:
                # If we hit the FD limit, we must close
                if "filedescriptor out of range" in str(e):
                    self._close_serial()
                    raise UpdateFailed(f"serial error: {e}")
                
                 # For other errors (parsing, etc), log but keep connection open
                _LOGGER.error(f"Unexpected error updating data: {e}", exc_info=True)
                raise UpdateFailed(f"Data update error: {e}")
            finally:
                # Keep each polling cycle self-contained to avoid serial collisions.
                self._close_serial()

    def _update_energy(self, system: PylontechSystem):
        now = datetime.now()
        if self.last_update_time:
            time_diff = (now - self.last_update_time).total_seconds() / 3600.0
            energy_kwh = (system.power * time_diff) / 1000.0
            
            if system.power >= 0:
                self.system_energy_in += abs(energy_kwh)
            else:
                self.system_energy_out += abs(energy_kwh)
        
        self.last_update_time = now
        system.energy_in = round(self.system_energy_in, 3)
        system.energy_out = round(self.system_energy_out, 3)

    def send_raw_command(self, command: str):
        with self._lock:
            try:
                ser = self._prime_serial_channel()
                
                cmd_bytes = command.encode("ascii") + b"\n"
                ser.write(cmd_bytes)
                time.sleep(0.5)
                return ser.readall().decode('ascii', errors='ignore')
            except (OSError, serialx.SerialException, AssertionError) as e:
                _LOGGER.error(f"Serial error sending raw command: {e}")
                raise UpdateFailed(f"Serial error: {e}")
            except Exception as e:
                _LOGGER.error(f"Error sending raw command: {e}")
                raise e
            finally:
                self._close_serial()

    def shutdown(self):
        """Release any resources held by the coordinator."""
        with self._lock:
            self._close_serial()

    def sync_time(self):
        """Syncs the BMS time with HA time."""
        cmd = PylontechParser.generate_time_command(datetime.now())
        _LOGGER.info(f"Syncing time with command: {cmd}")
        return self.send_raw_command(cmd)

    def set_auto_sync(self, enabled: bool):
        self.auto_sync_time = enabled
