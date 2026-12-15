"""Qualified FBD block adapters sharing existing logical instruction models."""
from . import fbd_select,st_scale,st_signal,st_timers,st_counter,st_oneshot,st_digital,fbd_boolean,st_rate,st_capture,st_accumulate,st_discrete,st_select,st_derivative,fbd_math,fbd_compare,fbd_bitwise,fbd_convert,st_bit_moves,st_filter,st_pi,st_split_range,st_position_proportional,st_ramp_soak,st_process_alarm,st_pide,st_imc,st_cc,st_mmc,st_moving,st_curves
from .model import ModelError,Op
from . import hmi_button
from .alarm_instructions import MODELS as ALARM_MODELS

TYPES={**fbd_select.TYPES,'SCL':'SCALE',**st_signal.TYPES,'HMIBC':hmi_button.TYPE,
       **{name: model.TYPE for name, model in ALARM_MODELS.items()},
       **dict.fromkeys(st_timers.INSTRUCTIONS,'FBD_TIMER'),'CTUD':'FBD_COUNTER',
       **dict.fromkeys(st_oneshot.INSTRUCTIONS,'FBD_ONESHOT'),**st_digital.TYPES,**fbd_boolean.TYPES,
       **st_rate.TYPES,**st_capture.TYPES,**st_accumulate.TYPES,**st_discrete.TYPES,
       'ESEL':'SELECT_ENHANCED','DERV':'DERIVATIVE',**st_filter.TYPES,**st_pi.TYPES,'SRTP':'SPLIT_RANGE','POSP':'POSITION_PROP','RMPS':'RAMP_SOAK','ALM':'ALARM','PIDE':'PID_ENHANCED','IMC':'IMC','CC':'CC','MMC':'MMC',**st_curves.TYPES,**st_moving.TYPES,**fbd_math.TYPES,**fbd_compare.TYPES,**fbd_bitwise.TYPES,**fbd_convert.TYPES,**st_bit_moves.TYPES}
SCHEMAS={**fbd_select.SCHEMAS,'SCALE':st_scale.FIELDS,**st_signal.SCHEMAS,hmi_button.TYPE:hmi_button.FIELDS,
         **{model.TYPE: model.FIELDS for model in ALARM_MODELS.values()},
         'FBD_TIMER':st_timers.FIELDS,'FBD_COUNTER':st_counter.FIELDS,'FBD_ONESHOT':st_oneshot.FIELDS,**st_digital.SCHEMAS,**fbd_boolean.SCHEMAS,
         **st_rate.SCHEMAS,**dict.fromkeys(st_capture.TYPES.values(),st_capture.FIELDS),
         **st_accumulate.SCHEMAS,**st_discrete.SCHEMAS,'SELECT_ENHANCED':st_select.FIELDS,'DERIVATIVE':st_derivative.FIELDS,
         **st_filter.SCHEMAS,**st_pi.SCHEMAS,'SPLIT_RANGE':st_split_range.FIELDS,'POSITION_PROP':st_position_proportional.FIELDS,'RAMP_SOAK':st_ramp_soak.FIELDS,'ALARM':st_process_alarm.FIELDS,'PID_ENHANCED':st_pide.FIELDS,'IMC':st_imc.FIELDS,'CC':st_cc.FIELDS,'MMC':st_mmc.FIELDS,**st_curves.SCHEMAS,**st_moving.SCHEMAS,**fbd_math.SCHEMAS,**fbd_compare.SCHEMAS,**fbd_bitwise.SCHEMAS,**fbd_convert.SCHEMAS,**st_bit_moves.SCHEMAS}
ALIASES={
    'SELECT_ENHANCED':st_select.STATUS_ALIASES,'DERIVATIVE':st_derivative.STATUS_ALIASES,
    'INTEGRATOR':st_accumulate.STATUS_ALIASES,
    'TOTALIZER':st_accumulate.TOTALIZER_STATUS,
    **st_discrete.RECORD_STATUS_ALIASES,
    **st_filter.RECORD_STATUS_ALIASES,**st_pi.RECORD_STATUS_ALIASES,'SPLIT_RANGE':st_split_range.STATUS_ALIASES,
    'POSITION_PROP':st_position_proportional.STATUS_ALIASES,
    'RAMP_SOAK':st_ramp_soak.STATUS_ALIASES,
    'ALARM':st_process_alarm.STATUS_ALIASES,
    'PID_ENHANCED':st_pide.STATUS_ALIASES,
    'IMC':st_imc.STATUS_ALIASES,
    'CC':st_cc.STATUS_ALIASES,
    'MMC':st_mmc.STATUS_ALIASES,
    **dict.fromkeys(st_moving.SCHEMAS, st_moving.STATUS_ALIASES),
    **st_curves.STATUS_ALIASES,
    **st_rate.RECORD_STATUS_ALIASES,
    'FBD_TIMER':{'InstructFault':0,'PresetInv':1},
    'MULTIPLEXER':{'InstructFault':0,'SelectorInv':1},
    'SCALE':{'InstructFault':0,'InRawRangeInv':1},
    'HL_LIMIT':{'InstructFault':0,'LimitsInv':1,'SelectLimitInv':2},
    'PULSE_MULTIPLIER':st_signal.PMUL_STATUS_ALIASES}
OUTPUTS={**fbd_select.OUTPUTS,**dict.fromkeys(st_bit_moves.SCHEMAS,('EnableOut','Dest')),**dict.fromkeys(fbd_convert.SCHEMAS,('EnableOut','Dest')),**dict.fromkeys(fbd_bitwise.SCHEMAS,('EnableOut','Dest')),**dict.fromkeys(fbd_compare.SCHEMAS,('EnableOut','Dest')),**dict.fromkeys(fbd_math.SCHEMAS,('EnableOut','Dest')),
    **{model.TYPE: tuple(model.OUTPUTS) for model in ALARM_MODELS.values()},
    'SELECT_ENHANCED':('EnableOut','Out','SelectedIn','ProgOper','Override','Status'),
    'DERIVATIVE':('EnableOut','Out','DeltaT','Status'),
    **dict.fromkeys(st_filter.SCHEMAS, ('EnableOut','Out','DeltaT','Status')),
    **dict.fromkeys(st_pi.SCHEMAS,('EnableOut','Out','HighAlarm','LowAlarm','DeltaT','Status')),
    'SPLIT_RANGE':st_split_range.OUTPUTS,
    'POSITION_PROP':st_position_proportional.OUTPUTS,
    'RAMP_SOAK':st_ramp_soak.OUTPUTS,
    'ALARM':st_process_alarm.OUTPUTS,
    'PID_ENHANCED':st_pide.OUTPUTS,
    'IMC':st_imc.OUTPUTS,
    'CC':st_cc.OUTPUTS,
    'MMC':st_mmc.OUTPUTS,
    'FUNCTION_GENERATOR': ('EnableOut', 'Out', 'Status'),
    'DEADTIME': ('EnableOut', 'Out', 'DeltaT', 'Status'),
    'MOVING_AVERAGE': ('EnableOut', 'Out', 'Status'),
    'MOVING_STD_DEV': ('EnableOut', 'Out', 'Average', 'Status'),
    'UP_DOWN_ACCUM':('EnableOut','Out'),
    'TOTALIZER':st_accumulate.TOTALIZER_OUTPUTS,
    **st_discrete.OUTPUT_PINS,
    'INTEGRATOR':('EnableOut','Out','HighAlarm','LowAlarm','DeltaT','Status'),
    'RATE_LIMITER':('EnableOut','Out','DeltaT','Status'),
    'S_CURVE':('EnableOut','Out','Rate','S_Mode','DeltaT','Status'),
    **dict.fromkeys(st_capture.TYPES.values(),('EnableOut','Out')),
    'SCALE':('EnableOut','Out','MaxAlarm','MinAlarm','Status'),
    'HL_LIMIT':('EnableOut','Out','HighAlarm','LowAlarm','Status'),
    'PULSE_MULTIPLIER':('EnableOut','Out','Status'),
    'SELECTABLE_NEGATE':('EnableOut','Out'),'SELECTED_SUMMER':('EnableOut','Out'),
    'FBD_TIMER':('EnableOut','ACC','EN','TT','DN','Status'),
    'FBD_COUNTER':('EnableOut','ACC','CU','CD','DN','OV','UN'),
    'FBD_ONESHOT':('EnableOut','OutputBit'),
    hmi_button.TYPE:hmi_button.OUTPUTS,
    'FLIP_FLOP_D':('EnableOut','Q','QNot'),'FLIP_FLOP_JK':('EnableOut','Q','QNot'),
    'DOMINANT_RESET':('EnableOut','Out','OutNot'),'DOMINANT_SET':('EnableOut','Out','OutNot'),
    **dict.fromkeys(fbd_boolean.SCHEMAS,('EnableOut','Out'))}
OUTPUTS={kind:(*pins,*ALIASES.get(kind,{})) for kind,pins in OUTPUTS.items()}
PINS={kind:fields|dict.fromkeys(ALIASES.get(kind,{}),'BOOL') for kind,fields in SCHEMAS.items()}


ADAPTERS={'SCL':st_scale,'HMIBC':hmi_button,**ALARM_MODELS,**dict.fromkeys(st_signal.INSTRUCTIONS,st_signal),
          **dict.fromkeys(st_timers.INSTRUCTIONS,st_timers),'CTUD':st_counter,
          **dict.fromkeys(st_oneshot.INSTRUCTIONS,st_oneshot),
          **dict.fromkeys(st_digital.INSTRUCTIONS,st_digital),**dict.fromkeys(fbd_boolean.INSTRUCTIONS,fbd_boolean),
          **dict.fromkeys(st_rate.INSTRUCTIONS, st_rate),**dict.fromkeys(st_capture.INSTRUCTIONS,st_capture),
          **dict.fromkeys(st_accumulate.INSTRUCTIONS,st_accumulate),
          **dict.fromkeys(st_discrete.INSTRUCTIONS,st_discrete),'ESEL':st_select,'DERV':st_derivative,**dict.fromkeys(st_filter.INSTRUCTIONS,st_filter),**dict.fromkeys(st_pi.INSTRUCTIONS,st_pi),'SRTP':st_split_range,'POSP':st_position_proportional,'RMPS':st_ramp_soak,'ALM':st_process_alarm,'PIDE':st_pide,'IMC':st_imc,'CC':st_cc,'MMC':st_mmc,**dict.fromkeys(st_curves.INSTRUCTIONS,st_curves),**dict.fromkeys(st_moving.INSTRUCTIONS,st_moving),**dict.fromkeys(fbd_math.INSTRUCTIONS,fbd_math),**dict.fromkeys(fbd_compare.INSTRUCTIONS,fbd_compare),**dict.fromkeys(fbd_bitwise.INSTRUCTIONS,fbd_bitwise),**dict.fromkeys(fbd_convert.INSTRUCTIONS,fbd_convert),**dict.fromkeys(st_bit_moves.INSTRUCTIONS,st_bit_moves)}


def adapter(name):return ADAPTERS[name]


def selector_description():return fbd_select.description()


# Required and optional groups form the shared instruction call's positional operands.
ARRAY_OPERANDS = {
    'MAVE': (('StorageArray',), ('WeightArray',)),
    'MSTD': (('StorageArray',), ()),
    'DEDT': (('StorageArray',), ()),
    'FGEN': (('X1', 'Y1'), ('X2', 'Y2')),
    'RMPS': (st_ramp_soak.ARRAYS, ()),
}


def block_op(node):
    name = node['type']
    bindings = node.get('arrays', {})
    args = [node['operand']]
    for group in ARRAY_OPERANDS.get(name, ()):
        args.extend(bindings[param] for param in group if param in bindings)
    return Op(name, args)


def validate(engine,node,scope):
    name, operand = node['type'], node['operand']
    if name in fbd_select.TYPES:return fbd_select.validate(engine,name,operand,scope)
    if name in ALARM_MODELS:
        ALARM_MODELS[name].validate(engine, block_op(node), scope, kind='FBD')
    else:
        adapter(name).validate(engine,block_op(node),scope)
    key,parts,_=engine.memory.check_writable(operand,scope)
    return key,parts,engine.memory.at(key,parts,mutable=name not in ALARM_MODELS)


def prescan(engine,node,scope):
    if node['type'] in fbd_select.TYPES:fbd_select.prescan(engine,node,scope)
    else:adapter(node['type']).prescan(engine,block_op(node),scope)


def execute(engine,node,scope,*,wired_enable):
    name=node['type']
    if name in fbd_select.TYPES:
        fbd_select.execute(engine,node,scope,wired_enable=wired_enable);return
    _,_,obj=validate(engine,node,scope)
    enabled=obj['EnableIn'] if wired_enable else True
    if type(enabled) is not bool:raise ModelError(name+' EnableIn is unknown or not BOOL')
    if name == 'HMIBC':
        hmi_button.execute(engine, block_op(node), scope, enabled=enabled)
        return
    if name in ALARM_MODELS:
        ALARM_MODELS[name].execute(engine, block_op(node), enabled, scope, kind='FBD')
        return
    if not enabled:
        obj.update(EnableIn=False,EnableOut=False);return
    # Reuse the numerical/status model; FBD enable gating belongs to this adapter.
    adapter(name).execute(engine,block_op(node),scope)


def description():
    return dict(instructions=sorted(TYPES),records=SCHEMAS,outputs=OUTPUTS,
                status_aliases={kind:{name:f'{bit[0]}.{bit[1]}' if isinstance(bit,tuple) else f'Status.{bit}'
                                      for name,bit in fields.items()} for kind,fields in ALIASES.items()},
                shared_models='Signal blocks, timers, counters, one-shots, digital memory, rate limiting, captures, moving statistics, curve interpolation, sampled delay, accumulation, enhanced selection, derivatives, LPF, HPF, NTCH, LDL2, LDLG and PI share existing ST profiles',
                enable='Connected EnableIn gates each block; disabled outputs/alarms/status retain except HMIBC Out; unwired enable is true',
                prescan='Math/comparison/conversion and AND/OR/XOR/NOT/MEQ blocks retain enables/Dest; MVMT/BTDT and other qualified blocks clear enables; do not copy wires or publish references',
                unknowns='Unknown input values propagate on wires; required reads and published outputs must be known',
                timing='Disabled FBD calls retain timer history; re-enabled active timers include elapsed simulated time since the last reached enabled call',
                timer_control='TimerEnable is separate from EnableIn: a reached false TimerEnable resets TONR or pauses RTOR; disabled EnableIn skips the algorithm',
                state='Counter and one-shot edges sample enabled reached calls only; ST/FBD sites share resolved-record history',
                rate_capture='RLIM shares timing and previous-output history; MAXC/MINC share retained extrema and level-sensitive reset baselines',
                accumulation='UPDN shares its per-call total; INTG and TOT share trapezoidal integration and timing with ST; TOT adds scaled time, control requests, cutoff and target flags',
                process='ESEL shares Program/Operator arbitration; DERV shares reached input, output and simulated clock history with ST',
                discrete_device=st_discrete.description(),
                alarms='ALMD and ALMA share the ladder and ST alarm evaluators; disabled calls clear EnableOut and retain published alarm values',
                hmi_button=hmi_button.description(),
                requests='Wired request inputs are reapplied before every reached block; internal request resets do not clear their source tags',
                filter=st_filter.description() | {'language': 'FBD'},
                high_pass_filter=st_filter.description('HPF') | {'language': 'FBD'},
                notch_filter=st_filter.description('NTCH') | {'language': 'FBD'},
                lead_lag_filter=st_filter.description('LDL2') | {'language': 'FBD'},
                timed_lead_lag_filter=st_filter.description('LDLG') | {'language': 'FBD'},
                regulator=st_pi.description() | {'language': 'FBD'},
                second_order_controller=st_pi.second_order_description() | {'language': 'FBD'},
                split_range=st_split_range.description() | {'language': 'FBD'},
                position_proportional=st_position_proportional.description() | {'language': 'FBD'},
                ramp_soak=st_ramp_soak.description() | {'language': 'FBD'},
                process_alarm=st_process_alarm.description() | {'language': 'FBD'},
                enhanced_pid=st_pide.description() | {'language': 'FBD'},
                internal_model_control=st_imc.description() | {'language': 'FBD'},
                coordinated_control=st_cc.description() | {'language': 'FBD'},
                modular_multivariable_control=st_mmc.description() | {'language': 'FBD'},
                moving_statistics=st_moving.description() | {'language': 'FBD'},
                deadtime='DEDT shares ST timing, health, gain and bias, delay history and writable StorageArray',
                function_generator='FGEN shares ST interpolation, table selection, diagnostics and read-only X/Y array bindings',
                bit_moves=st_bit_moves.description(),
                conversion=fbd_convert.description(),
                bitwise=fbd_bitwise.description(),
                comparison=fbd_compare.description(),
                math=fbd_math.description(),
                boolean=fbd_boolean.description(),
                s_curve='SCRV shares the RLIM clock and linear ramp helpers, with jerk, hold, and output history',
                pulse_multiplier='PMUL shares pulse rollover, fixed scale and fractional remainder with ST',
                digital='DFF/JKFF/RESD/SETD share the existing sampled clock and dominant-latch history model',
                native_runtime_parity=False,
                remaining=['Native first-scan/Run/postscan/disabled and simultaneous-condition qualification',
                           'Native precision/status/fault/packed-layout parity; general FBD instructions and graph forms'])
