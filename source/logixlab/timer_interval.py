"""Timing calculation for a timer with a validated accumulator and preset."""


def advance_interval(accumulator, elapsed_ms, preset, *, limit):
    """Advance an active interval and report whether it reached the preset."""
    accumulator = min(accumulator + elapsed_ms, limit)
    return accumulator, accumulator >= preset
