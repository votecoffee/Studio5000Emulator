"""Bounded discrete device state and feedback simulation for ST and FBD."""
from .integer_math import CONTROLLERS
from .model import ModelError
from .real_math import real
from .st_select import program_control

TYPES = {'D2SD': 'DISCRETE_2STATE'}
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
STATUS_BITS = {name.lower(): bit for name, bit in STATUS_ALIASES.items()}


def default():
    values = {name: False for name in FIELDS}
    values.update(EnableIn=True, State0Perm=True, State1Perm=True, FaultTime=0.0, Status=0)
    return values


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('D2SD requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 1:
        raise ModelError('D2SD requires one DISCRETE_2STATE tag')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    obj = engine.memory.at(key, parts)
    if dtype != 'DISCRETE_2STATE' or not isinstance(obj, dict) or set(obj) != set(FIELDS):
        raise ModelError('D2SD requires one writable logical DISCRETE_2STATE record')
    if dtype.lower() in engine.project.udts:
        raise ModelError('Redefined DISCRETE_2STATE structures remain unqualified')
    return key, parts, obj


def prescan(engine, op, scope):
    _, _, obj = validate(engine, op, scope)
    obj.update(EnableIn=False, EnableOut=False)


def _command(read, previous, desired, program, hand, override, requests):
    if hand:
        return read('HandFB')
    if override:
        return read('OverrideState')
    req0, req1 = requests
    if program:
        target = desired
    elif req0 != req1:
        target = req1
    else:
        return previous
    if target == previous or read('State1Perm' if target else 'State0Perm'):
        return target
    return previous


def _feedback(read, command):
    suffix = 'State1' if command else 'State0'
    fb0, fb1 = read('FB0'), read('FB1')
    wanted0, wanted1 = read('FB0' + suffix), read('FB1' + suffix)
    return (fb0, fb1) == (wanted0, wanted1)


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


def execute(engine, op, scope):
    key, parts, obj = validate(engine, op, scope)
    identity = ('ST-DISCRETE-DEVICE', key, tuple(parts))
    state = engine.last_timer.get(identity)
    now = engine.time_ms

    def read(name):
        value = obj[name]
        if name == 'FaultTime' and type(value) in (int, float):
            return real(value)
        if type(value) is not bool:
            raise ModelError('D2SD ' + name + ' is unknown or has the wrong value type')
        return value

    first = state is None
    if first:
        state = dict(at=now, command=False, desired=False, program=False,
                     waiting=0, fault=False, override=False, hand=False, mode_alarm=False)
    elapsed = now - state['at']
    if elapsed < 0:
        raise ModelError('D2SD simulation clock moved backwards')
    auto_clear = read('ProgValueReset')
    prog, oper, override_req, hand_req = (
        (False,) * len(PROGRAM_REQUESTS) if first and auto_clear
        else tuple(read(name) for name in PROGRAM_REQUESTS))
    op_prog, op_oper, req0, req1 = (
        (False,) * len(OPERATOR_REQUESTS) if first
        else tuple(read(name) for name in OPERATOR_REQUESTS))
    program = program_control(state['program'], prog, oper, op_prog and not op_oper, op_oper)
    initialize_override = first and read('OverrideOnInit')
    fault_override = read('OverrideOnFault')
    hand = hand_req
    override = not hand and (override_req or initialize_override or (state['fault'] and fault_override))
    if initialize_override or ((state['override'] or state['hand']) and not (override or hand)):
        program = False

    desired = read('ProgCommand')
    command = _command(read, state['command'], desired, program, hand, override, (req0, req1))
    confirmed = _feedback(read, command)
    time = read('FaultTime')
    status = (3 if time < 0 else 0) | (5 if req0 and req1 else 0)
    duration_ms = max(time, 0) * 1000
    active, waiting = _fault(state, command, confirmed, duration_ms, elapsed)
    unlatch = read('FaultAlmUnLatch')
    fault = active or (state['fault'] and read('FaultAlarmLatch') and not unlatch)

    if fault and fault_override and not (override or hand):
        override = True
        override_command = read('OverrideState')
        if override_command != command:
            command = override_command
            confirmed = _feedback(read, command)
            waiting = None if confirmed or duration_ms == 0 else 0
    mode_alarm = (not first and not (program or hand or override) and desired != command
                  and (state['mode_alarm'] or desired != state['desired']))
    obj.update(EnableIn=True, EnableOut=True, CommandStatus=command,
               Out=command != read('OutReverse'), Device0State=confirmed and not command,
               Device1State=confirmed and command, FaultAlarm=fault, ModeAlarm=mode_alarm,
               ProgOper=program, Override=override, Hand=hand, Status=status,
               FaultAlmUnLatch=False)
    if time < 0:
        obj['FaultTime'] = 0.0
    obj.update(dict.fromkeys(OPERATOR_REQUESTS, False))
    if auto_clear:
        obj.update(dict.fromkeys(PROGRAM_REQUESTS, False))
    engine.set_instruction_state(identity, dict(at=now, command=command, desired=desired,
        program=program, waiting=waiting, fault=fault, override=override, hand=hand, mode_alarm=mode_alarm))


def description():
    return dict(profile='v35-5580-discrete-2-state-software', languages=['ST', 'FBD'],
                instructions=['D2SD'], record=dict(FIELDS),
                status_aliases={name:'Status.'+str(bit) for name,bit in STATUS_ALIASES.items()},
                command='Program and Operator control with entry permissives, Hand and Override, and reversible output',
                feedback='State flags require command and matching feedback pair. Timed mismatch and lost confirmation set FaultAlarm.',
                lifecycle='Run resets hidden history; skipped and disabled calls retain it; whole-advance rollback restores record and history',
                native_runtime_parity=False)
