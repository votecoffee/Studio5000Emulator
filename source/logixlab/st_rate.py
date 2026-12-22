"""Bounded RLIM and SCRV with simulated periodic/elapsed time and oversampling."""
import math

from .integer_math import CONTROLLERS,bit_value
from .model import ModelError,coerce
from .real_math import real

TYPES={'RLIM':'RATE_LIMITER','SCRV':'S_CURVE'}
INSTRUCTIONS=frozenset(TYPES)
FIELDS={'EnableIn':'BOOL','In':'REAL','IncRate':'REAL','DecRate':'REAL','ByPass':'BOOL',
        'TimingMode':'DINT','OversampleDT':'REAL','RTSTime':'DINT','RTSTimeStamp':'DINT',
        'EnableOut':'BOOL','Out':'REAL','DeltaT':'REAL','Status':'DINT'}
STATUS_ALIASES={'InstructFault':0,'IncRateInv':1,'DecRateInv':2,'TimingModeInv':27,
                'RTSMissed':28,'RTSTimeInv':29,'RTSTimeStampInv':30,'DeltaTInv':31}
STATUS_BITS={name.lower():bit for name,bit in STATUS_ALIASES.items()}
SCRV_FIELDS = {
    **{name: kind for name,kind in FIELDS.items() if name not in ('IncRate','DecRate','ByPass')},
    **dict.fromkeys(('Initialize','AbsAlgRamp','HoldMode','HoldEnable','S_Mode'),'BOOL'),
    **dict.fromkeys(('InitialValue','AccelRate','DecelRate','JerkRate','Rate'),'REAL'),
}
SCHEMAS = {'RATE_LIMITER': FIELDS, 'S_CURVE': SCRV_FIELDS}
SCRV_STATUS_ALIASES = {
    'InstructFault':0, 'AcceRateInv':1, 'DecelRateInv':2, 'JerkRateInv':3,
    **{name:bit for name,bit in STATUS_ALIASES.items() if bit >= 27},
}
RECORD_STATUS_ALIASES = {'RATE_LIMITER':STATUS_ALIASES, 'S_CURVE':SCRV_STATUS_ALIASES}
RECORD_STATUS_BITS = {dtype:{name.lower():bit for name,bit in aliases.items()}
                      for dtype,aliases in RECORD_STATUS_ALIASES.items()}
MAX_DT=real(4194.303)


def default(dtype='RATE_LIMITER'):
    return {name:(name in ('EnableIn','AbsAlgRamp')) if kind=='BOOL' else 0.0 if kind=='REAL' else int(name=='RTSTime')
            for name,kind in SCHEMAS[dtype].items()}


def validate(engine,op,scope):
    name = op.name
    expected = TYPES[name]
    if engine.project.version!='35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError(name+' requires the v35 ControlLogix 5580 software profile')
    if len(op.args)!=1:raise ModelError(name+' requires one '+expected+' tag')
    key,parts,dtype=engine.memory.check_writable(op.args[0],scope);obj=engine.memory.at(key,parts)
    if dtype!=expected or not isinstance(obj,dict) or set(obj)!=set(SCHEMAS[expected]):
        raise ModelError(name+' requires one writable logical '+expected+' record')
    if dtype.lower() in engine.project.udts:raise ModelError('Redefined '+dtype+' structures remain unqualified')
    return key,parts,obj


def prescan(engine,op,scope):
    _,_,obj=validate(engine,op,scope);obj.update(EnableIn=False,EnableOut=False)


def _interval(engine, name, mode, read, state, now):
    if mode == 0:
        scheduler = engine._task_scheduler
        task = next((t for t in scheduler.tasks if t.name == engine._executing_task), None) if scheduler is not None else None
        elapsed = now - state['at'] if state is not None else 0
        if elapsed < 0:
            raise ModelError(name+' simulation clock moved backwards')
        return real((task.period if task is not None and task.kind == 'Periodic' else elapsed) / 1000), 0
    if mode == 1:
        dt = read('OversampleDT')
        return (dt, 0) if 0 < dt <= MAX_DT else (0.0, (1 << 31) | 1)
    if mode == 2:
        raise ModelError(name+' real time sampling mode remains unqualified')
    return 0.0, (1 << 27) | 1


def _rate_step(previous, target, inc, dec, dt):
    if target >= previous:
        return min(target, previous + inc * dt)
    return max(target, previous - dec * dt)


def _curve_step(previous, rate, target, limit, jerk, dt):
    if limit == 0:
        return previous, 0.0, False
    if jerk == 0 or jerk * dt >= limit:
        output = _rate_step(previous, target, limit, limit, dt)
        return output, (output - previous) / dt, False

    change = jerk * dt
    distance = target - previous
    if rate == 0 and abs(distance) <= change * dt:
        return target, distance / dt, False
    # Limit commanded rate by the remaining braking distance and the
    # per-scan change in rate, then integrate the average of both rates.
    goal = math.copysign(min(limit, math.sqrt(2 * jerk * abs(distance))), distance)
    next_rate = min(rate + change, max(rate - change, goal))
    output = previous + (rate + next_rate) / 2 * dt
    if goal != 0 and (target - output) * distance <= 0:
        return target, 0.0, False
    smoothing = change <= abs(next_rate) < limit
    return output, next_rate, smoothing


def _scrv(engine, identity, obj, state, read, now, dt, status):
    value, absolute = read('In'), read('AbsAlgRamp')
    accel, decel, jerk = (read(name) for name in ('AccelRate','DecelRate','JerkRate'))
    for i, rate in enumerate((accel,decel,jerk), start=1):
        if rate < 0:
            status |= (1 << i) | 1
    accel, decel, jerk = (max(0.0, rate) for rate in (accel,decel,jerk))
    previous, rate = (state['previous'],state['rate']) if state else (0.0,0.0)
    hold = read('HoldEnable')
    mode = state['hold_mode'] if hold and state and state['hold'] else read('HoldMode')
    smooth = state['smooth'] if state else False
    result = previous
    if read('Initialize'):
        result, rate, smooth = read('InitialValue'), 0.0, False
    elif dt > 0:
        opposite_sign = previous != 0 and value != 0 and (previous < 0) != (value < 0)
        target = 0.0 if absolute and opposite_sign else value
        increasing = abs(target) >= abs(previous) if absolute else target >= previous
        limit = accel if increasing else decel
        if hold:
            if mode or jerk == 0 or jerk * dt >= limit:
                rate, smooth = 0.0, False
            else:
                duration = min(dt, abs(rate) / jerk)
                stopped = math.copysign(max(0.0, abs(rate) - jerk * dt), rate)
                result, rate, smooth = previous + (rate + stopped) / 2 * duration, stopped, stopped != 0
        else:
            result, rate, smooth = _curve_step(previous, rate, target, limit, jerk, dt)
    result, rate = real(result), real(rate)
    obj.update(EnableIn=True,EnableOut=True,Out=result,Rate=rate,S_Mode=smooth,DeltaT=dt,Status=bit_value(status,'DINT'))
    engine.set_instruction_state(identity, dict(at=now,previous=result,rate=rate,smooth=smooth,hold=hold,hold_mode=mode))


def execute(engine,op,scope,*,check_destination=None):
    key,parts,obj=validate(engine,op,scope)
    name=op.name
    fields=SCHEMAS[TYPES[name]]
    identity=(('ST-S-CURVE' if name=='SCRV' else 'ST-RATE-LIMITER'),key,tuple(parts))
    state=engine.last_timer.get(identity);now=engine.time_ms
    def read(name):
        value=obj[name];dtype=fields[name]
        expected=(bool,) if dtype=='BOOL' else (int,) if dtype=='DINT' else (int,float)
        if type(value) not in expected:raise ModelError(op.name+' '+name+' is unknown or has the wrong value type')
        if dtype=='BOOL':return value
        if dtype=='DINT':return coerce(value,'DINT')
        try:return real(value)
        except ModelError as error:raise ModelError(op.name+' '+name+' is outside the finite REAL profile') from error
    mode=read('TimingMode')
    dt,status=_interval(engine,name,mode,read,state,now)
    if check_destination is not None:
        check_destination(key, parts + ['Status'])
    if name == 'SCRV':
        _scrv(engine,identity,obj,state,read,now,dt,status)
        return
    value,inc,dec,bypass=read('In'),read('IncRate'),read('DecRate'),read('ByPass')
    status|=(3 if inc<0 else 0)|(5 if dec<0 else 0);inc=max(0.0,inc);dec=max(0.0,dec)
    previous=state['previous'] if state is not None else value
    if bypass or state is None:result=value
    elif dt<=0:result=previous
    else:result=_rate_step(previous,value,inc,dec,dt)
    result=real(result)
    obj.update(EnableIn=True,EnableOut=True,IncRate=inc,DecRate=dec,Out=result,DeltaT=dt,Status=bit_value(status,'DINT'))
    engine.set_instruction_state(identity, dict(at=now,previous=result))


def description():
    return dict(profile='v35-5580-ST-RATE-LIMITER',language='ST',instructions=['RLIM'],record=dict(FIELDS),
                status_aliases={name:('Status.'+str(bit)) for name,bit in STATUS_ALIASES.items()},
                timing='Mode 0: configured period for Periodic tasks, otherwise elapsed simulated milliseconds between reached calls',
                oversampling='Mode 1: each call uses its explicit positive finite OversampleDT, at most float32(4194.303) seconds',
                initialization='First reached call and ByPass set Out and hidden previous output to In',
                calls='ST calls force EnableIn/EnableOut; skipped calls retain values; periodic/oversample repeats can advance at one timestamp',
                history='Hidden per-record previous output and clock; explicit Out writes do not replace this history',
                invalid_inputs='Negative rates written as zero with Status.0/.1/.2; invalid oversample holds with DeltaT=0 and Status.0/.31',
                invalid_mode='Values outside 0..2 hold with DeltaT=0 and Status.0/.27; mode 2 faults as unsupported',
                prescan='Clear enable pair; Run entry resets history, then first call initializes from In',
                rollback='Values and history commit with the whole advance; no native precision/status/fault/layout parity claim',
                native_runtime_parity=False,
                remaining=['Module timestamp/real time sampling mode and RTS status behavior','General FBD graph forms and other controller profiles',
                           'Native skipped-call, timing transitions, invalid-input, precision, overflow and lifecycle qualification'])
