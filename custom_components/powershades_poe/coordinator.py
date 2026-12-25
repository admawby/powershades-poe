from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DeviceInfo, PowerShadesClient, PowerShadesError, Status
from .const import (
    DOMAIN,
    MOVING_TIMEOUT,
    OVERSHOOT_MARGIN,
    POSITION_MAX,
    POSITION_MIN,
    SCAN_INTERVAL_IDLE,
    SCAN_INTERVAL_MOVING,
    SETTLED_POLLS,
)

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
        self.last_overrun: datetime | None = None
        self.last_overrun_position: int | None = None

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
            # Overrun backstop: the motor's own limits have failed (a close ran
            # to -45%, an open to +170%). If it is travelling past the valid
            # range in the current direction, stop it ourselves.
            if self._is_overrun(status.position):
                _LOGGER.warning(
                    "%s overran its limit (position=%s%%, target=%s, direction=%s) — sending stop",
                    self.info.name, status.position, self.target, self.direction,
                )
                self.last_overrun = datetime.now(timezone.utc)
                self.last_overrun_position = status.position
                try:
                    await self.client.stop()
                except PowerShadesError as err:
                    _LOGGER.error("%s overran but stop failed: %s", self.info.name, err)
                self._idle()
                return status

            prev = self.data.position if self.data else None
            self._settled = self._settled + 1 if status.position == prev else 0
            reached = self.target is not None and status.position == self.target
            if reached or self._settled >= SETTLED_POLLS or time.monotonic() - self._moving_since > MOVING_TIMEOUT:
                self._idle()
        return status

    def _is_overrun(self, pos: int) -> bool:
        """True if the shade is moving past where it should be. Direction-aware
        so that recovering from an existing overrun (e.g. opening up from -45%)
        is not falsely halted."""
        if self.direction > 0:  # opening (position increasing toward the top)
            if pos > POSITION_MAX:
                return True
            if self.target is not None and pos > self.target + OVERSHOOT_MARGIN:
                return True
        elif self.direction < 0:  # closing (position decreasing toward the bottom)
            if pos < POSITION_MIN:
                return True
            if self.target is not None and pos < self.target - OVERSHOOT_MARGIN:
                return True
        return False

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
