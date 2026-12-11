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
