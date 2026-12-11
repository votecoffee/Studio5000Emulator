"""Tagless v35 FBD numeric functions with typed inputs and one output."""

from .arithmetic import binary
from .model import ModelError, coerce
from .real_math import real
from .relations import INSTRUCTION_RELATIONS


BINARY = ('ADD', 'SUB', 'MUL', 'DIV', 'MOD')
UNARY = {'ABS': abs, 'NEG': lambda value: -value}
INPUTS = {
    **dict.fromkeys((f'{name}_F' for name in (*BINARY, *INSTRUCTION_RELATIONS)), ('SourceA', 'SourceB')),
    **dict.fromkeys((f'{name}_F' for name in UNARY), ('Source',)),
}
OUTPUT = 'Dest'
NUMERIC = ('DINT', 'REAL')


def types(name, pin_types):
    if any(dtype not in NUMERIC for dtype in pin_types):
        raise ModelError(f'FBD {name} requires DINT or REAL inputs')
    operand_type = 'REAL' if 'REAL' in pin_types else 'DINT'
    result_type = 'BOOL' if name.removesuffix('_F') in INSTRUCTION_RELATIONS else operand_type
    return operand_type, result_type


def evaluate(name, args, operand_type, result_type):
    if any(value is None for value in args):
        raise ModelError(f'FBD {name} input is unknown')
    operation = name.removesuffix('_F')
    if operand_type == 'REAL':
        args = [real(value) for value in args]
    if operation in INSTRUCTION_RELATIONS:
        result = INSTRUCTION_RELATIONS[operation](*args)
    elif operation in UNARY:
        result = UNARY[operation](*args)
    else:
        if operation in ('DIV', 'MOD') and args[1] == 0:
            raise ModelError(f'FBD {name} zero divisor')
        result = binary(operation, *args, integer=operand_type == 'DINT')
    return real(result) if result_type == 'REAL' else coerce(result, result_type)
