"""Offline evaluation of direct and inherited tag-based L5X alarms."""
import math
import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import groupby, product

from .analog_conditions import RocSample, level_condition, roc_conditions, sample_roc
from .integer_math import CONTROLLERS
from .ladder_alarm import MAX_LINT, _shelf_deadline
from .model import ModelError, UnknownValueError, coerce, dimensions
from .numeric_copy import static_reference
from .real_math import SOURCE_TYPES
from . import alarm_messages, alarm_set


PERIOD_MS = 500
HISTORY_LIMIT = 256
MAX_COUNT = (1 << 31) - 1
NAME = r'[A-Za-z_][A-Za-z_0-9]*'
SELECTORS = rf'(?:\.(?:{NAME}|[0-9]+)|\[[0-9]+(?:,[0-9]+){{0,2}}\])*'
ASSOCIATED_FIELDS = tuple(f'AssocTag{slot}' for slot in range(1, 5))
ASSOCIATED_TYPES = SOURCE_TYPES | {'BOOL', 'LINT'}
ELEMENT = re.compile(r'\[([0-9]{1,6}(?:,[0-9]{1,6}){0,2})\]')
TRIP_EXPRESSION = re.compile(r'Input\s*(=|<>|!=)\s*(Limit|[01](?:\.0+)?)', re.IGNORECASE)
LEVEL_EXPRESSION = re.compile(r'Input\s*(>=|<=|>|<)\s*Limit', re.IGNORECASE)
LEVELS = frozenset(('HI', 'HIHI', 'LO', 'LOLO'))
DEVIATIONS = {'DEV_HI': ('>=', '+'), 'DEV_LO': ('<=', '-')}
RATES = {'ROC_POS': '>=', 'ROC_NEG': '<='}
DEVIATION_EXPRESSION = re.compile(r'Input\s*(>=|<=)\s*TargetTag\s*([+-])\s*Limit', re.IGNORECASE)
REAL_DECIMAL = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
COMMANDS = (
    'ProgAck', 'OperAck', 'ProgReset', 'OperReset', 'ProgDisable', 'OperDisable',
    'ProgEnable', 'OperEnable', 'ProgSuppress', 'OperSuppress', 'ProgUnsuppress',
    'OperUnsuppress', 'ProgUnshelve', 'OperUnshelve', 'OperShelve', 'AlarmCountReset',
)
# Codes are shared with ASO. Ack and Reset consume a rising edge; the
# remaining program bits participate in each evaluation while asserted.
PROGRAM_CODES = {
    'progack': 0, 'progreset': 1, 'progenable': 2, 'progdisable': 3,
    'progunshelve': alarm_set.UNSHELVE, 'progsuppress': 5, 'progunsuppress': 6,
}
OPERATOR_CODES = {
    'operack': 0, 'operreset': 1, 'operenable': 2, 'operdisable': 3,
    'operunshelve': alarm_set.UNSHELVE, 'opersuppress': 5, 'operunsuppress': 6,
    'alarmcountreset': 7,
}
EDGE_COMMANDS = frozenset((0, 1))
STATUS_BITS = {
    'alarmfault': 1, 'infaulted': 2, 'severityinv': 4, 'limitinv': 8,
    'deadbandinv': 16, 'overflow': 32,
}
DIAGNOSTIC_LABELS = {
    'infaulted': 'Input fault',
    'severityinv': 'Invalid severity',
    'limitinv': 'Invalid rate limit',
    'deadbandinv': 'Invalid deadband',
    'overflow': 'Overflow',
}


@dataclass(frozen=True)
class Level:
    limit: float
    deadband: float
    high: bool
    inclusive: bool

    def demand(self, value, *, active, target=None):
        # Compare the difference so integer tag deltas retain their precision.
        if target is not None:
            value -= target
        limit = -self.limit if target is not None and not self.high else self.limit
        return level_condition(value, limit, max(0.0, self.deadband) if active else 0.0,
                               high=self.high, inclusive=self.inclusive)


@dataclass(frozen=True)
class Rate:
    magnitude: float
    increasing: bool

    def demand(self, rate):
        positive, negative = roc_conditions(rate, self.magnitude, self.magnitude)
        return positive if self.increasing else negative


@dataclass(frozen=True)
class AssociatedTag:
    slot: int
    ref: str
    dtype: str | None = None
    problem: str = ''


@dataclass(frozen=True)
class AlarmMetadata:
    alarm_class: str
    hmi_group: str
    messages: tuple[tuple[str, str], ...]

    def record(self):
        return {'alarm_class': self.alarm_class, 'hmi_group': self.hmi_group,
                'messages': [{'language': language, 'text': text} for language, text in self.messages]}


@dataclass(frozen=True)
class Condition:
    owner: str
    name: str
    source: str
    scope: str
    used: bool
    kind: str
    predicate: bool | Level | Rate
    ack_required: bool
    latched: bool
    on_delay: int
    off_delay: int
    group_oper_excluded: bool
    target: str | None = None
    shelve_duration: int = 0
    max_shelve_duration: int = 0
    group_rollup_excluded: bool = False
    severity: int = 500
    in_fault: bool = False
    associated_tags: tuple[AssociatedTag, ...] = ()
    metadata: AlarmMetadata | None = None

    @property
    def identity(self):
        return 'tag-alarm', self.owner.casefold(), self.name.casefold()

    @property
    def effective_severity(self):
        return min(1000, max(1, self.severity))

    @property
    def shelve_minutes(self):
        return min(self.shelve_duration, self.max_shelve_duration)


@dataclass(frozen=True)
class AlarmTimes:
    in_alarm_time: int = 0
    ack_time: int = 0
    return_time: int = 0
    count_reset_time: int = 0
    shelve_time: int = 0
    unshelve_time: int = 0


@dataclass(frozen=True)
class State:
    active: bool = False
    acked: bool = True
    count: int = 0
    pending_since: int | None = None
    sampled_at: int | None = None
    changed_at: int | None = None
    signal: bool | int | float | None = None
    target: int | float | None = None
    rate: float | None = None
    rate_sample: RocSample | None = None
    disabled: bool = False
    suppressed: bool = False
    shelf_until: int | None = None
    requests: frozenset[int] = frozenset()
    configured: Condition | None = None
    program_bits: frozenset[int] = frozenset()
    program_edges: frozenset[int] = frozenset()
    operator_requests: frozenset[int] = frozenset()
    detected_at: int = 0
    times: AlarmTimes = AlarmTimes()
    status: int = 0
    sampled_severity: int = 0


INITIAL_STATE = State()


def boolean(node, field, default):
    raw = node.get(field, str(default)).lower()
    if raw not in ('true', 'false', '0', '1'):
        raise ModelError(f'{field} requires a Boolean value')
    return raw in ('true', '1')


def nonnegative_dint(node, field):
    raw = node.get(field, '0')
    if not re.fullmatch(r'[0-9]{1,10}', raw) or int(raw) > MAX_COUNT:
        raise ModelError(f'{field} requires a nonnegative DINT')
    return int(raw)


def read_severity(node):
    raw = node.get('Severity', '500')
    if not re.fullmatch(r'[+-]?[0-9]{1,10}', raw):
        raise ModelError('Severity requires a DINT')
    return coerce(int(raw), 'DINT')


def real_setting(node, field, default):
    raw = node.get(field, default).strip()
    try:
        if REAL_DECIMAL.fullmatch(raw) is None:
            raise ValueError(raw)
        return coerce(float(raw), 'REAL')
    except (ValueError, ModelError, OverflowError) as error:
        raise ModelError(f'{field} requires a finite REAL decimal') from error


def trip_polarity(node):
    expression = TRIP_EXPRESSION.fullmatch(node.get('Expression', '').strip())
    if expression is None:
        raise ModelError('TRIP Expression requires Input = 0, Input = 1 or the corresponding inequality')
    operator, operand = expression.groups()
    if operand.casefold() == 'limit':
        operand = node.get('Limit', '').strip()
    if not re.fullmatch(r'[01](?:\.0+)?', operand):
        raise ModelError('TRIP Limit requires zero or one')
    return (operand[0] == '1') == (operator == '=')


def read_level(node):
    expression = LEVEL_EXPRESSION.fullmatch(node.get('Expression', '').strip())
    if expression is None:
        raise ModelError('Level Expression requires Input compared with Limit using >, >=, < or <=')
    operator = expression.group(1)
    return numeric_predicate(node, high=operator.startswith('>'), inclusive=len(operator) == 2)


def numeric_predicate(node, *, high, inclusive):
    limit = real_setting(node, 'Limit', '')
    deadband = real_setting(node, 'Deadband', '0')
    return Level(limit, deadband, high, inclusive)


def read_deviation(node, kind, memory, owner, scope):
    expression = DEVIATION_EXPRESSION.fullmatch(node.get('Expression', '').strip())
    if expression is None or expression.groups() != DEVIATIONS[kind]:
        raise ModelError(f'{kind} requires its TargetTag and Limit expression')
    target = node.get('TargetTag', '').strip()
    if target.startswith('.'):
        target = owner + target
    if not re.fullmatch(rf'{NAME}{SELECTORS}', target, re.IGNORECASE):
        raise ModelError(f'{kind} TargetTag requires a fixed numeric tag, member or element')
    if not static_reference(memory, target, scope, follow_aliases=True):
        raise ModelError(f'{kind} TargetTag requires fixed storage in scope')
    key, parts, dtype = memory.resolve(target, scope)
    tag = memory.project.tags.get(key)
    if (tag is None or tag.tag_class != 'Standard' or tag.scope not in ('', scope)
            or dtype not in SOURCE_TYPES or isinstance(memory.at(key, parts, mutable=False), list)):
        raise ModelError(f'{kind} TargetTag requires a scalar SINT, INT, DINT or REAL in scope')
    return numeric_predicate(node, high=kind == 'DEV_HI', inclusive=True), target


def read_rate(node, kind):
    expression = LEVEL_EXPRESSION.fullmatch(node.get('Expression', '').strip())
    if expression is None or expression.group(1) != RATES[kind]:
        raise ModelError(f'{kind} requires Input {RATES[kind]} Limit')
    limit = real_setting(node, 'Limit', '')
    if real_setting(node, 'Deadband', '0') != 0.0:
        raise ModelError('Rate-of-change Deadband must be zero in this profile')
    # Normalize falling limits represented as magnitudes or signed slopes.
    return Rate(abs(limit) if kind == 'ROC_NEG' else limit, increasing=kind == 'ROC_POS')


def associated_tags(memory, node, owner, scope, *, inherited):
    tags = []
    for slot, field in enumerate(ASSOCIATED_FIELDS, 1):
        ref = node.get(field, '').strip()
        if not ref:
            continue
        if ref.startswith('.'):
            ref = owner + ref
        elif inherited:
            tags.append(AssociatedTag(slot, ref, problem='Expected a member of the alarm definition data type'))
            continue
        try:
            if not static_reference(memory, ref, scope, follow_aliases=True):
                raise ModelError('Expected a fixed associated tag reference')
            key, parts, dtype = memory.resolve(ref, scope)
            tag = memory.project.tags[key]
            if tag.tag_class != 'Standard' or tag.scope not in ('', scope):
                raise ModelError('Associated tag must be in the controller or alarm program scope')
            if (dtype not in ASSOCIATED_TYPES and memory.project.string_capacity(dtype) is None
                    or not any(isinstance(part, tuple) for part in parts)
                    and isinstance(memory.at(key, parts, mutable=False), list)):
                raise ModelError('Associated tag must be a supported scalar or string')
            tags.append(AssociatedTag(slot, ref, dtype))
        except ModelError as error:
            tags.append(AssociatedTag(slot, ref, problem=str(error)))
    return tuple(tags)


def alarm_metadata(instance, definition):
    configs = [node.find('AlarmConfig') for node in (instance, definition) if node is not None]
    configs = [config for config in configs if config is not None]
    if not configs:
        return None

    def setting(name):
        for config in configs:
            element = config.find(name)
            if element is not None:
                return element
        return None

    def text(element):
        return ''.join(element.itertext()).strip() if element is not None else ''

    container = setting('Messages')
    messages = () if container is None else tuple(
        (entry.get('Lang', ''), text(entry))
        for entry in container.findall("./Message[@Type='CAM']/Text")
    )
    return AlarmMetadata(text(setting('AlarmClass')), text(setting('HMIGroup')), messages)


def read_condition(project, memory, tag_name, scope, node, *, suffix='', inherited=False, metadata=None):
    if project.version != '35' or project.processor.upper() not in CONTROLLERS:
        raise ModelError('Requires a v35 ControlLogix 5580 software profile')
    if not re.fullmatch(NAME, node.get('Name', '')):
        raise ModelError('Expected a named AlarmCondition')
    kind = node.get('ConditionType')
    if kind != 'TRIP' and kind not in LEVELS and kind not in DEVIATIONS and kind not in RATES:
        raise ModelError('Only TRIP, level, deviation and rate conditions are evaluated')
    if node.get('EvaluationGroup', '500 millisecond') != '500 millisecond':
        raise ModelError('Only the 500 millisecond evaluation group is supported')
    owner = tag_name + suffix
    source = node.get('Input', '').strip()
    if source == '.':
        source = owner
    elif source.startswith('.'):
        source = owner + source
    if not re.fullmatch(re.escape(owner) + SELECTORS, source, re.IGNORECASE):
        raise ModelError('Alarm Input must select its owning tag or a fixed member, element or bit')
    key, parts, dtype = memory.resolve(source, scope)
    owner_key = f'Program:{scope}.{tag_name}'.casefold() if scope else tag_name.casefold()
    numeric = dtype in SOURCE_TYPES and kind != 'TRIP'
    boolean_input = dtype == 'BOOL' and (kind == 'TRIP' or kind in LEVELS)
    if (key != owner_key or not (numeric or boolean_input)
            or (not any(isinstance(part, tuple) for part in parts)
                and isinstance(memory.at(key, parts, mutable=False), list))):
        raise ModelError(f'{kind} Input requires a supported scalar BOOL, integer bit or numeric value')
    target = None
    if kind in DEVIATIONS:
        predicate, target = read_deviation(node, kind, memory, owner, scope)
    elif kind in RATES:
        predicate = read_rate(node, kind)
    else:
        predicate = read_level(node) if numeric else trip_polarity(node)
    if any(boolean(node, command, False) for command in COMMANDS):
        raise ModelError('Saved alarm commands are outside this profile')
    display_owner = project.tags[key].key + suffix
    excluded = boolean(node, 'GroupOperExcluded', False) or not boolean(node, 'AlarmSetOperIncluded', True)
    rollup_excluded = boolean(node, 'GroupRollupExcluded', False) or not boolean(node, 'AlarmSetRollupIncluded', True)
    return Condition(display_owner, node.get('Name'), source, scope, boolean(node, 'Used', True),
                     kind, predicate, boolean(node, 'AckRequired', True), boolean(node, 'Latched', False),
                     nonnegative_dint(node, 'DelayOn'), nonnegative_dint(node, 'DelayOff'),
                     excluded, target=target, shelve_duration=nonnegative_dint(node, 'ShelveDuration'),
                     max_shelve_duration=nonnegative_dint(node, 'MaxShelveDuration'),
                     group_rollup_excluded=rollup_excluded, severity=read_severity(node),
                     in_fault=boolean(node, 'InFault', False),
                     associated_tags=associated_tags(memory, node, owner, scope, inherited=inherited),
                     metadata=metadata)


def index_definitions(controller, issues):
    by_type = {}
    for group in controller.findall('./AlarmDefinitions/*'):
        dtype = group.get('Name', '')
        if group.tag != 'DataTypeAlarmDefinition' or not re.fullmatch(NAME, dtype):
            issues.append(dict(owner=dtype or 'AlarmDefinitions', name='Alarm definition',
                               reason='Expected a named DataTypeAlarmDefinition'))
            continue
        members = by_type.setdefault(dtype.casefold(), {})
        for definition in group:
            name = definition.get('Name', '')
            if definition.tag != 'MemberAlarmDefinition' or not re.fullmatch(NAME, name):
                issues.append(dict(owner=dtype, name=name, reason='Expected a named MemberAlarmDefinition'))
                continue
            matches = members.setdefault(name.casefold(), [])
            matches.append(definition)
            if len(matches) == 2:
                issues.append(dict(owner=dtype, name=name, reason='Duplicate alarm definition on the data type'))
    return by_type


def bind_definition(dtype, instance, matches):
    if not matches:
        raise ModelError('AlarmConditionDefinition does not match a definition on the owning data type')
    if len(matches) != 1:
        raise ModelError('Ambiguous alarm definition on the owning data type')
    definition = matches[0]
    name = definition.get('Name')
    if instance is not None and name.casefold() != instance.get('Name', '').casefold():
        raise ModelError('Inherited alarm name must match its definition')
    attributes = dict(definition.attrib)
    if instance is not None:
        attributes.update(instance.attrib)
    # Rebase fields owned by the definition. Saved instance settings such as
    # Limit and DelayOn are copies that can differ between instances.
    for field in ('Name', 'Input', 'ConditionType', 'Expression', 'TargetTag', *ASSOCIATED_FIELDS):
        attributes[field] = definition.get(field, '')
    for field in ('Input', 'TargetTag', *ASSOCIATED_FIELDS):
        reference = attributes[field].strip()
        attributes[field] = reference[len(dtype):] if reference.casefold().startswith(dtype + '.') else reference
    if not re.fullmatch(rf'\.{NAME}(?:\.(?:{NAME}|[0-9]+))*', attributes['Input']):
        raise ModelError('Alarm definition Input requires a fixed scalar member of the owning data type')
    required = boolean(definition, 'Required', False)
    used = boolean(instance, 'Used', False) if instance is not None else False
    attributes['Used'] = str(required or used)
    return attributes


def element_suffix(indices):
    return '[' + ','.join(map(str, indices)) + ']'


def member_suffix(parts):
    """Render fixed storage selectors in the same form as alarm owner paths."""
    return ''.join(element_suffix(run) if kind is int else ''.join('.' + name for name in run)
                   for kind, run in groupby(parts, type))


def alarm_set_paths(owner):
    # A containing record or array includes the sets of its descendants.
    offset = owner.index('.') + 1 if owner.startswith('program:') else 0
    yield owner
    for separator in re.finditer(r'[.\[]', owner[offset:]):
        yield owner[:offset + separator.start()]


def nested_schema(project, definitions):
    # Follow only types that own an alarm or contain another relevant type.
    parents = defaultdict(set)
    for dtype, schema in project.udts.items():
        for member in schema.findall('Members/Member'):
            parents[member.get('DataType', '').casefold()].add(dtype)
    relevant = set(definitions)
    pending = list(relevant)
    while pending:
        new = parents[pending.pop()] - relevant
        relevant.update(new)
        pending.extend(new)
    return {dtype: [member for member in schema.findall('Members/Member')
                    if member.get('DataType', '').casefold() in relevant]
            for dtype, schema in project.udts.items() if dtype in relevant}


def alarm_owners(dtype, shape, suffix, definitions, schema, parents=()):
    if dtype in parents:
        return
    children = schema.get(dtype, ())
    if dtype not in definitions and not children:
        return
    elements = (suffix + element_suffix(indices)
                for indices in product(*(range(size) for size in shape))) if shape else (suffix,)
    for path in elements:
        if dtype in definitions:
            yield path, dtype
        for member in children:
            yield from alarm_owners(member.get('DataType').casefold(), dimensions(member.get('Dimension', '')),
                                    path + '.' + member.get('Name'), definitions, schema, (*parents, dtype))


def instance_owner(owner, node, owners, definitions):
    ref = node.get('Input', '').strip()
    if ref.casefold().startswith((owner.casefold() + '[', owner.casefold() + '.')):
        ref = ref[len(owner):]
    ref = ref.removeprefix('.') if ref.startswith('.[') else ref
    ref = ELEMENT.sub(lambda match: element_suffix(map(int, match[1].split(','))), ref.casefold())
    link = node.get('AlarmConditionDefinition').casefold()
    # A scalar owner may omit Input or save an ordinary member (possibly a bit).
    scalar_input = not ref or re.fullmatch(rf'\.?{NAME}(?:\.[0-9]+)?', ref) is not None
    nearest = None
    while '.' in ref:
        ref = ref.rpartition('.')[0]
        if ref in owners:
            if nearest is None:
                nearest = ref
            if link in definitions[owners[ref][1]]:
                return ref
    if nearest is not None:
        return nearest
    if '' in owners and scalar_input:
        return ''
    raise ModelError('Saved inherited alarm Input does not identify an owning instance within its bounds')


def alarm_entries(tag, definitions, schema, location, issues):
    by_owner = defaultdict(list)
    dtype = tag.get('DataType', '').casefold()
    try:
        owners = {path.casefold(): (path, owner_type) for path, owner_type in
                  alarm_owners(dtype, dimensions(tag.get('Dimensions', '')), '', definitions, schema)}
    except ModelError as error:
        issues.append(dict(owner=location, name='Alarm definitions', reason=str(error)))
        owners = {}
    for node in tag.findall('./AlarmConditions/AlarmCondition'):
        name = node.get('Name', '')
        link = node.get('AlarmConditionDefinition', '').casefold()
        try:
            path = instance_owner(tag.get('Name', ''), node, owners, definitions) if link and owners else ''
            by_owner[path].append((name, node, link))
        except ModelError as error:
            issues.append(dict(owner=location, name=name, reason=str(error)))
    if '' not in owners and '' in by_owner:
        yield '', dtype, by_owner['']
    for key, (path, owner_type) in owners.items():
        entries = by_owner.get(key, [])
        linked = {link for _, _, link in entries}
        entries.extend((members[0].get('Name'), None, name)
                       for name, members in definitions[owner_type].items() if name not in linked)
        yield path, owner_type, entries


def load(project, controller):
    memory = None
    conditions, issues = [], []
    definitions = index_definitions(controller, issues)
    schema = nested_schema(project, definitions) if definitions else {}
    containers = [(controller, '')] + [(program, program.get('Name', ''))
                                        for program in controller.findall('./Programs/Program')]
    for container, scope in containers:
        for tag in container.findall('./Tags/Tag'):
            owner = tag.get('Name', '')
            direct = tag.findall('./AlarmConditions/AlarmCondition')
            eligible = (tag.get('TagType', 'Base') == 'Base' and not tag.get('AliasFor')
                        and tag.get('Class', 'Standard') == 'Standard'
                        and tag.get('Usage') != 'InOut' and container.get('Class', 'Standard') == 'Standard')
            dtype = tag.get('DataType', '').casefold()
            if not direct and not (eligible and (dtype in definitions or dtype in schema)):
                continue
            location = f'{scope}/{owner}' if scope else owner
            if memory is None:
                # Read initial storage without making a second copy of project tags.
                from .model import Memory
                memory = Memory(project, _borrow_initial_values=True)
            for suffix, owner_type, entries in alarm_entries(tag, definitions if eligible else {},
                                                            schema if eligible else {}, location, issues):
                counts = Counter(name.casefold() for name, _, _ in entries)
                for name, node, link in entries:
                    try:
                        if counts[name.casefold()] > 1:
                            raise ModelError('Duplicate alarm name on the owning tag')
                        if not eligible:
                            raise ModelError('Requires a Standard base tag')
                        matches = definitions.get(owner_type, {}).get(link)
                        attributes = bind_definition(owner_type, node, matches) if link else node.attrib
                        conditions.append(read_condition(project, memory, owner, scope, attributes,
                                                         suffix=suffix, inherited=bool(link),
                                                         metadata=alarm_metadata(node, matches[0] if link else None)))
                    except ModelError as error:
                        issues.append(dict(owner=location + suffix, name=name, reason=str(error)))
    return tuple(conditions), tuple(issues)


def demand_for(condition, current):
    predicate = condition.predicate
    if current.signal is None or (condition.target is not None and current.target is None):
        return None
    if isinstance(predicate, Rate):
        return None if current.rate is None else predicate.demand(current.rate)
    if isinstance(predicate, Level):
        return predicate.demand(current.signal, active=current.active and not condition.latched,
                                target=current.target)
    return current.signal == predicate


def alarm_status(condition, rate_sample, previous_rate):
    predicate = condition.predicate
    faulted = condition.in_fault
    severity_invalid = not 1 <= condition.severity <= 1000
    limit_invalid = isinstance(predicate, Rate) and predicate.magnitude < 0.0
    deadband_invalid = isinstance(predicate, Level) and predicate.deadband < 0.0
    overflow = rate_sample is not None and previous_rate is not None and rate_sample.rate is None
    flags = (faulted, severity_invalid, limit_invalid, deadband_invalid, overflow)
    return int(any(flags)) | sum(1 << bit for bit, flag in enumerate(flags, 1) if flag)


def evaluate_signal(condition, current, now, *, reset, timestamp):
    if current.disabled:
        return replace(current, active=False, pending_since=None, detected_at=0,
                       changed_at=now if current.active else current.changed_at)
    demand = demand_for(condition, current)
    if demand is None:
        return replace(current, pending_since=None, detected_at=0)
    if reset and current.active and condition.latched and not demand:
        return replace(current, active=False, pending_since=None, changed_at=now, detected_at=0)
    if current.active == demand or current.active and condition.latched:
        return replace(current, pending_since=None, detected_at=0)
    since = now if current.pending_since is None else current.pending_since
    detected_at = (timestamp() if current.pending_since is None else current.detected_at) if demand else 0
    delay_ms = condition.on_delay if demand else condition.off_delay
    if now - since < delay_ms:
        return replace(current, pending_since=since, detected_at=detected_at)
    acked = current.acked
    if demand and current.shelf_until is None:
        acked = not condition.ack_required or current.suppressed
    return replace(current, active=demand, pending_since=None, changed_at=now, acked=acked, detected_at=0,
                   times=replace(current.times, in_alarm_time=detected_at) if demand else current.times,
                   count=min(MAX_COUNT, current.count + int(demand)))


def sample(condition, previous, now, signal, target=None, *, shelve=False, timestamp):
    requests = (previous.requests | previous.operator_requests | previous.program_edges
                | (previous.program_bits - EDGE_COMMANDS))
    minutes = condition.shelve_minutes if shelve else 0
    deadline = _shelf_deadline(
        now, previous.shelf_until, minutes=minutes or None,
        cancel=alarm_set.UNSHELVE in requests,
    )
    current = replace(previous, sampled_at=now, signal=signal, target=target,
                      requests=frozenset(), operator_requests=frozenset(), program_edges=frozenset(),
                      shelf_until=deadline,
                      disabled=(previous.disabled or 3 in requests) and 2 not in requests,
                      suppressed=(previous.suppressed or 5 in requests) and 6 not in requests)
    if condition.kind in RATES:
        prior = previous.rate_sample
        rate_sample = None if signal is None or current.disabled else sample_roc(prior, PERIOD_MS / 1000, signal, now)
        rate = rate_sample.rate if rate_sample is not None and prior is not None else None
        current = replace(current, rate=rate, rate_sample=rate_sample)
    current = replace(current, status=alarm_status(condition, current.rate_sample, previous.rate_sample),
                      sampled_severity=condition.effective_severity)
    current = evaluate_signal(condition, current, now, reset=1 in requests, timestamp=timestamp)
    was_masked = previous.suppressed or previous.shelf_until is not None
    unmasked = was_masked and not current.suppressed and current.shelf_until is None
    if unmasked and current.active and condition.ack_required:
        current = replace(current, acked=False)
    acknowledge = not current.acked and (0 in requests or not condition.ack_required)
    if acknowledge or 7 in requests:
        current = replace(current, acked=current.acked or acknowledge,
                          count=0 if 7 in requests else current.count)
    times = {}
    if current.active and not previous.active and not condition.ack_required:
        times['ack_time'] = current.times.in_alarm_time
    elif acknowledge:
        times['ack_time'] = timestamp()
    if previous.active and not current.active:
        times['return_time'] = timestamp()
    if 7 in requests:
        times['count_reset_time'] = timestamp()
    if minutes and deadline is not None:
        stamp = timestamp()
        times['shelve_time'] = stamp
        times['unshelve_time'] = coerce(stamp + (deadline - now) * 1000, 'LINT')
    elif previous.shelf_until is not None and alarm_set.UNSHELVE in requests:
        times['unshelve_time'] = timestamp()
    return replace(current, times=replace(current.times, **times)) if times else current


def sampled_value(memory, ref, scope):
    try:
        value = memory.read(ref, scope, mutable=False)
    except UnknownValueError:
        return None
    return None if isinstance(value, float) and not math.isfinite(value) else value


def event_changes(previous, current):
    changes = []
    for field, set_label, clear_label in (
        ('active', 'In alarm', 'Returned to normal'),
        ('acked', 'Acknowledged', 'Unacknowledged'),
        ('disabled', 'Disabled', 'Enabled'),
        ('suppressed', 'Suppressed', 'Unsuppressed'),
    ):
        value = getattr(current, field)
        if value != getattr(previous, field):
            changes.append(set_label if value else clear_label)
    if previous.shelf_until != current.shelf_until:
        if current.shelf_until is None:
            changes.append('Unshelved')
        else:
            changes.append('Shelved' if previous.shelf_until is None else 'Reshelved')
    if previous.count and not current.count:
        changes.append('Count reset')
    changed_status = previous.status ^ current.status
    if changed_status:
        for field, label in DIAGNOSTIC_LABELS.items():
            mask = STATUS_BITS[field]
            if changed_status & mask:
                changes.append(label if current.status & mask else label + ' cleared')
    return changes


def associated_snapshot(memory, tag, scope):
    row = {'slot': tag.slot, 'tag': tag.ref, 'type': tag.dtype, 'value': None}
    if tag.problem:
        return {**row, 'problem': tag.problem}
    try:
        if memory.project.string_capacity(tag.dtype) is not None:
            row['value'] = memory.string(tag.ref, scope)
        else:
            value = sampled_value(memory, tag.ref, scope)
            row['value'] = str(value) if tag.dtype == 'LINT' and value is not None else value
    except ModelError as error:
        row['problem'] = str(error)
    return row


def event_record(memory, condition, previous, state, changes):
    record = {
        'ms': state.sampled_at, 'owner': condition.owner, 'name': condition.name, 'changes': changes,
        'kind': condition.kind, 'input_tag': condition.source, 'input': state.signal,
        'severity': state.sampled_severity,
        'status_before': previous.status, 'status': state.status,
    }
    predicate = condition.predicate
    if isinstance(predicate, Level):
        record['limit'] = predicate.limit
        if condition.target is not None:
            record.update(target_tag=condition.target, target=state.target)
    elif isinstance(predicate, Rate):
        record.update(limit=max(0.0, predicate.magnitude), rate=state.rate)
    else:
        record['trip_value'] = predicate
    if condition.associated_tags:
        record['associated_tags'] = [associated_snapshot(memory, tag, condition.scope)
                                     for tag in condition.associated_tags]
    if condition.metadata is not None:
        record.update(condition.metadata.record())
        for message in record['messages']:
            rendered = alarm_messages.render(message['text'], record)
            if rendered != message['text']:
                message['rendered_text'] = rendered
    return record


class TagAlarms:
    def __init__(self, engine):
        self.engine = engine
        self.active_conditions = tuple(condition for condition in engine.project.tag_alarm_conditions
                                       if engine.mode == 'project' and condition.used)
        self.pending_shelves = set()
        self.history = deque(maxlen=HISTORY_LIMIT)
        self.conditions = {condition.identity: condition for condition in engine.project.tag_alarm_conditions}
        self.owner_members = {}
        self.controller_members = []
        self.program_members = {}
        self.owner_rollup = {}
        self.controller_rollup = []
        self.program_rollup = {}
        for condition in engine.project.tag_alarm_conditions:
            identity = condition.identity
            enabled = engine.mode == 'project' and condition.used
            eligible = enabled and not condition.group_oper_excluded
            counted = enabled and not condition.group_rollup_excluded
            for path in alarm_set_paths(condition.owner.casefold()):
                members = self.owner_members.setdefault(path, [])
                rollup = self.owner_rollup.setdefault(path, [])
                if eligible:
                    members.append(identity)
                if counted:
                    rollup.append(identity)
            if eligible:
                self.controller_members.append(identity)
                if condition.scope:
                    self.program_members.setdefault(condition.scope.casefold(), []).append(identity)
            if counted:
                self.controller_rollup.append(identity)
                if condition.scope:
                    self.program_rollup.setdefault(condition.scope.casefold(), []).append(identity)

    def request_shelve(self, owner, name):
        condition = self.operator_condition(owner, name)
        state = self.engine.last_timer.get(condition.identity, INITIAL_STATE)
        if not (state.configured or condition).shelve_minutes:
            raise ModelError('Shelving requires a used alarm with a configured duration')
        self.engine.set_instruction_flag(self.pending_shelves, condition.identity, True)

    def request_operator(self, owner, name, command):
        if not isinstance(command, str) or command.casefold() not in OPERATOR_CODES:
            raise ModelError('Unsupported tag alarm operator command')
        identity = self.operator_condition(owner, name).identity
        state = self.engine.last_timer.get(identity, INITIAL_STATE)
        requests = state.operator_requests | {OPERATOR_CODES[command.casefold()]}
        self.engine.set_instruction_state(identity, replace(state, operator_requests=requests))

    def operator_condition(self, owner, name):
        if not isinstance(owner, str) or not isinstance(name, str):
            raise ModelError('Specify the owning tag and alarm condition')
        condition = self.conditions.get(('tag-alarm', owner.casefold(), name.casefold()))
        if self.engine.mode != 'project' or condition is None or not condition.used:
            raise ModelError('Operator commands require a used alarm in scheduled project logic')
        return condition

    @staticmethod
    def preserve_on_prescan(history):
        return {key: value for key, value in history.items()
                if isinstance(key, tuple) and key and key[0] == 'tag-alarm'}

    def enqueue(self, members, code):
        self.engine.budget -= len(members)
        if self.engine.budget < 0:
            raise ModelError('ASO exceeds the advance budget')
        opposite = {2: 3, 3: 2, 5: 6, 6: 5}.get(code)
        for identity in members:
            previous = self.engine.last_timer.get(identity, INITIAL_STATE)
            requests = (previous.requests - {opposite}) | {code}
            self.engine.set_instruction_state(identity, replace(previous, requests=requests))

    def write_program_bit(self, identity, code, value):
        previous = self.engine.last_timer.get(identity, INITIAL_STATE)
        if value == (code in previous.program_bits):
            return
        if value:
            bits = previous.program_bits | {code}
            edges = previous.program_edges | {code} if code in EDGE_COMMANDS else previous.program_edges
        else:
            bits = previous.program_bits - {code}
            edges = previous.program_edges
        self.engine.set_instruction_state(identity, replace(previous, program_bits=bits, program_edges=edges))

    def timestamp(self):
        stamp = self.engine.wall_time()
        if type(stamp) is not int or not 0 <= stamp <= MAX_LINT:
            raise ModelError('Tag alarm event requires a nonnegative LINT WallClockTime timestamp')
        return stamp

    def advance_through(self, start, end, before_sample, events):
        if not self.active_conditions:
            return
        engine = self.engine
        for due in range((start // PERIOD_MS + 1) * PERIOD_MS, end + 1, PERIOD_MS):
            before_sample(due)
            engine.budget -= len(self.active_conditions)
            if engine.budget < 0:
                raise ModelError('Tag-based alarm evaluation exceeds the advance budget')
            timestamp = lru_cache(maxsize=1)(self.timestamp)
            for condition in self.active_conditions:
                signal = sampled_value(engine.memory, condition.source, condition.scope)
                target = (sampled_value(engine.memory, condition.target, condition.scope)
                          if condition.target is not None else None)
                old = engine.last_timer.get(condition.identity, INITIAL_STATE)
                shelve = condition.identity in self.pending_shelves
                configured = old.configured or condition
                updated = sample(configured, old, due, signal, target, shelve=shelve, timestamp=timestamp)
                engine.set_instruction_state(condition.identity, updated)
                if changes := event_changes(old, updated):
                    events.append(event_record(engine.memory, configured, old, updated, changes))
                if shelve:
                    engine.set_instruction_flag(self.pending_shelves, condition.identity, False)

    def state(self):
        rows = []
        for condition in self.engine.project.tag_alarm_conditions:
            state = self.engine.last_timer.get(condition.identity, INITIAL_STATE)
            configured = state.configured or condition
            rows.append({
                'owner': condition.owner, 'name': condition.name, 'kind': condition.kind, 'used': condition.used,
                **(condition.metadata.record() if condition.metadata is not None else {}),
                'in_alarm': state.active, 'acked': state.acked, 'alarm_count': state.count,
                'disabled': state.disabled, 'suppressed': state.suppressed,
                'status': state.status, 'severity': configured.severity,
                'diagnostics': [label for field, label in DIAGNOSTIC_LABELS.items()
                                if state.status & STATUS_BITS[field]] if state.status else [],
                'effective_severity': configured.effective_severity,
                'shelved_until_ms': state.shelf_until,
                'shelve_minutes': configured.shelve_minutes if condition.used and self.engine.mode == 'project' else 0,
                'shelve_pending': condition.identity in self.pending_shelves,
                'operator_pending': [name for name, code in OPERATOR_CODES.items()
                                     if code in state.operator_requests],
                'latched': configured.latched,
                'sampled_at_ms': state.sampled_at, 'changed_at_ms': state.changed_at, 'input': state.signal,
                **({'target_tag': condition.target, 'target': state.target} if condition.target is not None else {}),
                **({'rate': state.rate} if condition.kind in RATES else {}),
            })
        return rows

    def description(self):
        return dict(period_ms=PERIOD_MS, conditions=len(self.engine.project.tag_alarm_conditions),
                    evaluated=len(self.active_conditions), unsupported=self.engine.project.tag_alarm_issues,
                    alarm_set_operations=alarm_set.OPERATIONS)
