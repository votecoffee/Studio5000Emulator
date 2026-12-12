"""Tagless v35 FBD functions with typed inputs and one output."""

from . import fbd_boolean
from .arithmetic import binary
from .bitwise import BITWISE_BINARY, masked_match
from .model import ModelError, coerce
from .numeric_storage import convert
from .real_math import (FUNCTIONS, INTEGER_ROOT_POWER, floating_result,
                        integer_power_result, real, rounded_integer_root,
                        truncate_floating_source)
from .relations import INSTRUCTION_RELATIONS, within_limits


BINARY = ('ADD', 'SUB', 'MUL', 'DIV', 'MOD')
UNARY = {'ABS': abs, 'NEG': lambda value: -value}
BOOL_INPUTS = {'BAND_F': ('In1', 'In2'), 'BOR_F': ('In1', 'In2'),
               'BXOR_F': ('In1', 'In2'), 'BNOT_F': ('In',)}
WORD_FUNCTIONS = frozenset((*BITWISE_BINARY, 'NOT', 'MEQ'))
FLOAT_FUNCTIONS = FUNCTIONS.keys() - {'SQR'}
ADVANCED_MATH = FLOAT_FUNCTIONS | INTEGER_ROOT_POWER
ADVANCED_TYPES = ('DINT', 'LINT', 'REAL', 'LREAL')
INPUTS = {
    **dict.fromkeys((f'{name}_F' for name in (*BINARY, *INSTRUCTION_RELATIONS, *BITWISE_BINARY)),
                    ('SourceA', 'SourceB')),
    **dict.fromkeys((f'{name}_F' for name in (*UNARY, 'NOT')), ('Source',)),
    'LIM_F': ('LowLimit', 'Test', 'HighLimit'),
    'MEQ_F': ('Source', 'Mask', 'Compare'),
    **dict.fromkeys((f'{name}_F' for name in sorted(FLOAT_FUNCTIONS | {'TRN'})), ('Source',)),
    'SQR_F': ('SourceA',),
    'XPY_F': ('SourceA', 'SourceB'),
    **BOOL_INPUTS,
}
# Logix ranks both basic arithmetic and comparison inputs the same way.
NUMERIC_TYPES = ('SINT', 'USINT', 'INT', 'UINT', 'DINT', 'UDINT',
                 'LINT', 'ULINT', 'REAL', 'LREAL')
PROMOTED_TYPES = NUMERIC_TYPES[4:]
COMPARISONS = frozenset((*INSTRUCTION_RELATIONS, 'LIM'))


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
    if operation == 'TRN':
        source, = pin_types
        if source not in ('REAL', 'LREAL'):
            raise ModelError(f'FBD {name} requires a REAL or LREAL input')
        return source, 'LINT'
    if operation in ADVANCED_MATH:
        if any(dtype not in ADVANCED_TYPES for dtype in pin_types):
            raise ModelError(f'FBD {name} requires DINT, LINT, REAL or LREAL inputs')
        widest = next(dtype for dtype in reversed(ADVANCED_TYPES) if dtype in pin_types)
        if operation in FLOAT_FUNCTIONS and widest in ('DINT', 'LINT'):
            widest = 'REAL'
        return widest, widest
    if any(dtype not in NUMERIC_TYPES for dtype in pin_types):
        raise ModelError(f'FBD {name} requires numeric inputs')
    if operation == 'ABS':
        # The v35 ABS_F pin table includes the narrow integer result types.
        source, = pin_types
        return source, source
    widest = next((dtype for dtype in reversed(PROMOTED_TYPES) if dtype in pin_types), 'DINT')
    return widest, 'BOOL' if operation in COMPARISONS else widest


def promote(args, input_types, dtype):
    if dtype == 'REAL':
        # Round wide integers directly to binary32, without an intermediate float.
        return [convert(value, source, dtype) if source in ('LINT', 'ULINT') else real(value)
                for value, source in zip(args, input_types, strict=True)]
    return [coerce(value, dtype) for value in args]


def evaluate(name, args, operand_type, result_type, input_types):
    if any(value is None for value in args):
        raise ModelError(f'FBD {name} input is unknown')
    operation = name.removesuffix('_F')
    if name in BOOL_INPUTS:
        return fbd_boolean.evaluate(operation, args)
    if operation == 'TRN':
        return coerce(truncate_floating_source(args[0], operand_type), result_type)
    if operation in COMPARISONS or operation in BINARY or operation in UNARY:
        args = promote(args, input_types, operand_type)
    elif operand_type == 'REAL':
        args = [real(value) for value in args]
    elif operand_type == 'LREAL':
        args = [coerce(value, 'LREAL') for value in args]
    if operation in COMPARISONS:
        if operation == 'LIM':
            return within_limits(*args)
        return INSTRUCTION_RELATIONS[operation](*args)
    if operation == 'MEQ':
        result = masked_match(*args)
    elif operation in BITWISE_BINARY:
        result = BITWISE_BINARY[operation](*args)
    elif operation == 'NOT':
        result = ~args[0]
    elif operation in UNARY:
        result = UNARY[operation](*args)
    elif operation in ADVANCED_MATH:
        if operand_type in ('DINT', 'LINT'):
            result = (rounded_integer_root(args[0]) if operation == 'SQR'
                      else integer_power_result(*args, operand_type))
        else:
            try:
                result = floating_result(operation, *args)
            except (ValueError, OverflowError) as error:
                raise ModelError(f'FBD {name} outside the finite {operand_type} math profile') from error
    else:
        if operation in ('DIV', 'MOD') and args[1] == 0:
            raise ModelError(f'FBD {name} zero divisor')
        result = binary(operation, *args, integer=operand_type not in ('REAL', 'LREAL'))
    return real(result) if result_type == 'REAL' else coerce(result, result_type)
