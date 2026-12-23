"""Shared stimulus and metrics for the pin-level ATU comparison.

All measurements are in CPU clock cycles. This is a period/rate test,
not a phase-alignment test: the ATU is not a phase-locked loop.
"""

from statistics import mean


def stimulus():
    """Return rising-edge cycles and stage boundaries for all three modes."""
    runs = [
        ("fractional", [64, 65] * 24),
        ("step_up", [80] * 40),
        ("step_down", [48] * 40),
        ("jitter", [62, 67, 64, 65, 66, 63, 65, 64] * 6),
    ]
    cycle = 16
    edges = {cycle}
    stages = []
    for name, periods in runs:
        start = cycle
        for period in periods:
            cycle += period
            edges.add(cycle)
        stages.append({
            "name": name,
            "start": start,
            "end": cycle,
            "tail_start": cycle - sum(periods[-16:]),
            "target_period": mean(periods),
        })
    return edges, stages


def measure(events, stage):
    """Measure only complete output intervals inside a stage.

    Steady-state metrics use the final 16 input intervals as the time
    window. Step convergence is the time from the input period change to
    completion of eight consecutive output gaps within one clock of the
    new target; null means it did not converge within that stage.
    """
    target = stage["target_period"]
    pairs = list(zip(events, events[1:]))
    gaps = [
        b - a for a, b in pairs
        if stage["tail_start"] <= a and b <= stage["end"]
    ]
    if len(gaps) < 4:
        raise AssertionError(f"Insufficient output gaps in {stage['name']}")

    avg_period = mean(gaps)
    convergence = None
    if stage["name"] in ("step_up", "step_down"):
        streak = 0
        for a, b in pairs:
            if a < stage["start"] or b > stage["end"]:
                continue
            streak = streak + 1 if abs((b - a) - target) <= 1 else 0
            if streak == 8:
                convergence = b - stage["start"]
                break

    return {
        "target_period": target,
        "mean_period": round(avg_period, 6),
        "mean_gap_error": round(mean(abs(g - target) for g in gaps), 6),
        "rate_error_pct": round(abs(target / avg_period - 1) * 100, 6),
        "gap_min": min(gaps),
        "gap_max": max(gaps),
        "gap_count": len(gaps),
        "convergence_clocks": convergence,
    }
