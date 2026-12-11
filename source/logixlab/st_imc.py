"""Internal Model Control for a first-order, nonintegrating process."""
from bisect import bisect_right

from .integer_math import CONTROLLERS, bit_value
from .model import ModelError
from .process_control import clamp, select_mode
from .real_math import real
from .st_accumulate import MAX_REAL, _interval
from .st_filter import first_order_output

INSTRUCTIONS = frozenset(('IMC',))
PROGRAM = ('ProgProgReq', 'ProgOperReq', 'ProgCasRatReq', 'ProgAutoReq',
           'ProgManualReq', 'ProgOverrideReq', 'ProgHandReq')
OPERATOR = ('OperProgReq', 'OperOperReq', 'OperCasRatReq', 'OperAutoReq', 'OperManualReq')
MODES = ('CasRat', 'Auto', 'Manual', 'Override', 'Hand')
AUTOTUNE = ('AtuneStart', 'AtuneUseModel', 'AtuneAbort')
OUTPUTS = (
    'EnableOut', 'CVEU', 'CV', 'DeltaCV', 'CVInitializing', 'CVHAlarm', 'CVLAlarm',
    'CVROCPosAlarm', 'CVROCNegAlarm', 'SP', 'SPPercent', 'SPHAlarm', 'SPLAlarm',
    'PVPercent', 'E', 'EPercent', 'InitPrimary', 'WindupHOut', 'WindupLOut',
    'Ratio', 'RatioHAlarm', 'RatioLAlarm', 'ProgOper', *MODES, 'DeltaT',
    'StepSizeUsed', 'GainTuned', 'TCTuned', 'DTTuned', 'RespTCTunedS', 'RespTCTunedM', 'RespTCTunedF',
    'AtuneOn', 'AtuneDone', 'AtuneAborted', 'AtuneStatus', 'AtuneFault', 'AtunePVOutOfLimit',
    'AtuneModeInv', 'AtuneCVWindupFault', 'AtuneStepSize0', 'AtuneCVLimitsFault', 'AtuneCVInitFault',
    'AtuneEUSpanChanged', 'AtuneCVChanged', 'AtuneTimeout', 'AtunePVNotSettled', 'Status1', 'Status2',
)
FIELDS = {
    **dict.fromkeys(('EnableIn', *OUTPUTS, 'PVFault', 'UseRatio', 'CVFault', 'CVInitReq', 'CVManLimiting',
                     'HandFBFault', 'WindupHIn', 'WindupLIn', 'GainEUSpan', 'ProcessGainSign', 'PVTracking',
                     'CVTrackReq', 'AllowCasRat', 'ManualAfterInit', *PROGRAM, *OPERATOR, 'ProgValueReset',
                     'ModelInit', *AUTOTUNE), 'BOOL'),
    **dict.fromkeys(('PV', 'PVEUMax', 'PVEUMin', 'SPProg', 'SPOper', 'SPCascade', 'SPHLimit', 'SPLLimit',
                     'RatioProg', 'RatioOper', 'RatioHLimit', 'RatioLLimit', 'CVInitValue', 'CVProg', 'CVOper',
                     'CVOverrideValue', 'CVTrackValue', 'CVEUMax', 'CVEUMin', 'CVHLimit', 'CVLLimit',
                     'CVROCPosLimit', 'CVROCNegLimit', 'HandFB', 'ModelGain', 'ModelTC', 'ModelDT', 'RespTC',
                     'OversampleDT', 'PVTuneLimit', 'AtuneTimeLimit', 'CVStepSize', 'Factor',
                     'CVEU', 'CV', 'DeltaCV', 'CVROCNegAlarm', 'SP', 'SPPercent', 'PVPercent', 'E', 'EPercent',
                     'Ratio', 'DeltaT', 'StepSizeUsed', 'GainTuned', 'TCTuned', 'DTTuned',
                     'RespTCTunedS', 'RespTCTunedM', 'RespTCTunedF'), 'REAL'),
    **dict.fromkeys(('ProcessType', 'TimingMode', 'RTSTime', 'RTSTimeStamp', 'NoiseLevel', 'ResponseSpeed',
                     'AtuneStatus', 'Status1', 'Status2'), 'DINT'),
}
STATUS1 = (
    'InstructFault', 'PVFaulted', 'CVFaulted', 'HandFBFaulted', 'PVSpanInv', 'SPProgInv', 'SPOperInv',
    'SPCascadeInv', 'SPLimitsInv', 'RatioLimitsInv', 'RatioProgInv', 'RatioOperInv', 'CVProgInv',
    'CVOperInv', 'CVOverrideValueInv', 'CVTrackValueInv', 'CVEUSpanInv', 'CVLimitsInv', 'CVROCLimitInv',
    'HandFBInv', 'SampleTimeTooSmall', 'FactorInv', 'ModuleGainInv', 'ModelTCInv', 'ModelDTInv', 'RespTCInv',
)
STATUS_ALIASES = {
    **{name: ('Status1', bit) for bit, name in enumerate(STATUS1)},
    **{name: ('Status2', bit) for bit, name in enumerate(
        ('TimingModelInv', 'RTSMissed', 'RTSTimeInv', 'RTSTimeStampInv', 'DeltaTInv'), 27)},
}
STATUS_BITS = {name.lower(): place for name, place in STATUS_ALIASES.items()}
DELAY_SAMPLES = 200


def default():
    value = {name: False if kind == 'BOOL' else 0.0 if kind == 'REAL' else 0
             for name, kind in FIELDS.items()}
    value.update(EnableIn=True, PVEUMax=100.0, SPHLimit=100.0, CVEUMax=100.0, CVHLimit=100.0,
                 RatioProg=1.0, RatioOper=1.0, RatioLLimit=1.0, RatioHLimit=1.0, RTSTime=1,
                 AtuneTimeLimit=60.0, CVStepSize=10.0, Factor=100.0)
    return value


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('IMC requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 1:
        raise ModelError('IMC requires one IMC tag')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    record = engine.memory.at(key, parts)
    if dtype != 'IMC' or not isinstance(record, dict) or set(record) != set(FIELDS):
        raise ModelError('IMC requires one writable logical IMC record')
    if 'imc' in engine.project.udts:
        raise ModelError('Redefined IMC structures remain unqualified')
    return key, parts, record


def prescan(engine, op, scope):
    _, _, record = validate(engine, op, scope)
    record.update(EnableIn=False, EnableOut=False)


def _lag(value, previous_input, previous_output, dt, constant):
    if not constant:
        return value
    if not dt:
        return previous_output
    ratio = dt / (2 * constant)
    return first_order_output(previous_output, ratio * (value + previous_input), ratio)


def _retain_model(previous, model, clock, cv, gain, tc, deadtime, dt):
    """Track actual selected CV through a lag and a timestamped transport delay."""
    if previous is None or previous['model'] != model:
        output = gain * cv
        return dict(model=model, sent=cv, plant=output, marks=((clock, output),))
    output = _lag(gain * cv, gain * previous['sent'], previous['plant'], dt, tc)
    target = clock - deadtime
    marks = previous['marks']
    # Keep one point before the delay boundary plus the bounded active window.
    edge = max(0, bisect_right(marks, (target, float('inf'))) - 1)
    marks = marks[edge:]
    if marks[-1][0] == clock:
        marks = marks[:-1]
    marks = (*marks, (clock, output))[-(DELAY_SAMPLES + 2):]
    return dict(model=model, sent=cv, plant=output, marks=marks)


def execute(engine, op, scope):
    key, parts, record = validate(engine, op, scope)
    identity = ('ST-IMC', key, tuple(parts))
    previous = engine.last_timer.get(identity)

    def read(name):
        value, kind = record[name], FIELDS[name]
        if kind == 'REAL':
            return real(value)
        if type(value) is (bool if kind == 'BOOL' else int):
            return value
        raise ModelError(f'IMC {name} is unknown or has the wrong value type')

    timing = read('TimingMode')
    if timing == 2 or read('ProcessType') != 0 or any(map(read, AUTOTUNE)):
        raise ModelError('IMC real-time sampling, integrating models and autotune remain unqualified')
    now, dt, timing_status = _interval(engine, 'IMC', timing, read, previous)
    clock = (previous['clock'] if previous else 0.0) + dt
    status = 0

    def flag(name, condition):
        nonlocal status
        if condition:
            status |= 1 << STATUS_BITS[name.lower()][1]
        return condition

    def bound(name, low, high):
        value = read(name)
        flag(name + 'Inv', not low <= value <= high)
        return clamp(value, low, high)

    program, mode = select_mode(read, previous)
    suffix = 'Prog' if program else 'Oper'
    pv_low, pv_high, pv = (read(pin) for pin in ('PVEUMin', 'PVEUMax', 'PV'))
    cv_eu_low, cv_eu_high = (read(pin) for pin in ('CVEUMin', 'CVEUMax'))
    pv_span, cv_span = pv_high - pv_low, cv_eu_high - cv_eu_low
    cv_fault = flag('CVFaulted', read('CVFault'))
    bad_pv_health = flag('PVFaulted', read('PVFault'))
    bad_pv_span = flag('PVSpanInv', pv_span <= 0)
    bad_pv = bad_pv_health or bad_pv_span
    flag('HandFBFaulted', read('HandFBFault'))
    flag('CVEUSpanInv', cv_span == 0)
    sp_low, sp_high = read('SPLLimit'), read('SPHLimit')
    bad_sp = flag('SPLimitsInv', not pv_low <= sp_low <= sp_high <= pv_high)
    sp_high = max(sp_low, sp_high)
    ratio_low, ratio_high = read('RatioLLimit'), read('RatioHLimit')
    bad_ratio = flag('RatioLimitsInv', not 0 <= ratio_low <= ratio_high)
    ratio_low = max(0.0, ratio_low)
    ratio_high = max(ratio_low, ratio_high)

    gain = read('ModelGain')
    if read('GainEUSpan') and pv_span > 0:
        gain *= 100 / pv_span
    tc, deadtime, response = (bound(pin, 0.0, MAX_REAL) for pin in ('ModelTC', 'ModelDT', 'RespTC'))
    bad_model = flag('ModuleGainInv', gain == 0 and mode in ('Auto', 'CasRat'))
    too_small = flag('SampleTimeTooSmall', dt > 0 and deadtime > DELAY_SAMPLES * dt)
    flag('FactorInv', read('Factor') < 0)
    if mode in ('Auto', 'CasRat') and response == 0:
        flag('RespTCInv', True)
    if mode in ('Auto', 'CasRat') and (cv_fault or cv_span == 0 or bad_pv or bad_sp or timing_status
                                      or bad_model or too_small or response == 0
                                      or (mode == 'CasRat' and read('UseRatio') and bad_ratio)):
        mode = 'Manual'

    initializing = not (cv_fault or cv_span == 0) and (
        previous is None or previous['cv_fault'] or read('CVInitReq'))
    if initializing and read('ManualAfterInit') and mode in ('Auto', 'CasRat'):
        mode = 'Manual'
    automatic = mode in ('Auto', 'CasRat')
    track_pv = not automatic and read('PVTracking') and not bad_pv
    use_ratio = mode == 'CasRat' and read('UseRatio')
    raw_ratio = read('Ratio' + suffix)
    ratio = bound('Ratio' + suffix, ratio_low, ratio_high) if use_ratio else 1.0
    sp_pin = 'SPCascade' if mode == 'CasRat' else 'SP' + suffix
    raw_sp = pv if track_pv else read(sp_pin) * ratio
    sp = real(clamp(raw_sp, sp_low, sp_high))
    if not track_pv:
        flag(sp_pin + 'Inv', raw_sp < sp_low or raw_sp > sp_high)
    sp_hi, sp_lo = sp >= sp_high, sp <= sp_low
    pv_pct, sp_pct = (0.0, 0.0) if pv_span <= 0 else (
        real((pv - pv_low) * 100 / pv_span), real((sp - pv_low) * 100 / pv_span))
    cv_lo, cv_hi = read('CVLLimit'), read('CVHLimit')
    flag('CVLimitsInv', not 0 <= cv_lo < cv_hi <= 100)
    cv_lo = clamp(cv_lo, 0.0, 100.0)
    cv_hi = clamp(cv_hi, cv_lo, 100.0)
    rate_up, rate_down = read('CVROCPosLimit'), read('CVROCNegLimit')
    flag('CVROCLimitInv', min(rate_up, rate_down) < 0)
    manual_limits = mode == 'Manual' and read('CVManLimiting')
    cv_min, cv_max = (cv_lo, cv_hi) if automatic or manual_limits else (0.0, 100.0)
    cv_prev = previous['cv'] if previous else 0.0
    interval = dt if timing == 1 else engine.fixed_scan_interval()
    model = (gain, tc, deadtime, response, timing, interval)
    reset_model = (previous is None or initializing or previous['model'] != model or read('ModelInit'))
    if automatic and previous and previous['mode'] not in ('Auto', 'CasRat'):
        reset_model = True
    history = None if reset_model else previous
    bias = pv_pct - gain * cv_prev if history is None else history['bias']
    filtered = gain * cv_prev if history is None else history['filter']
    demand = filtered if history is None else history['demand']
    if initializing:
        candidate = clamp((read('CVInitValue') - cv_eu_low) * 100 / cv_span, 0.0, 100.0)
    elif automatic:
        candidate = cv_prev
        if history and dt:
            marks = history['marks']
            edge = max(0, bisect_right(marks, (clock - deadtime, float('inf'))) - 1)
            disturbance = pv_pct - (marks[edge][1] + bias)
            demand = sp_pct - disturbance - bias
            filtered = _lag(demand, history['demand'], history['filter'], dt, response)
            # T*s+1 on the filtered demand, with the derivative from the filter equation.
            candidate = (filtered + tc * (demand - filtered) / response) / gain
    else:
        pin = {'Hand': 'HandFB', 'Override': 'CVOverrideValue'}.get(mode, 'CV' + suffix)
        candidate = read(pin)
        flag(pin + 'Inv', not cv_min <= candidate <= cv_max)

    if not initializing and not (cv_fault or cv_span == 0):
        if ((read('WindupHIn') and candidate > cv_prev)
                or (read('WindupLIn') and candidate < cv_prev)):
            candidate = cv_prev
    hi_alarm, lo_alarm = candidate > cv_hi, candidate < cv_lo
    rise = bool(not initializing and dt and rate_up > 0 and candidate - cv_prev > rate_up * dt)
    fall = bool(not initializing and dt and rate_down > 0 and cv_prev - candidate > rate_down * dt)
    if not initializing:
        if (automatic or manual_limits) and rise:
            candidate = cv_prev + rate_up * dt
        if (automatic or manual_limits) and fall:
            candidate = cv_prev - rate_down * dt
        candidate = clamp(candidate, cv_min, cv_max)
    cv = real(candidate)
    track_cv = automatic and read('CVTrackReq') and not initializing
    sent = bound('CVTrackValue', 0.0, 100.0) if track_cv else cv
    if initializing or not automatic:
        # Align the controller filter for a manual-to-automatic transfer.
        demand = filtered = gain * sent
        predicted = history['plant'] if history else filtered
        bias = pv_pct - predicted
    model_state = _retain_model(history, model, clock, sent, gain, tc, deadtime, dt)

    reset_program = read('ProgValueReset')
    if program or mode == 'CasRat' or track_pv:
        record['SPOper'] = sp
    if initializing or program or mode != 'Manual':
        record['CVOper'] = cv
    if reset_program:
        record.update(SPProg=sp, CVProg=cv)
    for pin in (*OPERATOR, *(PROGRAM if reset_program else ()), 'ProgValueReset', 'ModelInit'):
        record[pin] = False
    windup = not (initializing or cv_fault or cv_span == 0)
    record.update(EnableIn=True, EnableOut=True, ProgOper=program, CV=cv,
                  CVEU=real(cv_eu_low + cv_span * cv / 100), DeltaCV=real(cv - cv_prev),
                  CVInitializing=initializing, CVHAlarm=hi_alarm and not initializing,
                  CVLAlarm=lo_alarm and not initializing, CVROCPosAlarm=rise, CVROCNegAlarm=float(fall),
                  SP=sp, SPHAlarm=sp_hi, SPLAlarm=sp_lo, PVPercent=pv_pct, SPPercent=sp_pct,
                  E=real(sp - pv), EPercent=real(sp_pct - pv_pct), InitPrimary=initializing or mode != 'CasRat',
                  WindupHOut=windup and (sp_hi or (hi_alarm if gain >= 0 else lo_alarm)),
                  WindupLOut=windup and (sp_lo or (lo_alarm if gain >= 0 else hi_alarm)),
                  Ratio=ratio, RatioHAlarm=use_ratio and raw_ratio > ratio_high,
                  RatioLAlarm=use_ratio and raw_ratio < ratio_low, DeltaT=dt,
                  Status1=(status | 1) if status or timing_status else 0,
                  Status2=bit_value(timing_status & ~1, 'DINT'))
    record.update({name: name == mode for name in MODES})
    engine.set_instruction_state(identity, dict(model_state, at=now, clock=clock, program=program,
                                               mode=mode, cv=cv, cv_fault=cv_fault, bias=bias,
                                               filter=filtered, demand=demand))


def description():
    return dict(profile='v35-5580-imc-software', instructions=['IMC'], languages=['ST', 'FBD'],
                record=dict(FIELDS), native_runtime_parity=False,
                status_aliases={name:f'{word}.{bit}' for name, (word, bit) in STATUS_ALIASES.items()},
                solver='First-order nonintegrating model with sampled transport delay, disturbance bias and response filter',
                remaining=['Integrating approximation', 'Autotune', 'Real-time sampling', 'Native numeric and lifecycle parity'])
