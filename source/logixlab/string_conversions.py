"""Bounded ASCII case conversion and decimal/REAL conversion in RLL/ST."""
from decimal import Decimal
import math
import re

from .integer_math import CONTROLLERS
from .model import ModelError, StringLengthError, StringNumericRangeError, coerce, literal
from .real_math import round_ratio_to_real
from .string_operations import INTEGERS, fault_code, scheduled_ladder_context, string_operand

INSTRUCTIONS = frozenset(('LOWER', 'UPPER', 'STOR', 'RTOS'))
DECIMAL = re.compile(r'-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)')
LOWER = str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')
UPPER = str.maketrans('abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')


def real_operand(memory, ref, scope, *, destination=False):
    key, parts, dtype = (memory.check_writable if destination else memory.resolve)(ref, scope)
    if dtype != 'REAL' or isinstance(memory.at(key, parts), (dict, list, bool)):
        raise ModelError('String/REAL conversion requires a scalar REAL tag')


def dtos_operand(memory, ref, scope):
    try:
        value = literal(ref)
    except ValueError:
        key, parts, dtype = memory.resolve(ref, scope)
        if dtype not in INTEGERS | {'REAL'} or isinstance(memory.at(key, parts), (dict, list)):
            raise ModelError('DTOS requires a scalar SINT, INT, DINT or REAL source tag')
    else:
        if type(value) is not int:
            raise ModelError('DTOS immediates require a DINT integer')
        coerce(value, 'DINT')


def format_dint(value):
    if type(value) is not int and (type(value) is not float or not math.isfinite(value)):
        raise ModelError('DTOS requires a known finite numeric value')
    return str(coerce(value, 'DINT'))


def validate(memory, op, scope):
    if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
        raise ModelError('String conversions require the v35 ControlLogix 5580 software profile')
    source, dest = op.args
    if op.name == 'RTOS':real_operand(memory, source, scope)
    else:string_operand(memory, source, scope)
    if op.name == 'STOR':real_operand(memory, dest, scope, destination=True)
    else:string_operand(memory, dest, scope, destination=True)


def parse_integer(text, *, complete=True):
    match = DECIMAL.search(text)
    if not complete and (match is None or (match.end() == len(text) and '.' not in match[0])):
        raise ModelError('String contains unknown active DATA bytes')
    if match is None:
        return 0
    integral = match[0].partition('.')[0]
    digits = integral.removeprefix('-').lstrip('0')
    if len(digits) > 10:
        raise StringNumericRangeError('STOD result exceeds the signed DINT range')
    value = int(digits or '0')
    return -value if integral.startswith('-') else value


def _integer_destination(memory, ref, scope):
    key, parts, dtype = memory.check_writable(ref, scope)
    if dtype not in INTEGERS or isinstance(memory.at(key, parts, mutable=False), (list, dict)):
        raise ModelError('STOD requires a scalar SINT, INT or DINT destination')
    return key, parts, dtype


def write_integer(engine, source, ref, scope):
    memory = engine.memory
    try:
        text, complete = numeric_text(engine, source, scope)
        value = parse_integer(text, complete=complete)
        key, parts, dtype = _integer_destination(memory, ref, scope)
        try:
            value = coerce(value, dtype)
        except ModelError as error:
            raise StringNumericRangeError(str(error)) from error
    except (StringLengthError, StringNumericRangeError) as error:
        if not scheduled_ladder_context(engine, scope, allow_aois=True):
            raise
        # STOD clears its destination before conversion. A missing or
        # out-of-bounds destination must still fault before that write.
        key, parts, _ = _integer_destination(memory, ref, scope)
        memory.store(key, parts, 0)
        engine._record_instruction_minor_fault(fault_code('STOD', error))
        return
    memory.store(key, parts, value)
    memory.record_math_result(value)


def _round_decimal_to_real(value):
    """Round an exact decimal to binary32, using round-to-nearest-even."""
    decimal_exponent = value.adjusted()
    if decimal_exponent > 38:
        raise OverflowError('Decimal magnitude exceeds the finite REAL range')
    if value.is_zero() or decimal_exponent < -46:
        return -0.0 if value.is_signed() else 0.0
    return round_ratio_to_real(*value.as_integer_ratio())


def parse_real(text, *, complete=True):
    match = DECIMAL.search(text)
    if match is None:
        if not complete:
            raise ModelError('String contains unknown active DATA bytes')
        raise ModelError('STOR requires a decimal number in the source string')
    tail = text[match.end():]
    if not complete and (not tail or re.fullmatch(r'[eE][+-]?', tail)):
        raise ModelError('String contains unknown active DATA bytes')
    if re.match(r'[eE][+-]?[0-9]', tail):
        raise ModelError('STOR scientific-notation input remains unqualified')
    if tail.startswith('.') or match.start() and text[match.start()-1] in '-.':
        raise ModelError('STOR malformed decimal/sign sequence is outside the modeled profile')
    try:
        return coerce(_round_decimal_to_real(Decimal(match[0])), 'REAL')
    except (ModelError, OverflowError) as error:
        raise StringNumericRangeError('STOR result exceeds the finite REAL range') from error


def format_real(value):
    if type(value) not in (int, float):raise ModelError('RTOS requires a known finite REAL value')
    # Nine significant digits round-trip binary32. Fixed notation avoids inventing
    # a native exponent spelling; exact native text formatting remains unverified.
    return format(Decimal(format(coerce(value, 'REAL'), '.9g')), 'f')


def numeric_text(engine, ref, scope):
    memory = engine.memory
    if scheduled_ladder_context(engine, scope, allow_aois=True):
        return memory.string_known_prefix(ref, scope)
    return memory.string(ref, scope), True


def execute(engine, op, scope):
    memory = engine.memory
    validate(memory, op, scope)
    source, dest = op.args
    if op.name == 'RTOS':
        memory.write_string(dest, format_real(memory.read(source, scope)), scope)
    elif op.name == 'STOR':
        text, complete = numeric_text(engine, source, scope)
        memory.write(dest, parse_real(text, complete=complete), scope, math_result=True)
    else:
        checked_dest = dest if scheduled_ladder_context(engine, scope, allow_aois=True) else None
        text = memory.string(source, scope, destination=checked_dest)
        memory.write_string(dest, text.translate(LOWER if op.name == 'LOWER' else UPPER), scope)


def description():
    return dict(profile='v35-5580-string-conversions', instructions=sorted(INSTRUCTIONS), languages=['RLL','ST'],
                strings='STRING and explicit DINT LEN / SINT DATA user strings; unused destination bytes preserved',
                case='ASCII A-Z/a-z only; other single-byte characters and embedded NUL preserved',
                stod='Whole-number part of the first signed decimal run; a leading decimal point gives zero',
                stor='First signed decimal run rounded directly to binary32, ties to even. Prefix/delimiters skipped; no-digit/malformed/exponent input blocked.',
                numeric_selection='Scheduled ladder STOD and STOR, including AOIs, use the known source prefix when it determines the first number and its conversion. Unknown bytes that can affect the result still roll back the advance.',
                rtos='Software fixed notation, nine significant digits, finite binary32 round-trip including signed zero',
                dtos_real='Scalar REAL tag rounds to signed DINT (ties to even) before decimal text formatting',
                operands='Scalar tags, including aliases, array elements and UDT members; no immediate/expression operands',
                prescan='No initialization; false rung/skipped ST branch retains destinations',
                case_capacity_diagnostics='Scheduled ladder LOWER and UPPER preserve the destination and record Code 52 before reading active DATA when valid source LEN exceeds destination capacity',
                result_range_diagnostics='Scheduled ladder STOD and STOR continue on Codes 51 and 53. STOD clears the integer destination. STOR retains the REAL result.',
                math_status='Successful STOD and STOR update S:N and S:Z from the stored result and clear S:V in the current ladder rung. S:C is retained.',
                native_formatting_parity=False, native_math_status=False, native_fault_classification=False,
                remaining=['Native RTOS precision/trailing-zero/exponent formatting', 'STOR exponent/no-digit/malformed input parity',
                           'Wider numeric types and ST expression operands', 'Native status/fault/partial-write behavior', 'FBD execution'])
