import re
import logging
from typing import List, Optional
from datetime import datetime
from .structs import PylontechSystem, PylontechBattery

_LOGGER = logging.getLogger(__name__)

class PylontechParser:
    """Parser for Pylontech BMS serial data."""

    @staticmethod
    def parse_pwr(raw_text: str, current_system: PylontechSystem = None) -> PylontechSystem:
        """Parses 'pwr' command output. Returns updated system object."""
        if current_system is None:
            # Create dummy initial system if not provided, though usually we update an existing state
            current_system = PylontechSystem(0,0,0,0,0,0,0)

        batteries = []
        lines = raw_text.splitlines()
        
        valid_lines = 0
        total_voltage = 0.0
        total_current = 0.0
        total_soc = 0.0
        
        for line in lines:
            parts = line.split()
            # Expecting: ID, Volt, Curr, Temp, Tlow, Thigh, Vlow, Vhigh, Base.St, ...
            # Clean: "1 50691 3806 17000 ..."
            # Length check: ID(0)+V(1)+C(2)+T(3)+Tl(4)+Th(5)+Vl(6)+Vh(7)+Stat(8)...
            
            if len(parts) > 10 and parts[0].isdigit():
                if "Absent" in line: continue
                try:
                    bat_id = int(parts[0])
                    voltage = int(parts[1]) / 1000.0
                    current = int(parts[2]) / 1000.0
                    temp = int(parts[3]) / 1000.0
                    # Vlow/Vhigh (mV) sit at fixed positions in every known layout
                    # (extra *.Id columns on newer firmware come after them).
                    cell_min = int(parts[6]) / 1000.0
                    cell_max = int(parts[7]) / 1000.0
                    temp_min = int(parts[4]) / 1000.0
                    temp_max = int(parts[5]) / 1000.0
                    # Coulomb (SOC) is the only token ending in '%'. Base.St is always
                    # 4 columns before it, regardless of firmware (older format:
                    # indexes 8/12, newer format with extra *.Id columns: 12/16).
                    soc_idx = next((i for i, p in enumerate(parts) if p.endswith('%')), None)
                    if soc_idx is None or soc_idx < 4:
                        raise ValueError("Coulomb (%) column not found")

                    soc = int(parts[soc_idx].rstrip('%'))
                    status = parts[soc_idx - 4]
                    # Volt.St, Curr.St, Temp.St follow Base.St directly
                    volt_state = parts[soc_idx - 3]
                    curr_state = parts[soc_idx - 2]
                    temp_state = parts[soc_idx - 1]

                    power = round(voltage * current, 2)
                    
                    bat = PylontechBattery(
                        sys_id=bat_id,
                        voltage=voltage,
                        current=current,
                        temperature=temp,
                        soc=soc,
                        status=status,
                        power=power,
                        raw=line.strip(),
                        energy_stored=0.0,
                        cell_voltage_min=cell_min,
                        cell_voltage_max=cell_max,
                        cell_temp_min=temp_min,
                        cell_temp_max=temp_max,
                        voltage_state=volt_state,
                        current_state=curr_state,
                        temp_state=temp_state,
                    )
                    batteries.append(bat)
                    
                    total_voltage += voltage
                    total_current += current
                    total_soc += soc
                    valid_lines += 1
                    
                except (ValueError, IndexError) as error:
                    _LOGGER.error(f"Error parsing pwr line '{line}': {error}")
                    continue
        
        current_system.batteries = batteries
        current_system.raw = raw_text
        
        if valid_lines > 0:
            current_system.voltage = round(total_voltage / valid_lines, 3)
            current_system.current = round(total_current, 2)
            current_system.soc = round(total_soc / valid_lines, 1)
            current_system.cell_voltage_min = min(b.cell_voltage_min for b in batteries)
            current_system.cell_voltage_max = max(b.cell_voltage_max for b in batteries)
            current_system.cell_temp_min = min(b.cell_temp_min for b in batteries)
            current_system.cell_temp_max = max(b.cell_temp_max for b in batteries)
            current_system.power = round(current_system.voltage * current_system.current, 1)
        
        return current_system

    @staticmethod
    def parse_bat(raw_text: str) -> Optional[float]:
        """Parses 'bat <id>' output. Returns remaining capacity in Ah, or None.

        Every cell row ends with e.g. "89%      42586 mAH"; the value is the
        module's remaining capacity, so the first row is enough.
        """
        match = re.search(r"\d+%\s+(\d+)\s*mAH", raw_text, re.IGNORECASE)
        return int(match.group(1)) / 1000.0 if match else None

    @staticmethod
    def parse_bat_cells(raw_text: str) -> Optional[List[float]]:
        """Parses 'bat <id>' output. Returns per-cell voltages in V (cell order), or None."""
        cells = {}
        for m in re.finditer(r"^\s*(\d+)\s+(\d+)\s+-?\d+\s+-?\d+\s+\S+.*?\d+%\s+\d+\s*mAH", raw_text, re.M | re.I):
            cells[int(m.group(1))] = int(m.group(2)) / 1000.0
        return [cells[k] for k in sorted(cells)] or None

    @staticmethod
    def parse_info(raw_text: str, target: PylontechBattery) -> PylontechBattery:
        """Parses 'info <id>' command output into a module."""
        system = target
        lines = raw_text.splitlines()
        for line in lines:
            if ":" in line:
                parts = line.split(":", 1)
                key = parts[0].strip().lower()
                val = parts[1].strip()
                
                # Device address      : 1
                # Manufacturer        : Pylon
                # Board version       : PHANTOMSAV10R03
                # Main Soft version   : B66.6
                # Soft  version       : V2.4
                # Boot  version       : V2.0
                # Comm version        : V2.0
                # Barcode             : PPTBH02400710243
                # Specification       : 48V/50AH
                # Cell Number         : 15
                
                if "manufacturer" in key: system.manufacturer = val
                if "device name" in key or "model" in key: system.model = val
                if "board version" in key: system.hw_version = val
                if "main soft" in key or "sw_version" in key: system.fw_version = val
                if "barcode" in key: system.barcode = val
                if "specification" in key: system.spec = val
                # Max Dischg Curr     : -100000mA
                # Max Charge Curr     : 102000mA
                if "max charge curr" in key or "max dischg curr" in key:
                    m = re.search(r"-?\d+", val)
                    if m:
                        amps = abs(int(m.group())) / 1000.0
                        if "charge" in key and "dischg" not in key:
                            system.max_charge_current = amps
                        else:
                            system.max_discharge_current = amps
                if "cell number" in key:
                    try:
                        system.cell_count = int(val)
                    except: pass
                    
        return system

    @staticmethod
    def parse_stat(raw_text: str, system: PylontechSystem) -> PylontechSystem:
        """Parses 'stat' command output."""
        # Clean output from docs:
        # CYCLE Times     :      430
        
        # We look for "CYCLE Times"
        cycle_match = re.search(r"CYCLE Times\s*:\s*(\d+)", raw_text, re.IGNORECASE)
        if cycle_match:
            system.cycles = int(cycle_match.group(1))
            
        # SOH? The docs 'stat' output doesn't show SOH explicitly as a key value pair in the list?
        # "SOH Times       :        0" ? No that's probably a counter of SOH events.
        # "Pwr Coulomb     : 153311400"
        
        # The 'soh' command output in docs shows "SOHCount   SOHStatus". It doesn't show SOH %.
        # Usually Pylontech gives SOH%. 
        # But 'stat' output in docs has "Pwr Percent : 89". Maybe that's SOC?
        
        # If the user says "exclude info from individual battery", implying we should find it for stack.
        # If 'soh' command gives 0 SOHCount, maybe SOH is not reported nicely.
        # Let's check 'info' or 'pwr'.
        # 'pwr' doesn't show SOH.
        
        # In previous code we looked for "SOH : value".
        # If not found, we might default to 100 or None.
        
        return system

    @staticmethod
    def parse_time(raw_text: str, system: PylontechSystem) -> PylontechSystem:
        """Parses 'time' command output.
        Example: Ds3231 2025-12-21 21:14:53
        """
        # Look for YYYY-MM-DD HH:MM:SS pattern
        match = re.search(r"(\d{4}-\d{2}-\d{2}\s\d{2}:\d{2}:\d{2})", raw_text)
        if match:
             system.bms_time = match.group(1)
        return system

    @staticmethod
    def generate_time_command(timestamp: datetime) -> str:
        """Generates the 'time' command for specific datetime."""
        # time [year] [month] [day] [hour] [minute] [second]
        # Example: time 25 12 21 13 00 00
        return timestamp.strftime("time %y %m %d %H %M %S")
