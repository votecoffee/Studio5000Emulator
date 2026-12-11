"""Cycle clocks and pulse duration limits for simulated process instructions."""
from .st_accumulate import elapsed_ms


def advance_cycle(name, now, state, cycle_seconds):
    elapsed = elapsed_ms(name, now, state)
    if state is None or not cycle_seconds:
        return 0.0, False
    period_ms = cycle_seconds * 1000
    accumulated = state['phase_ms'] + elapsed
    return accumulated % period_ms, accumulated >= period_ms


def duration_limits(minimum, maximum, cycle):
    invalid_max = not 0 <= maximum <= cycle
    if invalid_max:
        maximum = cycle
    invalid_min = not 0 <= minimum <= maximum
    if invalid_min:
        minimum = 0.0
    return minimum, maximum, invalid_min, invalid_max


def bounded_duration(duration, minimum, maximum):
    return 0.0 if duration < minimum else min(duration, maximum)
