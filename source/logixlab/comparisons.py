"""Lazy numeric ladder comparisons for the bounded v35 5580 profile."""
import math
import operator

from . import integer_math, time_values
from .bit_transfer import operand
from .bitwise import masked_match
from .model import INT_BITS, UNSIGNED_BITS, ModelError, UnknownValueError, coerce, literal
from .real_math import real
from .numeric_storage import convert, lreal_math_source, real_math_source, typed_literal
from .relations import INSTRUCTION_RELATIONS as RELATIONS, within_limits

FLOAT_PREDICATES = {'ISNAN': math.isnan, 'ISINF': math.isinf}
INSTRUCTIONS = frozenset((*RELATIONS, *FLOAT_PREDICATES, 'LIM', 'MEQ'))
INTEGER_RANK = {dtype: rank for rank, dtype in enumerate(('SINT','USINT','INT','UINT','DINT','UDINT','LINT','ULINT'))}


def available(project):
    return project.version == '35' and project.processor.upper() in integer_math.CONTROLLERS


def nonfinite_float(value):
    return isinstance(value, float) and not math.isfinite(value)


def validate_float_predicate(memory, name, ref, scope):
    if not available(memory.project):
        raise ModelError(f'{name} requires the v35 ControlLogix 5580 ladder profile')
    key, parts, dtype = memory.resolve(ref, scope)
    if dtype not in ('REAL', 'LREAL') or isinstance(memory.at(key, parts, mutable=False), (list, dict)):
        raise ModelError(f'{name} requires one scalar REAL or LREAL tag')


def validate_float_predicate_call(memory, node, scope):
    operand, = node[2:]
    if operand[0] != 'ref':
        raise ModelError(f'{node[1]} requires one scalar REAL or LREAL tag')
    validate_float_predicate(memory, node[1], operand[1], scope)


def validate(engine, op, scope):
    """Validate types and references without requiring saved comparison values."""
    if op.name not in INSTRUCTIONS:
        return False
    if not available(engine.project):
        if op.name in FLOAT_PREDICATES:
            raise ModelError(f'{op.name} requires the v35 ControlLogix 5580 ladder profile')
        return False
    memory = engine.memory
    previous = memory.structural
    memory.structural = True
    try:
        if op.name in FLOAT_PREDICATES:
            validate_float_predicate(memory, op.name, op.args[0], scope)
        elif op.name == 'MEQ':
            masked_specification(memory, op.args, scope)
        else:
            if lreal_specification(memory,op.args,scope) or real_specification(memory,op.args,scope):return True
            if integer_math.radix_profile(engine,op,scope):return True
            if time_specification(memory, op, scope):return True
            if integer_math.typed_profile(engine,op,scope):return True
            for arg in op.args:
                value = memory.read(arg, scope)
                if isinstance(value, (list, dict, bool)):
                    raise ModelError('Numeric comparison requires scalar numeric operands')
            ordering_profile(engine, op, scope)
    finally:
        memory.structural = previous
    return True


def time_specification(memory, op, scope):
    if op.name not in RELATIONS:
        return None
    left, right = (time_values.operand_type(memory, ref, scope) for ref in op.args)
    if left is None and right is None:
        return None
    if time_values.same_family(left, right):
        return left, right
    if left in time_values.DATE_TYPES and right is None:
        if time_values.operand_type(memory, op.args[1], scope, include_lint=True) == 'LINT':
            return left, 'LINT'
    if right in time_values.DATE_TYPES and left is None:
        if time_values.operand_type(memory, op.args[0], scope, include_lint=True) == 'LINT':
            return 'LINT', right
    raise ModelError('Time/date comparisons require one time family or a timestamp with a scalar LINT tag')


def lreal_specification(memory, args, scope):
    """Select by a declared LREAL tag or floating L/l literal, never saved values."""
    selected=False
    for ref in args:
        if time_values.literal(ref) is not None:continue
        typed=typed_literal(ref)
        if typed is not None:
            selected=selected or typed[0]=='LREAL'
            continue
        try:literal(ref)
        except ValueError:selected=selected or memory.resolve(ref,scope)[2]=='LREAL'
    if not selected:return None
    for ref in args:lreal_math_source(memory,ref,scope,radix=True)
    return 'LREAL'


def real_specification(memory, args, scope):
    """Select by a REAL tag or floating immediate after the LREAL priority check."""
    selected=False
    for ref in args:
        if time_values.literal(ref) is not None or typed_literal(ref) is not None:continue
        try:value=literal(ref)
        except ValueError:selected=selected or memory.resolve(ref,scope)[2]=='REAL'
        else:selected=selected or type(value) is float
    if not selected:return None
    for ref in args:real_math_source(memory,ref,scope,radix=True)
    return 'REAL'


def ordering_profile(engine, op, scope):
    """Preserve integer ranges, or promote a tagged LREAL comparison to binary64.

    Integer-only forms do not invent a larger type or use saved values to justify signed/unsigned
    conversion. Mixed LIM constants are bounded; homogeneous/narrow forms retain
    their existing profiles.
    """
    if not available(engine.project):return integer_math.profile(engine, op, scope)
    if lreal_specification(engine.memory,op.args,scope):return 'LREAL'
    if real_specification(engine.memory,op.args,scope):return 'REAL'
    radix=integer_math.radix_profile(engine,op,scope)
    if radix:return radix
    typed=integer_math.typed_profile(engine,op,scope)
    if typed:return typed
    types, constants = [], []
    for ref in op.args:
        try:value = literal(ref)
        except ValueError:types.append(engine.memory.resolve(ref, scope)[2])
        else:constants.append(value)
    if not set(types) & integer_math.WIDE_TYPES or len(set(types)) == 1:
        return integer_math.profile(engine, op, scope)
    common = ordering_type(types)
    low, high = integer_bounds(common)
    for value in constants:
        if type(value) is not int or not -(1 << 31) <= value < 1 << 31:
            raise ModelError('Mixed ordering constants require signed DINT literals')
        if not low <= value <= high:
            raise ModelError('Mixed ordering constant must fit the highest-ranked tag type')
    return common


def integer_bounds(dtype):
    bits = INT_BITS[dtype]
    return (0, (1 << bits) - 1) if dtype in UNSIGNED_BITS else (-(1 << (bits - 1)), (1 << (bits - 1)) - 1)


def ordering_type(types):
    """Choose an actual tag type that preserves every complete source range."""
    if any(dtype not in INT_BITS for dtype in types):
        raise ModelError('Mixed ordering comparisons require integer scalar tags')
    common = max(types, key=INTEGER_RANK.__getitem__)
    low, high = integer_bounds(common)
    if any(integer_bounds(dtype)[0] < low or integer_bounds(dtype)[1] > high for dtype in types):
        raise ModelError('Highest-ranked comparison type must cover every operand type range')
    return common


def masked_specification(memory, args, scope):
    """Resolve operands and their effective widths before reading any values."""
    typed = [integer_math.typed_integer(ref, radix=True) for ref in args]
    radix = any(item is not None for item in typed)
    widths, types, immediates = [], [], []
    addresses = []
    for ref, immediate in zip(args, typed, strict=True):
        if immediate is not None:
            widths.append(INT_BITS[immediate[0]])
            types.append(immediate[0])
            addresses.append(None)
            continue
        try:
            value = literal(ref)
        except ValueError:
            key, parts, dtype = memory.resolve(ref, scope)
            if dtype not in INT_BITS or isinstance(memory.at(key, parts), (list, dict)):
                raise ModelError('MEQ tag operands require scalar signed/unsigned integers')
            widths.append(INT_BITS[dtype])
            types.append(dtype)
            addresses.append((key, parts))
        else:
            widths.append(operand(memory, ref, scope))
            types.append(None)
            immediates.append(value)
            addresses.append(None)
    if not radix and immediates:
        widths = integer_math.bitwise_immediate_widths(widths, types, immediates)
    return widths, radix, addresses


def masked_equal(memory, args, scope):
    widths, radix, addresses = masked_specification(memory, args, scope)
    if addresses[0] is not None and addresses[0] == addresses[2]:
        return True
    mask = integer_math.pattern(memory, args[1], scope, widths[1], radix=radix)
    source, compare = (
        integer_math.pattern(memory, args[index], scope, widths[index], radix=radix)
        if mask & ((1 << widths[index]) - 1) else 0
        for index in (0, 2)
    )
    return masked_match(source, mask, compare)


def scalar_relation(memory, op, scope, *, radix=False, temporal=None):
    def read(index):
        ref = op.args[index]
        if temporal:
            return time_values.read_nanoseconds(memory, ref, scope, temporal[index])
        return integer_math.read_source(memory, ref, scope, radix=radix, signed_dint=radix)

    return exact_relation(memory, op.args, scope, RELATIONS[op.name], read, temporal=bool(temporal))


def bool_condition_relation(memory, scope, types, compare, operands, read):
    """Compare direct BOOL references with a shared omitted value."""
    if compare not in (operator.eq, operator.ne) or any(
            node[0] != 'ref' or types[node[1]] != 'bool' for node in operands):
        return None
    left, right = operands
    try:
        return compare(read(left), read(right))
    except UnknownValueError:
        left_address = memory.resolve(left[1], scope)
        right_address = memory.resolve(right[1], scope)
        if left_address[0] is None or left_address != right_address:
            raise
        return compare(False, False)


def integer_condition_relation(memory, scope, types, compare, operands, read):
    result = bool_condition_relation(memory, scope, types, compare, operands, read)
    if result is not None:
        return result
    refs = [node[1] if node[0] == 'ref' else None for node in operands]
    return exact_relation(memory, refs, scope, compare, lambda index: read(operands[index]), temporal=False)


def exact_relation(memory, references, scope, compare, read, *, temporal):
    """Compare exact ordinals, consulting the declared domain for an omitted tag."""
    types = time_values.TYPES if temporal else INT_BITS
    values = []
    missing = None
    for index, ref in enumerate(references):
        try:
            value = read(index)
        except UnknownValueError as error:
            if ref is None:
                raise
            key, parts, dtype = memory.resolve(ref, scope)
            address = (key, parts)
            if missing is not None:
                if dtype in types and address == missing[3]:
                    return compare(0, 0)
                raise missing[2] from None
            if dtype not in types:
                raise
            missing = (index, dtype, error, address)
            value = None
        values.append(value)
    if missing is None:
        return compare(*values)

    index, dtype, error, _ = missing
    if temporal:
        step = time_values.ns_per_tick(dtype)
        minimum, maximum = time_values.BOUNDS[dtype]
        low, high = minimum * step, maximum * step
    else:
        step = 1
        low, high = integer_bounds(dtype)
    known = values[1 - index]
    if type(known) is not int:
        raise error
    if compare in (operator.eq, operator.ne):
        if low <= known <= high and known % step == 0:
            raise error
        return compare is operator.ne

    result = ordering_from_endpoints(compare, values, index, low, high)
    if result is None:
        raise error
    return result


def ordering_from_endpoints(compare, values, index, low, high):
    # Ordering is monotone in either operand, so matching endpoints decide it.
    values[index] = low
    result = compare(*values)
    values[index] = high
    return result if result == compare(*values) else None


def ranges_can_be_ordered(first, middle, last, first_gap, second_gap):
    """Check an ordering by choosing the smallest value allowed at each position."""
    middle_minimum = max(middle[0], first[0] + first_gap)
    return middle_minimum <= middle[1] and max(last[0], middle_minimum + second_gap) <= last[1]


def integer_limit_from_ranges(low, test, high):
    """Resolve LIM over independent integer ranges, or return None if both outcomes can occur."""
    # Check low <= test <= high, test <= high < low, and high < low <= test.
    can_match = (ranges_can_be_ordered(low, test, high, 0, 0)
                 or ranges_can_be_ordered(test, high, low, 0, 1)
                 or ranges_can_be_ordered(high, low, test, 1, 0))
    if not can_match:
        return False
    # A miss requires test < low <= high, low <= high < test, or high < test < low.
    can_miss = (ranges_can_be_ordered(test, low, high, 1, 0)
                or ranges_can_be_ordered(low, high, test, 0, 1)
                or ranges_can_be_ordered(high, test, low, 1, 1))
    return None if can_miss else True


def integer_limit(memory, args, scope, *, radix):
    values = []
    omitted = {}
    for index, ref in enumerate(args):
        try:
            value = integer_math.read_source(memory, ref, scope, radix=radix, signed_dint=radix)
        except UnknownValueError as error:
            key, parts, dtype = memory.resolve(ref, scope)
            if dtype not in INT_BITS:
                raise
            omitted[index] = ((key, parts), dtype, error)
            value = None
        values.append(value)

    low, value, high = values
    if not omitted:
        return within_limits(low, value, high)

    ranges = [(item, item) if index not in omitted else integer_bounds(omitted[index][1])
              for index, item in enumerate(values)]
    error = next(iter(omitted.values()))[2]
    if 1 in omitted:
        address = omitted[1][0]
        if any(limit[0] == address for index, limit in omitted.items() if index != 1):
            # Either endpoint satisfies both the normal and the reversed limit test.
            return True
    if 0 in omitted and 2 in omitted and omitted[0][0] == omitted[2][0]:
        # Equal endpoints only match equality. Their shared omitted cell can vary.
        low_range, test_range, _ = ranges
        if low_range[1] < test_range[0] or test_range[1] < low_range[0]:
            return False
        raise error
    result = integer_limit_from_ranges(*ranges)
    if result is None:
        raise error
    return result


def execute(engine, op, power, scope):
    if not power:return False
    memory = engine.memory
    if op.name in FLOAT_PREDICATES:
        return FLOAT_PREDICATES[op.name](memory.read(op.args[0], scope))
    if op.name == 'MEQ':
        return masked_equal(memory, op.args, scope)
    floating=lreal_specification(memory,op.args,scope) or real_specification(memory,op.args,scope)
    radix=None if floating else integer_math.radix_profile(engine,op,scope)
    temporal = None if floating or radix else time_specification(memory, op, scope)
    if temporal:
        return scalar_relation(memory, op, scope, temporal=temporal)
    if floating:
        return floating_comparison(memory, op, scope, floating)
    if not radix:
        ordering_profile(engine, op, scope)
    if op.name == 'LIM':
        return integer_limit(memory, op.args, scope, radix=bool(radix))
    return scalar_relation(memory, op, scope, radix=bool(radix))


def floating_comparison(memory, op, scope, dtype):
    read_source = lreal_math_source if dtype == 'LREAL' else real_math_source
    values = []
    omitted = {}
    for index, ref in enumerate(op.args):
        try:
            value = read_source(memory, ref, scope, execute=True, radix=True, allow_nonfinite_tag=True)
        except UnknownValueError as error:
            # An omitted subscript prevents identifying the operand's cell.
            key, parts, source_type = memory.resolve(ref, scope)
            omitted[index] = ((key, parts), source_type, error)
            value = None
        values.append(value)
    if any(value is not None and math.isnan(value) for value in values):
        return op.name == 'NEQ'
    if omitted:
        if op.name != 'LIM':
            return floating_relation_from_omissions(
                RELATIONS[op.name], values, omitted, dtype, allow_nonfinite=True)
        if all(entry[1] in INT_BITS for entry in omitted.values()):
            result = floating_limit_from_omitted_integers(values, omitted, dtype)
            if result is not None:
                return result
        raise next(iter(omitted.values()))[2]
    if op.name == 'LIM':
        return within_limits(*values)
    return RELATIONS[op.name](*values)


def floating_relation_from_integer_bounds(compare, values, index, source_type, dtype):
    low, high = (convert(bound, source_type, dtype) for bound in integer_bounds(source_type))
    if compare in (operator.eq, operator.ne):
        if integer_promotion_can_equal(values[1 - index], low, high):
            return None
        return compare is operator.ne
    return ordering_from_endpoints(compare, values, index, low, high)


def floating_condition_relation(memory, scope, types, compare, operands, read, dtype, *, allow_nonfinite):
    result = bool_condition_relation(memory, scope, types, compare, operands, read)
    if result is not None:
        return result
    values = []
    omitted = {}
    for index, node in enumerate(operands):
        try:
            value = read(node, relation_operand=allow_nonfinite)
        except UnknownValueError as error:
            if node[0] != 'ref':
                raise
            # A missing tag value can be inferred only after its address resolves.
            key, parts, source_type = memory.resolve(node[1], scope)
            if source_type not in INT_BITS and source_type not in ('REAL', 'LREAL'):
                raise
            omitted[index] = (key, parts), source_type, error
            value = None
        values.append(value)

    if not omitted:
        return compare(*values)
    if any(isinstance(value, float) and math.isnan(value) for value in values):
        return compare is operator.ne
    return floating_relation_from_omissions(compare, values, omitted, dtype, allow_nonfinite=allow_nonfinite)


def floating_relation_from_omissions(compare, values, omitted, dtype, *, allow_nonfinite):
    index, (address, source_type, error) = next(iter(omitted.items()))
    if len(omitted) == 2:
        if address == omitted[1 - index][0]:
            if source_type in INT_BITS:
                return compare(0.0, 0.0)
            # Strict comparisons are false even if the shared value is NaN.
            # A finite-only consumer still needs a value to perform its check.
            if allow_nonfinite and compare in (operator.lt, operator.gt):
                return False
    elif source_type in INT_BITS:
        result = floating_relation_from_integer_bounds(compare, values, index, source_type, dtype)
        if result is not None:
            return result
    raise error


def integer_promotion_can_equal(known, low, high):
    # Every integer-valued float inside the promoted range has a source
    # integer, including a rounded endpoint.
    return known.is_integer() and low <= known <= high


def floating_limit_from_omitted_integers(values, omitted, dtype):
    if len(omitted) == 1:
        index, (_, source_type, _) = next(iter(omitted.items()))
        return floating_limit_from_integer_bounds(values, index, source_type, dtype)

    # Floating LIM has at least one floating operand.
    (first, source_type, _), (second, _, _) = omitted.values()
    if first != second:
        # All integer types share at least 0..127. Pick two distinct integers
        # on one side of the known value. Swapping them changes the outcome.
        return None
    if 1 in omitted:
        return True
    low, high = (convert(bound, source_type, dtype) for bound in integer_bounds(source_type))
    return None if integer_promotion_can_equal(values[1], low, high) else False


def floating_limit_from_integer_bounds(values, index, source_type, dtype):
    minimum, maximum = integer_bounds(source_type)
    first, last = (convert(bound, source_type, dtype) for bound in (minimum, maximum))
    candidate = values.copy()

    def result_at(value):
        candidate[index] = value
        return within_limits(*candidate)

    expected = result_at(first)
    if result_at(last) != expected:
        return None

    # LIM is constant between the two known operands and may change at equality.
    # Promotion is monotone. Check the first integer in each new ordering region.
    for boundary in (value for value in values if value is not None):
        for compare in (operator.ge, operator.gt):
            if compare(first, boundary) or not compare(last, boundary):
                continue
            low, high = minimum + 1, maximum
            while low < high:
                mid = (low + high) // 2
                if compare(convert(mid, source_type, dtype), boundary):
                    high = mid
                else:
                    low = mid + 1
            if result_at(convert(low, source_type, dtype)) != expected:
                return None
    return expected


def description(project):
    return dict(available=available(project), profile='v35-5580-lazy-numeric-comparisons',
                language='RLL', instructions=sorted(INSTRUCTIONS),
                selection='Structural preflight; false/prescan skip saved values and dynamic indices; true calls check addresses and required operands',
                floating_exceptions=dict(instructions=sorted((*RELATIONS, 'CMP', 'LIM', *FLOAT_PREDICATES)),
                    relations='NEQ is true with either operand NaN. Other relations and LIM are false with any NaN.',
                    omitted_operands='A known NaN determines a direct relation or LIM. Both can use one omitted integer range. Strict ordering of the same omitted floating cell is false. LIM can also resolve two references to the same omitted integer cell. Every address remains required.',
                    ordering='Negative infinity precedes finite values. Positive infinity follows finite values.',
                    predicates='ISNAN tests for NaN. ISINF tests for either sign of infinity. Each reads one scalar REAL or LREAL tag.',
                    predicate_consumers=['Ladder instruction', 'CMP expression', 'FSC expression'],
                    cmp_relations='Direct ladder CMP relations use known NaN, promoted integer ranges and shared cell addresses. Other expression operands are still evaluated eagerly.',
                    scope='Ladder v35 5580; exceptional values are read from tags', native_runtime_parity=False),
                time_date=dict(types=sorted(time_values.TYPES), instructions=sorted(RELATIONS),
                    operands='Same-family scalar tags or typed literals; exact ordering at nanosecond precision',
                    omitted_operands='Direct ladder comparisons can resolve from a shared address, declared time/date range, or tick precision.',
                    conditions=dict(consumers=['CMP','FSC'],
                        operands='Temporal scalar tags or typed temporal literals, BOOL tags and built-in/declared strings',
                        literal_types=sorted(time_values.TYPES),literal_prefixes=sorted(time_values.PREFIXES),literal_only=True,
                        families='TIME32/TIME/LTIME durations; DT/LDT dates; compare within a family using exact nanoseconds',
                        composition='Temporal and string relations, independently typed numeric relations, BOOL equality, eager Boolean composition and existing file progress',
                        omitted_relations='Direct temporal leaves can resolve from a shared address, declared range, or tick precision.',
                        arithmetic='Bounded exact duration/date addition and subtraction; duration unary signs',
                        excluded='Bare numeric constants as time/date operands, arithmetic mixing temporal and numeric values, unsupported temporal operators and native parity',
                        native_runtime_parity=False),
                    native_runtime_parity=False),
                mixed_integer_ordering=dict(instructions=sorted((*RELATIONS,'LIM')), types=list(INTEGER_RANK),
                    operands='Tags with optional bounded constants; highest-ranked tag type must cover every complete declared tag range',
                    promotion='Preserve numeric values and signs; no floating-point conversion and no invented wider common type',
                    selection='Read-only inputs. Direct relations and LIM can decide a result when every possible value of their omitted integer operands agrees.',
                    same_cell='Direct integer relations can compare the same omitted cell through aliases or live indices. Integer LIM accepts an omitted Test that resolves to the same cell as either limit.',
                    constants='Mixed LIM accepts signed-DINT integer literals in any operand position, representable in the highest-ranked tag type; constants do not justify tag-range conversion',
                    immediates='Homogeneous and narrow immediate rules remain separate; larger/typed/REAL mixed constants are excluded',
                    native_runtime_parity=False),
                typed_integer_ordering=dict(instructions=sorted((*RELATIONS,'LIM')),constant_types=['LINT','UDINT','ULINT'],radix_bases=[2,8,16],
                    selection='Highest-ranked actual integer tag or typed constant must cover every complete source type range; no invented larger common type',
                    constants='Decimal L/U/UL values and typed radix source patterns; existing bounded DINT constants must fit the selected integer type',
                    calculation='Exact integers without floating conversion; inclusive and reversed LIM use the same exact values',
                    scope='RLL v35 5580; typed radix selects integer-only comparison; decimal REAL/LREAL priority, MEQ/bitwise/other consumers and native parity remain separate',
                    native_runtime_parity=False),
                signed_dint_radix=dict(bases=[2,8,16],bits=32,
                    interpretation='Unsuffixed full words with bit31 set are signed DINT constants; shorter words zero-fill',
                    selection='Integer-only scalar profile when a negative DINT word or typed radix selects it; existing complete tag-range and constant-fit checks',
                    scope='Ladder arithmetic and direct ordering/LIM only; default parsing, expressions, masks, BCD and call parameters remain separate',
                    native_runtime_parity=False),
                lreal_ordering=dict(instructions=sorted((*RELATIONS,'LIM')),types=['LREAL'],
                    operands='Scalar numeric tags and constants; at least one LREAL tag or floating L/l literal selects binary64, including constant-only calls',
                    source_types=sorted({*INT_BITS,'REAL','LREAL'}),
                    constants='DINT radix words, bounded DINT/finite REAL and decimal/radix L/U/UL integer or floating L/l constants; declared range/precision before binary64 promotion',
                    radix_sources=dict(bases=[2,8,16],types=['DINT','LINT','UDINT','ULINT'],selection='Explicit binary64 ordering and LIM only; integer-only, REAL-only and masks retain separate profiles',native_runtime_parity=False),
                    selection_by_literal='A floating L/l constant can select LREAL without an LREAL tag; typed integer-only forms retain their existing profile',
                    calculation='Host binary64, exact comparisons without tolerance; stored REAL precision retained and large integers may round. Floating tags can supply NaN or infinity.',
                    limits='Inclusive normal limits; reversed limits accept values at or outside their endpoints after promotion',
                    excluded='Unsuffixed decimal integers outside DINT, negative-prefix radix words, other consumer/controller profiles and native parity',
                    native_runtime_parity=False),
                real_ordering=dict(instructions=sorted((*RELATIONS,'LIM')),source_types=sorted({*INT_BITS,'REAL'}),
                    operands='Scalar numeric tags/constants with a REAL tag or unsuffixed floating immediate and no LREAL selection; constant-only comparisons execute',
                    constants='Bounded DINT/finite REAL, signed DINT radix words and decimal/radix L/U/UL integers checked at declared range before float32 conversion; a REAL tag or unsuffixed floating immediate selects the profile',
                    radix_sources=dict(bases=[2,8,16],types=['DINT','LINT','UDINT','ULINT'],selection='A REAL tag or unsuffixed floating immediate after LREAL priority; constant-only forms are included',native_runtime_parity=False),
                    calculation='Convert finite sources to float32 before comparison; inclusive/reversed limits use converted bounds. Floating tags can supply NaN or infinity.',
                    selection_by_literal='An unsuffixed floating immediate selects finite float32 for all numeric tags/constants; typed integer-only forms retain exact integer rules',
                    precedence='LREAL tags or floating L/l literals retain the separate binary64 profile; integer-only comparisons retain their existing exact rules',
                    native_runtime_parity=False),
                typed_integer_masked_equal=dict(instruction='MEQ',constant_types=['LINT','UDINT','ULINT'],radix_bases=[2,8,16],
                    operands='Decimal or attached radix L/U/UL source, mask or compare; scalar integer tags and existing DINT/32-bit radix patterns may mix',
                    calculation='Zero-extend each declared pattern, then compare source AND mask with compare AND mask; no numeric signed comparison or floating conversion',
                    selection='Enabled calls validate every address. The same resolved comparand matches with any mask; otherwise read the mask and only comparands with selected bits',
                    scope='RLL v35 5580; other types/consumers and native status/fault/lifecycle parity remain separate',
                    native_runtime_parity=False),
                masked_equal='All eight integer tag types may mix. Check all addresses. Identical resolved comparands match without tag values; otherwise read the mask and relevant comparand values.',
                meq_types=list(INT_BITS), meq_mixed_integer_tags=True,
                meq_immediates='Signed DINT and 32-bit radix patterns in any position with all eight integer types; previously accepted homogeneous LINT calls keep signed DINT promotion',
                limits='Inclusive; low > high accepts values at or outside the endpoints',
                operands='Existing numeric types, immediate rules and conversion boundaries; string comparisons use their separate path',
                array_recovery='A whole-project ladder handler that clears Type 4 Code 20 skips the comparison and retains incoming rung power',
                failures='Reached unknowns, unrecovered array faults and later errors roll back the advance and existing AOI state',
                native_runtime_parity=False,
                remaining=['Complete arithmetic promotion and typed radix immediate qualification',
                           'Native status/fault/lifecycle parity and broader controller profiles'])
