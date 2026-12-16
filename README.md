# PowerShades TruePoE (Local)

Home Assistant integration that controls PowerShades TruePoE roller shade motors directly over the LAN. It needs no PowerShades cloud account, gateway or installer.

## How it works

Each motor runs a small web server (lwIP) on port 80 with no authentication. Its own `device.shtml` page drives the motor through a single endpoint:

| Request | Effect |
|---|---|
| `GET /ajax.shtml?var=percent,battery,netsts,device-status-bits,version,curfwpg` | JSON array of strings |
| `GET /ajax.shtml?up` / `down` / `stop` | move / stop |
| `GET /ajax.shtml?set_position=N` | go to N % open (0 = closed) |
| `GET /ajax.shtml?step_up` / `step_down` | jog |
| `GET /device.shtml` | HTML page holding the serial, hostname and device name |

`battery` is in millivolts. `device-status-bits`: 0–3 dry-contact up/down/fav/stop, 4 PoE present, 5 charging, 6 top limit set, 7 bottom limit set, 16–18 wand up/down/stop.

The integration deliberately does **not** expose limit setting, clearing limits, direction reversal, reboot, factory reset or firmware upload. Use the motor's own web page for those.

## Entities per motor

- `cover.<name>`: open / close / stop / set position
- Battery voltage (diagnostic)
- PoE power, battery charging (diagnostic); top/bottom limit set and cloud status (disabled by default)

Polling runs every 20 s, and every 2 s while the shade is moving.

## Install

Copy `custom_components/powershades_poe` into your HA `config/custom_components/` (or add this repo to HACS as a custom repository) and restart HA. Then go to Settings → Devices & services → Add integration → "PowerShades TruePoE (Local)", enter a motor's IP, and repeat for each motor. Give the motors fixed IPs in your router.
