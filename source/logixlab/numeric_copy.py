"""Bounded little-endian numeric COP/CPS regions, without aggregate ABI guesses."""
from bisect import bisect_left
from itertools import repeat
import math
import re
import struct
from typing import NamedTuple
from .integer_math import CONTROLLERS, dint_radix
from .model import (CONTROL_STATUS_FLAGS, INT_BITS, LADDER_RECORD_TYPES, ModelError,
                    TIMER_COUNTER_STATUS_FLAGS, coerce, dimensions, literal)
from .real_math import real
from .st_literals import RADIX, SUFFIX
from .time_values import TYPES as TEMPORAL_TYPES

FORMATS={'SINT':'b','INT':'h','DINT':'i','LINT':'q','USINT':'B','UINT':'H','UDINT':'I','ULINT':'Q','REAL':'f','LREAL':'d'}
FIELD_FORMATS = {**FORMATS, 'TIME32': 'i', 'TIME': 'q', 'LTIME': 'q', 'DT': 'Q', 'LDT': 'Q'}
SIZES={name:struct.calcsize('<'+fmt) for name,fmt in FIELD_FORMATS.items()}
FIELD_SIZES = {**SIZES, 'BOOL': 1}  # A packed group occupies one byte.
MAX_BYTES=32768
MAX_VISITS=100000
MAX_STATIC_ALIAS_HOPS = 8

_STATIC_INDEX = rf'\s*(?:\d+|{RADIX}){SUFFIX}?\s*'
_STATIC_REFERENCE = re.compile(
    r'(?:(?:(?i:Program:)|\\)(\w+)\.)?([A-Za-z_][\w:]*)'
    rf'((?:\[{_STATIC_INDEX}(?:,{_STATIC_INDEX})*\]|\.\w+|\.\[{_STATIC_INDEX}\])*)'
)


class RecordLayout(NamedTuple):
    fields: dict
    size: int
    alignment: int
    padded: bool
    zero_offsets: tuple[int, ...] = ()


class PackedBoolByte(NamedTuple):
    bits: tuple[tuple[int, tuple[str | int, ...]], ...]
    record_path: tuple[str | int, ...] = ()


class PackedBoolBit(NamedTuple):
    index: int


class PackedBoolArray(NamedTuple):
    count: int

    @property
    def size(self):
        return 4 * ((self.count + 31) // 32)


class NumericWindow(NamedTuple):
    key: str
    paths: list[list[str | int] | PackedBoolByte] | range
    dtype: str
    member_types: tuple[str, ...] = ()
    member_offsets: tuple[int, ...] = ()
    byte_extent: int | None = None
    base_offset: int = 0  # Relative to the resolved layout root.

    def element_paths(self, count=None):
        paths = self.paths if count is None else self.paths[:count]
        if isinstance(paths, range):
            return ([index] for index in paths)
        return paths

    @property
    def byte_size(self):
        if self.byte_extent is not None:
            return self.byte_extent
        if self.member_types:
            return sum(FIELD_SIZES[kind] for kind in self.member_types)
        return len(self.paths) * SIZES[self.dtype]

    def count_for_bytes(self, size):
        if self.member_offsets:
            return bisect_left(self.member_offsets, size)
        if not self.member_types:
            width = SIZES[self.dtype]
            return (size + width - 1) // width
        for i, kind in enumerate(self.member_types):
            if size <= 0:
                return i
            size -= FIELD_SIZES[kind]
        return len(self.member_types)


def available(project):
    return project.version == '35' and project.processor.upper() in CONTROLLERS


def block_literal(ref):
    word = dint_radix(ref)
    return literal(ref) if word is None else word


def read_length(engine, ref, scope):
    word = dint_radix(ref) if available(engine.project) else None
    return engine.extensions.integer(ref, scope) if word is None else word


def fixed_literal_indices(ref):
    return all(re.fullmatch(rf'{_STATIC_INDEX}(?:,{_STATIC_INDEX})*', indices)
               for indices in re.findall(r'\[([^\]]*)\]', ref))


def static_reference(memory, ref, scope, *, follow_aliases=False, follow_bindings=False):
    seen = set()
    seen_bindings = set()
    while True:
        match = _STATIC_REFERENCE.fullmatch(ref)
        if not match:
            return False
        owner, name, suffix = match.groups()
        if scope in memory.frames:
            identity = scope, name.lower()
            if not follow_bindings or owner or identity in seen_bindings:
                return False
            bindings = memory.validation_bindings.get(scope, memory.frames[scope])
            binding = bindings.get(name.lower())
            if binding is None:
                return False
            seen_bindings.add(identity)
            target, bound_scope = binding
            ref, scope = target + suffix, bound_scope
            continue
        key = f'Program:{owner or scope}.{name}'.lower()
        tag = memory.project.tags.get(key)
        if tag is None and not ref.startswith('\\'):
            tag = memory.project.tags.get(name.lower())
        if tag is None:
            return False
        if not tag.alias:
            return True
        if not follow_aliases or tag.key in seen or len(seen) >= MAX_STATIC_ALIAS_HOPS:
            return False
        seen.add(tag.key)
        # AliasFor is evaluated in the alias declaration's scope.
        ref, scope = tag.alias.strip(), tag.alias_scope


def reference_inside_record(memory, scope, result_ref, result_path, record_ref, record_path):
    """Test containment when structural indices can establish the record identity."""
    if result_path[:len(record_path)] != record_path:
        return False
    if not memory.structural or not any(isinstance(part, int) for part in record_path):
        return True
    # An AOI frame contains canonical addresses. During structural checks,
    # only the authored load-time bindings can prove those addresses fixed.
    follow_bindings = scope in memory.validation_bindings
    return (static_reference(memory, result_ref, scope, follow_aliases=True, follow_bindings=follow_bindings)
            and static_reference(memory, record_ref, scope, follow_aliases=True, follow_bindings=follow_bindings))


def preflight(engine,op,scope,*,ladder=False):
    """Check numeric copy structure without live lengths, values or indices."""
    memory=engine.memory;project=memory.project
    if not available(project):return False
    previous=memory.structural;memory.structural=True
    try:
        source = memory.resolve(op.args[0], scope)
        dest = memory.check_writable(op.args[1], scope)
        records = ladder and source[2] != dest[2]
        if not all(operand_size(memory, key, dtype, records=records)
                   for key, _, dtype in (source, dest)):
            return False
        location(memory,op.args[0],scope);location(memory,op.args[1],scope,writable=True)
        try:count=block_literal(op.args[2])
        except ValueError:
            key,parts,dtype=memory.resolve(op.args[2],scope)
            if dtype not in ('SINT','INT','DINT') or isinstance(memory.at(key,parts),(dict,list)):
                raise ModelError('Numeric-copy length requires scalar SINT, INT or DINT')
        else:
            if type(count) is not int or not 0<=count<=100000:
                raise ModelError('Block length must be an integer in 0..100000')
            # Retain static transfer-cap diagnostics only for fully known regions.
            # Aliases/AOI bindings can contain indirect starts outside the text.
            if all(static_reference(memory,ref,scope) for ref in op.args[:2]):
                plan(engine,op,scope,count,ladder=ladder)
    finally:memory.structural=previous
    return True


def location(memory,ref,scope,*,writable=False,within_binding=False):
    key,parts,dtype=(memory.check_writable if writable else memory.resolve)(ref,scope)
    if key is None or any(isinstance(p,tuple) for p in parts):raise ModelError('Numeric copy operands must be declared non-bit tags')
    binding = memory.resolve_operand_binding(ref, scope) if within_binding else None
    root = binding[1] if binding else []
    value = memory.at(key, root, mutable=False)
    candidate = None
    for i, part in enumerate(parts[len(root):], start=len(root)):
        if isinstance(value,dict):candidate=None
        if isinstance(value,list) and candidate is None:candidate=(parts[:i],value)
        value=value[part]
    if isinstance(value,list) and candidate is None:candidate=(parts,value)
    return key,parts,dtype,candidate


def record_fields(project, dtype, layouts, depth, *, temporal_fields=False):
    if dtype in FORMATS or (temporal_fields and dtype in TEMPORAL_TYPES):
        return dtype
    record_type = dtype.upper()
    if record_type in LADDER_RECORD_TYPES:
        flags = TIMER_COUNTER_STATUS_FLAGS.get(record_type, CONTROL_STATUS_FLAGS)
        first, second = ('LEN', 'POS') if record_type == 'CONTROL' else ('PRE', 'ACC')
        # The model exposes the high status bits and two signed DINT fields.
        # Lower status bits are zero on read and have no writable tag storage.
        fields = {flag: (3, PackedBoolBit(7 - index)) for index, flag in enumerate(flags)}
        fields[first] = 4, 'DINT'
        fields[second] = 8, 'DINT'
        return RecordLayout(fields, 12, 4, False, zero_offsets=(0, 1, 2))
    predefined_capacity = project.predefined_string_capacities.get(record_type)
    if predefined_capacity is not None:
        end = 4 + predefined_capacity
        size = end + (-end % 4)
        return RecordLayout({'LEN': (0, 'DINT'), 'DATA': (4, 'SINT')}, size, 4, size != end)
    if not depth or record_type in project.aois:
        return
    name = dtype.lower()
    cache_key = name, depth, temporal_fields
    if cache_key in layouts:
        return layouts[cache_key]
    schema = project.udts.get(name)
    if schema is None or schema.get('Class', 'User') != 'User':
        return
    members = schema.findall('./Members/Member')
    family = schema.get('Family', 'NoFamily')
    if project.string_capacity(dtype) is not None:
        if (family not in ('NoFamily', 'String', 'StringFamily')
                or [member.get('Name') for member in members] != ['LEN', 'DATA']
                or dimensions(members[0].get('Dimension', '0'))):
            return
    elif family != 'NoFamily':
        return

    fields = {}
    offset = 0
    alignment = 4
    padded = False
    next_bool_bit = 0
    member_names = set()
    hosts = {}
    bits = set()
    empty_host_bytes = set()
    for member in members:
        field = member.get('Name', '')
        extent = dimensions(member.get('Dimension', '0'))
        name_key = field.casefold()
        if (not field or name_key in member_names or member.get('AOILocal', 'false').lower() != 'false'
                or member.get('AliasFor') or len(extent) > 1):
            return
        member_names.add(name_key)
        member_type = member.get('DataType', '')
        hidden = member.get('Hidden', 'false').lower()
        target = member.get('Target')
        bit_text = member.get('BitNumber')
        if member_type == 'BIT':
            if hidden != 'false' or extent or target not in hosts or not re.fullmatch('[0-9]{1,2}', bit_text or ''):
                return
            bit = int(bit_text)
            host_offset, host_size = hosts[target]
            if bit >= host_size * 8 or (target, bit) in bits:
                return
            bits.add((target, bit))
            byte_offset = host_offset + bit // 8
            empty_host_bytes.discard(byte_offset)
            fields[field] = byte_offset, PackedBoolBit(bit % 8)
            next_bool_bit = 0
            continue
        if target or bit_text:
            return
        if hidden != 'false':
            if hidden != 'true' or member_type not in INT_BITS or extent:
                return
            host_size = SIZES[member_type]
            start = offset + (-offset % host_size)
            padded |= start != offset
            alignment = max(alignment, host_size)
            hosts[field] = start, host_size
            offset = start + host_size
            empty_host_bytes.update(range(start, offset))
            next_bool_bit = 0
            continue
        packed_bool = member_type.upper() == 'BOOL'
        if packed_bool and not extent:
            if next_bool_bit == 0:
                offset += 1
            fields[field] = offset - 1, PackedBoolBit(next_bool_bit)
            next_bool_bit = (next_bool_bit + 1) % 8
            continue
        next_bool_bit = 0
        if packed_bool:
            children = PackedBoolArray(extent[0])
            size = children.size
            member_alignment = 4
        else:
            children = record_fields(project, member_type, layouts, depth - 1, temporal_fields=temporal_fields)
            if children is None:
                return
            if isinstance(children, str):
                size = member_alignment = SIZES[children]
            else:
                size, member_alignment = children.size, children.alignment
                padded |= children.padded
            if extent:
                member_alignment = max(4, member_alignment)
                size *= extent[0]
        start = offset + (-offset % member_alignment)
        allocated = size + (-size % member_alignment)
        padded |= start != offset or allocated != size
        alignment = max(alignment, member_alignment)
        offset = start + allocated
        fields[field] = start, children
    # Visible BIT names can be declared after later physical fields.
    if fields and hosts.keys() == {host for host, _ in bits}:
        if hosts:
            fields = dict(sorted(fields.items(), key=lambda item: item[1][0]))
        size = offset + (-offset % alignment)
        layout = RecordLayout(fields, size, alignment, padded or size != offset,
                              zero_offsets=tuple(sorted(empty_host_bytes)))
        layouts[cache_key] = layout
        return layout


def base_record_fields(memory, key, dtype=None, *, temporal_fields=False):
    tag = memory.project.tags.get(key)
    if tag is not None and tag.tag_class == 'Standard':
        layout = record_fields(memory.project, dtype or tag.dtype, {}, 8, temporal_fields=temporal_fields)
        if isinstance(layout, RecordLayout):
            return layout


def record_base(memory, key, ref, scope, *, temporal_fields=False):
    binding = memory.resolve_operand_binding(ref, scope)
    if binding:
        _, root, dtype = binding
        return root, base_record_fields(memory, key, dtype, temporal_fields=temporal_fields)
    return [], base_record_fields(memory, key, temporal_fields=temporal_fields)


def enclosing_record_base(memory, key, parts, ref, scope, *, temporal_fields=False):
    """Find the outermost qualified layout inside the operand's binding."""
    root, layout = record_base(memory, key, ref, scope, temporal_fields=temporal_fields)
    if layout is not None:
        return root, layout
    for depth in range(len(root) + 1, len(parts)):
        if not isinstance(parts[depth - 1], str):
            continue
        member = parts[:depth]
        _, _, dtype = memory.resolve(memory.address(key, member))
        layout = base_record_fields(memory, key, dtype, temporal_fields=temporal_fields)
        if layout is not None:
            return member, layout
    return root, None


def ladder_record_base(memory, ref, scope, operand, *, temporal_fields=False):
    """Use an enclosing layout or the selected record's independent extent."""
    key, parts, dtype, candidate = operand
    root, layout = enclosing_record_base(memory, key, parts, ref, scope, temporal_fields=temporal_fields)
    if layout is None and dtype not in FORMATS:
        layout = base_record_fields(memory, key, dtype, temporal_fields=temporal_fields)
        if layout is not None:
            # Use the record's array only when it stays inside the bound root.
            array_root = candidate[0] if candidate is not None else parts
            root = array_root if array_root[:len(root)] == root else parts
    return root, layout


def operand_size(memory, key, dtype, *, records=False):
    if dtype in FORMATS:
        return SIZES[dtype]
    if records:
        layout = base_record_fields(memory, key, dtype, temporal_fields=True)
        if layout is not None:
            return layout.size


def record_span(value, element_size):
    while isinstance(value, list):
        if not value:
            return 0
        element_size *= len(value)
        value = value[0]
    return element_size


def nested_record_offset(value, layout, path):
    """Find the byte offset of a resolved aggregate inside a qualified layout."""
    offset = 0
    for part in path:
        if isinstance(part, int):
            offset += part * record_span(value[0], layout.size)
        else:
            member_offset, layout = layout.fields[part]
            offset += member_offset
        value = value[part]
    return offset


def record_slots(value, schema, start, path=(), offset=0):
    if isinstance(schema, PackedBoolArray):
        if start or not isinstance(value, list) or len(value) != schema.count:
            raise ModelError('Packed BOOL array does not match its declared copy span')
        for byte_offset in range(schema.size):
            first = byte_offset * 8
            group = PackedBoolByte(tuple((index - first, path + (index,))
                                         for index in range(first, min(first + 8, schema.count))),
                                   record_path=path)
            yield group, 'BOOL', offset + byte_offset
        return
    if isinstance(value, list):
        if not value:
            return
        element_size = SIZES[schema] if isinstance(schema, str) else schema.size
        stride = record_span(value[0], element_size)
        first = start[0] if start else 0
        for index in range(first, len(value)):
            child_start = start[1:] if index == first else ()
            yield from record_slots(value[index], schema, child_start, path + (index,), offset + index * stride)
        return
    if isinstance(schema, str):
        yield list(path), schema, offset
        return
    fields = schema.fields
    if not isinstance(value, dict) or value.keys() != fields.keys():
        raise ModelError('Numeric record storage differs from its declared fields')

    names = list(fields)
    first = names.index(start[0]) if start else 0
    zero_index = bisect_left(schema.zero_offsets, fields[names[first]][0]) if start else 0
    zero_offsets = iter(schema.zero_offsets[zero_index:])
    zero_offset = next(zero_offsets, schema.size)
    for index in range(first, len(names)):
        name = names[index]
        member_offset, member = fields[name]
        while zero_offset < member_offset:
            yield PackedBoolByte((), record_path=path), 'BOOL', offset + zero_offset
            zero_offset = next(zero_offsets, schema.size)
        if isinstance(member, PackedBoolBit):
            if index == first or fields[names[index - 1]][0] != member_offset:
                end = index + 1
                while end < len(names) and fields[names[end]][0] == member_offset:
                    end += 1
                group = PackedBoolByte(tuple((fields[flag][1].index, path + (flag,)) for flag in names[index:end]))
                yield group, 'BOOL', offset + member_offset
            continue
        child_start = start[1:] if index == first else ()
        yield from record_slots(value[name], member, child_start, path + (name,), offset + member_offset)
    while zero_offset < schema.size:
        yield PackedBoolByte((), record_path=path), 'BOOL', offset + zero_offset
        zero_offset = next(zero_offsets, schema.size)


def record_window(memory, key, parts, dtype, length, *, root, layout):
    selected = []
    value = memory.at(key, root, mutable=False)
    for path, kind, offset in record_slots(value, layout, parts[len(root):], tuple(root)):
        if not selected:
            start = offset
        relative = offset - start
        if relative >= length:
            break
        selected.append((path, kind, relative))
        if relative + FIELD_SIZES[kind] >= length:
            break
    first_path = selected[0][0] if selected else []
    if isinstance(first_path, PackedBoolByte):
        first_path = list(first_path.bits[0][1] if first_path.bits else first_path.record_path)
    if (not selected or first_path[:len(parts)] != parts
            or (dtype in FORMATS and selected[0][1] != dtype)):
        raise ModelError('Numeric window start does not match a declared record slot')
    paths, members, offsets = zip(*selected)
    if layout.padded:
        return NumericWindow(key, list(paths), dtype, members, offsets,
                             record_span(value, layout.size) - start, base_offset=start)
    return NumericWindow(key, list(paths), dtype, members, base_offset=start)


def logical_paths(parts, candidate, count, *, compact=False):
    if not count:return []
    if candidate is None:return [parts]
    base, array = candidate
    selection = parts[len(base):]
    if array and not isinstance(array[0], list) and len(selection) <= 1:
        start = selection[0] if selection else 0
        end = min(start + count, len(array))
        if end > MAX_VISITS:
            raise ModelError('Numeric-copy region traversal limit exceeded')
        indices = range(start, end)
        return indices if compact and not base else [base + [index] for index in indices]

    def flatten(path,value):
        if isinstance(value,list):
            for i,item in enumerate(value):yield from flatten(path+[i],item)
        else:yield path
    result=[];started=False
    for visited,path in enumerate(flatten(*candidate),1):
        if visited>MAX_VISITS:raise ModelError('Numeric-copy region traversal limit exceeded')
        if not started and path[:len(parts)]==parts:started=True
        if started:
            result.append(path)
            if len(result)==count:break
    if not started:raise ModelError('Numeric-copy start does not address an array element')
    return result


def prefix(memory,ref,scope,count,*,writable=False):
    key, parts, dtype, candidate = location(memory, ref, scope, writable=writable)
    return key, logical_paths(parts, candidate, count), dtype


def numeric_window(memory, ref, scope, byte_length, *, writable=False, base_tag=False, compact=False,
                   temporal_fields=False):
    operand = location(memory, ref, scope, writable=writable)
    key, parts, dtype, candidate = operand
    if not byte_length:
        return NumericWindow(key, [], dtype, byte_extent=0)
    # A frame can bind a scalar element within an otherwise flat array.
    if base_tag and (dtype not in FORMATS or scope in memory.frames or any(isinstance(part, str) for part in parts)):
        root, layout = ladder_record_base(memory, ref, scope, operand, temporal_fields=temporal_fields)
        if layout is not None:
            return record_window(memory, key, parts, dtype, byte_length, root=root, layout=layout)
        if candidate is not None and candidate[0][:len(root)] != root:
            # A scalar binding does not include the array containing it.
            candidate = None
    width = SIZES[dtype]
    count = (byte_length + width - 1) // width
    return NumericWindow(key, logical_paths(parts, candidate, count, compact=compact), dtype)


def plan(engine,op,scope,count,*,ladder=False,defer_transfer_limit=False):
    memory = engine.memory
    source_key, _, st = memory.resolve(op.args[0], scope)
    dest_key, _, dt = memory.check_writable(op.args[1], scope)
    records = ladder and st != dt and available(memory.project)
    width = operand_size(memory, dest_key, dt, records=records)
    if not width or not operand_size(memory, source_key, st, records=records):
        return None
    if not available(memory.project):
        if st==dt:return None
        raise ModelError('Mixed numeric copies require the v35 ControlLogix 5580 software profile')
    if type(count) is not int or not 0<=count<=100000:raise ModelError('Block length must be an integer in 0..100000')
    requested = count * width
    limit = min(requested, MAX_BYTES + 1)
    source = numeric_window(memory, op.args[0], scope, limit, base_tag=ladder,
                            compact=st == dt, temporal_fields=ladder)
    dest = numeric_window(memory, op.args[1], scope, limit, writable=True, base_tag=ladder,
                          compact=st == dt, temporal_fields=ladder)
    size = min(requested, source.byte_size, dest.byte_size)
    if size > MAX_BYTES and not defer_transfer_limit:
        raise ModelError('Numeric-copy transfer exceeds 32768 bytes')
    return source, dest, min(size, MAX_BYTES)


def encode(value,dtype,*,allow_nonfinite=False):
    if (allow_nonfinite and dtype in ('REAL', 'LREAL')
            and type(value) is float and not math.isfinite(value)):
        if dtype == 'REAL' and math.isnan(value):
            # Converting a signaling NaN with struct.pack('<f') would quiet it.
            image = int.from_bytes(struct.pack('<d', value), 'little')
            sign = (image >> 32) & 0x80000000
            fraction = (image >> 29) & 0x007fffff
            return (sign | 0x7f800000 | (fraction or 0x00400000)).to_bytes(4, 'little')
        return struct.pack('<' + FORMATS[dtype], value)
    if dtype=='REAL':value=real(value)
    elif dtype=='LREAL':
        if type(value) not in (int,float):raise ModelError('Numeric-copy source must be a known numeric scalar')
        value=coerce(value,dtype)
    elif type(value) is not int:raise ModelError('Numeric-copy source must be a known integer')
    else:value=coerce(value,dtype)
    try:return struct.pack('<'+FIELD_FORMATS[dtype],value)
    except (struct.error,OverflowError) as error:raise ModelError('Numeric-copy source value cannot be encoded') from error


def decode(raw,dtype,*,allow_nonfinite=False):
    value=struct.unpack('<'+FIELD_FORMATS[dtype],raw)[0]
    if allow_nonfinite and dtype in ('REAL', 'LREAL') and not math.isfinite(value):
        if dtype == 'REAL' and math.isnan(value):
            # Store the original sign and fraction in the host binary64 NaN.
            image = int.from_bytes(raw, 'little')
            sign = (image & 0x80000000) << 32
            fraction = (image & 0x007fffff) << 29
            value = struct.unpack('<d', (sign | 0x7ff0000000000000 | fraction).to_bytes(8, 'little'))[0]
        return value
    if dtype == 'REAL':
        return real(value)
    if dtype == 'LREAL' or dtype in TEMPORAL_TYPES:
        return coerce(value, dtype)
    return value


def read_packed_bool_byte(memory, key, group):
    value = missing = 0
    for bit, path in group.bits:
        state = memory.at(key, path, mutable=False)
        if state is None:
            missing |= 1 << bit
        elif type(state) is not bool:
            raise ModelError('Invalid packed BOOL value')
        elif state:
            value |= 1 << bit
    return value, missing


def packed_bool_writes(group, value, missing):
    for bit, path in group.bits:
        mask = 1 << bit
        yield path, None if missing & mask else bool(value & mask)


def copies_complete_slots(source, dest, size, source_count, dest_count):
    """Tell whether each copied slot can be written directly in forward order."""
    source_types = source.member_types[:source_count]
    dest_types = dest.member_types[:dest_count]
    source_offsets = source.member_offsets[:source_count]
    dest_offsets = dest.member_offsets[:dest_count]
    if 'BOOL' in source_types:
        if source.key != dest.key or source_types != dest_types or source_offsets != dest_offsets:
            return False
        end = (source_offsets[-1] + FIELD_SIZES[source_types[-1]] if source_offsets
               else sum(FIELD_SIZES[kind] for kind in source_types))
        return end <= size and all(
            not isinstance(source_path, PackedBoolByte)
            or {bit for bit, _ in source_path.bits} == {bit for bit, _ in dest_path.bits}
            for source_path, dest_path in zip(source.element_paths(source_count), dest.element_paths(dest_count)))
    if source_offsets or dest_offsets:
        return (bool(source_offsets) and source_types == dest_types
                and source_offsets == dest_offsets
                and source_offsets[-1] + FIELD_SIZES[source_types[-1]] <= size)
    if source.key == dest.key and source_types and source_types == dest_types:
        return sum(FIELD_SIZES[kind] for kind in source_types) <= size
    return (source.dtype == dest.dtype and all(kind == source.dtype for kind in source_types)
            and all(kind == dest.dtype for kind in dest_types))


def execute(engine, specification, *, forward_distance=0, check_destination=None):
    source, dest, size = specification
    engine.budget -= size
    if engine.budget < 0:
        raise ModelError('Numeric-copy byte budget exceeded')
    if not size:
        return

    source_count = source.count_for_bytes(size)
    dest_count = dest.count_for_bytes(size)
    if check_destination is not None:
        for path in dest.element_paths(dest_count):
            if isinstance(path, PackedBoolByte):
                for _, bit_path in path.bits:
                    check_destination(dest.key, bit_path)
            else:
                check_destination(dest.key, path)
    memory = engine.memory
    if isinstance(source.paths, range) and isinstance(dest.paths, range):
        start = source.paths.start
        target = dest.paths.start
        array = memory.at(source.key, (), mutable=False)
        distance = target - start
        if source.key == dest.key and 0 < distance < source_count:
            # A forward overlap reads its own writes after this initial seed.
            seed = array[start:target]
            repeats, remainder = divmod(source_count, distance)
            values = seed * repeats + seed[:remainder]
        else:
            values = array[start:start + source_count]
        memory.store_numeric_window(dest.key, target, values)
        return

    source_paths = source.element_paths(source_count)
    dest_paths = dest.element_paths(dest_count)

    if copies_complete_slots(source, dest, size, source_count, dest_count):
        # Matching complete cells retain forward overlap and logical unknowns.
        for source_path, dest_path in zip(source_paths, dest_paths):
            if isinstance(source_path, PackedBoolByte):
                value, missing = read_packed_bool_byte(memory, source.key, source_path)
                for path, state in packed_bool_writes(dest_path, value, missing):
                    memory.store(dest.key, path, state)
            else:
                memory.store(dest.key, dest_path, memory.at(source.key, source_path))
        return

    image_size = forward_distance if 0 < forward_distance < size else size
    if image_size < size:
        source_count = source.count_for_bytes(image_size)
        source_paths = source.element_paths(source_count)
    source_types = source.member_types[:source_count]
    raw = bytearray(image_size)
    # One mask per byte also preserves omitted bits within a packed BOOL group.
    omitted = bytearray(b'\xff' * image_size) if source.member_offsets else None
    offset = 0
    for index, (path, kind) in enumerate(zip(source_paths, source_types or repeat(source.dtype))):
        start = source.member_offsets[index] if source.member_offsets else offset
        offset = min(start + FIELD_SIZES[kind], image_size)
        width = offset - start
        if isinstance(path, PackedBoolByte):
            raw[start], missing = read_packed_bool_byte(memory, source.key, path)
            if missing and omitted is None:
                omitted = bytearray(image_size)
            if omitted is not None:
                omitted[start] = missing
            continue
        value = memory.at(source.key, path, mutable=False)
        if value is None:
            if omitted is None:
                omitted = bytearray(image_size)
            omitted[start:offset] = b'\xff' * width
        else:
            raw[start:offset] = encode(value, kind, allow_nonfinite=True)[:width]
            if source.member_offsets:
                omitted[start:offset] = bytes(width)
    if image_size < size:
        # Forward writes supply the bytes read again after the initial overlap distance.
        repeats, remainder = divmod(size, image_size)
        raw = raw * repeats + raw[:remainder]
        if omitted is not None:
            omitted = omitted * repeats + omitted[:remainder]
    store_numeric_bytes(memory, dest, raw, operation='numeric-copy', omitted=omitted)


def store_numeric_bytes(memory, dest, raw, *, operation, omitted=None):
    writes = []
    offset = 0
    for index, (path, kind) in enumerate(zip(dest.element_paths(), dest.member_types or repeat(dest.dtype))):
        start = dest.member_offsets[index] if dest.member_offsets else offset
        if start >= len(raw):
            break
        width = FIELD_SIZES[kind]
        chunk = raw[start:start + width]
        offset = start + len(chunk)
        if isinstance(path, PackedBoolByte):
            missing = omitted[start] if omitted is not None else 0
            writes.extend(packed_bool_writes(path, chunk[0], missing))
            continue
        if omitted is not None and omitted.count(0, start, offset) != len(chunk):
            if omitted.count(0xff, start, offset) != width:
                raise ModelError(f'{operation} cannot store omitted bytes in only part of a destination element')
            writes.append((path, None))
            continue
        if len(chunk) < width:
            try:
                chunk += encode(memory.at(dest.key, path), kind, allow_nonfinite=True)[len(chunk):]
            except ModelError as error:
                raise ModelError(f'Partial {operation} destination must be known') from error
        writes.append((path, decode(chunk, kind, allow_nonfinite=True)))
    for path, value in writes:
        memory.store(dest.key, path, value)


def write_effects(engine,op,scope):
    """Protect every written cell, conservatively for indirect/dynamic regions."""
    from . import aggregate_copy
    aggregate=aggregate_copy.write_effects(engine,op,scope)
    if aggregate is not None:return aggregate
    memory = engine.memory
    qualified = available(memory.project)
    if qualified:
        fixed_destination = static_reference(memory, op.args[1], scope, follow_aliases=True, follow_bindings=True)
        fixed_source = static_reference(memory, op.args[0], scope, follow_aliases=True, follow_bindings=True)
        try:
            immediate = block_literal(op.args[2])
        except ValueError:
            immediate = None
        if immediate == 0:
            return []
    count=read_length(engine,op.args[2],scope)
    # Indirect operands use structural placeholders during validation.
    spec = plan(engine, op, scope, count,
                defer_transfer_limit=qualified and not (fixed_source and fixed_destination))
    if spec is None:key,parts,_=memory.region(op.args[1],count,scope)
    else:
        _, dest, size = spec
        key, parts = dest.key, dest.element_paths(dest.count_for_bytes(size))
        if qualified and immediate is None and fixed_destination:
            # A runtime length cannot write past the destination region.
            dest = numeric_window(memory, op.args[1], scope, MAX_BYTES, writable=True, compact=True)
            size = dest.byte_size
            if fixed_source:
                source = numeric_window(memory, op.args[0], scope, MAX_BYTES, compact=True)
                size = min(size, source.byte_size)
            return [(dest.key, path) for path in dest.element_paths(dest.count_for_bytes(size))]
    if qualified:
        static = immediate is not None and fixed_destination
        if static and spec is not None and not fixed_source:
            # A live source can shorten the copy but cannot exceed the requested bytes.
            parts = dest.element_paths(dest.count_for_bytes(min(dest.byte_size, MAX_BYTES)))
    else:
        try:literal(op.args[2]);static=True
        except ValueError:static=False
        static = static and all(re.fullmatch(r'\s*\d+\s*(?:,\s*\d+\s*)*', indices)
                                for indices in re.findall(r'\[([^\]]*)\]', op.args[1]))
    if static:return [(key,p) for p in parts]
    key,parts,_,candidate=location(memory,op.args[1],scope,writable=True)
    boundary = candidate[0] if candidate else parts
    if qualified and not fixed_destination:
        # A structural placeholder can stand for any parent of the member array.
        boundary = boundary[:next((i for i, part in enumerate(boundary) if isinstance(part, int)), len(boundary))]
    return [(key, boundary)]


def description(project):
    return dict(profile='v35-5580-numeric-COP-CPS',instructions=['COP','CPS'],languages=['RLL','ST'],
                available=available(project), types=sorted(FORMATS),endianness='little',
                length='Destination element count, 0..100000; scalar SINT/INT/DINT tag or decimal/grouped radix DINT immediate',
                transfer='Minimum of requested bytes and remaining source/destination numeric-region bytes; at most 32768 bytes',
                partial='Preserve uncopied bytes in final destination element; its prior value must be known',
                boundaries='Scalar, member or array region; ladder operands in qualifying numeric UDTs use the aligned base-tag boundary',
                ladder_aoi_spans='Ladder byte windows clip separately to each bound AOI Local or InOut record or array.',
                nested_layout='If the enclosing layout is unsupported, a qualified nested record can exchange bytes at its own boundary. Numeric members can start within that nested layout.',
                temporal_record_fields='Qualified ladder UDT spans carry TIME32, TIME, LTIME, DT and LDT field bytes with exact tick range checks.',
                mixed_width_udt='Ladder copies span naturally aligned 8-, 16-, 32- and 64-bit numeric fields and whole numeric UDT elements, including documented padding',
                string_operands='Ladder byte copies include aligned standard and custom string layouts. Whole strings, LEN, DATA and other supported numeric members can start a base-tag span.',
                packed_bools='Scalar BOOLs, aligned BOOL member arrays and BIT mappings to hidden signed or unsigned integer hosts participate in ladder UDT byte spans with per-bit omissions',
                timer_counter_operands='Ladder byte copies span 12-byte TIMER and COUNTER records, including modeled status bits, PRE and ACC. Internal timer history is independent.',
                control_operands='Ladder byte copies span 12-byte CONTROL records, including EN through FD, LEN and POS.',
                wide_udt_base_record='Ladder LINT, ULINT and LREAL members in explicit 64-bit-only records use their declared byte images through the base-tag boundary',
                udt_base_record='Ladder DINT, UDINT and REAL members in explicit 32-bit-only records use their declared byte images through the base-tag boundary',
                dint_base_record='Ladder DINT operands in explicit DINT-only UDTs follow member declaration order and row-major record order to the source or destination base-tag boundary',
                overlap='Uniform same-type regions, matching complete padded slots and matching complete mixed-type or packed spans within the same base tag propagate forward; other byte windows capture the source before writing',
                unknowns='Source padding and omitted values supply unknown bytes. Entire unknown destination elements can be stored; partially unknown elements fault.',
                floating_images='REAL and LREAL byte copies preserve signed zero, infinities and NaN sign and payload bits, including partial destination patches',
                lreal='Eight-byte little-endian binary64 images; mixed numeric regions, partial bytes and logical same-type copies; no aggregate ABI or native synchronization claim',
                selection='Structural numeric preflight; false/prescan skip live lengths, indices and values; true retains actual region and byte checks',
                zero_length='Resolve live source/destination addresses without reading their numeric values',
                atomicity='Both execute inside one model instruction; no native task/I/O/remote-client synchronization claim',
                budget='One budget unit per actual transferred byte; whole-advance rollback on failure',
                native_runtime_parity=False,
                remaining=['Native aggregate/BOOL/string layouts and other cross-member/base-tag copying',
                           'Native faults/partial effects, scheduling/interruption and other controller profiles'])
