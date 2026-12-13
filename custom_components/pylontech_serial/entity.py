from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN

class PylontechSystemEntity(CoordinatorEntity):
    """Base class for Pylontech System entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, "system")},
            name="Pylontech Stack",
            manufacturer="Pylontech",
            model="US Series Stack",
        )

class PylontechBatteryEntity(CoordinatorEntity):
    """Base class for Pylontech per-battery entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, bat_id: int):
        super().__init__(coordinator)
        self._bat_id = bat_id
        info = next((b for b in (coordinator.data.batteries if coordinator.data else []) if b.sys_id == bat_id), None)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"battery_{bat_id}")},
            name=f"Pylontech Module {bat_id}",
            manufacturer=(info.manufacturer if info and info.manufacturer else "Pylontech"),
            model=(info.model if info and info.model else "US Module"),
            serial_number=info.barcode if info else None,
            sw_version=info.fw_version if info else None,
            hw_version=info.hw_version if info else None,
            via_device=(DOMAIN, "system"),
        )
