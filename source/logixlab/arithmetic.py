"""Binary calculation shared by instruction and expression execution."""

import math
import operator

from .model import ModelError


SYMBOLS = {'+': 'ADD', '-': 'SUB', '*': 'MUL', '/': 'DIV', 'MOD': 'MOD'}
_COMMON = {'ADD': operator.add, 'SUB': operator.sub, 'MUL': operator.mul}


def quotient(left, right):
    """Truncate exact integer division toward zero."""
    if not right:
        raise ModelError('Integer divide by zero')
    magnitude = abs(left) // abs(right)
    return -magnitude if (left < 0) != (right < 0) else magnitude


def _integer_remainder(left, right):
    return left - quotient(left, right) * right


def floating_remainder(left, right):
    """Evaluate the floating remainder for a nonzero divisor."""
    if not math.isfinite(left) or math.isnan(right):
        return math.nan
    if math.isinf(right):
        return left
    return math.fmod(left, right)


_INTEGER = {**_COMMON, 'DIV': quotient, 'MOD': _integer_remainder}
_FLOATING = {**_COMMON, 'DIV': operator.truediv, 'MOD': floating_remainder}


def binary(operation, left, right, *, integer):
    """Calculate with already typed operands. The caller handles faults and writes."""
    operations = _INTEGER if integer else _FLOATING
    return operations[SYMBOLS.get(operation, operation)](left, right)
