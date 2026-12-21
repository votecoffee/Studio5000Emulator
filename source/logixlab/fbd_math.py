"""Finite REAL math Block forms; native faults, flags and layouts unqualified."""
from .arithmetic import binary
from .fault_log import ARITHMETIC_OVERFLOW
from .integer_math import CONTROLLERS
from .model import ModelError
from .real_math import FUNCTIONS,floating_result,real

TYPES={**dict.fromkeys(('ADD','SUB','MUL','DIV','MOD','XPY'),'FBD_MATH'),
       **dict.fromkeys(('ABS','NEG',*FUNCTIONS),'FBD_MATH_ADVANCED')}
SCHEMAS={
    'FBD_MATH':{'EnableIn':'BOOL','SourceA':'REAL','SourceB':'REAL','EnableOut':'BOOL','Dest':'REAL'},
    'FBD_MATH_ADVANCED':{'EnableIn':'BOOL','Source':'REAL','EnableOut':'BOOL','Dest':'REAL'}}
INSTRUCTIONS=frozenset(TYPES)


def default(dtype):
    # Declaration shape only; absent saved fields still import as unknown.
    return {name:(name=='EnableIn') if kind=='BOOL' else 0.0 for name,kind in SCHEMAS[dtype].items()}


def validate(engine,op,scope):
    if engine.project.version!='35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError(op.name+' requires the v35 ControlLogix 5580 software profile')
    dtype=TYPES[op.name]
    if len(op.args)!=1:raise ModelError('FBD '+op.name+' requires one '+dtype+' record')
    key,parts,actual=engine.memory.check_writable(op.args[0],scope);obj=engine.memory.at(key,parts)
    if actual!=dtype or not isinstance(obj,dict) or set(obj)!=set(SCHEMAS[dtype]):
        raise ModelError('FBD '+op.name+' requires a writable logical '+dtype+' record')
    if dtype.lower() in engine.project.udts:raise ModelError('Redefined '+dtype+' structures remain unqualified')
    return key,parts,obj


def prescan(engine,op,scope):
    # Installed v35 math Block tables specify N/A: retain enables and Dest.
    validate(engine,op,scope)


def zero_remainder(engine):
    """Use the documented FBD MOD result and record the fault in the active Program."""
    engine._record_instruction_minor_fault(ARITHMETIC_OVERFLOW)
    return 0


def execute(engine,op,scope):
    _,_,obj=validate(engine,op,scope)
    def read(name):
        value=obj[name]
        if type(value) not in (int,float):raise ModelError('FBD '+op.name+' '+name+' is unknown or not REAL')
        return real(value)
    if op.name in FUNCTIONS or op.name=='XPY':
        values=[read('SourceA'),read('SourceB')] if op.name=='XPY' else [read('Source')]
        try:result=floating_result(op.name,*values)
        except (ValueError,OverflowError) as error:
            raise ModelError('FBD '+op.name+' outside the finite REAL math profile') from error
    elif op.name in ('ABS','NEG'):
        value=read('Source');result=abs(value) if op.name=='ABS' else -value
    else:
        a,b=read('SourceA'),read('SourceB')
        if op.name == 'MOD' and b == 0:
            obj.update(EnableIn=True, EnableOut=False, Dest=float(zero_remainder(engine)))
            return
        if op.name == 'DIV' and b == 0:
            raise ModelError(f'FBD {op.name} zero-divisor minor-fault behavior remains outside the finite software profile')
        result = binary(op.name, a, b, integer=False)
    obj.update(EnableIn=True,EnableOut=True,Dest=real(result))


def description():
    return dict(instructions=sorted(TYPES),records=SCHEMAS,language='FBD Block',
                arithmetic='Known finite float32 inputs/results; host-double operation then float32 result rounding',
                remainder='Finite host fmod with dividend sign. A zero divisor publishes REAL zero, clears EnableOut and records Type 4 Code 4 in a scheduled Program.',
                square_root='Absolute value of the finite source before square root, shared with the ladder model',
                transcendental='Shared ladder host-math functions; radians for trig inputs and inverse-trig outputs; float32 values between blocks',
                lifecycle='No hidden state; prescan leaves enables/Dest unchanged; disabled/skipped calls retain Dest',
                failures='Unknown/nonfinite/domain/overflow and zero-divisor DIV cases fail the whole advance transactionally',
                zero_divisor='MOD follows the documented zero-result path; DIV still uses scan rollback',
                native_runtime_parity=False,
                remaining=['Other math operations, wider Block operands and packed layouts',
                           'Native underflow/overflow/nonfinite, DIV by zero, math flags, fault and lifecycle qualification'])
