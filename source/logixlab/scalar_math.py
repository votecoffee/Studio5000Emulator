"""Lazy scalar ladder arithmetic, bitwise rules and floating remainder."""
import math
import operator

from . import time_values
from .bit_transfer import operand, unsigned
from .integer_math import CONTROLLERS, WIDE_TYPES, bit_value, bitwise_immediate_widths, profile, typed_profile, typed_integer, radix_profile, pattern, integer_bounds, dint_radix, read_source, quotient, execute_zero_divisor
from .integer_math import (CARRY_INSTRUCTIONS, NARROW_RESULT_TYPES, SIGNED_UNARY_INSTRUCTIONS,
                           SIGNED_WRAP_TYPES, record_carry, signed_floating_exception)
from .model import INT_BITS, UNSIGNED_BITS, ModelError, UnknownValueError, coerce, literal
from .numeric_storage import (floating_math_profile, lreal_math_source, math_source_type, real_math_source,
                              typed_literal, write_exceptional_result, write_lreal_math_result,
                              write_real_math_result)
from .real_math import real

BITWISE = frozenset(('AND', 'OR', 'XOR', 'NOT'))
BITWISE_FLOATS = {'REAL': 'DINT', 'LREAL': 'LINT'}
ARITHMETIC = frozenset(('ADD', 'SUB', 'MUL', 'DIV', 'MOD', 'NEG', 'ABS'))
INSTRUCTIONS = BITWISE | ARITHMETIC
FLOAT_BINARY = {'ADD': operator.add, 'SUB': operator.sub, 'MUL': operator.mul,
                'DIV': operator.truediv}


def available(project):
    return project.version == '35' and project.processor.upper() in CONTROLLERS


def validate(engine, op, scope):
    if op.name not in INSTRUCTIONS or not available(engine.project):return False
    memory = engine.memory
    previous = memory.structural
    memory.structural = True
    try:
        if op.name in ARITHMETIC:
            if time_arithmetic(engine, op, scope):
                return True
            if floating_math_profile(memory,op,scope,radix=True):return True
            if narrowing_profile(engine,op,scope) is not None:return True
            if radix_profile(engine,op,scope,arithmetic=True):return True
            if floating_math_profile(memory, op, scope) or typed_profile(engine, op, scope, arithmetic=True):
                return True
        if op.name in BITWISE:
            bitwise_specification(engine, op, scope)
            return True
        for ref in op.args:
            value = memory.read(ref, scope)
            if isinstance(value, (list, dict, bool)):
                raise ModelError('Scalar math requires numeric scalar operands')
        memory.check_writable(op.args[-1], scope)
        arithmetic_profile(engine, op, scope)
    finally:
        memory.structural = previous
    return True


def time_arithmetic(engine, op, scope, *, execute=False):
    """Select a typed ADD/SUB result before the general numeric profiles."""
    if op.name not in ('ADD', 'SUB'):
        return False
    memory = engine.memory
    key, parts, dtype = memory.check_writable(op.args[2], scope)
    if dtype not in time_values.TYPES and dtype != 'LINT':
        return False
    sources = op.args[:2]
    result_type = dtype
    if dtype == 'LINT':
        # Only a declared time/date operand selects timestamp arithmetic for a LINT result.
        if not any(time_values.literal(ref) is not None
                   or math_source_type(memory, ref, scope, radix=True) in time_values.TYPES
                   for ref in sources):
            return False
        result_type = 'LDT'
    if isinstance(memory.at(key, parts), (list, dict)):
        raise ModelError('Time/date arithmetic requires one scalar destination')

    types = [time_values.operand_type(memory, ref, scope, include_lint=True) for ref in sources]
    if None in types:
        raise ModelError('Time/date arithmetic requires time/date source operands or scalar LINT timestamp tags')
    timestamps = sum(source in time_values.DATE_TYPES or source == 'LINT' for source in types)
    if op.name == 'ADD' and timestamps == 2:
        raise ModelError('Time/date ADD cannot sum two timestamps')
    if (result_type in time_values.DATE_TYPES) != (timestamps == 1):
        expected = 'timestamp' if timestamps == 1 else 'duration'
        raise ModelError(f'Time/date {op.name} requires a {expected} destination')

    if execute:
        result = time_values.binary_arithmetic_result(
            memory, scope, sources, types, result_type,
            lambda index: time_values.read_nanoseconds(memory, sources[index], scope, types[index]),
            subtract=op.name == 'SUB')
        if result is not None:
            ticks = time_values.exact_ticks(result, result_type, f'{op.name} to {dtype}')
            result = coerce(ticks, result_type)
        memory.store(key, parts, result)
    return True


def execute_floating_divide_by_zero(engine, op, scope, dividend, divisor, precision):
    dtype = engine.memory.resolve(op.args[-1], scope)[2]
    if dividend == 0 or math.isnan(dividend):
        result = math.nan
    else:
        sign = math.copysign(1.0, dividend) * math.copysign(1.0, divisor)
        result = math.copysign(math.inf, sign)
    if dtype in INT_BITS and dtype not in UNSIGNED_BITS:
        result = signed_floating_exception(result, dtype)
    elif dtype not in ('REAL', 'LREAL'):
        raise ModelError(f'DIV {precision} divide by zero')
    return execute_zero_divisor(engine, op, scope, result)


def floating_remainder(dividend, divisor):
    """Evaluate the floating remainder for a nonzero divisor."""
    if not math.isfinite(dividend) or math.isnan(divisor):
        return math.nan
    if math.isinf(divisor):
        return dividend
    return math.fmod(dividend, divisor)


def execute_floating(engine, op, scope, precision):
    """Use the selected precision and limit exceptional propagation to ladder arithmetic."""
    memory = engine.memory
    read_source = lreal_math_source if precision == 'LREAL' else real_math_source
    name = op.name
    values = [read_source(memory, ref, scope, execute=True, radix=True, allow_nonfinite_tag=True)
              for ref in op.args[:-1]]
    a = values[0]
    if name in ('NEG', 'ABS'):
        result = -a if name == 'NEG' else abs(a)
    else:
        b = values[1]
        if b == 0:
            if name == 'MOD':
                return execute_zero_divisor(engine, op, scope, 0)
            if name == 'DIV':
                return execute_floating_divide_by_zero(engine, op, scope, a, b, precision)
        result = floating_remainder(a, b) if name == 'MOD' else FLOAT_BINARY[name](a, b)
    if not math.isfinite(result) and any(not math.isfinite(value) for value in values):
        write_exceptional_result(memory, op.args[-1], result, scope, instruction=name)
    elif precision == 'LREAL':
        write_lreal_math_result(memory, op.args[-1], result, scope)
    else:
        write_real_math_result(memory, op.args[-1], real(result), scope)
    return True


def arithmetic_profile(engine, op, scope):
    """Mixed tag arithmetic with lossless source ranges and bounded constants.

    Keep legacy homogeneous/immediate and narrow paths separate. In particular,
    a positive saved signed value does not authorize an unsigned mixed form.
    """
    if op.name not in ARITHMETIC or not available(engine.project):
        return profile(engine, op, scope)
    floating = floating_math_profile(engine.memory,op,scope,radix=True)
    if floating:return floating
    radix = radix_profile(engine,op,scope,arithmetic=True)
    if radix:return radix
    floating = floating_math_profile(engine.memory, op, scope)
    if floating:
        return floating
    typed=typed_profile(engine,op,scope,arithmetic=True)
    if typed:return typed
    types, constants = [], []
    for ref in op.args:
        try:value = literal(ref)
        except ValueError:types.append(engine.memory.resolve(ref, scope)[2])
        else:types.append(None);constants.append(value)
    declared = set(types) - {None}
    if not declared & WIDE_TYPES or len(declared) == 1:
        return profile(engine, op, scope)
    if any(dtype not in INT_BITS for dtype in declared):
        raise ModelError('Mixed widening arithmetic requires integer scalar tags')
    def bounds(dtype):
        bits = INT_BITS[dtype]
        return (0, (1 << bits) - 1) if dtype in UNSIGNED_BITS else (-(1 << (bits - 1)), (1 << (bits - 1)) - 1)
    low, high = bounds(types[-1])
    if any(bounds(dtype)[0] < low or bounds(dtype)[1] > high for dtype in types[:-1] if dtype is not None):
        raise ModelError('Mixed arithmetic destination must cover every source type range')
    for value in constants:
        if type(value) is not int or not -(1 << 31) <= value < 1 << 31:
            raise ModelError('Widening arithmetic constants require signed DINT literals')
        coerce(value, types[-1])
    return types[-1]


def bitwise_specification(engine, op, scope):
    """Select declared bit widths and the bounded floating conversion path."""
    memory = engine.memory
    widths, types, immediates = [], [], []
    source_addresses = []
    typed_immediate = False
    for index, ref in enumerate(op.args):
        destination = index == len(op.args) - 1
        if not destination:
            typed = typed_literal(ref) if '#' not in ref else typed_integer(ref,radix=True)
            if typed is not None:
                dtype, _ = typed
                widths.append(INT_BITS[BITWISE_FLOATS.get(dtype, dtype)])
                types.append(dtype)
                typed_immediate = True
                continue
            try:
                literal_value = literal(ref)
            except ValueError:
                pass
            else:
                if type(literal_value) is float:
                    real(literal_value)
                    widths.append(32)
                    types.append('REAL')
                else:
                    widths.append(operand(memory, ref, scope))
                    types.append(None)
                    immediates.append(literal_value)
                continue
        key, parts, dtype = (memory.check_writable if destination else memory.resolve)(ref, scope)
        integer_type = BITWISE_FLOATS.get(dtype, dtype)
        if integer_type not in INT_BITS or isinstance(memory.at(key, parts), (list, dict)):
            raise ModelError('Bitwise operands require scalar integers, REAL or LREAL')
        widths.append(INT_BITS[integer_type])
        types.append(dtype)
        if not destination and op.name == 'XOR':
            source_addresses.append((key, parts))
    dtype = types[-1]
    if dtype in BITWISE_FLOATS and any(source in UNSIGNED_BITS for source in types[:-1]):
        raise ModelError('Floating bitwise destinations require signed or floating inputs')
    if not typed_immediate and immediates:
        widths = bitwise_immediate_widths(widths, types, immediates)
    return widths[:-1], types[:-1], dtype, source_addresses


def execute_bitwise(engine, op, scope):
    """Combine declared integer patterns, converting floating operands numerically."""
    memory = engine.memory
    widths, source_types, dtype, source_addresses = bitwise_specification(engine, op, scope)
    if (len(source_addresses) == 2 and source_addresses[0] == source_addresses[1]
            and source_types[0] in INT_BITS and dtype in INT_BITS):
        memory.write(op.args[-1], 0, scope, math_result=True)
        return True
    missing = None
    values = []
    for ref, width, kind in zip(op.args[:-1], widths, source_types, strict=True):
        if kind in BITWISE_FLOATS:
            number = real(memory.read(ref, scope)) if kind == 'REAL' else lreal_math_source(memory, ref, scope, execute=True)
            rounded = coerce(number, BITWISE_FLOATS[kind])
            values.append(rounded & ((1 << width) - 1))
        else:
            try:
                values.append(pattern(memory, ref, scope, width, radix=True))
            except UnknownValueError as error:
                if (op.name not in ('AND', 'OR') or dtype not in INT_BITS
                        or any(source in BITWISE_FLOATS for source in source_types)):
                    raise
                if missing is not None:
                    raise missing[1] from None
                missing = (width, error)
                values.append(0)
    if missing is not None:
        width, error = missing
        # Only stored bits inside the omitted operand's declared width can vary.
        variable = (1 << min(width, INT_BITS[dtype])) - 1
        known = values[0] | values[1]
        sensitive = known if op.name == 'AND' else ~known
        if sensitive & variable:
            raise error
    value = ~values[0] if op.name == 'NOT' else {
        'AND': operator.and_, 'OR': operator.or_, 'XOR': operator.xor}[op.name](*values)
    result_type = dtype
    if dtype in BITWISE_FLOATS:
        result_type = 'LINT' if dtype == 'LREAL' or 64 in widths else 'DINT'
    memory.write(op.args[-1], bit_value(value, result_type), scope, math_result=True)
    return True


def real_remainder(dividend, divisor):
    """Finite float32 inputs/result; fmod retains the dividend's sign.

    Avoid forming the quotient: valid tiny divisors can overflow that
    intermediate, and subtraction can lose a representable small remainder.
    Native precision, math flags and zero-divisor minor faults are unqualified.
    """
    a, b = real(dividend), real(divisor)
    if b == 0:
        raise ModelError('MOD divide by zero after REAL conversion')
    try:
        return real(math.fmod(a, b))
    except (ValueError, OverflowError) as error:
        raise ModelError('MOD outside the finite REAL remainder profile') from error


def description(project):
    return dict(available=available(project), profile='v35-5580-lazy-scalar-math',
                language='RLL', instructions=sorted(INSTRUCTIONS),
                validation='Declared scalar types, references, permissions and existing wide-profile rules; no saved values/live indices',
                selection='False/prescan skip operands; true instructions require all values that can affect the result; full writes establish unknown destinations',
                arithmetic='Exact integer quotient/remainder, qualified narrow signed result wrapping, and checked writes for other results',
                omitted_integer_arithmetic='Integer SUB writes zero for the same omitted cell. Integer MUL writes zero with a known zero factor. Integer DIV writes zero when the divisor magnitude exceeds the omitted dividend range. Integer MOD writes zero with a divisor of 1 or -1. Checked input narrowing still requires values.',
                signed_add_sub_overflow=dict(instructions=sorted(CARRY_INSTRUCTIONS),
                    destinations=sorted(SIGNED_WRAP_TYPES),
                    result='Signed destination-width wrap with continued rung execution',
                    status='S:V reports overflow, S:N/S:Z test the stored result, and S:C reports carry or borrow independently',
                    excluded='Checked wide-to-narrow conversion forms, LINT/unsigned destinations, and other languages',
                    native_runtime_parity=False),
                narrow_multiply_overflow=dict(instructions=['MUL'],
                    destinations=sorted(NARROW_RESULT_TYPES),
                    result='A DINT-range product stores its low destination bits and sets S:V if narrowed',
                    native_runtime_parity=False),
                narrow_real_arithmetic=dict(instructions=sorted(ARITHMETIC),
                    destinations=sorted(NARROW_RESULT_TYPES),
                    result='Binary32 result rounds ties to even, then narrows low bits and sets S:V if its rounded value fits DINT but exceeds the destination',
                    native_runtime_parity=False),
                narrow_div_mod_overflow=dict(instructions=['DIV', 'MOD'],
                    destinations=sorted(NARROW_RESULT_TYPES),
                    result='DINT-range quotients and remainders store their low destination bits and set S:V if narrowed',
                    zero_divisor='DIV narrows the dividend when it fits DINT. MOD stores zero. Both set S:V.',
                    native_runtime_parity=False),
                signed_unary_overflow=dict(instructions=sorted(SIGNED_UNARY_INSTRUCTIONS),
                    destinations=sorted(SIGNED_WRAP_TYPES),
                    result='The minimum representable signed value is stored unchanged, and the rung continues with S:V set',
                    native_runtime_parity=False),
                signed_dint_radix=dict(bases=[2,8,16],bits=32,
                    interpretation='Unsuffixed full words with bit31 set are signed DINT constants; shorter words zero-fill',
                    selection='Integer-only scalar profile when a negative DINT word or typed radix selects it; existing complete tag-range and constant-fit checks',
                    scope='Ladder arithmetic and direct ordering/LIM only; default parsing, expressions, masks, BCD and call parameters remain separate',
                    native_runtime_parity=False),
                time_date_arithmetic=dict(instructions=['ADD', 'SUB'], types=sorted(time_values.TYPES),
                    operands='Scalar time/date tags or typed literals, with a duration or timestamp result',
                    result='Two durations yield a duration. Mixed operands yield a timestamp. Timestamp subtraction yields a signed duration.',
                    precision='Calculate exact integer nanoseconds before checking destination precision and range',
                    omitted_subtraction='Subtracting two references to the same omitted time/date tag gives zero.',
                    native_runtime_parity=False),
                checked_integer_conversion=dict(instructions=sorted(ARITHMETIC),types=list(INT_BITS),
                    selection='Declared non-covering source/result ranges involving a wide integer tag or typed integer constant; legacy narrow/covering profiles remain separate',
                    inputs='Every required tag value must fit its declared type and destination range; known constants are checked statically',
                    calculation='Exact integer operations after lossless input conversion; checked result, quotient toward zero, signed remainder',
                    execution='Structural type/reference/permission checks; false/prescan skip values/indices; true full writes establish unknowns; failures roll back the advance',
                    excluded='Lossy input conversion, wrapping/saturation, floating/time/BOOL/aggregate operands, other instructions/languages and native status/fault parity',
                    native_runtime_parity=False),
                widening_arithmetic=dict(instructions=sorted(ARITHMETIC), types=list(INT_BITS),
                    operands='Mixed integer tags with optional signed-DINT constants; destination covers every complete source tag type range',
                    constants='Known integer literals in signed DINT range, representable in destination; larger/typed/REAL constants remain excluded',
                    conversion='Signed values retain their sign; unsigned values retain their nonnegative value; all arithmetic stays integer-exact',
                    selection='Declared-type checks even false; false/prescan skip live values and indices; true full writes establish unknowns',
                    excluded='Narrowing, mixed signed to unsigned, REAL/LREAL and larger/typed or unrepresentable constants; native overflow/status/fault parity',
                    native_runtime_parity=False),
                typed_integer_arithmetic=dict(instructions=sorted(ARITHMETIC),constant_types=['LINT','UDINT','ULINT'],radix_bases=[2,8,16],
                    constants='Decimal L/U/UL values and declared-width typed radix patterns; existing bounded DINT constants must fit the result type',
                    selection='An integer result covers every complete declared source type range; no saved value justifies narrowing or signed-to-unsigned conversion',
                    calculation='Exact integer operations; DIV truncates toward zero, MOD has the dividend sign; result overflow faults atomically',
                    scope='RLL v35 5580; typed radix selects integer-only sources/results; decimal floating priority, bitwise/MEQ and other consumers retain separate profiles; native parity remains unverified',
                    native_runtime_parity=False),
                lreal_arithmetic=dict(instructions=sorted(ARITHMETIC),types=['LREAL'],
                    operands='Scalar numeric tags, DINT radix words, bounded DINT/finite REAL and decimal/radix typed L/U/UL integer or floating L/l constants; no LREAL source is required when the destination is LREAL',
                    selection_by_destination='The scalar LREAL result selects binary64 inputs and calculation, including constant-only calls and NEG/ABS',
                    selection_by_source='An LREAL tag or floating L/l constant also selects binary64, including with REAL or integer results',
                    destination_types=sorted({*INT_BITS, 'REAL', 'LREAL'}),
                    result_conversion='Convert the finite binary64 result to the declared destination once; integer destinations round ties to even and require range',
                    constants='Bounded DINT, finite REAL, decimal/radix L/U/UL integers and finite floating L/l LREAL; radix words decode at declared width before binary64 promotion',
                    radix_sources=dict(bases=[2,8,16],types=['DINT','LINT','UDINT','ULINT'],selection='Explicit binary64 math only; default conversion helpers and other consumers remain separate',native_runtime_parity=False),
                    source_types=sorted({*INT_BITS,'REAL','LREAL'}),
                    promotion='Convert every required source to binary64 before calculation; signed/unsigned values retain their numeric sign, REAL retains its stored precision',
                    calculation='Host binary64. Finite nonzero-divisor MOD uses fmod with dividend sign. DIV by zero produces a documented exceptional result in floating and signed integer destinations.',
                    modulo_zero='Writes zero and continues the rung. Sets S:MINOR when ReportMinorOverflow is explicitly true.',
                    selection='Structural/lazy operands, complete unknown writes and existing alias/member/AOI references',
                    native_runtime_parity=False),
                real_arithmetic=dict(instructions=sorted(ARITHMETIC),source_types=sorted({*INT_BITS,'REAL'}),
                    destination='Scalar REAL tag; no REAL source is required; constant-only calls execute',
                    integer_destinations=sorted(INT_BITS),
                    selection_by_source='A REAL tag or floating immediate selects float32 for all signed/unsigned integer results',
                    radix_sources=dict(bases=[2,8,16],types=['DINT','LINT','UDINT','ULINT'],selection='Existing REAL calculation selectors; decode declared word before float32 conversion',native_runtime_parity=False),
                    integer_conversion='Convert the float32 result to the declared integer by nearest-even rounding with range checks',
                    constants='Bounded DINT/finite REAL and decimal/radix L/U/UL integer constants and signed DINT radix words; declared integer range checked before float32 conversion',
                    calculation='Convert every required finite source to float32 before calculation; round the finite result to float32; stored inputs remain unchanged',
                    boundaries='LREAL inputs select binary64 before final destination conversion',
                    native_runtime_parity=False),
                real_remainder=dict(sources=['SINT','INT','DINT','REAL'], destinations=['SINT','INT','DINT','REAL'],
                                    selection='A REAL source or floating immediate selects float32 inputs, host fmod and float32 result',
                                    conversion='Integer results round nearest, ties to even; out-of-range results roll back',
                                    zero='Zero after float32 conversion writes zero and continues the rung. Sets S:MINOR when ReportMinorOverflow is explicitly true.',
                                    native_precision=False),
                exceptional_remainder=dict(instruction='MOD',
                    operands='Both operands are required. REAL/LREAL tags may supply NaN or infinity.',
                    result='Zero divisor yields zero. Otherwise NaN operands or an infinite dividend yield NaN; an infinite divisor returns a finite dividend unchanged.',
                    conversion='Floating destinations retain NaN, signed integers store zero, and unsigned integers reject NaN.',
                    native_runtime_parity=False),
                bitwise=dict(types=list(INT_BITS), instructions=sorted(BITWISE),
                             promotion='Zero-extend declared source patterns; NOT inverts after promotion; keep destination low bits',
                             omitted_source='Integer AND/OR can write a determined result after all address checks when the known operand fixes every stored bit that could vary',
                             same_source_xor='Integer XOR of the same resolved scalar stores zero after checking the source and destination addresses',
                             immediates='Unsuffixed DINT/32-bit radix patterns retain their compatibility rules; typed decimal and radix L/U/UL sources use declared widths',
                             destination='Keep destination low bits and reinterpret signed/unsigned; full writes establish unknowns without floating-point conversion',
                             wide='All eight integer tag types may mix with bounded DINT/32-bit radix or declared-width typed L/U/UL immediates', native_precision=False),
                mixed_integer_immediates=dict(instructions=sorted(BITWISE), width=32,
                    sources='Signed DINT decimal and existing 32-bit binary, octal and hexadecimal patterns with any integer tag type',
                    compatibility='Previously accepted homogeneous LINT calls retain signed DINT immediate promotion',
                    native_runtime_parity=False),
                real_bitwise=dict(instructions=sorted(BITWISE), types=['SINT','INT','DINT','REAL'],
                                  conversion='REAL sources are finite binary32, rounded to signed DINT with ties to even.',
                                  destination='Signed DINT or LINT result converted to REAL at the selected width.',
                                  native_runtime_parity=False),
                lreal_bitwise=dict(instructions=sorted(BITWISE), types=['SINT','INT','DINT','LINT','REAL','LREAL'],
                                   conversion='LREAL sources are finite binary64, rounded to signed LINT with ties to even. REAL sources retain their DINT conversion and zero extension.',
                                   destination='LREAL in the instruction selects a signed LINT bitwise result for floating destinations.',
                                   native_runtime_parity=False),
                mixed_floating_bitwise=dict(instructions=sorted(BITWISE), integer_types=list(INT_BITS),
                    inputs='REAL, LREAL and integer tags or supported immediates combine as declared-width integer bit patterns.',
                    destination='All integer types keep their low bits. Floating destinations accept signed and floating sources only.',
                    native_runtime_parity=False),
                typed_integer_bitwise=dict(instructions=sorted(BITWISE),constant_types=['LINT','UDINT','ULINT'],radix_bases=[2,8,16],
                    operands='Decimal or attached radix L/U/UL sources; integer and floating sources, and bounded DINT/32-bit radix patterns may mix',
                    conversion='Preserve each declared-width bit pattern, zero-extend before combining; NOT inverts after promotion and result keeps destination low bits',
                    range='Typed source bounds checked structurally; integer destinations may truncate or reinterpret complete bit patterns',
                    scope='RLL v35 5580 only; unsigned inputs to floating destinations, BOOL, MVM/BTD/other consumers and native status/fault/lifecycle parity remain separate',
                    native_runtime_parity=False),
                bindings='Aliases, selected elements/members and existing AOI InOut/local bindings',
                integer_modulo_zero=dict(result='A true integer MOD writes zero and continues the rung',
                    status='Sets S:MINOR when ReportMinorOverflow is explicitly true',
                    scope='RLL v35 5580 only', native_runtime_parity=False),
                integer_divide_zero=dict(result='A true integer DIV writes the dividend and continues the rung',
                    status='Sets S:MINOR when ReportMinorOverflow is explicitly true',
                    scope='RLL v35 5580 only', native_runtime_parity=False),
                floating_divide_zero=dict(result='NaN for zero divided by zero. Signed infinity for a nonzero dividend.',
                    destination='REAL or LREAL retain the exceptional value. SINT, INT, DINT and LINT store zero for NaN, the signed maximum for positive infinity and the signed minimum for negative infinity.',
                    status='Sets S:MINOR when ReportMinorOverflow is explicitly true',
                    scope='RLL v35 5580 only. Rung continues after a successful write.', native_runtime_parity=False),
                exceptional_arithmetic=dict(instructions=sorted(ARITHMETIC),
                    operands='REAL/LREAL tags containing NaN or infinity; existing finite operands still use the selected precision',
                    result='IEEE floating-point arithmetic; floating destinations retain exceptional results, signed integers store zero or a signed limit, unsigned integers reject them',
                    minor_status='Infinity converted to a signed integer sets modeled S:MINOR with explicit ReportMinorOverflow; existing divide-by-zero reporting applies',
                    boundaries='Finite-source overflow and expression consumers retain their existing checks',
                    native_runtime_parity=False),
                failures='Reached unknowns, invalid indices, floating DIV by zero into an unsigned integer, excluded ranges and later faults roll back the advance',
                native_runtime_parity=False, native_math_status=False,
                remaining=['Other arithmetic destination conversions/mixed signed-to-unsigned forms, larger/typed arithmetic constants, unsigned bitwise sources for floating destinations, and other wide/unsigned/LREAL remainder mixtures',
                           'Native overflow/status/fault/lifecycle/packed layout and broader controller qualification'])


def narrowing_profile(engine, op, scope):
    """Select by declared types; defer tag conversion ranges until a true call."""
    if op.name not in ARITHMETIC or not available(engine.project):return None
    memory=engine.memory;key,parts,dest=memory.check_writable(op.args[-1],scope)
    if dest not in INT_BITS:return None
    if isinstance(memory.at(key,parts),(list,dict,bool)):
        raise ModelError('Checked integer math requires a writable scalar integer destination')
    sources=[];declared=[]
    for ref in op.args[:-1]:
        typed=typed_integer(ref,radix=True)
        if typed is not None:
            dtype,value=typed;coerce(value,dtype)
        elif (word:=dint_radix(ref)) is not None:
            dtype,value=None,word
        else:
            try:value=literal(ref)
            except ValueError:
                sk,sp,dtype=memory.resolve(ref,scope)
                if dtype not in INT_BITS:return None
                if isinstance(memory.at(sk,sp),(list,dict,bool)):
                    raise ModelError('Checked integer math requires scalar integer sources')
                value=None
            else:
                if type(value) is not int:return None
                value=coerce(value,'DINT');dtype=None
        sources.append((ref,dtype,value));declared.append(dtype)
    # Preserve legacy narrow and complete-range profiles separately. Untyped
    # constants have a known bounded value and do not invent a source tag range.
    if not WIDE_TYPES.intersection({dest,*declared}):return None
    low,high=integer_bounds(dest)
    if not any(dtype is not None and (integer_bounds(dtype)[0]<low or integer_bounds(dtype)[1]>high) for dtype in declared):return None
    for _,_,value in sources:
        if value is not None:coerce(value,dest)
    return dict(destination=dest,sources=sources)


def execute_narrowing(engine, op, scope, specification):
    dtype=specification['destination'];values=[]
    for ref,declared,constant in specification['sources']:
        value=read_source(engine.memory,ref,scope,radix=True,signed_dint=True) if constant is None else constant
        if declared is not None:value=coerce(value,declared)
        values.append(coerce(value,dtype))
    left=values[0]
    if op.name=='NEG':result=-left
    elif op.name=='ABS':result=abs(left)
    else:
        right=values[1]
        if right == 0 and op.name in ('DIV', 'MOD'):
            return execute_zero_divisor(engine, op, scope, left if op.name == 'DIV' else 0)
        if op.name=='ADD':result=left+right
        elif op.name=='SUB':result=left-right
        elif op.name=='MUL':result=left*right
        elif op.name=='DIV':result=quotient(left,right)
        else:result=left-quotient(left,right)*right
    engine.memory.write(op.args[-1], coerce(result, dtype), scope, math_result=True)
    record_carry(engine.memory, op.name, values, dtype)
    return True
