"""Bounded 8/16/32/64-bit BCD conversions and INT/DINT byte order for v35 5580."""
from .bit_transfer import unsigned
from .integer_math import CONTROLLERS, bit_value, can_narrow_dint_result, dint_radix, pattern_width, read_source
from .model import INT_BITS, ModelError, UnknownValueError

INSTRUCTIONS = frozenset(('FRD', 'TOD', 'SWPB'))
ORDERS = frozenset(('REVERSE', 'WORD', 'HIGHLOW'))
PACKED_TYPES = tuple(INT_BITS)
BCD_MAXIMUM = {dtype: 10 ** (width // 4) - 1 for dtype, width in INT_BITS.items()}


def scalar(memory, ref, scope, *, destination=False):
    key, parts, dtype = (memory.check_writable if destination else memory.resolve)(ref, scope)
    if isinstance(memory.at(key, parts), (list, dict)):
        raise ModelError('Conversion requires one scalar element')
    return dtype


def validate(memory, op, scope):
    if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
        raise ModelError('Conversions require the v35 ControlLogix 5580 software profile')
    source, dest = op.args[0], op.args[-1]
    dtype = scalar(memory, dest, scope, destination=True)
    if op.name == 'SWPB':
        stype = scalar(memory, source, scope)
        if stype not in ('INT', 'DINT') or dtype not in (('INT', 'DINT') if stype == 'INT' else ('DINT',)):
            raise ModelError('SWPB requires INT to INT/DINT or DINT to DINT tags')
        if op.args[1].upper() not in ORDERS:
            raise ModelError('SWPB order must be REVERSE, WORD or HIGHLOW')
        return 16 if stype == 'INT' else 32
    width = 32 if dint_radix(source) is not None else pattern_width(memory, source, scope, radix=True)
    if op.name == 'FRD':
        if dtype not in INT_BITS:
            raise ModelError('FRD requires an integer packed source and integer destination')
    elif dtype not in PACKED_TYPES:
        raise ModelError('TOD requires an integer source and signed/unsigned integer destination')
    return width


def preflight(memory, op, scope):
    """Check declared operands without consuming saved dynamic indices."""
    previous = memory.structural
    memory.structural = True
    try:
        return validate(memory, op, scope)
    finally:
        memory.structural = previous


def from_bcd(value, width=32):
    # Default width preserves the separate DINT FBD contract.
    value &= (1 << width) - 1
    return sum(((value >> (4 * index)) & 15) * 10 ** index for index in range(width // 4))


def to_bcd(value, dtype='DINT'):
    digits = INT_BITS[dtype] // 4
    maximum = BCD_MAXIMUM[dtype]
    if not 0 <= value <= maximum:
        raise ModelError(f'TOD source outside the qualified 0..{maximum} range')
    result = 0
    for index in range(digits):
        value, digit = divmod(value, 10)
        result |= digit << (4 * index)
    return bit_value(result, dtype)


def execute(memory, op, power, scope):
    if not power:
        return False
    width = validate(memory, op, scope)
    source, dest = op.args[0], op.args[-1]
    overflow = False
    if op.name != 'SWPB':
        value = read_source(memory, source, scope, radix=True, signed_dint=True)
        if type(value) is not int:
            raise ModelError(f'{op.name} source requires an integer value')
    if op.name == 'FRD':
        # v35 explicitly defines weighted hex nibbles, including A..F.
        result = from_bcd(value, width)
        dtype = scalar(memory, dest, scope)
        if can_narrow_dint_result(dtype, result):
            stored = bit_value(result, dtype)
            overflow = stored != result
            result = stored
    elif op.name == 'TOD':
        dtype = scalar(memory, dest, scope)
        maximum = BCD_MAXIMUM[dtype]
        # The v35 table lists 99,999,999 as the upper clamp threshold for
        # byte, word and DINT destinations. Smaller excesses use the checked packer.
        bounded = value
        if value < 0:
            bounded = 0
        elif value > max(maximum, BCD_MAXIMUM['DINT']):
            bounded = maximum
        result = to_bcd(bounded, dtype)
        overflow = bounded != value
    else:
        try:
            value = unsigned(memory, source, scope, width)
        except UnknownValueError:
            # Byte permutation and sign extension derive every output bit from the source.
            key, parts, _ = memory.check_writable(dest, scope)
            memory.store(key, parts, None)
            return True
        order = op.args[1].upper()
        if width == 16:
            # Every order swaps a two-byte source. INT->DINT sign-extends.
            result = bit_value(((value & 255) << 8) | (value >> 8), 'INT')
        elif order == 'REVERSE':
            result = bit_value(int.from_bytes(value.to_bytes(4, 'little'), 'big'), 'DINT')
        elif order == 'WORD':
            result = bit_value((value << 16) | (value >> 16), 'DINT')
        else:
            result = bit_value(((value & 0x00ff00ff) << 8) | ((value & 0xff00ff00) >> 8), 'DINT')
    memory.write(dest, result, scope)
    if op.name != 'SWPB':
        memory.record_math_result(result, overflow=overflow)
    return True


def description():
    return dict(profile='v35-5580-conversions', instructions=sorted(INSTRUCTIONS),
                bcd='RLL FRD decodes 8/16/32/64-bit patterns; TOD packs 2/4/8/16 decimal digits by destination width; shared FBD defaults remain DINT',
                rll_operands={'FRD':{'sources':list(PACKED_TYPES),'destinations':list(INT_BITS)},
                              'TOD':{'sources':list(INT_BITS),'destinations':list(PACKED_TYPES)}},
                preflight='Declared scalar types/shapes, index grammar, permissions, immediate bounds and SWPB selectors; no saved dynamic indices or tag values',
                selection='False/prescan skip live operands; true checks actual indices and required sources; full writes establish unknown results',
                array_recovery='A cleared Type 4 Code 20 during a whole-project ladder scan skips the conversion write',
                frd_range='Two/four/eight/sixteen weighted nibbles including A-F; SINT and INT keep low bits of DINT-range results. Remaining range errors roll back the advance',
                tod_range='Nonnegative integer input: 0..99 (8-bit), 0..9999 (16-bit), 0..99999999 (32-bit), 0..9999999999999999 (64-bit); exact packed destination bits',
                tod_overflow='Ladder TOD clamps negative input to zero. Input above 99,999,999 clamps byte, word and DINT-width destinations to packed nines. LINT/ULINT clamp above 9,999,999,999,999,999.',
                bcd_status='Ladder TOD and FRD set S:N and S:Z from the stored result. TOD clamping and FRD signed narrowing set S:V and can set the task S:MINOR with ReportMinorOverflow.',
                immediates='FRD/TOD accept grouped unsuffixed DINT words, bounded decimals and typed radix L/U/UL sources. FRD reads every bit of the declared pattern and TOD uses the signed or unsigned numeric value.',
                typed_immediates='FRD decodes the declared 32/64-bit pattern; TOD packs the exact numeric value within destination capacity',
                typed_radix=dict(bases=[2,8,16],types=['LINT','UDINT','ULINT'],
                    selection='Declared 32/64-bit source pattern for FRD; exact numeric source value for TOD',
                    scope='Ladder source only; SWPB, expression/ST/FBD and other consumers retain their existing contracts',
                    native_runtime_parity=False),
                native_runtime_parity=False,
                swpb='RLL/ST INT to INT/DINT (sign extension) or DINT to DINT tags',
                swpb_omitted_source='All qualified byte orders propagate an omitted source to the entire destination.',
                orders=sorted(ORDERS), native_math_status=False, native_fault_classification=False,
                remaining=['BCD ST expressions and remaining FBD forms',
                           'Intermediate byte and word TOD overflow, remaining FRD destination conversions and native status/fault parity'])
