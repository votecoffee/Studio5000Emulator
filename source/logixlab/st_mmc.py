"""Modular multivariable control of two nonintegrating process variables."""
from dataclasses import dataclass
from math import fsum

from .integer_math import CONTROLLERS, bit_value
from .model import ModelError
from .process_allocation import allocate
from .process_control import clamp, prepare_channel, select_owner
from .process_model import DELAY_SAMPLES, delayed_prediction, lag, retain_model
from .real_math import real
from .st_accumulate import MAX_REAL, _interval

INSTRUCTIONS = frozenset(('MMC',))
CVS = ('CV1', 'CV2', 'CV3')
PVS = ('PV1', 'PV2')
SPS = ('SP1', 'SP2')
ERRORS = ('E1', 'E2')
PATHS = tuple(cv + pv for pv in PVS for cv in CVS)
ORDER = ('Act1stCV', 'Act2ndCV', 'Act3rdCV')
MODES = ('Auto', 'Manual', 'Override', 'Hand')
REQUESTS = ('ProgAutoReq', 'ProgManualReq', 'ProgOverrideReq', 'ProgHandReq', 'OperAutoReq', 'OperManualReq')
CV_INPUT_BOOLS = ('Fault', 'InitReq', 'HandFBFault', 'WindupHIn', 'WindupLIn')
CV_INPUT_REALS = ('InitValue', 'Prog', 'Oper', 'OverrideValue', 'EUMax', 'EUMin', 'HLimit', 'LLimit',
                  'ROCPosLimit', 'ROCNegLimit', 'HandFB', 'Target', 'StepSize')
ATUNE_REQUESTS = (*(f'Atune{cv}{req}' for cv in CVS for req in ('Start', 'Abort')),
                 *(f'Atune{path}UseModel' for path in PATHS))
ATUNE_ALIASES = ('Fault', 'OutOfLimit', 'ModeInv', 'WindupFault', 'StepSize0', 'LimitsFault',
                 'InitFault', 'EUSpanChanged', 'Changed', 'Timeout', 'NotSettled')
BOOL_OUTPUTS = ('EnableOut', 'ProgOper', *(sp + alarm for sp in SPS for alarm in ('HAlarm', 'LAlarm')),
                *(cv + field for cv in CVS for field in (
                    'Initializing', 'HAlarm', 'LAlarm', 'ROCPosAlarm', 'ROCNegAlarm', 'WindupHOut', 'WindupLOut', *MODES)),
                *(f'Atune{path}{field}' for path in PATHS for field in ('On', 'Done', 'Aborted')))
REAL_OUTPUTS = (
    'DeltaT', *CVS, *SPS, *ERRORS, *(name + 'Percent' for name in (*PVS, *SPS, *ERRORS)),
    *(cv + field for cv in CVS for field in ('EU', 'StepSizeUsed')),
    *(path + field for path in PATHS for field in (
        'GainTuned', 'TCTuned', 'DTTuned', 'RespTCTunedS', 'RespTCTunedM', 'RespTCTunedF')),
)
STATUS_WORDS = ('Status1', 'Status2', *('Status3' + cv for cv in CVS))
DINT_OUTPUTS = (*STATUS_WORDS, *(f'Atune{path}Status' for path in PATHS))
OUTPUTS = (*REAL_OUTPUTS, *BOOL_OUTPUTS, *DINT_OUTPUTS)
FIELDS = {
    **dict.fromkeys(('EnableIn', 'CVManLimiting', 'GainEUSpan', 'PVTracking', 'ManualAfterInit',
                     'ProgProgReq', 'ProgOperReq', 'OperProgReq', 'OperOperReq', 'ProgValueReset',
                     *(pv + 'Fault' for pv in PVS), *ATUNE_REQUESTS, *BOOL_OUTPUTS,
                     *(cv + pin for cv in CVS for pin in CV_INPUT_BOOLS),
                     *(req[:4] + cv + req[4:] for cv in CVS for req in REQUESTS),
                     *(path + pin for path in PATHS for pin in ('ProcessGainSign', 'ModelInit'))), 'BOOL'),
    **dict.fromkeys(('OversampleDT', 'TargetRespTC', *PVS, *REAL_OUTPUTS,
                     *(cv + pin for cv in CVS for pin in CV_INPUT_REALS),
                     *(pv + pin for pv in PVS for pin in ('EUMin', 'EUMax', 'Factor', 'TuneLimit', 'AtuneTimeLimit')),
                     *(sp + pin for sp in SPS for pin in ('Prog', 'Oper', 'HLimit', 'LLimit')),
                     *(path + pin for path in PATHS for pin in ('ModelGain', 'ModelTC', 'ModelDT', 'RespTC'))), 'REAL'),
    **dict.fromkeys(('ProcessType', 'TimingMode', 'RTSTime', 'RTSTimeStamp', 'TargetCV', *DINT_OUTPUTS,
                     *(pv + order for pv in PVS for order in ORDER),
                     *(pv + 'NoiseLevel' for pv in PVS),
                     *(path + 'ResponseSpeed' for path in PATHS)), 'DINT'),
}
STATUS1 = ('InstructFault', 'PV1Faulted', 'PV2Faulted', 'PV1SpanInv', 'PV2SpanInv', 'SP1ProgInv', 'SP2ProgInv',
           'SP1OperInv', 'SP2OperInv', 'SP1LimitsInv', 'SP2LimitsInv', 'SampleTimeTooSmall', 'PV1FactorInv', 'PV2FactorInv')
STATUS3 = ('Faulted', 'HandFBFaulted', 'ProgInv', 'OperInv', 'OverrideValueInv', 'EUSpanInv', 'LimitsInv',
           'ROCLimitInv', 'HandFBInv', 'PV1ModelGainInv', 'PV2ModelGainInv', 'PV1ModelTCInv', 'PV2ModelTCInv',
           'PV1ModelDTInv', 'PV2ModelDTInv', 'PV1RespTCInv', 'PV2RespTCInv', 'TargetInv')
STATUS_ALIASES = {
    **{name: ('Status1', bit) for bit, name in enumerate(STATUS1)},
    **{name: ('Status2', bit) for bit, name in enumerate(
        ('TimingModeInv', 'RTSMissed', 'RTSTimeInv', 'RTSTimeStampInv', 'DeltaTInv'), 27)},
    **{cv + name: ('Status3' + cv, bit) for cv in CVS for bit, name in enumerate(STATUS3)},
    **{f'Atune{path}{name}': (f'Atune{path}Status', bit)
       for path in PATHS for bit, name in enumerate(ATUNE_ALIASES)},
}
STATUS_BITS = {name.lower(): location for name, location in STATUS_ALIASES.items()}


def default():
    value = {name: False if kind == 'BOOL' else 0.0 if kind == 'REAL' else 0 for name, kind in FIELDS.items()}
    value.update(EnableIn=True, TargetCV=3)
    for pv, sp in zip(PVS, SPS):
        value.update({pv + 'EUMax': 100.0, pv + 'Factor': 100.0, pv + 'NoiseLevel': 1,
                      pv + 'AtuneTimeLimit': 60.0, sp + 'HLimit': 100.0})
        value.update({pv + pin: i for i, pin in enumerate(ORDER, 1)})
    for cv in CVS:
        value.update({cv + 'EUMax': 100.0, cv + 'HLimit': 100.0, cv + 'StepSize': 10.0})
    value.update({path + 'ResponseSpeed': 1 for path in PATHS})
    return value


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('MMC requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 1:
        raise ModelError('MMC requires one MMC tag')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    record = engine.memory.at(key, parts)
    if dtype != 'MMC' or not isinstance(record, dict) or set(record) != set(FIELDS):
        raise ModelError('MMC requires one writable logical MMC record')
    if 'mmc' in engine.project.udts:
        raise ModelError('Redefined MMC structures remain unqualified')
    return key, parts, record


def prescan(engine, op, scope):
    _, _, record = validate(engine, op, scope)
    record.update(EnableIn=False, EnableOut=False)


@dataclass(frozen=True)
class ProcessPath:
    gain: float
    tc: float
    deadtime: float
    response: float
    history: dict | None
    model: tuple

    def predict(self, clock, cv):
        if self.history is None:
            return self.gain * cv
        return delayed_prediction(self.history, clock, self.deadtime)

    def factor(self, dt):
        if self.tc:
            interval = dt / (2 * self.tc)
            return self.gain * interval / (1 + interval)
        return self.gain

    def next_prediction(self, clock, cv, dt):
        query = clock + dt - self.deadtime
        if query < clock:
            return self.predict(clock + dt, cv)
        history = self.history
        if history is None:
            return self.gain * cv
        return lag(self.gain * cv, self.gain * history['sent'], history['plant'], dt, self.tc)

    def advance(self, clock, cv, dt):
        return retain_model(self.history, self.model, clock, cv, self.gain, self.tc, self.deadtime, dt)


def _feedback(index, read, flag, program, tracking):
    pv, sp, error = PVS[index], SPS[index], ERRORS[index]
    value, eu_min, eu_max = (read(pv + pin) for pin in ('', 'EUMin', 'EUMax'))
    span = eu_max - eu_min
    unhealthy = flag(pv + 'Faulted', read(pv + 'Fault'))
    bad_span = flag(pv + 'SpanInv', span <= 0)
    low, high = read(sp + 'LLimit'), read(sp + 'HLimit')
    bad_sp = flag(sp + 'LimitsInv', not eu_min <= low <= high <= eu_max)
    flag(pv + 'FactorInv', read(pv + 'Factor') < 0)
    high = max(low, high)
    suffix = 'Prog' if program else 'Oper'
    source = value if tracking and not unhealthy else read(sp + suffix)
    flag(sp + suffix + 'Inv', not low <= source <= high)
    selected = clamp(source, low, high)
    pv_pct, sp_pct = ((value - eu_min) * 100 / span, (selected - eu_min) * 100 / span) if span > 0 else (0, 0)
    fields = {
        sp: real(selected), sp + 'Percent': real(sp_pct), pv + 'Percent': real(pv_pct),
        error: real(selected - value), error + 'Percent': real(sp_pct - pv_pct),
        sp + 'HAlarm': selected >= high, sp + 'LAlarm': selected <= low,
    }
    return fields, not (unhealthy or bad_span or bad_sp), span


def _paths(index, read, flag, bound, previous, interval, dt, scale, channels):
    output = []
    for i, cv in enumerate(channels):
        name = cv.name + PVS[index]
        gain = read(name + 'ModelGain') * scale
        tc, deadtime, response = (bound(name + pin, 0, MAX_REAL) for pin in ('ModelTC', 'ModelDT', 'RespTC'))
        too_small = flag('SampleTimeTooSmall', dt > 0 and deadtime > DELAY_SAMPLES * dt)
        model = (gain, tc, deadtime, response, interval)
        prior = previous['paths'][index][i] if previous else None
        if prior is None or prior['model'] != model or cv.initializing or read(name + 'ModelInit'):
            prior = None
        # A path outside the sampling window contributes prediction but cannot allocate movement.
        output.append((ProcessPath(gain, tc, deadtime, response, prior, model), not too_small and response > 0 and gain != 0))
    return output


def _demand(index, order, feedback, paths, channels, bounds, clock, dt):
    prediction = fsum(path.predict(clock, cv.previous_cv) for (path, _), cv in zip(paths, channels))
    disturbance = feedback[PVS[index] + 'Percent'] - prediction
    eligible = [i for i in order if paths[i][1] and bounds[i][0] < bounds[i][1]]
    if not eligible:
        return None, []
    response = paths[eligible[0]][0].response
    # Filter the disturbance-adjusted setpoint from the current predicted PV.
    demand = feedback[SPS[index] + 'Percent'] - disturbance
    desired_pv = lag(demand, demand, prediction, dt, response)
    gains = tuple(path.factor(dt) for path, _ in paths)
    # Fixed channels contribute their feedforward movement to the same model.
    gains = tuple(gain if usable or bounds[i][0] == bounds[i][1] else 0.0
                  for i, (gain, (_, usable)) in enumerate(zip(gains, paths)))
    # Advance the existing paths with held outputs before allocating any new movement.
    # Pending lag and transport changes can contribute even when the CV is unchanged.
    held = fsum(path.next_prediction(clock, cv.previous_cv, dt) for (path, _), cv in zip(paths, channels))
    return (gains, desired_pv - held + fsum(g * cv.previous_cv for g, cv in zip(gains, channels))), eligible


def _limits(channel, dt):
    if channel.mode != 'Auto' or channel.initializing or dt <= 0:
        fixed = channel.constrain(channel.control, dt)[0]
        return fixed, fixed
    low, high = channel.low, channel.high
    if channel.down > 0:
        low = clamp(channel.previous_cv - channel.down * dt, low, high)
    if channel.up > 0:
        high = clamp(channel.previous_cv + channel.up * dt, low, high)
    return low, high


def execute(engine, op, scope, *, check_destination=None):
    key, parts, record = validate(engine, op, scope)
    identity = ('ST-MMC', key, tuple(parts))
    previous = engine.last_timer.get(identity)

    def read(pin):
        value, kind = record[pin], FIELDS[pin]
        if kind == 'REAL':
            return real(value)
        if type(value) is (bool if kind == 'BOOL' else int):
            return value
        raise ModelError(f'MMC {pin} is unknown or has the wrong value type')

    timing = read('TimingMode')
    if timing == 2 or read('ProcessType') != 0 or any(map(read, ATUNE_REQUESTS)):
        raise ModelError('MMC real-time sampling, integrating models and autotune remain unqualified')
    orders = [tuple(read(pv + pin) - 1 for pin in ORDER) for pv in PVS]
    target_index = read('TargetCV') - 1
    if not 0 <= target_index < len(CVS) or any(set(order) != {0, 1, 2} for order in orders):
        raise ModelError('MMC each action order must list CVs 1, 2 and 3 once and TargetCV must be 1 through 3')
    now, dt, timing_status = _interval(engine, 'MMC', timing, read, previous)
    if check_destination is not None:
        for field in STATUS_WORDS:
            check_destination(key, parts + [field])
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
    feedback = [_feedback(i, read, flag, program, False) for i in range(len(PVS))]
    bad_loop = bool(timing_status) or not any(healthy for _, healthy, _ in feedback)
    channels = [prepare_channel(cv, read, flag, bound, previous['channels'][i] if previous else None,
                                program, bad_loop) for i, cv in enumerate(CVS)]
    tracking = all(cv.mode != 'Auto' for cv in channels) and read('PVTracking')
    if tracking:
        feedback = [_feedback(i, read, flag, program, True) for i in range(len(PVS))]
    interval = (timing, dt if timing == 1 else engine.fixed_scan_interval())
    engineering = read('GainEUSpan')
    paths = [_paths(i, read, flag, bound, previous, interval, dt,
                    100 / span if engineering and span > 0 else 1.0, channels)
             for i, (_, _, span) in enumerate(feedback)]
    bounds = [_limits(cv, dt) for cv in channels]
    demands = []
    priorities = []
    for i, (fields, healthy, _) in enumerate(feedback):
        if healthy and dt and not timing_status:
            goal, eligible = _demand(i, orders[i], fields, paths[i], channels, bounds, clock, dt)
            if goal is not None:
                demands.append(goal)
                priorities.extend(n for n in eligible if n not in priorities)

    target_cv = channels[target_index]
    target = None
    if bounds[target_index][0] < bounds[target_index][1]:
        response = max(0.0, read('TargetRespTC'))
        target_value = lag(target_cv.target, target_cv.target, target_cv.previous_cv, dt, response)
        target = target_index, clamp(target_value, min(target_cv.target, target_cv.previous_cv),
                                     max(target_cv.target, target_cv.previous_cv))
    priorities.extend(i for i in range(len(CVS)) if i not in priorities)
    prior_cv = tuple(cv.previous_cv for cv in channels)
    selected = tuple(map(real, allocate(demands, bounds, target, prior_cv, priorities)))
    new_paths = tuple(tuple(path.advance(clock, value, dt) for (path, _), value in zip(row, selected)) for row in paths)

    reset_program = read('ProgValueReset')
    for i, (cv, value) in enumerate(zip(channels, selected)):
        name = cv.name
        low, high = bounds[i]
        # Use the limiting direction of the highest-priority unmet demand.
        direction = 0.0
        for gains, wanted in demands:
            error = wanted - fsum(g * x for g, x in zip(gains, selected))
            if abs(error) > 1e-7 and gains[i]:
                direction = gains[i] * error
                break
        automatic = cv.mode == 'Auto' and not cv.initializing
        blocked_high = automatic and direction > 0 and abs(value - high) <= 1e-5
        blocked_low = automatic and direction < 0 and abs(value - low) <= 1e-5
        _, manual_rise, manual_fall = cv.constrain(cv.control, dt)
        at_high = blocked_high and abs(value - cv.high) <= 1e-5
        at_low = blocked_low and abs(value - cv.low) <= 1e-5
        record.update({
            name: value, name + 'EU': real(cv.eu_min + cv.eu_span * value / 100),
            name + 'Initializing': cv.initializing,
            name + 'HAlarm': at_high or (not cv.initializing and cv.control > read(name + 'HLimit')),
            name + 'LAlarm': at_low or (not cv.initializing and cv.control < read(name + 'LLimit')),
            name + 'ROCPosAlarm': manual_rise or (blocked_high and not at_high and cv.up > 0),
            name + 'ROCNegAlarm': manual_fall or (blocked_low and not at_low and cv.down > 0),
            name + 'WindupHOut': blocked_high, name + 'WindupLOut': blocked_low,
            **{name + mode: cv.mode == mode for mode in MODES},
        })
        if cv.initializing or program or cv.mode != 'Manual':
            record[name + 'Oper'] = value
        if reset_program:
            record[name + 'Prog'] = value
        for request in REQUESTS:
            if request.startswith('Oper') or reset_program:
                record[request[:4] + name + request[4:]] = False
    for i, (fields, _, _) in enumerate(feedback):
        record.update(fields)
        sp = SPS[i]
        if program or tracking:
            record[sp + 'Oper'] = fields[sp]
        if reset_program:
            record[sp + 'Prog'] = fields[sp]
    for path in PATHS:
        record[path + 'ModelInit'] = False
    if reset_program:
        record.update(ProgProgReq=False, ProgOperReq=False)
    status['Status2'] = bit_value(timing_status & ~1, 'DINT')
    if any(status.values()):
        status['Status1'] |= 1
    record.update(status, EnableIn=True, EnableOut=True, ProgOper=program, DeltaT=dt,
                  ProgValueReset=False, OperProgReq=False, OperOperReq=False)
    engine.set_instruction_state(identity, dict(at=now, clock=clock, program=program, paths=new_paths,
        channels=tuple(dict(cv=value, mode=cv.mode, fault=cv.fault) for cv, value in zip(channels, selected))))


def description():
    return dict(profile='v35-5580-mmc-software', instructions=['MMC'], languages=['ST', 'FBD'],
                record=dict(FIELDS), native_runtime_parity=False,
                status_aliases={name:f'{word}.{bit}' for name, (word, bit) in STATUS_ALIASES.items()},
                solver='Six first-order paths and bounded allocation, ordered by PV1, PV2 and the optional CV target',
                remaining=['Native allocation and status layout', 'Integrating models', 'Autotune', 'Real-time sampling'])
