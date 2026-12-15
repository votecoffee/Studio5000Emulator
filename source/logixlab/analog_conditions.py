"""Level and rate-of-change calculations for analog alarm instructions."""
from typing import NamedTuple

from .model import ModelError, coerce


class RocSample(NamedTuple):
    period: float
    time_ms: int
    value: float
    rate: float | None


def sample_roc(previous, period, sample, now):
    if not period:
        return None
    if previous is None or previous.period != period:
        return RocSample(period, now, sample, 0.0)
    # Compare seconds in REAL so a configured 0.1 s expires at 100 ms.
    if coerce((now - previous.time_ms) / 1000, 'REAL') < period:
        return previous
    try:
        rate = coerce((sample - previous.value) / period, 'REAL')
    except (OverflowError, ModelError):
        rate = None
    return RocSample(period, now, sample, rate)



def level_condition(sample, limit, band, *, high, inclusive=True):
    threshold = limit - band if high else limit + band
    if sample == threshold:
        return inclusive
    return sample > threshold if high else sample < threshold


def roc_conditions(rate, positive, negative):
    return positive > 0 and rate >= positive, negative > 0 and rate <= -negative
