DOMAIN = "powershades_poe"
MANUFACTURER = "PowerShades"
MODEL = "TruePoE motor"

SCAN_INTERVAL_IDLE = 20  # seconds
SCAN_INTERVAL_MOVING = 2
# Stop fast polling after the position has been unchanged this many polls.
SETTLED_POLLS = 3
# ...or after this long, whatever happens.
MOVING_TIMEOUT = 120

# Overrun guard. The motor is supposed to stop at its own taught limits, but
# those have proven unreliable (a close ran to -45%, an open to +170%). As a
# backstop, while HA is driving the shade, if the motor reports a position past
# the valid range in the direction of travel — or overshoots an intermediate
# target by this margin — the coordinator sends stop itself.
POSITION_MIN = 0
POSITION_MAX = 100
OVERSHOOT_MARGIN = 5  # percent past an intermediate set-position target
