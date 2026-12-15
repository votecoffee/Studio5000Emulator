"""Offline evaluation of tag-owned L5X alarm conditions."""
import math
import re
from dataclasses import dataclass, replace

from .analog_conditions import level_condition
from .integer_math import CONTROLLERS
from .model import ModelError, UnknownValueError, coerce
from .real_math import SOURCE_TYPES
from . import alarm_set


PERIOD_MS = 500
MAX_COUNT = (1 << 31) - 1
NAME = r'[A-Za-z_][A-Za-z_0-9]*'
SELECTORS = rf'(?:\.(?:{NAME}|[0-9]+)|\[[0-9]+(?:,[0-9]+){{0,2}}\])*'
TRIP_EXPRESSION = re.compile(r'Input\s*(=|<>|!=)\s*(Limit|[01](?:\.0+)?)', re.IGNORECASE)
LEVEL_EXPRESSION = re.compile(r'Input\s*(>=|<=|>|<)\s*Limit', re.IGNORECASE)
LEVELS = frozenset(('HI', 'HIHI', 'LO', 'LOLO'))
REAL_DECIMAL = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
COMMANDS = (
    'ProgAck', 'OperAck', 'ProgReset', 'OperReset', 'ProgDisable', 'OperDisable',
    'ProgEnable', 'OperEnable', 'ProgSuppress', 'OperSuppress', 'ProgUnsuppress',
    'OperUnsuppress', 'ProgUnshelve', 'OperUnshelve', 'OperShelve', 'AlarmCountReset',
)


@dataclass(frozen=True)
class Level:
    limit: float
    deadband: float
    high: bool
    inclusive: bool

    def demand(self, value, *, active):
        return level_condition(value, self.limit, self.deadband if active else 0.0,
                               high=self.high, inclusive=self.inclusive)


@dataclass(frozen=True)
class Condition:
    owner: str
    name: str
    source: str
    scope: str
    used: bool
    kind: str
    predicate: bool | Level
    ack_required: bool
    latched: bool
    on_delay: int
    off_delay: int
    group_oper_excluded: bool

    @property
    def identity(self):
        return 'tag-alarm', self.owner.casefold(), self.name.casefold()


@dataclass(frozen=True)
class State:
    active: bool = False
    acked: bool = True
    count: int = 0
    pending_since: int | None = None
    sampled_at: int | None = None
    changed_at: int | None = None
    signal: bool | int | float | None = None
    disabled: bool = False
    suppressed: bool = False
    requests: frozenset[int] = frozenset()


INITIAL_STATE = State()


def boolean(node, field, default):
    raw = node.get(field, str(default)).lower()
    if raw not in ('true', 'false', '0', '1'):
        raise ModelError(f'{field} requires a Boolean value')
    return raw in ('true', '1')


def delay(node, field):
    raw = node.get(field, '0')
    if not re.fullmatch(r'[0-9]{1,10}', raw) or int(raw) > MAX_COUNT:
        raise ModelError(f'{field} requires a nonnegative DINT in milliseconds')
    return int(raw)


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
    limit = real_setting(node, 'Limit', '')
    deadband = real_setting(node, 'Deadband', '0')
    if deadband < 0.0:
        raise ModelError('Level Deadband must be nonnegative')
    return Level(limit, deadband, operator.startswith('>'), len(operator) == 2)


def read_condition(project, memory, owner, scope, node):
    if project.version != '35' or project.processor.upper() not in CONTROLLERS:
        raise ModelError('Requires a v35 ControlLogix 5580 software profile')
    if node.tag != 'AlarmCondition' or not re.fullmatch(NAME, node.get('Name', '')):
        raise ModelError('Expected a named AlarmCondition')
    kind = node.get('ConditionType')
    if (kind != 'TRIP' and kind not in LEVELS) or node.get('AlarmConditionDefinition'):
        raise ModelError('Only directly declared TRIP and level conditions are evaluated')
    if node.get('EvaluationGroup', '500 millisecond') != '500 millisecond':
        raise ModelError('Only the 500 millisecond evaluation group is supported')
    source = node.get('Input', '').strip()
    if source == '.':
        source = owner
    elif source.startswith('.'):
        source = owner + source
    if not re.fullmatch(re.escape(owner) + SELECTORS, source, re.IGNORECASE):
        raise ModelError('Alarm Input must select its owning tag or a fixed member, element or bit')
    key, parts, dtype = memory.resolve(source, scope)
    owner_key = f'Program:{scope}.{owner}'.casefold() if scope else owner.casefold()
    numeric = kind in LEVELS and dtype in SOURCE_TYPES
    if (key != owner_key or (dtype != 'BOOL' and not numeric)
            or (not any(isinstance(part, tuple) for part in parts)
                and isinstance(memory.at(key, parts, mutable=False), list))):
        raise ModelError(f'{kind} Input requires a supported scalar BOOL, integer bit or numeric value')
    predicate = read_level(node) if numeric else trip_polarity(node)
    if any(boolean(node, command, False) for command in COMMANDS):
        raise ModelError('Saved alarm commands are outside this profile')
    if boolean(node, 'InFault', False):
        raise ModelError('Saved alarm input fault is outside this profile')
    display_owner = project.tags[key].key
    excluded = boolean(node, 'GroupOperExcluded', False) or not boolean(node, 'AlarmSetOperIncluded', True)
    return Condition(display_owner, node.get('Name'), source, scope, boolean(node, 'Used', True),
                     kind, predicate, boolean(node, 'AckRequired', True), boolean(node, 'Latched', False),
                     delay(node, 'DelayOn'), delay(node, 'DelayOff'), excluded)


def load(project, controller):
    memory = None
    conditions, issues = [], []
    for definition in controller.findall('./AlarmDefinitions/*'):
        issues.append(dict(owner=definition.get('Name', 'AlarmDefinitions'), name='Alarm definition',
                           reason='Inherited alarm definitions are outside this profile'))
    containers = [(controller, '')] + [(program, program.get('Name', ''))
                                        for program in controller.findall('./Programs/Program')]
    for container, scope in containers:
        for tag in container.findall('./Tags/Tag'):
            owner = tag.get('Name', '')
            nodes = tag.findall('./AlarmConditions/AlarmCondition')
            if not nodes:
                continue
            if memory is None:
                # Read initial storage without making a second copy of project tags.
                from .model import Memory
                memory = Memory(project, _borrow_initial_values=True)
            seen = set()
            duplicates = set()
            for node in nodes:
                name = node.get('Name', '').casefold()
                if name in seen:
                    duplicates.add(name)
                seen.add(name)
            for node in nodes:
                name = node.get('Name', '')
                location = f'{scope}/{owner}' if scope else owner
                try:
                    if name.casefold() in duplicates:
                        raise ModelError('Duplicate alarm name on the owning tag')
                    if (tag.get('TagType', 'Base') != 'Base' or tag.get('Class', 'Standard') != 'Standard'
                            or container.get('Class', 'Standard') != 'Standard'):
                        raise ModelError('Requires a Standard base tag')
                    conditions.append(read_condition(project, memory, owner, scope, node))
                except ModelError as error:
                    issues.append(dict(owner=location, name=name, reason=str(error)))
    return tuple(conditions), tuple(issues)


def evaluate_signal(condition, current, now, signal, *, reset):
    if current.disabled:
        return replace(current, active=False, pending_since=None,
                       changed_at=now if current.active else current.changed_at)
    if signal is None:
        return replace(current, pending_since=None)
    demand = (condition.predicate.demand(signal, active=current.active and not condition.latched)
              if isinstance(condition.predicate, Level) else signal == condition.predicate)
    if reset and current.active and condition.latched and not demand:
        return replace(current, active=False, pending_since=None, changed_at=now)
    if current.active == demand or current.active and condition.latched:
        return replace(current, pending_since=None)
    since = now if current.pending_since is None else current.pending_since
    delay_ms = condition.on_delay if demand else condition.off_delay
    if now - since < delay_ms:
        return replace(current, pending_since=since)
    return replace(current, active=demand, pending_since=None, changed_at=now,
                   acked=(not condition.ack_required or current.suppressed) if demand else current.acked,
                   count=min(MAX_COUNT, current.count + int(demand)))


def sample(condition, previous, now, signal):
    requests = previous.requests
    current = replace(previous, sampled_at=now, signal=signal, requests=frozenset(),
                      disabled=(previous.disabled or 3 in requests) and 2 not in requests,
                      suppressed=(previous.suppressed or 5 in requests) and 6 not in requests)
    current = evaluate_signal(condition, current, now, signal, reset=1 in requests)
    if previous.suppressed and not current.suppressed and current.active and condition.ack_required:
        current = replace(current, acked=False)
    if 0 in requests or 7 in requests:
        current = replace(current, acked=current.acked or 0 in requests,
                          count=0 if 7 in requests else current.count)
    return current


class TagAlarms:
    def __init__(self, engine):
        self.engine = engine
        self.active_conditions = tuple(condition for condition in engine.project.tag_alarm_conditions
                                       if engine.mode == 'project' and condition.used)
        self.owner_members = {condition.owner.casefold(): [] for condition in engine.project.tag_alarm_conditions}
        self.controller_members = []
        self.program_members = {}
        for condition in self.active_conditions:
            if condition.group_oper_excluded:
                continue
            identity = condition.identity
            self.owner_members[condition.owner.casefold()].append(identity)
            self.controller_members.append(identity)
            if condition.scope:
                self.program_members.setdefault(condition.scope.casefold(), []).append(identity)

    def enqueue(self, members, code):
        self.engine.budget -= len(members)
        if self.engine.budget < 0:
            raise ModelError('ASO exceeds the advance budget')
        opposite = {2: 3, 3: 2, 5: 6, 6: 5}.get(code)
        for identity in members:
            previous = self.engine.last_timer.get(identity, INITIAL_STATE)
            requests = (previous.requests - {opposite}) | {code}
            self.engine.set_instruction_state(identity, replace(previous, requests=requests))

    def advance_through(self, start, end, before_sample):
        if not self.active_conditions:
            return
        engine = self.engine
        for due in range((start // PERIOD_MS + 1) * PERIOD_MS, end + 1, PERIOD_MS):
            before_sample(due)
            engine.budget -= len(self.active_conditions)
            if engine.budget < 0:
                raise ModelError('Tag-based alarm evaluation exceeds the advance budget')
            for condition in self.active_conditions:
                try:
                    signal = engine.memory.read(condition.source, condition.scope, mutable=False)
                except UnknownValueError:
                    signal = None
                if isinstance(signal, float) and not math.isfinite(signal):
                    signal = None
                old = engine.last_timer.get(condition.identity, INITIAL_STATE)
                engine.set_instruction_state(condition.identity, sample(condition, old, due, signal))

    def state(self):
        rows = []
        for condition in self.engine.project.tag_alarm_conditions:
            state = self.engine.last_timer.get(condition.identity, INITIAL_STATE)
            rows.append({
                'owner': condition.owner, 'name': condition.name, 'kind': condition.kind, 'used': condition.used,
                'in_alarm': state.active, 'acked': state.acked, 'alarm_count': state.count,
                'disabled': state.disabled, 'suppressed': state.suppressed,
                'sampled_at_ms': state.sampled_at, 'changed_at_ms': state.changed_at, 'input': state.signal,
            })
        return rows

    def description(self):
        return dict(period_ms=PERIOD_MS, conditions=len(self.engine.project.tag_alarm_conditions),
                    evaluated=len(self.active_conditions), unsupported=self.engine.project.tag_alarm_issues,
                    alarm_set_operations=alarm_set.OPERATIONS)
