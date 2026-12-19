from dataclasses import dataclass, field
import re
from typing import List, Optional

@dataclass
class PylontechBattery:
    sys_id: int
    voltage: float
    current: float
    temperature: float
    soc: int
    status: str
    power: float
    raw: str
    energy_stored: float
    cell_voltage_min: Optional[float] = None  # Vlow column of 'pwr' (V)
    cell_voltage_max: Optional[float] = None  # Vhigh column of 'pwr' (V)
    cell_temp_min: Optional[float] = None  # Tlow column of 'pwr' (°C)
    cell_temp_max: Optional[float] = None  # Thigh column of 'pwr' (°C)
    voltage_state: Optional[str] = None  # Volt.St column of 'pwr'
    current_state: Optional[str] = None  # Curr.St column of 'pwr'
    temp_state: Optional[str] = None  # Temp.St column of 'pwr'
    remaining_capacity: Optional[float] = None  # Coulomb (mAH) from 'bat <id>', in Ah
    cell_voltages: Optional[List[float]] = None  # Per-cell voltages from 'bat <id>' (V), in cell order

    # 'info <id>' data, specific to this module
    manufacturer: Optional[str] = None
    model: Optional[str] = None  # Device name
    barcode: Optional[str] = None  # Serial number
    fw_version: Optional[str] = None  # Main Soft version
    hw_version: Optional[str] = None  # Board version
    spec: Optional[str] = None
    cell_count: Optional[int] = None
    max_charge_current: Optional[float] = None  # A
    max_discharge_current: Optional[float] = None  # A

    @property
    def cell_voltage_diff(self) -> Optional[int]:
        """Cell imbalance (max - min cell voltage) in mV. Not reported by the BMS."""
        if self.cell_voltage_min is None or self.cell_voltage_max is None:
            return None
        return round((self.cell_voltage_max - self.cell_voltage_min) * 1000)

    def _parse_spec(self):
        """Return (volts, amp-hours) from a 'Specification' such as '48V/50AH', or None."""
        if not self.spec:
            return None
        m = re.search(r"(\d+(?:\.\d+)?)\s*V\s*/\s*(\d+(?:\.\d+)?)\s*AH", self.spec, re.IGNORECASE)
        return (float(m.group(1)), float(m.group(2))) if m else None

    @property
    def nominal_capacity_ah(self) -> Optional[float]:
        """Nominal capacity in Ah, from the 'info' Specification."""
        parsed = self._parse_spec()
        return parsed[1] if parsed else None

    @property
    def nominal_energy_kwh(self) -> Optional[float]:
        """Nominal energy in kWh (nominal voltage x nominal capacity)."""
        parsed = self._parse_spec()
        return round(parsed[0] * parsed[1] / 1000, 3) if parsed else None

@dataclass
class PylontechSystem:
    voltage: float
    current: float
    soc: float
    power: float
    energy_in: float
    energy_out: float
    energy_stored: float
    
    # Time Command Data
    bms_time: Optional[str] = None
    
    # Stat Command Data
    cycles: Optional[int] = None
    soh: Optional[int] = None # System average or from stack stat
    
    # Lowest / highest cell voltage across all modules (V)
    cell_voltage_min: Optional[float] = None
    cell_voltage_max: Optional[float] = None

    # Lowest / highest cell temperature across all modules (°C)
    cell_temp_min: Optional[float] = None
    cell_temp_max: Optional[float] = None

    raw: str = ""
    
    batteries: List[PylontechBattery] = field(default_factory=list)

    @property
    def cell_voltage_diff(self) -> Optional[int]:
        """Cell imbalance (max - min cell voltage) in mV. Not reported by the BMS."""
        if self.cell_voltage_min is None or self.cell_voltage_max is None:
            return None
        return round((self.cell_voltage_max - self.cell_voltage_min) * 1000)

    @property
    def remaining_capacity(self) -> Optional[float]:
        """Remaining capacity of the whole stack in Ah (modules are in parallel, so it is the sum).

        None unless every module reported a value, so a failed 'bat' read never
        shows up as a partial sum (a false drop in the sensor and its statistics).
        """
        values = [b.remaining_capacity for b in self.batteries]
        if not values or any(v is None for v in values):
            return None
        return round(sum(values), 3)

    @property
    def battery_count(self) -> int:
        return len(self.batteries)
