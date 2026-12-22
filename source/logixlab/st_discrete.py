"""Bounded discrete device state and feedback simulation for ST and FBD."""
from .integer_math import CONTROLLERS
from .model import ModelError, coerce
from .real_math import real
from .st_select import program_control

TYPES = {'D2SD': 'DISCRETE_2STATE', 'D3SD': 'DISCRETE_3STATE'}
INSTRUCTIONS = frozenset(TYPES)
PROGRAM_REQUESTS = ('ProgProgReq', 'ProgOperReq', 'ProgOverrideReq', 'ProgHandReq')
OPERATOR_REQUESTS = ('OperProgReq', 'OperOperReq', 'Oper0Req', 'Oper1Req')
OUTPUTS = ('EnableOut', 'Out', 'Device0State', 'Device1State', 'CommandStatus',
           'FaultAlarm', 'ModeAlarm', 'ProgOper', 'Override', 'Hand', 'Status')
FIELDS = {
    **dict.fromkeys(('EnableIn', 'ProgCommand', 'State0Perm', 'State1Perm',
                     'FB0', 'FB1', 'HandFB', 'FaultAlarmLatch', 'FaultAlmUnLatch',
                     'OverrideOnInit', 'OverrideOnFault', 'OverrideState', 'OutReverse',
                     'FB0State0', 'FB0State1', 'FB1State0', 'FB1State1',
                     *PROGRAM_REQUESTS, *OPERATOR_REQUESTS, 'ProgValueReset', *OUTPUTS), 'BOOL'),
    'FaultTime': 'REAL',
    'Status': 'DINT',
}
STATUS_ALIASES = {'InstructFault': 0, 'FaultTimeInv': 1, 'OperReqInv': 2}


POSITIONS = range(3)
D3_PROGRAM = tuple(f'Prog{i}Command' for i in POSITIONS)
D3_HAND = tuple(f'HandFB{i}' for i in POSITIONS)
D3_OPERATOR = (*OPERATOR_REQUESTS, 'Oper2Req')
D3_OUTPUTS = ('EnableOut', *(f'Out{i}' for i in POSITIONS),
              *(f'Device{i}State' for i in POSITIONS),
              *(f'Command{i}Status' for i in POSITIONS),
              'FaultAlarm', 'ModeAlarm', 'ProgOper', 'Override', 'Hand', 'Status')
D3_FIELDS = {
    **{name: kind for name, kind in FIELDS.items() if name not in
       ('ProgCommand', 'HandFB', 'OutReverse', 'Out', 'CommandStatus')},
    **dict.fromkeys((*D3_PROGRAM, *D3_HAND, 'Oper2Req', 'State2Perm', *D3_OUTPUTS), 'BOOL'),
    **dict.fromkeys((f'FB{i}' for i in range(4)), 'BOOL'),
    **dict.fromkeys((f'FB{i}State{j}' for i in range(4) for j in POSITIONS), 'BOOL'),
    **dict.fromkeys((f'Out{i}State{j}' for i in POSITIONS for j in POSITIONS), 'BOOL'),
    'OverrideState': 'DINT',
    'Status': 'DINT',
}
SCHEMAS = {'DISCRETE_2STATE': FIELDS, 'DISCRETE_3STATE': D3_FIELDS}
OUTPUT_PINS = {'DISCRETE_2STATE': OUTPUTS, 'DISCRETE_3STATE': D3_OUTPUTS}
RECORD_STATUS_ALIASES = {
    'DISCRETE_2STATE': STATUS_ALIASES,
    'DISCRETE_3STATE': {'InstructFault': 0, 'FaultTimeInv': 1, 'OverrideStateInv': 2,
                        'ProgCommandInv': 3, 'OperReqInv': 4, 'HandCommandInv': 5},
}
RECORD_STATUS_BITS = {dtype: {name.lower(): bit for name, bit in aliases.items()}
                      for dtype, aliases in RECORD_STATUS_ALIASES.items()}


def default(dtype='DISCRETE_2STATE'):
    values = {name: {'BOOL': False, 'REAL': 0.0, 'DINT': 0}[kind]
              for name, kind in SCHEMAS[dtype].items()}
    values.update(EnableIn=True, State0Perm=True, State1Perm=True)
    if dtype == 'DISCRETE_3STATE':
        values['State2Perm'] = True
    return values


def validate(engine, op, scope):
    expected = TYPES[op.name]
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError(op.name+' requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 1:
        raise ModelError(op.name+' requires one '+expected+' tag')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    obj = engine.memory.at(key, parts)
    if dtype != expected or not isinstance(obj, dict) or set(obj) != set(SCHEMAS[expected]):
        raise ModelError(op.name+' requires one writable logical '+expected+' record')
    if dtype.lower() in engine.project.udts:
        raise ModelError('Redefined '+dtype+' structures remain unqualified')
    return key, parts, obj


def prescan(engine, op, scope):
    _, _, obj = validate(engine, op, scope)
    obj.update(EnableIn=False, EnableOut=False)


def _one_hot(requests):
    count = sum(requests)
    return (requests.index(True) if count == 1 else None), count > 1


def _command(read, previous, target, bypass=False):
    if target is None:
        return previous
    if bypass or target == previous or read(f'State{int(target)}Perm'):
        return target
    return previous


def _feedback(read, command, count):
    suffix = f'State{int(command)}'
    feedback = tuple(read(f'FB{i}') for i in range(count))
    expected = tuple(read(f'FB{i}' + suffix) for i in range(count))
    return feedback == expected


def _fault(previous, command, confirmed, duration_ms, elapsed):
    if confirmed or duration_ms == 0:
        return False, None
    if command != previous['command']:
        return False, 0
    waiting = previous['waiting']
    if waiting is None:
        return True, None
    waiting += elapsed
    return (True, None) if waiting >= duration_ms else (False, waiting)


def execute(engine, op, scope, *, check_destination=None):
    key, parts, obj = validate(engine, op, scope)
    dtype = TYPES[op.name]
    fields = SCHEMAS[dtype]
    three_state = op.name == 'D3SD'
    operator_requests = D3_OPERATOR if three_state else OPERATOR_REQUESTS
    feedback_count = 4 if three_state else 2
    identity = ('ST-DISCRETE-DEVICE', key, tuple(parts))
    state = engine.last_timer.get(identity)
    now = engine.time_ms

    def read(name):
        value = obj[name]
        kind = fields[name]
        expected = {'REAL': (int, float), 'DINT': (int,), 'BOOL': (bool,)}[kind]
        if type(value) not in expected:
            raise ModelError(op.name+' '+name+' is unknown or has the wrong value type')
        if kind == 'REAL':
            return real(value)
        if kind == 'DINT':
            return coerce(value, kind)
        return value

    first = state is None
    if first:
        state = dict(at=now, command=0, desired=(False,)*3 if three_state else False,
                     program=False, waiting=0, fault=False, override=False, hand=False, mode_alarm=False)
    elapsed = now - state['at']
    if elapsed < 0:
        raise ModelError('D2SD simulation clock moved backwards')
    auto_clear = read('ProgValueReset')
    prog, oper, override_req, hand_req = (
        (False,) * len(PROGRAM_REQUESTS) if first and auto_clear
        else tuple(read(name) for name in PROGRAM_REQUESTS))
    op_prog, op_oper, *requests = (
        (False,) * len(operator_requests) if first
        else tuple(read(name) for name in operator_requests))
    program = program_control(state['program'], prog, oper, op_prog and not op_oper, op_oper)
    initialize_override = first and read('OverrideOnInit')
    fault_override = read('OverrideOnFault')
    hand = hand_req
    override = not hand and (override_req or initialize_override or (state['fault'] and fault_override))
    operator_target, operator_conflict = _one_hot(requests)
    desired = tuple(read(name) for name in D3_PROGRAM) if three_state else read('ProgCommand')
    program_target, program_conflict = _one_hot(desired) if three_state else (desired, False)
    hand_target, hand_conflict = _one_hot(tuple(read(name) for name in D3_HAND)) if three_state else (
        read('HandFB') if hand else None, False)
    override_target = read('OverrideState') if three_state or override else None
    override_invalid = three_state and override_target not in POSITIONS
    blocked_override = override and override_invalid
    override = override and not blocked_override
    if initialize_override or ((state['override'] or state['hand']) and not (override or hand)):
        program = False
    if hand:
        target = hand_target
    elif blocked_override:
        target = None
    elif override:
        target = override_target
    else:
        target = program_target if program else operator_target
    command = _command(read, state['command'], target, hand or override)
    confirmed = _feedback(read, command, feedback_count)
    time = read('FaultTime')
    if three_state:
        issues = (time < 0, override_invalid, program_conflict, operator_conflict, hand_conflict)
        status = sum(1 << bit for bit, invalid in enumerate(issues, start=1) if invalid)
        if status:
            status |= 1
    else:
        status = (3 if time < 0 else 0) | (5 if operator_conflict else 0)
    duration_ms = max(time, 0) * 1000
    active, waiting = _fault(state, command, confirmed, duration_ms, elapsed)
    unlatch = read('FaultAlmUnLatch')
    fault = active or (state['fault'] and read('FaultAlarmLatch') and not unlatch)

    if fault and fault_override and not (override or hand or override_invalid):
        override = True
        override_command = override_target if three_state else read('OverrideState')
        if override_command != command:
            command = override_command
            confirmed = _feedback(read, command, feedback_count)
            waiting = None if confirmed or duration_ms == 0 else 0
    if check_destination is not None:
        check_destination(key, parts + ['Status'])
    if three_state:
        selected = tuple(command == i for i in POSITIONS)
        mismatch = desired != selected
        changed = any(before != after and after != bit
                      for before, after, bit in zip(state['desired'], desired, selected, strict=True))
        for i, active in enumerate(selected):
            obj[f'Command{i}Status'] = active
            obj[f'Device{i}State'] = active and confirmed
            obj[f'Out{i}'] = read(f'Out{i}State{command}')
    else:
        mismatch = desired != command
        changed = desired != state['desired']
        obj.update(CommandStatus=bool(command), Out=bool(command) != read('OutReverse'),
                   Device0State=confirmed and not command, Device1State=confirmed and bool(command))
    mode_alarm = (not first and not (program or hand or override) and mismatch
                  and (state['mode_alarm'] or changed))
    obj.update(EnableIn=True, EnableOut=True, FaultAlarm=fault, ModeAlarm=mode_alarm,
               ProgOper=program, Override=override, Hand=hand, Status=status, FaultAlmUnLatch=False)
    if time < 0:
        obj['FaultTime'] = 0.0
    obj.update(dict.fromkeys(operator_requests, False))
    if auto_clear:
        obj.update(dict.fromkeys(PROGRAM_REQUESTS, False))
    engine.set_instruction_state(identity, dict(at=now, command=command, desired=desired,
        program=program, waiting=waiting, fault=fault, override=override, hand=hand, mode_alarm=mode_alarm))


def description():
    return dict(profile='v35-5580-discrete-device-software', languages=['ST', 'FBD'],
                instructions=sorted(INSTRUCTIONS), records=SCHEMAS,
                status_aliases={dtype: {name:'Status.'+str(bit) for name,bit in aliases.items()}
                                for dtype,aliases in RECORD_STATUS_ALIASES.items()},
                command='Program and Operator with entry permissives; Hand and Override; D3SD uses one-hot requests and a configurable output map',
                feedback='State flags require command and matching feedback; timed mismatch and lost confirmation set FaultAlarm',
                lifecycle='Run resets hidden history; skipped and disabled calls retain it; whole-advance rollback restores record and history',
                native_runtime_parity=False)
