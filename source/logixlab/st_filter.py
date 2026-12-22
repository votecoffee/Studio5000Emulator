"""LPF, HPF, NTCH, LDL2 and LDLG software profiles with shared bilinear sections."""
import math

from .integer_math import CONTROLLERS,bit_value
from .model import ModelError,coerce
from .real_math import real

TYPES = {'LPF': 'FILTER_LOW_PASS', 'HPF': 'FILTER_HIGH_PASS', 'NTCH': 'FILTER_NOTCH', 'LDL2': 'LEAD_LAG_SEC_ORDER', 'LDLG': 'LEAD_LAG'}
FREQUENCIES = {'LPF': 'WLag', 'HPF': 'WLead', 'NTCH': 'WNotch', 'LDL2': 'WLag'}
STATE_KEYS = {'LPF': 'ST-LOW-PASS', 'HPF': 'ST-HIGH-PASS', 'NTCH': 'ST-NOTCH', 'LDL2': 'ST-LEAD-LAG', 'LDLG': 'ST-TIMED-LEAD-LAG'}
INSTRUCTIONS = frozenset(TYPES)
FIELDS={'EnableIn':'BOOL','In':'REAL','Initialize':'BOOL','WLag':'REAL','Order':'REAL',
        'TimingMode':'DINT','OversampleDT':'REAL','RTSTime':'DINT','RTSTimeStamp':'DINT',
        'EnableOut':'BOOL','Out':'REAL','DeltaT':'REAL','Status':'DINT'}
STATUS_ALIASES={'InstructFault':0,'WLagInv':1,'OrderInv':2,'TimingModeInv':27,
                'RTSMissed':28,'RTSTimeInv':29,'RTSTimeStampInv':30,'DeltaTInv':31}
SCHEMAS = {
    'FILTER_LOW_PASS': FIELDS,
    'FILTER_HIGH_PASS': {('WLead' if name == 'WLag' else name): kind for name, kind in FIELDS.items()},
    'FILTER_NOTCH': {
        **{('WNotch' if name == 'WLag' else name): kind for name, kind in FIELDS.items()},
        'QFactor': 'REAL',
    },
    'LEAD_LAG_SEC_ORDER': {**FIELDS, 'WLead': 'REAL', 'ZetaLead': 'REAL', 'ZetaLag': 'REAL'},
    'LEAD_LAG': {name: kind for name, kind in FIELDS.items() if name not in ('Order', 'WLag')}
                | dict(Lead='REAL', Lag='REAL', Gain='REAL', Bias='REAL'),
}
RECORD_STATUS_ALIASES = {
    'FILTER_LOW_PASS': STATUS_ALIASES,
    'FILTER_HIGH_PASS': {('WLeadInv' if name == 'WLagInv' else name): bit for name, bit in STATUS_ALIASES.items()},
    'FILTER_NOTCH': {
        **{('WNotchInv' if name == 'WLagInv' else name): bit for name, bit in STATUS_ALIASES.items()},
        'QFactorInv': 2,
        'OrderInv': 3,
    },
    'LEAD_LAG_SEC_ORDER': {
        **STATUS_ALIASES, 'WLeadInv': 1, 'WLagInv': 2, 'ZetaLeadInv': 3,
        'ZetaLagInv': 4, 'OrderInv': 5, 'WLagRatioInv': 6,
    },
    'LEAD_LAG': {name: bit for name, bit in STATUS_ALIASES.items() if name not in ('WLagInv', 'OrderInv')}
                | dict(LeadInv=1, LagInv=2),
}
RECORD_STATUS_BITS = {
    dtype: {name.lower(): bit for name, bit in aliases.items()}
    for dtype, aliases in RECORD_STATUS_ALIASES.items()
}
STATUS_BITS = RECORD_STATUS_BITS['FILTER_LOW_PASS']
LOWER={1:1e-7,2:1e-5,3:0.001}
NOTCH_LOWER = {2: 1e-7, 4: 0.001}
NOTCH_Q_LIMITS = (0.5, 100.0)
LEAD_LAG_LOWER = {1: 1e-6, 2: 1e-5}
LEAD_LAG_RATIOS = {1: 40, 2: 10}
ZETA_LAG_MIN = real(0.05)
MAX_DT=real(4194.303)
MAX_REAL = real(3.4028234663852886e38)


def default(dtype='FILTER_LOW_PASS'):
    values = {name:(name=='EnableIn') if kind=='BOOL' else float(name=='Order') if kind=='REAL'
              else int(name=='RTSTime') for name,kind in SCHEMAS[dtype].items()}
    if dtype == 'FILTER_NOTCH':
        values.update(Order=2.0, WNotch=MAX_REAL, QFactor=NOTCH_Q_LIMITS[0])
    if dtype == 'LEAD_LAG_SEC_ORDER':
        values.update(Order=2.0, ZetaLag=ZETA_LAG_MIN)
    if dtype == 'LEAD_LAG':
        values['Gain'] = 1.0
    return values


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


def seed(order, value, name):
    if name == 'NTCH':
        return [[value] * 4 for _ in range(order // 2)]
    output = 0.0 if name == 'HPF' else value
    if order == 1:
        return [[value, output]]
    if order == 2:
        return [[value, value, output, output]]
    # The biquad in order three receives the first section's steady output.
    return [[value, output], [output] * 4]


def _advance_biquad(value, history, r, damping, name, lead=None):
    xp, xpp, yp, ypp = history
    r_squared = r * r
    damped = damping * r
    feed = 0.0
    if name in ('HPF', 'NTCH'):
        feed = value - 2*xp + xpp
    if name in ('LPF', 'NTCH', 'LDL2'):
        feed += r_squared * (value + 2*xp + xpp)
    if lead is not None:
        ratio, zeta_lead = lead
        feed += ratio**2 * (value - 2*xp + xpp) + 2*zeta_lead*r*ratio * (value - xpp)
    den = 1 + damped + r_squared
    out = (feed - 2*(r_squared - 1)*yp - (1 - damped + r_squared)*ypp) / den
    return out, [value, xp, out, yp]


def first_order_output(previous, feed, r):
    return ((1 - r) * previous + feed) / (1 + r)


def advance(order, r, value, sections, name, quality=None, lead_lag=None):
    # Bilinear transform without prewarping. Histories and coefficients
    # use host doubles; public operands and results use float32.
    result = []
    if name == 'NTCH':
        for history in sections:
            value, updated = _advance_biquad(value, history, r, 1 / quality, name)
            result.append(updated)
    else:
        if order in (1, 3):
            xp, yp = sections[0]
            feed = value - xp if name == 'HPF' else r * (value + xp)
            if lead_lag is not None:
                feed += lead_lag[0] * (value - xp)
            out = first_order_output(yp, feed, r)
            result.append([value, out])
            value = out
        if order in (2, 3):
            damping = math.sqrt(2) if order == 2 else 1.0
            lead = None
            if lead_lag is not None:
                ratio, zeta_lead, zeta_lag = lead_lag
                damping = 2 * zeta_lag
                lead = ratio, zeta_lead
            value, updated = _advance_biquad(value, sections[-1], r, damping, name, lead)
            result.append(updated)
    if not all(math.isfinite(v) for section in result for v in section):
        raise ModelError(f'{name} nonfinite internal state')
    return real(value), result


def execute(engine,op,scope,*,check_destination=None):
    key, parts, obj = validate(engine, op, scope)
    name = op.name
    dtype = TYPES[name]
    fields = SCHEMAS[dtype]
    notch = name == 'NTCH'
    lead_lag = name == 'LDL2'
    time_constants = name == 'LDLG'
    aliases = RECORD_STATUS_ALIASES[dtype]
    identity = (STATE_KEYS[name], key, tuple(parts))
    state=engine.last_timer.get(identity);now=engine.time_ms
    def read(name):
        value=obj[name];kind=fields[name]
        expected=(bool,) if kind=='BOOL' else (int,) if kind=='DINT' else (int,float)
        if type(value) not in expected:raise ModelError(f'{op.name} {name} is unknown or has the wrong value type')
        return value if kind=='BOOL' else coerce(value,'DINT') if kind=='DINT' else real(value)
    mode=read('TimingMode')
    if mode==2:raise ModelError(f'{op.name} real time sampling mode remains unqualified')
    value, initialize = read('In'), read('Initialize')
    status = 0
    if time_constants:
        order = 1
        value = real(value * read('Gain') + read('Bias'))
    else:
        requested = read('Order')
        frequency = read(FREQUENCIES[name])
        bounds = LEAD_LAG_LOWER if lead_lag else NOTCH_LOWER if notch else LOWER
        fallback = 2 if lead_lag or notch else 1
        order = int(requested) if requested in bounds else fallback
        if requested != order:
            status = (1 << aliases['OrderInv']) | 1

    def limit(value, diagnostic, low, high):
        nonlocal status
        if not low <= value <= high:
            status |= (1 << aliases[diagnostic]) | 1
        return min(high, max(low, value))

    quality = limit(read('QFactor'), 'QFactorInv', *NOTCH_Q_LIMITS) if notch else None
    if lead_lag:
        lead_frequency = read('WLead')
        zeta_lead = zeta_lag = 0.0
        if order == 2:
            zeta_lead = limit(read('ZetaLead'), 'ZetaLeadInv', 0.0, 4.0)
            zeta_lag = limit(read('ZetaLag'), 'ZetaLagInv', ZETA_LAG_MIN, 4.0)
    if mode==0:
        scheduler=engine._task_scheduler
        task=next((t for t in scheduler.tasks if t.name==engine._executing_task),None) if scheduler else None
        elapsed=now-state['at'] if state is not None else 0
        if elapsed<0:raise ModelError(f'{op.name} simulation clock moved backwards')
        dt=real((task.period if task is not None and task.kind=='Periodic' else elapsed)/1000)
    elif mode==1:dt=read('OversampleDT')
    else:status|=(1<<27)|1;dt=0.0
    if not 0<=dt<=MAX_DT:status|=(1<<31)|1;dt=0.0
    lead_lag_parameters = None
    if time_constants:
        lead = limit(read('Lead'), 'LeadInv', 0.0, MAX_REAL)
        lag = limit(read('Lag'), 'LagInv', dt / 2, MAX_REAL)
        if dt > 0:
            r = dt / (2 * lag)
            lead_lag_parameters = lead / lag, 0.0, 0.0
    elif dt > 0:
        low, high = bounds[order]/dt, 0.7*math.pi/dt
        frequency = limit(frequency, FREQUENCIES[name] + 'Inv', low, high)
        if lead_lag:
            lead_frequency = limit(lead_frequency, 'WLeadInv', low, high)
            frequency = limit(frequency, 'WLagRatioInv', low, LEAD_LAG_RATIOS[order] * lead_frequency)
            lead_lag_parameters = frequency / lead_frequency, zeta_lead, zeta_lag
        r = frequency * dt / 2
    if state is None or initialize or state['order']!=order:
        out = value if initialize or name != 'HPF' else 0.0
        sections = seed(order, value, name)
    elif dt==0:out,sections=state['out'],state['sections']
    else:
        out, sections = advance(order, r, value, state['sections'], name, quality, lead_lag_parameters)
    if check_destination is not None:
        check_destination(key, parts + ['Status'])
    obj.update(EnableIn=True,EnableOut=True,Out=out,DeltaT=dt,Status=bit_value(status,'DINT'))
    engine.set_instruction_state(identity, dict(at=now,order=order,out=out,sections=sections))


def description(name='LPF'):
    dtype = TYPES[name]
    report = dict(profile=f'v35-5580-ST-{name}-bilinear-software',language='ST',languages=['ST','FBD'],instructions=[name],record=dict(SCHEMAS[dtype]),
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
                           'Packed layouts and other profiles','Native nonfinite, overflow/status/fault, first-scan and postscan behavior'])
    if name == 'NTCH':
        report.update(
            orders='2: one notch biquad; 4: two identical cascaded notch biquads',
            parameters='Invalid order uses 2 with Status.0/.3; internal QFactor clamps to 0.5–100 with Status.0/.2; WNotch clamps to order-specific bounds with Status.0/.1; inputs retained',
        )
    elif name == 'LDL2':
        report.update(
            orders='1: first-order pole and zero; 2: one biquad with independent lead and lag damping',
            parameters='Invalid order uses 2; lead and lag frequencies and their ratio clamp internally; damping limits apply in order 2 only. Status.0/.1–.6 identify invalid parameters.',
        )
    elif name == 'LDLG':
        report.update(
            orders='Fixed first order with lead and lag time constants in seconds',
            parameters='Filter input is In * Gain + Bias. Lead clamps to 0 and Lag clamps to DeltaT / 2 with Status.0/.1–.2. Input settings are retained.',
            lifecycle='First call and Initialize seed from the scaled input. Run clears history; skipped and disabled calls retain history; rollback/replacement preserve histories.',
        )
    return report
