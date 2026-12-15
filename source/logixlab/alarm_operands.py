"""Read typed alarm attributes from the most recent simulated evaluation."""
import re
from operator import attrgetter

from . import alarm_set
from .model import ModelError
from .tag_alarms import INITIAL_STATE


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


def is_operand(ref):
    return ALARM.fullmatch(ref) is not None or SET.fullmatch(ref) is not None


def read(engine, ref, scope, *, type_only=False):
    if engine.mode != 'project':
        raise ModelError('Alarm operands require scheduled project logic')
    if match := ALARM.fullmatch(ref):
        return individual(engine, *match.groups(), scope, type_only)
    if match := SET.fullmatch(ref):
        return rollup(engine, *match.groups(), scope, type_only)
    raise ModelError('Expected an alarm owner, name and attribute or an alarm set attribute')


def individual(engine, owner, name, attribute, scope, type_only):
    key = alarm_set.owner_path(engine.memory, owner, scope)
    identity = 'tag-alarm', key, name.casefold()
    condition = engine.tag_alarms.conditions.get(identity)
    if condition is None:
        raise ModelError(f'No modeled tag-based alarm {name} on {owner}')
    attribute = attribute.casefold()
    if attribute not in FLAGS and attribute not in ('alarmcount', 'ackrequired', 'latched', 'used'):
        raise ModelError(f'Unsupported alarm attribute {attribute}')
    dtype = 'DINT' if attribute == 'alarmcount' else 'BOOL'
    if type_only:
        return dtype, None
    state = engine.last_timer.get(identity, INITIAL_STATE)
    if attribute == 'alarmcount':
        return dtype, state.count
    if attribute == 'ackrequired':
        return dtype, condition.ack_required
    if attribute in ('latched', 'used'):
        return dtype, getattr(condition, attribute)
    return dtype, FLAGS[attribute](state)


def rollup(engine, ref, attribute, scope, type_only):
    attribute = attribute.casefold()
    predicate = COUNTS.get(attribute)
    if predicate is None:
        raise ModelError(f'Unsupported alarm set attribute {attribute}')
    members = alarm_set.members(engine, ref, scope, rollup=True)
    boolean = attribute == 'hasunackedalarms'
    dtype = 'BOOL' if boolean else 'DINT'
    if type_only:
        return dtype, None
    engine.budget -= len(members)
    if engine.budget < 0:
        raise ModelError('Alarm set read exceeds the advance budget')
    flags = (predicate(engine.last_timer.get(identity, INITIAL_STATE)) for identity in members)
    return dtype, any(flags) if boolean else sum(flags)
