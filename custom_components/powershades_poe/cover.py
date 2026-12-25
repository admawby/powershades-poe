from __future__ import annotations

from typing import Any

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PowerShadesConfigEntry
from .entity import PowerShadesEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: PowerShadesConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([PowerShadesCover(entry.runtime_data)])


class PowerShadesCover(PowerShadesEntity, CoverEntity):
    _attr_name = None
    _attr_device_class = CoverDeviceClass.SHADE
    _attr_supported_features = (
        CoverEntityFeature.OPEN
        | CoverEntityFeature.CLOSE
        | CoverEntityFeature.STOP
        | CoverEntityFeature.SET_POSITION
    )

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "cover")

    @property
    def current_cover_position(self) -> int | None:
        return self.coordinator.data.position if self.coordinator.data else None

    @property
    def is_closed(self) -> bool | None:
        pos = self.current_cover_position
        return None if pos is None else pos == 0

    @property
    def is_opening(self) -> bool:
        return self.coordinator.direction > 0

    @property
    def is_closing(self) -> bool:
        return self.coordinator.direction < 0

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        # Surfaced so a tripped overrun guard is visible, not just in the log.
        last = self.coordinator.last_overrun
        if last is None:
            return None
        return {
            "last_overrun_stop": last.isoformat(),
            "last_overrun_position": self.coordinator.last_overrun_position,
        }

    async def _after_command(self, target: int | None, direction: int) -> None:
        self.coordinator.moving(target, direction)
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self.coordinator.client.open()
        await self._after_command(100, 1)

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self.coordinator.client.close()
        await self._after_command(0, -1)

    async def async_stop_cover(self, **kwargs: Any) -> None:
        # stop() takes priority over polling and bursts its retries, so it lands
        # even while the shade is moving. Only mark idle once it has been sent.
        await self.coordinator.client.stop()
        self.coordinator.stopped()
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        target = int(kwargs[ATTR_POSITION])
        await self.coordinator.client.set_position(target)
        current = self.current_cover_position or 0
        await self._after_command(target, 1 if target > current else -1 if target < current else 0)
