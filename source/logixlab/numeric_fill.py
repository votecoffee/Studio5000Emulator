"""Numeric FLL selection and conversion for the bounded v35 5580 profile."""
import math

from .integer_math import CONTROLLERS, NARROW_RESULT_TYPES, bit_value
from .model import INT_BITS, ModelError, UnknownValueError, coerce, unknown_shape
from .numeric_copy import (
    SIZES, PackedBoolArray, PackedBoolBit, PackedBoolByte, block_literal, decode, encode,
    enclosing_record_base, location, logical_paths, numeric_window, prefix, record_fields, record_window,
    static_reference, store_numeric_bytes,
)
from .numeric_storage import round_real_to_narrow_signed
from .real_math import real
from . import time_values

INTEGERS = frozenset(('SINT', 'INT', 'DINT'))
NUMERIC = INTEGERS | {'REAL'}
MAX_ELEMENTS = 100000
AGGREGATE_SCALARS = frozenset((*INT_BITS,*time_values.TYPES,'BOOL','REAL','LREAL','BIT'))


def operand_spec(memory, ref, scope, *, length=False):
    try:value = block_literal(ref)
    except ValueError:
        value = None
        key, parts, dtype = memory.resolve(ref, scope)
        if isinstance(memory.at(key, parts), (list, dict)):
            raise ModelError('Numeric FLL requires scalar source and length operands')
    else:
        dtype = 'DINT' if type(value) is int else 'REAL' if type(value) is float else 'BOOL'
        if dtype == 'DINT':coerce(value, dtype)
        elif dtype == 'REAL':real(value)
    allowed = INTEGERS if length else NUMERIC
    if dtype not in allowed:
        raise ModelError('Numeric FLL ' + ('length requires SINT/INT/DINT' if length else 'source requires SINT/INT/DINT/REAL'))
    return dtype, value


def converted(value, source_type, destination_type, *, ladder=False):
    if source_type in INTEGERS:
        if type(value) is not int:raise ModelError('Numeric FLL source must be a known integer')
        value = coerce(value, source_type)
        if destination_type in INTEGERS:
            return bit_value(value, destination_type)
        return real(value)
    if destination_type == 'REAL' and type(value) is float and not math.isfinite(value):
        # Matching REAL types retain the stored image, including NaN payloads.
        return value
    value = real(value)
    if ladder and destination_type in NARROW_RESULT_TYPES:
        result, _ = round_real_to_narrow_signed(value, destination_type)
        return result
    return coerce(value, destination_type)


def fill_byte_window(memory, window, requested, image):
    size = min(requested, window.byte_size)
    if image is None:
        store_numeric_bytes(memory, window, bytes(size), operation='FLL', omitted=b'\xff' * size)
    else:
        repetitions = (size + len(image) - 1) // len(image)
        store_numeric_bytes(memory, window, (image * repetitions)[:size], operation='FLL')


def handle(engine, op, scope, *, execute=False, kind=None, check_destination=None):
    """Handle qualified numeric destinations; leave legacy aggregate fills alone."""
    project = engine.project
    if project.version != '35' or project.processor.upper() not in CONTROLLERS:
        return False
    memory = engine.memory
    ladder = kind == 'RLL'
    previous = memory.structural
    memory.structural = True
    try:
        key, parts, dtype = memory.check_writable(op.args[1], scope)
        if dtype not in NUMERIC:return False
        # A scalar member can be the fill start inside a qualified record array.
        scalar_record_member = (ladder and parts and isinstance(parts[-1], str)
                                and any(isinstance(part, int) for part in parts[:-1])
                                and enclosing_record_base(memory, key, parts, op.args[1], scope,
                                                          temporal_fields=True)[1] is not None)
        if not scalar_record_member:
            memory.region(op.args[1], 0, scope)
        source_type, immediate = operand_spec(memory, op.args[0], scope)
        _, count = operand_spec(memory, op.args[2], scope, length=True)
    finally:
        memory.structural = previous
    if not execute:return True

    if count is None:count = memory.read(op.args[2], scope)
    if type(count) is not int or not 0 <= count <= MAX_ELEMENTS:
        raise ModelError('Numeric FLL length must be an integer in 0..100000')
    # Capture the complete target window and source before writing.
    byte_length = count * SIZES[dtype]
    window = numeric_window(memory, op.args[1], scope, byte_length, writable=True,
                            base_tag=ladder, compact=True, temporal_fields=ladder)
    if not count:
        return True
    if check_destination is not None:
        for path in window.paths:
            check_destination(window.key, [path] if isinstance(window.paths, range) else path)

    try:
        source = immediate if immediate is not None else memory.read(op.args[0], scope)
    except UnknownValueError:
        if source_type not in INTEGERS and source_type != window.dtype:
            raise
        # An omitted value may fill an entire cell. Its address must still resolve.
        memory.resolve(op.args[0], scope)
        value = None
    else:
        value = converted(source, source_type, window.dtype, ladder=ladder)
    if isinstance(window.paths, range):
        memory.store_numeric_window(window.key, window.paths.start, [value] * len(window.paths))
    elif any(kind != window.dtype for kind in window.member_types):
        image = None if value is None else encode(value, window.dtype, allow_nonfinite=True)
        fill_byte_window(memory, window, byte_length, image)
    else:
        for path in window.paths:
            memory.store(window.key, path, value)
    return True


def write_effects(engine,op,scope):
    """Protect complete numeric/aggregate windows in existing ST FOR extensions."""
    memory=engine.memory;project=engine.project
    if project.version!='35' or project.processor.upper() not in CONTROLLERS:return None
    previous=memory.structural;memory.structural=True
    try:
        numeric=memory.check_writable(op.args[1],scope)[2] in NUMERIC
        if not (handle if numeric else aggregate_handle)(engine,op,scope):return None
        try:count=block_literal(op.args[2])
        except ValueError:count=None
        if count is not None:
            if type(count) is not int or not 0<=count<=MAX_ELEMENTS:raise ModelError('Numeric FLL length must be an integer in 0..100000')
            if count==0:return []
        if static_reference(memory, op.args[1], scope, follow_aliases=True):
            limit = MAX_ELEMENTS if count is None else count
            key, paths, _ = prefix(memory, op.args[1], scope, limit, writable=True)
            return [(key, path) for path in paths]
        key,parts,_,candidate=location(memory,op.args[1],scope,writable=True)
        path=candidate[0] if candidate is not None else parts
        path=path[:next((i for i,part in enumerate(path) if isinstance(part,int)),len(path))]
        return [(key,path)]
    finally:memory.structural=previous


def aggregate_template(project,dtype,seen=(),*,instruction="FLL"):
    """Use declared schemas, never the Python types of unknown saved values."""
    if dtype.upper() == 'PID' and instruction in ('COP/CPS', 'FLL'):
        if 'pid' in project.udts:raise ModelError('Aggregate '+instruction+' excludes redefined PID records')
        return project.default('PID')
    if dtype.upper() in ('TIMER', 'COUNTER', 'CONTROL') or dtype.upper() in project.predefined_string_capacities:
        return project.default(dtype)
    name=dtype.lower();definition=project.udts.get(name)
    if definition is None or dtype.upper() in project.aois:
        raise ModelError('Aggregate '+instruction+' supports basic records and explicit UDTs, not operational/AOI records')
    if name in seen or len(seen)>=32:raise ModelError('Aggregate '+instruction+' schema nesting exceeds its bounded profile')
    for member in definition.findall('./Members/Member'):
        if member.get('Hidden','false').lower()=='true':continue
        kind=member.get('DataType')
        if kind not in AGGREGATE_SCALARS:aggregate_template(project,kind,seen+(name,),instruction=instruction)
    return project.default(dtype)


def zero_value(value):
    if type(value) is bool:return False
    if type(value) is int:return 0
    if type(value) is float:return 0.0
    if isinstance(value,list):return [zero_value(v) for v in value]
    if isinstance(value,dict):return {k:zero_value(v) for k,v in value.items()}
    raise ModelError('Aggregate FLL cannot infer an unsupported member type')


def all_ones_value(project, dtype, template):
    """Represent an FF pattern only where every declared field has exact bits."""
    if isinstance(template,list):
        return [all_ones_value(project,dtype,value) for value in template]
    kind=dtype.upper()
    if kind in INT_BITS:return bit_value(-1,kind)
    if kind in ('BOOL','BIT'):return True
    if kind in ('TIMER','COUNTER','CONTROL'):
        return {name:True if type(value) is bool else -1 for name,value in template.items()}
    if kind == 'PID':raise ModelError('All-ones FLL excludes PID records with floating-point fields')
    if kind in ('REAL','LREAL') or project.string_capacity(dtype) is not None:
        raise ModelError('All-ones FLL excludes floating-point and string members')
    if kind in time_values.TYPES:
        raise ModelError('All-ones FLL excludes time/date members')
    definition=project.udts.get(dtype.lower())
    if definition is None:raise ModelError('All-ones FLL requires a declared integral/Boolean record')
    types={member.get('Name'):member.get('DataType') for member in definition.findall('./Members/Member')}
    return {name:all_ones_value(project,types[name],value) for name,value in template.items()}


def fill_record_pattern(template, layout, image):
    pattern_width = len(image)
    repeated = image * (1 + max(SIZES.values()) // pattern_width)
    # Decode each type and pattern position once, even for large member arrays.
    values = {}

    def flag(offset, bit):
        return bool(image[offset % pattern_width] & (1 << bit))

    def fill(value, fields, offset):
        if isinstance(fields, PackedBoolBit):
            return flag(offset, fields.index)
        if isinstance(fields, PackedBoolArray):
            return [flag(offset + index // 8, index % 8) for index in range(fields.count)]
        if isinstance(value, list):
            stride = SIZES[fields] if isinstance(fields, str) else fields.size
            return [fill(item, fields, offset + index * stride) for index, item in enumerate(value)]
        if isinstance(fields, str):
            dtype = fields
            width = SIZES[dtype]
            phase = offset % pattern_width
            key = dtype, phase
            if key not in values:
                values[key] = decode(repeated[phase:phase + width], dtype, allow_nonfinite=True)
            return values[key]
        result = {}
        for name, item in value.items():
            member_offset, child = fields.fields[name]
            result[name] = fill(item, child, offset + member_offset)
        return result

    return fill(template, layout, 0)


def scalar_count(value):
    if isinstance(value,dict):return sum(map(scalar_count,value.values()))
    if isinstance(value,list):return sum(map(scalar_count,value))
    return 1


def charge_record_fill(engine, members):
    engine.budget -= members
    if engine.budget < 0:
        raise ModelError('Aggregate FLL scalar-member budget exceeded')


def aggregate_handle(engine,op,scope,*,execute=False,kind=None,check_destination=None):
    project=engine.project
    if project.version!='35' or project.processor.upper() not in CONTROLLERS:return False
    memory=engine.memory;previous=memory.structural;memory.structural=True
    try:
        dest_key, _, dtype = memory.check_writable(op.args[1], scope)
        if (dtype not in ('TIMER', 'COUNTER', 'CONTROL', 'PID') and dtype.lower() not in project.udts
                and dtype.upper() not in project.predefined_string_capacities):
            return False
        template = aggregate_template(project, dtype)
        layout = None
        if kind == 'RLL' and project.tags[dest_key].tag_class == 'Standard':
            layout = record_fields(project, dtype, {}, 8, temporal_fields=True)
        if layout:
            location(memory, op.args[1], scope, writable=True)
            source_type, source = operand_spec(memory, op.args[0], scope)
        else:
            memory.region(op.args[1], 0, scope)
            try:
                source = block_literal(op.args[0])
            except ValueError:
                source = None
                key, parts, source_type = memory.resolve(op.args[0], scope)
                if source_type not in INTEGERS or isinstance(memory.at(key, parts), (dict, list)):
                    raise ModelError('Aggregate FLL source requires scalar SINT, INT or DINT')

        ones_pattern = None
        if not layout and source is not None:
            if type(source) is not int or source not in (0, -1):
                raise ModelError('Aggregate FLL supports integer zero or -1 only')
            if source == -1:
                ones_pattern = all_ones_value(project, dtype, template)
        _, count = operand_spec(memory,op.args[2],scope,length=True)
        if count is not None:
            if type(count) is not int or not 0<=count<=MAX_ELEMENTS:raise ModelError('Aggregate FLL length must be an integer in 0..100000')
            if static_reference(memory,op.args[1],scope):prefix(memory,op.args[1],scope,count,writable=True)
    finally:memory.structural=previous
    if not execute:return True
    if count is None:count=memory.read(op.args[2],scope)
    if type(count) is not int or not 0<=count<=MAX_ELEMENTS:raise ModelError('Aggregate FLL length must be an integer in 0..100000')
    key, parts, _, candidate = location(memory, op.args[1], scope, writable=True, within_binding=True)
    paths = logical_paths(parts, candidate, count)
    if check_destination is not None:
        for path in paths:
            check_destination(key, path)
    if count:
        if source is None:
            try:
                source = memory.read(op.args[0], scope)
            except UnknownValueError:
                if not layout:
                    raise
                # An omitted cell can fill a record, but its live address must resolve.
                memory.resolve(op.args[0], scope)
        if layout:
            image = None if source is None else encode(source, source_type, allow_nonfinite=True)
            if count > len(paths) and any(isinstance(part, str) for part in parts):
                root, base_layout = enclosing_record_base(memory, key, parts, op.args[1], scope,
                                                          temporal_fields=True)
                if base_layout is not None and any(isinstance(part, str) for part in parts[len(root):]):
                    requested = count * layout.size
                    window = record_window(memory, key, parts, dtype, requested, root=root, layout=base_layout)
                    charge_record_fill(engine, sum(
                        len(path.bits) if isinstance(path, PackedBoolByte) else 1 for path in window.paths
                    ))
                    fill_byte_window(memory, window, requested, image)
                    return True
            pattern = unknown_shape(template) if image is None else fill_record_pattern(template, layout, image)
        else:
            if type(source) is not int or source not in (0, -1):
                raise ModelError('Aggregate FLL supports integer zero or -1 only')
            if source == -1:
                pattern = ones_pattern if ones_pattern is not None else all_ones_value(project, dtype, template)
            else:
                pattern = template if dtype == 'CONTROL' else zero_value(template)
        charge_record_fill(engine, len(paths) * scalar_count(pattern))
        for path in paths:memory.store(key,path,pattern)
    return True


def aggregate_description(project):
    return dict(available=project.version=='35' and project.processor.upper() in CONTROLLERS,language='RLL',instructions=['FLL'],
                source='Scalar SINT/INT/DINT zero or -1 for logical fills. Qualified ladder records use SINT/INT/DINT/REAL byte patterns, including stored nonfinite REAL values. Length is a SINT/INT/DINT tag or bounded DINT immediate.',
                word_pattern='A DINT or REAL source supplies its four-byte image to every DINT, UDINT and REAL field of each selected explicit UDT record',
                mixed_width_pattern='A scalar SINT, INT, DINT or REAL supplies an unconverted byte pattern positioned by each numeric UDT field offset, including documented alignment padding',
                packed_pattern='Whole explicit UDT patterns can fill scalar BOOLs, BOOL member arrays and named BIT flags at their declared byte and bit positions',
                instruction_record_pattern='Whole TIMER, COUNTER and CONTROL patterns update represented status bits and signed data fields, including inside qualified UDTs',
                string_pattern='Whole STRING and qualified custom string patterns write the LEN word and all backing DATA bytes. String consumers validate LEN when reached.',
                temporal_pattern='Qualified whole ladder UDTs can include TIME32, TIME, LTIME, DT and LDT. Exact decoded tick values must fit their declared ranges before any record is stored.',
                ladder_member_span='A qualified whole structure member can start a byte fill across later fields. Length uses the starting structure size and clips at the qualified enclosing layout.',
                omitted_source='An omitted scalar source fills all represented fields of a qualified byte-layout record as unknown after resolving the source address.',
                destinations='TIMER/COUNTER/CONTROL/STRING/PID and explicit nested qualified UDTs, selected arrays, aliases and existing AOI bindings',
                ladder_aoi_patterns='Qualified whole records inside ladder AOIs use the same byte patterns on Local and writable InOut operands, clipped to their bound storage.',
                zero='Typed values built from declared schema; full records establish unknowns, including BOOL/REAL/LREAL/time/date members and unused string DATA',
                pid=dict(pattern='Zero only: CTL and every represented REAL field/DATA element receive typed zero',
                    history='Retain private solver history until ordinary INI/Run reinitialization; cleared INI resets it on the next PID invocation',
                    configuration='Zero record needs valid scaling and UPD before an enabled PID calculation',
                    native_runtime_parity=False),
                udt_scalar_fields=sorted(AGGREGATE_SCALARS-{'BIT'}),
                all_ones='The logical fallback accepts -1 for integral and Boolean records. In ladder byte layouts all patterns use field-specific decoding and bounds.',
                control='Top-level CONTROL zero retains its existing logical-default reset; nested zero CONTROL members are zeroed; -1 sets flags and signed fields to all ones',
                selection='Structural preflight; false/prescan skip live operands; true captures length, complete window and source pattern before stores',
                zero_length='Validate live destination, skip source value and its live index',
                clipping=True,clipping_boundary='Aligned ladder member patterns can reach the end of a qualified enclosing layout. Logical fills clip to the selected array/member or scalar.',
                st_for_effects='Complete clipped static windows; changing/alias/AOI selections conservatively cover the enclosing array',
                work='One instruction-budget unit per represented scalar member filled.',
                remaining=['Other record layouts and wider source patterns, nonzero PID fills, other operational/AOI aggregate records, packed ABI and native faults/partial effects',
                           'Native scan/lifecycle/clock/internal-history reset parity and other profiles/languages'],native_runtime_parity=False)


def description(project):
    return dict(available=project.version == '35' and project.processor.upper() in CONTROLLERS, profile='v35-5580-numeric-FLL', language='RLL', types=sorted(NUMERIC),
                integer_conversion='Preserve low destination bits when narrowing; sign-extend when widening',
                real_conversion='Finite float32; nearest-even rounding and DINT-range narrowing into SINT/INT in ladder',
                ladder_math_status='Numeric FLL retains the current math status flags',
                operands='Scalar source; decimal or grouped radix DINT and finite REAL source immediates; SINT/INT/DINT length or a bounded decimal/grouped radix DINT immediate',
                selection='Structural preflight; false/prescan skip live operands; true calls sample length, destination window and source before stores',
                zero_length='Validate the live destination reference without reading the source value',
                omitted_source='An omitted SINT/INT/DINT source or matching REAL source fills complete numeric elements as unknown. Partial fields, missing indices/lengths and REAL-to-integer conversions still require their values.',
                floating_image='A REAL-to-REAL fill retains signed zeros, infinities and NaN payloads, including patterned writes across qualified numeric fields.',
                storage='Whole arrays or selected elements; row-major traversal within the logical array/member; aliases and existing AOI bindings',
                max_elements=MAX_ELEMENTS, clipping=True,
                clipping_boundary='Ladder fills use the qualified enclosing layout within the binding. Logical fills clip to the selected array, member or scalar.',
                mixed_width_udt='Ladder FLL repeats the converted starting element image across aligned numeric fields and preserves unwritten bytes in a partially filled field',
                packed_member_span='Qualified ladder numeric member starts can fill later packed BOOL, named BIT, string, TIMER, COUNTER and CONTROL fields within the base tag',
                temporal_member_span='Qualified ladder numeric member starts can fill later TIME32, TIME, LTIME, DT and LDT fields. Completed and partial tick values must fit the declared field range.',
                ladder_aoi_member_span='Ladder member fills inside an AOI stop at the bound InOut or Local record or array.',
                udt_base_record='Ladder DINT or REAL starts in explicit DINT/UDINT/REAL UDTs repeat the selected element image through the clipped base-tag window',
                dint_base_record='An explicit DINT-only UDT including nested members, or an array of such records, follows member declaration order and row-major record order to the base-tag boundary; aliases use the backing tag',
                st_for_effects='Complete clipped static window; dynamic/alias selections conservatively cover the member and enclosing parent arrays',
                failures='Required unknown values, invalid indices/lengths, REAL range errors and later faults roll back the advance',
                native_runtime_parity=False, native_math_status=False,
                remaining=['Other record layouts and native packed-layout qualification',
                           'Wider types and native/controller/language/lifecycle qualification',
                           'Whole-record fills have a separate declared-schema profile; other controller profiles retain legacy behavior'])
