"""Task diagnostics for modeled Event dispatch and serial Periodic releases."""
import struct
from .model import ModelError
from . import event_tasks
from .gsv_configuration import current_instance, read_caller_context
from .numeric_copy import static_reference

MASK=0x5


def matches(op):
    return (len(op.args)>=3 and all(isinstance(a,str) for a in op.args[:3])
            and op.args[0].casefold()=='task' and op.args[2].casefold() in ('status','overlapcount'))


def initial(engine):
    try:event_tasks.profile(engine.project)
    except ModelError:return {}
    return {t.name.casefold():0 for t in engine._task_scheduler.tasks if t.kind=='Event'}


def target(engine,op,scope,*,executing=False):
    if len(op.args)!=4 or any(not isinstance(a,str) for a in op.args) or not matches(op):
        raise ModelError('Task diagnostics require Task, a Periodic or Event task name/THIS, Status/OverlapCount and a DINT tag')
    event_tasks.profile(engine.project)
    if op.name == 'GSV' and op.args[1].casefold() == 'this':
        scope, executing = read_caller_context(engine, scope, executing)
    # Validate the scheduled caller, even when the target is explicitly named.
    current_instance(engine,'Program','THIS',scope,executing=executing,allow_event=True)
    name=current_instance(engine,'Task',op.args[1],scope,executing=executing,allow_event=True)
    scheduler=engine._task_scheduler
    index=next((i for i,t in enumerate(scheduler.tasks) if t.name.casefold()==name.casefold()),None)
    if index is None or (scheduler.tasks[index].kind != 'Periodic' and index not in scheduler.event_timeouts):
        raise ModelError('Task diagnostics require a qualified Periodic or Event target')
    return index,scheduler.tasks[index].name.casefold()


def operand(engine,op,scope):
    memory=engine.memory
    key,parts,dtype=(memory.check_writable(op.args[3],scope) if op.name=='GSV' else memory.resolve(op.args[3],scope))
    if dtype!='DINT' or isinstance(memory.at(key,parts),(dict,list,bool)):
        raise ModelError('Task Status and OverlapCount require one exact scalar DINT tag')
    return key,parts


def validate(engine,op,scope):
    target(engine,op,scope);memory=engine.memory;previous=memory.structural;memory.structural=True
    try:
        key,parts=operand(engine,op,scope);return key,[parts],'DINT'
    finally:memory.structural=previous


def values(engine):
    dispatch=engine._event_dispatch
    return dispatch.status if dispatch is not None else engine._task_event_status


def overlap_counts(engine):
    scheduler=engine._task_scheduler
    if scheduler is None:return {}
    counts=engine._event_dispatch.overlap_counts if engine._event_dispatch is not None else scheduler.overlaps
    return {t.name.casefold():counts[i] for i,t in enumerate(scheduler.tasks) if t.kind=='Event'}


def execute(engine,op,power,scope, *, check_destination=None):
    if not power:return power
    index,name=target(engine,op,scope,executing=True);key,parts=operand(engine,op,scope)
    if op.name == 'GSV' and check_destination is not None:
        check_destination(key, parts)
    if engine._task_scheduler.tasks[index].kind == 'Periodic':
        # Periodic releases run serially and cannot overlap in this scheduler.
        if op.name == 'GSV':
            engine.memory.store(key, parts, 0)
        else:
            value = engine.memory.read(op.args[3], scope)
            if type(value) is not int or value != 0:
                raise ModelError(f'SSV Periodic Task {op.args[2]} supports a known DINT reset zero only')
        return power

    if op.args[2].casefold()=='overlapcount':
        if op.name=='GSV':
            count=overlap_counts(engine)[name]
            if not 0<=count<1<<32:raise ModelError('Event Task OverlapCount word is unavailable')
            engine.memory.store(key,parts,struct.unpack('<i',struct.pack('<I',count))[0])
        else:
            dispatch=engine._event_dispatch
            if dispatch is None:raise ModelError('SSV Event Task OverlapCount requires an active advance')
            value=engine.memory.read(op.args[3],scope)
            if type(value) is not int:raise ModelError('SSV Event Task OverlapCount requires a known DINT')
            if value!=0:raise ModelError('SSV Event Task OverlapCount supports reset zero only')
            dispatch.overlap_counts[index]=0
        return power
    state=values(engine)
    if name not in state:raise ModelError('Event Task Status is unavailable')
    if op.name=='GSV':engine.memory.store(key,parts,state[name])
    else:
        if engine._event_dispatch is None:raise ModelError('SSV Event Task Status requires an active advance')
        value=engine.memory.read(op.args[3],scope)
        if type(value) is not int:raise ModelError('SSV Event Task Status requires a known DINT')
        mask=MASK if event_tasks.timeout_settings(engine)[index].period_ms is None else MASK|2
        if value & ~mask:
            raise ModelError('SSV Event Task Status supports only EVENT, qualified timeout and active-overlap bits')
        state[name]=value
    return power


def write_effects(engine,op,scope):
    memory=engine.memory;previous=memory.structural;memory.structural=True
    try:
        key,paths,_=validate(engine,op,scope)
        if static_reference(memory,op.args[3],scope):return [(key,p) for p in paths]
        parts=paths[0];boundary=next((i for i,p in enumerate(parts) if isinstance(p,int)),len(parts))
        return [(key,parts[:boundary])]
    finally:memory.structural=previous


def description():
    return dict(profile='v35-5580-logical-Event-Task-Status',languages=['RLL','ST'],
                attributes=['Status','OverlapCount'],
                overlap_count='Live active-request counter; exact DINT zero reset; independent of Status bits; DWORD availability without wrapping',
                overlap_lifecycle='Existing scheduler diagnostic: zero at Run entry/reset/load; detached replacement preserves committed counters',
                bits={'0':'Accepted EVENT instruction request','1':'Event timeout dispatch','2':'Discarded request while target is active'},
                visibility='Live within an advance; latched until supported SSV replacement; reset/reload initializes zero',
                setters='Exact DINT replacement of modeled bits; bit 1 requires a defined timeout period; source retained',
                contexts='Ordinary scheduled Programs may use a name or THIS; their Standard AOIs can read through THIS',
                periodic='Named or THIS Periodic targets read zero for Status/OverlapCount under serial scheduling and accept exact DINT zero resets',
                duplicates='Pending requests still coalesce; they do not set the active-overlap bit',
                rollback='Status and task/data progress commit only with a successful complete advance',
                native_protocol_expanded=False,native_runtime_parity=False,
                remaining=['External event sources and other Task status bits','Periodic overlap modeling and Continuous/Safety status',
                           'AOI setters, isolated harnesses and native pending/interrupt/status/fault/lifecycle parity'])
