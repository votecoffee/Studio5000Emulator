"""DINT ladder DTR, including reference updates on false scans and prescan."""
from .bit_transfer import operand, unsigned
from .integer_math import CONTROLLERS, bit_value
from .model import ArrayBoundsError, ModelError, UnknownValueError


def validate(memory, op, scope):
    if memory.project.version != '35' or memory.project.processor.upper() not in CONTROLLERS:
        raise ModelError('DTR requires the v35 ControlLogix 5580 software profile')
    for index, ref in enumerate(op.args):
        if operand(memory, ref, scope, destination=index == 2, radix=True) != 32:
            raise ModelError('DTR requires DINT scalar source, mask and writable reference')


def preflight(memory, op, scope):
    previous = memory.structural, memory.structural_constant_indices
    try:
        memory.structural = memory.structural_constant_indices = True
        validate(memory, op, scope)
    finally:
        memory.structural, memory.structural_constant_indices = previous


def prescan(memory, op, scope):
    try:
        validate(memory, op, scope)
    except (ArrayBoundsError, UnknownValueError):
        # An unavailable address prevents the prescan reference refresh.
        return
    _transition(memory, op, False, scope)


def execute(memory, op, power, scope):
    validate(memory, op, scope)
    return _transition(memory, op, power, scope)


def _transition(memory, op, power, scope):
    source, mask, reference = op.args
    # Read all required values before writing, including aliased operands.
    try:
        mask_bits = unsigned(memory, mask, scope, 32, radix=True)
    except UnknownValueError as error:
        try:
            source_bits = unsigned(memory, source, scope, 32, radix=True)
        except UnknownValueError:
            raise error from None
        if source_bits:
            raise
        mask_bits = 0
    try:
        masked = unsigned(memory, source, scope, 32, radix=True) & mask_bits if mask_bits else 0
    except UnknownValueError:
        if mask_bits != 0xffffffff:
            raise
        target = memory.check_writable(reference, scope)
        if power:
            if memory.resolve(source, scope) != target:
                raise
        else:
            key, parts, _ = target
            memory.store(key, parts, None)
        return False
    changed = power and masked != unsigned(memory, reference, scope, 32)
    if not power or changed:
        memory.write(reference, bit_value(masked, 'DINT'), scope)
    return bool(changed)


def description():
    return dict(profile='v35-5580-DTR', language='RLL', instructions=['DTR'],
                operands='DINT source/mask tags, signed decimal immediates or grouped 32-bit radix words; writable DINT scalar reference',
                comparison='Masked source compared against the complete prior reference',
                true_scan='Changed comparison energizes rung-out and replaces reference with masked source',
                false_scan='Replace reference with masked source; rung-out remains false',
                prescan='Replace reference with masked source when all operand addresses resolve. Skip the write for an omitted or out-of-bounds subscript.',
                aoi_prescan='A reached omitted operand index preserves the reference and skips the rest of the authored ladder AOI invocation.',
                unknowns='After address validation, a known zero source or mask determines the masked source even if the other value was omitted. Full masks can copy an omitted source on false/prescan or compare the same omitted DINT on true. Required unknown values still fault.',
                array_recovery='A cleared Type 4 Code 20 during a whole-project scan skips the reference write',
                native_runtime_parity=False,
                remaining=['Other controller profiles', 'Complete native operand, status and fault parity'])
