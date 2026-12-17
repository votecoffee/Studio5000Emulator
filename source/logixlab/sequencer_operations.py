"""Bounded DINT ladder sequencers with canonical table references and CONTROL."""
from . import bit_transfer, control_operations as controls
from .bitwise import masked_match, masked_merge
from .integer_math import CONTROLLERS, bit_value
from .model import (ArrayBoundsError, BlockExtentError, ModelError, NullInOutReferenceError,
                    UnknownArrayIndexError, UnknownBitIndexError, UnknownValueError)
from .numeric_copy import reference_inside_record

INSTRUCTIONS = frozenset(('SQI', 'SQO', 'SQL'))


class MemberRowExtentError(ArrayBoundsError):
    """SQL attempted to write past the selected array member."""


def starting_array(memory, ref, scope, *, writable=False, structural=False):
    previous=memory.structural
    try:
        if structural:memory.structural=True
        controls.check_start_indices(memory,ref,scope)
        key,parts,dtype=(memory.check_writable if writable else memory.resolve)(ref,scope)
        if dtype!='DINT' or any(isinstance(part,tuple) for part in parts):
            raise ModelError('Sequencer table must be a DINT array')
        value = memory.at(key, (), mutable=False)
        within_array = False
        for part in parts:
            within_array |= isinstance(value, list)
            value = value[part]
        if not isinstance(value, list) and not within_array:
            raise ModelError('Sequencer table must address an array')
        boundary = controls.require_aoi_array_start(
            memory, ref, scope, parts, value,
            'AOI sequencers require a selected element of a one-dimensional array',
        )
        memory.region(ref, 0, scope, within_binding=True)
        return key, parts, controls.array_member_path(parts, boundary=boundary)
    finally:memory.structural=previous


def validate(memory, op, scope):
    previous = memory.structural
    memory.structural = True
    try:_validate(memory, op, scope)
    finally:memory.structural = previous


def _validate(memory, op, scope):
    if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
        raise ModelError('Sequencers require the v35 ControlLogix 5580 software profile')
    a = op.args;control_index = 2 if op.name == 'SQL' else 3
    if a[control_index + 1:] != ['?', '?']:
        raise ModelError('Sequencer LEN/POS use neutral-text ?,? and saved CONTROL values')
    controls.control(memory, a[control_index], scope, mutable=False)
    key, parts, table_array = starting_array(memory, a[0], scope, writable=op.name == 'SQL', structural=True)
    ck, cp, _ = memory.resolve(a[control_index], scope)
    if ck == key and (parts[:len(cp)] == cp or cp[:len(parts)] == parts):
        raise ModelError('Sequencer table and CONTROL cannot overlap')
    bit_transfer.operand(memory, a[1], scope, radix=True)
    if op.name != 'SQL':
        width=bit_transfer.operand(memory,a[2],scope,destination=op.name=='SQO',radix=True)
        if op.name=='SQO' and width!=32:
            raise ModelError('SQO requires a scalar writable DINT destination')
        if op.name == 'SQO':
            output_address(memory, a[2], scope, a[0], key, table_array)


def output_address(memory, ref, scope, table_ref, table_key, table_array):
    key, parts, _ = memory.check_writable(ref, scope)
    if key == table_key and reference_inside_record(memory, scope, ref, parts, table_ref, table_array):
        raise ModelError('SQO destination must not share the selected table array storage')
    return key, parts


def _control_ref(op):
    return op.args[2 if op.name == 'SQL' else 3]


def prescan(memory, op, scope):
    if op.name == 'SQI':
        return
    selected = controls.prescan_control(memory, _control_ref(op), scope)
    if selected is None:
        return
    key, parts, obj = selected
    if obj['EN'] is not True:
        memory.store(key, parts + ['EN'], True)


def source_value(memory,ref,scope):
    """Keep signed narrow values and complete DINT immediate patterns."""
    return bit_value(bit_transfer.unsigned(memory, ref, scope, 32, radix=True), 'DINT')


def row_matches(memory, key, path, ref, scope, mask):
    try:
        row = memory.read(memory.address(key, path))
    except UnknownValueError:
        try:
            source_value(memory, ref, scope)
        except UnknownValueError:
            # Both operands may address the same omitted DINT.
            if memory.resolve(ref, scope) == (key, path, 'DINT'):
                return True
        raise
    if type(row) is not int:
        raise ModelError('Sequencer table row is unknown or not DINT')

    try:
        value = source_value(memory, ref, scope)
    except UnknownValueError:
        _, _, dtype = memory.resolve(ref, scope)
        # The sign bit and all of its extension bits must agree.
        sign_mask = mask & ~((1 << (bit_transfer.WIDTHS[dtype] - 1)) - 1)
        if (row & sign_mask) not in (0, sign_mask):
            return False
        raise
    return masked_match(row, mask, value)


def execute(memory, op, power, scope):
    if not power and op.name == 'SQI':
        return False
    try:
        validate(memory, op, scope)
    except NullInOutReferenceError:
        # Load-time validation checked the formal type and shape. The current
        # scan can skip an absent operand on a false rung or with a zero mask.
        pass
    key, parts, dtype = memory.check_writable(_control_ref(op), scope)
    obj = controls.control_at(memory, key, parts, dtype, mutable=False)
    if not power:
        if obj['EN'] is not False:
            memory.store(key, parts + ['EN'], False)
        return False

    # Apply changes at the captured address as operands are evaluated, so
    # indirect payload references can see the new position in this call.
    previous = {}

    def set_control(**fields):
        for field, value in fields.items():
            if obj[field] is not value:
                previous.setdefault(field, obj[field])
                memory.store(key, parts + [field], value)

    try:
        return _execute_powered(memory, op, scope, obj, set_control)
    except (ArrayBoundsError, NullInOutReferenceError, UnknownArrayIndexError, UnknownBitIndexError) as error:
        for field, value in previous.items():
            memory.store(key, parts + [field], value)
        if isinstance(error, MemberRowExtentError):
            set_control(ER=True)
        raise


def _execute_powered(memory, op, scope, obj, set_control):
    a = op.args;n = op.name
    length, position = controls.integer(obj, 'LEN'), controls.integer(obj, 'POS')
    if n == 'SQI':
        set_control(ER=False)
        if length <= 0 or not 0 <= position <= length:
            set_control(ER=True)
            return False
    else:
        set_control(DN=False)
        if length <= 0 or position < 0:
            set_control(EN=True, ER=True, DN=position == length)
            return True
        if not controls.flag(obj, 'EN'):
            set_control(EN=True, ER=False)
            position = position + 1 if position < length else 1
            set_control(POS=position)
        set_control(DN=position == length)
        if position > length:
            set_control(ER=True)
            return True
    # LEN counts cyclic rows 1..LEN; row zero is retained for startup.
    if length + 1 > controls.MAX_ELEMENTS:
        raise ModelError('Sequencer table exceeds the 4096-element software limit')
    _, _, table_array = starting_array(memory, a[0], scope, writable=n == 'SQL')
    try:
        key, paths, _ = memory.region(a[0], 1, scope, offset=position, within_binding=True)
    except BlockExtentError as error:
        if n == 'SQL':
            fault = MemberRowExtentError if table_array else ArrayBoundsError
            raise fault('SQL position exceeds the selected table boundary (Type 4 Code 20)') from error
        set_control(ER=True)
        return n == 'SQO'
    if n == 'SQL':
        try:
            value = source_value(memory, a[1], scope)
        except UnknownValueError:
            # A missing payload can be loaded; a missing subscript still faults.
            memory.resolve(a[1], scope)
            value = None
        memory.store(key, paths[0], value)
        return True
    width = bit_transfer.operand(memory, a[1], scope, radix=True)
    try:
        mask = bit_transfer.unsigned(memory, a[1], scope, width, radix=True)
    except UnknownValueError as error:
        # Every bit in the declared mask width could be selected.
        try:
            if n == 'SQO':
                output_address(memory, a[2], scope, a[0], key, table_array)
            matches = row_matches(memory, key, paths[0], a[2], scope, (1 << width) - 1)
        except ModelError:
            # A known zero mask would skip this operand altogether.
            raise error from None
        if matches:
            return True
        raise
    if not mask:return True
    if n == 'SQI':
        return row_matches(memory, key, paths[0], a[2], scope, mask)
    full_mask = mask == 0xffffffff
    try:
        source = memory.read(memory.address(key, paths[0]))
    except UnknownValueError:
        if not full_mask:
            raise
        source = None
    output_key, output_parts = output_address(memory, a[2], scope, a[0], key, table_array)
    if source is None:
        memory.store(output_key, output_parts, None)
        return True
    if type(source) is not int:
        raise ModelError('Sequencer table row is not DINT')
    old = 0 if full_mask else next(memory.read_cells(output_key, (output_parts,)))
    memory.store(output_key, output_parts, bit_value(masked_merge(source, mask, old), 'DINT'))
    return True


def description():
    return dict(instructions=sorted(INSTRUCTIONS), language='RLL', profile='v35-5580-DINT-tables',
                rows='Startup row zero; edge advances through 1..LEN then wraps to one',
                held_true='SQO rewrites masked output; SQL reloads current row; SQI compares without advancing',
                masks='SINT/INT/DINT zero-filled patterns and grouped 32-bit radix immediates',
                source_types=['SINT','INT','DINT'],destination_type='SQO requires DINT',
                sources='SQL/SQI scalar narrow integer tags, signed DINT literals or grouped 32-bit radix patterns; no FIFO REAL conversions',
                source_conversion='Preserve signed narrow numeric values in DINT; full radix patterns retain all bits; SQI retains signed-source masked comparison and masks retain declared zero-fill widths',
                source_selection='Structural types/shapes and immediate bounds; false/invalid-state paths skip live sources; SQI zero mask skips compared-source references',
                bounds='Check the reached row against the selected array/member. One-dimensional tables resolve that row directly. Maximum 4096 configured rows.',
                starting_references='Aliases and bounded indirect starts; no CONTROL.POS-dependent subscripts; false/invalid CONTROL calls do not consume live table indices',
                selection='Structural preflight for table, mask and payload references; false/invalid-state paths skip live mask/source/destination indices',
                output_storage='SQO can write a disjoint member of the table UDT. Powered calls check the selected output against the actual table array.',
                zero_mask='Row address checked first; zero mask skips row values and live compared-source/output references',
                omitted_values='SQL can load an omitted source; SQO can propagate an omitted row with a full DINT mask.',
                omitted_mask='SQI matches and SQO retains its output when the reached row agrees with every bit the omitted mask could select.',
                sqi_omitted_comparison='Matching address yields equality. A known row with conflicting selected sign bits cannot match an omitted signed narrow source.',
                control_selection='Runtime requires the actual CONTROL address. SQO/SQL set EN during prescan when the index is available. Held true calls consume live data without advancing again.',
                aoi='RLL bodies with one-dimensional InOut/local DINT arrays, including bound matrix rows; disjoint destinations allowed; existing Prescan/EnableInFalse/binding rollback rules',
                array_recovery='Reached subscripts and SQL row overruns can raise Type 4 Code 20. Original CONTROL fields are restored, with ER set for SQL member row overruns.',
                invalid_state='ER with data retained for modeled invalid CONTROL states and SQI/SQO row overruns',
                native_scan_parity=False, native_control_layout=False,
                remaining=['Wide/unsigned/floating payloads and broader table/result types', 'Broader AOI shapes/lifecycle and additional languages',
                           'Native faults/invalid-state parity and broader controller profiles'])
