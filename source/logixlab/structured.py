"""Bounded Structured Text parser and execution; never Python eval/exec."""
import copy
import re
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass,field
from functools import partial
from .model import ModelError,Op,UnknownValueError,operand_problem
from .expressions import selector_references
from .st_expression import STExpression
from . import comparisons, ladder_message, lreal_expressions, numeric_storage, string_operations, time_values, wide_st
from . import system_values, array_sort, st_cases, st_timers, st_counter, st_oneshot, st_scale, st_signal, st_rate, st_moving, st_capture, st_filter, st_digital, st_accumulate, st_discrete, st_select, st_derivative, st_curves, st_pi, st_split_range, st_position_proportional, st_ramp_soak, st_process_alarm, st_pide, st_imc, st_cc, st_mmc, st_bit_moves, numeric_copy, numeric_fill
from .integer_math import WIDE_TYPES
from . import alarm_operands, alarm_set, hmi_button
from .alarm_instructions import MODELS as ALARM_MODELS

ST_CALLS={'COP','CPS','FLL','SIZE','CONCAT','MID','DTOS','STOD','FIND','INSERT','DELETE','LOWER','UPPER','STOR','RTOS','EVENT','UID','UIE','JSR','SBR','RET','SFP','SFR','TND','EOT','GSV','SSV','IOT','MSG','SWPB','HMIBC','ASO','SRT',*ALARM_MODELS,*st_timers.INSTRUCTIONS,*st_counter.INSTRUCTIONS,*st_oneshot.INSTRUCTIONS,*st_scale.INSTRUCTIONS,*st_signal.INSTRUCTIONS,*st_rate.INSTRUCTIONS,*st_moving.INSTRUCTIONS,*st_capture.INSTRUCTIONS,*st_filter.INSTRUCTIONS,*st_digital.INSTRUCTIONS,*st_accumulate.INSTRUCTIONS,*st_discrete.INSTRUCTIONS,*st_select.INSTRUCTIONS,*st_derivative.INSTRUCTIONS,*st_curves.INSTRUCTIONS,*st_pi.INSTRUCTIONS,*st_split_range.INSTRUCTIONS,*st_position_proportional.INSTRUCTIONS,*st_ramp_soak.INSTRUCTIONS,*st_process_alarm.INSTRUCTIONS,*st_pide.INSTRUCTIONS,*st_imc.INSTRUCTIONS,*st_cc.INSTRUCTIONS,*st_mmc.INSTRUCTIONS,*st_bit_moves.INSTRUCTIONS}


def loop_path_overlap(write, bound, *, indirect):
    """Match candidate array indices while keeping structure member names exact."""
    return all(
        left == right or (indirect and isinstance(left, int) and isinstance(right, int))
        for left, right in zip(write, bound)
    )


SCALAR_CALL_DESTINATIONS = {'SIZE': 2, 'STOD': 1, 'STOR': 1, 'FIND': 3, 'SWPB': 2}
STRING_CALL_DESTINATIONS = {'CONCAT': 2, 'MID': 3, 'LOWER': 1, 'UPPER': 1,
                            'INSERT': 3, 'DELETE': 3, 'DTOS': 1, 'RTOS': 1}


def counter_write_path(parts):
    """A bit write changes the integer that holds the bit."""
    return parts[:-1] if parts and isinstance(parts[-1], tuple) else parts


@dataclass
class Statement:
    kind:str
    line:int
    text:str
    target:str=''
    expr:str=''
    start:str=''
    limit:str=''
    step:str='1'
    reset:bool=False
    op:object=None
    body:list=field(default_factory=list)
    tests:list=field(default_factory=list)
    otherwise:list=field(default_factory=list)
    cases:list=field(default_factory=list)


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.body)
        for _,body in node.tests:yield from walk(body)
        for _,body in node.cases:yield from walk(body)
        yield from walk(node.otherwise)


def clean_comments(source):
    result=list(source);pos=0
    while pos<len(source):
        if source[pos]=="'":
            pos+=1
            while pos<len(source) and source[pos]!="'":
                if source[pos] in '\r\n':raise ModelError('ST string literals cannot span lines')
                pos+=2 if source[pos]=='$' else 1
            if pos>=len(source):raise ModelError('Unclosed ST string literal')
            pos+=1;continue
        end=None
        if source[pos:pos+2]=='//':
            end=source.find('\n',pos+2)
            if end<0:end=len(source)
        elif source[pos:pos+2] in ('(*','/*'):
            opening=source[pos:pos+2];closing='*)' if opening=='(*' else '*/'
            end=source.find(closing,pos+2)
            if end<0:raise ModelError('Unclosed ST comment')
            if opening in source[pos+2:end]:raise ModelError('Nested ST comments are unsupported')
            end+=2
        if end is not None:
            for i in range(pos,end):
                if result[i]!='\n':result[i]=' '
            pos=end
        else:pos+=1
    return ''.join(result)


class Parser:
    def __init__(self,source):
        if len(source)>1_000_000:raise ModelError('ST routine exceeds 1 MB')
        self.source=clean_comments(source);self.lines=source.split('\n');self.tokens=[];pos=0;line=0
        while pos<len(self.source):
            c=self.source[pos]
            if c.isspace():line+=c=='\n';pos+=1;continue
            start=pos
            if c=="'":
                pos+=1
                while pos<len(self.source) and self.source[pos]!="'":pos+=2 if self.source[pos]=='$' else 1
                if pos>=len(self.source):raise ModelError('Unclosed ST string literal')
                pos+=1
            else:
                try:
                    temporal = time_values.scan(self.source, pos) if c in 'TtLlDd' else None
                except ValueError as error:
                    raise ModelError(f'ST line {line+1}: {error}') from error
                if temporal is not None:
                    pos = temporal[0]
                else:
                    match=re.match(st_cases.NUMBER+r'|[A-Za-z_][\w]*|\[:=\]|:=|\.\.|<=|>=|<>|\*\*|[+*/(),;:\[\].=<>\-&@\\]',self.source[pos:])
                    if not match:raise ModelError(f'ST line {line+1}: unsupported syntax near {self.source[pos:pos+24]!r}')
                    pos+=len(match[0])
            token = self.source[start:pos]
            self.tokens.append((token, start, pos, line))
            line += token.count('\n')
        if len(self.tokens)>50000:raise ModelError('ST routine exceeds 50000 tokens')
        self.tokens.append(('<END>',len(source),len(source),line));self.pos=0;self.depth=0

    def word(self):return self.tokens[self.pos][0].upper()

    def expect(self,value):
        if self.word()!=value:raise ModelError(f'ST line {self.tokens[self.pos][3]+1}: expected {value}, found {self.word()}')
        token=self.tokens[self.pos];self.pos+=1;return token

    def capture(self,stops):
        start=self.pos;depth=0
        while self.word()!='<END>':
            word=self.word()
            if not depth and word in stops:break
            if word in ('(','['):depth+=1
            elif word in (')',']'):
                depth-=1
                if depth<0:raise ModelError('Unbalanced ST expression')
            self.pos+=1
        if self.pos==start:raise ModelError('Missing ST expression/operand')
        if depth:raise ModelError('Unclosed ST expression')
        return self.source[self.tokens[start][1]:self.tokens[self.pos-1][2]].strip()

    def node(self,kind,start):return Statement(kind,start[3],self.lines[start[3]].strip())

    def case_label(self):
        cursor=self.pos
        while cursor<len(self.tokens):
            word=self.tokens[cursor][0]
            if word==':':return True
            if not re.fullmatch(r'[+\-]|\.\.|,|'+st_cases.NUMBER,word):return False
            cursor+=1
        return False

    def block(self,stops=(),case=False):
        self.depth+=1
        if self.depth>64:raise ModelError('ST construct nesting exceeds 64')
        out=[]
        try:
            while self.word()!='<END>' and self.word() not in stops and not(case and self.case_label()):
                if self.word()==';':self.pos+=1;continue
                out.append(self.statement())
            return out
        finally:self.depth-=1

    def statement(self):
        token=self.tokens[self.pos];word=self.word()
        if word=='IF':
            self.pos+=1;n=self.node('if',token)
            while True:
                expr=self.capture({'THEN'});self.expect('THEN')
                n.tests.append((expr,self.block({'ELSIF','ELSE','END_IF'})))
                if self.word()!='ELSIF':break
                self.pos+=1
            if self.word()=='ELSE':self.pos+=1;n.otherwise=self.block({'END_IF'})
            self.expect('END_IF');self.expect(';');return n
        if word=='FOR':
            self.pos+=1;n=self.node('for',token);n.target=self.capture({':='});self.expect(':=')
            n.start=self.capture({'TO'});self.expect('TO');n.limit=self.capture({'BY','DO'})
            if self.word()=='BY':self.pos+=1;n.step=self.capture({'DO'})
            self.expect('DO');n.body=self.block({'END_FOR'});self.expect('END_FOR');self.expect(';');return n
        if word=='WHILE':
            self.pos+=1;n=self.node('while',token);n.expr=self.capture({'DO'});self.expect('DO')
            n.body=self.block({'END_WHILE'});self.expect('END_WHILE');self.expect(';');return n
        if word=='REPEAT':
            self.pos+=1;n=self.node('repeat',token);n.body=self.block({'UNTIL'});self.expect('UNTIL')
            n.expr=self.capture({'END_REPEAT'});self.expect('END_REPEAT');self.expect(';');return n
        if word=='CASE':
            self.pos+=1;n=self.node('case',token);n.expr=self.capture({'OF'});self.expect('OF')
            while self.word() not in ('ELSE','END_CASE','<END>'):
                labels=self.capture({':'});self.expect(':');ranges=st_cases.labels(labels)
                n.cases.append((ranges,self.block({'ELSE','END_CASE'},case=True)))
            if self.word()=='ELSE':self.pos+=1;n.otherwise=self.block({'END_CASE'})
            self.expect('END_CASE');self.expect(';');return n
        if word=='EXIT':self.pos+=1;self.expect(';');return self.node('exit',token)
        start=self.pos;fragment=self.capture({';'});self.expect(';')
        assignment=re.match(r'^(.*?)\s*(\[:=\]|:=)\s*(.+)$',fragment,re.S)
        if assignment:
            n=self.node('assign',token);n.target,n.expr=assignment[1].strip(),assignment[3].strip();n.reset=assignment[2]=='[:=]';return n
        tokens=self.tokens[start:self.pos-1]
        if len(tokens)<3 or not re.fullmatch(r'[A-Za-z_]\w*',tokens[0][0]) or tokens[1][0]!='(' or tokens[-1][0]!=')':
            raise ModelError(f'ST line {token[3]+1}: expected assignment or instruction call')
        args=[];first=2;depth=0
        for i in range(2,len(tokens)-1):
            t=tokens[i][0]
            if t in ('(','['):depth+=1
            elif t in (')',']'):depth-=1
            elif t==',' and not depth:
                args.append(self.source[tokens[first][1]:tokens[i][1]].strip());first=i+1
        if first<len(tokens)-1:args.append(self.source[tokens[first][1]:tokens[-1][1]].strip())
        if tokens[0][0].upper()=='SRT':
            if len(args)!=3:raise ModelError('ST SRT requires array, dimension and CONTROL operands')
            args+=['?','?']
        n=self.node('call',token);n.op=Op(tokens[0][0].upper(),args);return n

    def parse(self):
        result=self.block();self.expect('<END>');return result


class ExitLoop(Exception):pass


class Structured:
    def __init__(self,engine):self.engine=engine;self.memory=engine.memory;self.expressions={}

    def expression(self,text):
        if text not in self.expressions:
            self.expressions[text] = STExpression(text, alarm_reader=partial(alarm_operands.read, self.engine))
        return self.expressions[text]

    def type(self,text,scope,dtype=None,*,assignment=False):
        return self.expression(text).analyze(self.memory,scope,dtype,assignment=assignment)[0]

    def value(self,text,scope,dtype=None,*,assignment=False):
        return self.expression(text).evaluate(self.memory,scope,dtype,assignment=assignment)

    def boolean(self,text,scope):
        result=self.value(text,scope)
        if not isinstance(result,bool):raise ModelError('ST condition requires BOOL')
        return result

    def integer(self,text,scope):
        value=self.value(text,scope)
        if isinstance(value,bool) or not isinstance(value,int):raise ModelError('ST loop operand requires an integer')
        return value

    def loop_references(self, node, scope):
        operands = dict.fromkeys((ref, scope) for expr in (node.limit, node.step)
                                 for ref in self.expression(expr).refs)
        selectors = dict.fromkeys(selector for ref, owner in operands
                                  for selector in selector_references(self.memory, ref, owner))
        return tuple(operands | selectors), bool(selectors)

    def loop_dependencies(self, references):
        calls = self.engine.calls
        indirect = numeric_copy.available(self.engine.project)
        return [calls.operand(ref, scope, indirect=indirect) for ref, scope in references]

    def check_loop_counter(self, counter, dependencies):
        from .calls import overlaps
        if any(overlaps(counter, dep) for dep in dependencies):
            raise ModelError('FOR bounds/step cannot depend on its counter')

    def loop_operands(self, node, scope, references):
        calls = self.engine.calls
        # FOR selects storage in the current routine, including inside an AOI.
        # JSR's restrictions on transferring indirect arguments do not apply.
        counter = calls.operand(node.target, scope, writable=True, indirect=numeric_copy.available(self.engine.project))
        if counter.dims:
            raise ModelError('FOR counter must select one scalar')
        dependencies = self.loop_dependencies(references)
        self.check_loop_counter(counter, dependencies)
        return counter, dependencies

    def loop_contract(self,node,scope):
        references, _ = self.loop_references(node, scope)
        counter, dependencies = self.loop_operands(node, scope, references)
        writes=[];extra_writes=[]
        for item in walk(node.body):
            if item.kind in ('assign','for'):writes.append(item.target)
            elif item.kind=='call':
                op=item.op
                if op.name in ('GSV','SSV'):
                    extra_writes.extend(system_values.write_effects(self.engine,op,scope))
                elif op.name=='FLL':
                    effects=numeric_fill.write_effects(self.engine,op,scope)
                    if effects is None:writes.append(op.args[1])
                    else:extra_writes.extend(effects)
                elif op.name in ('COP','CPS'):extra_writes.extend(numeric_copy.write_effects(self.engine,op,scope))
                elif op.name=='SRT':extra_writes.extend(array_sort.write_effects(self.memory,op,scope))
                elif op.name in st_moving.INSTRUCTIONS or op.name=='DEDT':writes.extend(op.args[:2])
                elif op.name == 'HMIBC' and op.name not in self.engine.project.aois:
                    writes.extend(op.args[0] + '.' + field for field in hmi_button.CHANGED_FIELDS)
                elif op.name in st_timers.INSTRUCTIONS|st_counter.INSTRUCTIONS|st_oneshot.INSTRUCTIONS|st_scale.INSTRUCTIONS|st_signal.INSTRUCTIONS|st_rate.INSTRUCTIONS|st_capture.INSTRUCTIONS|st_filter.INSTRUCTIONS|st_digital.INSTRUCTIONS|st_accumulate.INSTRUCTIONS|st_discrete.INSTRUCTIONS|st_select.INSTRUCTIONS|st_derivative.INSTRUCTIONS|st_curves.INSTRUCTIONS|st_pi.INSTRUCTIONS|st_split_range.INSTRUCTIONS|st_position_proportional.INSTRUCTIONS|st_ramp_soak.INSTRUCTIONS|st_process_alarm.INSTRUCTIONS|st_pide.INSTRUCTIONS|st_imc.INSTRUCTIONS|st_cc.INSTRUCTIONS|st_mmc.INSTRUCTIONS|st_bit_moves.INSTRUCTIONS:writes.append(op.args[0])
                elif op.name in self.engine.project.aois:
                    writes.append(op.args[0])
                    definition = self.engine.project.aois[op.name]
                    for parameter, argument in zip(definition.required, op.args[1:]):
                        usage = parameter.get('Usage')
                        name = parameter.get('Name').casefold()
                        # The AOI binder checks whether a null binding is allowed.
                        if usage == 'Output' or (usage == 'InOut'
                                and name not in definition.constant_inouts and argument.strip() != '0'):
                            writes.append(argument)
                elif op.name in ALARM_MODELS:
                    if problem := operand_problem(op, kind='ST'):
                        raise ModelError(problem)
                    writes.append(op.args[0])
                elif op.name == 'ASO':
                    if problem := operand_problem(op, kind='ST'):
                        raise ModelError(problem)
                    writes.append(op.args[1])
                else:
                    position = SCALAR_CALL_DESTINATIONS.get(op.name, STRING_CALL_DESTINATIONS.get(op.name))
                    if position is not None:
                        positions = (position,)
                    else:
                        positions = {'MSG': [0], 'SBR': range(len(op.args))}.get(op.name, ())
                    writes.extend(op.args[i] for i in positions if i<len(op.args))
        effects = [(key, parts, False) for key, parts in extra_writes]
        indirect = numeric_copy.available(self.engine.project)
        for ref in writes:
            key, parts, _ = self.memory.resolve(ref, scope)
            dynamic = indirect and not numeric_copy.static_reference(
                self.memory, ref, scope, follow_aliases=True, follow_bindings=True
            )
            effects.append((key, parts, dynamic))
        for key, parts, dynamic in effects:
            if (key == counter.key and not (dynamic or counter.deferred_overlap)
                    and loop_path_overlap(counter_write_path(parts), counter.parts, indirect=False)):
                raise ModelError('FOR body cannot write its active counter')
            if any(dep.key == key and loop_path_overlap(
                parts, dep.parts, indirect=dynamic or dep.deferred_overlap
            ) for dep in dependencies):
                raise ModelError('FOR body cannot modify tags used by its bounds/step')

    def validate(self,routine,scope):
        previous=(self.memory.structural,self.memory.validating);self.memory.structural=True;self.memory.validating=True
        def check(nodes,loops=0):
            for n in nodes:
                try:
                    if n.kind=='assign':
                        if alarm_operands.is_operand(n.target):
                            _, _, _, dtype = alarm_operands.destination(self.engine, n.target, scope)
                            result = self.type(n.expr, scope, dtype, assignment=True)
                            if dtype == 'BOOL' and result != 'bool' and n.expr.strip() not in ('0', '1'):
                                raise ModelError('Alarm command assignment requires BOOL or literal 0/1')
                            if dtype != 'BOOL' and result != 'number':
                                raise ModelError('Alarm setting assignment requires a numeric expression')
                            continue
                        key, parts, dtype = self.memory.check_writable(n.target, scope)
                        if dtype in time_values.TYPES:
                            if not time_values.available(self.engine.project):
                                raise ModelError('ST time/date assignment requires the v35 ControlLogix 5580 profile')
                            if isinstance(self.memory.at(key, parts), (list, dict)):
                                raise ModelError('ST time/date assignment requires a scalar destination')
                            self.type(n.expr, scope, dtype)
                            continue
                        result = self.type(n.expr, scope, dtype, assignment=True)
                        if isinstance(self.memory.read(n.target,scope),list):raise ModelError('Whole-array ST assignment is unsupported; use COP')
                        if dtype=='BOOL':
                            if result != 'bool':
                                tree=self.expression(n.expr).tree
                                if not(tree[0]=='literal' and type(tree[1]) is int and tree[1] in (0,1)):raise ModelError('BOOL assignment requires BOOL or literal 0/1')
                        elif dtype in ('SINT','INT','DINT','REAL','LREAL',*WIDE_TYPES):
                            if result != 'number' and not (dtype == 'LINT' and result == 'temporal'):
                                raise ModelError('Numeric assignment requires a numeric expression')
                        elif self.engine.project.string_capacity(dtype) is not None:
                            if result!='string':raise ModelError('String assignment requires a string expression')
                            expression = self.expression(n.expr)
                            tree = expression.tree
                            if tree[0] == 'ref':
                                ref = tree[1]
                                source = (expression.read_alarm(ref, scope, type_only=True)[0]
                                          if ref in expression.alarm_refs else self.memory.resolve(ref, scope)[2])
                                if source != dtype and (ref in expression.alarm_refs or not numeric_storage.available(self.engine.project)):
                                    raise ModelError('ST string tag assignment requires matching declared types')
                                if source != dtype:
                                    string_operations.string_operand(self.memory, ref, scope)
                                    string_operations.string_operand(self.memory, n.target, scope, destination=True)
                            if tree[0]=='string' and len(tree[1])>self.engine.project.string_capacity(dtype):raise ModelError('ST string literal exceeds destination capacity')
                        else:raise ModelError('Unsupported ST assignment type '+dtype)
                    elif n.kind=='call':
                        if n.op.name not in ST_CALLS and n.op.name not in self.engine.project.aois:raise ModelError('Unsupported ST instruction '+n.op.name)
                        if n.op.name in ST_CALLS and n.op.name not in self.engine.project.aois:
                            problem=operand_problem(n.op, kind='ST')
                            if problem:raise ModelError(problem)
                        # MID values are runtime-checked; structural validation must
                        # not mistake a placeholder start value for an actual start.
                        if n.op.name=='MID':
                            a=n.op.args
                            for ref in (a[0],a[3]):self.memory.string(ref,scope)
                            self.memory.check_writable(a[3],scope)
                            for ref in a[1:3]:self.engine.extensions.integer(ref,scope,string_position=True)
                    elif n.kind=='if':
                        for expr,body in n.tests:
                            if self.type(expr,scope)!='bool':raise ModelError('IF requires a BOOL expression')
                            check(body,loops)
                        check(n.otherwise,loops)
                    elif n.kind=='for':
                        counter_type = self.memory.check_writable(n.target, scope)[2]
                        if counter_type not in ('SINT', 'INT', 'DINT') and not (
                                counter_type in WIDE_TYPES and numeric_storage.available(self.engine.project)):
                            raise ModelError('FOR counter requires an integer type supported by the controller profile')
                        for expr in (n.start,n.limit,n.step):
                            t,real,_=self.expression(expr).analyze(self.memory, scope)
                            if t!='number' or real:raise ModelError('FOR bounds and step must be integers')
                        self.loop_contract(n,scope)
                        check(n.body,loops+1)
                    elif n.kind in ('while','repeat'):
                        if self.type(n.expr,scope)!='bool':raise ModelError('Loop condition requires BOOL')
                        check(n.body,loops+1)
                    elif n.kind=='case':
                        self.case_contract(n,scope)
                        for _,body in n.cases:check(body,loops)
                        check(n.otherwise,loops)
                    elif n.kind=='exit' and not loops:raise ModelError('EXIT requires a surrounding loop')
                except ModelError as e:raise ModelError(f'ST line {n.line+1}: {e}') from e
        try:check(routine.statements)
        finally:self.memory.structural,self.memory.validating=previous

    def case_contract(self,node,scope):
        previous = self.memory.structural
        self.memory.structural = True
        try:
            return self._case_contract(node, scope)
        finally:
            self.memory.structural = previous

    def _case_contract(self,node,scope):
        expression=self.expression(node.expr)
        declared={self.memory.resolve(ref,scope)[2] for ref in expression.refs}
        wide=bool(expression.typed_types or declared & WIDE_TYPES)
        profile=evaluate=None
        if wide or 'LREAL' in declared or expression.literal_types:
            profile=lreal_expressions.analyze(expression,self.memory,scope,consumer='CASE',precision=None)
        if profile is not None:
            dtype=profile.get('precision','LREAL')
            kind=profile['result_type']
            evaluate=lreal_expressions.evaluate
        elif wide:
            if expression.temporal_types:
                raise ModelError('Wide integer CASE selectors require integer operands')
            profile=wide_st.analyze(expression,self.memory,scope,consumer='CASE')
            dtype,kind,_=profile
            evaluate=partial(wide_st.evaluate, zero_extend_bitwise=True)
        else:
            kind,real,_=expression.analyze(self.memory,scope)
            dtype='REAL' if real else 'DINT'
        if kind!='number':raise ModelError('CASE requires a numeric expression')
        return [(st_cases.normalize(ranges,dtype),body) for ranges,body in node.cases],profile,evaluate

    def tick(self):
        self.engine.budget-=1
        if self.engine.budget<0:raise ModelError('ST instruction budget exceeded')

    def trace(self,routine,n,context,power=True,detail=''):
        self.engine.trace.append({'routine':routine.key,'number':str(n.line),'context':context,'language':'ST','power':power,
                                  'statement':n.kind,'detail':str(detail),'events':[],
                                  'task':self.engine._executing_task,'release_ms':self.engine.time_ms})
        if len(self.engine.trace)>5000:self.engine.trace=self.engine.trace[-5000:]

    def execute(self,routine,scope,depth,context='',*,check_caller=None):
        from .runtime import ReturnRoutine
        from .calls import BreakLoop
        dispatch = self.engine._event_dispatch
        active_loop_reads = []
        active_counters = []
        enclosing_guards = self.engine.calls.counter_guards()

        def loop_bounds(loop):
            return self.integer(loop.step, scope), self.integer(loop.limit, scope)

        @contextmanager
        def watch_loop(loop, counter):
            def read_operands():
                return self.memory.read(counter.ref, counter.scope), *loop_bounds(loop)

            watch = dispatch.watch_for_operands(read_operands) if dispatch else nullcontext()
            active_loop_reads.append(read_operands)
            active_counters.append(counter)
            try:
                with watch:
                    yield
            finally:
                active_counters.pop()
                active_loop_reads.pop()

        def protect_counter(key, parts, *, message='FOR body cannot write an active counter'):
            parts = counter_write_path(parts)
            if any(key == counter.key and loop_path_overlap(parts, counter.parts, indirect=False)
                   for counter in active_counters):
                raise ModelError(message)

        def protect_write(key, parts):
            protect_counter(key, parts)
            if check_caller is not None:
                check_caller(key, parts)
            for check in enclosing_guards:
                check(key, parts, message='JSR changed an active FOR counter through a Structured Text write')

        def protect_aoi_inouts(definition, bindings):
            for parameter in definition.inouts:
                name = parameter.get('Name').casefold()
                binding = bindings[name]
                if binding is not None and name not in definition.constant_inouts:
                    key, parts, _ = self.memory.resolve(*binding)
                    protect_write(key, parts)

        def run(nodes):
            for n in nodes:
                self.tick()
                guard_writes = active_counters or enclosing_guards or check_caller is not None
                check_destination = protect_write if guard_writes else None
                try:
                    if n.kind=='assign':
                        if alarm_operands.is_operand(n.target):
                            _, _, _, dtype = alarm_operands.destination(self.engine, n.target, scope)
                            value = self.value(n.expr, scope, dtype, assignment=True)
                            value = alarm_operands.write(self.engine, n.target, scope, value)
                            self.trace(routine, n, context, detail=f'{n.target} = {value}')
                            continue
                        key, parts, dtype = self.memory.check_writable(n.target, scope)
                        capacity = self.engine.project.string_capacity(dtype)
                        if check_destination is not None and capacity is None:
                            check_destination(key, parts)
                        if capacity is not None and numeric_storage.available(self.engine.project):
                            expression = self.expression(n.expr)
                            kind, operand = expression.tree[:2]
                            if kind == 'ref' and operand not in expression.alarm_refs:
                                source_key, source_parts, source_type = self.memory.resolve(operand, scope)
                                if source_type == dtype:
                                    string_operations.string_operand(self.memory, operand, scope)
                                    record = self.memory.at(source_key, source_parts, mutable=False)
                                    if record['LEN'] is not None:
                                        # Check the stored length without interpreting the active bytes.
                                        self.memory.string(operand, scope, limit=0)
                                    if check_destination is not None:
                                        check_destination(key, parts)
                                    self.memory.store(key, parts, copy.deepcopy(record))
                                    self.trace(routine, n, context, detail=f'{n.target} copied from {operand}')
                                else:
                                    value, _ = string_operations.move_text(
                                        self.memory, n.target, scope, capacity, ref=operand,
                                        check_destination=check_destination,
                                    )
                                    self.trace(routine, n, context, detail=f'{n.target} = {value}')
                                continue
                        value = self.value(n.expr, scope, dtype, assignment=True)
                        if isinstance(value,str):
                            expression = self.expression(n.expr)
                            tree = expression.tree
                            if tree[0]=='ref' and tree[1] not in expression.alarm_refs:
                                sk,sp,st=self.memory.resolve(tree[1],scope)
                                if st!=dtype:raise ModelError('ST string tag assignment currently requires matching declared types')
                                if check_destination is not None:
                                    check_destination(key, parts)
                                self.memory.store(key,parts,copy.deepcopy(self.memory.read(tree[1],scope)))
                            else:
                                self.memory.write_string(n.target, value, scope, check_destination=check_destination)
                        elif value is None and (dtype in time_values.TYPES or dtype == 'LINT'):
                            self.memory.store(key, parts, None)
                        elif dtype in ('REAL', 'LREAL') and comparisons.nonfinite_float(value):
                            self.memory.write_floating_exception(n.target, value, scope)
                        else:
                            try:
                                self.memory.write(n.target, value, scope)
                            except OverflowError as error:
                                raise ModelError(f'ST assignment result exceeds finite {dtype} range') from error
                        self.trace(routine, n, context, detail=n.target + ' = ' +
                                   ('unknown' if value is None else str(value)))
                    elif n.kind=='call':
                        try:
                            destination = SCALAR_CALL_DESTINATIONS.get(n.op.name)
                            if check_destination is not None and destination is not None and n.op.name not in self.engine.project.aois:
                                key, parts, _ = self.memory.check_writable(n.op.args[destination], scope)
                                check_destination(key, parts)
                            if n.op.name == 'SRT':
                                array_sort.execute_st(
                                    self.memory, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_timers.INSTRUCTIONS | st_counter.INSTRUCTIONS:
                                handler = st_timers if n.op.name in st_timers.INSTRUCTIONS else st_counter
                                handler.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_oneshot.INSTRUCTIONS:st_oneshot.execute(self.engine,n.op,scope)
                            elif n.op.name=='HMIBC':hmi_button.execute(self.engine,n.op,scope)
                            elif n.op.name in ALARM_MODELS and n.op.name not in self.engine.project.aois:
                                ALARM_MODELS[n.op.name].execute(self.engine, n.op, True, scope, kind='ST')
                            elif n.op.name == 'ASO' and n.op.name not in self.engine.project.aois:
                                alarm_set.execute(self.engine, n.op, scope)
                            elif n.op.name in st_scale.INSTRUCTIONS:
                                st_scale.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_signal.INSTRUCTIONS:
                                st_signal.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_rate.INSTRUCTIONS:
                                st_rate.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_moving.INSTRUCTIONS:
                                st_moving.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_capture.INSTRUCTIONS:st_capture.execute(self.engine,n.op,scope)
                            elif n.op.name in st_filter.INSTRUCTIONS:
                                st_filter.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_digital.INSTRUCTIONS:st_digital.execute(self.engine,n.op,scope)
                            elif n.op.name in st_accumulate.INSTRUCTIONS:
                                st_accumulate.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_discrete.INSTRUCTIONS:
                                st_discrete.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_select.INSTRUCTIONS:
                                st_select.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_derivative.INSTRUCTIONS:
                                st_derivative.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_curves.INSTRUCTIONS:
                                st_curves.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_pi.INSTRUCTIONS:
                                st_pi.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_split_range.INSTRUCTIONS:
                                st_split_range.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_position_proportional.INSTRUCTIONS:
                                st_position_proportional.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_ramp_soak.INSTRUCTIONS:
                                st_ramp_soak.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_process_alarm.INSTRUCTIONS:
                                st_process_alarm.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_pide.INSTRUCTIONS:
                                st_pide.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_imc.INSTRUCTIONS:
                                st_imc.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_cc.INSTRUCTIONS:
                                st_cc.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_mmc.INSTRUCTIONS:
                                st_mmc.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name in st_bit_moves.INSTRUCTIONS:
                                st_bit_moves.execute(
                                    self.engine, n.op, scope,
                                    check_destination=check_destination,
                                )
                            elif n.op.name == 'MSG':
                                ladder_message.execute(self.engine,n.op,True,scope,one_shot=True)
                            elif (n.op.name == 'JSR' and active_loop_reads
                                  and n.op.name not in self.engine.project.aois):
                                # Check SBR/RET destinations before copying, then check
                                # for side effects from the called routine and its callees.
                                before = [read() for read in active_loop_reads]
                                self.engine.calls.call(n.op, scope, depth, check_transfer=protect_counter)
                                for previous, read in zip(before, active_loop_reads, strict=True):
                                    current = read()
                                    if current[0] != previous[0]:
                                        raise ModelError('JSR changed an active FOR counter')
                                    if current[1:] != previous[1:]:
                                        raise ModelError('JSR changed an active FOR limit or increment')
                            elif (check_destination is not None and n.op.name in STRING_CALL_DESTINATIONS
                                  and n.op.name not in self.engine.project.aois):
                                self.engine.extensions.execute(
                                    n.op, True, scope, check_destination=check_destination,
                                )
                            elif (check_destination is not None and n.op.name == 'GSV'
                                  and n.op.name not in self.engine.project.aois):
                                system_values.execute(self.engine, n.op, scope,
                                                      check_destination=check_destination)
                            elif (check_destination is not None and n.op.name in ('FLL', 'COP', 'CPS')
                                  and n.op.name not in self.engine.project.aois):
                                self.engine.extensions.block(n.op, scope, execute=True,
                                                             check_destination=check_destination)
                            elif check_destination is not None and n.op.name in self.engine.project.aois:
                                definition = self.engine.project.aois[n.op.name]
                                self.engine.addons.call(
                                    n.op, True, scope, depth + 1,
                                    check_bindings=partial(protect_aoi_inouts, definition),
                                    check_destination=check_destination,
                                )
                            else:self.engine._op(n.op,True,scope,depth)
                        except ReturnRoutine:
                            detail = {'TND': 'temporary end', 'EOT': 'transition complete'}.get(n.op.name, 'return')
                            self.trace(routine,n,context,detail=detail)
                            raise
                        except BreakLoop:
                            self.trace(routine,n,context,detail='break');raise
                        self.trace(routine,n,context,detail=n.op.name)
                    elif n.kind=='if':
                        chosen=n.otherwise;result=False
                        for expr,body in n.tests:
                            if self.boolean(expr,scope):chosen=body;result=True;break
                        self.trace(routine,n,context,result,detail='branch selected' if result else 'else / no branch');run(chosen)
                    elif n.kind=='case':
                        cases,profile,evaluate=self.case_contract(n,scope)
                        expression = self.expression(n.expr)
                        try:
                            if (expression.tree[0] == 'ref' and comparisons.available(self.engine.project)
                                    and self.memory.resolve(expression.tree[1], scope)[2] in ('REAL', 'LREAL')):
                                # A direct floating selector compares its stored value to finite labels.
                                value = self.memory.read(expression.tree[1], scope)
                            elif evaluate is None:
                                value = expression.evaluate(self.memory, scope)
                            else:
                                value = evaluate(expression, self.memory, scope, profile)
                        except UnknownValueError as error:
                            if expression.tree[0] != 'ref':
                                raise
                            _, _, dtype = self.memory.resolve(expression.tree[1], scope)
                            chosen = st_cases.omitted_integer_branch(cases, dtype, n.otherwise, error)
                            detail = 'unknown'
                        else:
                            chosen = n.otherwise
                            for ranges, body in cases:
                                if any(lo <= value <= hi for lo, hi in ranges):
                                    chosen = body
                                    break
                            detail = value
                        self.trace(routine, n, context, detail=detail)
                        run(chosen)
                    elif n.kind=='for':
                        start = self.integer(n.start, scope)
                        # Keep the selected counter cell for this loop invocation.
                        references, dynamic_bounds = self.loop_references(n, scope)
                        counter, _ = self.loop_operands(n, scope, references)
                        if check_destination is not None:
                            check_destination(counter.key, counter.parts)
                        self.memory.write(counter.ref, start, counter.scope)
                        with watch_loop(n, counter):
                            # Bounds and increment are re-evaluated at each loop test.
                            while True:
                                self.tick()
                                if dynamic_bounds:
                                    self.check_loop_counter(counter, self.loop_dependencies(references))
                                step, limit = loop_bounds(n)
                                if not step:raise ModelError('FOR step cannot be zero')
                                current = self.memory.read(counter.ref, counter.scope)
                                if (step>0 and current>limit) or (step<0 and current<limit):break
                                self.trace(routine,n,context,detail=current)
                                try:run(n.body)
                                except ExitLoop:break
                                updated = self.memory.read(counter.ref, counter.scope) + step
                                self.memory.write(counter.ref, updated, counter.scope)
                    elif n.kind in ('while','repeat'):
                        while True:
                            self.tick()
                            if n.kind=='while' and not self.boolean(n.expr,scope):break
                            self.trace(routine,n,context)
                            try:run(n.body)
                            except ExitLoop:break
                            if n.kind=='repeat' and self.boolean(n.expr,scope):break
                    elif n.kind=='exit':self.trace(routine,n,context,detail='exit loop');raise ExitLoop()
                except ModelError as e:raise ModelError(f'{routine.key}, ST line {n.line+1}: {e}') from e
        try:run(routine.statements)
        except ReturnRoutine:pass

    def clear_nonretentive(self, target, scope):
        if alarm_operands.is_operand(target):
            _, _, _, dtype = alarm_operands.destination(self.engine, target, scope)
            alarm_operands.write(self.engine, target, scope, False if dtype == 'BOOL' else 0)
            return
        dtype = self.memory.resolve(target, scope)[2]
        if self.engine.project.string_capacity(dtype) is not None:
            self.memory.write_string(target, '', scope)
        else:
            self.memory.write(target, False if dtype == 'BOOL' else 0, scope)

    def prescan(self,routine,scope,depth):
        for n in walk(routine.statements):
            self.tick()
            if n.kind=='assign' and n.reset:
                self.clear_nonretentive(n.target, scope)
            elif n.kind=='call' and n.op.name in st_timers.INSTRUCTIONS:st_timers.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_counter.INSTRUCTIONS:st_counter.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_oneshot.INSTRUCTIONS:st_oneshot.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name=='HMIBC' and n.op.name not in self.engine.project.aois:hmi_button.prescan(self.engine,n.op,scope)
            elif n.kind == 'call' and n.op.name in ALARM_MODELS and n.op.name not in self.engine.project.aois:
                ALARM_MODELS[n.op.name].prescan(self.engine, n.op, scope)
            elif n.kind == 'call' and n.op.name == 'ASO' and n.op.name not in self.engine.project.aois:
                alarm_set.prescan(self.engine, n.op, scope)
            elif n.kind=='call' and n.op.name in st_scale.INSTRUCTIONS:st_scale.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_signal.INSTRUCTIONS:st_signal.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_rate.INSTRUCTIONS:st_rate.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_moving.INSTRUCTIONS:st_moving.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_capture.INSTRUCTIONS:st_capture.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_filter.INSTRUCTIONS:st_filter.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_digital.INSTRUCTIONS:st_digital.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_accumulate.INSTRUCTIONS:st_accumulate.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_discrete.INSTRUCTIONS:st_discrete.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_select.INSTRUCTIONS:st_select.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_derivative.INSTRUCTIONS:st_derivative.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_curves.INSTRUCTIONS:st_curves.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_pi.INSTRUCTIONS:st_pi.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_split_range.INSTRUCTIONS:st_split_range.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_position_proportional.INSTRUCTIONS:st_position_proportional.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_ramp_soak.INSTRUCTIONS:st_ramp_soak.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_process_alarm.INSTRUCTIONS:st_process_alarm.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_pide.INSTRUCTIONS:st_pide.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_imc.INSTRUCTIONS:st_imc.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_cc.INSTRUCTIONS:st_cc.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_mmc.INSTRUCTIONS:st_mmc.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name in st_bit_moves.INSTRUCTIONS:st_bit_moves.prescan(self.engine,n.op,scope)
            elif n.kind=='call' and n.op.name=='MSG':
                ladder_message.prescan(self.engine,n.op,scope,kind='ST')
            elif n.kind=='call' and n.op.name in self.engine.project.aois:
                self.engine.addons.call(n.op,False,scope,depth+1,prescan=True)
