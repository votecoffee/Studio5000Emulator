"""Bounded INC iteration; hidden progress is simulator state, not a native bit."""
from . import control_operations as controls
from .model import ArrayBoundsError, ModelError, UnknownValueError
from .numeric_copy import static_reference


def source_control(engine,key):
    name,parts=key
    saved=engine.project.initial[name]
    for part in parts:saved=saved[part]
    return saved


def completed_source(saved):
    return (saved['DN'] is True and saved['ER'] is False
            and all(type(saved[flag]) is bool for flag in controls.FLAGS)
            and type(saved['LEN']) is int and type(saved['POS']) is int
            and 0 <= saved['POS'] <= saved['LEN'])


def partial_source(saved, *, search):
    if (type(saved['EN']) is not bool or type(saved['LEN']) is not int
            or type(saved['POS']) is not int or not 0 <= saved['POS'] < saved['LEN'] - 1):
        return False
    # At zero, a disabled match is indistinguishable from completed false cleanup.
    if (search and saved['FD'] is True and type(saved['IN']) is bool
            and (saved['EN'] or (saved['POS'] > 0 and not saved['IN']))):
        return all(saved[flag] is False for flag in controls.FLAGS if flag not in ('EN', 'FD', 'IN'))
    return saved['POS'] > 0 and all(saved[flag] is False for flag in controls.FLAGS if flag != 'EN')


def identity(engine, ref, scope):
    key, parts, _ = engine.memory.resolve(ref, scope)
    return key, tuple(parts)


def preflight(engine, ref, scope, *, search=False):
    memory = engine.memory
    # AOI inputs and indirect caller arguments select CONTROL at the call.
    if scope in memory.frames and not static_reference(
        memory, ref, scope, follow_aliases=True, follow_bindings=True,
    ):
        return
    try:
        key = identity(engine, ref, scope)
    except (ArrayBoundsError, UnknownValueError):
        # Shape and literal indices were already checked structurally.
        # A late-bound selection still needs validation when it executes.
        return
    validate_source(source_control(engine, key), search=search)


def validate_source(saved, *, search):
    if completed_source(saved) or partial_source(saved, search=search):return
    if (type(saved['POS']) is not int or saved['POS']!=0
            or any(saved[flag] is not False for flag in controls.FLAGS)):
        raise ModelError('INC requires an idle source CONTROL, a known completed one, a clean nonzero position, or a saved FSC match; saved hidden progress is unavailable')


def execute(engine, name, power, obj, key, update_control, operation):
    saved = source_control(engine, key)
    search = name == 'FSC'
    validate_source(saved, search=search)
    if controls.flag(obj,'ER') or (search and controls.flag(obj,'IN')):return power
    if controls.flag(obj,'DN'):
        if not power:
            update_control(dict(EN=False, DN=False, POS=0))
            engine.set_instruction_flag(engine._file_incremental, key, False)
            engine.set_instruction_flag(engine._file_arithmetic_retry, key, False)
        return power
    if key not in engine._file_incremental and key not in engine._file_arithmetic_retry and completed_source(saved) and controls.integer(obj,'POS') != 0:
        raise ModelError('Imported completed INC requires completed false cleanup or RES before nonzero resume; saved hidden progress is unavailable')
    enabled=controls.flag(obj,'EN')
    if (partial_source(saved, search=search) and key not in engine._file_incremental
            and key not in engine._file_arithmetic_retry):
        position = controls.integer(obj, 'POS')
        # When the saved match is at zero, FD distinguishes it from RES.
        saved_position = position == saved['POS'] and (position != 0 or controls.flag(obj, 'FD'))
        if saved_position and (enabled or not saved['EN']):
            engine.set_instruction_flag(engine._file_incremental, key, True)
        elif power and (position != 0 or search and controls.flag(obj, 'FD')):
            raise ModelError('Imported partial INC requires its saved enable and position, or RES before restarting')
    if not power:
        update_control({'EN': False})
        return False
    length,position=controls.file_cursor(obj, name + ' INC')
    if length>controls.MAX_ELEMENTS:raise ModelError(name+' INC exceeds the 4096-element software limit')
    if enabled:return True
    start=position+int(key in engine._file_incremental and key not in engine._file_arithmetic_retry)
    update_control(dict(EN=True, FD=False) if search else {'EN': True})
    if start>=length:
        update_control({'DN': True})
        return True
    update_control({'POS': start})
    engine.budget-=1
    if engine.budget<0:raise ModelError(name+' INC instruction budget exceeded')
    result=operation()
    engine.set_instruction_flag(engine._file_incremental, key, True)
    engine.set_instruction_flag(engine._file_arithmetic_retry, key, False)
    if search and result:update_control(dict(FD=True, IN=True))
    if start==length-1:update_control({'DN': True})
    return True


def description():
    return dict(edge='One element per observed false-to-true EN transition; held true does not iterate',
                startup='Idle source CONTROL, completed CONTROL, or a saved CONTROL with known EN, 0 < POS < LEN-1 and all other flags clear. INC advances after an observed or saved false scan.',
                saved_search_match='FSC can restore an incomplete match with FD set and 0 <= POS < LEN-1. Clear a set IN and observe a new rising edge to continue. If EN and IN were saved clear, a nonzero position resumes on the first true scan.',
                control_selection='Indirect AOI indices and caller bindings are checked at the reached call. Unavailable saved indices also defer eligibility to execution.',
                progress='Canonical CONTROL identity, including aliases/selected members; separate from public flags',
                lifecycle='False partial clears EN; false completed with no inhibit clears DN/POS/progress; RES clears progress',
                persistence='Transactional simulator state retained across Run entry and routine replacement; not serialized as native CONTROL bits',
                native_internal_state_parity=False)
