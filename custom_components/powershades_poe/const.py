DOMAIN = "powershades_poe"
MANUFACTURER = "PowerShades"
MODEL = "TruePoE motor"

SCAN_INTERVAL_IDLE = 20  # seconds
SCAN_INTERVAL_MOVING = 2
# Stop fast polling after the position has been unchanged this many polls.
SETTLED_POLLS = 3
# ...or after this long, whatever happens.
MOVING_TIMEOUT = 120
