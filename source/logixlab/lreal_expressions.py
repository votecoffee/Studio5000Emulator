"""Scoped binary64 and selected binary32 expressions for ladder and ST."""
import math
from .arithmetic import binary
from .bitwise import BOOLEAN_BINARY

from .expressions import FUNCTIONS
from .integer_math import CONTROLLERS, WIDE_TYPES
from .model import INT_BITS, ModelError, coerce
from .relations import EXPRESSION_RELATIONS as RELATIONS
from . import comparisons, string_operations

NUMERIC = frozenset((*INT_BITS, 'REAL', 'LREAL'))
MATH = frozenset(FUNCTIONS) - {'SQRT', 'TRUNC'}
# Match narrow ladder math selection; SQR retains the exact integer-root path.
IMPLICIT_REAL = frozenset(FUNCTIONS) - {'ABS', 'SQR', 'TRN', 'TRUNC'}
# ST keeps SQRT on its exact integer path unless a floating operand selects REAL.
ST_IMPLICIT_REAL = (IMPLICIT_REAL - {'SQRT'}) | {'ASIN', 'ACOS', 'ATAN'}
ARITHMETIC = frozenset(('+', '-', '*', '/', 'MOD', '**'))


def available(project):
    return project.version == '35' and project.processor.upper() in CONTROLLERS


def immediate(value):
    if type(value) is float:
        if not math.isfinite(value):
            raise ModelError('Floating immediate exceeds finite REAL range')
        try:return coerce(value, 'REAL')
        except (OverflowError, ValueError) as error:
            raise ModelError('Floating immediate exceeds finite REAL range') from error
    if type(value) is not int:
        raise ModelError('LREAL expressions require bounded DINT or finite REAL immediate values')
    return coerce(value, 'DINT')


def analyze(expression, memory, scope='', destination_type=None, *, consumer='CPT', precision='LREAL'):
    st = consumer in ('ST', 'CASE')
    declared = {ref: memory.resolve(ref, scope)[2] for ref in expression.refs}
    binary64 = destination_type == 'LREAL' or 'LREAL' in declared.values() or 'LREAL' in expression.literal_types
    if precision is None:
        precision = 'LREAL' if binary64 else 'REAL'
    if precision == 'REAL':
        extended = bool(expression.typed_types or expression.radix_types or destination_type in WIDE_TYPES or WIDE_TYPES.intersection(declared.values()))
        if binary64 or not extended:
            return None

        def floating_literal(node):
            return node[0] == 'literal' and type(node[1]) is float or any(floating_literal(x) for x in node[1:] if isinstance(x,tuple))
        implicit_real = ST_IMPLICIT_REAL if st else IMPLICIT_REAL
        selected = (destination_type == 'REAL' or 'REAL' in declared.values()
                    or floating_literal(expression.tree) or bool(expression.functions & implicit_real))
        if not selected:
            return None
    elif precision != 'LREAL':raise ModelError('Unsupported floating expression precision')
    elif not binary64:return None
    if not available(memory.project):
        raise ModelError(precision+' expressions require the v35 ControlLogix 5580 profile')
    condition = consumer == 'CMP' or (consumer == 'ST' and destination_type in (None, 'BOOL'))
    st_condition = st and condition
    if not condition and consumer != 'CASE' and destination_type not in NUMERIC:
        raise ModelError(f'{precision} {consumer} requires a numeric scalar destination')
    functions = frozenset(FUNCTIONS) if precision == 'REAL' else MATH
    if st:
        functions = expression.function_map.keys()
    elif consumer == 'CMP':
        functions |= comparisons.FLOAT_PREDICATES.keys()
    if expression.functions - functions:
        raise ModelError('Unsupported '+precision+' expression function')
    types = {}
    for ref, dtype in declared.items():
        if consumer == 'CMP' and memory.project.string_capacity(dtype) is not None:
            memory.string(ref, scope)
            types[ref] = 'string'
            continue
        string = st_condition and memory.project.string_capacity(dtype) is not None
        if dtype not in NUMERIC and not string and not (condition and dtype == 'BOOL'):
            if st:
                raise ModelError(precision+' ST requires scalar numeric operands or BOOL/string tags in conditions')
            raise ModelError(precision+' expressions require numeric scalar operands or CMP BOOL/string tags')
        key, parts, _ = memory.resolve(ref, scope)
        operand = memory.at(key, parts, mutable=False)
        if isinstance(operand, list) or isinstance(operand, dict) and not string:
            raise ModelError(precision+' expressions require scalar operands')
        types[ref] = 'string' if string else 'bool' if dtype == 'BOOL' else 'number'

    def infer(node):
        kind, value = node[:2]
        if kind == 'literal':
            if st and type(value) is bool:
                return 'bool'
            immediate(value)
            return 'number'
        if kind == 'typed_literal':
            coerce(value,node[2])
            return 'number'
        if kind == 'lreal_literal':
            coerce(value,'LREAL')
            return 'number'
        if kind == 'string' and st_condition:
            return 'string'
        if kind == 'ref':
            return types[value]
        if kind == 'call':
            if consumer == 'CMP' and value in comparisons.FLOAT_PREDICATES:
                comparisons.validate_float_predicate_call(memory, node, scope)
                return 'bool'
            if any(infer(argument) != 'number' for argument in node[2:]):
                raise ModelError(precision+' math functions require numeric operands')
            return 'number'
        if kind == 'unary':
            if value in ('+', '-') and node[2][0] in ('literal','typed_literal'):
                signed=node[2][1] if value == '+' else -node[2][1]
                if node[2][0]=='typed_literal':coerce(signed,node[2][2])
                else:immediate(signed)
                return 'number'
            operand = infer(node[2])
            if condition and value in ('!', 'NOT') and operand == 'bool':
                return 'bool'
            if value not in ('+', '-') or operand != 'number':
                raise ModelError('Numeric '+precision+' bitwise/unary operators remain unqualified')
            return 'number'
        if kind != 'binary':
            raise ModelError('Unsupported LREAL expression operand')
        left, right = infer(node[2]), infer(node[3])
        if condition and value in RELATIONS:
            if left != right or left == 'bool' and value not in ('=', '<>'):
                raise ModelError(f'{precision} {consumer} comparison operand types must match')
            return 'bool'
        if condition and value in BOOLEAN_BINARY and left == right == 'bool':
            return 'bool'
        if value not in ARITHMETIC or left != 'number' or right != 'number':
            raise ModelError(precision+' expressions require numeric arithmetic or Boolean composition')
        return 'number'

    result_type = infer(expression.tree)
    if result_type != ('bool' if condition else 'number'):
        raise ModelError(consumer+' has an invalid '+precision+' expression result type')
    result = dict(consumer=consumer, declared=declared, types=types, result_type=result_type)
    if precision == 'REAL':result['precision'] = 'REAL'
    return result


def evaluate(expression, memory, scope, profile, *, allow_nonfinite_relations=False,
             partial_floating_relations=False, partial_string_relations=False):
    precision = profile.get('precision','LREAL')
    def number(value):
        if precision == 'REAL' and type(value) is int:
            magnitude = abs(value)
            shift = magnitude.bit_length() - 24
            if shift > 0:
                # Round exact integers before Python converts them to binary64.
                # Going through a double first can move them onto a binary32 midpoint.
                significand, remainder = divmod(magnitude, 1 << shift)
                halfway = 1 << (shift - 1)
                if remainder > halfway or (remainder == halfway and significand & 1):
                    significand += 1
                magnitude = significand << shift
                value = -magnitude if value < 0 else magnitude
        return coerce(value, precision)

    def visit(node, *, relation_operand=False):
        kind, value = node[:2]
        if kind == 'string':
            return value
        if kind == 'literal':
            return value if type(value) is bool else number(immediate(value))
        if kind == 'typed_literal':
            return number(coerce(value,node[2]))
        if kind == 'lreal_literal':
            return number(value)
        if kind == 'ref':
            if profile['types'][value] == 'string':return memory.string(value, scope)
            result = memory.read(value, scope)
            dtype = profile['declared'][value]
            if relation_operand and dtype in ('REAL', 'LREAL') and comparisons.nonfinite_float(result):
                return result
            return coerce(result, 'BOOL') if dtype == 'BOOL' else number(coerce(result, dtype))
        if kind == 'unary':
            if value in ('+', '-') and node[2][0] in ('literal','typed_literal'):
                signed=node[2][1] if value == '+' else -node[2][1]
                return number(coerce(signed,node[2][2]) if node[2][0]=='typed_literal' else immediate(signed))
            x = visit(node[2])
            if value in ('!', 'NOT'):
                return not x
            return number(x if value == '+' else -x)
        if kind == 'call':
            if value in comparisons.FLOAT_PREDICATES:
                return comparisons.FLOAT_PREDICATES[value](visit(node[2], relation_operand=True))
            return number(expression.function_map[value](*(visit(argument) for argument in node[2:])))
        # Both operands are required, including Boolean operations.
        if value in RELATIONS:
            if partial_string_relations:
                result = string_operations.compare_condition_relation(memory, scope, profile['types'], node, RELATIONS[value])
                if result is not None:
                    return result
            if partial_floating_relations:
                return comparisons.floating_condition_relation(
                    memory, scope, profile['types'], RELATIONS[value], node[2:], visit, precision,
                    allow_nonfinite=allow_nonfinite_relations)
            return RELATIONS[value](visit(node[2], relation_operand=allow_nonfinite_relations),
                                    visit(node[3], relation_operand=allow_nonfinite_relations))
        x, y = visit(node[2]), visit(node[3])
        if value in BOOLEAN_BINARY:
            return BOOLEAN_BINARY[value](x,y)
        if value in ('/', 'MOD') and not y:
            raise ModelError(precision+' expression divide by zero')
        if value == '**' and abs(y) > 1024:
            raise ModelError(precision+' expression exponent outside modeled range')
        if value == '**':
            result = x ** y
        else:
            result = binary(value, x, y, integer=False)
        if isinstance(result, complex):
            raise ModelError('Complex '+precision+' expression result')
        return number(result)

    try:
        return visit(expression.tree)
    except OverflowError as error:
        # FAL's existing REAL overflow handler preserves completed cells and retry POS.
        if precision == 'REAL' and profile['consumer'] not in ('ST', 'CASE'):
            raise
        raise ModelError(precision+' expression arithmetic domain/range failure: '+str(error)) from error
    except (ValueError, ZeroDivisionError) as error:
        raise ModelError(precision+' expression arithmetic domain/range failure: '+str(error)) from error


def description(project):
    return dict(available=available(project), profile='v35-5580-lreal-expressions',
                consumers=['CPT', 'CMP', 'FAL', 'FSC'], types=sorted(NUMERIC), destination='CPT/FAL numeric scalar', destination_types=sorted(NUMERIC),
                destination_conversion='Convert once after finite binary64 evaluation; nearest-even integer results must fit; REAL rounds to finite binary32',
                selection='Any LREAL tag/literal or CPT/FAL LREAL destination selects binary64 for every numeric node',
                constants='Bounded DINT integers; decimal/radix L/U/UL constants checked at declared width then converted to binary64; unsuffixed floating literals round to finite REAL before promotion; floating L/l suffix retains finite binary64',
                typed_integer_literals=dict(types=['LINT','UDINT','ULINT'],suffixes=['L/l','U/u','UL/ul/Ul/uL'],radix_bases=[2,8,16],
                    range='Check declared integer range with its immediate unary sign before binary64 conversion',
                    selection='Requires an LREAL tag/literal or CPT/FAL LREAL destination; suffix alone retains the integer profile',
                    precision='Same binary64 conversion as integer tags; integers beyond 53 significant bits may round',
                    native_runtime_parity=False),
                radix_literals=dict(bases=[2,8,16],types=['DINT','LINT','UDINT','ULINT'],
                    interpretation='Zero-fill declared 32/64-bit words, decode signed DINT/LINT, apply immediate unary/range checks, then convert to binary64',
                    selection='Existing LREAL tag/literal or CPT/FAL LREAL destination; integer suffix alone does not select binary64',
                    precision='Same conversion as decimal integer literals/tags, including rounding beyond 53 significant bits',
                    native_runtime_parity=False),
                operators=sorted(ARITHMETIC), functions=sorted(MATH), exponent_limit=1024,
                arithmetic='Finite binary64 intermediates; REAL tags retain their stored float32 precision; integer tags convert to binary64',
                comparisons='CMP/FSC: six numeric or string relations, BOOL tags and eager Boolean composition',
                cmp_exceptional_relations='Direct CMP operands can use NaN, infinity or the promoted range of an omitted integer.',
                strings='Built-in STRING and declared DINT LEN/SINT DATA strings; compare active bytes lexically and case-sensitively; validate LEN and required bytes; no string arithmetic/literals',
                references='Existing structural/lazy scalar, alias, member, array and AOI bindings; full unknown destination writes',
                failures='Required unknowns, bounds, nonfinite arithmetic, domain/zero and later faults roll back the modeled advance',
                structured_text=dict(numeric_tags=sorted(NUMERIC), destination='Scalar numeric or BOOL',
                    literals='Bounded DINT, finite REAL, floating L/l and decimal or radix L/U/UL integers',
                    comparisons='Direct REAL and LREAL operands may contain NaN or signed infinity',
                    destination_conversion='Evaluate in binary64, then convert once to a checked numeric destination',
                    native_runtime_parity=False),
                native_runtime_parity=False, native_math_status=False,
                remaining=['Other separators/typed forms; FRD/TOD and numeric bitwise forms',
                           'FBD/SFC consumers and other controller profiles',
                           'Native numerical, status, fault, packed-layout and lifecycle parity'])


def real_description(project):
    return dict(available=available(project),profile='v35-5580-real-extended-expressions',
                consumers=['CPT','CMP','FAL','FSC'],types=sorted(NUMERIC-{'LREAL'}),
                selection='A REAL tag, unsuffixed floating literal, implicit REAL math function or CPT/FAL REAL destination; at least one wide integer source/result tag, typed integer literal or signed DINT radix word',
                implicit_real_functions=sorted(IMPLICIT_REAL),
                integer_functions='ABS/SQR/TRN/TRUNC do not select REAL by themselves; exact integer forms retain their existing qualification',
                priority='LREAL selection first; narrow REAL, exact integer, string-only and generic/index consumers retain their existing paths',
                structured_text=dict(selection='REAL tag, untyped floating literal, REAL destination or implicit REAL math function with a wide integer tag or typed integer literal',
                    implicit_real_functions=sorted(ST_IMPLICIT_REAL),
                    operators='Existing ST arithmetic/functions, Boolean conditions, checked numeric assignments and numeric CASE; pure integer roots stay exact',
                    comparisons='Direct REAL operands may contain NaN or signed infinity',
                    native_runtime_parity=False),
                constants='Bounded DINT/finite REAL; declared decimal/radix L/U/UL words, signed DINT words and immediate unary range checks before float32 conversion',
                arithmetic='Finite float32 sources and every numeric intermediate; existing unary math, arithmetic and bounded power',
                operators=sorted(ARITHMETIC),functions=sorted(FUNCTIONS),exponent_limit=1024,
                comparisons='CMP/FSC numeric or string relations, BOOL tags and eager Boolean composition; numeric bitwise and FRD/TOD excluded',
                cmp_exceptional_relations='Direct CMP operands can use NaN, infinity or the promoted range of an omitted integer.',
                strings='Built-in STRING and declared DINT LEN/SINT DATA strings; compare active bytes lexically and case-sensitively; validate LEN and required bytes; no string arithmetic/literals',
                destination_types=sorted(NUMERIC-{'LREAL'}),destination_conversion='Nearest-even integer conversion with range checks; REAL results retain float32 precision',
                cpt_signed_narrowing=dict(destinations=['SINT','INT'],
                    result='A rounded DINT-range REAL result stores its low destination bits',
                    status='The stored result sets S:N and S:Z, with S:V set on narrowing',
                    native_runtime_parity=False),
                failures='Unknowns, bounds, domains, integer ranges and later failures roll back; FAL REAL calculation overflow retains the existing ER/POS/prefix/retry behavior',
                native_runtime_parity=False,native_math_status=False)
