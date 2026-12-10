"""Bounded ladder FAL ALL/numeric/INC iteration with existing CPT expressions."""
from functools import partial

from . import control_operations as controls
from . import file_incremental as incremental
from .integer_math import CONTROLLERS, WIDE_TYPES, integer_bounds
from .comparisons import INTEGER_RANK
from . import lreal_expressions, wide_st, time_values
from .model import (
    INT_BITS, ArrayBoundsError, ModelError, NullInOutReferenceError, UnknownArrayIndexError, UnknownBitIndexError, coerce,
)
from .numeric_copy import reference_inside_record

INSTRUCTIONS = frozenset(('FAL',))


class RealCalculationOverflow(OverflowError):
    """A reached FAL calculation or completed result cannot fit finite REAL."""


def destination(memory, op, scope, *, active_control=None):
    ref = op.args[4]
    key, parts, dtype = memory.check_writable(ref, scope)
    if dtype not in lreal_expressions.NUMERIC | time_values.TYPES:
        raise ModelError('FAL requires a writable numeric scalar destination')
    previous = memory.at(key, parts, mutable=False)
    if isinstance(previous, (list, dict, bool)):
        raise ModelError('FAL requires a writable numeric scalar destination')
    control_ref = op.args[0]
    if active_control is None:
        ck, cp, _ = memory.resolve(control_ref, scope)
    else:
        ck, cp = active_control
    if key == ck and reference_inside_record(memory, scope, ref, parts, control_ref, cp):
        raise ModelError('FAL destination must not overlap its CONTROL record')
    return key, parts, dtype, previous


def copy_compatible(source, destination):
    if source == destination:
        return True
    if source not in INT_BITS or destination not in INT_BITS:
        return False
    source_min, source_max = integer_bounds(source)
    dest_min, dest_max = integer_bounds(destination)
    return dest_min <= source_min and source_max <= dest_max


def calculate(engine,expression,scope,dtype,*,execute=False):
    memory = engine.memory
    if dtype in lreal_expressions.NUMERIC and expression.tree[0] == 'ref':
        ref = expression.tree[1]
        key, parts, source_type = memory.resolve(ref, scope)
        if copy_compatible(source_type, dtype):
            value = memory.at(key, parts, mutable=False)
            if value is not None and type(value) not in (int, float):
                raise ModelError(f'FAL requires a numeric scalar source: {ref}')
            if not execute or value is None:
                return None
            # A matching float copy preserves the stored bits, including NaN payloads.
            if dtype not in INT_BITS and type(value) is float:
                return value
            return coerce(value, dtype)
    temporal=time_values.expression_profile(expression,memory,scope,dtype,consumer='FAL')
    if temporal is not None:
        return time_values.evaluate_expression(expression,memory,scope,temporal) if execute else None
    floating = (lreal_expressions.analyze(expression,memory,scope,dtype,consumer='FAL') or
                lreal_expressions.analyze(expression,memory,scope,dtype,consumer='FAL',precision='REAL'))
    if floating is not None:
        return coerce(lreal_expressions.evaluate(expression, memory, scope, floating), dtype) if execute else None
    profile = wide_st.analyze(expression, memory, scope, dtype, consumer='FAL',
                              partial_integer_arithmetic=execute)
    if profile is not None:
        if profile[1] != 'number':
            raise ModelError('FAL requires a numeric expression result')
        if execute:
            value = wide_st.evaluate(expression, memory, scope, profile, partial_integer_arithmetic=True)
            return coerce(value, dtype)
        return None
    calculation_type = 'DINT' if dtype in WIDE_TYPES else dtype
    if execute:
        value = expression.evaluate(memory, scope, calculation_type, partial_integer_arithmetic=True)
        return coerce(value, dtype)
    expression.validate(memory, scope, calculation_type)


def validate(engine, op, scope, *, runtime=False):
    memory = engine.memory
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('FAL requires the v35 ControlLogix 5580 software profile')
    if op.args[1:3] != ['?', '?']:
        raise ModelError('FAL LEN/POS use neutral-text ?,? and saved CONTROL values')
    count = controls.file_mode(op.args[3], op.name)
    expression = engine.extensions.expression(op.args[5], bcd=True, floating_literals=True, integer_literals=True, radix_literals=True)
    previous = memory.structural
    try:
        memory.structural = True
        controls.control(memory, op.args[0], scope, mutable=False)
        calculate(engine,expression,scope,destination(memory,op,scope)[2])
    except NullInOutReferenceError:
        # During a call, defer nullable data to the iteration that consumes it.
        if not runtime:
            raise
    finally:memory.structural = previous
    if count == 'INC' and not runtime:
        incremental.preflight(engine, op.args[0], scope)
    return count, expression


def execute(engine, op, power, scope):
    count, expression = validate(engine, op, scope, runtime=True)
    memory = engine.memory
    key, parts, dtype = memory.check_writable(op.args[0], scope)
    obj = controls.control_at(memory, key, parts, dtype, mutable=False)
    previous = obj.copy()
    update_control = partial(controls.store_fields, memory, key, parts, obj)
    active_control = key, parts
    control_id = key, tuple(parts)
    previous_retry = control_id in engine._file_arithmetic_retry
    writes = {}

    def write_element():
        key, parts, dtype, old_value = destination(memory, op, scope, active_control=active_control)
        try:
            value = calculate(engine, expression, scope, dtype, execute=True)
        except OverflowError as error:
            # A REAL calculation or narrowing overflow leaves this cell intact.
            if dtype != 'REAL':raise
            raise RealCalculationOverflow from error
        # An address can be written repeatedly in one call. Retain its first
        # value, including an unknown value, for recovery of that call.
        writes.setdefault((key, tuple(parts)), old_value)
        memory.store(key, parts, value)
        engine.set_instruction_flag(engine._file_arithmetic_retry, control_id, False)

    try:
        if count == 'INC':
            return incremental.execute(engine, op.name, power, obj, control_id, update_control, write_element)
        return _execute(engine, power, obj, count, write_element, control_id, update_control)
    except RealCalculationOverflow:
        update_control(dict(ER=True, DN=False))
        engine.set_instruction_flag(engine._file_arithmetic_retry, control_id, True)
        return power
    except (ArrayBoundsError, NullInOutReferenceError, UnknownArrayIndexError, UnknownBitIndexError):
        for (key, parts), value in writes.items():
            memory.store(key, parts, value)
        update_control(previous)
        engine.set_instruction_flag(engine._file_arithmetic_retry, control_id, previous_retry)
        raise


def _execute(engine, power, obj, count, write_element, control_id, update_control):
    if controls.flag(obj, 'ER'):return power
    if controls.flag(obj, 'DN'):
        if not power:
            update_control(dict(EN=False, DN=False, ER=False, POS=0))
            engine.set_instruction_flag(engine._file_arithmetic_retry, control_id, False)
        return power
    enabled = controls.flag(obj, 'EN')
    if not power and (count is None or not enabled):
        if count is None:update_control({'EN': False})
        return False
    length, position = controls.file_cursor(obj, 'FAL')
    if length > controls.MAX_ELEMENTS:
        raise ModelError('FAL exceeds the 4096-element software limit')
    start = position + int(enabled and control_id not in engine._file_arithmetic_retry)
    update_control({'EN': True})
    if start >= length:
        update_control(dict(EN=bool(power), DN=True))
        return power
    end = length if count is None else min(length, start + count)
    for position in range(start, end):
        engine.budget -= 1
        if engine.budget < 0:raise ModelError('FAL instruction budget exceeded')
        update_control({'POS': position})
        write_element()
    if end == length:update_control(dict(EN=bool(power), DN=True))
    return power


def description():
    return dict(profile='v35-5580-FAL-ALL-numeric-INC', language='RLL', modes=['ALL','positive DINT immediate','INC'],
                numeric_mode='Positive DINT elements per scan, including grouped binary, octal and hexadecimal immediates.',
                types=sorted(lreal_expressions.NUMERIC), exact_integer_types=sorted(WIDE_TYPES),
                binary64=dict(selection='LREAL source, destination or floating L/l literal',
                    destination_types=sorted(lreal_expressions.NUMERIC),
                    modes=['ALL','positive DINT immediate','INC'],
                    calculation='Use the bounded binary64 ladder evaluator per reached iteration; convert only the completed result to the destination type',
                    native_runtime_parity=False),
                wide_expressions='Matching wide integer operands or qualified range-preserving mixed integer tags; exact intermediates and checked final conversion to the declared integer destination',
                mixed_integer_arithmetic=dict(types=list(INTEGER_RANK),
                    selection='Highest-ranked actual source tag type covers all source ranges; each arithmetic subtree contains that common type',
                    modes=['ALL','positive DINT immediate','INC'],
                    operators=['+','-','*','/','MOD','unary +','unary -','ABS','SQR','**'],
                    constants='Signed DINT values representable in the common source type or matching decimal/radix L/U/UL constants; no constant-driven promotion',
                    execution='Exact checked intermediates with existing progress, lazy references, AOI bindings and whole-advance rollback',
                    native_runtime_parity=False), expressions='Existing bounded CPT grammar including qualified integer FRD/TOD/SQR/power, destination-indexed per iteration',
                wide_integer_result='A wide integer expression is evaluated in its existing source type, then range-checked against the integer destination for each reached iteration.',
                narrow_integer_result='SINT/INT/DINT tag expressions still use DINT intermediates when the destination is LINT or an unsigned integer.',
                direct_float_copy='A matching REAL or LREAL scalar reference copies the stored value as-is, including signed zero, infinity, NaN payloads and omitted values.',
                direct_integer_copy='A direct integer scalar reference can carry an omitted value into a destination whose range covers the entire source type.',
                omitted_integer_arithmetic='Direct omitted integer operands can resolve in subtraction, multiplication, modulo and power when the outcome is fixed.',
                typed_integer_literals=dict(types=['LINT','UDINT','ULINT'],suffixes=['L/l','U/u','UL/ul/Ul/uL'],radix_bases=[2,8,16],
                    range='One matching numeric type or qualified mixed tags with literal type matching the common actual source type; check range with its unary sign before execution',
                    precision='Exact integers at declared width; every numeric intermediate must fit',
                    excluded='Nonmatching typed constants, floating/radix mixtures, other arguments and native parity',
                    native_runtime_parity=False),
                cursor='Last computed position retained, including exhaustion; native final-cursor parity unverified',
                real_overflow='Reached float32 calculation or finite binary64-to-REAL store overflow latches ER at the attempted POS, preserves completed writes and retries that position after repair; RES clears pending retry',
                numeric='Active numeric work continues on false rungs; partial EN stays set',
                completion='DN set at last element; false completed call clears EN/DN/POS; ER inhibits',
                writes='Sequential live reads/writes; source/destination array overlap can propagate',
                control_overlap='Each destination is checked against the CONTROL record selected at entry to the call.',
                array_recovery='Type 4 Code 20 restores CONTROL and destination values from before the current whole-project call',
                prescan='No initialization', max_elements=controls.MAX_ELEMENTS,
                aoi='RLL exact-type/dimension InOut and represented local operands; frame-scoped indices and canonical per-CONTROL progress',
                native_fault_classification=False, native_cursor_parity=False, native_math_status=False,
                incremental=incremental.description(),
                remaining=['Saved active INC controls and native internal edge state', 'Other mixed FAL numeric promotion, numeric LREAL bitwise/BCD and additional functions',
                           'Broader AOI lifecycle/schema and native overflow/fault/status/partial-write parity'])
