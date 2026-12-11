"""Tagless v35 FBD functions with typed inputs and one output."""

from . import fbd_boolean
from .arithmetic import binary
from .bitwise import BITWISE_BINARY, masked_match
from .model import ModelError, coerce
from .real_math import real
from .relations import INSTRUCTION_RELATIONS, within_limits


BINARY = ('ADD', 'SUB', 'MUL', 'DIV', 'MOD')
UNARY = {'ABS': abs, 'NEG': lambda value: -value}
BOOL_INPUTS = {'BAND_F': ('In1', 'In2'), 'BOR_F': ('In1', 'In2'),
               'BXOR_F': ('In1', 'In2'), 'BNOT_F': ('In',)}
WORD_FUNCTIONS = frozenset((*BITWISE_BINARY, 'NOT', 'MEQ'))
INPUTS = {
    **dict.fromkeys((f'{name}_F' for name in (*BINARY, *INSTRUCTION_RELATIONS, *BITWISE_BINARY)),
                    ('SourceA', 'SourceB')),
    **dict.fromkeys((f'{name}_F' for name in (*UNARY, 'NOT')), ('Source',)),
    'LIM_F': ('LowLimit', 'Test', 'HighLimit'),
    'MEQ_F': ('Source', 'Mask', 'Compare'),
    **BOOL_INPUTS,
}
NUMERIC = ('DINT', 'REAL')


def output_pin(name):
    return 'Out' if name in BOOL_INPUTS else 'Dest'


def types(name, pin_types):
    operation = name.removesuffix('_F')
    if name in BOOL_INPUTS:
        if any(dtype != 'BOOL' for dtype in pin_types):
            raise ModelError(f'FBD {name} requires BOOL inputs')
        return 'BOOL', 'BOOL'
    if operation in WORD_FUNCTIONS:
        if any(dtype != 'DINT' for dtype in pin_types):
            raise ModelError(f'FBD {name} requires DINT inputs')
        return 'DINT', 'BOOL' if operation == 'MEQ' else 'DINT'
    if any(dtype not in NUMERIC for dtype in pin_types):
        raise ModelError(f'FBD {name} requires DINT or REAL inputs')
    operand_type = 'REAL' if 'REAL' in pin_types else 'DINT'
    result_type = 'BOOL' if operation in INSTRUCTION_RELATIONS or operation == 'LIM' else operand_type
    return operand_type, result_type


def evaluate(name, args, operand_type, result_type):
    if any(value is None for value in args):
        raise ModelError(f'FBD {name} input is unknown')
    operation = name.removesuffix('_F')
    if name in BOOL_INPUTS:
        return fbd_boolean.evaluate(operation, args)
    if operand_type == 'REAL':
        args = [real(value) for value in args]
    if operation in INSTRUCTION_RELATIONS:
        result = INSTRUCTION_RELATIONS[operation](*args)
    elif operation == 'LIM':
        result = within_limits(*args)
    elif operation == 'MEQ':
        result = masked_match(*args)
    elif operation in BITWISE_BINARY:
        result = BITWISE_BINARY[operation](*args)
    elif operation == 'NOT':
        result = ~args[0]
    elif operation in UNARY:
        result = UNARY[operation](*args)
    else:
        if operation in ('DIV', 'MOD') and args[1] == 0:
            raise ModelError(f'FBD {name} zero divisor')
        result = binary(operation, *args, integer=operand_type == 'DINT')
    return real(result) if result_type == 'REAL' else coerce(result, result_type)
