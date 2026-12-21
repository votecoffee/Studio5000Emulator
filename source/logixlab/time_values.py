"""Exact scalar storage and typed literals for v35 time and date operands."""
import re
from datetime import datetime
from functools import lru_cache
from math import gcd

from .bitwise import BOOLEAN_BINARY
from .relations import EXPRESSION_RELATIONS as RELATIONS

PREFIXES = {'T32': 'TIME32', 'T': 'TIME', 'LT': 'LTIME', 'DT': 'DT', 'LDT': 'LDT'}
TYPES = frozenset(PREFIXES.values())
DATE_TYPES = frozenset(('DT', 'LDT'))
EPOCH = datetime(1970, 1, 1)
UNITS_NS = dict(d=86_400_000_000_000, h=3_600_000_000_000, m=60_000_000_000,
                s=1_000_000_000, ms=1_000_000, us=1_000, ns=1)
MAX_DURATION_NS = (31 * 86400 + 12 * 3600 + 59 * 60 + 59) * UNITS_NS['s'] + UNITS_NS['s'] - 1
DATE_SECONDS = (datetime(2251, 1, 1) - EPOCH).days * 86400
BOUNDS = {
    'TIME32': (-2147483647, 2147483647),
    'TIME': (-(MAX_DURATION_NS // 1000), MAX_DURATION_NS // 1000),
    'LTIME': (-MAX_DURATION_NS, MAX_DURATION_NS),
    'DT': (0, DATE_SECONDS * 1_000_000 - 1),
    'LDT': (0, DATE_SECONDS * 1_000_000_000 - 1),
}
DATE = re.compile(
    r'(\d{4})-(\d{2})-(\d{2})-(\d{2}):(\d{2}):(\d{2})'
    r'(?:\.([0-9]{3}(?:_[0-9]{3}){1,2}|[0-9]{1,9}))?'
    r'(?:\s*\(UTC([+-])(\d{2}):(\d{2})\))?', re.ASCII | re.IGNORECASE)
DURATION_COMPONENT = re.compile(r'([0-9]+)(d|h|ms|us|ns|m|s)', re.IGNORECASE)


def available(project):
    from .integer_math import CONTROLLERS
    return project.version == '35' and project.processor.upper() in CONTROLLERS


def checked(value, dtype):
    low, high = BOUNDS[dtype]
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{dtype} requires exact ticks in range {low}..{high}')
    return value


def duration(text, dtype):
    sign = -1 if text.startswith('-') else 1
    total = 0
    previous_unit = UNITS_NS['d'] + 1
    for token in text.removeprefix('-').split('_'):
        part = DURATION_COMPONENT.fullmatch(token)
        if part is None:
            raise ValueError(f'Invalid {dtype} duration literal')
        unit = UNITS_NS[part[2].lower()]
        if unit >= previous_unit or (dtype != 'LTIME' and unit == 1):
            raise ValueError(f'{dtype} duration units must descend and match its precision')
        total += int(part[1]) * unit
        previous_unit = unit
    return sign * (total if dtype == 'LTIME' else total // 1000)


def timestamp(text, dtype):
    match = DATE.fullmatch(text)
    if match is None:
        raise ValueError(f'Invalid {dtype} date literal')
    year, month, day, hour, minute, second = map(int, match.groups()[:6])
    delta = datetime(year, month, day, hour, minute, second) - EPOCH
    seconds = delta.days * 86400 + delta.seconds
    fraction = (match[7] or '').replace('_', '')
    precision = 6 if dtype == 'DT' else 9
    if len(fraction) > precision:
        raise ValueError(f'{dtype} fraction exceeds {precision} decimal places')
    if match[8]:
        offset_hour, offset_minute = int(match[9]), int(match[10])
        if offset_hour > 23 or offset_minute > 59:
            raise ValueError(f'Invalid {dtype} UTC offset')
        offset = offset_hour * 3600 + offset_minute * 60
        seconds -= offset if match[8] == '+' else -offset
    return seconds * 10 ** precision + int(fraction.ljust(precision, '0'))


def literal(ref):
    """Return the declared time/date type and exact ticks, or None for other syntax."""
    prefix, sep, value = ref.strip().partition('#')
    dtype = PREFIXES.get(prefix.upper()) if sep else None
    if dtype is None:
        return None
    ticks = timestamp(value, dtype) if dtype in DATE_TYPES else duration(value, dtype)
    return dtype, checked(ticks, dtype)


def scan(text, pos=0):
    """Return one declared temporal expression token using the storage parser."""
    prefix=re.match(r'(T32|LDT|LT|DT|T)#',text[pos:],re.ASCII|re.IGNORECASE)
    if prefix is None:return None
    dtype=PREFIXES[prefix[1].upper()];start=pos+prefix.end()
    if dtype in DATE_TYPES:
        date=DATE.match(text,start)
        if date is None:raise ValueError('Invalid '+dtype+' date literal')
        end=date.end()
    else:
        end=start
        if text[end:end+1]=='-':end+=1
        while end<len(text) and (text[end].isascii() and text[end].isalnum() or text[end]=='_'):end+=1
    if end<len(text) and (text[end].isalnum() or text[end] in '_.#'):
        raise ValueError('Invalid '+dtype+' literal boundary')
    _,ticks=literal(text[pos:end])
    return end,(ticks,dtype)


def coerce(value, dtype):
    if isinstance(value, str):
        typed = literal(value)
        if typed is not None:
            if typed[0] != dtype:
                raise ValueError(f'{dtype} requires a matching time/date literal')
            value = typed[1]
        elif re.fullmatch(r'[+-]?[0-9]+', value.strip()):
            value = int(value)
    return checked(value, dtype)


def operand_type(memory, ref, scope, *, include_lint=False):
    """Get a time/date operand's declared type without reading its saved value."""
    from .model import ModelError, literal as numeric_literal
    from .numeric_storage import typed_literal
    typed = literal(ref)
    if typed is not None:
        return typed[0]
    if '#' not in ref and typed_literal(ref) is not None:
        return None
    try:
        numeric_literal(ref)
    except ValueError:
        key, parts, dtype = memory.resolve(ref, scope)
        if dtype in TYPES or (include_lint and dtype == 'LINT'):
            if isinstance(memory.at(key, parts), (list, dict)):
                raise ModelError('Time/date operand requires one scalar element')
            return dtype
    return None


def same_family(source, dest):
    return source in TYPES and dest in TYPES and (source in DATE_TYPES) == (dest in DATE_TYPES)


def move_allowed(source, dest):
    return (same_family(source, dest) or source == 'LINT' and dest in DATE_TYPES
            or dest == 'LINT' and source in DATE_TYPES)


def ns_per_tick(dtype):
    return 1 if dtype in ('LTIME', 'LDT', 'LINT') else 1000


def nanosecond_bounds(dtype):
    minimum, maximum = BOUNDS[dtype]
    step = ns_per_tick(dtype)
    return minimum * step, maximum * step


def move_preserves_omission(source, dest):
    """Check if every declared source tick converts exactly and fits the destination."""
    if dest == 'LINT':
        # A date bridge copies nonnegative raw ticks rather than scaled nanoseconds.
        return source in DATE_TYPES and BOUNDS[source][1] <= (1 << 63) - 1
    if not same_family(source, dest):
        return False
    return affine_result_fits(source, dest, 0)


def affine_result_fits(source, dest, offset, *, reflect=False):
    """Check every possible tick of a qualified operand after a nanosecond offset."""
    dest_step = ns_per_tick(dest)
    if ns_per_tick(source) % dest_step or offset % dest_step:
        return False
    source_min, source_max = nanosecond_bounds(source)
    if reflect:
        source_min, source_max = -source_max, -source_min
    dest_min, dest_max = nanosecond_bounds(dest)
    return dest_min <= offset + source_min and offset + source_max <= dest_max


def binary_domain_fits(types, dest, *, subtract):
    """Check the sum or difference of any two values in the declared source ranges."""
    dest_step = ns_per_tick(dest)
    if any(ns_per_tick(source) % dest_step for source in types):
        return False
    left_min, left_max = nanosecond_bounds(types[0])
    right_min, right_max = nanosecond_bounds(types[1])
    if subtract:
        right_min, right_max = -right_max, -right_min
    dest_min, dest_max = nanosecond_bounds(dest)
    return dest_min <= left_min + right_min and left_max + right_max <= dest_max


def exact_ticks(nanoseconds, dest, operation):
    ticks, remainder = divmod(nanoseconds, ns_per_tick(dest))
    if remainder:
        raise ValueError(f'{operation} would discard fractional ticks')
    return ticks


def convert_move(value, source, dest):
    # Legacy timestamp bridges retain raw ticks in the selected date precision.
    # LINT has no unit metadata: DT microseconds must not be scaled as LDT ns.
    if source == 'LINT' and dest in DATE_TYPES or dest == 'LINT' and source in DATE_TYPES:
        return value
    return exact_ticks(value * ns_per_tick(source), dest, f'{source} to {dest} MOV')


@lru_cache(maxsize=512)
def display_literal(ref):
    """Parse a bounded authored operand for monitoring, including blocked rungs."""
    try:
        return literal(ref)
    except ValueError:
        return None


def read_operand(memory, ref, scope):
    typed = literal(ref)
    return typed[1] if typed is not None else memory.read(ref, scope, allow_time=True)


def read_nanoseconds(memory, ref, scope, dtype):
    """Read a qualified ladder operand in nanoseconds since the epoch or as a duration."""
    from .model import coerce
    ticks = read_operand(memory, ref, scope)
    if dtype == 'LINT':
        return coerce(ticks, 'LDT')
    return ticks * ns_per_tick(dtype)


def binary_arithmetic_result(memory, scope, references, types, destination, read, *, subtract):
    """Evaluate two operands, allowing omissions when the entire result domain fits."""
    from .model import UnknownValueError

    values, omitted = [], []
    for index, ref in enumerate(references):
        try:
            value = read(index)
        except UnknownValueError as error:
            if types[index] == 'LINT':
                raise  # A raw LINT needs a value to check its calendar range.
            address = memory.resolve(ref, scope)
            omitted.append((index, address, error))
            value = None
        values.append(value)

    if not omitted:
        left, right = values
        return left - right if subtract else left + right
    index, address, error = omitted[0]
    if len(omitted) == 2:
        if subtract and address == omitted[1][1]:
            return 0
        if binary_domain_fits(types, destination, subtract=subtract):
            return None
        raise error

    known = values[1 - index]
    offset = -known if subtract and index == 0 else known
    if affine_result_fits(types[index], destination, offset, reflect=subtract and index == 1):
        return None
    raise error


def display_changes(changes, tags):
    """Keep exact ticks in the browser and HTTP history as in tag snapshots."""
    if not changes:
        return changes
    names = {tag['name'] for tag in tags if tag['type'] in TYPES}
    if not names:
        return changes
    return [
        {**row, **{field: str(row[field]) if row[field] is not None else None
                  for field in ('before', 'after')}}
        if row['tag'] in names else row
        for row in changes
    ]


def condition_profile(expression, memory, scope=''):
    """Keep default/generic condition flags outside the temporal interpreter."""
    if not (expression.allow_wide and expression.allow_lreal):return None
    return expression_profile(expression,memory,scope,consumer='CMP')


def expression_profile(expression, memory, scope='', destination_type=None, *, consumer='CMP'):
    """Qualify temporal values, arithmetic and condition composition structurally."""
    from .comparisons import FLOAT_PREDICATES
    from .model import INT_BITS, ModelError
    declared={ref:memory.resolve(ref,scope)[2] for ref in expression.refs}
    if destination_type not in TYPES and not TYPES.intersection(declared.values()) and not expression.temporal_types:return None
    if consumer not in ('CPT','CMP','FAL','ST'):raise ModelError('Unsupported temporal expression consumer')
    if not available(memory.project):raise ModelError('Temporal expressions require the v35 ControlLogix 5580 profile')
    if destination_type == 'LINT':
        # The temporal operand has already selected the profile. Write LDT ticks into LINT.
        destination_type = 'LDT'
    condition = consumer == 'CMP' or (consumer == 'ST' and destination_type not in TYPES)
    st_condition = consumer == 'ST' and condition
    direct_operands = ('ref', 'time_literal')
    if consumer == 'ST' and not condition:
        tree = expression.tree
        if tree[0] in direct_operands:
            source_type = declared[tree[1]] if tree[0] == 'ref' else tree[2]
            if not same_family('LDT' if source_type == 'LINT' else source_type, destination_type):
                raise ModelError('ST time/date assignment requires a source from the same time/date family')
        else:
            single_binary = (tree[0] == 'binary' and tree[1] in ('+', '-')
                             and all(operand[0] in direct_operands for operand in tree[2:]))
            duration_sign = (tree[0] == 'unary' and tree[1] in ('+', '-')
                             and tree[2][0] in direct_operands)
            if not (single_binary or duration_sign):
                raise ModelError('ST time/date assignment requires a temporal tag or typed literal, or one + or - operation')
    if not condition and destination_type not in TYPES:raise ModelError('Temporal CPT/FAL requires a temporal scalar destination')
    types={};previous=memory.structural
    try:
        memory.structural=True
        for ref,dtype in declared.items():
            if dtype in TYPES or dtype == 'LINT':
                operand_type(memory, ref, scope, include_lint=True)
                memory.read(ref, scope, allow_time=True)
                types[ref] = 'date' if dtype in DATE_TYPES or dtype == 'LINT' else 'duration'
            elif condition and dtype=='BOOL':
                if isinstance(memory.read(ref,scope),(dict,list)):raise ModelError('Temporal conditions require scalar BOOL operands')
                types[ref]='bool'
            elif condition and memory.project.string_capacity(dtype) is not None:
                memory.string(ref,scope);types[ref]='string'
            elif condition and (dtype in INT_BITS or dtype in ('REAL', 'LREAL')):
                types[ref] = 'number'
            else:raise ModelError('Temporal expressions require time/date operands; conditions also allow BOOL/string tags')
    finally:memory.structural=previous
    nodes={}
    numeric_relations = {}
    def infer(node):
        result=category(node);nodes[id(node)]=result;return result
    def category(node):
        kind,value=node[:2]
        if kind=='ref':return types[value]
        if kind=='time_literal':return 'date' if node[2] in DATE_TYPES else 'duration'
        if st_condition and kind == 'string':return 'string'
        if st_condition and kind == 'literal' and type(value) is bool:return 'bool'
        if kind=='unary':
            operand=infer(node[2])
            if condition and value in ('!','NOT') and operand=='bool':return 'bool'
            if not st_condition and value in ('+','-') and operand=='duration':return 'duration'
            raise ModelError('Temporal unary operators require a duration, or condition BOOL negation')
        if condition and (kind == 'binary' and value in RELATIONS
                          or kind == 'call' and value in FLOAT_PREDICATES):
            numeric = expression.independent_relation(node, declared, numeric_only=True)
            if numeric is not None:
                previous = memory.structural
                memory.structural = True
                try:
                    if st_condition:
                        numeric.analyze(memory, scope)
                    else:
                        numeric.validate(memory, scope)
                finally:
                    memory.structural = previous
                numeric_relations[id(node)] = numeric
                return 'bool'
        if kind!='binary':raise ModelError('Temporal expressions require declared temporal tags/literals; numeric constants and functions remain unqualified')
        left,right=infer(node[2]),infer(node[3])
        if condition and value in RELATIONS:
            if left!=right or left=='bool' and value not in ('=','<>'):raise ModelError('Temporal comparison families and operand categories must match')
            return 'bool'
        if condition and value in BOOLEAN_BINARY and left==right=='bool':return 'bool'
        if st_condition:
            raise ModelError('ST time/date conditions require direct comparisons and Boolean composition')
        if value=='+':
            if left==right=='duration':return 'duration'
            if (left,right) in (('date','duration'),('duration','date')):return 'date'
        elif value=='-':
            if left==right and left in ('duration','date'):return 'duration'
            if (left,right)==('date','duration'):return 'date'
        raise ModelError('Temporal arithmetic supports duration +/- duration, date +/- duration, duration + date, or date - date')
    result=infer(expression.tree)
    expected='bool' if condition else 'date' if destination_type in DATE_TYPES else 'duration'
    if result!=expected:raise ModelError(consumer+' temporal result family must match its destination')
    return dict(consumer=consumer,condition=condition,destination_type=destination_type,declared=declared,
                types=types,nodes=nodes,numeric_relations=numeric_relations)


def negate_range(result):
    low, high, terms = result
    return -high, -low, {address: -coefficient for address, coefficient in terms.items()}


def add_ranges(left, right):
    low, high, terms = left
    right_low, right_high, right_terms = right
    low += right_low
    high += right_high
    if len(terms) < len(right_terms):
        terms, right_terms = right_terms, terms
    for address, coefficient in right_terms.items():
        previous = terms.get(address, 0)
        if previous * coefficient < 0:
            # The bounds assumed independent values. Remove the range of the canceled terms.
            minimum, maximum = nanosecond_bounds(address[2])
            correction = min(abs(previous), abs(coefficient)) * (maximum - minimum)
            low += correction
            high -= correction
        combined = previous + coefficient
        if combined:
            terms[address] = combined
        else:
            del terms[address]
    return low, high, terms


def omitted_expression_range(tree, memory, scope, profile, read_leaf, error):
    """Bound each intermediate, tracking omitted references by their resolved cells."""
    from .model import UnknownValueError, coerce

    def visit_range(node):
        kind, value = node[:2]
        if kind in ('ref', 'time_literal'):
            try:
                known = read_leaf(node)
            except UnknownValueError:
                key, parts, dtype = memory.resolve(value, scope)
                if dtype == 'LINT':
                    raise  # An omitted raw timestamp cannot be checked against the calendar.
                return *nanosecond_bounds(dtype), {(key, tuple(parts), dtype): 1}
            return known, known, {}

        if kind == 'unary':
            operand = visit_range(node[2])
            low, high, terms = negate_range(operand) if value == '-' else operand
        else:
            left, right = node[2:]
            left_range = visit_range(left)
            operand = visit_range(right)
            low, high, terms = add_ranges(left_range, negate_range(operand) if value == '-' else operand)

        dtype = 'LDT' if profile['nodes'][id(node)] == 'date' else 'LTIME'
        if not terms:
            known = coerce(low, dtype)
            return known, known, terms
        minimum, maximum = nanosecond_bounds(dtype)
        if low < minimum or high > maximum:
            raise error
        return low, high, terms

    return visit_range(tree)


def evaluate_omitted_expression(tree, memory, scope, profile, read_leaf, error):
    low, high, terms = omitted_expression_range(tree, memory, scope, profile, read_leaf, error)
    if not terms:
        return low
    dtype = profile['destination_type']
    minimum, maximum = nanosecond_bounds(dtype)
    dest_step = ns_per_tick(dtype)
    if (minimum <= low and high <= maximum and low % dest_step == 0
            and all(coefficient * ns_per_tick(source_type) % dest_step == 0
                    for (_, _, source_type), coefficient in terms.items())):
        return None
    raise error


def compare_omitted_ranges(left, right, relation, compare, error):
    # The difference represents the comparison only. It is not a PLC duration.
    low, high, terms = add_ranges(left, negate_range(right))
    if not terms:
        return compare(low, 0)
    if relation in ('=', '<>'):
        step = gcd(*(coefficient * ns_per_tick(dtype)
                     for (_, _, dtype), coefficient in terms.items()))
        if not low <= 0 <= high or low % step:
            return relation == '<>'
    else:
        result = compare(low, 0)
        if result == compare(high, 0):
            return result
    raise error


def evaluate_expression(expression, memory, scope, profile, *, partial_bool_relations=False,
                        partial_string_relations=False, allow_nonfinite_relations=False):
    """Use bounded canonical nanoseconds, then require exact destination ticks."""
    from .comparisons import bool_condition_relation, exact_relation
    from .model import ModelError, UnknownValueError, coerce
    from .string_operations import compare_condition_relation
    tree = expression.tree
    dtype = profile['destination_type']
    partial_strings = partial_string_relations or (profile['consumer'] == 'ST' and profile['condition'])

    def bounded(value,category):return coerce(value,'LDT' if category=='date' else 'LTIME')
    def visit(node):
        kind,value=node[:2];category=profile['nodes'][id(node)]
        if (numeric := profile['numeric_relations'].get(id(node))) is not None:
            if profile['consumer'] == 'ST':
                return numeric.evaluate(memory, scope)
            return numeric.evaluate(memory, scope, allow_nonfinite_relations=allow_nonfinite_relations,
                                    partial_numeric_relations=partial_bool_relations,
                                    partial_string_relations=partial_string_relations)
        if kind=='time_literal':return bounded(value*ns_per_tick(node[2]),category)
        if kind in ('literal','string'):return value
        if kind=='ref':
            source_type=profile['declared'][value]
            if category in ('date','duration'):return bounded(read_operand(memory,value,scope)*ns_per_tick(source_type),category)
            if category=='string':return memory.string(value,scope)
            return coerce(memory.read(value,scope),'BOOL')
        if kind=='unary':
            item=visit(node[2])
            if value in ('!','NOT'):return not item
            return bounded(item if value=='+' else -item,category)
        left_node, right_node = node[2:]
        if partial_strings and value in RELATIONS:
            result = compare_condition_relation(memory, scope, profile['types'], node, RELATIONS[value])
            if result is not None:
                return result
        if partial_bool_relations and value in RELATIONS:
            result = bool_condition_relation(memory, scope, profile['types'], RELATIONS[value], (left_node, right_node), visit)
            if result is not None:
                return result
        temporal_relation = value in RELATIONS and profile['nodes'][id(left_node)] in ('date', 'duration')
        if (temporal_relation and left_node[0] in ('ref', 'time_literal')
                and right_node[0] in ('ref', 'time_literal')):
            operands = (left_node, right_node)
            refs = tuple(item[1] if item[0] == 'ref' else None for item in operands)
            return exact_relation(memory, refs, scope, RELATIONS[value],
                                  lambda index: visit(operands[index]), temporal=True)
        if (node is tree and profile['consumer'] == 'ST' and not profile['condition'] and value in ('+', '-')
                and left_node[0] in ('ref', 'time_literal') and right_node[0] in ('ref', 'time_literal')):
            operands = (left_node, right_node)
            refs = tuple(item[1] if item[0] == 'ref' else None for item in operands)
            types = tuple(profile['declared'][item[1]] if item[0] == 'ref' else item[2] for item in operands)
            result = binary_arithmetic_result(memory, scope, refs, types, dtype,
                                              lambda index: visit(operands[index]), subtract=value == '-')
            return None if result is None else bounded(result, category)
        try:
            left, right = visit(left_node), visit(right_node)
        except UnknownValueError as error:
            if temporal_relation:
                left = omitted_expression_range(left_node, memory, scope, profile, visit, error)
                right = omitted_expression_range(right_node, memory, scope, profile, visit, error)
                return compare_omitted_ranges(left, right, value, RELATIONS[value], error)
            if (value == '-' and category == 'duration' and left_node[0] == right_node[0] == 'ref'
                    and profile['declared'][left_node[1]] in TYPES
                    and memory.resolve(left_node[1], scope) == memory.resolve(right_node[1], scope)):
                return 0
            raise
        if value in RELATIONS:return RELATIONS[value](left,right)
        if value in BOOLEAN_BINARY:return BOOLEAN_BINARY[value](left,right)
        return bounded(left+right if value=='+' else left-right,category)
    try:
        result = visit(tree)
    except UnknownValueError as error:
        if profile['condition']:
            raise
        if tree[0] == 'ref':
            if not move_preserves_omission(profile['declared'][tree[1]], dtype):
                raise
            memory.resolve(tree[1], scope)
            return None
        if profile['consumer'] == 'ST' and tree[0] != 'unary':
            raise
        result = evaluate_omitted_expression(tree, memory, scope, profile, visit, error)
    if profile['condition'] or result is None:return result
    try:ticks=exact_ticks(result,dtype,profile['consumer']+' temporal result')
    except ValueError as error:raise ModelError(str(error)) from error
    return coerce(ticks,dtype)


def expression_description(project):
    return dict(available=available(project),consumers=['CPT','CMP','FAL','FSC'],types=sorted(TYPES),
                operators=['+','-'],unary='Duration + and -; condition BOOL negation',
                arithmetic='Exact nanoseconds; each duration/date node fits canonical LTIME/LDT bounds',
                omitted_subtraction='Two direct references to the same omitted duration or date yield a zero duration.',
                omitted_copy='A direct temporal tag copy in CPT, FAL or ST can preserve an omission when every source tick converts exactly and fits the destination.',
                omitted_arithmetic='A single addition or subtraction in CPT, FAL or ST can preserve one or both omitted direct operands when every possible result fits the destination exactly.',
                omitted_nested_arithmetic='CPT and FAL can preserve omitted operands through nested duration or date arithmetic when every intermediate is in range and every final tick fits exactly.',
                omitted_same_cell_arithmetic='CPT and FAL combine repeated references by their resolved tag cell. A result is known when the omitted inputs cancel and each intermediate is safe.',
                families='Duration +/- duration; date +/- duration; duration + date; date - date',
                destination='CPT/FAL temporal scalar of the result family, or scalar LINT for timestamp results; exact tick precision and declared range required',
                conditions='Same-family temporal relations, separately typed numeric and string relations, BOOL comparisons and eager Boolean composition',
                omitted_relations='CMP/FSC and qualified ST relations can resolve direct omitted tags from a shared address, range or tick precision.',
                omitted_expression_relations='CMP and FSC can resolve comparisons of time expressions when every intermediate stays in range and the possible values agree on the result.',
                legacy_timestamp_relations='A time/date tag or typed literal selects the temporal CMP/FSC profile. Scalar LINT tags in that profile use UTC nanoseconds and require a known value in LDT calendar range.',
                st_legacy_timestamps='Temporal ST copies, one-operation arithmetic assignments and direct relations support LINT timestamps as UTC nanoseconds in LDT range.',
                legacy_timestamp_sources='Temporal CPT and FAL accept scalar LINT source tags as LDT nanoseconds. A reached raw timestamp must be known and in calendar range.',
                legacy_timestamp_destination='A temporal tag or typed literal selects a scalar LINT destination for timestamp results stored as UTC nanoseconds in LDT range.',
                failures='Required unknowns, bounds, fractional ticks, range and later faults roll back the advance; FAL temporal errors do not use REAL ER/prefix retry',
                st_assignments='Same-family temporal scalar tags or typed literals with exact destination ticks and declared range',
                st_comparisons='Direct same-family temporal relations combine with Boolean, string and independently typed numeric relations in ST conditions and SFC transitions.',
                st_arithmetic='One + or - between temporal scalar tags or typed literals; exact destination ticks and declared range required',
                st_duration_signs='Unary + and - apply to one duration tag or typed duration literal. An omitted duration may propagate when every result fits exactly.',
                excluded='Arithmetic mixing temporal and numeric values, temporal multiplication/division/functions, date + date, duration - date, compound ST temporal arithmetic, FBD and native parity',
                native_runtime_parity=False)
