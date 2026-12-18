"""Local HTTP client for PowerShades TruePoE (POE2) motors.

The motor's embedded web server (lwIP) exposes everything through one
endpoint, reverse-engineered from the motor's own device.shtml/lib.js:

  GET /ajax.shtml?var=a,b,c      -> JSON array of strings, one per variable
  GET /ajax.shtml?<command>      -> empty 200 (up, down, stop, set_position=N, ...)
  GET /device.shtml              -> HTML with serial, hostname and device name

The server handles ONE TCP connection at a time, so every request to a host
is serialized through a lock. Crucially, a shade that is moving must still be
able to accept a `stop`: if a status poll and a stop command race on that
single connection one of them is dropped, which is why a naive stop "does
nothing" mid-motion. Two things prevent that here:

  * reads take the lock per attempt (never held across retry back-offs), so a
    waiting command slips in between a poll's retries; and
  * a command raises a priority flag (`command_active`) that the coordinator
    checks to skip status polls entirely while the command is in flight.

`stop` is additionally sent as a short burst of retries so a single dropped
request can't swallow it.
"""

from __future__ import annotations

import asyncio
import html
import json
import re
from dataclasses import dataclass

import aiohttp

STATUS_VARS = ("percent", "battery", "netsts", "device-status-bits", "version", "curfwpg")

BIT_DC_UP = 0
BIT_DC_DOWN = 1
BIT_DC_FAV = 2
BIT_DC_STOP = 3
BIT_POE = 4
BIT_CHARGING = 5
BIT_TOP_LIMIT = 6
BIT_BOTTOM_LIMIT = 7
BIT_WAND_UP = 16
BIT_WAND_DOWN = 17
BIT_WAND_STOP = 18

# Per-request HTTP timeouts. Kept short so a slow/ignored poll frees the shared
# connection quickly and a stop can land within a couple of seconds.
READ_TIMEOUT = 6
COMMAND_TIMEOUT = 6
DEVICE_INFO_TIMEOUT = 12


class PowerShadesError(Exception):
    """Motor did not answer or answered with something unexpected."""


@dataclass
class DeviceInfo:
    serial: str
    hostname: str
    name: str


@dataclass
class Status:
    position: int  # percent open, 0 = closed (down), 100 = open (up)
    battery_mv: int
    network: str
    bits: int
    firmware: str
    firmware_page: str

    def bit(self, n: int) -> bool:
        return bool((self.bits >> n) & 1)

    @property
    def poe(self) -> bool:
        return self.bit(BIT_POE)

    @property
    def charging(self) -> bool:
        return self.bit(BIT_CHARGING)

    @property
    def limits_set(self) -> bool:
        return self.bit(BIT_TOP_LIMIT) and self.bit(BIT_BOTTOM_LIMIT)


class PowerShadesClient:
    def __init__(self, host: str, session: aiohttp.ClientSession) -> None:
        self.host = host
        self._session = session
        self._lock = asyncio.Lock()
        self._cmd_active = 0

    @property
    def command_active(self) -> bool:
        """True while a movement/stop command is being delivered.

        The coordinator reads this to skip status polls, so the single-
        connection motor isn't answering a poll when a stop arrives.
        """
        return self._cmd_active > 0

    async def _raw(self, path: str, timeout: float) -> str:
        url = f"http://{self.host}/{path}"
        async with self._session.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            if resp.status != 200:
                raise PowerShadesError(f"{url} returned HTTP {resp.status}")
            return await resp.text(errors="replace")

    async def _read(self, path: str, retries: int = 2, timeout: float = READ_TIMEOUT) -> str:
        """A status/info GET. The lock is taken per attempt and released during
        the back-off, so a pending command can slip in between retries."""
        last: Exception | None = None
        for attempt in range(retries + 1):
            try:
                async with self._lock:
                    return await self._raw(path, timeout)
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                last = err
                # Don't keep retrying (and re-grabbing the connection) while a
                # command is waiting for it.
                if attempt < retries and not self.command_active:
                    await asyncio.sleep(0.5 * (attempt + 1))
                else:
                    break
        raise PowerShadesError(f"http://{self.host}/{path}: {last!r}")

    async def _command(self, cmd: str, tries: int = 2, gap: float = 0.25) -> None:
        """A control GET, sent with priority over polling and retried in a
        tight burst so a single dropped request doesn't lose the command."""
        path = "ajax.shtml?" + cmd
        last: Exception | None = None
        self._cmd_active += 1
        try:
            async with self._lock:
                for attempt in range(tries):
                    try:
                        await self._raw(path, COMMAND_TIMEOUT)
                        return
                    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                        last = err
                        if attempt < tries - 1:
                            await asyncio.sleep(gap)
        finally:
            self._cmd_active -= 1
        raise PowerShadesError(f"{self.host} command {cmd!r} failed: {last!r}")

    async def read_vars(self, names: tuple[str, ...] | list[str]) -> list[str]:
        text = await self._read("ajax.shtml?var=" + ",".join(names))
        try:
            values = json.loads(text.replace("\n", "\\n").replace("\r", "\\r"))
        except ValueError as err:
            raise PowerShadesError(f"bad response from {self.host}: {text[:80]!r}") from err
        if not isinstance(values, list) or len(values) != len(names):
            raise PowerShadesError(f"unexpected response from {self.host}: {text[:80]!r}")
        return [str(v) for v in values]

    async def status(self) -> Status:
        v = await self.read_vars(STATUS_VARS)
        return Status(
            position=_int(v[0]),
            battery_mv=_int(v[1]),
            network=v[2].strip(),
            bits=_int(v[3]),
            firmware=v[4].strip(),
            firmware_page=v[5].strip(),
        )

    async def device_info(self) -> DeviceInfo:
        page = await self._read("device.shtml", timeout=DEVICE_INFO_TIMEOUT)
        serial = _after_label(page, "Serial Number:")
        hostname = _after_label(page, "Hostname:")
        m = re.search(r'id="devname"[^>]*value="([^"]*)"', page, re.S)
        name = html.unescape(m.group(1)).strip() if m else ""
        if not serial:
            raise PowerShadesError(f"{self.host} does not look like a PowerShades PoE motor")
        return DeviceInfo(serial=serial, hostname=hostname, name=name or hostname)

    async def open(self) -> None:
        await self._command("up")

    async def close(self) -> None:
        await self._command("down")

    async def stop(self) -> None:
        # Sent as a burst: a stop that arrives mid-motion must not be lost to a
        # single dropped request on the one-connection server.
        await self._command("stop", tries=4, gap=0.25)

    async def set_position(self, percent_open: int) -> None:
        await self._command(f"set_position={max(0, min(100, int(percent_open)))}")

    async def step_up(self) -> None:
        await self._command("step_up")

    async def step_down(self) -> None:
        await self._command("step_down")


def _int(s: str) -> int:
    try:
        return int(float(s))
    except ValueError:
        return 0


def _after_label(page: str, label: str) -> str:
    m = re.search(re.escape(label) + r"</label>.*?<label>([^<]*)</label>", page, re.S)
    return html.unescape(m.group(1)).strip() if m else ""
