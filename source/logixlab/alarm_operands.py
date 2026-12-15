"""Access simulated alarm settings and sampled state from program logic."""
import math
import re
from dataclasses import replace
from operator import attrgetter

from . import alarm_set, numeric_storage
from .model import ModelError, coerce
from .tag_alarms import INITIAL_STATE, OPERATOR_CODES, PROGRAM_CODES, STATUS_BITS, Level, Rate


OWNER = alarm_set.OWNER_PATTERN
ALARM = re.compile(rf'({OWNER})\.@alarms\.([a-z_][a-z_0-9]*)\.([a-z_][a-z_0-9]*)', re.IGNORECASE)
SET = re.compile(rf'((?:{OWNER}|::this|\\this)\.@alarmset)\.([a-z_][a-z_0-9]*)', re.IGNORECASE)
FLAGS = {
    'inalarm': attrgetter('active'),
    'acked': attrgetter('acked'),
    'inalarmunack': lambda state: state.active and not state.acked,
    'suppressed': attrgetter('suppressed'),
    'shelved': lambda state: state.shelf_until is not None,
    'disabled': attrgetter('disabled'),
}
COUNTS = {
    'inalarmunackedcount': FLAGS['inalarmunack'],
    'inalarmackedcount': lambda state: state.active and state.acked,
    'normalunackedcount': lambda state: not state.active and not state.acked,
    'suppressedcount': FLAGS['suppressed'],
    'shelvedcount': FLAGS['shelved'],
    'disabledcount': FLAGS['disabled'],
    'hasunackedalarms': lambda state: not state.acked,
}
HIGHEST_ALARM = {'highestseverityalarmname': 'name', 'highestseverityalarmtype': 'kind'}
SETTINGS = {'limit': ('limit', 'REAL'), 'deadband': ('deadband', 'REAL'),
            'ondelay': ('on_delay', 'DINT'), 'offdelay': ('off_delay', 'DINT'),
            'shelveduration': ('shelve_duration', 'DINT'), 'maxshelveduration': ('max_shelve_duration', 'DINT'),
            'severity': ('severity', 'DINT'), 'infault': ('in_fault', 'BOOL'),
            'ackrequired': ('ack_required', 'BOOL'), 'latched': ('latched', 'BOOL'),
            'condition': ('predicate', 'BOOL')}
TIMESTAMPS = {
    'inalarmtime': 'in_alarm_time', 'acktime': 'ack_time', 'rettonormaltime': 'return_time',
    'alarmcountresettime': 'count_reset_time', 'shelvetime': 'shelve_time', 'unshelvetime': 'unshelve_time',
}


def is_operand(ref):
    return ALARM.fullmatch(ref) is not None or SET.fullmatch(ref) is not None


def scan_operand(text, pos):
    """Recognize a fixed alarm reference within a Structured Text expression."""
    for pattern in (ALARM, SET):
        match = pattern.match(text, pos)
        if match and (match.end() == len(text) or text[match.end()] not in '.['):
            return match
    return None


def read(engine, ref, scope, *, type_only=False):
    if engine.mode != 'project':
        raise ModelError('Alarm operands require scheduled project logic')
    if match := ALARM.fullmatch(ref):
        return individual(engine, *match.groups(), scope, type_only)
    if match := SET.fullmatch(ref):
        return rollup(engine, *match.groups(), scope, type_only)
    raise ModelError('Expected an alarm owner, name and attribute or an alarm set attribute')


def condition_at(engine, owner, name, scope):
    key = alarm_set.owner_path(engine.memory, owner, scope)
    identity = 'tag-alarm', key, name.casefold()
    condition = engine.tag_alarms.conditions.get(identity)
    if condition is None:
        raise ModelError(f'No modeled tag-based alarm {name} on {owner}')
    return identity, condition


def setting(condition, attribute):
    field, dtype = SETTINGS[attribute]
    if attribute == 'condition' and condition.kind != 'TRIP':
        raise ModelError('Alarm Condition requires a digital TRIP alarm')
    if attribute == 'limit' and isinstance(condition.predicate, Rate):
        return 'magnitude', dtype
    if dtype == 'REAL' and not isinstance(condition.predicate, Level):
        raise ModelError(f'Alarm {attribute} requires a supported numeric condition')
    return field, dtype


def individual(engine, owner, name, attribute, scope, type_only):
    identity, condition = condition_at(engine, owner, name, scope)
    attribute = attribute.casefold()
    if attribute == 'status' or attribute in STATUS_BITS:
        dtype = 'DINT' if attribute == 'status' else 'BOOL'
        if type_only:
            return dtype, None
        status = engine.last_timer.get(identity, INITIAL_STATE).status
        return dtype, status if dtype == 'DINT' else bool(status & STATUS_BITS[attribute])
    if attribute in TIMESTAMPS:
        if type_only:
            return 'LINT', None
        state = engine.last_timer.get(identity, INITIAL_STATE)
        return 'LINT', getattr(state.times, TIMESTAMPS[attribute])
    if attribute in PROGRAM_CODES:
        if type_only:
            return 'BOOL', None
        state = engine.last_timer.get(identity, INITIAL_STATE)
        return 'BOOL', PROGRAM_CODES[attribute] in state.program_bits
    if attribute in OPERATOR_CODES or attribute == 'opershelve':
        if type_only:
            return 'BOOL', None
        if attribute == 'opershelve':
            return 'BOOL', identity in engine.tag_alarms.pending_shelves
        state = engine.last_timer.get(identity, INITIAL_STATE)
        return 'BOOL', OPERATOR_CODES[attribute] in state.operator_requests
    if attribute in SETTINGS:
        field, dtype = setting(condition, attribute)
        if type_only:
            return dtype, None
        current = engine.last_timer.get(identity, INITIAL_STATE).configured or condition
        return dtype, getattr(current.predicate if dtype == 'REAL' else current, field)
    if attribute not in FLAGS and attribute not in ('alarmcount', 'used'):
        raise ModelError(f'Unsupported alarm attribute {attribute}')
    dtype = 'DINT' if attribute == 'alarmcount' else 'BOOL'
    if type_only:
        return dtype, None
    state = engine.last_timer.get(identity, INITIAL_STATE)
    if attribute == 'alarmcount':
        return dtype, state.count
    if attribute == 'used':
        return dtype, condition.used
    return dtype, FLAGS[attribute](state)


def destination(engine, ref, scope):
    if engine.mode != 'project':
        raise ModelError('Alarm operands require scheduled project logic')
    match = ALARM.fullmatch(ref)
    if match is None:
        raise ModelError('Alarm destination requires an individual writable attribute')
    owner, name, attribute = match.groups()
    attribute = attribute.casefold()
    if attribute not in SETTINGS and attribute not in PROGRAM_CODES:
        raise ModelError(f'Alarm attribute {attribute} is read-only or unsupported for writing')
    identity, condition = condition_at(engine, owner, name, scope)
    if attribute in PROGRAM_CODES:
        return identity, condition, attribute, 'BOOL'
    field, dtype = setting(condition, attribute)
    return identity, condition, field, dtype


def write(engine, ref, scope, value, *, source_type=None):
    identity, original, field, dtype = destination(engine, ref, scope)
    if dtype == 'BOOL':
        if type(value) is not bool and (type(value) is not int or value not in (0, 1)):
            raise ModelError('Alarm command requires BOOL or literal 0/1')
        value = bool(value)
        if field in PROGRAM_CODES:
            engine.tag_alarms.write_program_bit(identity, PROGRAM_CODES[field], value)
            return value
    else:
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ModelError('Alarm settings require a finite numeric value')
        if value < 0:
            if field in ('on_delay', 'off_delay'):
                raise ModelError('Alarm delays must be nonnegative')
            if field in ('shelve_duration', 'max_shelve_duration'):
                raise ModelError('Alarm shelf durations must be nonnegative')
        try:
            # Validate the requested range before an integer move can narrow it.
            checked = coerce(value, dtype)
            value = numeric_storage.convert(value, source_type, dtype) if source_type else checked
        except (OverflowError, ValueError) as error:
            raise ModelError(f'Alarm setting exceeds finite {dtype} range') from error
    state = engine.last_timer.get(identity, INITIAL_STATE)
    current = state.configured or original
    if dtype == 'REAL':
        updated = replace(current, predicate=replace(current.predicate, **{field: value}))
    else:
        updated = replace(current, **{field: value})
    if updated != current:
        engine.set_instruction_state(identity, replace(state, configured=updated))
    return value


def validate_coil(engine, ref, scope):
    if destination(engine, ref, scope)[3] != 'BOOL':
        raise ModelError('Alarm coil requires a writable Boolean attribute')


def execute_coil(engine, name, ref, scope, power):
    if name == 'OTE' or power:
        write(engine, ref, scope, power and name != 'OTU')
    return power


def rollup(engine, ref, attribute, scope, type_only):
    attribute = attribute.casefold()
    predicate = COUNTS.get(attribute)
    field = HIGHEST_ALARM.get(attribute)
    if predicate is None and field is None:
        raise ModelError(f'Unsupported alarm set attribute {attribute}')
    members = alarm_set.members(engine, ref, scope, rollup=True)
    boolean = attribute == 'hasunackedalarms'
    dtype = 'STRING' if field else 'BOOL' if boolean else 'DINT'
    if type_only:
        return dtype, None
    engine.budget -= len(members)
    if engine.budget < 0:
        raise ModelError('Alarm set read exceeds the advance budget')
    if field:
        return dtype, highest_alarm(engine, members, field)
    flags = (predicate(engine.last_timer.get(identity, INITIAL_STATE)) for identity in members)
    return dtype, any(flags) if boolean else sum(flags)


def highest_alarm(engine, members, field):
    highest = 0
    winner = None
    for identity in members:
        state = engine.last_timer.get(identity, INITIAL_STATE)
        if state.active and not state.suppressed and state.sampled_severity > highest:
            highest = state.sampled_severity
            winner = identity
    if winner is None:
        return ''
    condition = engine.tag_alarms.conditions[winner]
    return getattr(condition, field)[:engine.project.string_capacity('STRING')]
