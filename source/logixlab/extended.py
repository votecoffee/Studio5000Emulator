"""Typed data and expression instructions, with explicit supported-form checks."""
import copy
import re
from .expressions import Expression
from .conditions import Condition
from . import string_operations, string_conversions, numeric_copy, numeric_fill, aggregate_copy, size_truncate, comparisons, wide_st, lreal_expressions
from .integer_math import NARROW_RESULT_TYPES, WIDE_TYPES, CONTROLLERS
from .model import INT_BITS, literal
from . import numeric_storage, time_values
from .model import ModelError, coerce

EXTENDED = {'COP','CPS','FLL','SIZE','CPT','CONCAT','MID','DTOS','STOD','TRN','CMP','MEQ'}
COMPARE = frozenset(comparisons.RELATIONS)


class Extensions:
    def __init__(self, engine):
        self.engine=engine
        self.memory=engine.memory
        self.expressions={}
        self.conditions={}

    def condition(self,text,*,allow_wide=False,bcd=False,lreal=False,integer_literals=False,radix_literals=False):
        key=(text,allow_wide,bcd,lreal,integer_literals,radix_literals)
        if key not in self.conditions:self.conditions[key]=Condition(text,allow_wide=allow_wide,bcd=bcd,lreal=lreal,integer_literals=integer_literals,radix_literals=radix_literals)
        return self.conditions[key]

    def wide_mask_profile(self,args,scope):
        types=set();immediates=[]
        for ref in args:
            try:immediates.append(literal(ref))
            except ValueError:types.add(self.memory.resolve(ref,scope)[2])
        wide=types&WIDE_TYPES
        if not wide:return None
        if len(wide)!=1 or types-wide:raise ModelError('Wide MEQ requires matching declared operand types')
        if self.engine.project.version!='35' or self.engine.project.processor.upper() not in CONTROLLERS:
            raise ModelError('Wide MEQ requires the v35 ControlLogix 5580 profile')
        dtype=next(iter(wide))
        for value in immediates:
            if type(value) is not int or not -(1<<31)<=value<1<<31:
                raise ModelError('Wide MEQ immediates require signed DINT integers representable in the operand type')
            coerce(value,dtype)
        return dtype

    def masked(self,ref,scope,dtype=None):
        if dtype is not None:
            value=self.memory.read(ref,scope)
            if type(value) is not int:raise ModelError('Wide MEQ requires known scalar integer operands')
            return coerce(value,dtype)&((1<<INT_BITS[dtype])-1)
        if re.fullmatch(r'(?:2|8|16)#[0-9A-Fa-f_]+',ref):
            value=literal(ref)
            if not 0<=value<=0xffffffff:raise ModelError('MEQ immediate exceeds 32 bits')
            return value
        value=self.integer(ref,scope)
        try:dtype=self.memory.resolve(ref,scope)[2]
        except ModelError:dtype='DINT'
        # MEQ zero-extends signed SINT/INT values, unlike ordinary signed math.
        return value & ((1<<{'SINT':8,'INT':16,'DINT':32}[dtype])-1)

    def integer(self,ref,scope,*,string_position=False):
        if string_position:
            word=string_operations.position_word(self.memory,ref)
            if word is not None:return word
        value=self.memory.read(ref,scope)
        try:dtype=self.memory.resolve(ref,scope)[2]
        except ModelError:dtype='DINT'  # A literal already accepted by read().
        if dtype not in ('SINT','INT','DINT'):raise ModelError('This operand requires SINT, INT or DINT')
        if isinstance(value,bool) or not isinstance(value,int):raise ModelError('Integer operand required')
        coerce(value,'DINT')
        return value

    def numeric_destination(self,ref,scope,integer=False,wide=False,temporal=False):
        key,parts,dtype=self.memory.check_writable(ref,scope)
        allowed=set(('SINT','INT','DINT') if integer else ('SINT','INT','DINT','REAL'))
        if wide:allowed.update((*WIDE_TYPES,'LREAL'))
        if temporal:allowed.update(time_values.TYPES)
        if dtype not in allowed:
            raise ModelError('Numeric scalar destination required')
        value=self.memory.at(key,parts) if wide else self.memory.read(ref,scope)
        if isinstance(value,(dict,list,bool)):raise ModelError('Numeric scalar destination required')
        return dtype

    def is_string(self,ref,scope):
        previous=self.memory.structural
        if comparisons.available(self.engine.project):
            if ref.startswith("'"):return True
            self.memory.structural=True
        try:return self.memory.project.string_capacity(self.memory.resolve(ref,scope)[2]) is not None
        except ModelError:return False
        finally:self.memory.structural=previous

    def expression(self,text,*,bcd=False,floating_literals=False,integer_literals=False,radix_literals=False):
        key=(text,bcd,floating_literals,integer_literals,radix_literals)
        if key not in self.expressions:self.expressions[key]=Expression(text,bcd=bcd,floating_literals=floating_literals,integer_literals=integer_literals,radix_literals=radix_literals,temporal_literals=floating_literals and integer_literals and radix_literals)
        return self.expressions[key]

    def compute(self,args,scope,execute=False):
        dtype=self.numeric_destination(args[0],scope,wide=True,temporal=True)
        expression=self.expression(args[1],bcd=True,floating_literals=True,integer_literals=True,radix_literals=True)
        temporal=time_values.expression_profile(expression,self.memory,scope,dtype,consumer='CPT')
        if temporal is not None:
            if execute:
                return time_values.evaluate_expression(expression, self.memory, scope, temporal), False
            return
        narrow_real = dtype in NARROW_RESULT_TYPES and numeric_storage.available(self.engine.project)
        floating=(lreal_expressions.analyze(expression,self.memory,scope,dtype,consumer='CPT') or
                  lreal_expressions.analyze(expression,self.memory,scope,dtype,consumer='CPT',precision='REAL'))
        if floating is not None:
            if execute:
                result = lreal_expressions.evaluate(expression, self.memory, scope, floating)
                return result, narrow_real and floating.get('precision') == 'REAL'
            return
        partial_integer = execute and numeric_storage.available(self.engine.project)
        profile = wide_st.analyze(expression, self.memory, scope, dtype, consumer='CPT',
                                  partial_integer_arithmetic=partial_integer)
        if profile is not None:
            if profile[1]!='number':raise ModelError('CPT requires a numeric expression result')
            if execute:
                return wide_st.evaluate(expression, self.memory, scope, profile,
                                        partial_integer_arithmetic=partial_integer), False
        elif execute:
            result = expression.evaluate(self.memory, scope, dtype, partial_integer_arithmetic=partial_integer)
            return result, narrow_real and type(result) is float
        else:
            expression.validate(self.memory, scope, dtype)

    def block(self,op,scope,execute=False,*,kind=None,check_destination=None):
        n,a=op.name,op.args
        routine = self.engine._executing_routine
        if execute and routine is not None:
            kind = routine.kind
        if n == 'FLL':
            if numeric_fill.handle(self.engine, op, scope, execute=execute, kind=kind,
                                   check_destination=check_destination):
                return
            if numeric_fill.aggregate_handle(self.engine, op, scope, execute=execute, kind=kind,
                                             check_destination=check_destination):
                return
        if n in ('COP','CPS'):
            ladder = kind == 'RLL'
            if aggregate_copy.handle(self.engine, op, scope, execute=execute, ladder=ladder,
                                     check_destination=check_destination):
                return
            if not execute and numeric_copy.preflight(self.engine, op, scope, ladder=ladder):
                return
            previous=self.memory.structural;self.memory.structural=True
            try:
                types = {self.memory.resolve(ref, scope)[2] for ref in a[:2]}
                if types & time_values.TYPES:
                    raise ModelError('Time/date COP/CPS require a qualified byte-copy profile')
                if ('LREAL' in types and
                    (self.engine.project.version!='35' or self.engine.project.processor.upper() not in CONTROLLERS)):
                    raise ModelError('LREAL COP/CPS byte-copy forms remain unqualified')
            finally:self.memory.structural=previous
        count = (numeric_copy.read_length(self.engine, a[2], scope)
                 if n in ('COP', 'CPS')
                 else self.integer(a[2], scope))
        self.memory.check_writable(a[1],scope)
        if n in ('COP','CPS'):
            specification=numeric_copy.plan(self.engine,op,scope,count,ladder=ladder)
            if specification is not None:
                if execute:
                    numeric_copy.execute(self.engine, specification, check_destination=check_destination)
                return
        dk,dparts,dt=self.memory.region(a[1],count,scope)
        if check_destination is not None:
            for path in dparts:
                check_destination(dk, path)
        if n in ('COP','CPS'):
            sk,sparts,st=self.memory.region(a[0],count,scope)
            if st!=dt:raise ModelError('COP/CPS currently require identical declared element types; byte reinterpretation is blocked')
            if execute:
                # Native COP supports propagation through overlapping array elements.
                for source,dest in zip(sparts,dparts):self.memory.store(dk,dest,self.memory.at(sk,source))
        else:
            value=self.memory.read(a[0],scope)
            if isinstance(value,(bool,dict,list)):raise ModelError('FLL requires a numeric scalar source')
            aggregate=dt in ('TIMER','COUNTER','CONTROL','STRING') or dt.lower() in self.memory.project.udts
            if aggregate:
                if not isinstance(value,int) or value!=0:raise ModelError('FLL of structures currently supports DINT zero only')
                def zero(obj):
                    if isinstance(obj,dict):return {k:zero(v) for k,v in obj.items()}
                    if isinstance(obj,list):return [zero(v) for v in obj]
                    return False if isinstance(obj,bool) else 0.0 if isinstance(obj,float) else 0
                if execute:
                    for dest in dparts:self.memory.store(dk,dest,self.memory.project.default(dt) if dt=='CONTROL' else zero(self.memory.at(dk,dest)))
            else:
                if dt not in ('SINT','INT','DINT','REAL'):raise ModelError('Unsupported FLL destination type')
                # Out-of-range narrowing is blocked instead of guessing native truncation.
                value=coerce(value,dt)
                if execute:
                    for dest in dparts:self.memory.store(dk,dest,value)

    def calculation_preflight(self,op,scope):
        """Check numeric CPT/CMP without consuming saved values or indices."""
        if op.name not in ('CPT','CMP') or not comparisons.available(self.engine.project):return False
        previous=self.memory.structural
        self.memory.structural=True
        try:
            expression=self.expression(op.args[1],bcd=True,floating_literals=True,integer_literals=True,radix_literals=True) if op.name=='CPT' else self.condition(op.args[0],allow_wide=True,bcd=True,lreal=True,radix_literals=True)
            for ref in expression.refs:
                dtype=self.memory.resolve(ref,scope)[2]
                if dtype not in {*INT_BITS,'REAL','LREAL','BOOL',*time_values.TYPES}:return False
                if isinstance(self.memory.read(ref,scope,allow_time=dtype in time_values.TYPES),(list,dict)):
                    raise ModelError('CPT/CMP references require scalar numeric or BOOL elements')
            if op.name=='CPT':self.compute(op.args,scope)
            else:expression.validate(self.memory,scope)
        finally:self.memory.structural=previous
        return True

    def string_preflight(self,op,scope):
        """Validate represented strings without reading live data or indices."""
        if not comparisons.available(self.engine.project):return False
        n,a=op.name,op.args
        calls={'CONCAT','MID','DTOS','STOD'}|string_operations.INSTRUCTIONS|string_conversions.INSTRUCTIONS
        if n not in calls|COMPARE|{'CMP'}:return False
        previous=self.memory.structural
        self.memory.structural=True
        try:
            def text(ref,write=False):return string_operations.string_operand(self.memory,ref,scope,destination=write)
            def integer(ref,write=False):string_operations.integer_operand(self.memory,ref,scope,destination=write)
            if n in COMPARE:
                if not any(self.is_string(ref,scope) for ref in a):return False
                for ref in a:
                    if string_operations.string_literal(ref) is None:text(ref)
            elif n=='CMP':
                condition=self.condition(a[0],allow_wide=True,bcd=True,lreal=True,radix_literals=True)
                if time_values.condition_profile(condition,self.memory,scope) is not None:return True
                strings=[ref for ref in condition.refs if self.is_string(ref,scope)]
                if not strings:return False
                for ref in condition.refs:
                    if ref in strings:text(ref)
                    elif isinstance(self.memory.read(ref,scope),(dict,list)):
                        raise ModelError('String CMP requires scalar operands')
                condition.validate(self.memory,scope)
            elif n in string_operations.INSTRUCTIONS:string_operations.validate(self.memory,op,scope)
            elif n in string_conversions.INSTRUCTIONS:string_conversions.validate(self.memory,op,scope)
            elif n=='CONCAT':text(a[0]);text(a[1]);text(a[2],True)
            elif n=='MID':
                capacity=text(a[0]);integer(a[1]);integer(a[2]);text(a[3],True)
                for ref,minimum,maximum in ((a[1],0,(1<<31)-1),(a[2],1,capacity)):
                    try:value=string_operations.position_literal(self.memory,ref)
                    except ValueError:continue
                    if not minimum<=value<=maximum:
                        raise ModelError('MID requires nonnegative quantity and Start within source DATA capacity')
            elif n=='DTOS':string_conversions.dtos_operand(self.memory,a[0],scope);text(a[1],True)
            else:text(a[0]);integer(a[1],True)
        finally:self.memory.structural=previous
        return True

    def validate(self,op,scope,*,kind=None):
        n,a=op.name,op.args
        if self.string_preflight(op,scope):return True
        if n in COMPARE and any(self.is_string(x,scope) for x in a):
            for arg in a:self.memory.string(arg,scope)
            return True
        if n in string_conversions.INSTRUCTIONS:
            string_conversions.validate(self.memory,op,scope);return True
        if n in string_operations.INSTRUCTIONS:
            string_operations.validate(self.memory,op,scope);return True
        if comparisons.validate(self.engine,op,scope):return True
        if n not in EXTENDED:return False
        if self.calculation_preflight(op,scope):return True
        if n in ('SIZE','TRN') and size_truncate.handle(self.engine,op,scope):return True
        if n=='CMP':self.condition(a[0],allow_wide=True,bcd=True,lreal=True,radix_literals=True).validate(self.memory,scope)
        elif n=='MEQ':
            dtype=self.wide_mask_profile(a,scope)
            for arg in a:self.masked(arg,scope,dtype)
        elif n in ('COP','CPS','FLL'):self.block(op,scope,kind=kind)
        elif n=='SIZE':
            value=self.memory.read(a[0],scope)
            dim=self.integer(a[1],scope)
            if not 0<=dim<=2:raise ModelError('SIZE dimension must be 0..2')
            for _ in range(dim):
                if not isinstance(value,list) or not value:raise ModelError('SIZE dimension exceeds array rank')
                value=value[0]
            if not isinstance(value,list):raise ModelError('SIZE source must address an array')
            self.numeric_destination(a[2],scope,integer=True)
        elif n=='CPT':self.compute(a,scope)
        elif n=='TRN':
            self.numeric_destination(a[1],scope)
            value=self.memory.read(a[0],scope)
            if isinstance(value,(dict,list,bool)) or not isinstance(value,(int,float)):raise ModelError('Numeric TRN source required')
            try:dtype=self.memory.resolve(a[0],scope)[2]
            except ModelError:dtype='REAL'
            if dtype!='REAL':raise ModelError('TRN currently requires a REAL source tag or numeric immediate')
        elif n in ('CONCAT','MID'):
            sources=a[:2] if n=='CONCAT' else a[:1]
            for source in sources:self.memory.string(source,scope)
            dest=a[2] if n=='CONCAT' else a[3]
            self.memory.string(dest,scope);self.memory.check_writable(dest,scope)
            if n=='MID':
                length,start=self.integer(a[1],scope),self.integer(a[2],scope)
                if length<0 or start<1:raise ModelError('MID requires nonnegative length and a one-based start')
        elif n=='DTOS':
            self.integer(a[0],scope);self.memory.string(a[1],scope);self.memory.check_writable(a[1],scope)
        elif n=='STOD':
            self.memory.string(a[0],scope);self.numeric_destination(a[1],scope,integer=True)
        return True

    def execute(self,op,power,scope,*,check_destination=None):
        n,a=op.name,op.args
        if n in COMPARE:
            if not power:return False
            if any(self.is_string(x,scope) for x in a):
                return string_operations.compare(self.engine, op, scope, comparisons.RELATIONS[n])
        if n in string_conversions.INSTRUCTIONS:
            if power:string_conversions.execute(self.engine,op,scope,check_destination=check_destination)
            return power
        if n in string_operations.INSTRUCTIONS:
            if power:string_operations.execute(self.engine,op,scope,check_destination=check_destination)
            return power
        if n in comparisons.INSTRUCTIONS and comparisons.available(self.engine.project):
            return comparisons.execute(self.engine,op,power,scope)
        if n not in EXTENDED:return None
        if not power:return power
        if n in ('SIZE','TRN') and size_truncate.handle(self.engine,op,scope,execute=True):return power
        if n=='CMP':
            condition = self.condition(a[0], allow_wide=True, bcd=True, lreal=True, radix_literals=True)
            return condition.evaluate(self.memory, scope, allow_nonfinite_relations=True,
                                      partial_numeric_relations=True, partial_string_relations=string_operations.scheduled_ladder_context(self.engine))
        if n=='MEQ':
            dtype=self.wide_mask_profile(a,scope)
            source,mask,compare=(self.masked(x,scope,dtype) for x in a)
            return (source&mask)==(compare&mask)
        if n in ('COP','CPS','FLL'):self.block(op,scope,execute=True)
        elif n=='SIZE':
            value=self.memory.read(a[0],scope)
            dimension=self.integer(a[1],scope)
            if not 0<=dimension<=2:raise ModelError('SIZE dimension must be 0..2')
            for _ in range(dimension):
                if not isinstance(value,list) or not value:raise ModelError('SIZE dimension exceeds array rank')
                value=value[0]
            if not isinstance(value,list):raise ModelError('SIZE dimension exceeds array rank')
            self.memory.write(a[2],len(value),scope)
        elif n=='CPT':
            result, narrow_real = self.compute(a, scope, execute=True)
            if narrow_real:
                numeric_storage.write_real_math_result(self.memory, a[0], result, scope)
            elif result is None:
                key, parts, dtype = self.memory.check_writable(a[0], scope)
                if dtype not in time_values.TYPES and dtype != 'LINT':
                    raise ModelError('CPT requires a known numeric result')
                self.memory.store(key, parts, None)
            else:
                self.memory.write(a[0], result, scope)
        elif n=='TRN':self.memory.write(a[1],__import__('math').trunc(coerce(self.memory.read(a[0],scope),'REAL')),scope)
        elif n=='CONCAT':
            string_operations.concatenate(self.engine, op, scope, check_destination=check_destination)
        elif n=='MID':
            length,start=(self.integer(ref,scope,string_position=True) for ref in a[1:3])
            string_operations.middle(self.engine, op, scope, start=start, quantity=length,
                                     check_destination=check_destination)
        elif n=='DTOS':
            if comparisons.available(self.engine.project):
                text=string_conversions.format_dint(self.memory.read(a[0],scope))
            else:
                text=str(self.integer(a[0],scope))
            self.memory.write_string(a[1],text,scope,check_destination=check_destination)
        elif n=='STOD':
            string_conversions.write_integer(self.engine,a[0],a[1],scope)
        return power
