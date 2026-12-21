"""Scalar MOV/CLR and explicit numeric conversions for the v35 5580 model."""
import math
import re
from . import string_operations, time_values
from .st_literals import scan as typed_integer
from .integer_math import (CONTROLLERS, NARROW_RESULT_TYPES, WIDE_TYPES, bit_pattern, bit_value,
                           narrow_dint_result, signed_floating_exception)
from .model import INT_BITS, UNSIGNED_BITS, ModelError, UnknownValueError, coerce, literal
from .real_math import real, round_ratio_to_real

INSTRUCTIONS = frozenset(('MOV', 'CLR'))
TYPES = frozenset((*INT_BITS, 'REAL', 'LREAL'))
BITWISE_FLOATS = {'REAL': 'DINT', 'LREAL': 'LINT'}


def floating_bitwise_pattern(value, dtype):
    """Round a floating operand at its declared precision and return its integer bits."""
    number = real(value) if dtype == 'REAL' else coerce(value, dtype)
    integer = BITWISE_FLOATS[dtype]
    return bit_pattern(coerce(number, integer), integer)


def available(project):
    return project.version == '35' and project.processor.upper() in CONTROLLERS


def destination(memory, ref, scope, *, allow_time=False, allow_string=False):
    key, parts, dtype = memory.check_writable(ref, scope)
    if allow_string and memory.project.string_capacity(dtype) is not None:
        string_operations.string_operand(memory, ref, scope, destination=True)
        return key, parts, dtype
    if (dtype not in TYPES and not (allow_time and dtype in time_values.TYPES)
            or isinstance(memory.at(key, parts), (list, dict))):
        raise ModelError('MOV/CLR destination requires one supported scalar element')
    return key, parts, dtype


def typed_literal(ref):
    """One declared immediate; each caller selects its admitted forms."""
    text=ref.strip()
    radix=re.fullmatch(r'(2|8|16)#([0-9A-Fa-f_ ]+?)([Uu][Ll]?|[Ll])?',text)
    if radix:
        suffix=radix[3] or '';digits=radix[2]
        dtype={'':'DINT','L':'LINT','U':'UDINT','UL':'ULINT'}[suffix.upper()]
        if suffix and not re.fullmatch(r'[0-9A-Fa-f](?:[0-9A-Fa-f_ ]*[0-9A-Fa-f])?',digits):
            raise ModelError('Typed radix requires digit groups and an attached suffix')
        try:value=int(digits.replace('_','').replace(' ',''),int(radix[1]))
        except ValueError as error:raise ModelError('Radix immediate has invalid digits') from error
        bits=INT_BITS[dtype]
        if value>=1<<bits:raise ModelError(f'Radix immediate exceeds its {bits}-bit {dtype} pattern')
        return dtype,bit_value(value,dtype)
    offset=int(text[:1] in ('+','-'))
    token=typed_integer(text,offset)
    if token is not None and token[0]==len(text):
        value,dtype=token[1]
        return dtype,coerce(-value if text.startswith('-') else value,dtype)
    floating=re.fullmatch(r'([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)[Ll]',text)
    if floating and any(c in floating[1] for c in '.eE'):
        return 'LREAL',coerce(float(floating[1]),'LREAL')
    return None


def source_type(memory, ref, scope):
    typed=typed_literal(ref)
    if typed is not None:return typed[0]
    try:value = literal(ref)
    except ValueError:
        key, parts, dtype = memory.resolve(ref, scope)
        if dtype not in TYPES or isinstance(memory.at(key, parts), (list, dict)):
            raise ModelError('MOV source requires one numeric scalar element')
        return dtype
    if type(value) is int:
        coerce(value, 'DINT');return 'DINT'
    if type(value) is float:
        real(value);return 'REAL'
    raise ModelError('MOV immediate requires bounded DINT or finite REAL')


def lreal_math_source(memory, ref, scope, *, execute=False, radix=False, allow_nonfinite_tag=False):
    """Selected math input; radix decoding requires the binary64 consumer opt-in."""
    typed=typed_literal(ref) if radix or '#' not in ref else None
    if typed is not None:
        dtype,value=typed
    else:
        try:value=literal(ref)
        except ValueError:
            key,parts,dtype=memory.resolve(ref,scope)
            if dtype not in TYPES or isinstance(memory.at(key,parts),(list,dict)):
                raise ModelError('LREAL math source requires one numeric scalar')
            if not execute:return dtype
            value=memory.read(ref,scope)
            if allow_nonfinite_tag and dtype in ('REAL', 'LREAL') and isinstance(value, float) and not math.isfinite(value):
                return value
        else:
            dtype='DINT' if type(value) is int else 'REAL' if type(value) is float else None
            if dtype is None:raise ModelError('LREAL math immediate requires a numeric literal')
    value=real(value) if dtype=='REAL' else coerce(value,dtype)
    return coerce(value,'LREAL') if execute else dtype


def math_source_type(memory, ref, scope, *, radix=False):
    """Identify a declared math source type without consuming a tag value."""
    typed = typed_literal(ref) if radix or '#' not in ref else None
    if typed is not None:
        return typed[0]
    try:
        value = literal(ref)
    except ValueError:
        return memory.resolve(ref, scope)[2]
    if type(value) is int:
        return 'DINT'
    return 'REAL' if type(value) is float else None


def real_math_source(memory, ref, scope, *, execute=False, radix=False, allow_nonfinite_tag=False):
    """Selected REAL input; validate its declared type before float32 conversion."""
    dtype=lreal_math_source(memory,ref,scope,radix=radix)
    if dtype=='LREAL':raise ModelError('REAL math source narrowing from LREAL is not qualified')
    if not execute:return dtype
    typed=typed_literal(ref) if radix or '#' not in ref else None
    value = typed[1] if typed is not None else memory.read(ref, scope)
    if typed is None and allow_nonfinite_tag and dtype == 'REAL' and isinstance(value, float) and not math.isfinite(value):
        return value
    if dtype in ('LINT', 'ULINT'):
        return convert(value, dtype, 'REAL')
    return real(value)


def floating_math_profile(memory, op, scope, *, radix=False):
    """Select a ladder math calculation type from declared operands."""
    key, parts, dtype = memory.check_writable(op.args[-1], scope)
    if dtype not in TYPES:
        return None
    sources = op.args[:-1]
    source_types = () if dtype == 'LREAL' else tuple(math_source_type(memory, ref, scope, radix=radix) for ref in sources)
    binary64 = dtype == 'LREAL' or 'LREAL' in source_types
    single = dtype == 'REAL' or (dtype in INT_BITS and 'REAL' in source_types)
    if not (binary64 or single):
        return None
    if isinstance(memory.at(key, parts), (list, dict)):
        raise ModelError('Floating math requires one scalar numeric destination')
    for ref in sources:
        if binary64:lreal_math_source(memory, ref, scope, radix=radix)
        else:real_math_source(memory, ref, scope, radix=radix)
    return 'LREAL' if binary64 else 'REAL'


def write_lreal_math_result(memory, ref, value, scope):
    """Validate the binary64 result before the one destination conversion."""
    value = coerce(value, 'LREAL')
    try:
        memory.write(ref, value, scope, math_result=True)
    except OverflowError as error:
        raise ModelError('LREAL math result exceeds finite REAL range') from error


def specification(memory, op, scope):
    previous = memory.structural
    memory.structural = True
    try:
        _, _, dtype = destination(memory, op.args[-1], scope, allow_time=True, allow_string=op.name == 'MOV')
        if op.name == 'CLR':
            return None
        ref = op.args[0]
        if memory.project.string_capacity(dtype) is not None:
            if string_operations.string_literal(ref) is None:
                string_operations.string_operand(memory, ref, scope)
            return None
        if dtype == 'LINT':
            immediate = typed_literal(ref)
            if immediate is not None:
                return immediate[0]
        if dtype in time_values.TYPES or dtype == 'LINT':
            source = time_values.operand_type(memory, ref, scope, include_lint=dtype in time_values.TYPES)
            if dtype in time_values.TYPES or source in time_values.TYPES:
                if not time_values.move_allowed(source, dtype):
                    raise ModelError('Time/date MOV requires one time family or a LINT/timestamp bridge')
                return source
        return source_type(memory, op.args[0], scope)
    finally:
        memory.structural = previous


def validate(engine, op, scope):
    if op.name not in INSTRUCTIONS or not available(engine.project):return False
    specification(engine.memory, op, scope)
    return True


def convert(value, source, dest):
    if source in INT_BITS:
        if type(value) is not int:raise ModelError('MOV requires a known integer source')
        value = coerce(value, source)
        if dest == 'REAL' and source in ('LINT', 'ULINT'):
            return round_ratio_to_real(value, 1)
        return bit_value(value, dest) if dest in INT_BITS else coerce(value, dest)
    return coerce(coerce(value, source), dest)


def round_real_to_narrow_signed(value, dtype):
    """Round a binary32 value, then narrow its DINT-range integer result."""
    result, overflow = narrow_dint_result(dtype, round(value))
    return coerce(result, dtype), overflow


def write_real_math_result(memory, ref, value, scope):
    """Store a rounded binary32 result and publish any signed narrowing."""
    key, parts, dtype = memory.check_writable(ref, scope)
    if dtype in NARROW_RESULT_TYPES:
        stored, overflow = round_real_to_narrow_signed(value, dtype)
        memory.store(key, parts, stored)
        memory.record_math_result(stored, overflow=overflow)
    else:
        memory.write(ref, value, scope, math_result=True)


def write_exceptional_result(memory, ref, value, scope, *, instruction):
    """Store an instruction-produced NaN or infinity in a numeric destination."""
    key, parts, dtype = memory.check_writable(ref, scope)
    if dtype in ('REAL', 'LREAL'):
        memory.write_floating_exception(ref, value, scope, math_result=True)
        return
    if dtype not in INT_BITS or dtype in UNSIGNED_BITS:
        raise ModelError(f'{instruction} nonfinite result cannot be stored in {dtype}')
    result = signed_floating_exception(value, dtype)
    memory.store(key, parts, result)
    memory.record_math_result(result, overflow=math.isinf(value))


def execute(engine, op, power, scope):
    if not power:return False
    memory = engine.memory
    source = specification(memory, op, scope)
    key, parts, dtype = destination(memory, op.args[-1], scope, allow_time=True, allow_string=op.name == 'MOV')
    if op.name == 'CLR':
        result = coerce(0, dtype)
        memory.store(key, parts, result)
        if dtype in TYPES:
            memory.record_math_result(result)
        return True
    ref = op.args[0]
    capacity = memory.project.string_capacity(dtype)
    if capacity is not None:
        text = string_operations.string_literal(ref)
        move_string(memory, op.args[-1], scope, capacity, text=text, ref=ref)
        return True
    if dtype in time_values.TYPES or source in time_values.TYPES:
        try:
            ticks = time_values.read_operand(memory, ref, scope)
        except UnknownValueError:
            if not time_values.move_preserves_omission(source, dtype):
                raise
            # An omitted value can move, but an omitted subscript cannot.
            memory.resolve(ref, scope)
            value = None
        else:
            value = coerce(time_values.convert_move(ticks, source, dtype), dtype)
        memory.store(key, parts, value)
        return True
    typed = typed_literal(ref)
    value = typed[1] if typed is not None else memory.read(ref, scope)
    if (source in ('REAL', 'LREAL') and isinstance(value, float)
            and not math.isfinite(value) and dtype not in UNSIGNED_BITS):
        write_exceptional_result(memory, op.args[-1], value, scope, instruction=op.name)
        return True
    store_move_result(memory, key, parts, dtype, source, value)
    return True


def move_string(memory, dest, scope, capacity, *, text, ref=None):
    _, truncated = string_operations.move_text(memory, dest, scope, capacity, text=text, ref=ref)
    memory.record_overflow(truncated)


def store_move_result(memory, key, parts, dtype, source, value):
    if source == 'REAL' and dtype in NARROW_RESULT_TYPES:
        result, overflow = round_real_to_narrow_signed(coerce(value, source), dtype)
    else:
        result = convert(value, source, dtype)
        overflow = source in INT_BITS and dtype in INT_BITS and result != value
    memory.store(key, parts, result)
    memory.record_math_result(result, overflow=overflow)


def description(project):
    return dict(available=available(project), profile='v35-5580-numeric-storage', language='RLL',
                instructions=sorted(INSTRUCTIONS), types=sorted(TYPES),
                operands='One numeric scalar element; bounded DINT/finite REAL or typed L/U/UL integer and floating L/l MOV immediates; aliases and existing AOI bindings',
                time_date=dict(types=sorted(time_values.TYPES), instructions=['MOV', 'CLR'],
                    operands='Same-family scalar tags or typed literals, plus raw LINT/DT and LINT/LDT timestamp bridges; CLR writes zero ticks',
                    conversion='Exact same-family tick scaling; reject fractional destination ticks or out-of-range results; LINT/DT copies raw microseconds and LINT/LDT copies raw nanoseconds',
                    omitted_source='Propagate omitted values when every declared source tick fits the destination exactly, including raw date-to-LINT moves.',
                    representation='Exact decimal ticks in the declared microsecond or nanosecond unit',
                    native_runtime_parity=False),
                typed_mov_literals=dict(integer_types=['LINT','UDINT','ULINT'],floating_type='LREAL',
                    range='Declared source range and precision checked structurally, before existing destination conversion',
                    conversion='Same integer pattern, floating precision and checked nearest-even conversion as a source tag',
                    scope='MOV source only; decimal typed forms and radix L/U/UL bit patterns; no expressions, other arguments/consumers or native parity',
                    native_runtime_parity=False),
                radix_mov_literals=dict(bases=[2,8,16],source_type='DINT',bits=32,
                    interpretation='Zero-fill unspecified bits; unsuffixed bit 31 is signed DINT before existing MOV conversion',
                    typed_suffixes=dict(L=dict(source_type='LINT',bits=64,signed=True),
                        U=dict(source_type='UDINT',bits=32,signed=False),UL=dict(source_type='ULINT',bits=64,signed=False)),
                    typed_interpretation='Attached case-insensitive L/U/UL selects declared width; signed LINT bit 63 is the sign bit; exact integral source before conversion',
                    grouping='Interior spaces or underscores; case-insensitive hexadecimal digits',
                    scope='MOV source only; base fields describe unsuffixed DINT, typed_suffixes describes attached typed forms; no explicit sign, other consumers or native parity',
                    native_runtime_parity=False),
                integers='Preserve low destination bits; sign-extend signed sources and zero-extend unsigned sources when widening',
                real='Finite REAL binary32 and LREAL binary64 retain source precision before nearest-even integer rounding',
                wide_integer_to_real='LINT and ULINT tags and typed constants round directly to binary32 with ties to even for ladder MOV and REAL-profile arithmetic and comparisons.',
                real_to_narrow_signed=dict(source='REAL', destinations=sorted(NARROW_RESULT_TYPES),
                    result='If the rounded value fits DINT, store the low bits and set S:V on narrowing',
                    native_runtime_parity=False),
                lreal='Declared LREAL tags and finite floating L/l MOV literals; binary64 storage/conversion, CLR and atomic tag access; expression and wire-layout profiles remain separate',
                floating_exceptions=dict(sources=['REAL', 'LREAL'],
                    floating_result='MOV preserves NaN or signed infinity in either floating type',
                    signed_result='SINT, INT, DINT and LINT store zero for NaN or the signed limit for infinity',
                    minor_status='Infinity converted to a signed integer sets modeled S:MINOR with explicit ReportMinorOverflow',
                    unsigned_result='The checked conversion rejects nonfinite values',
                    native_runtime_parity=False),
                selection='Structural preflight; false/prescan skip values and live indices; true full writes establish unknown destinations',
                clearing='CLR writes typed zero without reading the old scalar value',
                failures='Reached unknown source, invalid indices, excluded REAL ranges and later faults roll back the advance',
                native_math_status=False, native_runtime_parity=False,
                remaining=['Lossy or cross-family time/date conversion, string CLR and non-string aggregate MOV/CLR; typed radix in other consumers/controllers',
                           'Other REAL overflow conversions and native status/fault/lifecycle/packed layout parity'])
