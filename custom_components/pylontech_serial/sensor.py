"""Sensor platform for Pylontech Serial."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfElectricPotential,
    UnitOfElectricCurrent,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfEnergy,
    PERCENTAGE,
    EntityCategory,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .entity import PylontechSystemEntity, PylontechBatteryEntity

from .const import DOMAIN
# from .structs import PylontechSystem, PylontechBattery # Not strictly needed at runtime if we don't type hint heavily, but good for ref.

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    unique_id_prefix = entry.entry_id
    entities = []
    
    # --- System Sensors ---
    # Voltage
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_volt", 
        UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE, "voltage",
        state_class=SensorStateClass.MEASUREMENT,
        precision=3
    ))
    # Current
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_curr", 
        UnitOfElectricCurrent.AMPERE, SensorDeviceClass.CURRENT, "current",
        state_class=SensorStateClass.MEASUREMENT
    ))
    # SOC
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_soc", 
        PERCENTAGE, SensorDeviceClass.BATTERY, "soc",
        state_class=SensorStateClass.MEASUREMENT
    ))
    # Power
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_power", 
        UnitOfPower.WATT, SensorDeviceClass.POWER, "power",
        state_class=SensorStateClass.MEASUREMENT
    ))
    # Energy In
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_energy_in", 
        UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY, "energy_in",
        state_class=SensorStateClass.TOTAL_INCREASING
    ))
    # Energy Out
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_energy_out", 
        UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY, "energy_out",
        state_class=SensorStateClass.TOTAL_INCREASING
    ))
    # Stored Energy
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_energy_stored", 
        UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY_STORAGE, "energy_stored",
        state_class=SensorStateClass.MEASUREMENT
    ))
    # Remaining capacity (System, sum of the modules)
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_remaining_capacity",
        "Ah", None, "remaining_capacity",
        state_class=SensorStateClass.MEASUREMENT,
        precision=1
    ))
    # SOH (System)
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_soh", 
        PERCENTAGE, SensorDeviceClass.BATTERY, "soh",
        state_class=SensorStateClass.MEASUREMENT
    ))
    # Cycles (System)
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_cycles", 
        None, None, "cycles",
        state_class=SensorStateClass.MEASUREMENT
    ))
    # Min / Max cell voltage (System)
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_cell_volt_min",
        UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE, "cell_voltage_min",
        state_class=SensorStateClass.MEASUREMENT,
        precision=3
    ))
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_cell_volt_max",
        UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE, "cell_voltage_max",
        state_class=SensorStateClass.MEASUREMENT,
        precision=3
    ))
    # Cell imbalance (System, computed: max - min)
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_cell_volt_diff",
        UnitOfElectricPotential.MILLIVOLT, SensorDeviceClass.VOLTAGE, "cell_voltage_diff",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        precision=0
    ))
    # Min / Max cell temperature (System)
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_cell_temp_min",
        UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE, "cell_temp_min",
        state_class=SensorStateClass.MEASUREMENT,
        precision=0
    ))
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_cell_temp_max",
        UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE, "cell_temp_max",
        state_class=SensorStateClass.MEASUREMENT,
        precision=0
    ))
    # Raw Data (System)
    entities.append(PylontechSystemSensor(
        coordinator, unique_id_prefix, "sys_raw", 
        None, None, "raw",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False
    ))

    entities.append(PylontechSystemSensor(coordinator, unique_id_prefix, "sys_bms_time", None, None, "bms_time", entity_category=EntityCategory.DIAGNOSTIC))


    # --- Per Battery Sensors ---
    # We iterate initially available batteries. If batteries increase dynamically, we need execution loop logic or reload.
    # Standard practice: Iterate current data.
    if coordinator.data and coordinator.data.batteries:
        for bat in coordinator.data.batteries:
            bat_id = bat.sys_id
            
            # Standard Sensors
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "volt", UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE, "voltage", precision=3))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "cell_volt_min", UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE, "cell_voltage_min", precision=3))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "cell_volt_max", UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE, "cell_voltage_max", precision=3))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "cell_volt_diff", UnitOfElectricPotential.MILLIVOLT, SensorDeviceClass.VOLTAGE, "cell_voltage_diff", entity_category=EntityCategory.DIAGNOSTIC, precision=0))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "curr", UnitOfElectricCurrent.AMPERE, SensorDeviceClass.CURRENT, "current"))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "temp", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE, "temperature"))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "cell_temp_min", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE, "cell_temp_min", precision=0))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "cell_temp_max", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE, "cell_temp_max", precision=0))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "remaining_capacity", "Ah", None, "remaining_capacity"))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "volt_state", None, None, "voltage_state", entity_category=EntityCategory.DIAGNOSTIC))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "curr_state", None, None, "current_state", entity_category=EntityCategory.DIAGNOSTIC))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "temp_state", None, None, "temp_state", entity_category=EntityCategory.DIAGNOSTIC))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "soc", PERCENTAGE, SensorDeviceClass.BATTERY, "soc"))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "power", UnitOfPower.WATT, SensorDeviceClass.POWER, "power"))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "energy_stored", UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY_STORAGE, "energy_stored"))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "status", None, None, "status"))
            
            # Module info (Diagnostic, from 'info <id>')
            D = EntityCategory.DIAGNOSTIC
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "spec", None, None, "spec", entity_category=D))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "cell_count", None, None, "cell_count", entity_category=D))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "nominal_capacity", "Ah", None, "nominal_capacity_ah", entity_category=D))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "nominal_energy", UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY_STORAGE, "nominal_energy_kwh", entity_category=D))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "max_charge_current", UnitOfElectricCurrent.AMPERE, SensorDeviceClass.CURRENT, "max_charge_current", entity_category=D))
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "max_discharge_current", UnitOfElectricCurrent.AMPERE, SensorDeviceClass.CURRENT, "max_discharge_current", entity_category=D))

            # Diagnostic
            entities.append(PylontechBatterySensor(coordinator, unique_id_prefix, bat_id, "raw", None, None, "raw", entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False))

    async_add_entities(entities)


class PylontechSystemSensor(PylontechSystemEntity, SensorEntity):
    """Representation of a System-wide Sensor."""

    def __init__(self, coordinator, unique_id_prefix, key, unit, device_class, attr_name, state_class=None, entity_category=None, entity_registry_enabled_default=True, precision=None):
        super().__init__(coordinator)
        self._attribute_key = attr_name # field name in struct
        self._unit = unit
        self._device_class = device_class
        self._attr_state_class = state_class
        self._attr_entity_category = entity_category
        self._attr_entity_registry_enabled_default = entity_registry_enabled_default
        self._attr_suggested_display_precision = precision
        
        self._attr_unique_id = f"{unique_id_prefix}_{key}"
        self._attr_translation_key = key

    @property
    def native_value(self):
        if not self.coordinator.data: return None
        return getattr(self.coordinator.data, self._attribute_key, None)

    @property
    def native_unit_of_measurement(self):
        return self._unit

    @property
    def device_class(self):
        return self._device_class
    

class PylontechBatterySensor(PylontechBatteryEntity, SensorEntity):
    """Representation of a Per-Battery Sensor."""

    def __init__(self, coordinator, unique_id_prefix, bat_id, suffix, unit, device_class, attr_name, entity_category=None, entity_registry_enabled_default=True, precision=None):
        super().__init__(coordinator, bat_id)
        self._attribute_key = attr_name
        self._unit = unit
        self._device_class = device_class
        self._attr_entity_category = entity_category
        self._attr_entity_registry_enabled_default = entity_registry_enabled_default
        self._attr_suggested_display_precision = precision
        
        self._attr_unique_id = f"{unique_id_prefix}_bat{bat_id}_{suffix}"
        self._attr_translation_key = f"bat_{suffix}"
        self._expose_cells = suffix == "cell_volt_diff"

    @property
    def extra_state_attributes(self):
        if not self._expose_cells or not self.coordinator.data: return None
        for b in self.coordinator.data.batteries:
            if b.sys_id == self._bat_id and b.cell_voltages:
                return {"cell_voltages": b.cell_voltages}
        return None

    @property
    def native_value(self):
        if not self.coordinator.data: return None
        for b in self.coordinator.data.batteries:
            if b.sys_id == self._bat_id:
                return getattr(b, self._attribute_key, None)
        return None

    @property
    def native_unit_of_measurement(self):
        return self._unit

    @property
    def device_class(self):
        return self._device_class
