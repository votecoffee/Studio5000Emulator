"""Typed ST expression subset with ST's own operator precedence."""
from .arithmetic import SYMBOLS, binary
from .bitwise import BITWISE_BINARY
from .expressions import Expression
from .integer_math import expression_bitwise_operand
from .relations import EXPRESSION_RELATIONS as RELATIONS
from .model import ModelError,coerce
from . import alarm_operands, comparisons, lreal_expressions, string_operations, time_values, wide_st


ALARM_LEAF = frozenset(('ref', 'literal', 'string'))
ALARM_BINARY = SYMBOLS.keys() | RELATIONS.keys() | BITWISE_BINARY.keys()
BOOLEAN_COMPOSITION = BITWISE_BINARY.keys() | {'=', '<>'}


class STExpression(Expression):
    def __init__(self,text, *, alarm_reader=None):
        try:super().__init__(text,condition=True,structured=True,temporal_literals=True,floating_literals=True,
                             extra_reference=alarm_operands.scan_operand if '@' in text else None)
        except (ValueError,IndexError) as e:raise ModelError('Malformed ST expression') from e
        self.alarm_refs = frozenset(ref for ref in self.refs if alarm_operands.is_operand(ref))
        self.alarm_reader = alarm_reader
        if self.alarm_refs:
            kind, operation, *operands = self.tree
            if kind == 'binary' and operation in ALARM_BINARY:
                simple = all(operand[0] in ALARM_LEAF for operand in operands)
            elif kind == 'unary' and operation == 'NOT':
                simple = operands[0][0] == 'ref'
            else:
                simple = kind == 'ref'
            if not simple:
                raise ModelError('Alarm operands require a direct read or a single Structured Text operator')

    def read_alarm(self, ref, scope, *, type_only=False):
        if self.alarm_reader is None:
            raise ModelError('Alarm expressions require the scheduled project evaluator')
        return self.alarm_reader(ref, scope, type_only=type_only)

    def lint_alarm_read(self, scope, destination_type):
        kind, ref = self.tree[:2]
        if kind != 'ref' or ref not in self.alarm_refs or self.read_alarm(ref, scope, type_only=True)[0] != 'LINT':
            return None
        if destination_type != 'LINT':
            raise ModelError('Alarm timestamp requires a direct assignment to LINT')
        return ref

    def boolean_comparisons(self, memory, scope, destination_type):
        """Keep the operand profile local to each comparison in a BOOL condition."""
        if destination_type not in (None, 'BOOL') or self.temporal_types:
            return None
        kind, operation = self.tree[:2]
        if not (kind == 'binary' and operation in BOOLEAN_COMPOSITION or kind == 'unary' and operation == 'NOT'):
            return None
        declared = {ref: memory.resolve(ref, scope)[2] for ref in self.refs}
        if time_values.TYPES.intersection(declared.values()) or not comparisons.available(memory.project):
            return None
        relations = {}

        def collect(node):
            kind, value = node[:2]
            if kind == 'ref':
                return declared[value] == 'BOOL'
            if kind == 'literal':
                return type(value) is bool
            if kind == 'unary' and value == 'NOT':
                return collect(node[2])
            if kind != 'binary':
                return False
            if value in RELATIONS and node is not self.tree:
                relation = self.independent_relation(node, declared)
                if relation is not None:
                    relations[id(node)] = relation
                    return True
            return value in BOOLEAN_COMPOSITION and collect(node[2]) and collect(node[3])

        if not collect(self.tree) or len(relations) < 2:
            return None
        previous = memory.structural
        memory.structural = True
        try:
            for ref, dtype in declared.items():
                if dtype == 'BOOL' and isinstance(memory.read(ref, scope, mutable=False), list):
                    raise ModelError('ST expressions require scalar operands')
            for relation in relations.values():
                relation.analyze(memory, scope, 'BOOL')
        finally:
            memory.structural = previous
        return relations

    def evaluate_boolean_comparisons(self, memory, scope, relations):
        def visit(node):
            relation = relations.get(id(node))
            if relation is not None:
                return relation.evaluate(memory, scope, 'BOOL')
            kind, value = node[:2]
            if kind == 'literal':
                return value
            if kind == 'ref':
                return coerce(memory.read(value, scope), 'BOOL')
            if kind == 'unary':
                return not visit(node[2])
            compare = RELATIONS[value] if value in RELATIONS else BITWISE_BINARY[value]
            return compare(visit(node[2]), visit(node[3]))

        return visit(self.tree)

    def analyze(self,memory,scope='',destination_type=None,*,assignment=False):
        if self.alarm_refs:
            if self.lint_alarm_read(scope, destination_type) is not None:
                return 'number', False, {self.tree[1]: 'number'}
            if destination_type in time_values.TYPES:
                raise ModelError('Alarm expressions require BOOL or numeric storage')
            return self.analyze_standard(memory, scope)
        if self.boolean_comparisons(memory, scope, destination_type) is not None:
            return 'bool', False, {}
        temporal = time_values.expression_profile(self, memory, scope, destination_type, consumer='ST')
        if temporal is not None:
            return ('bool' if temporal['condition'] else 'temporal'), False, {}
        floating = lreal_expressions.analyze(self, memory, scope, destination_type, consumer='ST', precision=None)
        if floating is not None:
            return floating['result_type'], True, floating['types']
        wide=wide_st.analyze(self,memory,scope,destination_type,assignment=assignment)
        if wide is not None:return wide[1],False,wide[2]
        return self.analyze_standard(memory, scope)

    def analyze_standard(self, memory, scope):
        self.validate_function_profile(memory)
        real=False;types={}
        for ref in self.refs:
            alarm = ref in self.alarm_refs
            dtype = self.read_alarm(ref, scope, type_only=True)[0] if alarm else memory.resolve(ref,scope)[2]
            if dtype=='BOOL':types[ref]='bool'
            elif dtype in ('SINT','INT','DINT','REAL'):
                types[ref]='number';real|=dtype=='REAL'
            elif memory.project.string_capacity(dtype) is not None:types[ref]='string'
            else:raise ModelError('Unsupported ST expression type '+dtype)
            if not alarm and isinstance(memory.read(ref,scope,mutable=False),list):
                raise ModelError('ST expressions require scalar operands')
        bitwise=False
        def infer(node):
            nonlocal real,bitwise
            kind,value=node[:2]
            if kind=='literal':
                real|=isinstance(value,float);return 'bool' if isinstance(value,bool) else 'number'
            if kind=='string':return 'string'
            if kind=='ref':return types[value]
            if kind=='call':
                if any(infer(argument) != 'number' for argument in node[2:]):
                    raise ModelError('ST math function requires numeric operands')
                real|=value not in ('ABS','TRN','TRUNC');return 'number'
            if kind=='unary':
                t=infer(node[2])
                if value=='NOT' and t=='bool':return 'bool'
                if t!='number' or value=='!':raise ModelError('Invalid ST unary operand')
                bitwise|=value=='NOT';return 'number'
            left,right=infer(node[2]),infer(node[3])
            if value in RELATIONS:
                if left!=right or left=='bool' and value not in ('=','<>'):raise ModelError('ST comparison operand types must match')
                return 'bool'
            if value in BITWISE_BINARY and left==right=='bool':return 'bool'
            if left!='number' or right!='number':raise ModelError('ST arithmetic requires numeric operands')
            if self.alarm_refs and value in BITWISE_BINARY:
                raise ModelError('Alarm expressions support AND, OR and XOR on BOOL operands')
            bitwise|=value in BITWISE_BINARY;return 'number'
        result=infer(self.tree)
        if bitwise and real:
            raise ModelError('Numeric ST bitwise expressions require integer operands')
        return result,real,types

    def evaluate(self,memory,scope='',destination_type=None,*,assignment=False):
        if self.alarm_refs and (ref := self.lint_alarm_read(scope, destination_type)) is not None:
            return self.read_alarm(ref, scope)[1]
        if not self.alarm_refs:
            relations = self.boolean_comparisons(memory, scope, destination_type)
            if relations is not None:
                return self.evaluate_boolean_comparisons(memory, scope, relations)
            temporal = time_values.expression_profile(self, memory, scope, destination_type, consumer='ST')
            if temporal is not None:
                return time_values.evaluate_expression(self, memory, scope, temporal)
            floating = lreal_expressions.analyze(self, memory, scope, destination_type, consumer='ST', precision=None)
            if floating is not None:
                return lreal_expressions.evaluate(self, memory, scope, floating,
                                                   allow_nonfinite_relations=True, partial_string_relations=True)
            wide=wide_st.analyze(self,memory,scope,destination_type,assignment=assignment)
            if wide is not None:
                return wide_st.evaluate(self, memory, scope, wide, partial_string_relations=True,
                                        zero_extend_bitwise=True)
        _,real,types=self.analyze_standard(memory,scope)
        compare_nonfinite = real and comparisons.available(memory.project)
        def number(x):return coerce(x,'REAL' if real else 'DINT')
        def visit(node, *, relation_operand=False):
            kind,value=node[:2]
            if kind=='literal':return value if isinstance(value,bool) else number(value)
            if kind=='string':return value
            if kind=='ref':
                if types[value]=='string':
                    if value in self.alarm_refs:
                        return self.read_alarm(value, scope)[1]
                    return memory.string(value,scope)
                x = self.read_alarm(value, scope)[1] if value in self.alarm_refs else memory.read(value,scope)
                if relation_operand and types[value]=='number' and comparisons.nonfinite_float(x):
                    return x
                return bool(x) if types[value]=='bool' else number(x)
            if kind == 'call':
                return number(self.function_map[value](*(visit(argument) for argument in node[2:])))
            if kind=='unary':
                if value=='-' and node[2][0]=='literal' and type(node[2][1]) is int:return number(-node[2][1])
                x=visit(node[2])
                if value=='NOT':
                    if isinstance(x,bool):return not x
                    return number(~expression_bitwise_operand(memory, scope, node[2], x, 'DINT'))
                return number(x if value=='+' else -x)
            if value in RELATIONS:
                relation = RELATIONS[value]
                if self.alarm_refs and any(child[0] == 'ref' and child[1] in self.alarm_refs
                                           and types[child[1]] == 'string' for child in node[2:]):
                    # Keep the normal comparison path for a tag with omitted bytes.
                    node = (*node[:2], *(('string', visit(child)) if child[0] == 'ref'
                            and child[1] in self.alarm_refs else child for child in node[2:]))
                result = string_operations.compare_condition_relation(memory, scope, types, node, relation)
                if result is not None:
                    return result
                return relation(visit(node[2], relation_operand=compare_nonfinite),
                                visit(node[3], relation_operand=compare_nonfinite))
            x,y=visit(node[2]),visit(node[3])
            if value in ('/','MOD') and not y:raise ModelError('ST divide by zero')
            if value=='**' and (abs(y)>1024 or not real and (not isinstance(y,int) or not 0<=y<=31)):
                raise ModelError('ST exponent outside modeled range')
            if value in SYMBOLS:z = binary(value, x, y, integer=not real)
            elif value=='**':z=x**y
            elif value in BITWISE_BINARY:
                if not isinstance(x, bool):
                    x = expression_bitwise_operand(memory, scope, node[2], x, 'DINT')
                    y = expression_bitwise_operand(memory, scope, node[3], y, 'DINT')
                z = BITWISE_BINARY[value](x, y)
            else:raise ModelError('Unsupported ST operator '+value)
            if isinstance(z,complex):raise ModelError('Complex ST result')
            return z if isinstance(z,bool) else number(z)
        return visit(self.tree)
