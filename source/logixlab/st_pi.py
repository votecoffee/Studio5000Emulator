"""Bounded PI regulator; native coefficients, rounding and lifecycle unqualified."""
import math
from .integer_math import CONTROLLERS,bit_value
from .model import ModelError,coerce
from .real_math import real
from .st_accumulate import _interval, trapezoid
from .st_filter import first_order_output

TYPES={'PI':'PROP_INT','SOC':'SEC_ORDER_CONTROLLER'}
INSTRUCTIONS=frozenset(TYPES)
FIELDS={'EnableIn':'BOOL','In':'REAL','Initialize':'BOOL','InitialValue':'REAL','Kp':'REAL','Wld':'REAL',
        'HighLimit':'REAL','LowLimit':'REAL','HoldHigh':'BOOL','HoldLow':'BOOL',
        'ShapeKpPlus':'REAL','ShapeKpMinus':'REAL','KpInRange':'REAL',
        'ShapeWldPlus':'REAL','ShapeWldMinus':'REAL','WldInRange':'REAL',
        'NonLinearMode':'BOOL','ParabolicLinear':'BOOL','TimingMode':'DINT','OversampleDT':'REAL',
        'RTSTime':'DINT','RTSTimeStamp':'DINT','EnableOut':'BOOL','Out':'REAL',
        'HighAlarm':'BOOL','LowAlarm':'BOOL','DeltaT':'REAL','Status':'DINT'}
STATUS_ALIASES={'InstructFault':0,'KpInv':1,'WldInv':2,'HighLowLimsInv':3,
                'ShapeKpPlusInv':4,'ShapeKpMinusInv':5,'KpInRangeInv':6,
                'ShapeWldPlusInv':7,'ShapeWldMinusInv':8,'WldInRangeInv':9,
                'TimingModeInv':27,'RTSMissed':28,'RTSTimeInv':29,'RTSTimeStampInv':30,'DeltaTInv':31}
STATUS_BITS={name.lower():bit for name,bit in STATUS_ALIASES.items()}
SOC_FIELDS = {
    **{name:kind for name,kind in FIELDS.items() if name not in
       ('Kp','Wld','ShapeKpPlus','ShapeKpMinus','KpInRange','ShapeWldPlus','ShapeWldMinus',
        'WldInRange','NonLinearMode','ParabolicLinear')},
    **dict.fromkeys(('Gain','WLag','WLead','ZetaLead'),'REAL'),
}
SCHEMAS = {'PROP_INT':FIELDS, 'SEC_ORDER_CONTROLLER':SOC_FIELDS}
SOC_ALIASES = {
    'InstructFault':0, 'GainInv':1, 'WLagInv':2, 'WLeadInv':3, 'ZetaLeadInv':4,
    'HighLowLimsInv':5,
    **{name:bit for name,bit in STATUS_ALIASES.items() if bit >= 27},
}
RECORD_STATUS_ALIASES = {'PROP_INT':STATUS_ALIASES, 'SEC_ORDER_CONTROLLER':SOC_ALIASES}
RECORD_STATUS_BITS = {dtype:{name.lower():bit for name,bit in aliases.items()}
                      for dtype,aliases in RECORD_STATUS_ALIASES.items()}
MIN_GAIN=real(2**-126)
MAX_REAL=real(3.4028234663852886e38)
MAX_DT=real(4194.303)


def default(dtype='PROP_INT'):
    obj={name:(name=='EnableIn') if kind=='BOOL' else 0.0 if kind=='REAL' else int(name=='RTSTime')
         for name,kind in SCHEMAS[dtype].items()}
    obj.update(HighLimit=MAX_REAL,LowLimit=-MAX_REAL)
    if dtype=='PROP_INT':
        obj.update(Kp=MIN_GAIN,KpInRange=MAX_REAL,WldInRange=MAX_REAL,
                   ShapeKpPlus=1.0,ShapeKpMinus=1.0,ShapeWldPlus=1.0,ShapeWldMinus=1.0)
    else:
        obj['Gain']=MIN_GAIN
    return obj


def validate(engine,op,scope):
    expected = TYPES[op.name]
    if engine.project.version!='35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError(op.name+' requires the v35 ControlLogix 5580 software profile')
    if len(op.args)!=1:raise ModelError(op.name+' requires one '+expected+' tag')
    key,parts,dtype=engine.memory.check_writable(op.args[0],scope);obj=engine.memory.at(key,parts)
    if dtype!=expected or not isinstance(obj,dict) or set(obj)!=set(SCHEMAS[expected]):
        raise ModelError(op.name+' requires one writable logical '+expected+' record')
    if dtype.lower() in engine.project.udts:raise ModelError('Redefined '+dtype+' structures remain unqualified')
    return key,parts,obj


def prescan(engine,op,scope):
    _,_,obj=validate(engine,op,scope);obj.update(EnableIn=False,EnableOut=False)


def _soc_step(state, value, gain, lag, lead, zeta, dt):
    # Partial fractions: H(s) = D + K/s + R/(s + WLag).
    direct = gain * lag / (lead * lead)
    residue = gain * (2 * zeta * lag / lead - lag * lag / (lead * lead) - 1)
    previous = state['input']
    r = lag * dt / 2
    pole = first_order_output(state['pole'], r * (value + previous), r)
    integral = trapezoid(state['integral'], gain, value, previous, dt)
    return direct * value + residue / lag * pole, integral, pole


def _soc(engine, identity, obj, state, read, bounded, timing):
    now, dt, status = timing
    value, initialize, high, low = (read(name) for name in ('In','Initialize','HighLimit','LowLimit'))
    hold_high, hold_low = read('HoldHigh'), read('HoldLow')
    gain, gain_status = bounded('Gain', MIN_GAIN, MAX_REAL, 1)
    lead_low, lag_low, upper = (1e-5/dt, 1e-7/dt, 0.07*math.pi/dt) if dt > 0 else (MIN_GAIN, MIN_GAIN, MAX_REAL)
    lag, lag_status = bounded('WLag', lag_low, upper, 2)
    lead, lead_status = bounded('WLead', lead_low, upper, 3)
    zeta, zeta_status = bounded('ZetaLead', 0, 10, 4)
    status |= gain_status | lag_status | lead_status | zeta_status
    seeded = state is not None
    state = state or dict(input=0.0, pole=0.0, integral=0.0, out=0.0)
    previous, pole, integral = state['input'], state['pole'], state['integral']
    clamp = lambda val: min(high, max(low, val))
    if high <= low:
        status |= 33
        out, integral, alarms = low, low, (True, True)
    elif initialize:
        out = integral = clamp(read('InitialValue'))
        previous = pole = value
        alarms = (out >= high, out <= low)
    elif not seeded or dt == 0:
        out = clamp(state['out'])
        alarms = (out >= high, out <= low)
    else:
        dynamic, proposed, pole = _soc_step(state,value,gain,lag,lead,zeta,dt)
        if (hold_high and proposed > integral) or (hold_low and proposed < integral):
            proposed = integral
        proposed = clamp(proposed)
        raw = dynamic + proposed
        alarms = (raw >= high, raw <= low)
        out = clamp(raw)
        integral = clamp(integral) if any(alarms) else proposed
        previous = value
        if not math.isfinite(pole):
            raise ModelError('SOC lag state exceeds the finite model')
    out, integral = real(out), real(integral)
    obj.update(EnableIn=True,EnableOut=True,Out=out,HighAlarm=alarms[0],LowAlarm=alarms[1],
               DeltaT=dt,Status=bit_value(status,'DINT'))
    engine.set_instruction_state(identity,dict(at=now,input=previous,pole=pole,integral=integral,out=out))


def execute(engine,op,scope,*,check_destination=None):
    key,parts,obj=validate(engine,op,scope)
    identity=('ST-'+op.name,key,tuple(parts))
    fields=SCHEMAS[TYPES[op.name]]
    state=engine.last_timer.get(identity)
    def read(name):
        value=obj[name];kind=fields[name]
        expected=(bool,) if kind=='BOOL' else (int,) if kind=='DINT' else (int,float)
        if type(value) not in expected:raise ModelError(op.name+' '+name+' is unknown or has the wrong value type')
        return value if kind=='BOOL' else coerce(value,'DINT') if kind=='DINT' else real(value)
    def limit(name, low, high, bit):
        value=read(name)
        return min(high,max(low,value)), 0 if low <= value <= high else 1 | (1 << bit)

    mode=read('TimingMode')
    if mode==2:raise ModelError(op.name+' real time sampling mode remains unqualified')
    now, dt, status = _interval(engine,op.name,mode,read,state)
    if check_destination is not None:
        check_destination(key, parts + ['Status'])
    if op.name=='SOC':
        _soc(engine,identity,obj,state,read,limit,(now,dt,status))
        return

    def bounded(name,low,high,bit):
        nonlocal status
        value, issues = limit(name,low,high,bit)
        status |= issues
        return value
    value,initialize,high,low=read('In'),read('Initialize'),read('HighLimit'),read('LowLimit')
    hold_high,hold_low,nonlinear=read('HoldHigh'),read('HoldLow'),read('NonLinearMode')
    kp=bounded('Kp',MIN_GAIN,MAX_REAL,1);upper=0.7*math.pi/dt if dt>0 else MAX_REAL
    frequency=bounded('Wld',MIN_GAIN,upper,2);pterm=kp*value;sample=value
    if nonlinear:
        parabolic=read('ParabolicLinear')
        plus=bounded('ShapeKpPlus',0.1,10,4);minus=bounded('ShapeKpMinus',0.1,10,5)
        prange=bounded('KpInRange',MIN_GAIN,MAX_REAL,6)
        wplus=bounded('ShapeWldPlus',0,10,7);wminus=bounded('ShapeWldMinus',0,10,8)
        wrange=bounded('WldInRange',MIN_GAIN,MAX_REAL,9)
        shape=plus if value>=0 else minus;ratio=min(1,abs(value)/prange)
        # Use the displayed v35 shaping constants and outside-range P extension.
        kp*=1+(shape-1)*(ratio*ratio*0.333 if parabolic else ratio*0.5)
        signed_range=prange if value>=0 else -prange
        pterm=kp*value if abs(value)<=prange else kp*signed_range+(value-signed_range)*shape
        sample=min(wrange,max(-wrange,value));wshape=wplus if value>=0 else wminus
        ratio=min(1,abs(value)/wrange);frequency*=1+(wshape-1)*(ratio*ratio if parabolic else ratio)
        if not MIN_GAIN<=frequency<=upper:status|=5;frequency=min(upper,max(MIN_GAIN,frequency))
    old_i=state['integral'] if state else 0.0;old_sample=state['input'] if state else 0.0
    clamp=lambda v:min(high,max(low,v))
    if high<=low:
        status|=9;out=integral=low;old_sample=0.0;alarms=(True,True)
    elif initialize:
        out=integral=clamp(read('InitialValue'));old_sample=sample;alarms=(out>=high,out<=low)
    elif state is None:
        out=integral=clamp(0.0);alarms=(out>=high,out<=low)
    elif dt==0:
        out=clamp(state['out']);integral=clamp(old_i);alarms=(out>=high,out<=low)
    else:
        proposed=trapezoid(old_i,kp*frequency,sample,old_sample,dt)
        if (hold_high and proposed>old_i) or (hold_low and proposed<old_i):proposed=old_i
        integral=clamp(proposed);raw=pterm+integral;alarms=(raw>=high,raw<=low);out=clamp(raw)
        if any(alarms):integral=clamp(old_i)
        old_sample=sample
    out,integral=real(out),real(integral)
    obj.update(EnableIn=True,EnableOut=True,Out=out,HighAlarm=alarms[0],LowAlarm=alarms[1],DeltaT=dt,Status=bit_value(status,'DINT'))
    engine.set_instruction_state(identity, dict(at=now,input=old_sample,integral=integral,out=out))


def description():
    return dict(profile='v35-5580-ST-PI-software',language='ST',languages=['ST','FBD'],instructions=['PI'],record=dict(FIELDS),
                status_aliases={name:'Status.'+str(bit) for name,bit in STATUS_ALIASES.items()},
                linear='PTerm=Kp*In; ITerm=previous ITerm+Kp*Wld*(In+previous In)/2*DeltaT; Out=PTerm+ITerm',
                shaping='Linear or parabolic error-based shaping; displayed factors 0.5/0.333 for P and ratio/ratio squared for I',
                extension='Outside proportional range uses shaped Kp*signed range + (In-signed range)*selected ShapeKp, following displayed v35 equation',
                limits='Directional holds affect I only; clamp I/Out; inclusive output saturation discards proposed I; invalid limits force LowLimit and both alarms',
                initialize='Clamp InitialValue into limits and assign Out/I; captures current integral input; invalid limits take precedence',
                timing='Mode 0: Periodic configured period or elapsed whole simulated milliseconds; mode 1 explicit OversampleDT; mode 2 faults',
                parameters='Effective gains/ranges bounded internally; requests retained; minimum positive gain/range is float32 minimum normal',
                lifecycle='First reached call establishes zero I/input/output unless Initialize; prescan clears enables; Run resets; rollback/replacement preserve history',
                arithmetic='Float32 public values and stored history; host-double intermediate coefficients/products; nonlinear display-equation choices not native qualified',
                native_runtime_parity=False,
                remaining=['Native discrete coefficients, shaping constants/extension, gain thresholds, rounding and interacting-condition qualification',
                           'RTS/module timestamps, packed layouts, other profiles and full native status/fault/lifecycle parity',
                           'Separate PID/PIDE execution families'])

def second_order_description():
    return dict(profile='v35-5580-soc-software', languages=['ST','FBD'], instructions=['SOC'],
                record=dict(SOC_FIELDS), native_runtime_parity=False,
                status_aliases={name:'Status.'+str(bit) for name,bit in SOC_ALIASES.items()},
                solver='Bilinear first-order lag and trapezoidal integration with direct lead contribution',
                limits='Clamped initialization, directional integral holds and software anti-windup on output limits',
                remaining=['Native integrator normalization, recurrence and saturation precedence',
                           'RTS, nonfinite propagation and packed layouts'])
