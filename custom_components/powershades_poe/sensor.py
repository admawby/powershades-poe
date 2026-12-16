from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfElectricPotential
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PowerShadesConfigEntry
from .entity import PowerShadesEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: PowerShadesConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities([BatteryVoltage(c), NetworkStatus(c)])


class BatteryVoltage(PowerShadesEntity, SensorEntity):
    _attr_name = "Battery voltage"
    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_suggested_display_precision = 2
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "battery_voltage")

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.battery_mv / 1000 if self.coordinator.data else None


class NetworkStatus(PowerShadesEntity, SensorEntity):
    _attr_name = "Cloud status"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "network_status")

    @property
    def native_value(self) -> str | None:
        return self.coordinator.data.network if self.coordinator.data else None
