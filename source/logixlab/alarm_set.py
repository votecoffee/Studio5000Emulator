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
    if (dtype != TYPE or (parts and scope not in engine.memory.frames) or TYPE.casefold() in engine.project.udts
            or engine.project.tags[key].tag_class != 'Standard' or not isinstance(fields, dict)
            or fields.keys() != FIELDS.keys()):
        raise ModelError('ASO requires a writable scalar ALARM_SET_CONTROL record')
    return key, parts, fields


def members(engine, ref, scope):
    if not ref.casefold().endswith(SET_SUFFIX):
        raise ModelError('ASO requires an @AlarmSet reference')
    owner = ref[:-len(SET_SUFFIX)]
    folded = owner.casefold()
    memory = engine.memory
    if scope in memory.frames:
        instance_key, instance_parts, _ = memory.resolve(scope.removeprefix('@AOI:'))
        if folded == 'this':
            key, parts = instance_key, instance_parts
        elif OWNER.fullmatch(owner):
            key, parts, _ = memory.resolve(owner, scope)
            if key != instance_key or len(parts) <= len(instance_parts) or parts[:len(instance_parts)] != instance_parts:
                raise ModelError('ASO in an Add-On Instruction requires its own alarm set or a nested instance')
        else:
            raise ModelError('ASO in an Add-On Instruction requires THIS or a fixed nested instance')
        return members_at(engine, owner, key, parts)
    if folded == '::this':
        return engine.tag_alarms.controller_members
    if folded == '\\this':
        return engine.tag_alarms.program_members.get(scope.casefold(), ())
    if not OWNER.fullmatch(owner):
        raise ModelError('ASO requires a direct tag, fixed member, fixed array element or THIS alarm-set reference')
    key, parts, _ = memory.resolve(owner, scope)
    if parts and owner.isidentifier():
        raise ModelError('ASO requires a tag-owned alarm set')
    return members_at(engine, owner, key, parts)


def members_at(engine, owner, key, parts):
    if key is None or any(type(part) not in (int, str) for part in parts):
        raise ModelError('ASO requires a tag-owned alarm set')
    from .tag_alarms import member_suffix
    result = engine.tag_alarms.owner_members.get(key + member_suffix(parts).casefold())
    if result is None:
        raise ModelError('No modeled tag-based alarm set for ' + owner)
    return result


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('ASO requires the v35 ControlLogix 5580 software profile')
    if engine.mode != 'project':
        raise ModelError('ASO requires scheduled Standard project logic')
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
