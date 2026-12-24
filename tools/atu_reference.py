"""Unbounded-integer ATU reference; deliberately independent of RTL word splits."""

MASK = 0xFFFFFFFF
SCALE = 256
MAX_INTERVAL = 0xFFFFFF


def period_update(previous, interval):
    """Return (estimate, valid sample); previous is None until first sample."""
    if not 1 <= interval <= MAX_INTERVAL:
        return previous, False
    sample = interval * SCALE
    if previous is None:
        return sample, True
    # Python // is signed floor division, matching the specified Q24.8 EWMA.
    return previous + (sample - previous) // 4, True


def deadline_class(now, target):
    """Classify an absolute target in the 32-bit modular scheduling horizon."""
    delta = (target - now) & MASK
    if delta == 0:
        return "immediate"
    if delta < 0x80000000:
        return "future"
    return "rejected"


def frozen_offsets(period, count):
    """Exact elapsed clocks for N events at a frozen Q24.8 period."""
    return [(n * period) // SCALE for n in range(1, count + 1)]


def fractional_reload(period, remainder):
    """Next integer gap and retained fractional phase."""
    return divmod(period + remainder, SCALE)
