"""Logical CONTROL state with bounded ladder shifts and typed FIFO/LIFO pairs.

No native CONTROL byte layout, fault record or unimplemented consumer is implied.
Length/position pseudo-operands use saved LEN/POS, never per-scan initialization.
"""
import re
from struct import iter_unpack

from .model import (ArrayBoundsError, BlockExtentError, CONTROL_STATUS_FLAGS, ModelError,
                    NullInOutReferenceError, UnknownArrayIndexError, UnknownBitIndexError, UnknownValueError,
                    coerce, literal, split_indices)
from .integer_math import CONTROLLERS, dint_radix
from .numeric_copy import reference_inside_record
from . import fifo_values

FLAGS = CONTROL_STATUS_FLAGS
INSTRUCTIONS = frozenset(('BSL', 'BSR', 'FFL', 'FFU', 'LFL', 'LFU'))
NUMERIC = frozenset(('SINT', 'INT', 'DINT', 'REAL'))
MAX_ELEMENTS = 4096
_SHIFT_RESET = dict(EN=False, DN=False, ER=False, POS=0)
_ADDRESS_ERRORS = (ArrayBoundsError, NullInOutReferenceError, UnknownArrayIndexError, UnknownBitIndexError)


def default():
    return dict(LEN=0, POS=0, **dict.fromkeys(FLAGS, False))


def control(memory, ref, scope, *, mutable=True):
    return control_at(memory, *memory.check_writable(ref, scope), mutable=mutable)


def control_at(memory, key, parts, dtype, *, mutable):
    if dtype != 'CONTROL':
        raise ModelError('A scalar writable CONTROL record is required')
    obj = memory.at(key, parts, mutable=mutable)
    if not isinstance(obj, dict) or set(obj) != set(default()):
        raise ModelError('A scalar writable CONTROL record is required')
    return obj


def integer(obj, name):
    value = obj[name]
    if type(value) is not int:
        raise ModelError('CONTROL.' + name + ' is unknown or not an integer')
    return coerce(value, 'DINT')


class ShiftExtentError(ArrayBoundsError):
    """The bit shift reached past the end of its array boundary."""


class QueueExtentError(ArrayBoundsError):
    """A FIFO or LIFO operation reached past its array boundary."""

    def __init__(self, message, *, set_error):
        super().__init__(message)
        self.set_error = set_error


class UnloadExtentError(QueueExtentError):
    """The configured unload length exceeds the selected array."""


class NegativeFileCursorError(ModelError):
    """A reached file instruction had negative CONTROL.LEN or POS."""


def nonnegative_file_cursor(obj, instruction):
    length, position = integer(obj, 'LEN'), integer(obj, 'POS')
    if length < 0 or position < 0:
        raise NegativeFileCursorError(instruction + ' requires nonnegative LEN/POS (Type 4 Code 21)')
    return length, position


def file_cursor(obj, instruction):
    length, position = nonnegative_file_cursor(obj, instruction)
    if position > length:
        raise ModelError(instruction + ' requires nonnegative LEN/POS with POS no greater than LEN')
    return length, position


def file_mode(text, instruction):
    """Read a FAL/FSC mode or a positive DINT batch size."""
    keyword = text.upper()
    if keyword == 'ALL':
        return None
    if keyword == 'INC':
        return 'INC'
    try:
        count = literal(text)
    except ValueError as error:
        count = dint_radix(text)
        if count is None:
            raise ModelError(f'{instruction} supports ALL, INC or a positive immediate numeric mode') from error
    if type(count) is not int or count <= 0:
        raise ModelError(f'{instruction} numeric mode must be a positive DINT immediate')
    return coerce(count, 'DINT')


def flag(obj, name):
    if type(obj[name]) is not bool:
        raise ModelError('CONTROL.' + name + ' is unknown or not BOOL')
    return obj[name]


def check_start_indices(memory, ref, scope, seen=()):
    """Opt-in guard for consumers whose CONTROL.POS already supplies an offset."""
    from .expressions import parse_subscript
    identity=(ref.lower(),scope.lower())
    if identity in seen or len(seen)>32:raise ModelError('Array reference cycle or nesting limit')
    seen=seen+(identity,);pos=0
    while pos<len(ref):
        start=ref.find('[',pos)
        if start<0:break
        end=start+1;depth=1
        while end<len(ref) and depth:
            if ref[end]=='[':depth+=1
            elif ref[end]==']':depth-=1
            end+=1
        if depth:raise ModelError('Unclosed array start subscript')
        for expr in split_indices(ref[start+1:end-1]):
            for name in parse_subscript(expr).refs:
                key,parts,_=memory.resolve(name,scope)
                if parts and parts[-1]=='POS' and memory.resolve(memory.address(key,parts[:-1]))[2]=='CONTROL':
                    raise ModelError('Array start must not use CONTROL.POS in a subscript')
                check_start_indices(memory,name,scope,seen)
        pos=end
    explicit=re.match(r'Program:(\w+)\.(.+)',ref,re.I)
    owner,local=explicit.groups() if explicit else (scope,ref)
    match=re.match(r'[A-Za-z_][\w:]*',local)
    if not match:raise ModelError('Invalid array start reference')
    name=match[0]
    if owner in memory.frames:
        binding=memory.frames[owner].get(name.lower())
        if binding:check_start_indices(memory,*binding,seen)
    else:
        tag=memory.project.tags.get(f'Program:{owner}.{name}'.lower()) or memory.project.tags.get(name.lower())
        if tag is not None and tag.alias:check_start_indices(memory,tag.alias,tag.scope,seen)


def static_array(memory, ref, scope, *, writable=True):
    # Static starting references keep .POS out of array subscripts. References
    # are re-resolved on each scan; the selected member remains the boundary.
    if not re.fullmatch(r'[A-Za-z_][\w:]*(?:\.[A-Za-z_]\w*|\[\d+(?:,\d+)*\])*', ref):
        raise ModelError('Shift/FIFO start requires a static array reference')
    if scope in memory.frames:
        raise ModelError('Shift/FIFO array bindings inside AOIs are not yet qualified')
    explicit = re.match(r'Program:(\w+)\.(.+)', ref, re.I)
    owner, local = explicit.groups() if explicit else (scope, ref)
    name = re.match(r'[A-Za-z_][\w:]*', local)[0]
    tag = memory.project.tags.get(f'Program:{owner}.{name}'.lower()) or memory.project.tags.get(name.lower())
    if tag is not None and tag.alias:
        raise ModelError('Alias starting arrays are not yet qualified for shifts/FIFO')
    key, parts, dtype = (memory.check_writable if writable else memory.resolve)(ref, scope)
    if not fifo_values.supported(memory,dtype):raise ModelError('Shift/FIFO operand requires a qualified numeric, string or explicit UDT array')
    value = memory.at(key, parts, mutable=False)
    if not isinstance(value, list) and not any(isinstance(memory.at(key, parts[:i], mutable=False), list)
                                             for i, part in enumerate(parts) if isinstance(part, int)):
        raise ModelError('Shift/FIFO operand must address an array')
    return key, parts, dtype


def require_aoi_array_start(memory, ref, scope, parts, value, message):
    """Require a one-dimensional element selection and return the minimum array path depth."""
    binding = memory.resolve_operand_binding(ref, scope)
    if binding is None:
        return 0
    boundary = len(binding[1])
    if (len(parts) <= boundary or not isinstance(parts[-1], int)
            or (len(parts) > boundary + 1 and isinstance(parts[-2], int))
            or isinstance(value, list)):
        raise ModelError(message)
    return boundary


def starting_array(memory, ref, scope, *, structural=False):
    """Extended starts are opt-in for shifts/queues; file consumers stay static."""
    aoi=scope in memory.frames
    explicit=re.match(r'Program:(\w+)\.(.+)',ref,re.I)
    owner,local=explicit.groups() if explicit else (scope,ref)
    match=re.match(r'[A-Za-z_][\w:]*',local)
    if not match:raise ModelError('Invalid shift/FIFO array reference')
    name=match[0]
    tag=memory.project.tags.get(f'Program:{owner}.{name}'.lower()) or memory.project.tags.get(name.lower())
    extended=aoi or not re.fullmatch(r'[A-Za-z_][\w:]*(?:\.[A-Za-z_]\w*|\[\d+(?:,\d+)*\])*',ref) or tag is not None and bool(tag.alias)
    if extended and (memory.project.version!='35' or memory.project.processor.upper() not in CONTROLLERS):
        raise ModelError('Alias/indirect shift/FIFO starts require the v35 ControlLogix 5580 profile')
    previous=memory.structural
    try:
        if structural:memory.structural=True
        if not extended:
            key, parts, dtype = static_array(memory, ref, scope)
            memory.region(ref, 0, scope)
            return key, parts, dtype, array_member_path(parts)
        key,parts,dtype=memory.check_writable(ref,scope)
        if not fifo_values.supported(memory,dtype):
            raise ModelError('Shift/FIFO operand requires a qualified numeric, string or explicit UDT array')
        if any(isinstance(part,tuple) for part in parts):raise ModelError('Shift/FIFO operand cannot be a bit')
        value=memory.at(key,parts,mutable=False)
        if not isinstance(value,list) and not any(isinstance(memory.at(key,parts[:i],mutable=False),list)
                                                for i,part in enumerate(parts) if isinstance(part,int)):
            raise ModelError('Shift/FIFO operand must address an array')
        boundary = require_aoi_array_start(
            memory, ref, scope, parts, value,
            'AOI shift/FIFO starts require a selected element of a one-dimensional array',
        )
        memory.region(ref, 0, scope, within_binding=True)
        return key, parts, dtype, array_member_path(parts, boundary=boundary)
    finally:memory.structural=previous


def array_region(memory, ref, count, scope, *, writable=True, references=False):
    if references:starting_array(memory,ref,scope)
    else:static_array(memory, ref, scope, writable=writable)
    _check_element_limit(count)
    return memory.region(ref, count, scope, within_binding=references)


def _check_element_limit(count):
    if not 0 <= count <= MAX_ELEMENTS:
        raise ModelError('Shift/FIFO operation exceeds the 4096-element software limit')


def scalar(memory, ref, scope, dtype, *, destination=False):
    if dtype in NUMERIC and memory.project.version == '35' and memory.project.processor.upper() in CONTROLLERS:
        fifo_values.numeric_type(memory,ref,scope,destination=destination)
        return
    if not destination:
        try:
            value = literal(ref)
        except ValueError:
            pass
        else:
            if dtype not in NUMERIC or type(value) not in (int, float) or isinstance(value, float) and dtype != 'REAL':
                raise ModelError('FIFO immediate must match its numeric element type')
            if type(value) is int:coerce(value, 'DINT')
            coerce(value, dtype)
            return
    key, parts, kind = (memory.check_writable if destination else memory.resolve)(ref, scope)
    value=memory.at(key,parts,mutable=False)
    if kind!=dtype or isinstance(value,list) or value is not None and isinstance(value,dict) is not fifo_values.aggregate(dtype):
        raise ModelError('FIFO requires one element with the exact matching declared numeric, string or UDT type')


def reset_preflight(memory, op, scope):
    if op.name != 'RES' or memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
        return False
    previous = memory.structural
    memory.structural = True
    try:
        if memory.resolve(op.args[0], scope)[2] != 'CONTROL':return False
        control(memory, op.args[0], scope, mutable=False)
    finally:memory.structural = previous
    return True


def validate(memory, op, scope):
    previous = memory.structural
    if memory.project.version == '35' and memory.project.processor.upper() in CONTROLLERS:
        memory.structural = True
    try:_validate(memory, op, scope)
    finally:memory.structural = previous


def _validate(memory, op, scope):
    n, a = op.name, op.args
    shift = n in ('BSL', 'BSR')
    ctrl = a[1] if shift else a[2]
    control(memory, ctrl, scope, mutable=False)
    if a[3:] != (['?'] if shift else ['?', '?']):
        raise ModelError('Use neutral-text ? pseudo-operands; CONTROL.LEN/POS hold saved values')
    array = a[1] if n in ('FFL', 'LFL') else a[0]
    key, parts, dtype, array_parts = starting_array(memory, array, scope, structural=True)
    ck, cp, _ = memory.resolve(ctrl, scope)
    if shift:
        if ck == key and (parts[:len(cp)] == cp or cp[:len(parts)] == parts):
            raise ModelError('Array and CONTROL storage cannot overlap')
        if dtype != 'DINT':raise ModelError('BSL/BSR requires a DINT array')
        check_shift_source(memory, op, scope, (ck, cp))
    else:
        if not fifo_values.supported(memory,dtype):raise ModelError('FIFO element type remains unqualified')
        array_address = key, array_parts
        control_address = ck, cp
        check_control_overlap(memory, op, scope, array, array_address, control_address, 'Array')
        unloading = n in ('FFU', 'LFU')
        scalar(memory, a[1] if unloading else a[0], scope, dtype, destination=unloading)
        if unloading:
            check_unload_destination(memory, op, scope, dtype, array_address, control_address)
        else:
            check_load_source(memory, op, scope, dtype, control_address)


def array_member_path(parts, *, boundary=0):
    end = len(parts)
    while end > boundary and isinstance(parts[end - 1], int):
        end -= 1
    return parts[:end]


def storage_overlaps(memory, scope, ref, address, other_ref, other_address):
    key, parts = address
    other_key, other_parts = other_address
    return key == other_key and (
        reference_inside_record(memory, scope, ref, parts, other_ref, other_parts)
        or reference_inside_record(memory, scope, other_ref, other_parts, ref, parts)
    )


def check_shift_source(memory, op, scope, control_address):
    ref = op.args[2]
    key, parts, dtype = memory.resolve(ref, scope)
    if dtype != 'BOOL':
        raise ModelError('BSL/BSR source must be a BOOL tag or integer bit')
    if storage_overlaps(memory, scope, ref, (key, parts), op.args[1], control_address):
        raise ModelError('Shift source must not overlap its CONTROL record')


def check_control_overlap(memory, op, scope, ref, address, control_address, operand):
    if storage_overlaps(memory, scope, ref, address, op.args[2], control_address):
        raise ModelError(f'{operand} and CONTROL storage cannot overlap')


def check_load_source(memory, op, scope, dtype, control_address):
    if fifo_values.aggregate(dtype):
        ref = op.args[0]
        key, parts, _ = memory.resolve(ref, scope)
        check_control_overlap(memory, op, scope, ref, (key, parts), control_address, 'Aggregate FIFO payload')


def check_unload_destination(memory, op, scope, dtype, array_address, control_address):
    source, dest = op.args[:2]
    key, parts, _ = memory.check_writable(dest, scope)
    address = key, parts
    if fifo_values.aggregate(dtype):
        check_control_overlap(memory, op, scope, dest, address, control_address, 'Aggregate FIFO payload')
    if key != array_address[0]:
        return
    qualified = memory.project.version == '35' and memory.project.processor.upper() in CONTROLLERS
    if ((not qualified and scope not in memory.frames)
            or storage_overlaps(memory, scope, dest, address, source, array_address)):
        raise ModelError(f'{op.name} destination must not share the selected queue array storage')


def _fifo_cursor(obj):
    return integer(obj, 'LEN'), integer(obj, 'POS')


def _fifo_status(length, position):
    return dict(DN=length <= 0 or position < 0 or position >= length,
                EM=length <= 0 or position <= 0)


def store_fields(memory, key, parts, obj, updates):
    """Journal changed fields at one resolved scalar CONTROL address."""
    for field, value in updates.items():
        if value is not obj[field]:
            memory.store(key, parts + [field], value)


def prescan_control(memory, ref, scope):
    """Select a CONTROL for prescan if its address is available."""
    try:
        key, parts, dtype = memory.check_writable(ref, scope)
    except UnknownValueError:
        if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
            raise
        # An omitted selector cannot identify a record to initialize.
        return None
    return key, parts, control_at(memory, key, parts, dtype, mutable=False)


def prescan(memory, op, scope):
    is_shift = op.name in ('BSL', 'BSR')
    selected = prescan_control(memory, op.args[1 if is_shift else 2], scope)
    if selected is None:
        return
    key, parts, obj = selected
    if is_shift:
        store_fields(memory, key, parts, obj, _SHIFT_RESET)
    else:
        latch = 'EN' if op.name in ('FFL', 'LFL') else 'EU'
        store_fields(memory, key, parts, obj, {latch: True})
        store_fields(memory, key, parts, obj, _fifo_status(*_fifo_cursor(obj)))


def reset(memory, ref, scope):
    key, parts, dtype = memory.check_writable(ref, scope)
    obj = control_at(memory, key, parts, dtype, mutable=False)
    updates = dict.fromkeys(FLAGS, False)
    updates['POS'] = 0
    store_fields(memory, key, parts, obj, updates)
    return key, tuple(parts)


def _transfer_region(memory, name, ref, count, scope, *, position=None):
    _, _, _, array_parts = starting_array(memory, ref, scope)
    _check_element_limit(count)
    qualified = memory.project.version == '35' and memory.project.processor.upper() in CONTROLLERS
    loading = name in ('FFL', 'LFL')
    try:
        if qualified and loading:
            key, paths, dtype = memory.region(ref, 1, scope, offset=position, within_binding=True)
        elif name == 'LFU' or (name == 'FFU' and position == 0):
            key, paths, dtype = memory.region(ref, int(position > 0), scope,
                                              offset=max(0, position - 1), minimum_extent=count, within_binding=True)
        else:
            key, paths, dtype = memory.region(ref, count, scope, within_binding=True)
            if loading:
                paths = paths[position:position + 1]
        return key, paths, dtype, array_parts
    except BlockExtentError as error:
        if not qualified:
            raise
        if name in ('BSL', 'BSR'):
            raise ShiftExtentError(f'{name} LEN exceeds the remaining array bits (Type 4 Code 20)') from error
        member = bool(array_parts)
        if loading:
            raise QueueExtentError(f'{name} load position exceeds the array boundary (Type 4 Code 20)',
                                   set_error=member) from error
        raise UnloadExtentError(f'{name} LEN exceeds the remaining array elements (Type 4 Code 20)',
                                set_error=name == 'LFU' or member) from error


def shift(memory, op, power, scope):
    key, parts, dtype = memory.check_writable(op.args[1], scope)
    obj = control_at(memory, key, parts, dtype, mutable=False)
    if not power:
        store_fields(memory, key, parts, obj, _SHIFT_RESET)
        return False
    if flag(obj, 'EN'):
        return True
    length = integer(obj, 'LEN')
    previous = obj.copy()
    store_fields(memory, key, parts, obj, dict.fromkeys(FLAGS, False) | {'EN': True})
    if length < 0:
        store_fields(memory, key, parts, obj, {'ER': True})
        return True
    try:
        unloaded = _shift_words(memory, op, scope, length, (key, parts))
    except _ADDRESS_ERRORS as error:
        if isinstance(error, ShiftExtentError):
            previous['ER'] = True
        store_fields(memory, key, parts, obj, previous)
        raise
    store_fields(memory, key, parts, obj, dict(DN=True, POS=length, UL=unloaded))
    return True


def _shift_words(memory, op, scope, length, control_address):
    a = op.args
    if length:
        count = (length + 31) // 32
        key, paths, _, _ = _transfer_region(memory, op.name, a[0], count, scope)
    check_shift_source(memory, op, scope, control_address)
    source = memory.read(a[2], scope)
    if type(source) is not bool:raise ModelError('Shift source bit is unknown or not BOOL')
    if length == 0:
        return source
    words = list(memory.read_cells(key, paths))
    if any(type(word) is not int for word in words):raise ModelError('Shift requires known DINT array words')
    image = b''.join((word & 0xffffffff).to_bytes(4, 'little') for word in words)
    bits = int.from_bytes(image, 'little')
    mask = (1 << length) - 1
    if op.name == 'BSL':
        unloaded = bool(bits & (1 << (length - 1)))
        selected = ((bits << 1) | int(source)) & mask
    else:
        unloaded = bool(bits & 1)
        selected = ((bits & mask) >> 1) | (int(source) << (length - 1))
    result = (bits & ~mask) | selected
    shifted = iter_unpack('<i', result.to_bytes(len(image), 'little'))
    for path, (word,) in zip(paths, shifted, strict=True):
        memory.store(key, path, word)
    return unloaded


def _unload(memory, op, scope, paths, dtype, array_address, control_address):
    key, _ = array_address
    # The destination index can read the queue after it moves. Retain the
    # original elements during validation so an address error can restore them.
    previous, values = fifo_values.capture_slots(memory, key, paths, dtype)
    omitted_source = memory.address(key, paths[0]) if dtype == 'REAL' and values[0] is None else None
    for path,value in zip(paths,values[1:]+[fifo_values.zero(memory,dtype)]):
        memory.store(key,path,value)
    try:
        check_unload_destination(memory, op, scope, dtype, array_address, control_address)
        fifo_values.write(memory, op.args[1], scope, dtype, values[0], omitted_source=omitted_source)
    except _ADDRESS_ERRORS:
        for path,value in zip(paths,previous):
            memory.store(key,path,value)
        raise


def fifo(memory, op, power, scope):
    key, parts, dtype = memory.check_writable(op.args[2], scope)
    previous = control_at(memory, key, parts, dtype, mutable=False)
    length, position = _fifo_cursor(previous)
    status = _fifo_status(length, position)
    loading = op.name in ('FFL', 'LFL')
    latch = 'EN' if loading else 'EU'
    if not power:
        status[latch] = False
        store_fields(memory, key, parts, previous, status)
        return False
    if flag(previous, latch):
        store_fields(memory, key, parts, previous, status)
        return True
    status[latch] = True
    if length <= 0 or position < 0 or (loading and position == length):
        store_fields(memory, key, parts, previous, status)
        return True
    if position > length:
        raise ModelError('FIFO POS beyond LEN is outside the qualified runtime profile')

    # Keep a detached pre-instruction record for recovery. The live record
    # exposes the latch to indirect operands and can receive payload writes.
    memory.store(key, parts, previous | status)
    current = memory.at(key, parts, mutable=False)
    try:
        _fifo_transfer(memory, op, scope, current, length, position, loading, (key, parts))
    except _ADDRESS_ERRORS as error:
        current.update(previous)
        if isinstance(error, QueueExtentError) and error.set_error:
            current['ER'] = True
        raise
    return True


def _fifo_transfer(memory, op, scope, obj, length, position, loading, control_address):
    a = op.args
    array = a[1] if loading else a[0]
    key, paths, dtype, array_parts = _transfer_region(memory, op.name, array, length, scope, position=position)
    array_address = key, array_parts
    check_control_overlap(memory, op, scope, array, array_address, control_address, 'Array')
    if loading:
        check_load_source(memory, op, scope, dtype, control_address)
        source = fifo_values.read(memory,a[0],scope,dtype)
        memory.store(key, paths[0], source)
        obj['POS'] += 1
    elif position == 0:
        check_unload_destination(memory, op, scope, dtype, array_address, control_address)
        fifo_values.write(memory,a[1],scope,dtype,fifo_values.zero(memory,dtype))
    else:
        _unload(memory, op, scope, paths, dtype, array_address, control_address)
        obj['POS'] -= 1
    obj.update(_fifo_status(*_fifo_cursor(obj)))


def execute(memory, op, power, scope):
    try:
        validate(memory, op, scope)
    except NullInOutReferenceError:
        # Load-time validation checked the formal type and shape. The current
        # scan resolves the absent address only if the instruction needs it.
        pass
    if op.name in ('BSL', 'BSR'):
        return shift(memory, op, power, scope)
    return fifo(memory, op, power, scope)


def description():
    return dict(instructions=sorted(INSTRUCTIONS), language='RLL', control_fields=['LEN', 'POS', *FLAGS],
                shifts='DINT arrays, rising EN, low-to-high word order, partial last word preserved',
                shift_source_storage='Indirect BSL/BSR source bits may use a separate CONTROL element. A reached source cannot overlap the active CONTROL.',
                shift_extent='v35 5580 BSL/BSR array and member overruns set ER for Type 4 Code 20 recovery',
                unload_extent='v35 5580 FFU/LFU array and member overruns raise Type 4 Code 20. LFU and member FFU overruns set ER.',
                fifo='SINT/INT/DINT/REAL plus qualified v35 5580 mixed numeric payloads and matching TIMER/COUNTER/CONTROL/PID, strings and explicit UDTs; rising EN/EU, saved LEN/POS, selected-member bounds',
                numeric_conversions='v35 5580 RLL FFL/FFU/LFL/LFU: signed integer extension, low-bit narrowing, float32 REAL and nearest-even rounding. SINT/INT keep the low bits of a rounded DINT-range REAL payload.',
                numeric_selection='Bounded DINT/finite REAL load immediates; structural payload preflight, lazy edge reads, complete unknown writes and whole-advance rollback',
                fifo_shift='v35 5580 FFU shifts omitted integer and REAL slots as unknown through the configured window.',
                omitted_queue_payloads='Matching REAL loads and unloads preserve omitted values. Loads between integer and REAL types and REAL-to-integer unloads require known values. Integer unloads retain omitted values.',
                real_queue_images='Matching REAL loads, shifts and unloads preserve signed zeros, infinities and NaN payloads.',
                unload_storage='v35 5580 FFU/LFU can write a disjoint record member. Live overlap with the selected array faults.',
                queue_control_storage='Queue array, aggregate payload and active CONTROL can share a parent tag through disjoint members. Reached addresses are checked against the selected CONTROL.',
                fifo_empty='Empty unload checks the configured LEN without building slot paths and writes a typed zero element once per qualified rising edge',
                load_position='v35 5580 FFL/LFL check start + POS on the load edge. A reached missing slot raises Type 4 Code 20 and sets ER if it exceeds a member boundary.',
                aggregate_values='Whole logical basic records/strings/UDTs including backing bytes; unknown represented fields remain unknown; no private instruction histories or native byte-layout claim',
                basic_record_payloads=['TIMER','COUNTER','CONTROL'],
                pid_payloads=dict(types=['PID'],nested_udts=True,
                    fields='CTL, modeled REAL fields and DATA[17]; represented unknowns are preserved',
                    history='Only public fields move; private solver history stays at its canonical destination until ordinary INI/Run initialization',
                    clearing='Vacated slots and empty unload results receive a typed zero PID; configure before an enabled PID calculation',
                    native_runtime_parity=False),
                udt_scalar_fields=['BOOL','SINT','INT','DINT','LINT','USINT','UINT','UDINT','ULINT','REAL','LREAL','TIME32','TIME','LTIME','DT','LDT'],
                lifo='LFL writes current POS then increments. LFU checks the configured LEN, resolves only the reached slot at POS-1, and pops and zeroes it without shifting other elements.',
                starting_references='v35 5580 shifts/FIFO/LIFO accept aliases and bounded indirect array starts; resolved on a data-moving edge',
                skipped_references='v35 5580 structural preflight; false/latched calls skip live array starts and payload indices until needed',
                array_recovery='Whole-project Type 4 Code 20 covers reached subscripts and v35 5580 shift/queue array extents. Queue recovery restores CONTROL and queue data, with ER set for member extent faults and LFU length overruns.',
                reset_selection='v35 5580 CONTROL RES skips live indices on false/prescan; true establishes POS/flags, retains LEN and clears modeled incremental progress',
                lifecycle='v35 5580 shift/queue prescan skips absent CONTROL indices. Selected queue controls still require LEN/POS, and normal scans resolve the live CONTROL.',
                aoi_arrays='v35 5580 RLL: selected elements in one-dimensional exact-type InOut arrays or represented local arrays; bound matrix rows and disjoint instance members permitted',
                max_elements=MAX_ELEMENTS, native_control_layout=False, native_fault_classification=False,
                remaining=['FIFO scalar wide/unsigned types, native overflow conversions and broader predefined/AOI records', 'Remaining FIFO/LIFO/sequencer forms and file consumers',
                           'Broader AOI array shapes/lifecycle and indirect/alias starts for separate file/sequencer consumers', 'Native invalid-state and scan parity'])
