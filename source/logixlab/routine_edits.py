"""Atomic Program-mode RLL replacement in the custom execution model.

The original file hash remains the catalog binding. A separate runtime revision
and digest identify edited logic. No native ELF executes and no ACD is written.
"""
import copy
import hashlib
import json
from collections import Counter
from .function_blocks import INSTRUCTION_KINDS
from .model import ModelError,operations
from .routine_source import candidate_project,validate_plan,SourceError
from .runtime import Engine


def replacement_engine(engine, project):
    # The new logic and all mutable scan state are prepared before publication.
    # AOI planning resolves concrete instance and InOut addresses. Build
    # these frames with the carried values before previewing prescan.
    starting_values=engine.memory.values if project.aois else None
    candidate=Engine(project,engine.mode,engine.selected,defer_prescan=True,
                     coordinated_clock=engine.coordinated_clock,application_instance_id=engine.application_instance_id,
                     network_binding=engine.network_binding,starting_values=starting_values)
    if candidate.blockers:
        raise ModelError('Candidate routine execution is blocked: ' + candidate.blockers[0])
    if starting_values is None:candidate.memory.values=copy.deepcopy(engine.memory.values)
    candidate.memory.first_scan=engine.memory.first_scan
    candidate._module_modes=engine._module_modes.copy()
    candidate._module_connections=engine._module_connections.copy()
    candidate._pending_module_events=engine._pending_module_events.copy()
    candidate.task_outputs=copy.deepcopy(engine.task_outputs)
    candidate._messages=engine._messages.copy()
    for name in ('scan_count','time_ms','last_timer','trace','changes','prescan_count','last_cleared_module_fault',
                 'last_cleared_program_fault','_minor_fault_records','_minor_fault_log','_initial_prescan_pending','_program_scanned','_disabled_programs','_activation_prescan_pending','_file_incremental','_file_arithmetic_retry','_st_counter_edges','_st_oneshot_edges','instruction_limit','budget','_program_timings','_task_measurements','_task_scan_timings','_task_event_status','_native_fault_history_uncertain'):
        setattr(candidate,name,copy.deepcopy(getattr(engine,name)))
    if candidate._task_scheduler is not None and engine._task_scheduler is not None:
        candidate._task_scheduler.continue_from(engine._task_scheduler)
    candidate.change_detection=copy.deepcopy(engine.change_detection)
    candidate._apply_prescan(preview=True)
    return candidate


def record_revision(previous, project, key, base_revision, *, rung_origins=None):
    project.instruction_counts=Counter(op.name for r in project.routines.values() for rung in r.rungs for op in operations(rung['nodes']))
    project.instruction_counts.update(node['type'] for r in project.routines.values() if r.kind=='FBD'
                                      for node in r.diagram.get('nodes',[]) if node['kind'] in INSTRUCTION_KINDS)
    prior_edited=set(getattr(previous,'runtime_edited_routines',()))
    origins=dict(getattr(previous,'runtime_rung_origins',{}))
    if rung_origins is not None:
        origins[key]=rung_origins
    else:
        origins.pop(key,None)
    project.runtime_rung_origins=origins
    project.runtime_revision=base_revision+1
    project.runtime_edited_routines=tuple(sorted(prior_edited|{key}))
    content=[]
    for name,routine in sorted(project.routines.items()):
        if routine.kind=='FBD':
            payload=routine.diagram
        elif rung_origins is not None or name in origins:
            payload=[(r['number'],r['text'],r['comment']) for r in routine.rungs]
            if name in origins:
                payload=(payload,origins[name])
        else:
            payload=[r['text'] for r in routine.rungs]
        content.append((name,routine.kind,payload))
    project.runtime_logic_sha256=hashlib.sha256(json.dumps(content,separators=(',',':')).encode()).hexdigest()


def prepare(engine,source,neutral,program,base_revision,*,native_source=None,native_target=None,native_metadata=None):
    if (engine.mode!='project' or engine.blockers or engine.fault or engine.project.aois
            or engine.calls.stack or engine.memory.frames):
        raise ModelError('Routine replacement requires an executable ordinary project')
    if type(base_revision) is not int or base_revision!=getattr(engine.project,'runtime_revision',0):
        raise ModelError('Active logic changed during edit preparation')
    try:
        validate_plan(source,neutral,engine.project,program)
        project,key=candidate_project(source,neutral,engine.project,program)
    except SourceError as error:raise ModelError(str(error)) from error
    if project.routines[key].kind!='RLL':raise ModelError('Only RLL routine replacement is supported')
    candidate=replacement_engine(engine,project)
    record_revision(engine.project,project,key,base_revision)
    from .accepted_routine_source import retain
    try:project.runtime_native_sources=retain(engine.project,project,key,source,native_source,native_target)
    except SourceError as error:raise ModelError(str(error)) from error
    installed=getattr(engine,'installed_download',None)
    if installed is not None:
        from .download_image import ImageError
        try:candidate.installed_download=installed.after_routine_edit(engine.project,project,
            native_source=native_source,native_target=native_target,native_metadata=native_metadata,key=key)
        except ImageError as error:raise ModelError(str(error)) from error
    return candidate,{'applied':True,'revision':project.runtime_revision,'logic_sha256':project.runtime_logic_sha256,
                      'rung_count':len(neutral),'native_code_executed':False,'file_written':False}


def description(app):
    from .accepted_routine_source import description as source_description
    from .ladder_drafts import apply_available

    project=app.engine.project if app.engine else None
    revision=getattr(project,'runtime_revision',0)
    return {'enabled':app.allow_routine_edits,'profile':'standard_rll_program_mode',
            'revision':revision,'modified':revision>0,'logic_sha256':getattr(project,'runtime_logic_sha256',None),
            'edited_routines':list(getattr(project,'runtime_edited_routines',())),
            'l5x_export_available':revision>0,'draft_apply_available':apply_available(app.engine),
            'native_source_readback':source_description(project),
            'persistence':'memory_only','test_untest_assemble':False,'native_code_execution':False}
