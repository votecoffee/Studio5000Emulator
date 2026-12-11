"""Coordinated control of one simulated process variable with three CVs."""
from dataclasses import dataclass

from .integer_math import CONTROLLERS, bit_value
from .model import ModelError
from .process_control import clamp, requested_mode, select_owner
from .process_model import DELAY_SAMPLES, delayed_prediction, inverse_response, lag, retain_model
from .real_math import real
from .st_accumulate import MAX_REAL, _interval

INSTRUCTIONS = frozenset(('CC',))
CVS = ('CV1', 'CV2', 'CV3')
ACT = ('Act1stCV', 'Act2ndCV', 'Act3rdCV')
TARGET = ('Target1stCV', 'Target2ndCV', 'Target3rdCV')
MODES = ('Auto', 'Manual', 'Override', 'Hand')
MODE_REQUESTS = ('ProgAutoReq', 'ProgManualReq', 'ProgOverrideReq', 'ProgHandReq', 'OperAutoReq', 'OperManualReq')
MODEL_BOOL = ('Fault', 'InitReq', 'HandFBFault', 'WindupHIn', 'WindupLIn', 'ProcessGainSign', 'ModelInit')
MODEL_REAL = ('InitValue', 'Prog', 'Oper', 'OverrideValue', 'TrackValue', 'EUMax', 'EUMin', 'HLimit', 'LLimit',
              'ROCPosLimit', 'ROCNegLimit', 'HandFB', 'Target', 'ModelGain', 'ModelTC', 'ModelDT', 'RespTC', 'StepSize')
CV_BOOL = ('Initializing', 'HAlarm', 'LAlarm', 'ROCPosAlarm', 'ROCNegAlarm', 'WindupHOut', 'WindupLOut', *MODES)
CV_REAL = ('EU', 'StepSizeUsed', 'GainTuned', 'TCTuned', 'DTTuned', 'RespTCTunedS', 'RespTCTunedM', 'RespTCTunedF')
ATUNE_BOOL = ('On', 'Done', 'Aborted', 'Fault', 'PVOutOfLimit', 'ModeInv', 'WindupFault', 'StepSize0',
              'LimitsFault', 'InitFault', 'EUSpanChanged', 'Changed', 'Timeout', 'PVNotSettled')
AUTOTUNE = tuple('Atune' + cv + suffix for cv in CVS for suffix in ('Start', 'UseModel', 'Abort'))
REAL_OUTPUTS = ('SP', 'SPPercent', 'PVPercent', 'E', 'EPercent', 'DeltaT', *CVS,
                *('Delta' + cv for cv in CVS), *(cv + field for cv in CVS for field in CV_REAL))
BOOL_OUTPUTS = ('EnableOut', 'ProgOper', 'SPHAlarm', 'SPLAlarm',
                *(cv + field for cv in CVS for field in CV_BOOL),
                *('Atune' + cv + field for cv in CVS for field in ATUNE_BOOL))
STATUS_WORDS = ('Status1', 'Status2', *('Status3' + cv for cv in CVS))
DINT_OUTPUTS = (*STATUS_WORDS, *('Atune' + cv + 'Status' for cv in CVS))
OUTPUTS = (*REAL_OUTPUTS, *BOOL_OUTPUTS, *DINT_OUTPUTS)
FIELDS = {
    **dict.fromkeys(('EnableIn', 'PVFault', 'CVManLimiting', 'GainEUSpan', 'PVTracking', 'CVTrackReq',
                    'ManualAfterInit', 'ProgProgReq', 'ProgOperReq', 'OperProgReq', 'OperOperReq',
                    'ProgValueReset', *BOOL_OUTPUTS, *AUTOTUNE,
                    *(cv + field for cv in CVS for field in MODEL_BOOL),
                    *(request[:4] + cv + request[4:] for cv in CVS for request in MODE_REQUESTS)), 'BOOL'),
    **dict.fromkeys(('PV', 'PVEUMax', 'PVEUMin', 'SPProg', 'SPOper', 'SPHLimit', 'SPLLimit',
                     'OversampleDT', 'PVTuneLimit', 'AtuneTimeLimit', 'Factor', *REAL_OUTPUTS,
                     *(cv + field for cv in CVS for field in MODEL_REAL)), 'REAL'),
    **dict.fromkeys(('ProcessType', 'TimingMode', 'RTSTime', 'RTSTimeStamp', 'NoiseLevel',
                     *ACT, *TARGET, *DINT_OUTPUTS, *(cv + 'ResponseSpeed' for cv in CVS)), 'DINT'),
}
STATUS1 = ('InstructFault', 'PVFaulted', 'PVSpanInv', 'SPProgInv', 'SPOperInv', 'SPLimitsInv',
           'SampleTimeTooSmall', 'FactorInv')
STATUS3 = ('Faulted', 'HandFBFaulted', 'ProgInv', 'OperInv', 'OverrideValueInv', 'TrackValueInv', 'EUSpanInv',
           'LimitsInv', 'ROCLimitInv', 'HandFBInv', 'ModelGainInv', 'ModelTCInv', 'ModelDTInv', 'RespTCInv', 'TargetInv')
STATUS_ALIASES = {
    **{name: ('Status1', bit) for bit, name in enumerate(STATUS1)},
    **{name: ('Status2', bit) for bit, name in enumerate(
        ('TimingModeInv', 'RTSMissed', 'RTSTimeInv', 'RTSTimeStampInv', 'DeltaTInv'), 27)},
    **{cv + name: ('Status3' + cv, bit) for cv in CVS for bit, name in enumerate(STATUS3)},
}
STATUS_BITS = {name.lower(): location for name, location in STATUS_ALIASES.items()}


def default():
    value = {name: False if kind == 'BOOL' else 0.0 if kind == 'REAL' else 0 for name, kind in FIELDS.items()}
    value.update(EnableIn=True, PVEUMax=100.0, SPHLimit=100.0, NoiseLevel=1, RTSTime=1,
                 AtuneTimeLimit=60.0, Factor=100.0)
    for number, (cv, act, target) in enumerate(zip(CVS, ACT, TARGET), 1):
        value.update({act: number, target: number, cv + 'EUMax': 100.0, cv + 'HLimit': 100.0,
                      cv + 'StepSize': 10.0, cv + 'ResponseSpeed': 1})
    return value


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('CC requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 1:
        raise ModelError('CC requires one CC tag')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    record = engine.memory.at(key, parts)
    if dtype != 'CC' or not isinstance(record, dict) or set(record) != set(FIELDS):
        raise ModelError('CC requires one writable logical CC record')
    if 'cc' in engine.project.udts:
        raise ModelError('Redefined CC structures remain unqualified')
    return key, parts, record


def prescan(engine, op, scope):
    _, _, record = validate(engine, op, scope)
    record.update(EnableIn=False, EnableOut=False)


@dataclass
class Channel:
    name: str
    mode: str
    control: float
    gain: float
    tc: float
    deadtime: float
    response: float
    target: float
    low: float
    high: float
    eu_min: float
    eu_span: float
    up: float
    down: float
    fault: bool
    initializing: bool
    track_value: float | None
    previous_cv: float
    history: dict | None
    model: tuple
    current_demand: float | None = None
    current_filter: float | None = None

    def constrain(self, requested, dt):
        if self.initializing:
            return clamp(requested, 0.0, 100.0), False, False
        up = self.up > 0 and dt > 0 and requested - self.previous_cv > self.up * dt
        down = self.down > 0 and dt > 0 and self.previous_cv - requested > self.down * dt
        if up:
            requested = self.previous_cv + self.up * dt
        if down:
            requested = self.previous_cv - self.down * dt
        return clamp(requested, self.low, self.high), up, down


def _channel(name, read, flag, bound, previous, program, dt, interval, bad_loop, gain_scale):
    history = previous
    previous_cv = previous['cv'] if previous else 0.0
    mode = requested_mode(lambda field: read(field[:4] + name + field[4:]), program,
                          previous['mode'] if previous else 'Manual', cascade=False)
    fault = flag(name + 'Faulted', read(name + 'Fault'))
    flag(name + 'HandFBFaulted', read(name + 'HandFBFault'))
    eu_min, eu_max = read(name + 'EUMin'), read(name + 'EUMax')
    eu_invalid = flag(name + 'EUSpanInv', eu_min == eu_max)
    gain = read(name + 'ModelGain') * gain_scale
    tc, deadtime, response = (bound(name + pin, 0.0, MAX_REAL) for pin in ('ModelTC', 'ModelDT', 'RespTC'))
    too_small = flag('SampleTimeTooSmall', dt > 0 and deadtime > DELAY_SAMPLES * dt)
    if mode == 'Auto':
        bad_gain = flag(name + 'ModelGainInv', gain == 0)
        bad_response = flag(name + 'RespTCInv', response == 0)
        if bad_loop or fault or eu_invalid or too_small or bad_gain or bad_response:
            mode = 'Manual'
    initializing = not (fault or eu_invalid) and (
        previous is None or previous['fault'] or read(name + 'InitReq'))
    if initializing and mode == 'Auto' and read('ManualAfterInit'):
        mode = 'Manual'

    limit = mode == 'Auto' or (mode == 'Manual' and read('CVManLimiting'))
    cv_low, cv_high = read(name + 'LLimit'), read(name + 'HLimit')
    flag(name + 'LimitsInv', not 0 <= cv_low < cv_high <= 100)
    low = clamp(cv_low, 0.0, 100.0) if limit else 0.0
    high = clamp(cv_high, low, 100.0) if limit else 100.0
    up, down = read(name + 'ROCPosLimit'), read(name + 'ROCNegLimit')
    flag(name + 'ROCLimitInv', min(up, down) < 0)
    target = bound(name + 'Target', 0.0, 100.0)
    if initializing:
        control = (read(name + 'InitValue') - eu_min) * 100 / (eu_max - eu_min)
    elif mode == 'Auto':
        control = previous_cv
    else:
        field = {'Hand': 'HandFB', 'Override': 'OverrideValue'}.get(mode, 'Prog' if program else 'Oper')
        control = read(name + field)
        flag(name + field + 'Inv', not low <= control <= high)

    want_track = mode == 'Auto' and not initializing and read('CVTrackReq')
    track_value = bound(name + 'TrackValue', 0.0, 100.0) if want_track else None
    model = (gain, tc, deadtime, response, interval)
    if not history or history['model'] != model or read(name + 'ModelInit') or initializing:
        history = None
    windup_high = read(name + 'WindupHIn')
    windup_low = read(name + 'WindupLIn')
    if not (initializing or fault or eu_invalid):
        if windup_high:
            high = clamp(previous_cv, low, high)
        if windup_low:
            low = clamp(previous_cv, low, high)
    return Channel(name, mode, control, gain, tc, deadtime, response, target, low, high, eu_min,
                   eu_max - eu_min, up if limit else 0.0, down if limit else 0.0,
                   fault, initializing, track_value, previous_cv, history, model)


def _allocate(channels, candidates, act, targets, demand, dt):
    """Choose the active CV and move the others toward their configured targets."""
    if not act or not dt:
        return
    active = act[0]
    for index in targets:
        if index == active:
            continue
        cv = channels[index]
        target = lag(cv.target, cv.target, cv.previous_cv, dt, cv.response)
        candidates[index] = clamp(target, min(cv.previous_cv, cv.target), max(cv.previous_cv, cv.target))

    # Preserve higher-priority targets by borrowing capacity from lower-priority
    # targets first when the active channel cannot meet the requested demand.
    remaining = [index for index in reversed(targets) if index != active]
    load = sum(cv.gain * cv.constrain(candidates[i], dt)[0]
               for i, cv in enumerate(channels) if i != active)
    cv = channels[active]
    if cv.history is None:
        return
    previous_demand = cv.history['demand']
    desired, filtered = inverse_response(demand - load, previous_demand, cv.history['filter'],
                                         dt, cv.gain, cv.tc, cv.response)
    candidates[active] = desired
    # Keep response-filter state on the active path independently of CV limits.
    cv.current_demand = demand - load
    cv.current_filter = filtered
    residual = (desired - cv.constrain(desired, dt)[0]) * cv.gain
    for index in remaining:
        cv = channels[index]
        if not residual:
            break
        baseline = cv.constrain(candidates[index], dt)[0]
        proposed = baseline + residual / cv.gain
        candidates[index] = proposed
        residual -= (cv.constrain(proposed, dt)[0] - baseline) * cv.gain


def execute(engine, op, scope):
    key, parts, record = validate(engine, op, scope)
    identity = ('ST-CC', key, tuple(parts))
    previous = engine.last_timer.get(identity)

    def read(pin):
        value, kind = record[pin], FIELDS[pin]
        if kind == 'REAL':
            return real(value)
        if type(value) is (bool if kind == 'BOOL' else int):
            return value
        raise ModelError(f'CC {pin} is unknown or has the wrong value type')

    timing = read('TimingMode')
    if timing == 2 or read('ProcessType') != 0 or any(map(read, AUTOTUNE)):
        raise ModelError('CC real-time sampling, integrating models and autotune remain unqualified')
    action = tuple(read(pin) for pin in ACT)
    targets = tuple(read(pin) for pin in TARGET)
    if set(action) != {1, 2, 3} or set(targets) != {1, 2, 3}:
        raise ModelError('CC action and target orders must each list CVs 1, 2 and 3 once')
    now, dt, timing_status = _interval(engine, 'CC', timing, read, previous)
    clock = (previous['clock'] if previous else 0.0) + dt
    status = dict.fromkeys(STATUS_WORDS, 0)

    def flag(pin, condition):
        if condition:
            word, bit = STATUS_ALIASES[pin]
            status[word] |= 1 << bit
        return condition

    def bound(pin, low, high):
        value = read(pin)
        flag(pin + 'Inv', not low <= value <= high)
        return clamp(value, low, high)

    program = select_owner(read, previous)
    suffix = 'Prog' if program else 'Oper'
    pv, pv_min, pv_max = (read(pin) for pin in ('PV', 'PVEUMin', 'PVEUMax'))
    span = pv_max - pv_min
    bad_pv = flag('PVFaulted', read('PVFault'))
    bad_span = flag('PVSpanInv', span <= 0)
    low, high = read('SPLLimit'), read('SPHLimit')
    bad_sp = flag('SPLimitsInv', not pv_min <= low <= high <= pv_max)
    high = max(low, high)
    flag('FactorInv', read('Factor') < 0)
    interval = (timing, dt if timing == 1 else engine.fixed_scan_interval())
    gain_scale = 100 / span if span > 0 and read('GainEUSpan') else 1.0
    bad_loop = bad_pv or bad_span or bad_sp or timing_status
    channels = [_channel(name, read, flag, bound, previous['channels'][i] if previous else None,
                         program, dt, interval, bad_loop, gain_scale) for i, name in enumerate(CVS)]
    automatic = {i for i, cv in enumerate(channels) if cv.mode == 'Auto' and not cv.initializing}
    tracking = not automatic and not bad_loop and read('PVTracking')
    raw_sp = pv if tracking else read('SP' + suffix)
    if not tracking:
        flag('SP' + suffix + 'Inv', not low <= raw_sp <= high)
    sp = real(clamp(raw_sp, low, high))
    pv_pct = real((pv - pv_min) * 100 / span) if span > 0 else 0.0
    sp_pct = real((sp - pv_min) * 100 / span) if span > 0 else 0.0
    action_indices = [n - 1 for n in action if n - 1 in automatic]
    target_indices = [n - 1 for n in targets if n - 1 in automatic]
    prediction = sum(delayed_prediction(cv.history, clock, cv.deadtime) if cv.history else cv.gain * cv.previous_cv
                     for cv in channels)
    candidates = [cv.control for cv in channels]
    _allocate(channels, candidates, action_indices, target_indices, sp_pct - (pv_pct - prediction), dt)

    reset_program = read('ProgValueReset')
    histories = []
    for cv, candidate in zip(channels, candidates):
        if cv.mode == 'Auto' and cv.history:
            filtered, demand = cv.history['filter'], cv.history['demand']
        else:
            filtered = demand = cv.gain * cv.previous_cv
        selected, rise, fall = cv.constrain(candidate, dt)
        selected = real(selected)
        sent = selected if cv.track_value is None else cv.track_value
        if cv.mode != 'Auto' or cv.initializing or cv.history is None:
            filtered = demand = cv.gain * sent
        if cv.current_filter is not None:
            filtered, demand = cv.current_filter, cv.current_demand
        model_state = retain_model(cv.history, cv.model, clock, sent, cv.gain, cv.tc, cv.deadtime, dt)
        histories.append(dict(model_state, cv=selected, mode=cv.mode, fault=cv.fault, filter=filtered, demand=demand))
        name = cv.name
        hi = not (cv.initializing or cv.fault) and candidate > clamp(read(name + 'HLimit'), 0, 100)
        lo = not (cv.initializing or cv.fault) and candidate < clamp(read(name + 'LLimit'), 0, 100)
        for mode in MODES:
            record[name + mode] = mode == cv.mode
        record.update({
            name: selected, name + 'EU': real(cv.eu_min + selected * cv.eu_span / 100),
            'Delta' + name: real(selected - cv.previous_cv), name + 'Initializing': cv.initializing,
            name + 'HAlarm': hi, name + 'LAlarm': lo, name + 'ROCPosAlarm': rise, name + 'ROCNegAlarm': fall,
            name + 'WindupHOut': not (cv.initializing or cv.fault) and (sp >= high or (hi if cv.gain >= 0 else lo)),
            name + 'WindupLOut': not (cv.initializing or cv.fault) and (sp <= low or (lo if cv.gain >= 0 else hi)),
        })
        if cv.initializing or program or cv.mode != 'Manual':
            record[name + 'Oper'] = selected
        if reset_program:
            record[name + 'Prog'] = selected
        record[name + 'ModelInit'] = False
        for req in MODE_REQUESTS:
            if req.startswith('Oper') or reset_program:
                record[req[:4] + name + req[4:]] = False
    if tracking or program:
        record['SPOper'] = sp
    if reset_program:
        record.update(SPProg=sp, ProgProgReq=False, ProgOperReq=False)
    status['Status2'] = bit_value(timing_status & ~1, 'DINT')
    if any(status.values()):
        status['Status1'] |= 1
    record.update(status, EnableIn=True, EnableOut=True, ProgOper=program, SP=sp, SPPercent=sp_pct,
                  SPHAlarm=sp >= high, SPLAlarm=sp <= low, PVPercent=pv_pct, E=real(sp - pv),
                  EPercent=real(sp_pct - pv_pct), DeltaT=dt, ProgValueReset=False,
                  OperProgReq=False, OperOperReq=False)
    engine.set_instruction_state(identity, dict(at=now, clock=clock, program=program, channels=tuple(histories)))


def description():
    return dict(profile='v35-5580-cc-software', instructions=['CC'], languages=['ST', 'FBD'],
                record=dict(FIELDS), native_runtime_parity=False,
                status_aliases={name:f'{word}.{bit}' for name, (word, bit) in STATUS_ALIASES.items()},
                solver='Three first-order process models with independent deadtimes and priority-based CV allocation',
                remaining=['Native coordinated allocator and status layout', 'Integrating models', 'Autotune',
                           'Real-time sampling'])
