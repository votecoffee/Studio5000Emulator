"""Bounded ladder FSC ALL/numeric/INC search using saved CONTROL state."""
from functools import partial

from . import control_operations as controls
from . import file_incremental as incremental
from . import string_operations
from .integer_math import CONTROLLERS
from .model import ArrayBoundsError, ModelError, NullInOutReferenceError, UnknownArrayIndexError, UnknownBitIndexError

INSTRUCTIONS = frozenset(('FSC',))


def validate(engine, op, scope, *, runtime=False):
    memory = engine.memory
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('FSC requires the v35 ControlLogix 5580 software profile')
    if op.args[1:3] != ['?', '?']:
        raise ModelError('FSC LEN/POS use neutral-text ?,? and saved CONTROL values')
    count = controls.file_mode(op.args[3], op.name)
    expression = engine.extensions.condition(op.args[4], allow_wide=True, bcd=True, lreal=True, integer_literals=True, radix_literals=True)
    # Type-check dynamic subscripts at a structural position, without consuming
    # unknown data or rejecting a saved final cursor before execution begins.
    previous = memory.structural
    try:
        memory.structural = True
        controls.control(memory, op.args[0], scope, mutable=False)
        expression.validate(memory, scope)
    except NullInOutReferenceError:
        # During a call, defer nullable data to the iteration that consumes it.
        if not runtime:
            raise
    finally:memory.structural = previous
    if count == 'INC' and not runtime:
        incremental.preflight(engine, op.args[0], scope, search=True)
    return count, expression


def execute(engine, op, power, scope):
    count, expression = validate(engine, op, scope, runtime=True)
    memory = engine.memory
    key, parts, dtype = memory.check_writable(op.args[0], scope)
    obj = controls.control_at(memory, key, parts, dtype, mutable=False)
    previous = obj.copy()
    update_control = partial(controls.store_fields, memory, key, parts, obj)
    partial_strings = string_operations.scheduled_ladder_context(engine)

    def compare():
        return expression.evaluate(memory, scope, allow_nonfinite_relations=True,
                                   partial_string_relations=partial_strings,
                                   partial_numeric_relations=True)

    try:
        if count == 'INC':
            control_id = key, tuple(parts)
            return incremental.execute(engine, op.name, power, obj, control_id, update_control, compare)
        return _execute(engine, power, obj, count, compare, update_control)
    except (ArrayBoundsError, NullInOutReferenceError, UnknownArrayIndexError, UnknownBitIndexError):
        update_control(previous)
        raise


def _execute(engine, power, obj, count, compare, update_control):
    if controls.flag(obj, 'ER') or controls.flag(obj, 'IN'):return power
    if controls.flag(obj, 'DN'):
        if not power:update_control(dict(EN=False, DN=False, POS=0))
        return power
    enabled = controls.flag(obj, 'EN')
    if not power and (count is None or not enabled):
        if count is None:update_control({'EN': False})
        return False
    length, position = controls.file_cursor(obj, 'FSC')
    if length > controls.MAX_ELEMENTS:
        raise ModelError('FSC exceeds the 4096-element software limit')
    if length == 0:
        update_control(dict(EN=bool(power), DN=True, FD=False))
        return power
    start = position + int(enabled)
    update_control(dict(EN=True, FD=False))
    if start >= length:
        update_control(dict(EN=bool(power), DN=True))
        return power
    end = length if count is None else min(length, start + count)
    for position in range(start, end):
        engine.budget -= 1
        if engine.budget < 0:raise ModelError('FSC instruction budget exceeded')
        update_control({'POS': position})
        if compare():
            update_control(dict(FD=True, IN=True))
            if position == length - 1:update_control(dict(DN=True, EN=bool(power)))
            return power
    if end == length:update_control(dict(DN=True, EN=bool(power)))
    return power


def description():
    return dict(profile='v35-5580-FSC-ALL-numeric-INC', language='RLL', modes=['ALL','positive DINT immediate','INC'],
                numeric_mode='Positive DINT comparisons per scan, including grouped binary, octal and hexadecimal immediates.',
                expressions='Existing bounded CMP grammar including qualified integer FRD/TOD/SQR/power, exact wide/mixed integers, binary64 comparisons and dynamic CONTROL.POS subscripts',
                floating_selection='Direct REAL and LREAL relations use CMP rules for NaN, signed infinity and omitted values. Arithmetic still requires finite values, and ambiguous values or eager sibling faults stop the search.',
                integer_selection='Direct integer relations can use an omitted tag range or a shared resolved cell. Ambiguous comparisons preserve first-match order by faulting the advance.',
                omitted_integer_arithmetic='Fixed integer results can use omitted direct tag operands inside a search condition. Other arithmetic and Boolean operands are still evaluated.',
                string_selection='Scheduled ladder, including AOIs, compares each reached element using only valid lengths and bytes needed for its relation. Unresolved strings and other required operands still fault.',
                binary64=dict(selection='LREAL source or floating L/l literal',
                    modes=['ALL','positive DINT immediate','INC'],
                    calculation='Use the bounded binary64 comparison evaluator per reached element, including eager BOOL composition',
                    native_runtime_parity=False),
                found='FD/IN set and POS identifies matching element; clear IN to resume after it',
                array_recovery='Type 4 Code 20 restores CONTROL from before the current whole-project call',
                typed_integer_literals=dict(types=['LINT','UDINT','ULINT'],suffixes=['L/l','U/u','UL/ul/Ul/uL'],radix_bases=[2,8,16],
                    range='One matching numeric type or qualified mixed tags with literal type matching the common actual source type; check range with its unary sign before execution',
                    precision='Exact integers at declared width; every numeric intermediate must fit',
                    excluded='Nonmatching typed constants, floating/radix mixtures, other arguments and native parity',
                    native_runtime_parity=False),
                cursor='Last compared position retained, including exhaustion; native final-cursor parity unverified',
                numeric='Active numeric searches continue on false rungs; partial EN stays set',
                completion='DN set at last element; false with IN clear resets EN/DN/POS and retains FD/ER',
                prescan='No initialization', max_elements=controls.MAX_ELEMENTS,
                aoi='RLL exact-type/dimension InOut and represented local operands; frame-scoped indices and canonical per-CONTROL progress',
                native_fault_classification=False, native_cursor_parity=False,
                incremental=incremental.description(),
                remaining=['Saved active INC controls and native internal edge state', 'Typed radix and numeric bitwise/BCD within binary64; additional expression types/functions',
                           'Broader AOI lifecycle/schema and native faults/status/invalid-state parity'])
