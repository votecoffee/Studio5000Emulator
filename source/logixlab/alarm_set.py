"""Alarm Set Operation for the tag-based alarm evaluator."""
import re

from .integer_math import CONTROLLERS
from .model import ModelError


TYPE = 'ALARM_SET_CONTROL'
FIELDS = dict.fromkeys(('EnableIn', 'EnableOut', 'LastState'), 'BOOL')
OPERATIONS = {0: 'Acknowledge', 1: 'Reset', 2: 'Enable', 3: 'Disable',
              4: 'Unshelve', 5: 'Suppress', 6: 'Unsuppress', 7: 'ResetAlarmCount'}
UNSHELVE = 4
SET_SUFFIX = '.@alarmset'
OWNER = re.compile(r'[A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*|\[[0-9]+(?:,[0-9]+){0,2}\])*')


def default():
    return dict.fromkeys(FIELDS, False)


def control(engine, ref, scope):
    key, parts, dtype = engine.memory.check_writable(ref, scope)
    fields = engine.memory.at(key, parts, mutable=False)
    if (dtype != TYPE or parts or TYPE.casefold() in engine.project.udts
            or engine.project.tags[key].tag_class != 'Standard' or not isinstance(fields, dict)
            or fields.keys() != FIELDS.keys()):
        raise ModelError('ASO requires a writable scalar ALARM_SET_CONTROL record')
    return key, parts, fields


def members(engine, ref, scope):
    if not ref.casefold().endswith(SET_SUFFIX):
        raise ModelError('ASO requires an @AlarmSet reference')
    owner = ref[:-len(SET_SUFFIX)]
    if owner.casefold() == '::this':
        return engine.tag_alarms.controller_members
    if owner.casefold() == '\\this':
        return engine.tag_alarms.program_members.get(scope.casefold(), ())
    if not OWNER.fullmatch(owner):
        raise ModelError('ASO requires a direct tag, fixed member, fixed array element or THIS alarm-set reference')
    key, parts, _ = engine.memory.resolve(owner, scope)
    if (key is None or (parts and owner.isidentifier())
            or any(type(part) not in (int, str) for part in parts)):
        raise ModelError('ASO requires a tag-owned alarm set')
    if parts:
        from .tag_alarms import member_suffix
        key += member_suffix(parts).casefold()
    result = engine.tag_alarms.owner_members.get(key)
    if result is None:
        raise ModelError('No modeled tag-based alarm set for ' + owner)
    return result


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('ASO requires the v35 ControlLogix 5580 software profile')
    if engine.mode != 'project' or scope in engine.memory.frames:
        raise ModelError('ASO requires scheduled Standard project logic outside Add-On Instructions')
    members(engine, op.args[0], scope)
    control(engine, op.args[1], scope)
    if not re.fullmatch(r'[0-7]', op.args[2]):
        raise ModelError('ASO operation requires an immediate decimal 0..7')


def execute(engine, op, scope, *, power=None):
    source, record, code = op.args
    key, parts, fields = control(engine, record, scope)
    enabled = fields['EnableIn'] if power is None else power
    previous = fields['LastState']
    if type(enabled) is not bool or type(previous) is not bool:
        raise ModelError('ASO enable and edge state must be known BOOL values')
    if enabled and not previous:
        engine.tag_alarms.enqueue(members(engine, source, scope), int(code))
    engine._store_record_fields(key, parts, fields,
                                dict(EnableIn=enabled, EnableOut=enabled, LastState=enabled))
    return enabled


def prescan(engine, op, scope):
    key, parts, fields = control(engine, op.args[1], scope)
    engine._store_record_fields(key, parts, fields, default())
