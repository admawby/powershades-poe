"""Local HTTP client for PowerShades TruePoE (POE2) motors.

The motor's embedded web server (lwIP) exposes everything through one
endpoint, reverse-engineered from the motor's own device.shtml/lib.js:

  GET /ajax.shtml?var=a,b,c      -> JSON array of strings, one per variable
  GET /ajax.shtml?<command>      -> empty 200 (up, down, stop, set_position=N, ...)
  GET /device.shtml              -> HTML with serial, hostname and device name

The server handles one connection at a time and is slow, so every request
to a host goes through a lock and gets a generous timeout.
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
    def __init__(self, host: str, session: aiohttp.ClientSession, timeout: float = 15) -> None:
        self.host = host
        self._session = session
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._lock = asyncio.Lock()

    async def _get(self, path: str, retries: int = 2) -> str:
        url = f"http://{self.host}/{path}"
        last: Exception | None = None
        for attempt in range(retries + 1):
            try:
                async with self._lock:
                    async with self._session.get(url, timeout=self._timeout) as resp:
                        if resp.status != 200:
                            raise PowerShadesError(f"{url} returned HTTP {resp.status}")
                        return await resp.text(errors="replace")
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                last = err
                if attempt < retries:
                    await asyncio.sleep(0.5 * (attempt + 1))
        raise PowerShadesError(f"{url}: {last!r}")

    async def read_vars(self, names: tuple[str, ...] | list[str]) -> list[str]:
        text = await self._get("ajax.shtml?var=" + ",".join(names))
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
        page = await self._get("device.shtml")
        serial = _after_label(page, "Serial Number:")
        hostname = _after_label(page, "Hostname:")
        m = re.search(r'id="devname"[^>]*value="([^"]*)"', page, re.S)
        name = html.unescape(m.group(1)).strip() if m else ""
        if not serial:
            raise PowerShadesError(f"{self.host} does not look like a PowerShades PoE motor")
        return DeviceInfo(serial=serial, hostname=hostname, name=name or hostname)

    async def command(self, cmd: str) -> None:
        await self._get("ajax.shtml?" + cmd, retries=1)

    async def open(self) -> None:
        await self.command("up")

    async def close(self) -> None:
        await self.command("down")

    async def stop(self) -> None:
        await self.command("stop")

    async def set_position(self, percent_open: int) -> None:
        await self.command(f"set_position={max(0, min(100, int(percent_open)))}")

    async def step_up(self) -> None:
        await self.command("step_up")

    async def step_down(self) -> None:
        await self.command("step_down")


def _int(s: str) -> int:
    try:
        return int(float(s))
    except ValueError:
        return 0


def _after_label(page: str, label: str) -> str:
    m = re.search(re.escape(label) + r"</label>.*?<label>([^<]*)</label>", page, re.S)
    return html.unescape(m.group(1)).strip() if m else ""
