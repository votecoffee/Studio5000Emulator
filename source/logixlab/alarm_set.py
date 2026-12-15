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
OWNER_PATTERN = r'[A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*|\[[0-9]+(?:,[0-9]+){0,2}\])*'
OWNER = re.compile(OWNER_PATTERN)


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


def members(engine, ref, scope, *, rollup=False):
    if not ref.casefold().endswith(SET_SUFFIX):
        raise ModelError('ASO requires an @AlarmSet reference')
    owner = ref[:-len(SET_SUFFIX)]
    memory = engine.memory
    alarms = engine.tag_alarms
    if scope not in memory.frames:
        if owner.casefold() == '::this':
            return alarms.controller_rollup if rollup else alarms.controller_members
        if owner.casefold() == '\\this':
            programs = alarms.program_rollup if rollup else alarms.program_members
            return programs.get(scope.casefold(), ())
    key = owner_path(memory, owner, scope)
    groups = alarms.owner_rollup if rollup else alarms.owner_members
    result = groups.get(key)
    if result is None:
        raise ModelError('No modeled tag-based alarm set for ' + owner)
    return result


def owner_path(memory, owner, scope):
    if scope in memory.frames:
        instance_key, instance_parts, _ = memory.resolve(scope.removeprefix('@AOI:'))
        if owner.casefold() == 'this':
            key, parts = instance_key, instance_parts
        elif OWNER.fullmatch(owner):
            key, parts, _ = memory.resolve(owner, scope)
            if key != instance_key or len(parts) <= len(instance_parts) or parts[:len(instance_parts)] != instance_parts:
                raise ModelError('An alarm operand in an Add-On Instruction requires its own or a nested instance')
        else:
            raise ModelError('An alarm operand in an Add-On Instruction requires THIS or a fixed nested instance')
    else:
        if not OWNER.fullmatch(owner):
            raise ModelError('An alarm operand requires a direct tag, fixed member or fixed array element')
        key, parts, _ = memory.resolve(owner, scope)
        if parts and owner.isidentifier():
            raise ModelError('An alarm operand requires a tag-owned alarm')
    if key is None or any(type(part) not in (int, str) for part in parts):
        raise ModelError('An alarm operand requires a tag-owned alarm')
    from .tag_alarms import member_suffix
    return key + member_suffix(parts).casefold()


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
