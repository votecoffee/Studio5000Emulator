"""Instruction-time output and produced-tag samples, plus task-end module samples."""
import copy
import re

from . import gsv_configuration
from .integer_math import CONTROLLERS
from .model import ModelError, dimensions, unknown_shape

SCALARS = frozenset(('BOOL','SINT','INT','DINT','USINT','UINT','UDINT','REAL'))
MAX_CELLS = 64


def produced_event_setting(project, element, tag, dims, decorated):
    """Keep the event setting from an explicitly represented Produced tag."""
    if (project.version != '35' or project.processor.upper() not in CONTROLLERS
            or tag.scope or tag.tag_class != 'Standard' or tag.alias or tag.constant
            or not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]{0,39}', tag.name or '')
            or tag.dtype.upper() not in ('DINT', 'REAL') or (dims and (len(dims) != 1 or dims[0] > 125))):
        raise ModelError('Produced tag requires a writable Standard v35 ControlLogix 5580 controller DINT or REAL scalar or flat array of at most 125 elements')
    if (decorated is not None and (len(decorated) != 1
            or decorated[0].get('DataType', '').upper() != tag.dtype.upper()
            or decorated[0].tag != ('Array' if dims else 'DataValue'))):
        raise ModelError('Produced tag requires matching decorated data type and shape')
    if decorated is None:
        tag.value = unknown_shape(tag.value)
    configs = element.findall('ProduceInfo')
    if (len(configs) != 1 or len(configs[0]) or (configs[0].text or '').strip()
            or not re.fullmatch(r'[1-9][0-9]{0,8}', configs[0].get('ProduceCount', ''))
            or configs[0].get('ProgrammaticallySendEventTrigger', 'false') not in ('true', 'false')
            or any(node.tag.rsplit('}', 1)[-1].casefold() == 'produceinfo' and node is not configs[0]
                   for node in element.iter())):
        raise ModelError('Produced tag requires one canonical ProduceInfo with a positive ProduceCount and a Boolean event setting')
    return configs[0].get('ProgrammaticallySendEventTrigger') == 'true'


def validate(engine, op, scope):
    project = engine.project
    if (engine.mode != 'project' or project.version != '35' or project.processor.upper() not in CONTROLLERS
            or scope in engine.memory.frames):
        raise ModelError('IOT requires a whole-project v35 ControlLogix 5580 ladder or Structured Text scan outside an AOI')
    ref = op.args[0]
    produced = project.tags.get(ref.casefold())
    if produced is not None and produced.produced_event is not None:
        key, _, _ = engine.memory.resolve(ref, scope)
        if key != produced.key.casefold() or not project.task_configuration.source_complete:
            raise ModelError('IOT requires a whole controller-scoped Produced tag from a complete project')
        if not produced.produced_event:
            raise ModelError('IOT on a Produced tag requires ProgrammaticallySendEventTrigger="true"')
        return key, produced, None
    return bind(engine, ref, scope)


def bind(engine, ref, scope=''):
    project = engine.project
    module = project.io_map.image_module(ref, direction='o')
    if module is None or module.inhibited is None:
        raise ModelError('IOT requires a whole output tag for a qualified local slot, named IPv4 module or remote rack slot with explicit Inhibited setting')
    memory = engine.memory
    key, _, dtype = memory.resolve(ref,scope)
    tag = project.tags[key]
    if key != ref.casefold() or tag.scope or tag.alias or tag.constant or tag.tag_class != 'Standard':
        raise ModelError('IOT requires a directly represented Standard controller output tag')
    value = memory.values[key]
    if dtype in SCALARS and not isinstance(value,dict):
        if not isinstance(value,list) or (0 < len(value) <= MAX_CELLS and not any(
                isinstance(cell,(list,dict)) for cell in value)):
            return key, tag, module
    definition = project.udts.get(dtype.casefold())
    if isinstance(value,dict) and definition is not None and definition.get('Class') == 'User':
        members = definition.findall('./Members/Member')
        if (0 < len(members) <= MAX_CELLS and len(members) == len(value)
                and all(member.get('DataType') in SCALARS and not dimensions(member.get('Dimension','0'))
                        and member.get('Hidden','false').casefold() == 'false'
                        and 'Target' not in member.attrib and 'BitNumber' not in member.attrib
                        for member in members)):
            return key, tag, module
    raise ModelError('IOT requires a supported scalar, flat array or flat user record of at most 64 cells')


def capture(engine, binding, pending, committed, *, task=None):
    key, tag, module = binding
    if module is None:
        metadata = dict(source='Produced Tag', event_trigger=True)
    else:
        status, _, _ = gsv_configuration._module_connection_state(engine,module,engine.project.io_map.named_module)
        if status != gsv_configuration.MODULE_RUNNING:
            return
        metadata = dict(module=module.display_name or module.name)
    value = engine.memory.values[key]
    cells = value.values() if isinstance(value,dict) else value if isinstance(value,list) else (value,)
    if any(cell is None for cell in cells):
        if task is None:
            raise ModelError('IOT output contains unknown data')
        return
    previous = pending.get(key) or committed.get(key)
    sequence = previous['sequence'] + 1 if previous else 1
    pending[key] = dict(**metadata,tag=tag.key,value=copy.deepcopy(value),
                        sequence=sequence,scan=engine.scan_count+1,simulation_ms=engine.time_ms)
    if task is not None:
        pending[key]['task'] = task


def execute(engine, op, scope):
    capture(engine, validate(engine, op, scope), engine._immediate_output_advance, engine.immediate_outputs)


def task_plan(engine):
    project = engine.project
    scheduler = engine._task_scheduler
    if (engine.blockers or scheduler is None or not project.io_map.module_settings
            or project.version != '35' or project.processor.upper() not in CONTROLLERS):
        return {}, ()
    # Task attribute 18 is the imported DINT DisableUpdateOutputs setting.
    tasks = {}
    for task in scheduler.tasks:
        raw = project.task_configuration.attributes(task.name, source_sha256=project.sha256).get(18)
        if raw is not None:
            tasks[task.name] = raw != bytes(4)
    targets = []
    if tasks:
        for tag in project.tags.values():
            if tag.scope or not tag.key.lower().endswith(':o'):
                continue
            try:
                targets.append(bind(engine, tag.key))
            except ModelError:
                continue  # Unsupported tags do not block ordinary task execution.
    return tasks if targets else {}, tuple(targets)


def description():
    return dict(instruction='IOT',language='RLL/ST',scope='v35 5580 whole-project local slots, named IPv4 modules and qualified remote rack slots',
                connection='Module outputs require an effectively Running simulated module',
                produced='Explicitly event-enabled DINT or REAL controller Produced tags publish software snapshots with event_trigger=true',
                delivery='Latest instruction-time output per tag, published after scan commit',
                task_outputs='Latest task-end images for qualified running modules when the effective DisableUpdateOutputs flag is zero; unknown images are skipped',
                wire_packets=False,rpi_timing=False,native_runtime_parity=False)
