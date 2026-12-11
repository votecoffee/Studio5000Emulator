"""LPF and HPF software profiles with shared bilinear sections."""
import math

from .integer_math import CONTROLLERS,bit_value
from .model import ModelError,coerce
from .real_math import real

TYPES = {'LPF': 'FILTER_LOW_PASS', 'HPF': 'FILTER_HIGH_PASS'}
INSTRUCTIONS = frozenset(TYPES)
FIELDS={'EnableIn':'BOOL','In':'REAL','Initialize':'BOOL','WLag':'REAL','Order':'REAL',
        'TimingMode':'DINT','OversampleDT':'REAL','RTSTime':'DINT','RTSTimeStamp':'DINT',
        'EnableOut':'BOOL','Out':'REAL','DeltaT':'REAL','Status':'DINT'}
STATUS_ALIASES={'InstructFault':0,'WLagInv':1,'OrderInv':2,'TimingModeInv':27,
                'RTSMissed':28,'RTSTimeInv':29,'RTSTimeStampInv':30,'DeltaTInv':31}
SCHEMAS = {
    'FILTER_LOW_PASS': FIELDS,
    'FILTER_HIGH_PASS': {('WLead' if name == 'WLag' else name): kind for name, kind in FIELDS.items()},
}
RECORD_STATUS_ALIASES = {
    'FILTER_LOW_PASS': STATUS_ALIASES,
    'FILTER_HIGH_PASS': {('WLeadInv' if name == 'WLagInv' else name): bit for name, bit in STATUS_ALIASES.items()},
}
RECORD_STATUS_BITS = {
    dtype: {name.lower(): bit for name, bit in aliases.items()}
    for dtype, aliases in RECORD_STATUS_ALIASES.items()
}
STATUS_BITS = RECORD_STATUS_BITS['FILTER_LOW_PASS']
LOWER={1:1e-7,2:1e-5,3:0.001}
MAX_DT=real(4194.303)


def default(dtype='FILTER_LOW_PASS'):
    return {name:(name=='EnableIn') if kind=='BOOL' else float(name=='Order') if kind=='REAL'
            else int(name=='RTSTime') for name,kind in SCHEMAS[dtype].items()}


def validate(engine,op,scope):
    dtype = TYPES[op.name]
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError(f'{op.name} requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 1:
        raise ModelError(f'{op.name} requires one {dtype} tag')
    key, parts, actual = engine.memory.check_writable(op.args[0], scope)
    obj = engine.memory.at(key, parts)
    if actual != dtype or not isinstance(obj, dict) or set(obj) != set(SCHEMAS[dtype]):
        raise ModelError(f'{op.name} requires one writable logical {dtype} record')
    if dtype.lower() in engine.project.udts:
        raise ModelError(f'Redefined {dtype} structures remain unqualified')
    return key,parts,obj


def prescan(engine,op,scope):
    _,_,obj=validate(engine,op,scope);obj.update(EnableIn=False,EnableOut=False)


def seed(order, value, *, high_pass=False):
    output = 0.0 if high_pass else value
    if order == 1:
        return [[value, output]]
    if order == 2:
        return [[value, value, output, output]]
    # The biquad in order three receives the first section's steady output.
    return [[value, output], [output] * 4]


def advance(order, r, value, sections, *, high_pass=False):
    """Bilinear transform s=2/DT*(1-z^-1)/(1+z^-1); no prewarping.

    The documented analog denominators factor into a first-order section and/or
    a biquad with damping sqrt(2) (order 2) or 1 (order 3). Hidden state and
    coefficients use host doubles; only public operands/results are float32.
    """
    result=[]
    if order in (1,3):
        xp, yp = sections[0]
        feed = value - xp if high_pass else r * (value + xp)
        out = ((1-r)*yp + feed)/(1+r)
        result.append([value,out]);value=out
    if order in (2,3):
        xp,xpp,yp,ypp=sections[-1];damping=math.sqrt(2) if order==2 else 1.0
        den=1+damping*r+r*r
        feed = value - 2*xp + xpp if high_pass else r*r*(value + 2*xp + xpp)
        out = (feed - 2*(r*r-1)*yp - (1-damping*r+r*r)*ypp)/den
        result.append([value,xp,out,yp]);value=out
    if not all(math.isfinite(v) for section in result for v in section):
        name = 'HPF' if high_pass else 'LPF'
        raise ModelError(f'{name} nonfinite internal state')
    return real(value),result


def execute(engine,op,scope):
    key, parts, obj = validate(engine, op, scope)
    high_pass = op.name == 'HPF'
    fields = SCHEMAS[TYPES[op.name]]
    identity = ('ST-HIGH-PASS' if high_pass else 'ST-LOW-PASS', key, tuple(parts))
    state=engine.last_timer.get(identity);now=engine.time_ms
    def read(name):
        value=obj[name];kind=fields[name]
        expected=(bool,) if kind=='BOOL' else (int,) if kind=='DINT' else (int,float)
        if type(value) not in expected:raise ModelError(f'{op.name} {name} is unknown or has the wrong value type')
        return value if kind=='BOOL' else coerce(value,'DINT') if kind=='DINT' else real(value)
    mode=read('TimingMode')
    if mode==2:raise ModelError(f'{op.name} real time sampling mode remains unqualified')
    value,initialize,requested,frequency=read('In'),read('Initialize'),read('Order'),read('WLead' if high_pass else 'WLag')
    order=int(requested) if requested in (1.0,2.0,3.0) else 1
    status=0 if requested==order else 5
    if mode==0:
        scheduler=engine._task_scheduler
        task=next((t for t in scheduler.tasks if t.name==engine._executing_task),None) if scheduler else None
        elapsed=now-state['at'] if state is not None else 0
        if elapsed<0:raise ModelError(f'{op.name} simulation clock moved backwards')
        dt=real((task.period if task is not None and task.kind=='Periodic' else elapsed)/1000)
    elif mode==1:dt=read('OversampleDT')
    else:status|=(1<<27)|1;dt=0.0
    if not 0<=dt<=MAX_DT:status|=(1<<31)|1;dt=0.0
    if dt>0:
        low,high=LOWER[order]/dt,0.7*math.pi/dt
        if not low<=frequency<=high:status|=3;frequency=min(high,max(low,frequency))
    if state is None or initialize or state['order']!=order:
        out = value if initialize or not high_pass else 0.0
        sections = seed(order, value, high_pass=high_pass)
    elif dt==0:out,sections=state['out'],state['sections']
    else:out,sections=advance(order,frequency*dt/2,value,state['sections'],high_pass=high_pass)
    obj.update(EnableIn=True,EnableOut=True,Out=out,DeltaT=dt,Status=bit_value(status,'DINT'))
    engine.set_instruction_state(identity, dict(at=now,order=order,out=out,sections=sections))


def description(name='LPF'):
    dtype = TYPES[name]
    return dict(profile=f'v35-5580-ST-{name}-bilinear-software',language='ST',languages=['ST','FBD'],instructions=[name],record=dict(SCHEMAS[dtype]),
                status_aliases={alias:'Status.'+str(bit) for alias,bit in RECORD_STATUS_ALIASES[dtype].items()},
                solver='Explicit software approximation: bilinear first/second-order sections without prewarping; not verified native coefficients',
                orders='1: one pole; 2: Butterworth biquad; 3: one pole followed by damping-one biquad',
                arithmetic='Float32 public inputs/results; host-double coefficients and hidden section histories',
                timing='Mode 0: configured Periodic task period, otherwise elapsed whole simulated milliseconds; mode 1: OversampleDT',
                disabled='Zero interval holds history/output; invalid interval/mode holds with status; first/Initialize/order changes reseed',
                parameters='Order outside exact 1/2/3 uses 1 with Status.0/.2; internal cutoff clamps to order-specific bounds with Status.0/.1; inputs retained',
                lifecycle='Run clears history; Initialize sets Out to In; first call and order changes seed from In and use the filter response to a constant; skipped calls retain state; rollback/replacement preserve histories',
                native_runtime_parity=False,
                remaining=['Native discrete recurrence, coefficients, precision and transitions','Real time sampling/module timestamps and RTS diagnostics',
                           'Packed layouts, other profiles and NTCH','Native nonfinite, overflow/status/fault, first-scan and postscan behavior'])
