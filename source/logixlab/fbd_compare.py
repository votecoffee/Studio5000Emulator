"""REAL comparison/limit Block forms with BOOL results."""
import math

from .comparisons import nonfinite_float
from .integer_math import CONTROLLERS
from .model import ModelError
from .real_math import real
from .relations import INSTRUCTION_RELATIONS as COMPARE, within_limits

TYPES={**dict.fromkeys(COMPARE,'FBD_COMPARE'),'LIM':'FBD_LIMIT'}
SCHEMAS={
    'FBD_COMPARE':{'EnableIn':'BOOL','SourceA':'REAL','SourceB':'REAL','EnableOut':'BOOL','Dest':'BOOL'},
    'FBD_LIMIT':{'EnableIn':'BOOL','LowLimit':'REAL','Test':'REAL','HighLimit':'REAL','EnableOut':'BOOL','Dest':'BOOL'}}
INSTRUCTIONS=frozenset(TYPES)


def default(dtype):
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
    # Native v35 Block tables specify N/A; do not overwrite saved results/enables.
    validate(engine,op,scope)


def execute(engine,op,scope):
    _,_,obj=validate(engine,op,scope)
    def read(name):
        value=obj[name]
        if type(value) not in (int,float):raise ModelError('FBD '+op.name+' '+name+' is unknown or not REAL')
        return value if nonfinite_float(value) else real(value)
    enabled = True
    if op.name=='LIM':
        operands = tuple(read(pin) for pin in ('LowLimit', 'Test', 'HighLimit'))
        enabled = not any(math.isnan(value) for value in operands)
        result = within_limits(*operands)
    else:result=COMPARE[op.name](read('SourceA'),read('SourceB'))
    obj.update(EnableIn=True,EnableOut=enabled,Dest=result)


def description():
    return dict(instructions=sorted(TYPES),records=SCHEMAS,language='FBD Block',
                comparison='Two known float32 inputs, including NaN and signed infinity, produce a BOOL result with no tolerance',
                limits='Inclusive bounds, reversed outside ranges and ordered infinities. NaN clears EnableOut and Dest.',
                lifecycle='No hidden state; prescan retains enables/Dest; disabled/skipped blocks retain Dest',
                failures='Unknown required inputs fail the whole advance',
                native_runtime_parity=False,
                remaining=['Strings, integer/wide Block operands and packed layouts',
                           'Native lifecycle/nonfinite/fault/transfer qualification and later-version mnemonic aliases'])
