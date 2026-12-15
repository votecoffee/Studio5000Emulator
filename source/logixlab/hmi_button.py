"""Logical HMI button input for offline scans."""
from .integer_math import CONTROLLERS
from .model import ModelError

TYPE = 'HMIBC'
FIELDS = dict.fromkeys(('EnableIn', 'ProgFB', 'EnableOut', 'ButtonState', 'Out'), 'BOOL')
OUTPUTS = ('EnableOut', 'ButtonState', 'Out')
CHANGED_FIELDS = ('EnableIn', 'EnableOut', 'Out')


def default():
    return dict.fromkeys(FIELDS, False)


def from_native(data):
    parameters = data.find('HMIBCParameters')
    if (data.attrib != {'Format': TYPE} or len(data) != 1 or parameters is None
            or len(parameters) or (data.text or '').strip() or (parameters.text or '').strip()
            or parameters.attrib.keys() - {'EnableIn', 'ProgFB', 'BitIndex', 'TerminalCount'}):
        raise ModelError('HMIBC requires one HMIBCParameters record with documented attributes')
    record = default()
    for field in ('EnableIn', 'ProgFB'):
        value = parameters.get(field)
        if value not in ('false', 'true'):
            raise ModelError(f'HMIBC {field} requires a saved true or false value')
        record[field] = value == 'true'
    return record


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('HMIBC requires the v35 ControlLogix 5580 software profile')
    program = engine.project.programs.get(scope)
    if len(op.args) != 1 or scope in engine.memory.frames or (program and program['class'] != 'Standard'):
        raise ModelError('HMIBC requires one Standard controller or program tag outside an Add-On Instruction')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    if dtype != TYPE or parts or 'hmibc' in engine.project.udts:
        raise ModelError('HMIBC requires a writable scalar HMIBC record')
    record = engine.memory.at(key, parts, mutable=False)
    if not isinstance(record, dict) or record.keys() != FIELDS.keys():
        raise ModelError('HMIBC requires a complete logical HMIBC record')
    return key, parts, record


def execute(engine, op, scope, *, enabled=True):
    key, parts, record = validate(engine, op, scope)
    pressed = enabled and record['ButtonState']
    if type(pressed) is not bool:
        raise ModelError('HMIBC ButtonState is unknown or is not BOOL')
    engine._store_record_fields(key, parts, record, dict(EnableIn=enabled, EnableOut=enabled, Out=pressed))
    return pressed


def prescan(engine, op, scope):
    execute(engine, op, scope, enabled=False)


def description():
    return dict(instruction=TYPE, fields=FIELDS, languages=['RLL', 'ST', 'FBD'],
                input='ButtonState is supplied by the simulator tag interface',
                feedback='ProgFB is retained for observation', native_runtime_parity=False)
