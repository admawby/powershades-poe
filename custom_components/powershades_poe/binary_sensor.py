from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PowerShadesConfigEntry
from .api import BIT_BOTTOM_LIMIT, BIT_CHARGING, BIT_POE, BIT_TOP_LIMIT
from .entity import PowerShadesEntity

SENSORS = (
    ("poe", "PoE power", BIT_POE, BinarySensorDeviceClass.POWER, True),
    ("charging", "Battery charging", BIT_CHARGING, BinarySensorDeviceClass.BATTERY_CHARGING, True),
    ("top_limit", "Top limit set", BIT_TOP_LIMIT, None, False),
    ("bottom_limit", "Bottom limit set", BIT_BOTTOM_LIMIT, None, False),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: PowerShadesConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities(StatusBit(c, *s) for s in SENSORS)


class StatusBit(PowerShadesEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, key, name, bit, device_class, enabled) -> None:
        super().__init__(coordinator, key)
        self._attr_name = name
        self._bit = bit
        self._attr_device_class = device_class
        self._attr_entity_registry_enabled_default = enabled

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.bit(self._bit) if self.coordinator.data else None
