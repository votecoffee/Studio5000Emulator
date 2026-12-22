"""Exact, homogeneous wide-integer ladder operations for the v35 5580 model.

Qualified narrow signed ADD and SUB wrap at the destination width. MUL, DIV
and MOD truncate DINT-range results in SINT and INT. ABS and NEG retain the
signed minimum on overflow. Qualified DIV and MOD by zero complete.
"""
import math

from .arithmetic import binary, quotient as quotient
from .bitwise import BITWISE_BINARY
from .model import INT_BITS, UNSIGNED_BITS, ModelError, UnknownValueError, coerce, literal
from .relations import INSTRUCTION_RELATIONS as COMPARISONS, within_limits

WIDE_TYPES = frozenset(('LINT', *UNSIGNED_BITS))
CONTROLLERS = frozenset(f'1756-L8{number}E' for number in range(1, 6))
CARRY_INSTRUCTIONS = frozenset(('ADD', 'SUB'))
NARROWING_BINARY_INSTRUCTIONS = frozenset(('MUL', 'DIV', 'MOD'))
WRAPPING_BINARY_INSTRUCTIONS = CARRY_INSTRUCTIONS | NARROWING_BINARY_INSTRUCTIONS
SIGNED_UNARY_INSTRUCTIONS = frozenset(('ABS', 'NEG'))
SIGNED_WRAP_TYPES = frozenset(('SINT', 'INT', 'DINT'))
NARROW_RESULT_TYPES = frozenset(('SINT', 'INT'))
OMITTED_SOURCE_INSTRUCTIONS = frozenset(('SUB', 'MUL', 'DIV', 'MOD'))
OMITTED_SOURCE_OPERATORS = {'-': 'SUB', '*': 'MUL', '/': 'DIV', 'MOD': 'MOD', '**': 'XPY',
                            'AND': 'AND', 'OR': 'OR', 'XOR': 'XOR'}
INSTRUCTIONS = frozenset((*COMPARISONS, 'LIM', 'MOV', 'CLR', 'ADD', 'SUB', 'MUL',
                          'DIV', 'MOD', 'NEG', 'ABS', 'AND', 'OR', 'XOR', 'NOT'))


def description(project):
    return dict(profile='v35-5580-homogeneous-integers', language='RLL',
                arithmetic_available=project.version == '35' and project.processor.upper() in CONTROLLERS,
                types=sorted(WIDE_TYPES), controllers=sorted(CONTROLLERS),
                instructions=sorted(INSTRUCTIONS), mixed_types=False,
                arithmetic_tags='Standalone v35 ADD/SUB/MUL/DIV/MOD/NEG/ABS also use the separate scalar_math widening tag profile',
                ordering_tags='Standalone v35 EQU/NEQ/LES/LEQ/GRT/GEQ/LIM use the separate numeric_comparisons range-preserving mixed tag/constant profile',
                storage_moves='Standalone v35 MOV/CLR use the separate numeric_storage type/conversion profile',
                bitwise_tags='Standalone v35 AND/OR/XOR/NOT tags use the scalar_math mixed-integer profile; wide immediate bitwise forms also use that profile',
                immediate_type='signed DINT, representable in operand type',
                division='Exact integer quotient truncated toward zero',
                overflow='Stop and roll back modeled scan; native status/fault flags not emulated')


def expression_description():
    return dict(types=['SINT','INT','DINT'],intermediate_type='DINT',consumers=['ST','CPT','CMP','FAL','FSC'],
                integer='Exact quotient truncated toward zero; remainder has the dividend sign',
                cpt_real='REAL operand/function or REAL destination promotes the whole expression',
                st_real='REAL operand/function promotes expression; a REAL destination alone does not',
                cmp_real='REAL operand/function promotes the comparison expression',
                failures='Whole advance rolls back on zero divisor, required unknown data or overflow',
                ladder_selection=dict(instructions=['CPT','CMP'],controllers=sorted(CONTROLLERS),firmware='35',
                    types=[*INT_BITS,'REAL'],bool_references='CMP Boolean composition only',
                    preflight='Declared scalar types, references, index grammar, destination permissions and existing expression/literal rules without saved values or dynamic indices',
                    selection='False/prescan skip live operands; CPT retains its destination and CMP propagates false to downstream coils',
                    writes='Complete CPT writes establish unknown destinations; unwritten elements/members retain unknown values',
                    failures='Required unknowns, bad indices, arithmetic and later faults roll back runtime values, scheduler state and AOI bindings',
                    excluded='String CMP, ST/FAL/FSC/index consumers, broader type/promotion/controller rules and native fault/lifecycle parity',
                    native_runtime_parity=False),
                array_indices=dict(firmware='35',controllers=sorted(CONTROLLERS),
                    expression_types=list(INT_BITS),simple_tag_types=list(INT_BITS),
                    operators=['+','-','*','/','MOD','**','AND','OR','XOR','NOT'],functions=['ABS','FRD','TOD','SQR','SQRT','TRN','TRUNC'],
                    function_profile='Checked DINT arguments/results; FRD uses eight weighted nibbles, TOD packs 0..99999999, SQR uses float32 input/result and nearest-even DINT conversion after absolute-value root',
                    wide_function_profile='Exact integer ABS/SQR/SQRT, identity TRN/TRUNC and homogeneous-width FRD/TOD',
                    arithmetic='Checked DINT or qualified wide integer intermediates; exact division toward zero; bitwise integer operations',
                    simple_tags='A single integer tag retains its full declared range without DINT or floating conversion',
                    selection='Structural preflight skips saved indices; reached indices consume all required values; bounds and faults roll back the advance',
                    excluded='Other subscript functions, REAL/LREAL/BOOL, untyped larger literals and native parity',
                    native_runtime_parity=False),
                bcd_cpt=dict(firmware='35',controllers=sorted(CONTROLLERS),functions=['FRD','TOD'],
                    types=['SINT','INT','DINT'],intermediate_type='DINT',
                    conversion='Promote signed narrow values before eight-nibble FRD; TOD packs 0..99999999 into a signed DINT pattern',
                    composition='Existing integer arithmetic, bitwise operations, ABS/TRN/TRUNC, nesting and supported references',
                    selection='Structural preflight; false/prescan skip live operands; reached arguments are required before full destination writes',
                    excluded='REAL/LREAL/wide/BOOL expressions, other consumers, larger/typed literals and native numerical/status/fault/lifecycle parity',
                    native_runtime_parity=False),
                bcd_cmp=dict(firmware='35',controllers=sorted(CONTROLLERS),functions=['FRD','TOD'],
                    types=['SINT','INT','DINT'],intermediate_type='DINT',boolean_composition=True,
                    conversion='Existing CPT eight-nibble FRD and bounded signed-DINT TOD patterns',
                    composition='Integer arithmetic/bitwise, six relations, Boolean tags and eager logical operands',
                    selection='Structural preflight; false/prescan skip live numeric operands; true calls consume required arguments and write downstream coils',
                    excluded='REAL/LREAL/wide/string arithmetic, BOOL numeric arguments, other consumers and native numerical/status/fault/lifecycle parity',
                    native_runtime_parity=False),
                bcd_files=dict(firmware='35',controllers=sorted(CONTROLLERS),instructions=['FAL','FSC'],
                    functions=['FRD','TOD'],types=['SINT','INT','DINT'],intermediate_type='DINT',
                    modes=['ALL','positive DINT immediate','INC'],
                    conversion='Existing CPT eight-nibble FRD and bounded signed-DINT TOD; FSC retains eager Boolean composition',
                    execution='Existing sequential FAL writes and FSC first-match inhibit/resume; numeric false continuation and observed INC edges unchanged',
                    selection='Structural expression preflight; reached iterations consume live operands; false/held/done/inhibited data-free paths retain lazy reads',
                    aoi='Existing exact InOut/local array bindings and canonical CONTROL progress',
                    excluded='Wide/REAL/string BCD mixtures, saved active INC state, other language profiles and native numerical/status/cursor/fault/lifecycle parity',
                    native_runtime_parity=False),
                integer_roots=dict(firmware='35',controllers=sorted(CONTROLLERS),consumers=['CPT','CMP','FAL','FSC'],
                    functions=['SQR'],types=['SINT','INT','DINT'],intermediate_type='DINT',
                    arithmetic='Integer expressions round each SQR node to nearest-even DINT after finite float32 input/result and absolute-value root',
                    promotion='SQR alone does not promote eligible narrow expressions; existing REAL operand/literal/function/destination selection remains',
                    composition='Existing checked arithmetic, powers, bitwise, FRD/TOD and eager Boolean conditions',
                    execution='Existing lazy references, file progress, AOI bindings and whole-advance rollback',
                    excluded='Wider types, SQRT alias/ST/FBD/new controller forms and native numerical/status/fault/lifecycle parity',
                    native_runtime_parity=False),
                native_status_parity=False,
                integer_power=dict(firmware='35',controllers=sorted(CONTROLLERS),consumers=['CPT','CMP','FAL','FSC'],
                    types=['SINT','INT','DINT'],intermediate_type='DINT',exponent_range=[0,31],
                    arithmetic='Exact checked DINT powers; zero exponent returns one including zero base; equal operators associate left to right',
                    composition='Existing integer arithmetic, bitwise operators and FRD/TOD; eager CMP/FSC Boolean operands',
                    execution='Existing lazy selection, file progress, AOI bindings and whole-advance rollback',
                    excluded='Negative/larger integer exponents, wide arithmetic, other controller profiles and native numerical/status/fault/lifecycle parity',
                    native_runtime_parity=False),
                remaining=['Complete numeric promotion/conversion matrix','Wider and negative-exponent integer powers',
                           'Remaining array subscript operand/controller and native status qualification','Native intermediate/status/fault/partial-effect parity'])


def integer_power(base, exponent):
    """Calculate an exact power with a DINT exponent bound. The caller checks the result range."""
    if not 0 <= exponent <= 31:
        raise ModelError('Integer expression power exponent must be in 0..31')
    return base ** exponent


def execute_zero_divisor(engine, op, scope, result):
    """Write the result of a qualified ladder DIV or MOD with a zero divisor."""
    project = engine.project
    routine = engine._executing_routine
    if (project.version != '35' or project.processor.upper() not in CONTROLLERS
            or routine is None or routine.kind != 'RLL' or engine.addons.prescanning):
        raise ModelError(f'{op.name} divide by zero')
    memory = engine.memory
    destination = op.args[-1]
    if type(result) is float and not math.isfinite(result):
        memory.write_floating_exception(destination, result, scope, math_result=True)
    else:
        if type(result) is int:
            dtype = memory.resolve(destination, scope)[2]
            result, _ = narrow_dint_result(dtype, result)
        memory.write(destination, result, scope, math_result=True)
    memory.record_overflow(True)
    return True


def signed_floating_exception(value, dtype):
    """Convert NaN or signed infinity to a signed integer destination."""
    if math.isnan(value):
        return 0
    low, high = integer_bounds(dtype)
    return low if value < 0 else high


def profile(engine, op, scope):
    """Return the one declared wide type, or None for the existing narrow path."""
    types = []
    immediates = []
    for argument in op.args:
        try:
            value = literal(argument)
        except ValueError:
            types.append(engine.memory.resolve(argument, scope)[2])
        else:
            types.append(None)
            immediates.append(value)
    if 'LREAL' in types:raise ModelError('LREAL requires a qualified v35 5580 storage/arithmetic/comparison profile; this instruction remains unsupported')
    wide = set(types) & WIDE_TYPES
    if not wide:
        return None
    if len(wide) != 1 or set(types) - {None, *wide}:
        raise ModelError('Wide integer operations require matching declared operand types')
    dtype = next(iter(wide))
    if op.name not in INSTRUCTIONS:
        raise ModelError('Unsupported wide integer instruction ' + op.name)
    # Preserve previously supported same-type storage moves on older targets.
    legacy = op.name == 'CLR' or op.name == 'MOV' and not immediates
    if not legacy and (engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS):
        raise ModelError('Wide integer execution requires the v35 ControlLogix 5580 profile')
    for value in immediates:
        if type(value) is not int or not -(1 << 31) <= value < 1 << 31:
            raise ModelError('Wide integer immediates require a signed DINT literal')
        coerce(value, dtype)
    return dtype


def typed_integer(ref, *, radix=False):
    """Decimal L/U/UL source, or opt-in typed radix for pattern consumers."""
    from .numeric_storage import typed_literal
    allowed='#' not in ref or radix and ref.rstrip().upper().endswith(('L','U'))
    value=typed_literal(ref) if allowed else None
    return value if value is not None and value[0] in INT_BITS else None


def dint_radix(ref):
    """An unsigned-authored, unsuffixed word interpreted in signed DINT storage."""
    text=ref.strip()
    if text.partition('#')[0] not in ('2','8','16') or text.upper().endswith(('L','U')):
        return None
    from .numeric_storage import typed_literal
    typed=typed_literal(text)
    return typed[1] if typed is not None and typed[0]=='DINT' else None


def integer_operand(memory, ref, scope, *, radix=False, signed_dint=False):
    word=dint_radix(ref) if signed_dint else None
    if word is not None:return None,word
    typed=typed_integer(ref,radix=radix)
    if typed is not None:return typed[0],None
    try:value=literal(ref)
    except ValueError:
        key,parts,dtype=memory.resolve(ref,scope)
        if dtype not in INT_BITS or isinstance(memory.at(key,parts),(list,dict)):
            raise ModelError('Typed integer operands require scalar integer sources')
        return dtype,None
    if type(value) is not int:raise ModelError('Typed integer profile requires integer constants')
    return None,coerce(value,'DINT')


def integer_bounds(dtype):
    bits=INT_BITS[dtype]
    return (0,(1<<bits)-1) if dtype in UNSIGNED_BITS else (-(1<<(bits-1)),(1<<(bits-1))-1)


def typed_profile(engine, op, scope, *, arithmetic=False, radix=False, signed_dint=False):
    """Existing range-preserving integer rules with declared typed immediates."""
    allowed={'ADD','SUB','MUL','DIV','MOD','NEG','ABS'} if arithmetic else {*COMPARISONS,'LIM'}
    if op.name not in allowed:return None
    sources=op.args[:-1] if arithmetic else op.args
    if not (any(typed_integer(ref,radix=radix) is not None for ref in sources)
            or signed_dint and any((word:=dint_radix(ref)) is not None and word<0 for ref in sources)):
        return None
    if engine.project.version!='35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('Typed integer operands require the v35 ControlLogix 5580 profile')
    memory=engine.memory;types=[];constants=[]
    for ref in sources:
        dtype,value=integer_operand(memory,ref,scope,radix=radix,signed_dint=signed_dint)
        if dtype is not None:types.append(dtype)
        else:constants.append(value)
    if arithmetic:
        key,parts,common=memory.check_writable(op.args[-1],scope)
        if common not in INT_BITS or isinstance(memory.at(key,parts),(list,dict)):
            raise ModelError('Typed integer arithmetic requires one integer destination')
    else:
        rank=('SINT','USINT','INT','UINT','DINT','UDINT','LINT','ULINT')
        common=max(types,key=rank.index) if types else 'DINT'
    low,high=integer_bounds(common)
    if any(integer_bounds(dtype)[0]<low or integer_bounds(dtype)[1]>high for dtype in types):
        raise ModelError('Typed integer result/comparison type must cover every complete source type range')
    for value in constants:
        if not low<=value<=high:raise ModelError('DINT constant must fit the selected integer type')
    return common


def radix_profile(engine, op, scope, *, arithmetic=False):
    """Select typed radix or a full unsuffixed DINT word with its sign bit set."""
    sources=op.args[:-1] if arithmetic else op.args
    if not (any('#' in ref and typed_integer(ref,radix=True) is not None for ref in sources)
            or any((word:=dint_radix(ref)) is not None and word<0 for ref in sources)):
        return None
    return typed_profile(engine,op,scope,arithmetic=arithmetic,radix=True,signed_dint=True)


def read_source(memory, ref, scope, *, radix=False, signed_dint=False):
    word=dint_radix(ref) if signed_dint else None
    if word is not None:return word
    typed=typed_integer(ref,radix=radix)
    return typed[1] if typed is not None else memory.read(ref,scope)


def integer_binary_sources(memory, name, refs, scope, *, radix=False):
    """Read operands for integer math that can sometimes resolve an omission."""
    return _integer_operands(memory, name, refs, scope,
                             lambda index: read_source(memory, refs[index], scope, radix=radix, signed_dint=radix))


def integer_expression_sources(memory, symbol, nodes, scope, visit, dtype):
    refs = [node[1] if node[0] == 'ref' else None for node in nodes]
    return _integer_operands(memory, OMITTED_SOURCE_OPERATORS[symbol], refs, scope,
                             lambda index: visit(nodes[index]), dtype=dtype)


def _fixed_integer_operand(name, value, dtype):
    if type(value) is not int:
        return False
    if name in ('MUL', 'AND'):
        return value == 0
    return name == 'OR' and value == bit_value(-1, dtype)


def _integer_operands(memory, name, refs, scope, read, *, dtype=None):
    left, right = refs
    try:
        first = read(0)
    except UnknownValueError as omitted:
        if left is None:
            raise
        address = memory.resolve(left, scope)
        if address[2] not in INT_BITS:
            raise
        try:
            second = read(1)
        except UnknownValueError:
            if right is None:
                raise
            # A failed subscript cannot establish that both operands share a cell.
            other = memory.resolve(right, scope)
            if name in ('SUB', 'XOR') and address == other:
                return 0, 0
            raise omitted from None
        if _fixed_integer_operand(name, second, dtype):
            return 0, second
        # Expressions still validate their exponent bounds, even for a unit base.
        if type(second) is int and (name == 'XPY' and second == 0 or name == 'MOD' and abs(second) == 1):
            return 0, second
        if name == 'DIV' and type(second) is int:
            low, high = integer_bounds(address[2])
            # Division truncates toward zero. The signed minimum counts too.
            if abs(second) > max(abs(low), abs(high)):
                return 0, second
        raise
    try:
        return first, read(1)
    except UnknownValueError:
        if (right is not None and _fixed_integer_operand(name, first, dtype)
                and memory.resolve(right, scope)[2] in INT_BITS):
            return first, 0
        raise


def pattern_width(memory, ref, scope, *, radix=False):
    """Declared integer width; typed radix requires an explicit consumer opt-in."""
    typed=typed_integer(ref,radix=radix)
    if typed is not None:return INT_BITS[typed[0]]
    try:literal(ref)
    except ValueError:
        dtype,_=integer_operand(memory,ref,scope)
        return INT_BITS[dtype]
    from .bit_transfer import operand
    return operand(memory,ref,scope)


def bitwise_immediate_widths(widths, types, immediates):
    """Preserve previously accepted homogeneous LINT immediate promotion."""
    if set(types) == {'LINT', None} and all(-(1 << 31) <= value < 1 << 31 for value in immediates):
        return [INT_BITS['LINT'] if dtype is None else width for dtype, width in zip(types, widths, strict=True)]
    return widths


def pattern(memory, ref, scope, width, *, radix=False):
    typed=typed_integer(ref,radix=radix)
    if typed is not None:return typed[1]&((1<<width)-1)
    from .bit_transfer import unsigned
    return unsigned(memory,ref,scope,width)


def bit_pattern(value, dtype):
    """Return the bits of an integer at its declared width."""
    return value & ((1 << INT_BITS[dtype]) - 1)


def expression_bitwise_operand(memory, scope, node, value, dtype):
    """Zero-extend a direct integer tag, keeping computed operands at expression width."""
    if node[0] == 'ref':
        source_type = memory.resolve(node[1], scope)[2]
        if INT_BITS[source_type] < INT_BITS[dtype]:
            return bit_pattern(value, source_type)
    return value


def bit_value(value, dtype):
    """Interpret exactly the declared number of bits, including unsigned NOT."""
    bits = INT_BITS[dtype]
    value = bit_pattern(value, dtype)
    if dtype not in UNSIGNED_BITS and value >= 1 << (bits - 1):
        value -= 1 << bits
    return value


def step_dint_counter(accumulator, delta):
    """Apply one count to a DINT and report whether it wrapped."""
    next_value = accumulator + delta
    stored = bit_value(next_value, 'DINT')
    return stored, stored != next_value


def can_narrow_dint_result(dtype, result):
    """Check whether a DINT-range result can use SINT or INT bit truncation."""
    return dtype in NARROW_RESULT_TYPES and -(1 << 31) <= result < (1 << 31)


def narrow_dint_result(dtype, result):
    """Return the ladder result and whether narrowing lost significant bits."""
    if can_narrow_dint_result(dtype, result):
        stored = bit_value(result, dtype)
        return stored, stored != result
    return result, False


def record_carry(memory, name, values, dtype):
    """Record unsigned carry or borrow at the integer destination's width."""
    if memory.rung_carry is None or name not in CARRY_INSTRUCTIONS or dtype not in INT_BITS:
        return
    mask = (1 << INT_BITS[dtype]) - 1
    left, right = (value & mask for value in values)
    memory.rung_carry = left + right > mask if name == 'ADD' else left < right


def write_integer_result(memory, op, scope, dtype, values, result):
    """Apply ladder result wrapping where the instruction and destination allow it."""
    name = op.name
    if (memory.rung_carry is not None and dtype in SIGNED_WRAP_TYPES and (
            name in CARRY_INSTRUCTIONS
            or (name in SIGNED_UNARY_INSTRUCTIONS and values[0] == integer_bounds(dtype)[0])
            or (name in NARROWING_BINARY_INSTRUCTIONS and can_narrow_dint_result(dtype, result)))):
        stored = bit_value(result, dtype)
        memory.write(op.args[-1], stored, scope)
        memory.record_math_result(stored, overflow=stored != result)
    else:
        memory.write(op.args[-1], result, scope, math_result=True)
    record_carry(memory, name, values, dtype)


def execute(engine, op, scope, dtype, *, radix=False):
    """Execute a validated true-rung operation; return its rung-out condition."""
    memory = engine.memory
    name = op.name
    sources = op.args if name in COMPARISONS or name == 'LIM' else op.args[:-1]
    if name in OMITTED_SOURCE_INSTRUCTIONS:
        values = integer_binary_sources(memory, name, sources, scope, radix=radix)
    else:
        values = [read_source(memory, argument, scope, radix=radix, signed_dint=radix) for argument in sources]
    if name in COMPARISONS:
        return COMPARISONS[name](*values)
    if name == 'LIM':
        return within_limits(*values)
    a = values[0] if values else 0
    if name == 'CLR':
        result = 0
    elif name == 'MOV':
        result = a
    elif name == 'NEG':
        result = -a
    elif name == 'ABS':
        result = abs(a)
    elif name == 'NOT':
        result = bit_value(~a, dtype)
    else:
        b = values[1]
        if b == 0 and name in ('DIV', 'MOD'):
            return execute_zero_divisor(engine, op, scope, a if name == 'DIV' else 0)
        if name in BITWISE_BINARY:
            result = bit_value(BITWISE_BINARY[name](a, b), dtype)
        else:
            result = binary(name, a, b, integer=True)
    write_integer_result(memory, op, scope, dtype, values, result)
    return True
