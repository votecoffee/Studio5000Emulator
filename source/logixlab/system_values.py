"""Bounded GSV audit values and explicit source-configuration reads."""
import struct
from .model import ModelError
from .numeric_copy import static_reference
from . import event_status, fault_log, gsv_configuration, gsv_timing, gsv_wall_clock, ladder_message, program_control, task_inhibit


def source(engine,op):
    if (len(op.args)!=4 or any(not isinstance(a,str) for a in op.args)
            or op.args[0].casefold()!='controller' or op.args[1]!=''):
        raise ModelError('GSV supports Controller with an empty instance operand')
    attribute=op.args[2].casefold()
    if attribute=='auditvalue':
        raw=engine.change_detection.attributes(engine.project.sha256).get(27)
    elif attribute=='changestodetect':
        raw=engine.project.controller_configuration.attributes().get(28)
    else:raise ModelError('GSV supports Controller AuditValue and ChangesToDetect only')
    if raw is None:raise ModelError('GSV Controller change-detection value is unavailable')
    return raw


def destination(engine,ref,scope):
    memory=engine.memory
    key,parts,dtype=memory.check_writable(ref,scope)
    if dtype=='LINT' and not isinstance(memory.at(key,parts,mutable=False),(dict,list)):
        return key,[parts],'LINT'
    if dtype=='DINT':
        key,parts,dtype=memory.region(ref,2,scope)
        return key,parts,dtype
    raise ModelError('GSV destination requires a LINT scalar or two contiguous DINT elements')


def legacy(op):
    return (len(op.args)==4 and all(isinstance(a,str) for a in op.args)
            and op.args[0].casefold()=='controller'
            and op.args[2].casefold() in ('auditvalue','changestodetect'))


def validate(engine,op,scope,*,kind='RLL'):
    if fault_log.matches(op):return fault_log.access(engine,op,scope,executing=False,kind=kind)
    if kind != 'RLL' and gsv_configuration.matches_minor_fault_record(op):
        raise ModelError('MinorFaultRecord currently requires ordinary ladder logic')
    if ladder_message.matches_attribute(op):return ladder_message.validate_attribute(engine,op,scope,kind)
    if program_control.matches(op):return program_control.validate(engine,op,scope)
    if event_status.matches(op):return event_status.validate(engine,op,scope)
    if gsv_timing.matches(op):return gsv_timing.validate(engine,op,scope)
    if gsv_wall_clock.matches(op):return gsv_wall_clock.validate(engine,op,scope)
    if not legacy(op):return gsv_configuration.validate(engine,op,scope)
    source(engine,op)
    memory = engine.memory
    previous = memory.structural
    memory.structural = True
    try:
        return destination(engine,op.args[3],scope)
    finally:
        memory.structural = previous


def execute(engine,op,scope,*,check_destination=None):
    if fault_log.matches(op):return fault_log.access(engine,op,scope,executing=True)
    if ladder_message.matches_attribute(op):return ladder_message.execute_attribute(engine,op,scope,check_destination=check_destination)
    if program_control.matches(op):return program_control.execute(engine,op,scope,check_destination=check_destination)
    if event_status.matches(op):
        event_status.execute(engine,op,True,scope,check_destination=check_destination);return
    # Resolve and validate the complete destination before the first write.
    # Indirect indices are re-evaluated each execution; scan rollback retains
    # the previous values if a later instruction fails.
    if gsv_timing.matches(op):
        gsv_timing.execute(engine,op,scope,check_destination=check_destination)
        return
    if gsv_wall_clock.matches(op):
        gsv_wall_clock.execute(engine,op,scope,check_destination=check_destination)
        return
    if not legacy(op):
        gsv_configuration.execute(engine,op,scope,check_destination=check_destination)
        return
    raw=source(engine,op)
    key,parts,dtype=destination(engine,op.args[3],scope)
    if check_destination is not None:
        for path in parts:
            check_destination(key, path)
    values=struct.unpack('<q' if dtype=='LINT' else '<ii',raw)
    for part,value in zip(parts,values,strict=True):engine.memory.store(key,part,value)


def write_effects(engine,op,scope):
    if ladder_message.matches_attribute(op):return ladder_message.attribute_write_effects(engine,op,scope)
    if op.name=='SSV':return []
    if program_control.matches(op):return program_control.write_effects(engine,op,scope)
    if event_status.matches(op):return event_status.write_effects(engine,op,scope)
    if gsv_timing.matches(op):return gsv_timing.write_effects(engine,op,scope)
    if gsv_wall_clock.matches(op):return gsv_wall_clock.write_effects(engine,op,scope)
    if not legacy(op):return gsv_configuration.write_effects(engine,op,scope)
    ref = op.args[3]
    key, paths, _ = validate(engine,op,scope)
    if static_reference(engine.memory, ref, scope, follow_aliases=True):
        return [(key, path) for path in paths]
    # A live subscript can select any element of its enclosing array.
    first = paths[0]
    boundary = next((index for index, part in enumerate(first) if isinstance(part, int)), len(first))
    return [(key, first[:boundary])]


def validate_set(engine, op, scope, *, kind='RLL'):
    if fault_log.matches(op):return fault_log.access(engine,op,scope,executing=False,kind=kind)
    if ladder_message.matches_attribute(op):return ladder_message.validate_attribute(engine,op,scope,kind)
    if gsv_configuration.matches_minor_fault_record(op):
        if kind != 'RLL':
            raise ModelError('MinorFaultRecord currently requires ordinary ladder logic')
        return gsv_configuration.write_minor_fault_record(engine, op, scope, executing=False)
    if gsv_configuration.matches_major_fault_record(op):
        return gsv_configuration.write_major_fault_record(engine, op, scope, executing=False)
    if program_control.matches(op):return program_control.validate(engine,op,scope)
    if gsv_wall_clock.matches(op):return gsv_wall_clock.validate_set(engine,op,scope)
    if gsv_timing.matches(op):return gsv_timing.validate_reset(engine,op,scope)
    if event_status.matches(op):return event_status.validate(engine,op,scope)
    if gsv_configuration.matches_module_set(op):return gsv_configuration.validate_module_set(engine,op,scope)
    return task_inhibit.validate(engine,op,scope)


def execute_set(engine, op, power, scope):
    if not power:return power
    if fault_log.matches(op):
        fault_log.access(engine,op,scope,executing=True)
        return power
    if ladder_message.matches_attribute(op):
        ladder_message.execute_attribute(engine,op,scope)
        return power
    if gsv_configuration.matches_minor_fault_record(op):
        gsv_configuration.write_minor_fault_record(engine, op, scope, executing=True)
        return power
    if gsv_configuration.matches_major_fault_record(op):
        gsv_configuration.write_major_fault_record(engine, op, scope, executing=True)
        return power
    if program_control.matches(op):
        program_control.execute(engine,op,scope)
        return power
    if gsv_wall_clock.matches(op):
        gsv_wall_clock.execute_set(engine,op,scope)
        return power
    if gsv_timing.matches(op):
        gsv_timing.execute_reset(engine,op,scope)
        return power
    if event_status.matches(op):return event_status.execute(engine,op,power,scope)
    if gsv_configuration.matches_module_set(op):
        gsv_configuration.execute_module_set(engine,op,scope)
        return power
    return task_inhibit.execute(engine,op,power,scope)


def description():
    return dict(legacy='Controller AuditValue/ChangesToDetect into LINT or two DINT elements. Structural preflight defers live indices and full writes establish omitted destinations.',
                configuration=gsv_configuration.description(), wall_clock=gsv_wall_clock.description(),
                timing=gsv_timing.description(), event_status=event_status.description(),
                minor_fault_log='Ladder FaultLog MinorFaultBits DINT access and MinorEvents INT read or zero reset; modeled instruction minor faults set bit 4 and increment the controller-wide count.',
                message_path='Ladder and ST Message ConnectionPath read/write a length-prefixed 82-byte SINT window; short live base-array sources/destinations report Type 4 Code 6/7.',
                message_timeout='Ladder and ST Message UnconnectedTimeout and connected ConnectionRate use DINT or TIME32 microseconds; connected TimeoutMultiplier uses SINT.',
                array_recovery='A cleared Type 4 Code 20 in a whole-project ladder scan skips the GSV write or SSV update',
                aoi_prescan='A reached omitted GSV destination or SSV source index preserves the destination or setting and skips the rest of the authored ladder AOI invocation.',
                ssv=True, task_inhibition=task_inhibit.description(), task_rate=task_inhibit.rate_description(),
                task_priority=task_inhibit.priority_description(),
                task_watchdog=task_inhibit.watchdog_description(), task_output_update=task_inhibit.output_update_description())
