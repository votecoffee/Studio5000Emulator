"""Bounded ST and FBD HLL, SNEG, SSUM and PMUL over logical signal-conditioning records."""
from .arithmetic import quotient
from .integer_math import CONTROLLERS, integer_bounds
from .model import ModelError,coerce
from .real_math import real

TYPES={'HLL':'HL_LIMIT','SNEG':'SELECTABLE_NEGATE','SSUM':'SELECTED_SUMMER','PMUL':'PULSE_MULTIPLIER'}
INSTRUCTIONS=frozenset(TYPES)
SCHEMAS={
    'HL_LIMIT':{'EnableIn':'BOOL','In':'REAL','HighLimit':'REAL','LowLimit':'REAL','SelectLimit':'DINT',
                'EnableOut':'BOOL','Out':'REAL','HighAlarm':'BOOL','LowAlarm':'BOOL','Status':'DINT'},
    'SELECTABLE_NEGATE':{'EnableIn':'BOOL','In':'REAL','NegateEnable':'BOOL','EnableOut':'BOOL','Out':'REAL'},
    'SELECTED_SUMMER':{'EnableIn':'BOOL',**{name+str(i):dtype for i in range(1,9)
                        for name,dtype in (('In','REAL'),('Gain','REAL'),('Select','BOOL'))},
                       'Bias':'REAL','EnableOut':'BOOL','Out':'REAL'},
    'PULSE_MULTIPLIER': {'EnableIn':'BOOL','In':'DINT','Initialize':'BOOL','InitialValue':'DINT',
                         'Mode':'BOOL','WordSize':'DINT','Multiplier':'DINT',
                         'EnableOut':'BOOL','Out':'REAL','Status':'DINT'}}
PMUL_STATUS_ALIASES = {'InstructFault': 0, 'WordSizeInv': 1, 'OutOverflow': 2,
                       'LostPrecision': 3, 'MultiplierInv': 4}
PMUL_STATUS_BITS = {name.lower(): bit for name,bit in PMUL_STATUS_ALIASES.items()}
PMUL_SCALE = 100_000
PMUL_MAX_MULTIPLIER = 1_000_000
STATUS_BITS={'instructfault':0,'limitsinv':1,'selectlimitinv':2}


def default(dtype):
    if dtype == 'PULSE_MULTIPLIER':
        return dict(EnableIn=True, In=0, Initialize=False, InitialValue=0, Mode=True, WordSize=14,
                    Multiplier=PMUL_SCALE, EnableOut=False, Out=0.0, Status=0)
    return {name:(name in ('EnableIn','NegateEnable')) if kind=='BOOL'
            else (1.0 if name.startswith('Gain') else 0.0) if kind=='REAL' else 0
            for name,kind in SCHEMAS[dtype].items()}


def validate(engine,op,scope):
    if engine.project.version!='35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError(op.name+' requires the v35 ControlLogix 5580 software profile')
    dtype=TYPES[op.name]
    if len(op.args)!=1:raise ModelError(op.name+' requires one '+dtype+' tag')
    key,parts,actual=engine.memory.check_writable(op.args[0],scope);obj=engine.memory.at(key,parts)
    if actual!=dtype or not isinstance(obj,dict) or set(obj)!=set(SCHEMAS[dtype]):
        raise ModelError(op.name+' requires one writable logical '+dtype+' record')
    if dtype.lower() in engine.project.udts:raise ModelError('Redefined '+dtype+' structures remain unqualified')
    return key,parts,obj


def prescan(engine,op,scope):
    _,_,obj=validate(engine,op,scope)
    obj.update(EnableIn=False,EnableOut=False)


def _pulse_multiplier(engine, key, parts, obj, read):
    identity = ('ST-PULSE-MULTIPLIER', key, tuple(parts))
    state = engine.last_timer.get(identity)
    relative = read('Mode')
    initialized = read('Initialize')
    out, status = obj['Out'], 0
    if initialized:
        state = dict(input=0, remainder=0, initialize=True, relative=relative)
        out = 0.0
    else:
        width = read('WordSize') if relative else 32
        multiplier = read('Multiplier')
        if not -PMUL_MAX_MULTIPLIER <= multiplier <= PMUL_MAX_MULTIPLIER:
            status |= 17
            multiplier = max(-PMUL_MAX_MULTIPLIER, min(PMUL_MAX_MULTIPLIER, multiplier))
        if not 2 <= width <= 32:
            status |= 3
        else:
            value = read('In')
            if relative:
                if state is not None and state['initialize']:
                    previous = read('InitialValue')
                else:
                    previous = value if state is None or not state['relative'] else state['input']
                half = 1 << (width - 1)
                difference = ((value - previous + half) & (2 * half - 1)) - half
            else:
                difference = value
            remainder = 0 if state is None or state['relative'] != relative else state['remainder']
            scaled = difference * multiplier + remainder
            whole = quotient(scaled, PMUL_SCALE)
            low, high = integer_bounds('DINT')
            if not low <= whole <= high:
                out, status = None, status | 5
                remainder = 0
            else:
                out = real(whole)
                remainder = scaled - whole * PMUL_SCALE
                if abs(whole) > (1 << 24):
                    status |= 9
            state = dict(input=value, remainder=remainder, initialize=False, relative=relative)
    if state is not None:
        engine.set_instruction_state(identity, state)
    obj.update(EnableIn=True, EnableOut=True, Out=out, Status=status)


def execute(engine,op,scope,*,check_destination=None):
    key,parts,obj=validate(engine,op,scope);schema=SCHEMAS[TYPES[op.name]]
    def read(name):
        value=obj[name];kind=schema[name]
        expected=(bool,) if kind=='BOOL' else (int,) if kind=='DINT' else (int,float)
        if type(value) not in expected:raise ModelError(op.name+' '+name+' is unknown or has the wrong value type')
        if kind=='BOOL':return value
        if kind=='DINT':return coerce(value,'DINT')
        try:return real(value)
        except ModelError as error:raise ModelError(op.name+' '+name+' is outside the finite REAL profile') from error
    if check_destination is not None and 'Status' in schema:
        check_destination(key, parts + ['Status'])
    if op.name=='PMUL':
        _pulse_multiplier(engine,key,parts,obj,read)
        return
    if op.name=='SNEG':
        value=read('In');result=-value if read('NegateEnable') else value
    elif op.name=='SSUM':
        result=0.0
        for i in range(1,9):
            if read('Select'+str(i)):result+=read('In'+str(i))*read('Gain'+str(i))
        result+=read('Bias')
    else:
        selected=read('SelectLimit');invalid_selector=selected not in (0,1,2)
        mode=0 if invalid_selector else selected;status=5 if invalid_selector else 0
        value=read('In');high=read('HighLimit') if mode!=2 else None;low=read('LowLimit') if mode!=1 else None
        invalid_limits=mode==0 and high<=low
        if invalid_limits:result=low;status|=3
        elif mode==1:result=min(value,high)
        elif mode==2:result=max(value,low)
        else:result=max(low,min(value,high))
        obj.update(Status=status,HighAlarm=mode!=2 and value>=high,LowAlarm=mode!=1 and value<=low)
    try:result=real(result)
    except ModelError as error:raise ModelError(op.name+' result is outside the finite REAL profile') from error
    obj.update(EnableIn=True,EnableOut=True,Out=result)


def description():
    return dict(profile='v35-5580-ST-SIGNALS',language='ST',instructions=sorted(INSTRUCTIONS),records={k:dict(v) for k,v in SCHEMAS.items()},
                calls='Reached ST calls set EnableIn/EnableOut independently of stored EnableIn; skipped calls retain values',
                hll='Modes 0=both, 1=high, 2=low; inclusive active alarms; inactive limit/alarm is ignored/false',
                hll_status='Invalid selector assumes mode 0 with Status.0/.2; invalid both-limit range uses LowLimit with Status.0/.1',
                status_aliases={'HL_LIMIT':{'InstructFault':'Status.0','LimitsInv':'Status.1','SelectLimitInv':'Status.2'},
                                'PULSE_MULTIPLIER':{name:'Status.'+str(bit) for name,bit in PMUL_STATUS_ALIASES.items()}},
                pmul='PMUL scales signed relative deltas or absolute positions with an exact integer remainder; first relative scan seeds input. Overflow publishes an unknown REAL value and status.',
                sneg='NegateEnable selects -In or In; signed zero retained by float32 coercion',
                ssum='Selected In1..In8 times gains, summed in index order, then Bias; no selections returns Bias',
                required_inputs='HLL reads active limits; SSUM reads all selectors but only selected signal/gain pairs and Bias',
                arithmetic='Finite float32 inputs/results; host double weighted products and sum, no intermediate native parity claim',
                prescan='Clear EnableIn/EnableOut; PMUL history clears on Run and is transactional',
                failures='Unknown required inputs and nonfinite/overflow results stop and roll back the whole advance',
                native_runtime_parity=False,
                remaining=['General FBD outside the qualified single-sheet typed graph','Native precision/intermediate overflow/nonfinite/status/fault/lifecycle/layout parity',
                           'Other controller profiles','SEL/MUX language qualification and remaining select/limit instructions'])
