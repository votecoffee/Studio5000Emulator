"""Bounded expression parser. No Python eval, attribute lookup, or function dispatch."""
import math
from copy import copy
from functools import lru_cache
from .arithmetic import SYMBOLS, binary
from .bitwise import BITWISE_BINARY, BOOLEAN_BINARY
from .integer_math import CONTROLLERS, OMITTED_SOURCE_OPERATORS, integer_expression_sources, integer_power
import re
from .model import INT_BITS, ModelError, UnknownValueError, coerce, literal, split_indices
from .relations import EXPRESSION_RELATIONS
from .real_math import BINARY_FUNCTIONS, FUNCTIONS as REAL_FUNCTIONS, square_root
from .st_literals import DINT_RADIX_TOKEN, RADIX_TOKEN as ST_RADIX_TOKEN, scan as typed_integer
from . import time_values

FUNCTIONS = {
    **REAL_FUNCTIONS,
    **BINARY_FUNCTIONS,
    'ABS': abs,
    'SQRT': REAL_FUNCTIONS['SQR'],
    'TRN': math.trunc,
    'TRUNC': math.trunc,
}
BCD_FUNCTIONS = frozenset(('FRD','TOD'))
INDEX_FUNCTIONS = BCD_FUNCTIONS | {'ABS', 'SQR'}


class SubscriptOverflowError(ModelError):
    """A checked DINT intermediate cannot be represented in a subscript."""


def index_function(name,value):
    value=coerce(value,'DINT')
    if name == 'ABS':
        return abs(value)
    if name=='SQR':
        return coerce(coerce(square_root(coerce(value,'REAL')),'REAL'),'DINT')
    from .numeric_conversions import from_bcd,to_bcd
    if name=='FRD':return from_bcd(value,32)
    if name=='TOD':return to_bcd(value,'DINT')
    raise ModelError('Unsupported array index function')


PRECEDENCE = {'OR': 1, 'XOR': 2, 'AND': 3, '+': 4, '-': 4,
              '*': 5, '/': 5, 'MOD': 5, '**': 7}
BOOLEAN_COMPOSITION = BOOLEAN_BINARY.keys() | {'=', '<>'}


def has_real_literal(node):
    """Find an unsuffixed floating literal in a parsed expression."""
    return (node[0] == 'literal' and type(node[1]) is float
            or any(has_real_literal(child) for child in node[2:] if isinstance(child, tuple)))


@lru_cache(maxsize=512)
def parse_subscript(text):
    """Cache syntax only. Validation and evaluation still use live memory and scope."""
    return Expression(text, subscript=True, integer_literals=True)


def selector_references(memory, ref, scope, seen=()):
    """Yield the tag references used to select an address, with their scopes."""
    ref = ref.strip()
    identity = (ref.lower(), scope.lower())
    if identity in seen or len(seen) > 32:
        raise ModelError('Array reference cycle or nesting limit')
    seen = (*seen, identity)
    explicit = re.match(r'(?:Program:|\\)(\w+)\.(.+)', ref, re.I)
    owner, local = explicit.groups() if explicit else (scope, ref)
    direct = ref.startswith('\\')
    selector_scope = scope if direct else owner
    match = re.match(r'[A-Za-z_][\w:]*', local)
    if not match:
        raise ModelError('Invalid array start reference')

    depth = 0
    for position, char in enumerate(local):
        if char == '[':
            if depth == 0:
                start = position + 1
            depth += 1
        elif char == ']':
            depth -= 1
            if depth == 0:
                for subscript in split_indices(local[start:position]):
                    for selector in parse_subscript(subscript).refs:
                        yield selector, selector_scope
                        yield from selector_references(memory, selector, selector_scope, seen)
    if depth:
        raise ModelError('Unclosed array start subscript')

    name = match[0].lower()
    if owner in memory.frames:
        binding = memory.frames[owner].get(name)
        if binding:
            yield from selector_references(memory, *binding, seen)
    else:
        tag = memory.project.tags.get(f'Program:{owner}.{name}'.lower())
        if tag is None and not direct:
            tag = memory.project.tags.get(name)
        if tag is not None and tag.alias:
            yield from selector_references(memory, tag.alias, tag.alias_scope, seen)


class Expression:
    def __init__(self, text, condition=False, structured=False, subscript=False, bcd=False, floating_literals=False, integer_literals=False, radix_literals=False, temporal_literals=False, extra_reference=None, extra_functions=None):
        if len(text) > 4096: raise ModelError('Expression exceeds 4096 characters')
        if temporal_literals and subscript:
            raise ModelError('Time/date literals are unsupported in array subscripts')
        self.precedence = dict(PRECEDENCE)
        self.minimum = -3 if condition else 0
        self.structured=structured
        self.bcd=bcd
        self.floating_literals=floating_literals
        self.function_map=dict(FUNCTIONS)
        if extra_functions is not None:self.function_map.update(extra_functions)
        if subscript or bcd:self.function_map.update(FRD=None,TOD=None)
        if condition:self.precedence.update({'<':0,'<=':0,'>':0,'>=':0,'=':0,'<>':0,'&&':-1,'^^':-2,'||':-3})
        if structured:
            self.minimum=0
            self.precedence={'OR':1,'XOR':2,'AND':3,'=':4,'<>':4,'<':5,'<=':5,'>':5,'>=':5,'+':6,'-':6,'*':7,'/':7,'MOD':7,'**':10}
            self.function_map.update(
                ASIN=REAL_FUNCTIONS['ASN'], ACOS=REAL_FUNCTIONS['ACS'], ATAN=REAL_FUNCTIONS['ATN'],
            )
        self.tokens = []
        self.refs = []
        self.functions = set()
        self.operators = set()
        self.typed_types = set()
        self.radix_types = set()
        self.signed_radix_nodes = set()
        self.literal_types = set()
        self.temporal_types = set()
        pos = 0
        while pos < len(text):
            if text[pos].isspace(): pos += 1; continue
            if temporal_literals:
                try:temporal=time_values.scan(text,pos)
                except ValueError as error:raise ModelError('Invalid time/date expression literal: '+str(error)) from error
                if temporal is not None:
                    pos,value=temporal;self.tokens.append(('temporal',value));continue
            if structured and text[pos]=="'":
                start=pos;pos+=1
                while pos<len(text) and text[pos]!="'":
                    pos+=2 if text[pos]=='$' else 1
                if pos>=len(text):raise ModelError('Unclosed ST string literal')
                pos+=1
                from .model import ascii_bytes
                self.tokens.append(('string',bytes(x&255 for x in ascii_bytes(text[start:pos].replace('$I','$L').replace('$i','$L'))).decode('latin-1')))
                continue
            if extra_reference and (ref := extra_reference(text, pos)):
                self.tokens.append(('name', ref[0]))
                pos = ref.end()
                continue
            if structured and text[pos]=='&':self.tokens.append(('AND','AND'));pos+=1;continue
            if (structured or subscript or radix_literals and integer_literals) and text[pos].isdigit():
                if structured:
                    radix = ST_RADIX_TOKEN.match(text, pos)
                elif subscript:
                    radix = DINT_RADIX_TOKEN.match(text, pos)
                else:
                    radix = re.match(r'(?:2|8|16)#[0-9A-Fa-f_ ]+(?:[Uu][Ll]?|[Ll])(?![\w.])', text[pos:])
                if radix:
                    from .numeric_storage import typed_literal
                    dtype, value = typed_literal(radix[0])
                    if dtype=='DINT':
                        self.tokens.append(('number',str(value)))
                    else:
                        self.tokens.append(('typed',(value,dtype)));self.radix_types.add(dtype)
                    pos += len(radix[0]);continue
            typed=typed_integer(text,pos) if structured or integer_literals else None
            if typed is not None:
                pos,value=typed;self.tokens.append(('typed',value));continue
            number = re.match(r'(?:2|8|16)#[0-9a-fA-F_]+|(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', text[pos:])
            if number:
                value = number[0]
                pos += len(value)
                if radix_literals and integer_literals and '#' in value:
                    from .numeric_storage import typed_literal
                    _, word = typed_literal(value)
                    if word < 0:
                        # Keep a plain literal AST: a signed DINT word does not
                        # select wide typed-literal function/promotion rules.
                        self.tokens.append(('signed_radix', word))
                        self.radix_types.add('DINT')
                        continue
                if (floating_literals and '#' not in value and any(c in value for c in '.eE')
                        and pos < len(text) and text[pos] in 'lL'
                        and (pos+1 == len(text) or not (text[pos+1].isalnum() or text[pos+1]=='_'))):
                    self.tokens.append(('lreal', float(value)));pos+=1
                else:self.tokens.append(('number', value))
                continue
            if text[pos:pos+2] == '**': self.tokens.append(('**', '**')); pos += 2; continue
            if condition:
                pair=text[pos:pos+2]
                if pair in ('<=','>=','<>','&&','^^','||'):
                    self.tokens.append((pair,pair));pos+=2;continue
                if text[pos] in '<>=!':self.tokens.append((text[pos],text[pos]));pos+=1;continue
            if text[pos] in '+-*/(),':
                self.tokens.append((text[pos], text[pos])); pos += 1; continue
            name = re.match(r'\\[A-Za-z_]\w*(?=\.[A-Za-z_])|[A-Za-z_][\w:]*', text[pos:])
            if not name: raise ModelError(f'Unsupported expression syntax near {text[pos:pos+30]!r}')
            start = pos; pos += len(name[0])
            word = name[0].upper()
            if word in {'AND','OR','XOR','MOD','NOT'}:
                self.tokens.append((word, word)); continue
            while pos < len(text):
                if text[pos] == '.':
                    if (structured or condition) and text[pos:pos+2]=='.[':
                        pos+=1;continue
                    member = re.match(r'\.[\w]+', text[pos:])
                    if not member: raise ModelError('Invalid expression member')
                    pos += len(member[0])
                elif text[pos] == '[':
                    depth = 1; pos += 1
                    while pos < len(text) and depth:
                        if text[pos] == '[': depth += 1
                        if text[pos] == ']': depth -= 1
                        pos += 1
                    if depth: raise ModelError('Unclosed expression array subscript')
                else: break
            self.tokens.append(('name', text[start:pos]))
        if len(self.tokens) > 512: raise ModelError('Expression exceeds 512 tokens')
        self.tokens.append(('end',''))
        self.pos = 0
        self.tree = self._parse(self.minimum, 0)
        if self.tokens[self.pos][0] != 'end': raise ModelError('Unexpected expression token')

    def _parse(self, minimum, depth):
        if depth > 64: raise ModelError('Expression nesting limit exceeded')
        kind, value = self.tokens[self.pos]; self.pos += 1
        if kind == 'number': node = ('literal', literal(value))
        elif kind == 'signed_radix':
            node = ('literal', value)
            self.signed_radix_nodes.add(id(node))
        elif kind == 'lreal':
            node = ('lreal_literal',value);self.literal_types.add('LREAL')
        elif kind=='typed':
            node=('typed_literal',*value);self.typed_types.add(value[1])
        elif kind=='temporal':
            node=('time_literal',*value);self.temporal_types.add(value[1])
        elif kind=='string':node=('string',value)
        elif kind in ('+','-','NOT','!'):
            self.operators.add(kind)
            node = ('unary', kind, self._parse((8 if kind=='NOT' else 9) if self.structured else 6, depth + 1))
        elif kind == '(':
            node = self._parse(self.minimum, depth + 1)
            if self.tokens[self.pos][0] != ')': raise ModelError('Unclosed expression parentheses')
            self.pos += 1
        elif kind == 'name':
            if self.structured and value.upper() in ('TRUE','FALSE'):node=('literal',value.upper()=='TRUE')
            elif self.tokens[self.pos][0] == '(':
                function = value.upper()
                if function not in self.function_map: raise ModelError(f'Unsupported expression function {value}')
                self.functions.add(function); self.pos += 1
                arguments = (self._parse(self.minimum, depth + 1),)
                if function in BINARY_FUNCTIONS:
                    if self.tokens[self.pos][0] != ',': raise ModelError(f'{function} requires two operands')
                    self.pos += 1
                    arguments += (self._parse(self.minimum, depth + 1),)
                if self.tokens[self.pos][0] != ')':
                    count = 'two operands' if function in BINARY_FUNCTIONS else 'one operand'
                    raise ModelError(f'{function} requires {count}')
                self.pos += 1; node = ('call', function, *arguments)
            else:
                self.refs.append(value); node = ('ref', value)
        else: raise ModelError('Expected expression operand')
        while self.tokens[self.pos][0] in self.precedence and self.precedence[self.tokens[self.pos][0]] >= minimum:
            op = self.tokens[self.pos][0]; self.pos += 1
            self.operators.add(op)
            right = self._parse(self.precedence[op] + 1, depth + 1)
            node = ('binary', op, node, right)
        return node

    def independent_relation(self, tree, declared, *, numeric_only=False):
        """Preserve the parser and metadata for a relation with no nested comparisons."""
        refs, operators, functions = [], set(), set()
        typed_types, literal_types, signed_radix_nodes = set(), set(), set()
        numeric = False
        pending = [tree]
        while pending:
            node = pending.pop()
            kind, value = node[:2]
            if kind == 'time_literal':
                return None
            if kind == 'ref':
                if declared[value] in time_values.TYPES:
                    return None
                refs.append(value)
                numeric |= declared[value] in INT_BITS or declared[value] in ('REAL', 'LREAL')
            elif kind in ('unary', 'binary', 'call'):
                if node is not tree and kind == 'binary' and value in EXPRESSION_RELATIONS:
                    return None  # The outer relation compares BOOL results.
                (functions if kind == 'call' else operators).add(value)
                pending.extend(reversed(node[2:]))
            elif kind == 'typed_literal':
                typed_types.add(node[2])
                numeric = True
            elif kind == 'lreal_literal':
                literal_types.add('LREAL')
                numeric = True
            elif kind == 'literal':
                if id(node) in self.signed_radix_nodes:
                    signed_radix_nodes.add(id(node))
                numeric |= type(value) is not bool
        if numeric_only and not numeric:
            return None
        relation = copy(self)
        relation.tree = tree
        relation.refs, relation.operators, relation.functions = refs, operators, functions
        relation.typed_types, relation.literal_types = typed_types, literal_types
        relation.radix_types = self.radix_types & typed_types
        relation.signed_radix_nodes = signed_radix_nodes
        if signed_radix_nodes:
            relation.radix_types.add('DINT')
        relation.temporal_types = set()
        return relation

    def independent_boolean_relations(self, memory, scope, *, predicates=(), floating_functions=None):
        """Extract the comparisons and predicates of a compound BOOL expression."""
        from .comparisons import available

        kind, operation = self.tree[:2]
        if self.temporal_types or not available(memory.project):
            return None
        negations = ('NOT',) if self.structured else ('NOT', '!')
        if not (kind == 'binary' and operation in BOOLEAN_COMPOSITION
                or kind == 'unary' and operation in negations):
            return None

        previous = memory.structural
        memory.structural = True
        try:
            declared = {ref: memory.resolve(ref, scope)[2] for ref in self.refs}
            if time_values.TYPES.intersection(declared.values()):
                return None
            if floating_functions is not None and not (
                    {'REAL', 'LREAL'}.intersection(declared.values()) or self.literal_types
                    or self.functions & floating_functions or has_real_literal(self.tree)):
                return None
            relations = {}

            def collect(node):
                kind, value = node[:2]
                if kind == 'ref':
                    return declared[value] == 'BOOL'
                if kind == 'literal':
                    return type(value) is bool
                if kind == 'unary' and value in negations:
                    return collect(node[2])
                if (kind == 'binary' and value in EXPRESSION_RELATIONS and node is not self.tree
                        or kind == 'call' and value in predicates):
                    relation = self.independent_relation(node, declared)
                    if relation is not None:
                        relations[id(node)] = relation
                        return True
                return (kind == 'binary' and value in BOOLEAN_COMPOSITION
                        and collect(node[2]) and collect(node[3]))

            if not collect(self.tree) or len(relations) < 2:
                return None
            for ref, dtype in declared.items():
                if dtype == 'BOOL' and isinstance(memory.read(ref, scope, mutable=False), list):
                    raise ModelError('Boolean expressions require scalar operands')
            return relations
        finally:
            memory.structural = previous

    def evaluate_boolean_relations(self, memory, scope, relations, evaluate):
        def visit(node):
            relation = relations.get(id(node))
            if relation is not None:
                return evaluate(relation)
            kind, value = node[:2]
            if kind == 'literal':
                return value
            if kind == 'ref':
                return coerce(memory.read(value, scope), 'BOOL')
            if kind == 'unary':
                return not visit(node[2])
            compare = EXPRESSION_RELATIONS[value] if value in EXPRESSION_RELATIONS else BOOLEAN_BINARY[value]
            return compare(visit(node[2]), visit(node[3]))

        return visit(self.tree)

    def validate_radix(self, memory, real):
        if 'DINT' not in self.radix_types:return
        if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
            raise ModelError('Signed DINT radix expressions require the v35 ControlLogix 5580 profile')
        if real:raise ModelError('Signed DINT radix expressions require integer arithmetic')

    def validate_function_profile(self, memory):
        if self.functions & BINARY_FUNCTIONS.keys() and (
            memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS
        ):
            raise ModelError('ATAN2 requires the v35 ControlLogix 5580 profile')

    def validate(self, memory, scope='', destination_type=None, index=False, *, samples=None,
                 defer_numeric_omissions=False):
        self.validate_function_profile(memory)
        if self.temporal_types:raise ModelError('Time/date literals require qualified ladder CMP/FSC')
        if self.typed_types:raise ModelError('Typed integer literals require a qualified integer expression profile')
        if self.literal_types:raise ModelError('LREAL literals require the qualified ladder floating expression profile')
        real = destination_type == 'REAL'
        for ref in self.refs:
            if samples is not None and ref in samples:
                continue
            try:
                value = memory.read(ref, scope)
            except UnknownValueError as error:
                if not defer_numeric_omissions:
                    raise
                value = error
            dtype = memory.resolve(ref, scope)[2]
            if dtype not in ('SINT','INT','DINT','REAL') or isinstance(value, (list,dict,bool)):
                raise ModelError(f'Expression requires numeric scalar: {ref}')
            if samples is not None:
                samples[ref] = value
            real |= dtype == 'REAL'
        def has_float(node):
            return node[0] == 'literal' and isinstance(node[1],float) or any(has_float(x) for x in node[1:] if isinstance(x,tuple))
        real |= has_float(self.tree)
        integer_root = memory.project.version == '35' and memory.project.processor.upper() in CONTROLLERS
        real |= bool(self.functions - {'ABS','TRN','TRUNC'} - ({'SQR'} if integer_root else set())
                     - (INDEX_FUNCTIONS if index else BCD_FUNCTIONS if self.bcd else set()))
        self.validate_radix(memory, real)
        if index:
            if real or self.operators - {'+','-','*','/','MOD','AND','OR','XOR','NOT'} or self.functions-INDEX_FUNCTIONS:
                raise ModelError('Array index expressions require narrow integers and supported arithmetic/bitwise operators')
            if self.operators & {'/','MOD','AND','OR','XOR','NOT'} or self.functions:
                if memory.project.version!='35' or memory.project.processor.upper() not in CONTROLLERS:
                    raise ModelError('Extended array index expressions require the v35 ControlLogix 5580 profile')
        elif self.functions & BCD_FUNCTIONS:
            if not self.bcd:raise ModelError('BCD expression functions require an array subscript or qualified ladder expression')
            if memory.project.version!='35' or memory.project.processor.upper() not in CONTROLLERS:
                raise ModelError('BCD arithmetic expressions require the v35 ControlLogix 5580 profile')
            if real or destination_type not in ('SINT','INT','DINT'):
                raise ModelError('BCD arithmetic expressions require narrow integer operands, intermediates and destination')
        if not real and '**' in self.operators:
            if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
                raise ModelError('Integer expression power requires the v35 ControlLogix 5580 profile')
        if real and self.operators & {'AND','OR','XOR','NOT'}:
            raise ModelError('Bitwise CPT operators require integer expressions')
        return real

    def evaluate(self, memory, scope='', destination_type=None, index=False, *, partial_integer_arithmetic=False):
        # Read operands in validation order before testing arithmetic.
        samples = {} if self.refs and (index or partial_integer_arithmetic) else None
        real = self.validate(memory, scope, destination_type, index, samples=samples,
                             defer_numeric_omissions=partial_integer_arithmetic)
        if real and partial_integer_arithmetic and samples:
            for sample in samples.values():
                if isinstance(sample, UnknownValueError):
                    raise sample
        def number(value):
            if index and not -(1 << 31) <= value < (1 << 31):
                raise SubscriptOverflowError(f'DINT overflow in subscript: {value}')
            return coerce(value, 'REAL' if real else 'DINT')
        def visit(node):
            kind, value = node[:2]
            if kind == 'literal': return number(value)
            if kind == 'ref':
                sample = memory.read(value, scope) if samples is None else samples[value]
                if isinstance(sample, UnknownValueError):
                    raise sample
                return number(sample)
            if kind == 'unary':
                if value=='-' and node[2][0]=='literal' and type(node[2][1]) is int:return number(-node[2][1])
                x=visit(node[2]);return number(x if value=='+' else -x if value=='-' else ~x)
            if kind == 'call':
                if index or value in BCD_FUNCTIONS or not real and value=='SQR':
                    return number(index_function(value, visit(node[2])))
                return number(self.function_map[value](*(visit(argument) for argument in node[2:])))
            if partial_integer_arithmetic and not real and value in OMITTED_SOURCE_OPERATORS:
                x, y = integer_expression_sources(memory, value, node[2:], scope, visit, 'DINT')
            else:
                x, y = visit(node[2]), visit(node[3])
            if value in ('/','MOD') and not y: raise ModelError('Expression divide by zero')
            if value=='**' and abs(y)>1024: raise ModelError('Expression exponent outside modeled range')
            if value in SYMBOLS: result = binary(value, x, y, integer=not real)
            elif value=='**':result=x**y if real else integer_power(x,y)
            elif value in BITWISE_BINARY: result=BITWISE_BINARY[value](x,y)
            else: raise ModelError(f'Unsupported expression operator {value}')
            if isinstance(result,complex):raise ModelError('Complex expression result')
            return number(result)
        return visit(self.tree)
