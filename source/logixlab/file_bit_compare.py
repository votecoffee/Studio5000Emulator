"""Bounded DINT ladder FBC/DDT with separate compare and result controls."""
from functools import partial

from . import control_operations as controls
from .bit_transfer import unsigned
from .integer_math import CONTROLLERS, bit_value
from .model import (
    ArrayBoundsError, ModelError, NullInOutReferenceError,
    UnknownArrayIndexError, UnknownBitIndexError, UnknownValueError,
)
from .numeric_copy import logical_paths, prefix, static_reference

INSTRUCTIONS = frozenset(('FBC', 'DDT'))
MAX_BITS = 4096


class CompareExtentError(ArrayBoundsError):
    """An array extent fault that sets the compare CONTROL.ER."""


def region(memory, ref, count, scope, *, writable=False, structural=False):
    previous=memory.structural
    try:
        if structural:memory.structural=True
        controls.check_start_indices(memory,ref,scope)
        key,parts,dtype=(memory.check_writable if writable else memory.resolve)(ref,scope)
        if dtype!='DINT' or any(isinstance(part,tuple) for part in parts):
            raise ModelError('FBC/DDT arrays require DINT elements')
        if scope in memory.frames:
            value = memory.at(key, parts, mutable=False)
            controls.require_aoi_array_start(
                memory, ref, scope, parts, value,
                'AOI FBC/DDT require selected elements of one-dimensional arrays',
            )
            boundary = parts[:-1]
            array = memory.at(key, boundary, mutable=False)
            paths = logical_paths(parts, (boundary, array), count)
            return key, paths, (key, boundary)

        value=memory.at(key, (), mutable=False);boundary=None
        for i,part in enumerate(parts):
            if isinstance(value,list) and (i==0 or not isinstance(parts[i-1],int)):boundary=parts[:i]
            value=value[part]
        if isinstance(value,list) and boundary is None:boundary=parts
        if boundary is None:raise ModelError('FBC/DDT operand must address an array')
        _, paths, _ = prefix(memory, ref, scope, count)
        return key,paths,(key,boundary)
    finally:memory.structural=previous


def overlaps(left, right):
    return left[0]==right[0] and (left[1][:len(right[1])]==right[1] or right[1][:len(left[1])]==left[1])


def control_addresses(memory, op, scope):
    return [(key,parts) for key,parts,_ in (memory.resolve(op.args[i],scope) for i in (3,6))]


def check_control_roles(arrays, control_paths):
    shared_controls = len(control_paths) == 2 and overlaps(*control_paths)
    if shared_controls or any(overlaps(control, array) for control in control_paths for array in arrays.values()):
        raise ModelError('FBC/DDT controls require distinct storage disjoint from data arrays')


def require_disjoint_windows(left_key, left_paths, right_key, right_paths):
    if left_key != right_key:
        return
    occupied = {tuple(path) for path in left_paths}
    if any(tuple(path) in occupied for path in right_paths):
        raise ModelError('FBC/DDT writable operands require disjoint DINT windows')


def _validate_controls(memory, op, scope, *, preflight):
    addresses = []
    in_aoi_preflight = preflight and scope in memory.frames
    for ref in (op.args[3], op.args[6]):
        # Indirect InOut arguments and copied input indices can change at the call.
        if not in_aoi_preflight or static_reference(
            memory, ref, scope, follow_aliases=True, follow_bindings=True,
        ):
            try:
                key, parts, dtype = memory.check_writable(ref, scope)
            except (ArrayBoundsError, UnknownValueError):
                if not preflight:
                    raise
            else:
                controls.control_at(memory, key, parts, dtype, mutable=False)
                addresses.append((key, parts))
                continue

        # Check writable storage without using a placeholder address for overlap.
        previous = memory.structural, memory.structural_constant_indices
        try:
            memory.structural = memory.structural_constant_indices = True
            controls.control(memory, ref, scope, mutable=False)
        finally:
            memory.structural, memory.structural_constant_indices = previous
    return addresses


def validate(memory, op, scope, *, preflight=False):
    if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
        raise ModelError('FBC/DDT require the v35 ControlLogix 5580 software profile')
    a = op.args
    if a[4:6] != ['?', '?'] or a[7:] != ['?', '?']:
        raise ModelError('FBC/DDT LEN/POS use neutral-text ?,? and saved CONTROL values')
    control_paths = _validate_controls(memory, op, scope, preflight=preflight)
    arrays = {}
    for name, index, writable in (('source', 0, False), ('reference', 1, op.name == 'DDT'), ('result', 2, True)):
        try:
            arrays[name] = region(memory, a[index], 0, scope, writable=writable, structural=True)[2]
        except NullInOutReferenceError:
            # Runtime reaches the source and reference when comparing, and
            # reaches the result only at the first mismatch.
            if preflight:
                raise
    check_control_roles(arrays, control_paths)


def _control_writer(memory, key, parts, record):
    return record, partial(controls.store_fields, memory, key, parts, record)


def _selected_control(memory, ref, scope):
    key, parts, dtype = memory.check_writable(ref, scope)
    record = controls.control_at(memory, key, parts, dtype, mutable=False)
    return _control_writer(memory, key, parts, record)


def _reset_controls(compare_control, result_control):
    compare, update_compare = compare_control
    result, update_result = result_control
    if compare is result:
        raise ModelError('FBC/DDT controls require distinct storage disjoint from data arrays')
    update_compare(dict(EN=False, FD=False))
    if controls.flag(compare, 'DN'):
        update_compare(dict(DN=False, POS=0))
        update_result(dict(DN=False, POS=0))


def prescan(memory, op, scope):
    compare = controls.prescan_control(memory, op.args[3], scope)
    if compare is None:
        return
    result = controls.prescan_control(memory, op.args[6], scope)
    if result is None or (scope in memory.frames and compare[:2] == result[:2]):
        return
    _reset_controls(_control_writer(memory, *compare), _control_writer(memory, *result))


def execute(engine, op, power, scope):
    memory = engine.memory;validate(memory, op, scope)
    if not power:
        _reset_controls(_selected_control(memory, op.args[3], scope),
                        _selected_control(memory, op.args[6], scope))
        return False
    compare, update_compare = _selected_control(memory, op.args[3], scope)
    if controls.flag(compare, 'EN'):return True
    saved_controls = [(update_compare, compare.copy())]
    writes = {}

    def store(key, path, value):
        writes.setdefault((key, tuple(path)), memory.at(key, path, mutable=False))
        memory.store(key, path, value)

    try:
        return _compare_bits(engine, op, scope, compare, update_compare, saved_controls, store)
    except (ArrayBoundsError, NullInOutReferenceError, UnknownArrayIndexError, UnknownBitIndexError) as error:
        for (key, path), value in writes.items():
            memory.store(key, path, value)
        for update, previous in saved_controls:
            update(previous)
        if isinstance(error, CompareExtentError):
            update_compare({'ER': True})
        raise


def _compare_bits(engine, op, scope, compare, update_compare, saved_controls, store):
    memory, a = engine.memory, op.args
    update_compare({'EN': True})
    if controls.flag(compare, 'DN'):return True
    update_compare(dict(ER=False, FD=False))
    length, position = controls.integer(compare, 'LEN'), controls.integer(compare, 'POS')
    if length <= 0 or position < 0:
        update_compare({'ER': True})
        return True
    if length > MAX_BITS:raise ModelError('FBC/DDT exceed the 4096-bit software limit')
    words = (length + 31) // 32
    sk, sources, source_path = region(memory, a[0], words, scope)
    rk, references, reference_path = region(memory, a[1], words, scope, writable=op.name == 'DDT')
    arrays=dict(source=source_path,reference=reference_path)
    available_words = min(len(sources), len(references))
    control_paths = control_addresses(memory, op, scope)
    check_control_roles(arrays, control_paths)
    if position >= length:
        update_compare(dict(POS=length, DN=True))
        return True
    if op.name == 'DDT':
        require_disjoint_windows(sk, sources, rk, references)
    result, update_result = _selected_control(memory, a[6], scope)
    saved_controls.append((update_result, result.copy()))
    initial_compare_position, initial_result_position = position, result['POS']
    destinations=None
    current_word = -1
    differences = reference = 0
    while position < length:
        engine.budget -= 1
        if engine.budget < 0:raise ModelError('FBC/DDT instruction budget exceeded')
        word, bit = divmod(position, 32)
        if word != current_word:
            if word >= available_words:
                operand = 'source' if word >= len(sources) else 'reference'
                raise CompareExtentError(f'{op.name} {operand} bit exceeds the selected array boundary (Type 4 Code 20)')
            if sk == rk and sources[word] == references[word]:
                # FBC can share a read-only word. DDT checks disjoint roles first.
                differences = 0
            else:
                source = unsigned(memory, memory.address(sk, sources[word]), '', 32)
                reference = unsigned(memory, memory.address(rk, references[word]), '', 32)
                differences = source ^ reference
            current_word = word
        bit_mask = 1 << bit
        if differences & bit_mask:
            # Input words are already addressed. Publish the cursor before
            # any reached result checks or result-address selection.
            update_compare(dict(POS=position, FD=True))
            if controls.flag(result, 'DN'):
                update_result(dict(DN=False, POS=0))
            offset = controls.integer(result, 'POS')
            if offset < 0 or (capacity := controls.integer(result, 'LEN')) <= 0:
                # The status flags survive, while data and the saved cursors stay intact.
                update_compare(dict(ER=True, POS=initial_compare_position))
                update_result({'POS': initial_result_position})
                return True
            if destinations is None:
                if capacity > controls.MAX_ELEMENTS:
                    raise ModelError('FBC/DDT result LEN exceeds the 4096-element software limit')
                # Freeze the result start before any writes. Include the first
                # slot even past LEN, plus the slots needed after wrapping.
                dk, destinations, result_path = region(memory, a[2], max(capacity, offset + 1), scope, writable=True)
                check_control_roles(dict(arrays, result=result_path), control_paths)
                require_disjoint_windows(sk, sources, dk, destinations)
                require_disjoint_windows(rk, references, dk, destinations)
            if offset >= len(destinations):
                fault = CompareExtentError if result_path[1] else ArrayBoundsError
                raise fault(f'{op.name} result position exceeds the selected array boundary (Type 4 Code 20)')
            if op.name == 'DDT':
                reference ^= bit_mask
                store(rk, references[word], bit_value(reference, 'DINT'))
            store(dk, destinations[offset], position)
            offset += 1
            update_result(dict(POS=offset, DN=True) if offset >= capacity else {'POS': offset})
            position += 1
            update_compare({'POS': position})
            if controls.flag(compare, 'IN'):
                if position >= length:
                    update_compare({'DN': True})
                return True
        else:
            position += 1
    update_compare(dict(POS=position, DN=True))
    return True


def description():
    return dict(profile='v35-5580-DINT-bit-diagnostics', language='RLL', instructions=sorted(INSTRUCTIONS),
                modes='Compare.IN false: all mismatches; true: stop after one mismatch per enable edge',
                positions='Compare LEN/POS count bits; Result LEN/POS count DINT entries; LSB first',
                fbc='Record mismatching bit offsets; source and reference unchanged',
                ddt='Record offsets and update only mismatching reference bits',
                result='Write at a physically valid POS even at or past LEN; increment POS, set DN at capacity, and wrap on the next mismatch',
                false_prescan='Clear compare EN/FD; when compare DN was set, reset both positions and done bits',
                control_selection='AOI preflight checks indirect CONTROL storage and defers address overlap checks to execution. Built-in prescan leaves both controls untouched if a selection is unavailable or the AOI selections coincide.',
                max_bits=MAX_BITS, max_result_entries=controls.MAX_ELEMENTS,
                array_recovery='Type 4 Code 20 restores both CONTROL records and data writes. Input extent and result member extent faults set compare ER before the handler.',
                invalid_state='Compare or reached result LEN<=0 or POS<0 sets compare ER and preserves data/cursors; unknowns and resource limits roll back the advance',
                starting_references='Aliases and bounded indirect starts; structural preflight; false/held/done/invalid compare calls skip live indices; no CONTROL.POS-dependent starts',
                sampling='Read each reached DINT word once per comparison call. FBC matches identical word addresses without reading values. Charge each compared bit and sample the result start on the first mismatch before writes.',
                storage='Live disjoint DINT windows may share an array member. DDT source and reference must be disjoint, and the reached result window must be disjoint from both inputs. CONTROL records must use distinct storage.',
                aoi='RLL bodies with one-dimensional DINT InOut/local arrays, including bound matrix rows, with selected element starts; authored Prescan restores both controls on a reached omitted index and skips the invocation tail',
                native_runtime_parity=False,
                remaining=['Broader AOI shapes/lifecycle and additional languages', 'Overlapping writable roles and native address-sampling parity',
                           'Other controller profiles and complete native cursor/status/fault/partial-write parity'])
