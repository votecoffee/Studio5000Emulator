"""Bounded FIND/INSERT/DELETE on represented single-byte LEN/DATA strings."""
from .model import (ModelError, StringCapacityError, StringLengthError, StringNumericRangeError,
                    StringPositionError, ascii_bytes, ascii_literal_end, coerce, literal)
from .integer_math import CONTROLLERS, dint_radix

INSTRUCTIONS = frozenset(('FIND', 'INSERT', 'DELETE'))
INTEGERS = frozenset(('SINT', 'INT', 'DINT'))
STRING_LENGTH_FAULT = 51
STRING_DESTINATION_FAULT = 52
STRING_NUMERIC_RANGE_FAULT = 53
STRING_POSITION_FAULT = 56
_SOURCE_LENGTH_CONTINUATION_OPS = INSTRUCTIONS | {'MID', 'LOWER', 'UPPER', 'STOR'}
_SOURCE_LENGTH_FAULT_OPS = _SOURCE_LENGTH_CONTINUATION_OPS | {'CONCAT', 'STOD'}
_OUTPUT_CAPACITY_CODES = dict.fromkeys(
    ('MID', 'DELETE', 'LOWER', 'UPPER', 'DTOS', 'RTOS'), STRING_DESTINATION_FAULT,
) | {'CONCAT': STRING_LENGTH_FAULT}


def fault_code(opcode, error):
    """Map diagnosed string failures to the installed v35 instruction tables."""
    if isinstance(error, StringLengthError) and opcode in _SOURCE_LENGTH_FAULT_OPS:
        return STRING_LENGTH_FAULT
    if isinstance(error, StringCapacityError):
        return _OUTPUT_CAPACITY_CODES.get(opcode)
    if isinstance(error, StringNumericRangeError) and opcode in ('STOD', 'STOR'):
        return STRING_NUMERIC_RANGE_FAULT
    if isinstance(error, StringPositionError) and opcode in INSTRUCTIONS | {'MID'}:
        return STRING_POSITION_FAULT
    return None


def continues_after_fault(opcode, code):
    return (code in (STRING_DESTINATION_FAULT, STRING_POSITION_FAULT)
            or code == STRING_LENGTH_FAULT and opcode in _SOURCE_LENGTH_CONTINUATION_OPS
            or code == STRING_NUMERIC_RANGE_FAULT and opcode == 'STOR')


def string_operand(memory, ref, scope, *, destination=False):
    key, parts, dtype = (memory.check_writable if destination else memory.resolve)(ref, scope)
    capacity = memory.project.string_capacity(dtype)
    if capacity is None:
        raise ModelError('String operation requires a scalar LEN/DATA string tag')
    obj = memory.at(key, parts, mutable=False)
    if not isinstance(obj, dict) or set(obj) != {'LEN', 'DATA'}:
        raise ModelError('String operation requires a scalar LEN/DATA string tag')
    if not isinstance(obj['DATA'], list) or len(obj['DATA']) != capacity:
        raise ModelError('String DATA shape differs from its declared capacity')
    return capacity


def string_literal(ref):
    if not ref.startswith("'"):
        return None
    if ascii_literal_end(ref, 0) != len(ref):
        raise ModelError('Expected one single-quoted string literal')
    return bytes(value & 255 for value in ascii_bytes(ref)).decode('latin-1')


def move_text(memory, dest, scope, capacity, *, text=None, ref=None, check_destination=None):
    """Copy the active text that fits, retaining unused destination bytes."""
    if text is None:
        value, truncated = memory.string_prefix(ref, capacity, scope)
    else:
        value, truncated = text[:capacity], len(text) > capacity
    memory.write_string(dest, value, scope, check_destination=check_destination)
    return value, truncated


def position_word(memory, ref):
    project = memory.project
    if project.version == '35' and project.processor.upper() in CONTROLLERS:
        return dint_radix(ref)
    return None


def position_literal(memory, ref):
    word = position_word(memory, ref)
    return literal(ref) if word is None else word


def integer_operand(memory, ref, scope, *, destination=False):
    if not destination:
        try:
            value = position_literal(memory, ref)
        except ValueError:
            pass
        else:
            if type(value) is not int:
                raise ModelError('String position/quantity requires an integer operand')
            coerce(value, 'DINT')
            return
    key, parts, dtype = (memory.check_writable if destination else memory.resolve)(ref, scope)
    if dtype not in INTEGERS:
        raise ModelError('String position/quantity/result requires scalar SINT, INT or DINT')
    if isinstance(memory.at(key, parts), (dict, list)):
        raise ModelError('String position/quantity/result requires scalar SINT, INT or DINT')


def validate(memory, op, scope):
    """Check types and writable shapes without reading placeholder ST values."""
    a = op.args
    string_operand(memory, a[0], scope)
    if op.name in ('FIND', 'INSERT'):
        string_operand(memory, a[1], scope)
        integer_operand(memory, a[2], scope)
    else:
        integer_operand(memory, a[1], scope)
        integer_operand(memory, a[2], scope)
    if op.name == 'FIND':
        integer_operand(memory, a[3], scope, destination=True)
    else:
        string_operand(memory, a[3], scope, destination=True)


def integer_value(memory, ref, scope):
    word = position_word(memory, ref)
    value = memory.read(ref, scope) if word is None else word
    if type(value) is not int:
        raise ModelError('String position/quantity requires an integer value')
    return coerce(value, 'DINT')


def scheduled_ladder_context(engine):
    routine = engine._executing_routine
    return (engine.project.version == '35' and engine.project.processor.upper() in CONTROLLERS
            and routine is not None and routine.kind == 'RLL'
            and engine._executing_program is not None and engine._program_advance is not None
            and engine._program_fault is None and not engine.addons.prescanning)


def compare(engine, op, scope, relation):
    memory = engine.memory
    if not scheduled_ladder_context(engine):
        values = []
        for ref in op.args:
            text = string_literal(ref)
            values.append(memory.string(ref, scope) if text is None else text)
        return relation(*values)

    literals = tuple(string_literal(ref) for ref in op.args)
    try:
        return memory.compare_strings(op.args, literals, scope, relation,
                                      equality_only=op.name in ('EQU', 'NEQ'),
                                      unsigned_length=op.name != 'EQU')
    except StringLengthError:
        engine._record_instruction_minor_fault(STRING_LENGTH_FAULT)
        return op.name == 'NEQ'


def compare_condition_relation(memory, scope, types, node, relation):
    """Evaluate a string relation without reading bytes that cannot affect it."""
    _, symbol, left, right = node
    operands = (left, right)
    if not all(kind == 'string' or (kind == 'ref' and types[value] == 'string')
               for kind, value, *_ in operands):
        return None
    refs = tuple(operand[1] for operand in operands)
    literals = tuple(value if kind == 'string' else None for kind, value, *_ in operands)
    return memory.compare_strings(refs, literals, scope, relation,
                                  equality_only=symbol in ('=', '<>'), unsigned_length=False)


def concatenate(engine, op, scope, *, check_destination=None):
    memory = engine.memory
    left, right, dest = op.args
    if not scheduled_ladder_context(engine):
        memory.write_string(dest, memory.string(left, scope) + memory.string(right, scope), scope, check_destination=check_destination)
        return

    capacity = string_operand(memory, dest, scope, destination=True)
    try:
        text, truncated = memory.concatenate_strings(left, right, capacity, scope)
    except StringLengthError:
        engine._record_instruction_minor_fault(STRING_LENGTH_FAULT)
        return
    memory.write_string(dest, text, scope, check_destination=check_destination)
    if truncated:
        engine._record_instruction_minor_fault(STRING_LENGTH_FAULT)


def middle(engine, op, scope, *, start, quantity, check_destination=None):
    memory = engine.memory
    source, _, _, dest = op.args
    checked_dest = dest if scheduled_ladder_context(engine) else None
    result = memory.string_slice(source, start, quantity, scope, destination=checked_dest)
    memory.write_string(dest, result, scope, check_destination=check_destination)


def execute(engine, op, scope, *, check_destination=None):
    memory = engine.memory
    validate(memory, op, scope)
    a = op.args
    capacity = string_operand(memory, a[0], scope)
    start = integer_value(memory, a[2], scope)
    if not 1 <= start <= capacity:
        raise StringPositionError(f'{op.name} start must be 1..source DATA capacity')
    if op.name == 'DELETE':
        quantity = integer_value(memory, a[1], scope)
        checked_dest = a[3] if scheduled_ladder_context(engine) else None
        result = memory.string_without(a[0], start, quantity, scope, destination=checked_dest)
        memory.write_string(a[3], result, scope, check_destination=check_destination)
        return
    if op.name == 'FIND':
        result = memory.string_find(a[0], a[1], start, scope,
                                    allow_partial=scheduled_ladder_context(engine))
        memory.write(a[3], result, scope)
        return
    if scheduled_ladder_context(engine):
        result = memory.insert_strings(a[0], a[1], start, a[3], scope)
    else:
        source = memory.string(a[0], scope)
        if start > len(source) + 1:
            raise ModelError(f'{op.name} start exceeds the modeled active string boundary')
        addition = memory.string(a[1], scope)
        result = source[:start - 1] + addition + source[start - 1:]
    memory.write_string(a[3], result, scope, check_destination=check_destination)


def description():
    return dict(instructions=sorted(INSTRUCTIONS), languages=['RLL', 'ST'], encoding='single-byte Latin-1 storage',
                strings='STRING and explicit DINT LEN / one-dimensional SINT DATA user strings',
                positions='One-based SINT/INT/DINT tag or bounded DINT immediate; no expression operands',
                position_radix=dict(languages=['RLL', 'ST'], firmware='35', controllers=sorted(CONTROLLERS),
                    instructions=['FIND', 'INSERT', 'MID', 'DELETE'],
                    operands='Start and Quantity accept grouped unsuffixed binary, octal and hexadecimal DINT words',
                    native_runtime_parity=False),
                search='Case-sensitive; first match at/after Start, zero when absent',
                mid='Start within declared DATA; exact window within LEN; only selected DATA bytes are consumed',
                find=dict(languages=['RLL','ST'],
                    selection='Known nonempty source/search LEN; Start within source DATA capacity',
                    reads='Scheduled v35 5580 ladder rules out candidate positions with any known mismatch in either string and skips DATA when lengths rule out a match. Other contexts require the active search bytes and source suffix.',
                    result='First one-based position in the original source, or zero when absent; a suffix shorter than the search length needs no DATA bytes in scheduled ladder',
                    excluded='Empty source/search, unknown consumed bytes, invalid LEN/Start and result-type overflow fault; scheduled ladder can diagnose a known empty source before reading search DATA',
                    native_runtime_parity=False),
                insert=dict(languages=['RLL','ST'],
                    selection='Start must fit declared DATA and be no later than Source A LEN plus one',
                    reads='Scheduled ladder checks the lengths and destination size before decoding active source bytes',
                    native_runtime_parity=False),
                delete=dict(languages=['RLL','ST'],
                    selection='Known LEN, Start and positive Qty; deletion window within active source and Start within DATA capacity',
                    reads='Only retained prefix/suffix bytes; removed and inactive DATA may remain unknown',
                    writes='Capture retained text before writing LEN and active result; preserve unused destination bytes',
                    native_runtime_parity=False),
                mov=dict(language='RLL', firmware='35', controllers=sorted(CONTROLLERS),
                    sources='Scalar STRING or user string tag, or one single-quoted byte literal',
                    selection='Validate shape and literal syntax structurally; false/prescan skip live indices, LEN and DATA',
                    result='Copy the active prefix up to destination capacity, update LEN, retain unused DATA',
                    native_math_status=False, native_runtime_parity=False),
                comparison_literals=dict(language='RLL', firmware='35', controllers=sorted(CONTROLLERS),
                    instructions=['EQU','NEQ','LES','LEQ','GRT','GEQ'],
                    operands='Either side may be a scalar STRING/user-string tag or single-quoted byte literal',
                    comparison='Case-sensitive unsigned byte ordering; shorter equal prefixes sort first',
                    selection='Validate both lengths. EQU/NEQ use unequal lengths or any known mismatch. Ordering uses unsigned byte bounds for omitted bytes.',
                    oversized_length='Scheduled ladder, including AOIs, reports Type 4 Code 51; NEQ returns true and the other five relations return false.',
                    native_runtime_parity=False),
                operand_selection=dict(language='RLL',firmware='35',controllers=sorted(CONTROLLERS),
                    instructions=['CONCAT','MID','DTOS','STOD','FIND','INSERT','DELETE','LOWER','UPPER','STOR','RTOS','EQU','NEQ','LES','LEQ','GRT','GEQ','CMP'],
                    preflight='Declared string/scalar shapes, index grammar, permissions and existing literal bounds without saved values or dynamic indices',
                    selection='False/prescan skip live operands; enabled calls retain runtime address, active-LEN/DATA, range and capacity checks',
                    writes='Complete logical string writes establish unknown LEN/active DATA while preserving unused bytes and other elements',
                    array_recovery='A cleared Type 4 Code 20 during a whole-project ladder scan skips the instruction result write',
                    capacity_diagnostics='Scheduled ladder CONCAT, including AOIs, continues with Type 4 Code 51 on invalid oversized LEN or output clipping. Scheduled ladder MID, DELETE, LOWER, UPPER, DTOS and RTOS preserve the destination and continue on Code 52. MID, DELETE, LOWER and UPPER check capacity before reading selected bytes. These four instructions plus FIND and INSERT also preserve the result and continue when an oversized source LEN produces Code 51.',
                    position_diagnostics='Scheduled ladder FIND, INSERT, MID and DELETE, including AOIs, record Type 4 Code 56 for qualified invalid ranges and preserve the prior result while continuing the rung',
                    comparisons='Scheduled ladder CMP can decide string relations from valid lengths or a decisive byte; both logical operands remain required',
                    excluded='New algorithms, empty-search edge behavior, broader types/encoding/controller rules and native status/fault/lifecycle parity',
                    native_runtime_parity=False),
                remaining=['Empty FIND search', 'INSERT beyond active text plus one',
                           'Native minor faults and math/status parity', 'FBD execution'])
