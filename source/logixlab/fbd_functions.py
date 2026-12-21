"""Tagless v35 FBD functions with typed inputs and one output."""

from . import fbd_boolean
from .arithmetic import binary
from .bitwise import BITWISE_BINARY, masked_match
from .integer_math import bit_pattern, bit_value
from .model import INT_BITS, ModelError, coerce
from .numeric_storage import BITWISE_FLOATS, convert, floating_bitwise_pattern
from .comparisons import nonfinite_float
from .fbd_math import zero_remainder
from .real_math import (BINARY_FUNCTIONS, FUNCTIONS, INTEGER_ROOT_POWER, floating_result,
                        integer_power_result, real, rounded_integer_root,
                        truncate_floating_source)
from .relations import INSTRUCTION_RELATIONS, within_limits


BINARY = ('ADD', 'SUB', 'MUL', 'DIV', 'MOD')
UNARY = {'ABS': abs, 'NEG': lambda value: -value}
BOOL_INPUTS = {'BAND_F': ('In1', 'In2'), 'BOR_F': ('In1', 'In2'),
               'BXOR_F': ('In1', 'In2'), 'BNOT_F': ('In',)}
WORD_FUNCTIONS = frozenset((*BITWISE_BINARY, 'NOT', 'MEQ'))
UNARY_FLOAT_FUNCTIONS = FUNCTIONS.keys() - {'SQR'}
FLOAT_FUNCTIONS = UNARY_FLOAT_FUNCTIONS | BINARY_FUNCTIONS.keys()
ADVANCED_MATH = FLOAT_FUNCTIONS | INTEGER_ROOT_POWER
INPUTS = {
    **dict.fromkeys((f'{name}_F' for name in (*BINARY, *INSTRUCTION_RELATIONS, *BITWISE_BINARY)),
                    ('SourceA', 'SourceB')),
    **dict.fromkeys((f'{name}_F' for name in (*UNARY, 'NOT')), ('Source',)),
    'LIM_F': ('LowLimit', 'Test', 'HighLimit'),
    'MEQ_F': ('Source', 'Mask', 'Compare'),
    **dict.fromkeys((f'{name}_F' for name in sorted(UNARY_FLOAT_FUNCTIONS | {'TRN'})), ('Source',)),
    'ATAN2_F': ('SourceY', 'SourceX'),
    'SQR_F': ('SourceA',),
    'XPY_F': ('SourceA', 'SourceB'),
    **BOOL_INPUTS,
}
# Common ranking for overloaded numeric functions.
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
    if operation == 'MEQ' and any(dtype not in INT_BITS for dtype in pin_types):
        raise ModelError(f'FBD {name} requires integer inputs')
    if operation == 'TRN':
        source, = pin_types
        if source not in ('REAL', 'LREAL'):
            raise ModelError(f'FBD {name} requires a REAL or LREAL input')
        return source, 'LINT'
    if any(dtype not in NUMERIC_TYPES for dtype in pin_types):
        raise ModelError(f'FBD {name} requires numeric inputs')
    if operation == 'ABS':
        # The v35 ABS_F pin table includes the narrow integer result types.
        source, = pin_types
        return source, source
    if operation in WORD_FUNCTIONS:
        pin_types = tuple(BITWISE_FLOATS.get(dtype, dtype) for dtype in pin_types)
    widest = next((dtype for dtype in reversed(PROMOTED_TYPES) if dtype in pin_types), 'DINT')
    if operation in FLOAT_FUNCTIONS and widest not in ('REAL', 'LREAL'):
        return 'REAL', 'REAL'
    return widest, 'BOOL' if operation in COMPARISONS or operation == 'MEQ' else widest


def promote(args, input_types, dtype, *, allow_nonfinite=False):
    result = []
    for value, source in zip(args, input_types, strict=True):
        if allow_nonfinite and source in BITWISE_FLOATS and nonfinite_float(value):
            result.append(value)
        elif dtype == 'REAL':
            # Round wide integers directly to binary32, without an intermediate float.
            result.append(convert(value, source, dtype) if source in ('LINT', 'ULINT') else real(value))
        else:
            result.append(coerce(value, dtype))
    return result


def evaluate(engine, name, args, operand_type, result_type, input_types):
    if any(value is None for value in args):
        raise ModelError(f'FBD {name} input is unknown')
    operation = name.removesuffix('_F')
    if name in BOOL_INPUTS:
        return fbd_boolean.evaluate(operation, args)
    if operation == 'TRN':
        return coerce(truncate_floating_source(args[0], operand_type), result_type)
    if operation in WORD_FUNCTIONS:
        # Preserve each source pattern at its own width before zero extension.
        args = [floating_bitwise_pattern(value, source) if source in BITWISE_FLOATS else bit_pattern(value, source)
                for value, source in zip(args, input_types, strict=True)]
    else:
        args = promote(args, input_types, operand_type, allow_nonfinite=operation in INSTRUCTION_RELATIONS)
    if operation in COMPARISONS:
        if operation == 'LIM':
            return within_limits(*args)
        return INSTRUCTION_RELATIONS[operation](*args)
    if operation == 'MEQ':
        return masked_match(*args)
    if operation in BITWISE_BINARY:
        return bit_value(BITWISE_BINARY[operation](*args), result_type)
    if operation == 'NOT':
        return bit_value(~args[0], result_type)
    if operation in UNARY:
        result = UNARY[operation](*args)
    elif operation in ADVANCED_MATH:
        if operation in INTEGER_ROOT_POWER and operand_type not in ('REAL', 'LREAL'):
            result = (rounded_integer_root(args[0]) if operation == 'SQR'
                      else integer_power_result(*args, operand_type))
        else:
            try:
                result = floating_result(operation, *args)
            except (ValueError, OverflowError) as error:
                raise ModelError(f'FBD {name} outside the finite {operand_type} math profile') from error
    else:
        if operation == 'MOD' and args[1] == 0:
            return coerce(zero_remainder(engine), result_type)
        if operation == 'DIV' and args[1] == 0:
            raise ModelError(f'FBD {name} zero divisor')
        result = binary(operation, *args, integer=operand_type not in ('REAL', 'LREAL'))
    return real(result) if result_type == 'REAL' else coerce(result, result_type)
