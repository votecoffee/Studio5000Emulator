"""Finite REAL accumulation profiles; native lifecycle/rounding unqualified."""
from .integer_math import CONTROLLERS,bit_value
from .model import ModelError,coerce
from .real_math import real
from .st_select import program_control

TYPES={'UPDN':'UP_DOWN_ACCUM','INTG':'INTEGRATOR','TOT':'TOTALIZER'}
INSTRUCTIONS=frozenset(TYPES)
PROGRAM_REQUESTS = ('ProgProgReq', 'ProgOperReq', 'ProgStartReq', 'ProgStopReq', 'ProgResetReq')
OPERATOR_REQUESTS = ('OperProgReq', 'OperOperReq', 'OperStartReq', 'OperStopReq', 'OperResetReq')
TOTALIZER_OUTPUTS = ('EnableOut', 'Total', 'OldTotal', 'ProgOper', 'RunStop', 'ProgResetDone',
                     'TargetFlag', 'TargetDev1Flag', 'TargetDev2Flag', 'LowInCutoffFlag', 'DeltaT', 'Status')
SCHEMAS={
    'UP_DOWN_ACCUM':{'EnableIn':'BOOL','InPlus':'REAL','InMinus':'REAL','Initialize':'BOOL',
                     'InitialValue':'REAL','Hold':'BOOL','EnableOut':'BOOL','Out':'REAL'},
    'INTEGRATOR':{'EnableIn':'BOOL','In':'REAL','Initialize':'BOOL','InitialValue':'REAL','IGain':'REAL',
                  'HighLimit':'REAL','LowLimit':'REAL','HoldHigh':'BOOL','HoldLow':'BOOL',
                  'TimingMode':'DINT','OversampleDT':'REAL','RTSTime':'DINT','RTSTimeStamp':'DINT',
                  'EnableOut':'BOOL','Out':'REAL','HighAlarm':'BOOL','LowAlarm':'BOOL','DeltaT':'REAL','Status':'DINT'},
    'TOTALIZER': {
        **dict.fromkeys(('EnableIn','InFault','ProgValueReset',*PROGRAM_REQUESTS,*OPERATOR_REQUESTS),'BOOL'),
        **dict.fromkeys(('In','Gain','ResetValue','Target','TargetDev1','TargetDev2','LowInCutoff','OversampleDT'),'REAL'),
        **dict.fromkeys(('TimeBase','TimingMode','RTSTime','RTSTimeStamp'),'DINT'),
        **dict.fromkeys(TOTALIZER_OUTPUTS,'BOOL'),
        **dict.fromkeys(('Total','OldTotal','DeltaT'),'REAL'), 'Status':'DINT',
    },
}
STATUS_ALIASES={'InstructFault':0,'IGainInv':1,'HighLowLimsInv':2,'TimingModeInv':27,
                'RTSMissed':28,'RTSTimeInv':29,'RTSTimeStampInv':30,'DeltaTInv':31}
STATUS_BITS={name.lower():bit for name,bit in STATUS_ALIASES.items()}
TOTALIZER_STATUS = {name:bit for name,bit in STATUS_ALIASES.items() if name not in ('IGainInv','HighLowLimsInv')}
TOTALIZER_STATUS.update(InFaulted=1, TimeBaseInv=2)
RECORD_STATUS_BITS = {'INTEGRATOR': STATUS_BITS,
                      'TOTALIZER': {name.lower(): bit for name, bit in TOTALIZER_STATUS.items()}}
TIME_BASES = (1, 60, 3600, 86400)
MAX_DT=real(4194.303)
MAX_REAL=real(3.4028234663852886e38)


def default(dtype):
    value={name:(name=='EnableIn') if kind=='BOOL' else 0.0 if kind=='REAL' else int(name=='RTSTime')
           for name,kind in SCHEMAS[dtype].items()}
    if dtype=='INTEGRATOR':value.update(HighLimit=MAX_REAL,LowLimit=-MAX_REAL)
    if dtype=='TOTALIZER':value['Gain']=1.0
    return value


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
    _,_,obj=validate(engine,op,scope);obj.update(EnableIn=False,EnableOut=False)


def elapsed_ms(name, now, state):
    elapsed = now - state['at'] if state else 0
    if elapsed < 0:
        raise ModelError(name+' simulation clock moved backwards')
    return elapsed


def _interval(engine, name, mode, read, state):
    now = engine.time_ms
    status = 0
    if mode == 0:
        scheduler = engine._task_scheduler
        task = next((t for t in scheduler.tasks if t.name == engine._executing_task), None) if scheduler else None
        elapsed = elapsed_ms(name, now, state)
        dt = real((task.period if task is not None and task.kind == 'Periodic' else elapsed) / 1000)
    elif mode == 1:
        dt = read('OversampleDT')
    else:
        status, dt = (1 << 27) | 1, 0.0
    if not 0 <= dt <= MAX_DT:
        status, dt = (1 << 31) | 1, 0.0
    return now, dt, status


def trapezoid(previous, gain, value, prior_input, dt):
    return previous + gain * ((value + prior_input) / 2) * dt


def _totalize(engine, obj, read, state):
    mode = read('TimingMode')
    if mode == 2:
        raise ModelError('TOT real time sampling mode remains unqualified')
    now, dt, status = _interval(engine, 'TOT', mode, read, state)
    reset_program = read('ProgValueReset')
    first_scan = state is None
    if first_scan:
        state = dict(total=read('ResetValue'), old=0.0, program=False,
                     running=False, input=0.0, prog_reset=False, reset_done=False)
    program_requests = (False,) * len(PROGRAM_REQUESTS) if first_scan and reset_program else tuple(
        read(name) for name in PROGRAM_REQUESTS)
    operator_requests = (False,) * len(OPERATOR_REQUESTS) if first_scan else tuple(
        read(name) for name in OPERATOR_REQUESTS)
    prog, oper, prog_start, prog_stop, prog_reset = program_requests
    op_prog, op_oper, op_start, op_stop, op_reset = operator_requests
    program = program_control(state['program'], prog, oper, op_prog and not op_oper, op_oper)

    time_base, fault = read('TimeBase'), read('InFault')
    valid_base = 0 <= time_base < len(TIME_BASES)
    status |= (0 if valid_base else 5) | (3 if fault else 0)
    value = 0.0 if fault else read('In')
    cutoff = not fault and value <= read('LowInCutoff')
    start, stop = (prog_start, prog_stop) if program else (op_start, op_stop)
    running = not (stop or fault) and (state['running'] or start)

    total, old = state['total'], state['old']
    reset_done = prog_reset and state['reset_done']
    reset = prog_reset and not state['prog_reset'] if program else op_reset
    if reset:
        old, total = total, read('ResetValue')
        reset_done = reset_done or program
    elif running and state['running'] and not cutoff and valid_base and dt > 0:
        total = trapezoid(total, read('Gain'), value, state['input'], dt / TIME_BASES[time_base])
    displayed, target = real(total), read('Target')
    obj.update(EnableIn=True, EnableOut=True, Total=displayed, OldTotal=real(old),
               ProgOper=program, RunStop=running, ProgResetDone=reset_done,
               TargetFlag=displayed >= target, TargetDev1Flag=displayed >= target-read('TargetDev1'),
               TargetDev2Flag=displayed >= target-read('TargetDev2'), LowInCutoffFlag=cutoff,
               DeltaT=dt, Status=bit_value(status,'DINT'))
    obj.update(dict.fromkeys(OPERATOR_REQUESTS, False))
    if reset_program:
        obj.update(dict.fromkeys(PROGRAM_REQUESTS, False))
    return dict(at=now, total=total, old=old, program=program, running=running,
                input=value if running and not cutoff else 0.0,
                prog_reset=prog_reset and not reset_program, reset_done=reset_done)


def execute(engine,op,scope,*,check_destination=None):
    key,parts,obj=validate(engine,op,scope);identity=('ST-ACCUMULATE',key,tuple(parts))
    state=engine.last_timer.get(identity);schema=SCHEMAS[TYPES[op.name]]
    def read(name):
        value=obj[name];kind=schema[name]
        expected=(bool,) if kind=='BOOL' else (int,) if kind=='DINT' else (int,float)
        if type(value) not in expected:raise ModelError(op.name+' '+name+' is unknown or has the wrong value type')
        return value if kind=='BOOL' else coerce(value,'DINT') if kind=='DINT' else real(value)
    if check_destination is not None and 'Status' in schema:
        check_destination(key, parts + ['Status'])
    if op.name == 'TOT':
        engine.set_instruction_state(identity, _totalize(engine, obj, read, state))
        return
    previous=state['out'] if state else 0.0
    initialize=read('Initialize')
    if op.name=='UPDN':
        if initialize:out=read('InitialValue')
        elif read('Hold'):out=previous
        else:out=real(previous+read('InPlus')-read('InMinus'))
        engine.set_instruction_state(identity, dict(out=out))
    else:
        mode=read('TimingMode')
        if mode==2:raise ModelError('INTG real time sampling mode remains unqualified')
        value,gain,high,low=read('In'),read('IGain'),read('HighLimit'),read('LowLimit')
        hold_high,hold_low=read('HoldHigh'),read('HoldLow')
        status=(3 if gain<0 else 0)|(5 if high<=low else 0);gain=max(0.0,gain)
        now,dt,timing_status=_interval(engine,'INTG',mode,read,state)
        status|=timing_status
        prior_in=state['input'] if state else 0.0
        if initialize:out=read('InitialValue');prior_in=value
        elif high<=low:out=low
        elif status&2:out=previous
        else:
            out=previous
            # The software startup call establishes zero history; later valid
            # intervals apply the documented trapezoidal integral recurrence.
            if state is not None and dt>0:
                candidate=trapezoid(previous,gain,value,prior_in,dt)
                if not ((hold_high and candidate>previous) or (hold_low and candidate<previous)):out=candidate
                prior_in=value
            out=min(high,max(low,out))
        out=real(out)
        high_alarm,low_alarm=(True,True) if high<=low else (out>=high,out<=low)
        obj.update(IGain=gain,HighAlarm=high_alarm,LowAlarm=low_alarm,DeltaT=dt,Status=bit_value(status,'DINT'))
        engine.set_instruction_state(identity, dict(out=out,input=prior_in,at=now))
    obj.update(EnableIn=True,EnableOut=True,Out=out)


def description():
    return dict(profile='v35-5580-ST-accumulation',language='ST',instructions=sorted(INSTRUCTIONS),records=SCHEMAS,
                updn='Initialize overrides Hold; otherwise Out = previous accumulator + InPlus - InMinus; negative inputs allowed',
                intg='Out = previous Out + IGain * (In + previous In) / 2 * DeltaT, with directional holds and limits',
                totalizer='TOT shares trapezoidal integration; time base, gain, requests, cutoff, targets, reset and double precision total history',
                timing='INTG and TOT mode 0: Periodic task period or elapsed whole simulated milliseconds; mode 1: explicit OversampleDT, zero holds',
                startup='UPDN zero accumulator then current inputs; INTG first reached call establishes zero output/input history unless Initialize',
                precedence='INTG Initialize, invalid limits, negative gain hold, then timed calculation; Initialize may exceed output limits',
                limits='Inclusive alarms; HighLimit <= LowLimit sets both alarms, Status.0/.2 and Out=LowLimit unless Initialize',
                history='Finite float32 output retained separately from visible Out; INTG input history advances on valid positive intervals, including directional holds',
                diagnostics='Negative IGain written zero with Status.0/.1; invalid mode/interval holds calculation with Status.0/.27 or .31; mode 2 faults',
                lifecycle='Prescan clears enables; Run resets histories; skipped calls retain; whole-advance rollback and detached replacement preserve state',
                arithmetic='Float32 public values and stored output/input history; host-double expression intermediates; nonfinite values fault transactionally',
                native_runtime_parity=False,
                remaining=['Native startup/input-history/Initialize/limit/hold/invalid-input precedence and rounding qualification',
                           'Module timestamps and RTS diagnostics','General FBD graph forms, packed layouts, other controller profiles and native nonfinite/status/fault parity'])
