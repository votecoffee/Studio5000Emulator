"""Enhanced PID velocity regulation shared by Structured Text and FBD."""
from .analog_conditions import level_condition, roc_conditions, sample_roc
from .integer_math import CONTROLLERS, bit_value
from .model import ModelError
from .real_math import real
from .st_accumulate import MAX_REAL, _interval
from .st_select import program_control

INSTRUCTIONS = frozenset(('PIDE',))
LEVELS = ('HH', 'H', 'L', 'LL')
PROGRAM = ('ProgProgReq', 'ProgOperReq', 'ProgCasRatReq', 'ProgAutoReq',
           'ProgManualReq', 'ProgOverrideReq', 'ProgHandReq')
OPERATOR = ('OperProgReq', 'OperOperReq', 'OperCasRatReq', 'OperAutoReq', 'OperManualReq')
AUTOTUNE = ('AtuneAcquire', 'AtuneStart', 'AtuneUseGains', 'AtuneAbort', 'AtuneUnacquire')
MODES = ('CasRat', 'Auto', 'Manual', 'Override', 'Hand')
REAL_OUTPUTS = ('CVEU', 'CV', 'SP', 'SPPercent', 'PVPercent', 'E', 'EPercent', 'Ratio', 'DeltaT')
BOOL_OUTPUTS = (
    'EnableOut', 'CVInitializing', 'CVHAlarm', 'CVLAlarm', 'CVROCAlarm', 'SPHAlarm', 'SPLAlarm',
    'InitPrimary', 'WindupHOut', 'WindupLOut', 'RatioHAlarm', 'RatioLAlarm', 'ZCDeadbandOn',
    *(prefix + level + 'Alarm' for prefix in ('PV', 'Dev') for level in LEVELS),
    'PVROCPosAlarm', 'PVROCNegAlarm', 'ProgOper', *MODES,
    'AtuneReady', 'AtuneOn', 'AtuneDone', 'AtuneAborted', 'AtuneBusy',
)
OUTPUTS = (*REAL_OUTPUTS, *BOOL_OUTPUTS, 'Status1', 'Status2')
FIELDS = {
    **dict.fromkeys(('EnableIn', 'PVFault', 'UseRatio', 'CVFault', 'CVInitReq', 'CVSetPrevious',
                     'CVManLimiting', 'FFSetPrevious', 'HandFBFault', 'WindupHIn', 'WindupLIn',
                     'ControlAction', 'DependIndepend', 'PVEProportional', 'PVEDerivative', 'DSmoothing',
                     'PVTracking', 'ZCOff', 'AllowCasRat', 'ManualAfterInit', 'ProgValueReset',
                     *PROGRAM, *OPERATOR, *AUTOTUNE, *BOOL_OUTPUTS), 'BOOL'),
    **dict.fromkeys(('PV', 'PVEUMax', 'PVEUMin', 'SPProg', 'SPOper', 'SPCascade', 'SPHLimit', 'SPLLimit',
                     'RatioProg', 'RatioOper', 'RatioHLimit', 'RatioLLimit', 'CVInitValue', 'CVProg',
                     'CVOper', 'CVOverride', 'CVPrevious', 'CVEUMax', 'CVEUMin', 'CVHLimit', 'CVLLimit',
                     'CVROCLimit', 'FF', 'FFPrevious', 'HandFB', 'PGain', 'IGain', 'DGain', 'ZCDeadband',
                     'PVDeadband', 'PVROCPosLimit', 'PVROCNegLimit', 'PVROCPeriod', 'DevDeadband',
                     *(prefix + level + 'Limit' for prefix in ('PV', 'Dev') for level in LEVELS),
                     'OversampleDT', *REAL_OUTPUTS), 'REAL'),
    **dict.fromkeys(('TimingMode', 'RTSTime', 'RTSTimeStamp', 'Status1', 'Status2'), 'DINT'),
}
STATUS1 = (
    'InstructFault', 'PVFaulted', 'CVFaulted', 'HandFBFaulted', 'PVSpanInv', 'SPProgInv', 'SPOperInv',
    'SPCascadeInv', 'SPLimitsInv', 'RatioProgInv', 'RatioOperInv', 'RatioLimitsInv', 'CVProgInv',
    'CVOperInv', 'CVOverrideInv', 'CVPreviousInv', 'CVEUSpanInv', 'CVLimitsInv', 'CVROCLimitInv',
    'FFInv', 'FFPreviousInv', 'HandFBInv', 'PGainInv', 'IGainInv', 'DGainInv', 'ZCDeadbandInv',
    'PVDeadbandInv', 'PVROCLimitsInv', 'DevHLLimitsInv', 'DevDeadbandInv',
)
STATUS_ALIASES = {
    **{name: ('Status1', bit) for bit, name in enumerate(STATUS1)},
    **{name: ('Status2', bit) for bit, name in enumerate(
        ('TimingModeInv', 'RTSMissed', 'RTSTimeInv', 'RTSTimeStampInv', 'DeltaTInv'), 27)},
}
STATUS_BITS = {name.lower(): location for name, location in STATUS_ALIASES.items()}


def default():
    value = {name: False if dtype == 'BOOL' else 0.0 if dtype == 'REAL' else 0
             for name, dtype in FIELDS.items()}
    value.update(EnableIn=True, PVEDerivative=True, RTSTime=1, PVEUMax=100.0, SPHLimit=100.0,
                 CVEUMax=100.0, CVHLimit=100.0, RatioProg=1.0, RatioOper=1.0,
                 RatioLLimit=1.0, RatioHLimit=1.0)
    for level in LEVELS:
        value['PV' + level + 'Limit'] = MAX_REAL if level.startswith('H') else -MAX_REAL
        value['Dev' + level + 'Limit'] = MAX_REAL
    return value


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('PIDE requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 1:
        raise ModelError('PIDE requires one PID_ENHANCED tag')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    record = engine.memory.at(key, parts)
    if dtype != 'PID_ENHANCED' or not isinstance(record, dict) or set(record) != set(FIELDS):
        raise ModelError('PIDE requires one writable logical PID_ENHANCED record')
    if 'pid_enhanced' in engine.project.udts:
        raise ModelError('Redefined PID_ENHANCED structures remain unqualified')
    return key, parts, record


def prescan(engine, op, scope):
    _, _, record = validate(engine, op, scope)
    record.update(EnableIn=False, EnableOut=False)


def clamp(value, low, high):
    return min(high, max(low, value))


def _mode(read, previous):
    program = program_control(previous['program'] if previous else False, read('ProgProgReq'),
                              read('ProgOperReq'), read('OperProgReq') and not read('OperOperReq'),
                              read('OperOperReq'))
    if read('ProgHandReq'):
        return program, 'Hand'
    if read('ProgOverrideReq'):
        return program, 'Override'
    prefix = 'Prog' if program else 'Oper'
    for name in ('Manual', 'Auto', 'CasRat'):
        if (name != 'CasRat' or read('AllowCasRat')) and read(prefix + name + 'Req'):
            return program, name
    old = previous['mode'] if previous else 'Manual'
    if old in ('Hand', 'Override') or (old == 'CasRat' and not read('AllowCasRat')):
        old = 'Manual'
    return program, old


def _velocity(error, proportional, derivative, previous, dt, dependent, gains):
    kp, ki, kd = gains
    delta_p = kp * (proportional - previous['p'])
    if dependent:
        ki = kp / ki if ki else 0.0
        kd *= kp
    delta_i = (ki / 60) * error * dt
    delta_d = (60 * kd * (derivative - 2 * previous['d'] + previous['d2']) / dt) if dt else 0.0
    return delta_p + delta_i + delta_d


def _alarms(record, read, flag, previous, now, pv, sp, pv_ok):
    pv_band, dev_band = read('PVDeadband'), read('DevDeadband')
    flag('PVDeadbandInv', pv_band < 0)
    flag('DevDeadbandInv', dev_band < 0)
    result = {}
    for level in LEVELS:
        high = level.startswith('H')
        pv_limit, dev_limit = read('PV' + level + 'Limit'), read('Dev' + level + 'Limit')
        flag('DevHLLimitsInv', dev_limit < 0)
        for prefix, value, limit, band in (('PV', pv, pv_limit, pv_band),
                                           ('Dev', pv - sp, max(0.0, dev_limit) * (1 if high else -1), dev_band)):
            pin = prefix + level + 'Alarm'
            result[pin] = pv_ok and level_condition(value, limit, max(0.0, band) if record[pin] else 0.0,
                                                     high=high)
    period, positive, negative = (read(pin) for pin in ('PVROCPeriod', 'PVROCPosLimit', 'PVROCNegLimit'))
    flag('PVROCLimitsInv', min(period, positive, negative) < 0)
    roc = sample_roc(previous['roc'] if previous else None, max(0.0, period) if pv_ok else 0.0, pv, now)
    rate = roc.rate if roc and roc.rate is not None else 0.0
    result['PVROCPosAlarm'], result['PVROCNegAlarm'] = roc_conditions(rate, positive, negative)
    return result, roc


def execute(engine, op, scope):
    key, parts, record = validate(engine, op, scope)
    identity = ('ST-PIDE', key, tuple(parts))
    previous = engine.last_timer.get(identity)

    def read(pin):
        value, dtype = record[pin], FIELDS[pin]
        if dtype == 'REAL':
            return real(value)
        if type(value) is (bool if dtype == 'BOOL' else int):
            return value
        raise ModelError(f'PIDE {pin} is unknown or has the wrong value type')

    mode_value = read('TimingMode')
    if mode_value == 2 or read('DSmoothing') or any(map(read, AUTOTUNE)):
        raise ModelError('PIDE real-time sampling, derivative smoothing and autotune remain unqualified')
    now, dt, timing_status = _interval(engine, 'PIDE', mode_value, read, previous)
    status = 0

    def flag(name, condition):
        nonlocal status
        if condition:
            status |= 1 << STATUS_ALIASES[name][1]
        return condition

    def bounded(pin, low, high):
        value = read(pin)
        flag(pin + 'Inv', not low <= value <= high)
        return clamp(value, low, high)

    program, mode = _mode(read, previous)
    suffix = 'Prog' if program else 'Oper'
    pv = read('PV')
    pv_low, pv_high = read('PVEUMin'), read('PVEUMax')
    cv_low_eu, cv_high_eu = read('CVEUMin'), read('CVEUMax')
    pv_fault = flag('PVFaulted', read('PVFault'))
    cv_fault = flag('CVFaulted', read('CVFault'))
    flag('HandFBFaulted', read('HandFBFault'))
    pv_span_bad = flag('PVSpanInv', pv_high <= pv_low)
    cv_span_bad = flag('CVEUSpanInv', cv_high_eu == cv_low_eu)
    sp_low, sp_high = read('SPLLimit'), read('SPHLimit')
    bad_sp_limits = flag('SPLimitsInv', sp_high < sp_low or sp_low < pv_low or sp_high > pv_high)
    sp_high = max(sp_low, sp_high)
    ratio_low, ratio_high = read('RatioLLimit'), read('RatioHLimit')
    bad_ratio = flag('RatioLimitsInv', ratio_low < 0 or ratio_high < ratio_low)
    ratio_low = max(0.0, ratio_low)
    ratio_high = max(ratio_low, ratio_high)
    if (pv_fault or cv_fault or pv_span_bad or cv_span_bad or bad_sp_limits or timing_status
            or (mode == 'CasRat' and read('UseRatio') and bad_ratio)) and mode in ('Auto', 'CasRat'):
        mode = 'Manual'

    initializing = (previous is None or read('CVInitReq')) and not (cv_fault or cv_span_bad)
    if initializing and read('ManualAfterInit') and mode in ('Auto', 'CasRat'):
        mode = 'Manual'
    automatic = mode in ('Auto', 'CasRat')
    tracking = not automatic and read('PVTracking') and not pv_fault
    use_ratio = mode == 'CasRat' and read('UseRatio')
    requested_ratio = read('Ratio' + suffix)
    ratio = bounded('Ratio' + suffix, ratio_low, ratio_high) if use_ratio else 1.0
    sp_pin = 'SPCascade' if mode == 'CasRat' else 'SP' + suffix
    requested_sp = pv if tracking else read(sp_pin) * ratio
    sp_hi, sp_lo = requested_sp > sp_high, requested_sp < sp_low
    if not tracking:
        flag(sp_pin + 'Inv', sp_hi or sp_lo)
    sp = real(clamp(requested_sp, sp_low, sp_high))
    pv_pct, sp_pct = (0.0, 0.0) if pv_span_bad else (
        real((pv - pv_low) * 100 / (pv_high - pv_low)),
        real((sp - pv_low) * 100 / (pv_high - pv_low)))
    reverse = read('ControlAction')
    direction = -1 if reverse else 1
    error_eu = (sp - pv) * direction
    error = (sp_pct - pv_pct) * direction
    proportional = -pv_pct * direction if read('PVEProportional') else error
    derivative = -pv_pct * direction if read('PVEDerivative') else error
    gains = tuple(bounded(pin, 0.0, MAX_REAL) for pin in ('PGain', 'IGain', 'DGain'))
    zc_band = bounded('ZCDeadband', 0.0, MAX_REAL)
    ff = bounded('FF', -100.0, 100.0)

    low, high = read('CVLLimit'), read('CVHLimit')
    flag('CVLimitsInv', not 0 <= low <= high <= 100)
    low = clamp(low, 0.0, 100.0)
    high = clamp(high, low, 100.0)
    rate_limit = bounded('CVROCLimit', 0.0, MAX_REAL)
    limit_manual = mode == 'Manual' and read('CVManLimiting')
    cv_min, cv_max = (low, high) if automatic or limit_manual else (0.0, 100.0)
    cv_prev = previous['cv'] if previous else clamp(read('CV'), 0.0, 100.0)
    err_prev = previous['error'] if previous else error_eu
    zc = False
    settled = False
    if initializing:
        candidate = clamp((read('CVInitValue') - cv_low_eu) * 100 / (cv_high_eu - cv_low_eu), 0.0, 100.0)
    elif automatic:
        if read('CVSetPrevious'):
            cv_prev = bounded('CVPrevious', cv_min, cv_max)
        ff_prev = bounded('FFPrevious', -100.0, 100.0) if read('FFSetPrevious') else previous['ff']
        settled = not previous['initializing'] and previous['mode'] in ('Auto', 'CasRat')
        zc = settled and zc_band > 0.0 and abs(error_eu) <= zc_band and (
            read('ZCOff') or previous['zc'] or (err_prev < 0 <= error_eu or err_prev > 0 >= error_eu))
        candidate = cv_prev + ff - ff_prev
        if not zc:
            baseline = previous if settled else {'p': proportional, 'd': derivative, 'd2': derivative}
            candidate += _velocity(error, proportional, derivative, baseline, dt, read('DependIndepend'), gains)
        if read('WindupHIn') and candidate > cv_prev or read('WindupLIn') and candidate < cv_prev:
            candidate = cv_prev
    else:
        pin = {'Override': 'CVOverride', 'Hand': 'HandFB'}.get(mode, 'CV' + suffix)
        requested = read(pin)
        flag(pin + 'Inv', not cv_min <= requested <= cv_max)
        candidate = requested

    hi_alarm, lo_alarm = candidate > high, candidate < low
    if not initializing:
        candidate = clamp(candidate, cv_min, cv_max)
    rate_alarm = bool(not initializing and dt and rate_limit and abs(candidate - cv_prev) > rate_limit * dt)
    if rate_alarm and (automatic or limit_manual):
        distance = rate_limit * dt
        candidate = clamp(clamp(candidate, cv_prev - distance, cv_prev + distance), cv_min, cv_max)
    cv = real(candidate)
    cveu = real(cv_low_eu + cv * (cv_high_eu - cv_low_eu) / 100)
    alarms, roc = _alarms(record, read, flag, previous, now, pv, sp, not pv_fault and not pv_span_bad)
    reset_program = read('ProgValueReset')
    if program or mode == 'CasRat' or tracking:
        record['SPOper'] = sp
    if reset_program and (not program or mode == 'CasRat' or tracking):
        record['SPProg'] = sp
    if initializing or program or mode != 'Manual':
        record['CVOper'] = cv
    if reset_program and (not program or mode != 'Manual' or initializing):
        record['CVProg'] = cv
    for pin in (*OPERATOR, *(PROGRAM if reset_program else ())):
        record[pin] = False
    record.update(alarms, EnableIn=True, EnableOut=True, ProgOper=program, CV=cv, CVEU=cveu,
                  CVInitializing=initializing, CVHAlarm=hi_alarm and not initializing,
                  CVLAlarm=lo_alarm and not initializing, CVROCAlarm=rate_alarm, SP=sp,
                  SPHAlarm=sp_hi, SPLAlarm=sp_lo, PVPercent=pv_pct, SPPercent=sp_pct,
                  E=real(error_eu), EPercent=real(error), InitPrimary=initializing or mode != 'CasRat',
                  WindupHOut=not (cv_fault or initializing or cv_span_bad) and (sp_hi or (lo_alarm if reverse else hi_alarm)),
                  WindupLOut=not (cv_fault or initializing or cv_span_bad) and (sp_lo or (hi_alarm if reverse else lo_alarm)),
                  Ratio=ratio, RatioHAlarm=use_ratio and requested_ratio > ratio_high,
                  RatioLAlarm=use_ratio and requested_ratio < ratio_low, ZCDeadbandOn=zc,
                  DeltaT=dt, Status1=(status | 1) if status or timing_status else 0,
                  Status2=bit_value(timing_status & ~1, 'DINT'))
    record.update({name: mode == name for name in MODES})
    engine.set_instruction_state(identity, dict(at=now, program=program, mode=mode, cv=cv, ff=ff,
                                               p=proportional, d=derivative, d2=previous['d'] if settled else derivative,
                                               roc=roc, initializing=initializing, zc=zc, error=error_eu))


def description():
    return dict(profile='v35-5580-pide-software', instructions=['PIDE'], languages=['ST', 'FBD'],
                record=dict(FIELDS), native_runtime_parity=False,
                status_aliases={name:f'{word}.{bit}' for name, (word, bit) in STATUS_ALIASES.items()},
                solver='Independent or dependent velocity PID with percent scaling, mode requests and CV limits',
                remaining=['Autotune', 'Real-time sampling', 'Derivative smoothing', 'Native numeric and lifecycle parity'])
