"""Standalone ladder math for the v35 5580 software profile."""
import math

from .integer_math import CONTROLLERS, WIDE_TYPES, integer_operand, read_source
from .model import INT_BITS, ModelError, UnknownValueError, coerce, literal


def square_root(value):
    # Installed v35 SQR/SQRT specifies absolute-value handling, also in expressions.
    return math.sqrt(abs(value))


FUNCTIONS = {'SQR': square_root, 'LN': math.log, 'LOG': math.log10,
             'DEG': math.degrees, 'RAD': math.radians,
             'SIN': math.sin, 'COS': math.cos, 'TAN': math.tan,
             'ASN': math.asin, 'ACS': math.acos, 'ATN': math.atan}
BINARY_FUNCTIONS = {'ATAN2': math.atan2}
BASE_INSTRUCTIONS = frozenset((*FUNCTIONS, 'XPY'))
INSTRUCTIONS = BASE_INSTRUCTIONS | BINARY_FUNCTIONS.keys()
INTEGER_ROOT_POWER = frozenset(('SQR', 'XPY'))
UNIT_INTERVAL_TRIG = frozenset(('ASN', 'ACS'))
INVERSE_TRIG = UNIT_INTERVAL_TRIG | {'ATN'}
CIRCULAR_TRIG = frozenset(('SIN', 'COS', 'TAN'))
EXCEPTIONAL_UNARY = INVERSE_TRIG | CIRCULAR_TRIG | {'SQR', 'DEG', 'RAD'}
SOURCE_TYPES = frozenset(('SINT', 'INT', 'DINT', 'REAL'))
DESTINATION_TYPES = SOURCE_TYPES
LREAL_SOURCE_TYPES = frozenset((*INT_BITS, 'REAL', 'LREAL'))


def real(value):
    if type(value) not in (int, float):
        raise ModelError('Math source must be a known numeric scalar')
    try:
        return coerce(value, 'REAL')
    except (OverflowError, ValueError) as error:
        raise ModelError('Math value exceeds finite REAL range') from error


def truncate_floating_source(value, source_type):
    """Apply the source precision before discarding the fractional part."""
    source = coerce(value, 'LREAL') if source_type == 'LREAL' else real(value)
    return math.trunc(source)


def floating_result(name, *values):
    """Calculate advanced math on operands already converted to their precision."""
    if name == 'XPY':
        return math.pow(*values)
    if name in BINARY_FUNCTIONS:
        return BINARY_FUNCTIONS[name](*values)
    return FUNCTIONS[name](*values)


def round_ratio_to_real(numerator, denominator):
    """Round an integer ratio with a positive denominator to binary32 precision."""
    negative = numerator < 0
    numerator = abs(numerator)
    exponent = numerator.bit_length() - denominator.bit_length()
    if (numerator << max(-exponent, 0)) < (denominator << max(exponent, 0)):
        exponent -= 1

    # Normal REALs use 24 significant bits. Subnormals use the fixed 2^-149 unit.
    unit_exponent = max(exponent - 23, -149)
    numerator <<= max(-unit_exponent, 0)
    denominator <<= max(unit_exponent, 0)
    units, remainder = divmod(numerator, denominator)
    twice_remainder = 2 * remainder
    if twice_remainder > denominator or (twice_remainder == denominator and units % 2):
        units += 1
    result = math.ldexp(units, unit_exponent)
    return -result if negative else result


def rounded_integer_root(value):
    magnitude = abs(value)
    root = math.isqrt(magnitude)
    # The squared midpoint between root and root + 1 is root² + root + 1/4.
    return root + 1 if magnitude - root * root > root else root


def integer_power_result(base, exponent, dtype):
    if exponent == 0:
        return 1
    if base == 0 and exponent < 0:
        raise ModelError('XPY zero base with negative exponent')
    if base == -1:
        return -1 if exponent % 2 else 1
    if base in (0, 1):
        return base
    if exponent < 0:
        # The reciprocal magnitude is at most 1/2, which rounds to even zero.
        return 0
    if exponent >= INT_BITS[dtype]:
        # For |base| >= 2, even the smallest such power cannot fit.
        raise ModelError(f'{dtype} overflow in XPY')
    return base ** exponent


def integer_power_sources(memory, refs, scope):
    base_ref, exponent_ref = refs
    try:
        base = read_source(memory, base_ref, scope)
    except UnknownValueError:
        if memory.resolve(base_ref, scope)[2] not in INT_BITS:
            raise
        exponent = read_source(memory, exponent_ref, scope)
        if exponent == 0:
            return 0, exponent
        raise
    try:
        return base, read_source(memory, exponent_ref, scope)
    except UnknownValueError:
        if base == 1 and memory.resolve(exponent_ref, scope)[2] in INT_BITS:
            return base, 0
        raise


def validate(memory, op, scope):
    if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
        raise ModelError('Standalone math requires the v35 ControlLogix 5580 software profile')
    from .numeric_storage import floating_math_profile, math_source_type
    if op.name == 'ATAN2':
        _, _, dtype = memory.check_writable(op.args[-1], scope)
        if dtype not in ('REAL', 'LREAL'):
            raise ModelError('ATAN2 requires a REAL or LREAL destination')
    profile = floating_math_profile(memory,op,scope,radix=True) or floating_math_profile(memory,op,scope)
    if profile:
        return profile
    key, parts, dtype = memory.check_writable(op.args[-1], scope)
    if op.name in INTEGER_ROOT_POWER and dtype in INT_BITS:
        sources = op.args[:-1]
        types = tuple(math_source_type(memory, ref, scope) for ref in sources)
        if (dtype in WIDE_TYPES or WIDE_TYPES.intersection(types)) and all(t in INT_BITS for t in types):
            if isinstance(memory.at(key, parts), (list, dict)):
                raise ModelError('Integer SQR/XPY requires one scalar integer destination')
            for ref in sources:
                integer_operand(memory, ref, scope)
            return dtype
    if dtype not in DESTINATION_TYPES or isinstance(memory.at(key, parts), (list, dict)):
        raise ModelError('Standalone math requires a scalar SINT/INT/DINT/REAL destination')
    for ref in op.args[:-1]:
        try:
            value = literal(ref)
        except ValueError:
            key, parts, dtype = memory.resolve(ref, scope)
            if dtype not in SOURCE_TYPES or isinstance(memory.at(key, parts), (list, dict)):
                raise ModelError('Math source requires scalar SINT/INT/DINT/REAL')
        else:
            if type(value) is int:coerce(value, 'DINT')
            real(value)


def preflight(memory, op, scope):
    """Check declared operands without consuming saved dynamic indices."""
    previous = memory.structural
    memory.structural = True
    try:
        validate(memory, op, scope)
    finally:
        memory.structural = previous


def execute(memory, op, power, scope):
    if not power:
        return False
    profile=validate(memory,op,scope)
    if profile in INT_BITS:
        if op.name == 'SQR':
            result = rounded_integer_root(read_source(memory, op.args[0], scope))
        else:
            base, exponent = integer_power_sources(memory, op.args[:-1], scope)
            result = integer_power_result(base, exponent, profile)
        memory.write(op.args[-1], result, scope, math_result=True)
        return True
    from .numeric_storage import (lreal_math_source, real_math_source, write_exceptional_result,
                                  write_lreal_math_result, write_real_math_result)
    name = op.name
    allow_nonfinite = name in EXCEPTIONAL_UNARY or name == 'XPY'
    if profile in ('REAL', 'LREAL'):
        read = lreal_math_source if profile == 'LREAL' else real_math_source
        values = [read(memory, ref, scope, execute=True, radix=True, allow_nonfinite_tag=allow_nonfinite)
                  for ref in op.args[:-1]]
    elif name == 'XPY':
        values = [real(value) for value in integer_power_sources(memory, op.args[:-1], scope)]
    else:
        values = [real(memory.read(ref, scope)) for ref in op.args[:-1]]
    try:
        if name == 'XPY':
            base, exponent = values
            if base < 0 and math.isfinite(exponent) and not exponent.is_integer():
                raise ValueError('Negative power base with a fractional exponent')
            result = floating_result(name, base, exponent)
        elif (name in UNIT_INTERVAL_TRIG and abs(values[0]) > 1
                or name in CIRCULAR_TRIG and math.isinf(values[0])):
            result = math.nan
        else:
            result = floating_result(name, *values)
        if (allow_nonfinite and not math.isfinite(result)
                and (math.isnan(result) or any(math.isinf(value) for value in values))):
            write_exceptional_result(memory, op.args[-1], result, scope, instruction=name)
            return True
        if profile != 'LREAL':
            result = real(result)
    except (ValueError, OverflowError) as error:
        raise ModelError(op.name+' outside the finite '+('LREAL' if profile=='LREAL' else 'REAL')+' math profile') from error
    if profile == 'LREAL':
        write_lreal_math_result(memory, op.args[-1], result, scope)
    elif profile == 'REAL':
        write_real_math_result(memory, op.args[-1], result, scope)
    else:
        memory.write(op.args[-1], result, scope, math_result=True)
    return True


def description():
    return dict(profile='v35-5580-finite-math-narrow-results', language='RLL',
                instructions=sorted(INSTRUCTIONS), sources=sorted(SOURCE_TYPES), destination='SINT/INT/DINT/REAL',
                destinations=sorted(DESTINATION_TYPES),
                validation='Declared scalar types, shapes, index grammar, permissions and literal bounds; no live indices or saved tag values',
                selection='False/prescan skip operands; true checks actual indices and all required source values; full writes establish unknown results',
                array_recovery='A cleared Type 4 Code 20 during a whole-project ladder scan skips the math result write',
                integer_conversion='Round the float32 result to nearest integer, ties to even. Explicit REAL calculations can narrow a DINT-range result to SINT or INT.',
                arithmetic='Sources and results rounded to float32; host math functions, no native bit-parity claim',
                integer_root_power=dict(instructions=sorted(INTEGER_ROOT_POWER),
                    source_types=list(INT_BITS), destination_types=list(INT_BITS),
                    selection='Integer-only operands with at least one LINT or unsigned operand, including typed L/U/UL sources or the destination',
                    immediates='Bounded DINT numeric values and decimal L/U/UL constants',
                    square_root='Round the square root of the exact absolute value to the nearest integer',
                    power='Exact bounded integer powers; negative integral exponents round their reciprocal to the nearest even integer',
                    omitted_integer_powers='An integer exponent of zero or an integer base of one determines a result of one with an omitted operand. Applies to narrow and exact integer XPY.',
                    conversion='Range-check the final result; zero to a negative exponent and overflow roll back the advance',
                    native_runtime_parity=False),
                atan2=dict(sources=sorted(LREAL_SOURCE_TYPES), destinations=['REAL', 'LREAL'],
                           operands=['SourceY', 'SourceX'], units='radians',
                           precision='REAL unless an LREAL operand or destination selects binary64',
                           native_runtime_parity=False),
                real_destination=dict(instructions=sorted(BASE_INSTRUCTIONS),source_types=sorted({*INT_BITS,'REAL'}),
                    destination='Scalar REAL tag selects float32 sources and result, including constant-only calls',
                    integer_destinations=sorted(INT_BITS),
                    selection_by_source='A REAL tag or floating immediate selects float32 for all signed/unsigned integer results',
                    radix_sources=dict(bases=[2,8,16],types=['DINT','LINT','UDINT','ULINT'],selection='Existing REAL calculation selectors; decode declared word before float32 conversion',native_runtime_parity=False),
                    integer_conversion='Round the float32 result ties to even. SINT and INT keep the low bits of a DINT-range result and set S:V on narrowing.',
                    constants='Bounded DINT/finite REAL and decimal/radix L/U/UL integer constants and signed DINT radix words; declared range before float32 conversion',
                    calculation='Finite sources and results round to float32; selected standalone operations accept exceptional floating tag values',
                    boundaries='LREAL inputs select the binary64 path before final destination conversion',
                    native_runtime_parity=False),
                lreal=dict(instructions=sorted(INSTRUCTIONS),sources='Scalar numeric tags for unary forms; XPY uses its separate profile',destination='Scalar LREAL tag',
                    unary=dict(instructions=sorted(FUNCTIONS),source_types=sorted(LREAL_SOURCE_TYPES),
                        constants='DINT radix words, bounded DINT/finite REAL and decimal/radix L/U/UL integer or floating L/l constants; source range/precision checked before binary64 promotion',
                        selection='A scalar LREAL destination selects finite binary64 input and result; sources retain their declared numeric values and stored REAL precision',
                        native_runtime_parity=False),
                    power=dict(instruction='XPY',source_types=sorted({*INT_BITS,'REAL','LREAL'}),
                        operands='Scalar numeric sources and bounded integer constants with a LREAL result; no LREAL source is required',
                        constants='DINT radix words, bounded DINT/finite REAL and decimal/radix L/U/UL integer or floating L/l constants in either source position; declared precision before binary64 promotion',
                        promotion='Convert finite numeric sources to binary64; stored REAL precision and wide integer rounding are retained',
                        native_runtime_parity=False),
                    arithmetic='Binary64 math without a REAL intermediate; finite overflow stays checked and selected operations accept exceptional tag values',
                    selection_by_source='An LREAL tag or floating L/l constant selects binary64 with any scalar numeric destination',
                    destination_types=sorted({*INT_BITS, 'REAL', 'LREAL'}),
                    result_conversion='Convert the finite binary64 result once; integer destinations round ties to even and require range',
                    selection='Structural/lazy operands, complete unknown writes and existing aliases/member/AOI references',
                    excluded='Typed radix, unsuffixed integers outside DINT and radix patterns above signed DINT, other result/consumer/controller profiles and native precision/status/fault/lifecycle parity',
                    native_runtime_parity=False),
                square_root='Absolute value of source before square root, including CPT/ST functions',
                trig='Radians for SIN/COS/TAN inputs and inverse-trig outputs',
                inverse_trig=dict(instructions=sorted(INVERSE_TRIG),
                    domain='ASN and ACS write NaN for an operand outside -1..1 after source precision is applied; endpoints are included',
                    exceptional_sources='NaN propagates; ASN/ACS of either infinity produce NaN; ATN of either infinity produces the corresponding signed pi/2',
                    destination='REAL/LREAL store NaN; signed integers store zero; unsigned integers reject NaN',
                    native_runtime_parity=False),
                exceptional_unary=dict(instructions=sorted(EXCEPTIONAL_UNARY - INVERSE_TRIG),
                    source='An existing REAL/LREAL tag can contain NaN or signed infinity',
                    square_root='SQR takes the absolute value, so either infinity yields positive infinity',
                    angle_conversion='DEG and RAD preserve the sign of infinity',
                    circular_trig='SIN, COS and TAN produce NaN for either infinity',
                    nan='NaN propagates through all six instructions',
                    destination='Floating results preserve NaN or infinity; signed integers store zero or a signed limit; unsigned integers reject a nonfinite result',
                    boundaries='Finite-input overflow retains the existing checked path',
                    native_runtime_parity=False),
                exceptional_power=dict(instruction='XPY',
                    inputs='NaN and signed infinity can come from either REAL/LREAL source tag',
                    evaluation='Both operands are consumed. Host IEEE power rules apply, including NaN to zero power, unit base, and signed zeros from infinite bases',
                    destination='Floating results preserve NaN or infinity; signed integers store zero or a signed limit; unsigned integers reject a nonfinite result',
                    boundaries='Negative bases with a finite fractional exponent, finite-input overflow, and zero to a finite negative exponent retain the existing checked path',
                    native_runtime_parity=False),
                failures='Unknown values, unsupported domains and result overflows stop and roll back the advance',
                native_math_status=False, native_fault_classification=False,
                remaining=['Other wide/unsigned results and operand forms',
                           'FBD Blocks share these functions; native precision/status/NaN/infinity behavior remains unqualified'])
