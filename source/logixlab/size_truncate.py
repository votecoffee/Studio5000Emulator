"""Structural SIZE and REAL/LREAL truncation for the v35 5580 profile."""
import math

from .integer_math import CONTROLLERS, bit_value, can_narrow_dint_result, dint_radix
from .model import INT_BITS, ModelError, coerce, literal
from .numeric_storage import convert, typed_literal, write_exceptional_result
from .real_math import real

NARROW = frozenset(('SINT', 'INT', 'DINT', 'REAL'))
TRN_DESTINATIONS = frozenset((*INT_BITS, 'REAL', 'LREAL'))


def scalar(memory, ref, scope, allowed, *, destination=False):
    key, parts, dtype = (memory.check_writable if destination else memory.resolve)(ref, scope)
    if dtype not in allowed or isinstance(memory.at(key, parts), (list, dict)):
        raise ModelError('SIZE/TRN requires a supported scalar ' + ('destination' if destination else 'operand'))
    return key, parts, dtype


def shape(memory, ref, scope):
    """Find array dimensions or scalar string capacity without reading contents."""
    key, parts, dtype = memory.resolve(ref, scope)
    if key is None or any(isinstance(part, tuple) for part in parts):
        raise ModelError('SIZE source must address an array or scalar string')
    bound_root = []
    if scope in memory.frames:
        formal = ref.split('.', 1)[0].split('[', 1)[0]
        _, bound_root, _ = memory.resolve(formal, scope)
    value = memory.at(key, bound_root, mutable=False)
    parts = parts[len(bound_root):]
    array = None
    for index, part in enumerate(parts):
        # A scalar member of an array element is not itself an array operand.
        if not isinstance(part, int):array = None
        if isinstance(value, list) and (index == 0 or not isinstance(parts[index - 1], int)):
            array = value
        value = value[part]
    if isinstance(value, list) and (not parts or not isinstance(parts[-1], int)):array = value
    if array is None:
        capacity = memory.project.string_capacity(dtype)
        if capacity is None:
            raise ModelError('SIZE source must address an array or scalar string')
        return [capacity]
    dimensions = []
    while isinstance(array, list):
        dimensions.append(len(array))
        array = array[0] if array else None
    return dimensions


def handle(engine, op, scope, *, execute=False):
    project = engine.project
    if project.version != '35' or project.processor.upper() not in CONTROLLERS:
        return False
    memory = engine.memory
    source_type = 'REAL'  # Untyped immediates retain the existing REAL policy.
    typed_source = None
    previous = memory.structural
    memory.structural = True
    try:
        if op.name == 'SIZE':
            dimensions = shape(memory, op.args[0], scope)
            scalar(memory, op.args[2], scope, NARROW, destination=True)
            dimension = dint_radix(op.args[1])
            try:
                if dimension is None:
                    dimension = literal(op.args[1])
            except ValueError:
                scalar(memory, op.args[1], scope, {'SINT', 'INT', 'DINT'})
            else:
                if type(dimension) is not int or not 0 <= dimension <= 2:
                    raise ModelError('SIZE dimension must be 0..2')
                if dimension >= len(dimensions):raise ModelError('SIZE dimension exceeds array rank')
        else:
            scalar(memory, op.args[1], scope, TRN_DESTINATIONS, destination=True)
            source = op.args[0]
            typed_source = typed_literal(source) if '#' not in source else None
            if typed_source is not None:
                source_type, _ = typed_source
                if source_type != 'LREAL':
                    raise ModelError('TRN typed immediate requires a finite LREAL literal')
            else:
                try:
                    value = literal(source)
                except ValueError:
                    source_type = scalar(memory, source, scope, {'REAL', 'LREAL'})[2]
                else:
                    if type(value) not in (int, float):
                        raise ModelError('Numeric TRN source required')
                    if type(value) is int:
                        coerce(value, 'DINT')
                    real(value)
    finally:
        memory.structural = previous
    if not execute:return True

    overflow = False
    if op.name == 'SIZE':
        dimensions = shape(memory, op.args[0], scope)
        if dimension is None:
            dimension = memory.read(op.args[1], scope)
        if type(dimension) is not int or not 0 <= dimension <= 2:
            raise ModelError('SIZE dimension must be 0..2')
        if dimension >= len(dimensions):raise ModelError('SIZE dimension exceeds array rank')
        key, parts, dtype = scalar(memory, op.args[2], scope, NARROW, destination=True)
        result = convert(dimensions[dimension], 'DINT', dtype)
    else:
        value = typed_source[1] if typed_source is not None else memory.read(op.args[0], scope)
        if type(value) is float and not math.isfinite(value):
            write_exceptional_result(memory, op.args[1], value, scope, instruction='TRN')
            return True
        source_value = coerce(value, 'LREAL') if source_type == 'LREAL' else real(value)
        result = math.trunc(source_value)
        key, parts, dtype = scalar(memory, op.args[1], scope, TRN_DESTINATIONS, destination=True)
        if can_narrow_dint_result(dtype, result):
            stored = bit_value(result, dtype)
            overflow = stored != result
            result = stored
        else:
            if result == 0 and dtype in ('REAL', 'LREAL'):
                result = math.copysign(0.0, source_value)
            result = coerce(result, dtype)
    memory.store(key, parts, result)
    if op.name == 'TRN':
        memory.record_math_result(result, overflow=overflow)
    return True


def description(project):
    return dict(available=project.version == '35' and project.processor.upper() in CONTROLLERS,
                profile='v35-5580-SIZE-TRN', size_languages=['RLL', 'ST'], trn_languages=['RLL'],
                size='Whole arrays or selected elements, closest logical member array, or scalar string capacity within the resolved AOI binding. No leaf-value reads.',
                size_result_conversion='SIZE stores the low bits of its DINT count in SINT/INT destinations and preserves the existing math status.',
                size_destinations=sorted(NARROW), trn_source='REAL/LREAL tag, bounded DINT/finite REAL immediate or finite floating L/l LREAL immediate',
                trn_destinations=sorted(TRN_DESTINATIONS), truncation='Preserve tagged REAL float32 or LREAL binary64 source precision; truncate toward zero before destination conversion',
                real_to_narrow_signed=dict(sources=['REAL', 'LREAL'], destinations=['SINT', 'INT'],
                    result='A truncated DINT-range value stores its low destination bits and sets S:V if narrowed',
                    native_runtime_parity=False),
                floating_truncation=dict(
                    zero='Floating results preserve the sign when a source truncates to zero',
                    exceptional='REAL/LREAL retain NaN or signed infinity; signed integers store zero or the signed limit; unsigned integers reject nonfinite results',
                    minor_status='Infinity converted to a signed integer sets modeled S:MINOR with explicit ReportMinorOverflow',
                    native_runtime_parity=False),
                lreal='Tagged and floating L/l LREAL sources with integer/REAL/LREAL destinations; v35 ladder TRN',
                selection='Structural preflight; false/prescan skip live values and dynamic indices',
                array_recovery='A cleared Type 4 Code 20 during a whole-project ladder scan skips the SIZE or TRN result write',
                dimension='Immediate 0..2 within source rank, including grouped unsuffixed DINT radix words',
                dynamic_dimension='Existing SINT/INT/DINT tag extension; native SIZE documents an immediate 0..2',
                native_runtime_parity=False, native_math_status=False,
                remaining=['Native rounding/overflow, float bit patterns, status, fault and lifecycle parity',
                           'Packed layout, cross-member traversal and broader controller qualification'])
