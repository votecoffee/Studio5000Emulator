"""Bounded dimension-wise SRT for ladder and three-operand ST calls."""
import math

from . import array_statistics as geometry, control_operations as controls
from .integer_math import CONTROLLERS, integer_bounds
from .model import INT_BITS, ModelError, NullInOutReferenceError, coerce
from .numeric_copy import static_reference

INSTRUCTIONS = frozenset(('SRT',))


def validate(memory, op, scope):
    if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
        raise ModelError('SRT requires the v35 ControlLogix 5580 software profile')
    if op.args[3:] != ['?', '?']:
        raise ModelError('SRT LEN/POS use neutral-text ?,? and saved CONTROL values')
    controls.control(memory, op.args[2], scope, mutable=False)
    geometry.region(memory, op, scope, writable=True, structural=True, references=True)


def write_effects(memory, op, scope):
    """Protect the reachable sort cells and CONTROL EN/DN during ST validation."""
    validate(memory, op, scope)
    fixed = static_reference(memory, op.args[0], scope, follow_aliases=True,
                             follow_bindings=scope in memory.validation_bindings)
    key, paths, prefix, _ = geometry.region(
        memory, op, scope, None if fixed else 0, writable=True, structural=True, references=True
    )
    # Structural addresses use placeholders for dynamic indices. Widen those
    # effects to cover any parent record that execution might select.
    if not fixed:
        boundary = next((i for i, part in enumerate(prefix) if isinstance(part, int)), len(prefix))
        paths = [prefix[:boundary]]
    ck, cp, _ = memory.resolve(op.args[2], scope)
    return [(key, path) for path in paths] + [(ck, cp + ['EN']), (ck, cp + ['DN'])]


def ordered_window(memory, key, paths, dtype):
    values = [memory.at(key, path, mutable=False) for path in paths]
    omitted = values.count(None)
    if omitted:
        if dtype in INT_BITS:
            minimum, maximum = integer_bounds(dtype)
            lower = sum(type(value) is int and value == minimum for value in values)
            upper = sum(type(value) is int and value == maximum for value in values)
            if lower + upper + omitted == len(values):
                # Every possible omitted value sorts between the same two groups.
                return [minimum] * lower + [None] * omitted + [maximum] * upper
        # Use the ordinary read path to report the required omitted address.
        values = list(memory.read_cells(key, paths))

    if any(type(value) not in (int, float) or dtype != 'REAL' and type(value) is not int
           or math.isnan(value) for value in values):
        raise ModelError('SRT requires orderable values of the declared numeric type')
    return sorted(value if math.isinf(value) else coerce(value, dtype) for value in values)


def execute(memory, op, power, scope, *, ladder=True, check_destination=None):
    try:
        validate(memory, op, scope)
    except NullInOutReferenceError:
        # False and latched ladder calls can skip the live array operand.
        if not ladder:
            raise
    ck, cp, control_type = memory.check_writable(op.args[2], scope)
    obj = controls.control_at(memory, ck, cp, control_type, mutable=False)
    if not power:
        controls.store_fields(memory, ck, cp, obj, dict(EN=False, DN=False))
        return False
    if controls.flag(obj, 'ER') or controls.flag(obj, 'EN'):
        return True
    try:
        length, position = controls.nonnegative_file_cursor(obj, 'SRT')
    except controls.NegativeFileCursorError:
        controls.store_fields(memory, ck, cp, obj, {'ER': True})
        raise
    if position != 0:
        raise ModelError('SRT qualified whole-region profile requires POS zero')
    try:
        key, paths, _, dtype = geometry.region(memory, op, scope, length, writable=True, references=True)
    except geometry.SortMemberExtentError:
        controls.store_fields(memory, ck, cp, obj, {'ER': True})
        raise
    # An empty window and an omitted singleton have nothing to move.
    if paths and (length > 1 or memory.at(key, paths[0], mutable=False) is not None):
        if check_destination is not None:
            for path in paths:
                check_destination(key, path)
        for path, value in zip(paths, ordered_window(memory, key, paths, dtype)):
            memory.store(key, path, value)
    # The qualified whole-region profile retains POS=0; native internal sort
    # cursor/partial-position behavior is deliberately not inferred.
    controls.store_fields(memory, ck, cp, obj, dict(EN=True, DN=True))
    return True


def execute_st(memory, op, scope, *, check_destination=None):
    execute(memory, op, False, scope, ladder=False)
    return execute(memory, op, True, scope, ladder=False, check_destination=check_destination)


def description():
    return dict(profile='v35-5580-whole-region-sort', instructions=['SRT'], languages=['RLL','ST'],
                types=sorted(controls.NUMERIC), order='Ascending, including signed REAL infinities; NaN faults and integer values retain exact declared precision',
                dimension_operand='Immediate 0..2 within source rank, including grouped unsuffixed DINT radix words',
                ladder='Rising EN; held true retains array; false clears EN/DN and retains ER/POS',
                structured_text='Three operands; each executed call performs false then true',
                starting_references='Aliases and bounded indirect starts; structural preflight; false/EN/ER-inhibited ladder calls skip live source indices; no CONTROL.POS-dependent starts',
                aoi='RLL/ST bodies with exact one/two/three-dimensional numeric InOut arrays or represented saved locals; existing copied-input/Prescan/EnableInFalse/binding rollback rules',
                write_effects='Maximum window along the selected dimension for fixed addresses; indirect starts conservatively cover enclosing parent arrays; CONTROL EN/DN tracked separately',
                position='Qualified POS zero retained; nonnegative LEN, at most 4096 values in selected dimension/member',
                empty='LEN zero completes with EN and DN set after checking the live starting address. No array values are compared or written.',
                singleton='LEN one can complete with an omitted element after checking the selected address.',
                omitted_integer='An integer window with omitted elements can sort when every known value equals the declared minimum or maximum.',
                array_recovery='Reached subscripts or LEN beyond the selected dimension/member raise Type 4 Code 20 before sorting in whole-project ladder. A member overrun sets ER for the handler.',
                cursor_recovery='In whole-project ladder, negative LEN/POS latches ER and raises Type 4 Code 21 before sorting',
                prescan='No state initialization', native_math_status=False, native_fault_classification=False,
                remaining=['Native internal POS cursor and partial-state behavior', 'Native faults/side effects',
                           'Broader AOI lifecycle, conservative FOR effects and additional types'])
