"""Bounded dimension-wise AVE/STD with logical CONTROL and typed results."""
import math

from . import control_operations as controls
from .integer_math import CONTROLLERS, NARROW_RESULT_TYPES, dint_radix, integer_bounds
from .model import ArrayBoundsError, INT_BITS, ModelError, NullInOutReferenceError, UnknownValueError, coerce, literal
from .numeric_copy import reference_inside_record
from .numeric_storage import round_real_to_narrow_signed
from .real_math import real

INSTRUCTIONS = frozenset(('AVE', 'STD'))


class SortMemberExtentError(ArrayBoundsError):
    """A sort window extends past the selected array member."""


class StatisticsExtentError(ModelError):
    """A valid start whose requested window extends past the selected dimension."""
    def __init__(self, instruction, key, prefix, position):
        super().__init__(f'{instruction} exceeds the selected dimension/member boundary')
        self.key = key
        self.prefix = list(prefix)
        self.position = position


def region(memory, op, scope, count=0, *, writable=False, structural=False, references=False):
    """Resolve a region. A None count requests the largest valid window."""
    if count is not None and (type(count) is not int or not 0 <= count <= controls.MAX_ELEMENTS):
        raise ModelError('Statistics exceed the 4096-element software limit')
    previous=memory.structural
    try:
        if structural:memory.structural=True
        return selected_region(memory,op,scope,count,writable=writable,references=references)
    finally:memory.structural=previous


def selected_region(memory, op, scope, count, *, writable, references):
    source = op.args[0]
    if references:
        controls.check_start_indices(memory, source, scope)
    else:
        controls.static_array(memory, source, scope, writable=writable)
    resolve = memory.check_writable if writable else memory.resolve
    key, parts, dtype = resolve(source, scope)
    if dtype not in controls.NUMERIC:
        raise ModelError('Statistics sources require SINT/INT/DINT/REAL arrays')

    binding = memory.resolve_operand_binding(source, scope)
    boundary = len(binding[1]) if binding is not None else 0
    split = len(parts)
    while split > boundary and isinstance(parts[split - 1], int):
        split -= 1
    if split == len(parts) or isinstance(memory.at(key, parts, mutable=False), list):
        raise ModelError('Statistics require a fully subscripted numeric array element')
    prefix, indices = parts[:split], parts[split:]
    shape = []
    value = memory.at(key, prefix, mutable=False)
    while isinstance(value, list):
        if not value:raise ModelError('Statistics require nonempty array dimensions')
        shape.append(len(value));value = value[0]
    if len(shape) != len(indices) or not 1 <= len(shape) <= 3:
        raise ModelError('Statistics require one to three explicit array subscripts')
    dimension = dint_radix(op.args[1])
    if dimension is None:
        try:dimension = literal(op.args[1])
        except ValueError as error:raise ModelError('Statistics dimension must be immediate 0, 1 or 2') from error
    if type(dimension) is not int or not 0 <= dimension < len(shape):
        raise ModelError('Statistics dimension must select a declared array dimension')
    available = shape[dimension] - indices[dimension]
    if count is None:
        count = min(available, controls.MAX_ELEMENTS)
    if count > available:
        if op.name == 'SRT':
            fault = SortMemberExtentError if prefix else ArrayBoundsError
            raise fault('SRT LEN exceeds the selected dimension/member boundary (Type 4 Code 20)')
        if op.name in INSTRUCTIONS:
            raise StatisticsExtentError(op.name, key, prefix, available)
        raise ModelError('Statistics exceed the selected dimension/member boundary')
    paths = []
    for offset in range(count):
        current = list(indices);current[dimension] += offset;paths.append(prefix + current)
    return key, paths, prefix, dtype


def validate(memory, op, scope):
    previous = memory.structural
    memory.structural = True
    try:_validate(memory, op, scope)
    finally:memory.structural = previous


def _validate(memory, op, scope):
    if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
        raise ModelError('Array statistics require the v35 ControlLogix 5580 software profile')
    if op.args[4:] != ['?', '?']:
        raise ModelError('Statistics LEN/POS use neutral-text ?,? and saved CONTROL values')
    controls.control(memory, op.args[3], scope, mutable=False)
    key, _, prefix, _ = region(memory, op, scope, structural=True, references=True)
    destination(memory,op,scope,key,prefix)


def destination(memory, op, scope, key, prefix):
    dk, dp, dtype = memory.check_writable(op.args[2], scope)
    allowed = controls.NUMERIC if op.name == 'AVE' else {'REAL'}
    if dtype not in allowed or isinstance(memory.at(dk, dp, mutable=False), (list, dict)):
        raise ModelError(op.name + ' requires a scalar ' + ('SINT/INT/DINT/REAL' if op.name == 'AVE' else 'REAL') + ' destination')
    if dk == key and reference_inside_record(memory, scope, op.args[2], dp, op.args[0], prefix):
        raise ModelError('Statistics destination must not overlap the source array')
    ck, cp, _ = memory.resolve(op.args[3], scope)
    if dk == ck and reference_inside_record(memory, scope, op.args[2], dp, op.args[3], cp):
        raise ModelError('Statistics destination must not overlap its CONTROL record')
    return dtype


def prescan(memory, op, scope):
    selected = controls.prescan_control(memory, op.args[3], scope)
    if selected is None:
        return
    key, parts, obj = selected
    updates = dict(EN=False, DN=False)
    if op.name == 'STD':
        updates['ER'] = False
    elif not controls.flag(obj, 'ER'):
        updates = dict.fromkeys(controls.FLAGS, False)
    controls.store_fields(memory, key, parts, obj, updates)


def average(values):
    """Converted finite samples; return a float32 mean or overflow offset."""
    position = 0
    try:
        total = 0.0
        for position, value in enumerate(values):total = real(total + value)
        return real(total / len(values)), None
    except ModelError:
        return None, position


def average_with_omitted_integers(memory, key, paths, source_type, result_type):
    values = [memory.at(key, path, mutable=False) for path in paths]
    # Float32 accumulation in the same order and integer rounding are monotone.
    # All missing samples can vary independently between these two completions.
    bounds = []
    try:
        for limit in integer_bounds(source_type):
            result, overflow_position = average([real(limit if value is None else value) for value in values])
            if overflow_position is not None:
                return None
            bounds.append(coerce(result, result_type))
    except ModelError:
        return None
    low, high = bounds
    return low if low == high else None


def standard_deviation(values):
    """Converted finite samples; return a float32 result or overflow offset."""
    mean, position = average(values)
    if position is not None:return None, position
    position = 0
    try:
        total = 0.0
        for position, value in enumerate(values):
            delta = real(value - mean)
            total = real(total + real(delta * delta))
        result = real(math.sqrt(real(total / (len(values) - 1))))
    except ModelError:
        # Only arithmetic on already converted samples occurs in this block.
        # Unknown values and invalid operands keep their normal fault paths.
        return None, position
    return result, None


def execute(memory, op, power, scope):
    try:
        validate(memory, op, scope)
    except NullInOutReferenceError:
        # Load-time validation checks the formal shape. False and latched
        # calls can skip the live array and result operands.
        pass
    ck, cp, control_type = memory.check_writable(op.args[3], scope)
    obj = controls.control_at(memory, ck, cp, control_type, mutable=False)
    if not power:
        if op.name == 'STD' or controls.flag(obj, 'DN') and not controls.flag(obj, 'ER'):
            controls.store_fields(memory, ck, cp, obj, dict(EN=False, DN=False, ER=False, POS=0))
        return False
    if controls.flag(obj, 'ER') or controls.flag(obj, 'EN') or controls.flag(obj, 'DN'):
        return True
    if op.name == 'STD':
        length, position = controls.nonnegative_file_cursor(obj, 'STD')
    else:
        length, position = controls.integer(obj, 'LEN'), controls.integer(obj, 'POS')
    if position != 0:
        raise ModelError('Statistics require POS zero for a fresh complete operation; resume is unqualified')
    if length < (2 if op.name == 'STD' else 1):
        raise ModelError('AVE requires at least one element; sample STD requires at least two')
    try:
        key, paths, prefix, source_type = region(memory, op, scope, length, references=True)
    except StatisticsExtentError as error:
        # Retain live result-address checks before changing the CONTROL record.
        destination(memory,op,scope,error.key,error.prefix)
        controls.store_fields(memory, ck, cp, obj, dict(EN=True, DN=False, ER=True, POS=error.position))
        return True
    result_type = destination(memory, op, scope, key, prefix)
    try:
        values = [real(value) for value in memory.read_cells(key, paths)]
    except UnknownValueError:
        if source_type not in INT_BITS or result_type not in INT_BITS:
            raise
        result = average_with_omitted_integers(memory, key, paths, source_type, result_type)
        if result is None:
            raise
        overflow_position = None
    else:
        calculate = standard_deviation if op.name == 'STD' else average
        result, overflow_position = calculate(values)
    if overflow_position is not None:
        controls.store_fields(memory, ck, cp, obj, dict(EN=True, DN=False, ER=True, POS=overflow_position))
        return True
    narrowed = False
    if result_type in NARROW_RESULT_TYPES:
        result, narrowed = round_real_to_narrow_signed(result, result_type)
    memory.write(op.args[2], result, scope)
    if narrowed:
        memory.record_overflow(True)
    controls.store_fields(memory, ck, cp, obj, dict(EN=True, DN=True, ER=False, POS=length))
    return True


def description():
    return dict(profile='v35-5580-complete-array-statistics', language='RLL', instructions=sorted(INSTRUCTIONS),
                source_types=sorted(controls.NUMERIC), destination='AVE: SINT/INT/DINT/REAL; STD: REAL',
                destinations={'AVE':sorted(controls.NUMERIC),'STD':['REAL']}, max_elements=controls.MAX_ELEMENTS,
                integer_ave='Float32 mean rounded to nearest integer, ties to even. SINT/INT keep the low bits of a DINT-range result and set S:V on loss. Results outside DINT range roll back.',
                omitted_integer_ave='An integer AVE can complete if the minimum and maximum completions of omitted integer samples give the same valid rounded result.',
                ave_errors='Float32 calculation overflow or a selected-dimension range overrun latches EN/ER, clears DN, records the failing offset in POS and retains the result. False retains errors, CONTROL RES rearms.',
                std_overflow='Finite-sample float32 calculation overflow latches EN/ER, clears DN, records the failing sample offset in POS and retains the result; false/RES rearms',
                std_extent='LEN beyond the selected dimension latches EN/ER, clears DN and records the first unavailable offset in POS before reading samples. The result is preserved.',
                result_storage='Scalar aliases/members/AOI results disjoint from the source array and its CONTROL record. Indexed overlaps are checked at live selection.',
                selection='Structural source/result/control preflight; false or EN/DN/ER-inhibited calls skip live result indices and values',
                result_writes='A fresh calculation resolves the actual result before reading samples; full writes establish unknown destinations',
                array_recovery='A cleared Type 4 Code 20 during a whole-project ladder scan skips both the result write and CONTROL update',
                cursor_recovery='Reached negative STD LEN/POS raises Type 4 Code 21 before calculating or updating CONTROL',
                control_selection='An omitted CONTROL index defers prescan selection. Runtime requires the actual address, with existing flag and LEN/POS reads.',
                dimensions='Fully subscripted one/two/three-dimensional arrays; selected dimension varies without flattening',
                dimension_operand='Immediate 0..2 within source rank, including grouped unsuffixed DINT radix words',
                starting_references='Aliases and bounded indirect indices; no CONTROL.POS-dependent starts; false or latched EN/DN/ER calls skip live source indices and values',
                aoi='RLL bodies with exact one/two/three-dimensional numeric InOut arrays or represented saved locals; disjoint sibling results and existing copied-input/Prescan/EnableInFalse/binding rollback rules',
                calculation='Float32 inputs, accumulation and results; STD uses sample divisor N-1',
                transition='Fresh POS zero, complete operation once; held EN/DN retains result; ER inhibits',
                false_rung='STD clears EN/DN/ER/POS; AVE clears them only with DN set and ER clear',
                native_math_status=False, native_fault_classification=False,
                remaining=['Partial POS/resume and native fault side effects',
                           'Broader AOI lifecycle, wider types and additional languages', 'Native precision/layout/status parity'])
