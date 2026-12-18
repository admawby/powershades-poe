from __future__ import annotations

import logging
import time
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DeviceInfo, PowerShadesClient, PowerShadesError, Status
from .const import DOMAIN, MOVING_TIMEOUT, SCAN_INTERVAL_IDLE, SCAN_INTERVAL_MOVING, SETTLED_POLLS

_LOGGER = logging.getLogger(__name__)


class PowerShadesCoordinator(DataUpdateCoordinator[Status]):
    """Polls one motor; speeds up while the shade is moving."""

    def __init__(self, hass: HomeAssistant, client: PowerShadesClient, info: DeviceInfo) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {info.name}",
            update_interval=timedelta(seconds=SCAN_INTERVAL_IDLE),
        )
        self.client = client
        self.info = info
        self.target: int | None = None
        self.direction: int = 0  # +1 opening, -1 closing, 0 idle
        self._moving_since = 0.0
        self._settled = 0

    async def _async_update_data(self) -> Status:
        # While a command (open/close/stop/set) is being delivered, don't poll:
        # the motor serves one connection at a time, and a poll racing a stop is
        # exactly what makes a mid-motion stop fail. Keep the last known state.
        if self.client.command_active and self.data is not None:
            return self.data
        try:
            status = await self.client.status()
        except PowerShadesError as err:
            raise UpdateFailed(str(err)) from err

        if self.direction:
            prev = self.data.position if self.data else None
            self._settled = self._settled + 1 if status.position == prev else 0
            reached = self.target is not None and status.position == self.target
            if reached or self._settled >= SETTLED_POLLS or time.monotonic() - self._moving_since > MOVING_TIMEOUT:
                self._idle()
        return status

    def moving(self, target: int | None, direction: int) -> None:
        """Note that a command was sent and poll fast until the shade settles."""
        self.target = target
        self.direction = direction
        self._moving_since = time.monotonic()
        self._settled = 0
        self.update_interval = timedelta(seconds=SCAN_INTERVAL_MOVING)

    def stopped(self) -> None:
        """Movement halted: drop back to idle polling."""
        self._idle()

    def _idle(self) -> None:
        self.target = None
        self.direction = 0
        self.update_interval = timedelta(seconds=SCAN_INTERVAL_IDLE)
