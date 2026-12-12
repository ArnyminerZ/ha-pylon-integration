from dataclasses import dataclass, field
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
    def battery_count(self) -> int:
        return len(self.batteries)
