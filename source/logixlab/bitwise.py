"""Binary logic on already-resolved integers or BOOL values."""
import operator

BITWISE_BINARY = {
    'AND': operator.and_,
    'OR': operator.or_,
    'XOR': operator.xor,
}

SYMBOLIC_BOOLEAN = {
    '&&': BITWISE_BINARY['AND'],
    '||': BITWISE_BINARY['OR'],
    '^^': BITWISE_BINARY['XOR'],
}

BOOLEAN_BINARY = {**BITWISE_BINARY, **SYMBOLIC_BOOLEAN}


def masked_match(source, mask, compare):
    """Test equality of the selected bits in two resolved patterns."""
    return (source & mask) == (compare & mask)


def masked_merge(source, mask, target):
    """Take selected bits from source and preserve the other target bits."""
    return (source & mask) | (target & ~mask)
