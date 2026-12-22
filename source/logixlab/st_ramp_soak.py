"""Bounded Ramp/Soak profile execution shared by ST and FBD."""
from .integer_math import CONTROLLERS
from .model import ModelError, coerce
from .real_math import real
from .st_accumulate import elapsed_ms
from .st_curves import array, overlaps
from .st_select import program_control

INSTRUCTIONS = frozenset(('RMPS',))
ARRAYS = ('RampValue', 'SoakValue', 'SoakTime')
PROGRAM_REQUESTS = ('ProgProgReq', 'ProgOperReq', 'ProgAutoReq', 'ProgManualReq', 'ProgHoldReq')
OPERATOR_REQUESTS = ('OperProgReq', 'OperOperReq', 'OperAutoReq', 'OperManualReq')
OUTPUTS = ('EnableOut', 'Out', 'CurrentSeg', 'SoakTimeLeft', 'GuarRampOn', 'GuarSoakOn',
           'ProgOper', 'Auto', 'Manual', 'Hold', 'Status')
FIELDS = {
    **dict.fromkeys(('EnableIn', 'PVFault', 'ManHoldAftInit', 'CyclicSingle', 'TimeRate',
                     'GuarRamp', 'GuarSoak', *PROGRAM_REQUESTS, *OPERATOR_REQUESTS,
                     'Initialize', 'ProgValueReset', *OUTPUTS), 'BOOL'),
    **dict.fromkeys(('PV', 'RampDeadband', 'SoakDeadband', 'OutProg', 'OutOper',
                     'SoakTimeProg', 'SoakTimeOper', 'Out', 'SoakTimeLeft'), 'REAL'),
    **dict.fromkeys(('NumberOfSegs', 'CurrentSegProg', 'CurrentSegOper', 'CurrentSeg', 'Status'), 'DINT'),
}
STATUS_ALIASES = {
    'InstructFault': 0, 'PVFaulted': 1, 'NumberOfSegsInv': 2,
    'RampDeadbandInv': 3, 'SoakDeadbandInv': 4, 'CurrSegProgInv': 5,
    'SoakTimeProgInv': 6, 'CurrSegOperInv': 7, 'SoakTimeOperInv': 8,
    'RampValueInv': 9, 'SoakTimeInv': 10,
}
STATUS_BITS = {name.lower(): bit for name, bit in STATUS_ALIASES.items()}


def default():
    return {name: name == 'EnableIn' if kind == 'BOOL' else
            0.0 if kind == 'REAL' else int(name == 'NumberOfSegs')
            for name, kind in FIELDS.items()}


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('RMPS requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 4:
        raise ModelError('RMPS requires a record and RampValue, SoakValue and SoakTime arrays')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    record = engine.memory.at(key, parts)
    if dtype != 'RAMP_SOAK' or not isinstance(record, dict) or set(record) != set(FIELDS):
        raise ModelError('RMPS requires one writable logical RAMP_SOAK record')
    if 'ramp_soak' in engine.project.udts:
        raise ModelError('Redefined RAMP_SOAK structures remain unqualified')
    bindings = [array(engine.memory, arg, scope, writable=False, requirement='RMPS requires') for arg in op.args[1:]]
    if any(overlaps((key, parts), binding) for binding in bindings):
        raise ModelError('RMPS record and table operands must not overlap')
    return key, parts, record, tuple(table for _, _, table in bindings)


def prescan(engine, op, scope):
    _, _, record, _ = validate(engine, op, scope)
    record.update(EnableIn=False, EnableOut=False)


def _profile_scan(record, state, row, elapsed, pv, ramp_band, soak_band):
    ramp, target, soak = row
    out = state['out']
    if out != target:
        state['left'] = soak
        if record['GuarRamp'] and abs(pv - out) > ramp_band:
            return True, False
        if record['TimeRate']:
            rate = abs(target - state['start']) / ramp if ramp else 0.0
            distance = rate * elapsed if ramp else abs(target - out)
        else:
            distance = ramp * elapsed
        error = target - out
        state['out'] = target if distance >= abs(error) else out + (distance if error > 0 else -distance)
        # The remaining soak is timed from the next reached scan.
        return False, False
    if record['GuarSoak'] and abs(pv - out) > soak_band:
        state['left'] = soak
        return False, True
    state['left'] = max(0.0, state['left'] - elapsed)
    return False, False


def _mirror(record, suffix, state):
    record['CurrentSeg' + suffix] = state['segment']
    record['SoakTime' + suffix] = real(state['left'])
    record['Out' + suffix] = real(state['out'])


def execute(engine, op, scope, *, check_destination=None):
    key, parts, record, tables = validate(engine, op, scope)
    identity = ('ST-RMPS', key, tuple(parts))
    previous = engine.last_timer.get(identity)
    now = engine.time_ms
    elapsed = elapsed_ms('RMPS', now, previous) / 60000
    state = dict(previous) if previous else dict(program=False, mode='manual', segment=0,
               out=real(record['Out']), left=0.0, start=0.0, complete=False, prog_auto=False)
    state['at'] = now

    def read(name):
        value = record[name]
        kind = FIELDS[name]
        if kind == 'BOOL' and type(value) is bool:
            return value
        if kind == 'DINT' and type(value) is int:
            return coerce(value, kind)
        if kind == 'REAL':
            return real(value)
        raise ModelError('RMPS ' + name + ' is unknown or has the wrong value type')

    status = 0

    def flag(name, condition):
        nonlocal status
        if condition:
            status |= 1 << STATUS_ALIASES[name]
        return condition

    count = read('NumberOfSegs')
    fault = flag('PVFaulted', read('PVFault'))
    valid_count = not flag('NumberOfSegsInv', not 1 <= count <= min(map(len, tables)))
    pv = read('PV')
    ramp_band, soak_band = read('RampDeadband'), read('SoakDeadband')
    flag('RampDeadbandInv', ramp_band < 0)
    flag('SoakDeadbandInv', soak_band < 0)

    reset_program = read('ProgValueReset')
    prog, oper, prog_auto, prog_manual, prog_hold = (
        (False,) * 5 if previous is None and reset_program else tuple(map(read, PROGRAM_REQUESTS)))
    op_prog, op_oper, op_auto, op_manual = (
        tuple(map(read, OPERATOR_REQUESTS)) if previous else (False,) * 4)
    program = program_control(state['program'], prog, oper, op_prog and not op_oper, op_oper)
    mode = state['mode']
    if program:
        if prog_hold:
            mode = 'hold'
        elif prog_manual:
            mode = 'manual'
        elif prog_auto and (not state['complete'] or not state['prog_auto']):
            mode = 'auto'
    elif op_manual or fault:
        mode = 'manual'
    elif op_auto:
        mode = 'auto'
    elif mode == 'hold':
        mode = 'manual'

    initialize = read('Initialize')
    cyclic = read('CyclicSingle')
    manual_hold = read('ManHoldAftInit')
    # Check BOOL inputs before using them in the ramp/soak solver.
    for name in ('GuarRamp', 'GuarSoak', 'TimeRate'):
        read(name)
    reset_segments = initialize and mode == 'manual'
    if check_destination is not None:
        check_destination(key, parts + ['Status'])
        check_destination(key, parts + ['CurrentSeg'])
        if reset_segments:
            check_destination(key, parts + ['CurrentSegProg'])
            check_destination(key, parts + ['CurrentSegOper'])
    if previous is None or reset_segments:
        initial_soak = real(tables[2][0])
        if initial_soak >= 0:
            record.update(SoakTimeProg=initial_soak, SoakTimeOper=initial_soak)
            state['left'] = initial_soak
        state['segment'] = 0
        if reset_segments:
            record.update(CurrentSegProg=0, CurrentSegOper=0)
            state['complete'] = False
            if manual_hold and program:
                mode = 'hold'
    if previous is None:
        state['start'] = state['out']

    suffix = 'Prog' if program else 'Oper'
    requested_segment = read('CurrentSeg' + suffix)
    requested_time = read('SoakTime' + suffix)
    check_manual = mode == 'manual'
    invalid_segment = check_manual and valid_count and flag(
        'CurrSeg' + suffix + 'Inv', not 0 <= requested_segment < count)
    invalid_time = check_manual and flag('SoakTime' + suffix + 'Inv', requested_time < 0)

    forced_stop = fault or not valid_count or invalid_segment or invalid_time
    if forced_stop:
        mode = 'hold' if program else 'manual'
    elif mode == 'manual':
        requested_out = read('Out' + suffix)
        if (requested_segment, requested_time, requested_out) != (
                state['segment'], real(state['left']), real(state['out'])):
            state['complete'] = False
        state.update(segment=requested_segment, left=requested_time, out=requested_out)
    ramp_wait = soak_wait = False
    if mode == 'auto':
        entering = previous is None or previous['mode'] != 'auto'
        if state['complete'] or state['segment'] >= count:
            state.update(segment=0, left=max(0.0, real(tables[2][0])),
                         start=state['out'], complete=False)
        if entering:
            elapsed = 0.0
            state['start'] = state['out']
        segment = state['segment']
        ramp, target, soak = (real(table[segment]) for table in tables)
        invalid_ramp = flag('RampValueInv', ramp < 0)
        invalid_soak = flag('SoakTimeInv', soak < 0)
        if invalid_ramp or invalid_soak:
            mode = 'hold' if program else 'manual'
            forced_stop = True
            state['left'] = max(0.0, state['left'])
        else:
            was_soaking = state['out'] == target
            ramp_wait, soak_wait = _profile_scan(record, state, (ramp, target, soak), elapsed, pv,
                                                 max(ramp_band, 0.0), max(soak_band, 0.0))
            if was_soaking and not soak_wait and state['left'] == 0:
                if segment + 1 < count or cyclic:
                    following = (segment + 1) % count
                    state.update(segment=following, start=state['out'],
                                 left=max(0.0, real(tables[2][following])))
                else:
                    state['complete'] = True
                    mode = 'hold' if program else 'manual'
                    forced_stop = True

    entered_manual = previous and previous['mode'] != 'manual' and mode == 'manual'
    if mode != 'manual' or program or (forced_stop and entered_manual):
        _mirror(record, 'Oper', state)
    if reset_program and (mode != 'manual' or not program or forced_stop):
        _mirror(record, 'Prog', state)
    for name in (*OPERATOR_REQUESTS, 'Initialize', *(PROGRAM_REQUESTS if reset_program else ())):
        record[name] = False
    state.update(program=program, mode=mode, prog_auto=prog_auto)
    record.update(EnableIn=True, EnableOut=True, Out=real(state['out']),
                  CurrentSeg=state['segment'], SoakTimeLeft=real(state['left']),
                  ProgOper=program, Auto=mode == 'auto', Manual=mode == 'manual', Hold=mode == 'hold',
                  GuarRampOn=ramp_wait, GuarSoakOn=soak_wait, Status=(status | 1) if status else 0)
    engine.set_instruction_state(identity, state)


def description():
    return dict(profile='v35-5580-rmps-software', instructions=['RMPS'], languages=['ST', 'FBD'],
                record=dict(FIELDS), native_runtime_parity=False,
                status_aliases={name:f'Status.{bit}' for name, bit in STATUS_ALIASES.items()},
                arrays=list(ARRAYS), timing='Elapsed simulated minutes drive time- or rate-based ramps and timed soaks')
