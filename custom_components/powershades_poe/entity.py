from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import PowerShadesCoordinator


class PowerShadesEntity(CoordinatorEntity[PowerShadesCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: PowerShadesCoordinator, key: str) -> None:
        super().__init__(coordinator)
        info = coordinator.info
        self._attr_unique_id = f"{info.serial}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, info.serial)},
            name=info.name,
            manufacturer=MANUFACTURER,
            model=MODEL,
            serial_number=info.serial,
            sw_version=coordinator.data.firmware if coordinator.data else None,
            configuration_url=f"http://{coordinator.client.host}/device.shtml",
        )
