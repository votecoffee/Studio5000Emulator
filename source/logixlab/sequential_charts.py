"""Sequential and selection paths with one active step per chart."""
from dataclasses import dataclass
import re

from .integer_math import CONTROLLERS
from .model import ModelError, Routine
from .structured import Parser, walk

STEP_FIELDS = {'X': 'BOOL', 'FS': 'BOOL', 'T': 'DINT', 'PRE': 'DINT', 'DN': 'BOOL'}
ACTION_FIELDS = {'A': 'BOOL', 'Q': 'BOOL'}
MAX_NODES = 1024
REFERENCE = re.compile(r'[A-Za-z_]\w*(?:\[\d+(?:,\s*\d+)*\]|\.[A-Za-z_]\w*)*')


def st_source(content):
    if content is None or any(child.tag != 'Line' for child in content):
        raise ModelError('SFC condition or action requires exported STContent')
    lines = []
    for index, line in enumerate(content):
        source = (line.text or '').strip('\r\n')
        if line.get('Number') != str(index) or '\n' in source or '\r' in source:
            raise ModelError('SFC STContent requires one source line per sequential Line')
        lines.append(source)
    return '\n'.join(lines)


def operand(element, *, optional=False):
    name = element.get('Operand', '').strip()
    if not name and optional:
        return ''
    if not REFERENCE.fullmatch(name):
        raise ModelError(f'SFC {element.tag} requires a statically addressed backing tag')
    return name


def element_id(element):
    value = element.get('ID', '')
    if not re.fullmatch(r'0|[1-9][0-9]{0,9}', value) or int(value) > 0xffffffff:
        raise ModelError('SFC elements require unsigned numeric IDs')
    return value


def compile_links(nodes, branches, links, initial):
    roles = {identity: node['kind'] for identity, node in nodes.items()}
    converging_legs = {}
    for identity, branch in branches.items():
        flow, legs = branch
        roles[identity] = flow
        for leg in legs:
            roles[leg] = flow + 'Leg'
            if flow == 'Converge':
                converging_legs[leg] = identity

    allowed = {
        'Step': {'Transition', 'Diverge'},
        'DivergeLeg': {'Transition'},
        'Transition': {'Step', 'Stop', 'ConvergeLeg'},
        'Converge': {'Step', 'Stop'},
    }
    successors, incoming = {}, set()
    for start, target in links:
        target_role = roles.get(target)
        if target_role not in allowed.get(roles.get(start), ()):
            raise ModelError('Invalid SFC directed link between chart elements')
        if start in successors or (target in incoming and target_role not in ('Step', 'Stop')):
            raise ModelError('SFC element has conflicting directed links')
        successors[start] = target
        incoming.add(target)
    for identity, role in roles.items():
        if (role in allowed and identity not in successors
                or role in ('Diverge', 'Transition', 'ConvergeLeg') and identity not in incoming):
            raise ModelError(f'SFC chart has an unconnected {role} element')

    choices, targets = {}, {}
    for identity, node in nodes.items():
        if node['kind'] == 'Step':
            destination = successors[identity]
            if roles[destination] == 'Diverge':
                transitions = [successors[leg] for leg in branches[destination][1]]
                coordinates = [nodes[item]['x'] for item in transitions]
                if None in coordinates or len(set(coordinates)) != len(coordinates):
                    raise ModelError('Default SFC selection priority requires distinct transition X positions')
                choices[identity] = sorted(transitions, key=lambda item: nodes[item]['x'])
            else:
                choices[identity] = [destination]
        elif node['kind'] == 'Transition':
            destination = successors[identity]
            if destination in converging_legs:
                destination = successors[converging_legs[destination]]
            targets[identity] = destination

    # Preserve the existing single-successor representation for sequential charts.
    paths = targets | {step: options[0] for step, options in choices.items() if len(options) == 1}
    ordered = {}
    pending = [initial]
    while pending:
        identity = pending.pop()
        if identity in ordered:
            continue
        ordered[identity] = nodes[identity]
        if identity in choices:
            pending.extend(reversed(choices[identity]))
        elif identity in targets:
            pending.append(targets[identity])
    if len(ordered) != len(nodes):
        raise ModelError('SFC chart contains unreachable elements')
    return {'initial': initial, 'nodes': ordered, 'order': list(ordered),
            'links': paths, 'choices': choices}


def parse(source, routine):
    contents = source.findall('SFCContent')
    if len(contents) != 1 or contents[0].get('OnlineEditType') not in (None, 'Original'):
        raise ModelError('SFC requires one saved, readable SFCContent')
    nodes, links, actions, branches = {}, [], {}, {}
    used_ids = set()
    initial = None
    for element in contents[0]:
        kind = element.tag
        if kind in ('TextBox', 'Attachment'):
            continue
        if kind == 'DirectedLink':
            links.append((element.get('FromID'), element.get('ToID')))
            continue
        if kind not in ('Step', 'Transition', 'Stop', 'Branch'):
            raise ModelError(f'SFC {kind} is outside the sequential chart profile')
        identity = element_id(element)
        if identity in used_ids or len(used_ids) >= MAX_NODES:
            raise ModelError('Duplicate SFC element ID or chart size limit exceeded')
        used_ids.add(identity)
        if kind == 'Branch':
            flow = element.get('BranchFlow')
            if (element.get('BranchType') != 'Selection' or flow not in ('Diverge', 'Converge')
                    or element.get('Priority', 'Default') != 'Default' or 'Force' in element.attrib):
                raise ModelError('SFC Branch requires default-priority selection diverge or converge')
            legs = []
            for leg in element:
                if leg.tag != 'Leg' or 'Force' in leg.attrib:
                    raise ModelError('SFC selection branches require unforced Leg elements')
                leg_id = element_id(leg)
                if leg_id in used_ids or len(used_ids) >= MAX_NODES:
                    raise ModelError('Duplicate SFC leg ID or chart size limit exceeded')
                used_ids.add(leg_id)
                legs.append(leg_id)
            if len(legs) < 2:
                raise ModelError('SFC selection branches require at least two legs')
            branches[identity] = (flow, legs)
            continue
        name = operand(element, optional=kind == 'Transition')
        node = {'id': identity, 'kind': kind, 'operand': name}
        nodes[identity] = node
        if 'Force' in element.attrib:
            raise ModelError('SFC forces are outside the sequential chart profile')
        if kind == 'Step':
            if element.get('InitialStep', 'false').lower() == 'true':
                if initial is not None:
                    raise ModelError('SFC requires exactly one initial step')
                initial = identity
            if any(element.get(field, 'false').lower() == 'true' for field in
                   ('PresetUsesExpr', 'LimitHighUsesExpr', 'LimitLowUsesExpr')):
                raise ModelError('SFC step timing expressions are unsupported')
            node['actions'] = []
            for action in element:
                if action.tag != 'Action':
                    raise ModelError(f'SFC Step child {action.tag} is unsupported')
                action_id = element_id(action)
                if action_id in used_ids or len(used_ids) >= MAX_NODES:
                    raise ModelError('Duplicate SFC action ID or chart size limit exceeded')
                used_ids.add(action_id)
                if action.get('Qualifier') not in ('NonStored', 'N'):
                    raise ModelError('SFC actions require the NonStored (N) qualifier')
                boolean = action.get('IsBoolean', 'false').lower() == 'true'
                text = '' if boolean else st_source(action.find('Body/STContent'))
                if boolean and action.find('Body') is not None:
                    raise ModelError('SFC Boolean actions cannot contain an ST body')
                if not boolean:
                    statements = Parser(text).parse()
                    if any(statement.kind == 'call' for statement in walk(statements)):
                        raise ModelError('SFC action bodies currently support ST statements without calls')
                    actions[action_id] = Routine(routine.program, routine.name, 'ST', statements=statements)
                node['actions'].append({'id': action_id, 'operand': operand(action), 'source': text})
        elif kind == 'Transition':
            x = element.get('X', '')
            node['x'] = int(x) if re.fullmatch(r'[0-9]{1,10}', x) else None
            condition = st_source(element.find('Condition/STContent')).strip()
            node['condition'] = condition.removesuffix(';').rstrip()
            if not node['condition']:
                raise ModelError('SFC transition condition is empty')
    if initial is None:
        raise ModelError('SFC requires exactly one initial step')
    diagram = compile_links(nodes, branches, links, initial)
    routine.sfc_actions = actions
    return diagram


@dataclass(frozen=True)
class StepState:
    active: str
    started_ms: int | None = None
    done: bool = False


class SequentialCharts:
    def __init__(self, engine):
        self.engine = engine
        self.positions = {}
        self.backing_tags = {}

    def validate(self, routine, scope):
        project = self.engine.project
        if project.version != '35' or project.processor.upper() not in CONTROLLERS:
            raise ModelError('SFC execution requires the v35 ControlLogix 5580 profile')
        settings = project.sfc_settings
        if (settings['execution'] != 'CurrentActive' or settings['last_scan'] != 'DontScan'
                or settings['restart'] not in ('InitialStep', 'MostRecent')):
            raise ModelError('SFC execution requires CurrentActive and DontScan with a supported restart position')
        memory, structured = self.engine.memory, self.engine.structured
        claims = {}

        def check(name, dtype, fields):
            key, parts, actual = memory.check_writable(name, scope)
            identity = (key, tuple(parts))
            if actual != dtype or (not fields and isinstance(memory.at(key, parts, mutable=False), (list, dict))):
                raise ModelError(f'SFC operand {name} requires scalar {dtype}')
            if identity in claims or identity in self.backing_tags:
                raise ModelError(f'SFC backing tag {name} is shared by multiple chart elements')
            claims[identity] = routine.key
            for field, expected in fields.items():
                if memory.check_writable(f'{name}.{field}', scope)[2] != expected:
                    raise ModelError(f'SFC operand {name}.{field} requires {expected}')

        for node in routine.diagram['nodes'].values():
            if node['kind'] == 'Step':
                check(node['operand'], 'SFC_STEP', STEP_FIELDS)
                for action in node['actions']:
                    check(action['operand'], 'SFC_ACTION', ACTION_FIELDS)
                    body = routine.sfc_actions.get(action['id'])
                    if body is not None:
                        structured.validate(body, scope)
            elif node['kind'] == 'Stop':
                check(node['operand'], 'SFC_STOP', {'X': 'BOOL'})
            else:
                if node['operand']:
                    check(node['operand'], 'BOOL', {})
                if structured.type(node['condition'], scope) != 'bool':
                    raise ModelError('SFC transition condition requires BOOL')
        self.backing_tags.update(claims)

    def active(self, routine):
        position = self.positions.get(routine.key)
        return position.active if position else None

    def prescan(self, routine, scope):
        initial = routine.diagram['initial']
        previous = self.positions.get(routine.key)
        active = (previous.active if previous and self.engine.project.sfc_settings['restart'] == 'MostRecent'
                  else initial)
        self.engine.set_instruction_record(self.positions, routine.key, StepState(active))
        for identity, node in routine.diagram['nodes'].items():
            name = node['operand']
            if node['kind'] in ('Step', 'Stop'):
                self.engine.memory.write(name + '.X', identity == active, scope)
            if node['kind'] == 'Step':
                self.engine.memory.write(name + '.FS', False, scope)
                for action in node['actions']:
                    self._action_status(action, scope, False)

    def _action_status(self, action, scope, active):
        for field in ACTION_FIELDS:
            self.engine.memory.write(action['operand'] + '.' + field, active, scope)

    def execute(self, routine, scope, depth, context):
        engine, memory = self.engine, self.engine.memory
        if routine.key not in self.positions:
            self.prescan(routine, scope)
        state = self.positions[routine.key]
        nodes, links = routine.diagram['nodes'], routine.diagram['links']
        step = nodes[state.active]
        if step['kind'] == 'Stop':
            return
        first = state.started_ms is None
        started = engine.time_ms if first else state.started_ms
        elapsed = min(0x7fffffff, engine.time_ms - started)
        name = step['operand']
        preset = memory.read(name + '.PRE', scope)
        if type(preset) is not int or preset < 0:
            raise ModelError('SFC step PRE requires a known nonnegative DINT')
        done = state.done or elapsed >= preset
        for field, value in (('X', True), ('FS', first), ('T', elapsed), ('DN', done)):
            memory.write(name + '.' + field, value, scope)
        chosen = None
        for transition_id in routine.diagram['choices'][state.active]:
            engine.budget -= 1
            if engine.budget < 0:
                raise ModelError('SFC instruction budget exceeded')
            transition = nodes[transition_id]
            advance = engine.structured.boolean(transition['condition'], scope)
            if transition['operand']:
                memory.write(transition['operand'], advance, scope)
            engine.trace.append({'routine': routine.key, 'context': context, 'number': transition_id,
                                 'language': 'SFC', 'power': advance, 'events': [],
                                 'task': engine._executing_task, 'release_ms': engine.time_ms})
            if advance:
                chosen = transition_id
                break
        if len(engine.trace) > 5000:
            del engine.trace[:-5000]
        for action in step['actions']:
            self._action_status(action, scope, chosen is None)
            body = routine.sfc_actions.get(action['id'])
            if chosen is None and body is not None:
                previous_first_scan = memory.first_scan
                memory.first_scan = first
                try:
                    engine.structured.execute(body, scope, depth, context)
                finally:
                    memory.first_scan = previous_first_scan
        if chosen is not None:
            target = nodes[links[chosen]]
            memory.write(name + '.X', False, scope)
            memory.write(name + '.FS', False, scope)
            memory.write(target['operand'] + '.X', True, scope)
            position = StepState(target['id'])
        else:
            position = StepState(state.active, started, done)
        if position != state:
            engine.set_instruction_record(self.positions, routine.key, position)


def description():
    return {'profile': 'v35-5580-sequential-chart',
            'supported': ['initial step', 'directed sequence and loop', 'BOOL ST transition',
                          'default-priority selection diverge and converge',
                          'non-stored ST and Boolean actions', 'Stop'],
            'execution': 'CurrentActive with DontScan; one transition per invocation'}
