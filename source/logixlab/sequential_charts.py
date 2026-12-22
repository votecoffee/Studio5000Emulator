"""Sequential, selection and simultaneous Sequential Function Charts."""
from dataclasses import dataclass, replace
import re

from . import diagram_annotations, sfc_postscan
from .integer_math import CONTROLLERS
from .model import ModelError, Op, Routine, UnknownValueError, coerce, operand_problem, split_indices
from .numeric_copy import fixed_literal_indices, static_reference
from .structured import Parser, clean_comments, walk

STEP_FIELDS = {'X': 'BOOL', 'FS': 'BOOL', 'T': 'DINT', 'PRE': 'DINT', 'DN': 'BOOL'}
ALARM_DIRECTIONS = ('High', 'Low')
ACTION_FIELDS = {'A': 'BOOL', 'Q': 'BOOL'}
TIMED_ACTION_FIELDS = {**ACTION_FIELDS, 'T': 'DINT', 'PRE': 'DINT'}
STEP_TIMED_QUALIFIERS = ('D', 'L')
STORED_TIMED_QUALIFIERS = ('DS', 'SD', 'SL')
TIMED_QUALIFIERS = STEP_TIMED_QUALIFIERS + STORED_TIMED_QUALIFIERS
STORED_QUALIFIERS = ('S',) + STORED_TIMED_QUALIFIERS
ACTION_QUALIFIERS = {'N': 'N', 'NonStored': 'N', 'S': 'S', 'Stored': 'S',
                     'R': 'R', 'Reset': 'R', 'P': 'P', 'P1': 'P1', 'P0': 'P0',
                     'D': 'D', 'TimeDelayed': 'D', 'L': 'L', 'TimeLimited': 'L',
                     'DS': 'DS', 'SD': 'SD', 'SL': 'SL'}
MAX_NODES = 1024
MAX_ATTACHMENTS = 4096
REFERENCE = re.compile(r'[A-Za-z_]\w*(?:\[[^\[\]]+\]|\.[A-Za-z_]\w*)*')

@dataclass(frozen=True)
class Branch:
    flow: str
    legs: tuple[str, ...]
    priority: str
    forced_legs: tuple[str, ...] = ()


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


def st_expression_source(content):
    return clean_comments(st_source(content)).strip().removesuffix(';').rstrip()


def enabled_attribute(element, attribute):
    return element.get(attribute, '').strip().casefold() in ('true', 'yes', '1')


def uses_expression(element, setting):
    return any(enabled_attribute(element, setting + suffix)
               for suffix in ('UsesExpr', 'UsesExpression'))


def timing_expression(element, setting):
    if not uses_expression(element, setting):
        return None
    elements = element.findall(setting)
    if len(elements) != 1:
        raise ModelError(f'SFC expression {setting.lower()} requires one {setting} element')
    source = st_expression_source(elements[0].find('STContent'))
    if not source:
        raise ModelError(f'SFC {setting.lower()} expression is empty')
    return source


def operand(element, *, optional=False):
    name = element.get('Operand', '').strip()
    if not name and optional:
        return ''
    if not REFERENCE.fullmatch(name) or not fixed_literal_indices(name):
        raise ModelError(f'SFC {element.tag} requires a statically addressed backing tag')
    return name


def element_id(element):
    value = element.get('ID', '')
    if not re.fullmatch(r'0|[1-9][0-9]{0,9}', value) or int(value) > 0xffffffff:
        raise ModelError('SFC elements require unsigned numeric IDs')
    return value


def annotation_number(value, label, limit=0xffffffff):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,10}', value) or int(value) > limit:
        raise ModelError(f'SFC {label} must be a bounded unsigned integer')
    return int(value)


def subroutine_parameters(element, identity):
    if (set(element.attrib) - {'ID', 'X', 'Y', 'In', 'Ret'}
            or len(element) or (element.text or '').strip()):
        raise ModelError('Unsupported SFC SbrRet attributes or content')
    parameters = {'id': identity}
    for attribute, instruction in (('In', 'SBR'), ('Ret', 'RET')):
        source = element.get(attribute, '').strip()
        try:
            arguments = split_indices(source) if source else []
        except ModelError as error:
            raise ModelError(f'SFC SbrRet {attribute} contains an empty parameter') from error
        problem = operand_problem(Op(instruction, arguments))
        if problem:
            raise ModelError(problem)
        parameters[attribute.lower()] = arguments
    return parameters


def compile_parallel(nodes, branches, successors, predecessors, choices, targets, forks, end_legs,
                     selection_options):
    groups, joins, convergences, owned = {}, {}, {}, set()
    convergence_choices = {}
    used_convergences = set()
    nested, nested_entries, visiting = {}, {}, set()

    def lane_exits(options, owner):
        # Follow inner group exits until the parent lane reaches a step or ends.
        exits = {}
        complete, chain = set(), set()

        def follow(transition):
            if transition not in forks:
                exits[transition] = None
                return
            inner = forks[transition]
            if nested.setdefault(inner, owner) != owner:
                raise ModelError('SFC simultaneous split entries must stay in the same owning lane')
            nested_entries.setdefault(inner, set()).add(transition)
            if inner in chain:
                raise ModelError('Nested SFC split chain must reach a step or terminal split')
            if inner in complete:
                return
            chain.add(inner)
            join = compile_group(inner)['transition']
            for choice in reversed(convergence_choices.get(join, (join,))):
                follow(choice)
            chain.remove(inner)
            complete.add(inner)

        for transition in reversed(options):
            follow(transition)
        return exits

    def compile_group(split_id):
        if split_id in groups:
            return groups[split_id]
        if split_id in visiting:
            raise ModelError('SFC simultaneous branches cannot nest recursively')
        visiting.add(split_id)
        split = branches[split_id]
        lanes, endings = [], []
        starts = [successors[leg] for leg in split.legs]
        coordinates = [nodes[start]['x'] for start in starts]
        if None in coordinates or len(set(coordinates)) != len(coordinates):
            raise ModelError('SFC simultaneous paths require distinct first-step X positions')
        for leg in sorted(split.legs, key=lambda item: nodes[successors[item]]['x']):
            lane_entries, upstream, finals = {}, {}, []
            terminal_forks = set()
            pending = [(leg, successors[leg])]
            while pending:
                predecessor, step = pending.pop()
                if step in lane_entries:
                    lane_entries[step].add(predecessor)
                    continue
                if nodes[step]['kind'] not in ('Step', 'Stop') or step in owned:
                    raise ModelError('SFC simultaneous paths must have disjoint steps and one entry')
                lane_entries[step] = {predecessor}
                owned.add(step)
                if step in end_legs or nodes[step]['kind'] == 'Stop':
                    finals.append(step)
                    continue
                for exit_transition in lane_exits(choices[step], (split_id, leg)):
                    if exit_transition is None:
                        # A terminal inner split ends this route in the owning lane.
                        terminal_forks.add(step)
                        continue
                    following = targets[exit_transition]
                    upstream.setdefault(following, set()).add(step)
                    pending.append((exit_transition, following))
            if any(predecessors[step] != entries for step, entries in lane_entries.items()):
                raise ModelError('SFC simultaneous paths must have disjoint steps and one entry')
            if not finals and not terminal_forks:
                raise ModelError('SFC simultaneous lane requires a Stop or an ending at its convergence')
            convergence_steps = [final for final in finals if final in end_legs]
            if convergence_steps:
                if len(convergence_steps) != 1:
                    raise ModelError('SFC simultaneous lane requires exactly one ending at its convergence')
                endings.append(convergence_steps[0])
            final_steps = set(finals)
            reachable = final_steps | terminal_forks
            pending_steps = list(reachable)
            while pending_steps:
                prior = upstream.get(pending_steps.pop(), set()) - reachable
                reachable.update(prior)
                pending_steps.extend(prior)
            if reachable != lane_entries.keys():
                target = 'its lane convergence' if convergence_steps else 'a Stop'
                raise ModelError(f'Every SFC simultaneous step must have a path to {target}')
            lanes.append([step for step in lane_entries if step not in final_steps] + finals)
        transition = None
        if endings:
            if len(endings) != len(lanes):
                raise ModelError('SFC simultaneous paths must all stop independently or share a convergence')
            convergence = end_legs[endings[0]][0]
            connected = {end_legs[step] for step in endings}
            if (convergence in used_convergences
                    or connected != {(convergence, leg) for leg in branches[convergence].legs}):
                raise ModelError('SFC simultaneous paths must end at every leg of one matching convergence')
            used_convergences.add(convergence)
            transition = successors[convergence]
            options = selection_options.get(transition)
            if options is not None:
                transition = options[0]
                convergence_choices[transition] = options
            elif transition not in targets and transition not in forks:
                raise ModelError('SFC simultaneous convergence requires a transition out of its paths')
            # Only the explicitly wired final steps can release this convergence.
            joins.update(dict.fromkeys(endings, transition))
            convergences[transition] = endings
        groups[split_id] = {'lanes': lanes, 'transition': transition}
        if split.forced_legs:
            groups[split_id]['forced_starts'] = [successors[leg] for leg in split.forced_legs]
        visiting.remove(split_id)
        return groups[split_id]

    for split_id in dict.fromkeys(forks.values()):
        compile_group(split_id)
    for trigger, split_id in forks.items():
        if split_id in nested and trigger not in nested_entries[split_id]:
            raise ModelError('SFC simultaneous split entries must stay in the same owning lane')
    for split_id, group in groups.items():
        join = group['transition']
        if split_id not in nested and any(targets.get(item) in owned
                                           for item in convergence_choices.get(join, (join,))):
            raise ModelError('SFC simultaneous convergence requires a transition out of its paths')
    if any(branch.flow == 'ParallelConverge' and identity not in used_convergences
           for identity, branch in branches.items()):
        raise ModelError('SFC simultaneous convergence has no matching fork')
    return ({trigger: groups[split_id] for trigger, split_id in forks.items()}, joins, convergences,
            convergence_choices)


def compile_links(nodes, branches, links, initial):
    roles = {identity: node['kind'] for identity, node in nodes.items()}
    converging_legs = {}
    for identity, branch in branches.items():
        flow = branch.flow
        roles[identity] = flow
        for leg in branch.legs:
            roles[leg] = flow + 'Leg'
            if flow == 'Converge':
                converging_legs[leg] = identity

    allowed = {
        'Step': {'Transition', 'Diverge', 'ParallelConvergeLeg'},
        'DivergeLeg': {'Transition'},
        'Transition': {'Step', 'Stop', 'ConvergeLeg', 'ParallelDiverge'},
        'Converge': {'Step', 'Stop'},
        'ParallelDivergeLeg': {'Step'},
        'ParallelConverge': {'Transition', 'Diverge'},
    }
    successors, incoming = {}, {}
    for start, target in links:
        target_role = roles.get(target)
        if target_role not in allowed.get(roles.get(start), ()):
            raise ModelError('Invalid SFC directed link between chart elements')
        if start in successors or (target in incoming and target_role not in ('Step', 'Stop', 'ParallelDiverge')):
            raise ModelError('SFC element has conflicting directed links')
        successors[start] = target
        incoming.setdefault(target, set()).add(start)
    for identity, role in roles.items():
        if (role in allowed and identity not in successors
                or role in ('Diverge', 'Transition', 'ConvergeLeg', 'ParallelDiverge',
                            'ParallelConvergeLeg') and identity not in incoming):
            raise ModelError(f'SFC chart has an unconnected {role} element')

    parallel_legs = {leg: identity for identity, branch in branches.items()
                     if branch.flow == 'ParallelConverge' for leg in branch.legs}
    choices, targets, forks, end_legs = {}, {}, {}, {}
    user_priorities = []
    selection_options = {}
    for identity, branch in branches.items():
        if branch.flow != 'Diverge':
            continue
        transitions = [successors[leg] for leg in branch.legs]
        if branch.priority == 'Default':
            coordinates = [nodes[item]['x'] for item in transitions]
            if None in coordinates or len(set(coordinates)) != len(coordinates):
                raise ModelError('Default SFC selection priority requires distinct transition X positions')
            transitions.sort(key=lambda item: nodes[item]['x'])
        selection_options[identity] = transitions
    for identity, node in nodes.items():
        if node['kind'] == 'Step':
            destination = successors[identity]
            if roles[destination] == 'Diverge':
                if branches[destination].priority == 'UserDefined':
                    user_priorities.append(identity)
                choices[identity] = selection_options[destination]
            elif roles[destination] == 'ParallelConvergeLeg':
                end_legs[identity] = (parallel_legs[destination], destination)
            else:
                choices[identity] = [destination]
        elif node['kind'] == 'Transition':
            destination = successors[identity]
            if roles[destination] == 'ParallelDiverge':
                forks[identity] = destination
                continue
            if destination in converging_legs:
                destination = successors[converging_legs[destination]]
            targets[identity] = destination

    # Expand selection convergences to their incoming transitions so a shared
    # selection join cannot conceal an entry from another simultaneous lane.
    path_entries = {step: {entry for entry in incoming.get(step, ()) if roles[entry] == 'ParallelDivergeLeg'}
                    for step in nodes}
    for transition, target in targets.items():
        path_entries[target].add(transition)
    groups, joins, convergences, convergence_choices = compile_parallel(
        nodes, branches, successors, path_entries, choices, targets, forks, end_legs, selection_options)
    if any(initial in lane for group in groups.values() for lane in group['lanes']):
        raise ModelError('SFC initial step must be outside simultaneous paths')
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
        elif identity in groups:
            pending.extend(lane[0] for lane in reversed(groups[identity]['lanes']))
        elif identity in joins:
            join = joins[identity]
            pending.extend(reversed(convergence_choices.get(join, (join,))))
    if len(ordered) != len(nodes):
        raise ModelError('SFC chart contains unreachable elements')
    diagram = {'initial': initial, 'nodes': ordered, 'order': list(ordered), 'links': paths,
               'choices': choices, 'parallel': groups, 'joins': joins, 'convergences': convergences}
    if user_priorities:
        diagram['user_priorities'] = user_priorities
    if convergence_choices:
        diagram['convergence_choices'] = convergence_choices
    return diagram


def parse(source, routine):
    contents = source.findall('SFCContent')
    if len(contents) != 1 or contents[0].get('OnlineEditType') not in (None, 'Original'):
        raise ModelError('SFC requires one saved, readable SFCContent')
    nodes, links, actions, branches = {}, [], {}, {}
    notes, attachments = [], []
    used_ids = set()
    initial = None
    transfer = None
    for element in contents[0]:
        kind = element.tag
        if kind == 'Attachment':
            if len(attachments) >= MAX_ATTACHMENTS:
                raise ModelError('SFC attachment limit exceeded')
            start, target = diagram_annotations.attachment(element, annotation_number, 'SFC')
            attachments.append({'source': str(start), 'target': str(target)})
            continue
        if kind == 'DirectedLink':
            links.append((element.get('FromID'), element.get('ToID')))
            continue
        if kind not in ('Step', 'Transition', 'Stop', 'Branch', 'SbrRet', 'TextBox'):
            raise ModelError(f'SFC {kind} is outside the sequential chart profile')
        identity = element_id(element)
        if identity in used_ids or len(used_ids) >= MAX_NODES:
            raise ModelError('Duplicate SFC element ID or chart size limit exceeded')
        used_ids.add(identity)
        if kind == 'TextBox':
            notes.append(dict(id=identity, **diagram_annotations.text_box(element, annotation_number, 'SFC')))
            continue
        if kind == 'SbrRet':
            if transfer is not None:
                raise ModelError('SFC permits only one SbrRet element')
            transfer = subroutine_parameters(element, identity)
            continue
        if kind == 'Branch':
            flow = element.get('BranchFlow')
            branch_type = element.get('BranchType')
            priority = element.get('Priority', 'Default')
            if branch_type not in ('Selection', 'Simultaneous') or flow not in ('Diverge', 'Converge') or 'Force' in element.attrib:
                raise ModelError('SFC Branch requires unforced selection or simultaneous diverge/converge')
            if priority not in ('Default', 'UserDefined'):
                raise ModelError(f'SFC Branch priority {priority!r} is unsupported')
            if priority == 'UserDefined' and (branch_type != 'Selection' or flow != 'Diverge'):
                raise ModelError('SFC user-defined priority requires a divergent selection branch')
            legs, forced_legs = [], []
            for leg in element:
                if leg.tag != 'Leg':
                    raise ModelError('SFC branches require Leg elements')
                leg_id = element_id(leg)
                if leg_id in used_ids or len(used_ids) >= MAX_NODES:
                    raise ModelError('Duplicate SFC leg ID or chart size limit exceeded')
                used_ids.add(leg_id)
                legs.append(leg_id)
                if 'Force' in leg.attrib:
                    if branch_type != 'Simultaneous' or flow != 'Diverge' or leg.get('Force') != 'false':
                        raise ModelError('SFC path forces require Force="false" on a simultaneous divergence leg')
                    forced_legs.append(leg_id)
            if len(legs) < 2:
                raise ModelError('SFC branches require at least two legs')
            branches[identity] = Branch(('Parallel' if branch_type == 'Simultaneous' else '') + flow,
                                        tuple(legs), priority, tuple(forced_legs))
            continue
        name = operand(element, optional=kind == 'Transition')
        x = element.get('X', '')
        node = {'id': identity, 'kind': kind, 'operand': name,
                'x': int(x) if re.fullmatch(r'[0-9]{1,10}', x) else None}
        nodes[identity] = node
        force = element.get('Force')
        if force is not None:
            if kind != 'Transition' or force not in ('true', 'false'):
                raise ModelError('SFC Force requires a transition and a true or false value')
            node['force'] = force == 'true'
        if kind == 'Step':
            if enabled_attribute(element, 'InitialStep'):
                if initial is not None:
                    raise ModelError('SFC requires exactly one initial step')
                initial = identity
            for direction in ALARM_DIRECTIONS:
                member = 'Limit' + direction
                expression = timing_expression(element, member)
                if expression is not None:
                    node.setdefault('limits', {})[direction] = expression
            preset = timing_expression(element, 'Preset')
            if preset is not None:
                node['preset'] = preset
            node['actions'] = []
            for action in element:
                if action.tag in ('Preset', 'LimitHigh', 'LimitLow'):
                    continue
                if action.tag != 'Action':
                    raise ModelError(f'SFC Step child {action.tag} is unsupported')
                action_id = element_id(action)
                if action_id in used_ids or len(used_ids) >= MAX_NODES:
                    raise ModelError('Duplicate SFC action ID or chart size limit exceeded')
                used_ids.add(action_id)
                qualifier = ACTION_QUALIFIERS.get(action.get('Qualifier'))
                if qualifier is None:
                    raise ModelError(f"SFC action qualifier {action.get('Qualifier')!r} is unsupported")
                preset = timing_expression(action, 'Preset')
                if preset is not None and qualifier not in TIMED_QUALIFIERS:
                    raise ModelError('SFC action preset expressions require a timed action qualifier')
                boolean = enabled_attribute(action, 'IsBoolean')
                body = action.find('Body')
                if qualifier == 'R':
                    if body is not None and st_source(body.find('STContent')).strip():
                        raise ModelError('SFC Reset action cannot contain executable ST')
                    text = ''
                elif boolean:
                    if body is not None:
                        raise ModelError('SFC Boolean actions cannot contain an ST body')
                    text = ''
                else:
                    text = st_source(action.find('Body/STContent'))
                    statements = Parser(text).parse()
                    actions[action_id] = Routine(routine.program, routine.name, 'ST', statements=statements)
                entry = {'id': action_id, 'operand': operand(action), 'source': text}
                indicator = action.get('IndicatorTag', '').strip()
                if indicator:
                    entry['indicator'] = indicator
                if preset is not None:
                    entry['preset'] = preset
                if qualifier != 'N':
                    entry['qualifier'] = qualifier
                node['actions'].append(entry)
        elif kind == 'Transition':
            condition = st_expression_source(element.find('Condition/STContent'))
            if not condition:
                raise ModelError('SFC transition condition is empty')
            node['condition'] = condition
            if re.match(r'JSR\s*\(', condition, re.IGNORECASE):
                try:
                    statements = Parser(condition + ';').parse()
                except ModelError as error:
                    raise ModelError(f'SFC transition call requires one JSR: {error}') from error
                if len(statements) != 1 or statements[0].kind != 'call' or statements[0].op.name != 'JSR':
                    raise ModelError('SFC transition call requires one JSR')
                node['call'] = statements[0].op.args
    if initial is None:
        raise ModelError('SFC requires exactly one initial step')
    diagram = compile_links(nodes, branches, links, initial)
    if notes or attachments:
        note_ids = {note['id'] for note in notes}
        targets = used_ids - note_ids
        if any(link['source'] not in note_ids or link['target'] not in targets for link in attachments):
            raise ModelError('SFC attachment requires a text box and a chart element')
        if notes:
            diagram['notes'] = notes
        if attachments:
            chart_targets = {leg: 'Branch leg' for branch in branches.values() for leg in branch.legs}
            chart_targets.update({identity: 'Branch' for identity in branches})
            labels = {link['target']: chart_targets[link['target']] for link in attachments
                      if link['target'] in chart_targets}
            if labels:
                diagram['annotation_targets'] = labels
            diagram['attachments'] = attachments
    if transfer is not None:
        diagram['sbr_ret'] = transfer
    action_nodes = [action for node in nodes.values() for action in node.get('actions', ())]
    stored = {action['id']: action for action in action_nodes if action.get('qualifier') in STORED_QUALIFIERS}
    if stored:
        diagram['stored_actions'] = stored
    routine.sfc_actions = actions
    return diagram


@dataclass(frozen=True)
class StepState:
    active: str
    started_ms: int | None = None
    done: bool = False
    deadlines: tuple[tuple[str, int], ...] = ()
    entered: bool = False
    paused_ms: int = 0
    action_pauses: tuple[tuple[str, int], ...] = ()
    deferred: bool = False


@dataclass(frozen=True)
class StoredActionState:
    started_ms: int
    active: bool


@dataclass(frozen=True)
class SharedAction:
    operand: str
    occurrences: frozenset[str]


@dataclass(frozen=True)
class ChartPosition:
    steps: tuple[StepState, ...]
    stored: tuple[tuple[str, StoredActionState], ...] = ()
    pulses: frozenset[str] = frozenset()
    shared_active: frozenset[str] = frozenset()
    paused_at_ms: int | None = None
    resuming: bool = False
    reset_to: str | None = None
    reset_marker: str | None = None
    step_through: str | None = None

    @property
    def paused(self):
        return self.paused_at_ms is not None


class SequentialCharts:
    def __init__(self, engine):
        self.engine = engine
        self.positions = {}
        self.force_targets = {}
        self.forces = {}
        self.forces_enabled = False
        self.backing_tags = set()
        self.packed_status = set()
        self.packed_alarm_limits = {}
        self.shared_actions = {}
        self.postscan_outputs = {}
        self.until_false = engine.project.sfc_settings['execution'] == 'UntilFalse'
        self.automatic_reset = engine.project.sfc_settings['last_scan'] == 'AutomaticReset'
        self.programmatic_reset = engine.project.sfc_settings['last_scan'] == 'ProgrammaticReset'
        fields = {}
        for kind in ('Step', 'Stop', 'Action'):
            schema = engine.project.udts.get('sfc_' + kind.lower())
            fields[kind] = ({member.get('Name', '').casefold() for member in schema.findall('Members/Member')}
                            if schema is not None else set())
        self.reset_members = frozenset(kind for kind in ('Step', 'Stop') if 'reset' in fields[kind])
        self.count_members = frozenset(kind for kind, members in fields.items() if 'count' in members)
        self.pause_timer_members = frozenset(kind for kind, members in fields.items() if 'pausetimer' in members)
        self.action_count = 'Action' in self.count_members
        members = fields['Step']
        self.step_max_time = 'tmax' in members
        self.step_scan_active = 'sa' in members
        self.step_last_scan = not self.automatic_reset and 'ls' in members
        self.alarm_limits = frozenset(direction for direction in ALARM_DIRECTIONS
                                      if {'alarmen', 'alarm' + direction.lower(),
                                          'limit' + direction.lower()} <= members)

    def validate(self, routine, scope):
        project = self.engine.project
        if project.version != '35' or project.processor.upper() not in CONTROLLERS:
            raise ModelError('SFC execution requires the v35 ControlLogix 5580 profile')
        settings = project.sfc_settings
        if (settings['execution'] not in ('CurrentActive', 'UntilFalse')
                or settings['last_scan'] not in ('DontScan', 'ProgrammaticReset', 'AutomaticReset')
                or settings['restart'] not in ('InitialStep', 'MostRecent')):
            raise ModelError('SFC execution requires CurrentActive or UntilFalse with a supported last-scan mode and restart position')
        memory, structured = self.engine.memory, self.engine.structured
        claims, shareable = {}, {}
        packed = set()
        packed_limits = {}
        callees = []
        postscan_outputs = {}
        stored_addresses = {}
        resets = []

        def check(name, dtype, fields, *, shared_id=None):
            if not static_reference(memory, name, scope, follow_aliases=True):
                raise ModelError(f'SFC backing tag {name} requires a fixed address')
            key, parts, actual = memory.check_writable(name, scope)
            identity = (key, tuple(parts))
            value = None if parts and isinstance(parts[-1], tuple) else memory.at(key, parts, mutable=False)
            if actual != dtype or (not fields and isinstance(value, (list, dict))):
                raise ModelError(f'SFC operand {name} requires scalar {dtype}')
            if isinstance(value, dict) and 'Status' in value and dtype in project.sfc_status_aliases:
                packed.add((scope.lower(), name.lower()))
            # BOOL result tags are only used by transitions. Actions can share a tag
            # when every occurrence uses the supported shared Boolean action form.
            reusable_type = dtype if dtype == 'BOOL' or shared_id is not None else None
            if identity in self.backing_tags or (
                    identity in claims and (reusable_type is None or claims[identity] != reusable_type)):
                raise ModelError(f'SFC backing tag {name} is shared by multiple chart elements')
            claims[identity] = reusable_type
            if shared_id is not None:
                shareable.setdefault(identity, []).append((shared_id, name))
            for field, expected in fields.items():
                if memory.check_writable(f'{name}.{field}', scope)[2] != expected:
                    raise ModelError(f'SFC operand {name}.{field} requires {expected}')
            return value

        def monitor_address(item):
            key, parts, _ = memory.resolve(item['operand'], scope)
            item['address'] = memory.address(key, parts)

        step_fields = STEP_FIELDS.copy()
        stop_fields = {'X': 'BOOL'}
        if 'Step' in self.reset_members:
            step_fields['Reset'] = 'BOOL'
        if 'Stop' in self.reset_members:
            stop_fields['Reset'] = 'BOOL'
        if 'Step' in self.count_members:
            step_fields['Count'] = 'DINT'
        if 'Stop' in self.count_members:
            stop_fields['Count'] = 'DINT'
        if self.step_max_time:
            step_fields['TMax'] = 'DINT'
        if self.step_last_scan:
            step_fields['LS'] = 'BOOL'
        if self.step_scan_active:
            step_fields['SA'] = 'BOOL'
        if 'Step' in self.pause_timer_members:
            step_fields['PauseTimer'] = 'BOOL'
        if self.alarm_limits:
            step_fields['AlarmEn'] = 'BOOL'
            for direction in ALARM_DIRECTIONS:
                if direction in self.alarm_limits:
                    step_fields['Alarm' + direction] = 'BOOL'
                    step_fields['Limit' + direction] = 'DINT'
        for node in routine.diagram['nodes'].values():
            if node['kind'] == 'Step':
                name = node['operand']
                record = check(name, 'SFC_STEP', step_fields)
                monitor_address(node)
                key = self._status_key(node, scope)
                directions = self.alarm_limits
                if key in packed:
                    extra = {direction for direction in ALARM_DIRECTIONS if 'Limit' + direction in record}
                    for direction in extra - directions:
                        field = 'Limit' + direction
                        _, _, dtype = memory.check_writable(f'{name}.{field}', scope)
                        if dtype != 'DINT' or isinstance(record[field], (dict, list)):
                            raise ModelError(f'SFC operand {name}.{field} requires scalar DINT')
                    directions = directions | extra
                    packed_limits[key] = directions
                self._validate_timing(node.get('preset'), scope, 'preset')
                for direction, expression in node.get('limits', {}).items():
                    if direction not in directions:
                        raise ModelError(f'SFC Limit{direction} expression requires AlarmEn, Alarm{direction} and Limit{direction}')
                    self._validate_timing(expression, scope, f'{direction.lower()} limit')
                for action in node['actions']:
                    indicator = action.get('indicator')
                    if indicator and static_reference(memory, indicator, scope, follow_aliases=True):
                        try:
                            key, parts, _ = memory.resolve(indicator, scope)
                        except ModelError:
                            # Indicators are optional display data, independent of chart execution.
                            pass
                        else:
                            action['indicator_address'] = memory.address(key, parts)
                    if action.get('qualifier') == 'R':
                        resets.append(action)
                        continue
                    timed = action.get('qualifier') in TIMED_QUALIFIERS
                    fields = TIMED_ACTION_FIELDS if timed else ACTION_FIELDS
                    if timed and 'Action' in self.pause_timer_members:
                        fields = {**fields, 'PauseTimer': 'BOOL'}
                    if self.action_count:
                        fields = {**fields, 'Count': 'DINT'}
                    body = routine.sfc_actions.get(action['id'])
                    shared_id = action['id'] if body is None and action.get('qualifier') is None else None
                    check(action['operand'], 'SFC_ACTION', fields, shared_id=shared_id)
                    monitor_address(action)
                    if action.get('qualifier') in STORED_QUALIFIERS:
                        key, parts, _ = memory.resolve(action['operand'], scope)
                        stored_addresses[key, tuple(parts)] = action['id']
                    self._validate_timing(action.get('preset'), scope, 'preset')
                    if body is not None:
                        callees.extend(self._validate_action(body, scope, action['operand']))
                        if self.automatic_reset:
                            try:
                                postscan_outputs[routine.key, action['operand']] = sfc_postscan.plan(
                                    self.engine, body, scope)
                            except ModelError as error:
                                raise ModelError(f"SFC action {action['operand']}: {error}") from error
            elif node['kind'] == 'Stop':
                check(node['operand'], 'SFC_STOP', stop_fields)
                monitor_address(node)
            else:
                if node['operand']:
                    check(node['operand'], 'BOOL', {})
                if 'call' in node:
                    callee = self.engine.calls.transition_spec(Op('JSR', node['call']), scope)
                    callees.append(callee)
                elif structured.type(node['condition'], scope) != 'bool':
                    raise ModelError('SFC transition condition requires BOOL')
        for action in resets:
            name = action['operand']
            target = None
            if static_reference(memory, name, scope, follow_aliases=True):
                key, parts, _ = memory.resolve(name, scope)
                target = stored_addresses.get((key, tuple(parts)))
            if target is None:
                raise ModelError(f'SFC Reset action {name} requires a matching Stored action in this chart')
            action['target'] = target
        self.backing_tags.update(claims)
        self.packed_status.update(packed)
        self.packed_alarm_limits.update(packed_limits)
        self.postscan_outputs.update(postscan_outputs)
        graph = routine.diagram
        transitions = {identity: 'Transition' for identity, node in graph['nodes'].items()
                       if node['kind'] == 'Transition'}
        paths = {lane[0]: 'Path' for group in graph['parallel'].values() for lane in group['lanes']}
        self.force_targets[routine.key] = transitions | paths
        self.forces[routine.key] = {
            **{identity: graph['nodes'][identity]['force'] for identity in transitions
               if 'force' in graph['nodes'][identity]},
            **{start: False for group in graph['parallel'].values() for start in group.get('forced_starts', ())},
        }
        shared_actions = {}
        for occurrences in shareable.values():
            if len(occurrences) > 1:
                ids = frozenset(identity for identity, _ in occurrences)
                group = SharedAction(occurrences[0][1], ids)
                shared_actions.update(dict.fromkeys(ids, group))
        if shared_actions:
            self.shared_actions[routine.key] = shared_actions
        return callees

    def _validate_action(self, body, scope, operand):
        engine, memory = self.engine, self.engine.memory
        previous = memory.structural, memory.validating
        memory.structural = memory.validating = True
        try:
            try:
                engine.structured.validate(body, scope)
            except ModelError as error:
                raise ModelError(f'SFC action {operand}: {error}') from error
            for statement in walk(body.statements):
                if statement.kind != 'call':
                    continue
                op = statement.op
                try:
                    if op.name in ('SBR', 'RET'):
                        raise ModelError(f'{op.name} belongs in a called routine')
                    if op.name == 'JSR':
                        key, _, _ = engine.calls.call_spec(op, scope)
                        yield key
                    elif op.name != 'MID':
                        engine._validate(op, scope, kind='ST')
                except (ModelError, ValueError, TypeError, OverflowError) as error:
                    raise ModelError(f'SFC action {operand}, ST line {statement.line + 1}: {error}') from error
        finally:
            memory.structural, memory.validating = previous

    def _validate_timing(self, expression, scope, label):
        if expression is None:
            return
        memory = self.engine.memory
        prior = memory.structural
        memory.structural = True
        try:
            if self.engine.structured.type(expression, scope, 'DINT') != 'number':
                raise ModelError(f'SFC {label} expression requires a numeric result')
        finally:
            memory.structural = prior

    def active(self, routine):
        steps = self.active_steps(routine)
        return steps[0] if len(steps) == 1 else None

    def active_steps(self, routine):
        position = self.positions.get(routine.key)
        return tuple(step.active for step in position.steps if not step.deferred) if position else ()

    def held_steps(self, routine):
        position = self.positions.get(routine.key)
        return tuple(step.active for step in position.steps if step.deferred) if position else ()

    def force_options(self, routine):
        installed = self.forces.get(routine.key, {})
        return [{'id': identity, 'kind': kind, 'force': installed.get(identity)}
                for identity, kind in self.force_targets.get(routine.key, {}).items()]

    def set_force(self, routine, identity, value):
        kind = self.force_targets.get(routine.key, {}).get(identity)
        if kind is None:
            raise ModelError('SFC force target must be a transition or a simultaneous path start')
        if value is not None and (type(value) is not bool or (kind == 'Path' and value)):
            raise ModelError('SFC force requires TRUE or FALSE for a transition, or FALSE for a path')
        installed = self.forces[routine.key]
        if value is None:
            installed.pop(identity, None)
        else:
            installed[identity] = value

    def step_through_targets(self, routine):
        position = self.positions.get(routine.key)
        if position is None or position.paused or position.reset_to is not None or not routine.diagram:
            return ()
        graph = routine.diagram
        ready = {state.active for state in position.steps if state.started_ms is not None}
        targets = []
        for state in position.steps:
            if state.deferred:
                if self.forces_enabled and self.forces[routine.key].get(state.active) is False:
                    targets.append(state.active)
                continue
            targets.extend(graph['choices'].get(state.active, ()))
            join = graph['joins'].get(state.active)
            if join is not None and ready.issuperset(graph['convergences'][join]):
                targets.extend(graph.get('convergence_choices', {}).get(join, (join,)))
        return tuple(dict.fromkeys(targets))

    def request_step_through(self, routine, target):
        if target not in self.step_through_targets(routine):
            raise ModelError('Step Through requires an eligible transition or held path in an unpaused chart')
        position = self.positions[routine.key]
        if position.step_through is not None:
            raise ModelError('A Step Through request is already queued for this chart')
        self.engine.set_instruction_record(self.positions, routine.key, replace(position, step_through=target))

    def pending_step_through(self, routine):
        position = self.positions.get(routine.key)
        return position.step_through if position else None

    def _clear_step_through(self, routine):
        position = self.positions[routine.key]
        if position.step_through is not None:
            self.engine.set_instruction_record(self.positions, routine.key, replace(position, step_through=None))

    def is_paused(self, routine):
        position = self.positions.get(routine.key)
        return position is not None and position.paused

    def is_resuming(self, routine):
        position = self.positions.get(routine.key)
        return position is not None and position.resuming

    def _control_target(self, op, scope):
        project = self.engine.project
        if project.version != '35' or project.processor.upper() not in CONTROLLERS:
            raise ModelError(f'{op.name} requires the v35 ControlLogix 5580 profile')
        if scope.startswith('AOI:') or scope in self.engine.memory.frames:
            raise ModelError(f'{op.name} within an AOI is unsupported')
        routine = project.routines.get(f'{scope}/{op.args[0]}'.casefold())
        if routine is None or routine.kind != 'SFC' or routine.problems or not routine.diagram:
            raise ModelError(f'{op.name} requires a readable SFC routine in the current program')
        return routine

    def pause_spec(self, op, scope):
        routine = self._control_target(op, scope)
        state = op.args[1]
        if state not in ('0', '1'):
            raise ModelError('SFP target state must be the immediate 0 or 1')
        return routine, state == '1'

    def set_pause(self, op, scope):
        routine, paused = self.pause_spec(op, scope)
        position = self._position(routine)
        if position.paused == paused:
            return
        now = self.engine.time_ms
        if not paused and now != position.paused_at_ms and self.pause_timer_members:
            position = self._resume_timers(routine, scope, position, now - position.paused_at_ms)
        self.engine.set_instruction_record(self.positions, routine.key,
                                           replace(position, paused_at_ms=now if paused else None,
                                                   resuming=not paused))

    def _resume_timers(self, routine, scope, position, duration):
        graph = routine.diagram
        memory = self.engine.memory

        def holds(node, kind):
            return (kind in self.pause_timer_members
                    and memory.read(node['operand'] + '.PauseTimer', scope) is True)

        steps = []
        for state in position.steps:
            if state.started_ms is not None:
                step = graph['nodes'][state.active]
                action_pauses = dict(state.action_pauses)
                for action in step['actions']:
                    if action.get('qualifier') in STEP_TIMED_QUALIFIERS and holds(action, 'Action'):
                        identity = action['id']
                        action_pauses[identity] = action_pauses.get(identity, 0) + duration
                step_pause = duration if holds(step, 'Step') else 0
                state = replace(state, paused_ms=state.paused_ms + step_pause,
                                action_pauses=tuple(action_pauses.items()))
            steps.append(state)
        stored = []
        for identity, state in position.stored:
            action = graph['stored_actions'][identity]
            if action['qualifier'] in STORED_TIMED_QUALIFIERS and holds(action, 'Action'):
                state = replace(state, started_ms=state.started_ms + duration)
            stored.append((identity, state))
        return replace(position, steps=tuple(steps), stored=tuple(stored))

    def reset_spec(self, op, scope):
        routine = self._control_target(op, scope)
        graph = routine.diagram
        target = op.args[1]
        if target == '0':
            return routine, graph['initial']
        memory = self.engine.memory
        if not static_reference(memory, target, scope, follow_aliases=True):
            raise ModelError(f'SFR target {target} requires a fixed address')
        address = memory.resolve(target, scope)
        for identity, node in graph['nodes'].items():
            if node['kind'] in ('Step', 'Stop') and memory.resolve(node['operand'], scope) == address:
                if any(identity in lane for group in graph['parallel'].values() for lane in group['lanes']):
                    raise ModelError('SFR target must be outside simultaneous paths')
                return routine, identity
        raise ModelError('SFR target must be 0 or a backing tag of a step or Stop in the target chart')

    def request_reset(self, op, scope):
        routine, target = self.reset_spec(op, scope)
        previous = self._position(routine)
        if previous.reset_marker != target:
            self._write_reset_marker(routine, previous.reset_marker, False, scope)
        self._write_reset_marker(routine, target, True, scope)
        position = replace(previous, reset_to=target, reset_marker=target)
        self.engine.set_instruction_record(self.positions, routine.key, position)

    def _write_reset_marker(self, routine, identity, active, scope):
        if identity is None:
            return
        node = routine.diagram['nodes'][identity]
        if node['kind'] in self.reset_members or self._is_packed(node, scope):
            self.engine.memory.write(node['operand'] + '.Reset', active, scope)

    @staticmethod
    def _status_key(node, scope):
        return scope.lower(), node['operand'].lower()

    def _is_packed(self, node, scope):
        return self._status_key(node, scope) in self.packed_status

    def _uses_alarm_limit(self, step, scope, direction):
        return direction in self.packed_alarm_limits.get(self._status_key(step, scope), self.alarm_limits)

    def _position(self, routine):
        position = self.positions.get(routine.key)
        if position is None:
            return ChartPosition((StepState(routine.diagram['initial']),))
        return position

    def prescan(self, routine, scope):
        initial = routine.diagram['initial']
        previous = self.positions.get(routine.key)
        restart_at_initial = self.engine.project.sfc_settings['restart'] == 'InitialStep'
        if previous and not restart_at_initial:
            position = replace(previous, steps=tuple(StepState(step.active, entered=step.entered, deferred=step.deferred)
                                                      for step in previous.steps),
                               pulses=frozenset(), shared_active=frozenset(), step_through=None)
        else:
            position = ChartPosition((StepState(initial),))
        self.engine.set_instruction_record(self.positions, routine.key, position)
        self._publish_position(routine, position, scope)
        if restart_at_initial and (self.count_members or self.step_max_time):
            for node in routine.diagram['nodes'].values():
                if node['kind'] in self.count_members:
                    self.engine.memory.write(node['operand'] + '.Count', 0, scope)
                if node['kind'] == 'Step' and self.step_max_time:
                    self.engine.memory.write(node['operand'] + '.TMax', 0, scope)
                if self.action_count:
                    for action in node.get('actions', ()):
                        if action.get('qualifier') != 'R':
                            self.engine.memory.write(action['operand'] + '.Count', 0, scope)
        for body in routine.sfc_actions.values():
            self.engine.structured.prescan(body, scope, 0)
        if self.automatic_reset:
            for node in routine.diagram['nodes'].values():
                for action in node.get('actions', ()):
                    self._postscan_action(routine, action['operand'], scope, initializing=True)

    def _postscan_action(self, routine, operand, scope, *, initializing=False, depth=0):
        steps = self.postscan_outputs.get((routine.key, operand), ())
        sfc_postscan.execute(self.engine, steps, scope, initializing=initializing, depth=depth)

    def _postscan_step(self, routine, step, state, scope, depth):
        if state.started_ms is None:
            return
        reached = dict(state.deadlines)
        for action in step.get('actions', ()):
            if self._ends_with_step(action, reached):
                self._postscan_action(routine, action['operand'], scope, depth=depth)

    @staticmethod
    def _ends_with_step(action, reached):
        qualifier = action.get('qualifier')
        return (qualifier is None or (qualifier == 'D' and action['id'] in reached)
                or (qualifier == 'L' and action['id'] not in reached))

    def _postscan_chart(self, routine, position, scope, depth):
        graph = routine.diagram
        for step in position.steps:
            self._postscan_step(routine, graph['nodes'][step.active], step, scope, depth)
        for identity, state in position.stored:
            if state.active:
                self._postscan_action(routine, graph['stored_actions'][identity]['operand'], scope, depth=depth)
        for operand in sorted(position.pulses):
            self._postscan_action(routine, operand, scope, depth=depth)

    def _finalize_chart(self, routine, position, scope, depth, context):
        graph = routine.diagram
        outgoing = [(graph['nodes'][state.active], dict(state.deadlines)) for state in position.steps
                    if state.started_ms is not None]
        for step, _ in outgoing:
            self._mark_step_last_scan(step, scope)
            self.engine.memory.write(step['operand'] + '.FS', False, scope)

        pulses = set()
        for step, reached in outgoing:
            for action in step['actions']:
                falling = action.get('qualifier') in ('P0', 'P')
                group = self.shared_actions.get(routine.key, {}).get(action['id'])
                if (falling or self._ends_with_step(action, reached)) and (group is None or group.operand not in pulses):
                    if group is not None:
                        action = {**action, 'operand': group.operand}
                    self._run_action(routine, action, scope, depth, context, pulses,
                                     transient=True, pulse=falling, cleanup=not falling)
        for identity, state in position.stored:
            if state.active:
                self._run_action(routine, graph['stored_actions'][identity], scope, depth, context, pulses,
                                 transient=True, cleanup=True)

    def _reset_chart(self, routine, position, scope, target, depth, *, context=None, reset_marker=None):
        reset_to = None
        if self.automatic_reset:
            self._postscan_chart(routine, position, scope, depth)
        elif self.programmatic_reset:
            # Keep the old chart visible to final actions but consume the current reset request.
            self.engine.set_instruction_record(self.positions, routine.key, replace(position, reset_to=None))
            self._finalize_chart(routine, position, scope, depth, context)
            position = self.positions[routine.key]
            reset_to, reset_marker = position.reset_to, position.reset_marker
        if self.step_max_time:
            for state in position.steps:
                node = routine.diagram['nodes'][state.active]
                if node['kind'] == 'Step' and state.started_ms is not None:
                    self._record_step_max(node, scope)
        restarted = ChartPosition((StepState(target),), paused_at_ms=position.paused_at_ms, resuming=position.resuming,
                                  reset_to=reset_to, reset_marker=reset_marker)
        self.engine.set_instruction_record(self.positions, routine.key, restarted)
        self._publish_position(routine, restarted, scope, reset=True)
        return restarted

    def postscan_nested_chart(self, routine, scope, depth):
        if depth > 32:
            raise ModelError('SFC Automatic Reset nesting limit exceeded')
        position = self.positions.get(routine.key)
        if position is not None:
            self._reset_chart(routine, position, scope, routine.diagram['initial'], depth)

    def _publish_position(self, routine, position, scope, *, reset=False):
        active = {step.active for step in position.steps if not step.deferred}
        stored = dict(position.stored)
        memory = self.engine.memory
        for identity, node in routine.diagram['nodes'].items():
            name = node['operand']
            if node['kind'] in ('Step', 'Stop'):
                memory.write(name + '.X', identity in active, scope)
            packed = node['kind'] in ('Step', 'Stop') and self._is_packed(node, scope)
            if node['kind'] in self.reset_members or packed:
                memory.write(name + '.Reset', identity == position.reset_marker, scope)
            if node['kind'] == 'Step':
                memory.write(name + '.FS', False, scope)
                if self.step_scan_active or packed:
                    memory.write(name + '.SA', False, scope)
                if self.step_last_scan or (packed and not self.automatic_reset):
                    memory.write(name + '.LS', False, scope)
                if reset:
                    memory.write(name + '.T', 0, scope)
                    memory.write(name + '.DN', False, scope)
                for action in node['actions']:
                    state = stored.get(action['id'])
                    if action.get('qualifier') != 'R':
                        self._action_status(action['operand'], scope, state is not None and state.active)
                    if action.get('qualifier') in TIMED_QUALIFIERS:
                        elapsed = self._elapsed(state.started_ms) if state is not None else 0
                        memory.write(action['operand'] + '.T', elapsed, scope)
            elif reset and node['kind'] == 'Transition' and name:
                memory.write(name, False, scope)

    def _action_status(self, operand, scope, active, *, final=False):
        self.engine.memory.write(operand + '.A', active, scope)
        self.engine.memory.write(operand + '.Q', active and not final, scope)

    def _diagnostic_value(self, reference, scope):
        try:
            return self.engine.memory.read(reference, scope)
        except UnknownValueError:
            return 0

    def _count_activation(self, node, scope):
        if node['kind'] in self.count_members:
            self._increment_count(node['operand'], scope)

    def _increment_count(self, operand, scope):
        reference = operand + '.Count'
        count = self._diagnostic_value(reference, scope)
        self.engine.memory.write(reference, count + 1 if 0 <= count < 0x7fffffff else 0, scope)

    def _record_step_max(self, step, scope):
        memory = self.engine.memory
        reference = step['operand'] + '.TMax'
        elapsed = memory.read(step['operand'] + '.T', scope)
        memory.write(reference, max(self._diagnostic_value(reference, scope), elapsed), scope)

    def _refresh_step(self, step, state, scope):
        engine, memory = self.engine, self.engine.memory
        first = state.started_ms is None
        started = engine.time_ms if first else state.started_ms
        elapsed = self._elapsed(started + state.paused_ms)
        name = step['operand']
        preset = self._preset(step, scope)
        done = state.done or elapsed >= preset
        for field, value in (('X', True), ('FS', first), ('T', elapsed), ('DN', done)):
            memory.write(name + '.' + field, value, scope)
        if self._uses_alarm_limit(step, scope, 'High'):
            self._check_time_alarm(step, scope, elapsed, 'High')
        return replace(state, started_ms=started, done=done)

    def _check_time_alarm(self, step, scope, elapsed, direction):
        memory = self.engine.memory
        base = step['operand'] + '.'
        if memory.read(base + 'AlarmEn', scope) is not True:
            return
        expression = step.get('limits', {}).get(direction)
        limit = self._timing_value(step, scope, 'Limit' + direction, expression)
        if limit > 0 and (elapsed >= limit if direction == 'High' else elapsed < limit):
            memory.write(base + 'Alarm' + direction, True, scope)

    def _elapsed(self, started_ms):
        return min(0x7fffffff, self.engine.time_ms - started_ms)

    def _preset(self, node, scope):
        return self._timing_value(node, scope, 'PRE', node.get('preset'))

    def _timing_value(self, node, scope, member, expression):
        memory = self.engine.memory
        operand = node['operand']
        reference = operand + '.' + member
        label = node.get('kind', 'action').lower()
        problem = f'SFC {label} {operand} requires a known nonnegative DINT {member}'
        if expression is None:
            preset = memory.read(reference, scope)
            if type(preset) is not int or preset < 0:
                raise ModelError(problem)
            return preset
        self._charge()
        result = self.engine.structured.value(expression, scope, 'DINT')
        if type(result) not in (int, float) or result < 0:
            raise ModelError(problem)
        try:
            preset = coerce(result, 'DINT')
        except (ValueError, OverflowError) as error:
            raise ModelError(problem) from error
        memory.write(reference, preset, scope)
        return preset

    def _charge(self):
        self.engine.budget -= 1
        if self.engine.budget < 0:
            raise ModelError('SFC instruction budget exceeded')

    def _transition_fires(self, routine, identity, scope, depth, context):
        self._charge()
        engine = self.engine
        transition = routine.diagram['nodes'][identity]
        step_through = self.positions[routine.key].step_through == identity
        value = self.forces[routine.key].get(identity) if self.forces_enabled else None
        forced = step_through or value is not None
        if step_through:
            self._clear_step_through(routine)
            advance = True
        elif forced:
            advance = value
        elif 'call' in transition:
            advance = engine.calls.call(Op('JSR', transition['call']), scope, depth, transition=True)
        else:
            advance = engine.structured.boolean(transition['condition'], scope)
        if transition['operand']:
            engine.memory.write(transition['operand'], advance, scope)
        engine.trace.append({'routine': routine.key, 'context': context, 'number': identity,
                             'language': 'SFC', 'power': advance, 'events': [],
                             'task': engine._executing_task, 'release_ms': engine.time_ms,
                             **({'forced': True} if forced else {}),
                             **({'step_through': True} if step_through else {})})
        if len(engine.trace) > 5000:
            del engine.trace[:-5000]
        return advance

    def _run_action(self, routine, action, scope, depth, context, pulses, *, first=False,
                    transient=False, pulse=False, cleanup=False):
        engine, memory = self.engine, self.engine.memory
        operand = action['operand']
        if self.action_count and not cleanup and (pulse or self._diagnostic_value(operand + '.A', scope) is not True):
            self._increment_count(operand, scope)
        if transient:
            self._charge()
            pulses.add(operand)
        else:
            pulses.discard(operand)
        body = routine.sfc_actions.get(action['id'])
        self._action_status(operand, scope, True, final=transient and body is not None)
        if body is not None:
            previous_first_scan = memory.first_scan
            memory.first_scan = first
            try:
                engine._execute_routine(body, scope, depth, context)
            finally:
                memory.first_scan = previous_first_scan

    def _update_shared_action(self, group, identity, scope, active, pulses, *, running, final=False):
        # An occurrence ending must leave the shared output on while another step holds it.
        was_active = not active.isdisjoint(group.occurrences) or group.operand in pulses
        if self.action_count and (running or final) and not was_active:
            self._increment_count(group.operand, scope)
        if running:
            active.add(identity)
        else:
            active.discard(identity)
        if final:
            self._charge()
            pulses.add(group.operand)
        self._action_status(group.operand, scope,
                            not active.isdisjoint(group.occurrences) or group.operand in pulses)

    def _actions(self, routine, step, state, scope, depth, context, stored, scanned, pulses, shared_active, *,
                 first, last=False):
        if not last and (self.step_scan_active or self._is_packed(step, scope)):
            self.engine.memory.write(step['operand'] + '.SA', not first, scope)
        deadlines = dict(state.deadlines)
        action_pauses = dict(state.action_pauses)
        for action in step['actions']:
            qualifier = action.get('qualifier')
            if qualifier == 'R':
                self._charge()
                target = action['target']
                target_action = routine.diagram['stored_actions'][target]
                prior = stored.pop(target, None)
                scanned.discard(target)
                if self.programmatic_reset and prior is not None and prior.active:
                    self._run_action(routine, target_action, scope, depth, context, pulses, transient=True, cleanup=True)
                elif target_action['operand'] not in pulses:
                    if self.automatic_reset and prior is not None and prior.active:
                        self._postscan_action(routine, target_action['operand'], scope, depth=depth)
                    self._action_status(target_action['operand'], scope, False)
            elif qualifier in STORED_QUALIFIERS:
                identity = action['id']
                starting = first and identity not in stored
                if starting:
                    stored[identity] = StoredActionState(state.started_ms, qualifier in ('S', 'SL'))
                if identity in stored and identity not in scanned:
                    self._scan_stored_action(routine, action, scope, depth, context, stored, pulses, first=starting)
                    scanned.add(identity)
            elif qualifier is None:
                group = self.shared_actions.get(routine.key, {}).get(action['id'])
                if group is None:
                    self._run_action(routine, action, scope, depth, context, pulses, first=first, transient=last)
                else:
                    self._update_shared_action(group, action['id'], scope, shared_active, pulses,
                                               running=not last, final=last)
            elif ((last and qualifier in ('P0', 'P')) or (first and not last and qualifier in ('P1', 'P'))):
                self._run_action(routine, action, scope, depth, context, pulses,
                                 first=first and not last, transient=True, pulse=True)
            elif qualifier in STEP_TIMED_QUALIFIERS:
                elapsed = self._elapsed(state.started_ms + action_pauses.get(action['id'], 0))
                self._scan_timed_action(routine, action, scope, depth, context, deadlines, pulses,
                                        elapsed, first=first, last=last)
        reached = tuple(deadlines.items())
        return replace(state, deadlines=reached) if reached != state.deadlines else state

    def _scan_timed_action(self, routine, action, scope, depth, context, deadlines, pulses, elapsed, *, first, last):
        self._charge()
        identity, operand = action['id'], action['operand']
        limited = action['qualifier'] == 'L'
        crossed = identity in deadlines
        if not crossed and elapsed >= self._preset(action, scope):
            deadlines[identity] = elapsed
        reached = identity in deadlines
        age = deadlines[identity] if limited and reached else elapsed
        self.engine.memory.write(operand + '.T', age, scope)
        active = not reached if limited else reached
        expired = limited and reached and not crossed and not first
        if (last and active) or (self.programmatic_reset and expired):
            self._run_action(routine, action, scope, depth, context, pulses, transient=True, cleanup=expired)
        elif active:
            self._run_action(routine, action, scope, depth, context, pulses, first=first if limited else not crossed)
        else:
            if self.automatic_reset and expired:
                self._postscan_action(routine, operand, scope, depth=depth)
            self._action_status(operand, scope, False)

    def _scan_stored_action(self, routine, action, scope, depth, context, stored, pulses, *, first=False):
        self._charge()
        identity, operand, qualifier = action['id'], action['operand'], action['qualifier']
        state = stored[identity]
        if qualifier in STORED_TIMED_QUALIFIERS:
            elapsed = self._elapsed(state.started_ms)
            self.engine.memory.write(operand + '.T', elapsed, scope)
            if qualifier == 'SL' and elapsed >= self._preset(action, scope):
                del stored[identity]
                if self.programmatic_reset and not first:
                    self._run_action(routine, action, scope, depth, context, pulses, transient=True, cleanup=True)
                else:
                    if self.automatic_reset and not first:
                        self._postscan_action(routine, operand, scope, depth=depth)
                    self._action_status(operand, scope, False)
                return
            if not state.active:
                if elapsed < self._preset(action, scope):
                    self._action_status(operand, scope, False)
                    return
                stored[identity] = replace(state, active=True)
                first = True
        self._run_action(routine, action, scope, depth, context, pulses, first=first)

    def _remaining_actions(self, routine, scope, depth, context, stored, scanned, pulses):
        for identity in tuple(stored):
            if identity not in scanned:
                self._scan_stored_action(routine, routine.diagram['stored_actions'][identity],
                                         scope, depth, context, stored, pulses)

    def _activate(self, nodes, identities, scope, *, deferred=()):
        states = []
        for identity in identities:
            held = identity in deferred
            if not held:
                self.engine.memory.write(nodes[identity]['operand'] + '.X', True, scope)
                self._count_activation(nodes[identity], scope)
            states.append(StepState(identity, entered=not held, deferred=held))
        return tuple(states)

    def _transition_targets(self, routine, transition, scope):
        graph = routine.diagram
        fork = graph['parallel'].get(transition)
        starts = tuple(lane[0] for lane in fork['lanes']) if fork else (graph['links'][transition],)
        deferred = self.forces[routine.key] if fork and self.forces_enabled else ()
        return self._activate(graph['nodes'], starts, scope, deferred=deferred)

    def _choose_transition(self, routine, options, scope, depth, context):
        return next((identity for identity in options
                     if self._transition_fires(routine, identity, scope, depth, context)), None)

    def _mark_step_last_scan(self, step, scope):
        memory = self.engine.memory
        operand = step['operand']
        packed = self._is_packed(step, scope)
        if self.step_scan_active or packed:
            memory.write(operand + '.SA', False, scope)
        if self.step_last_scan or (packed and not self.automatic_reset):
            memory.write(operand + '.LS', True, scope)

    def _leave(self, routine, step, state, scope, depth, context, stored, scanned, pulses, shared_active, *,
               first):
        memory = self.engine.memory
        operand = step['operand']
        self._mark_step_last_scan(step, scope)
        if self.step_max_time:
            self._record_step_max(step, scope)
        if self._uses_alarm_limit(step, scope, 'Low'):
            self._check_time_alarm(step, scope, self._elapsed(state.started_ms + state.paused_ms), 'Low')
        reached = dict(state.deadlines) if self.automatic_reset else ()
        if self.programmatic_reset:
            self._actions(routine, step, state, scope, depth, context, stored, scanned, pulses, shared_active,
                          first=first, last=True)
        for action in step['actions']:
            qualifier = action.get('qualifier')
            if qualifier == 'DS':
                pending = stored.get(action['id'])
                if pending is not None and not pending.active:
                    del stored[action['id']]
                    self._action_status(action['operand'], scope, False)
            elif not self.programmatic_reset:
                if qualifier is None or qualifier in STEP_TIMED_QUALIFIERS:
                    if self.automatic_reset and not first and self._ends_with_step(action, reached):
                        self._postscan_action(routine, action['operand'], scope, depth=depth)
                    group = self.shared_actions.get(routine.key, {}).get(action['id'])
                    if group is None:
                        self._action_status(action['operand'], scope, False)
                    else:
                        self._update_shared_action(group, action['id'], scope, shared_active, pulses, running=False)
                elif qualifier in ('P0', 'P'):
                    self._run_action(routine, action, scope, depth, context, pulses, transient=True, pulse=True)
        for field in ('X', 'FS'):
            memory.write(operand + '.' + field, False, scope)
        if self.step_last_scan or (not self.automatic_reset and self._is_packed(step, scope)):
            memory.write(operand + '.LS', False, scope)

    def execute(self, routine, scope, depth, context):
        transfer = routine.diagram.get('sbr_ret')
        if transfer is None or not (transfer['in'] or transfer['ret']):
            self._execute_scan(routine, scope, depth, context)
            return
        calls = self.engine.calls
        header, returns = calls.signature(routine)
        received, returned = {}, {}
        if header is not None:
            self._charge()
            calls.receive(header, scope, received)
        self._execute_scan(routine, scope, depth, context)
        if returns:
            self._charge()
            calls.returned(returns[0], scope, returned)
        engine = self.engine
        engine.trace.append({'routine': routine.key, 'context': context, 'number': transfer['id'],
                             'language': 'SFC', 'power': True, 'events': [], 'detail': 'SBR/RET',
                             'input_samples': received.get('operand_samples', []),
                             'return_samples': returned.get('operand_samples', []),
                             'task': engine._executing_task, 'release_ms': engine.time_ms})
        if len(engine.trace) > 5000:
            del engine.trace[:-5000]

    def _execute_scan(self, routine, scope, depth, context):
        resuming = self.is_resuming(routine)
        self._scan(routine, scope, depth, context)
        if resuming and self.is_resuming(routine) and not self.is_paused(routine):
            position = self.positions[routine.key]
            self.engine.set_instruction_record(self.positions, routine.key, replace(position, resuming=False))

    def _scan(self, routine, scope, depth, context):
        if routine.key not in self.positions:
            self.prescan(routine, scope)
        previous = self.positions[routine.key]
        if previous.reset_to is not None:
            previous = self._reset_chart(routine, previous, scope, previous.reset_to, depth,
                                         context=context, reset_marker=previous.reset_marker)
        if previous.paused or previous.reset_to is not None:
            self._clear_step_through(routine)
            return
        if previous.reset_marker is not None:
            self._write_reset_marker(routine, previous.reset_marker, False, scope)
            previous = replace(previous, reset_marker=None)
            self.engine.set_instruction_record(self.positions, routine.key, previous)
        graph = routine.diagram
        nodes = graph['nodes']
        shared_active = set(previous.shared_active)
        groups = self.shared_actions.get(routine.key, {})
        held = {groups[identity].operand for identity in shared_active}
        for operand in sorted(previous.pulses - held):
            if self.automatic_reset:
                self._postscan_action(routine, operand, scope, depth=depth)
            self._action_status(operand, scope, False)
        pulses = set()
        stored = dict(previous.stored)
        scanned = set()
        states = previous.steps
        entered = []
        for state in states:
            if state.deferred:
                if (not self.forces_enabled or self.forces[routine.key].get(state.active) is not False
                        or previous.step_through == state.active):
                    state, = self._activate(nodes, (state.active,), scope)
            elif not state.entered:
                self._count_activation(nodes[state.active], scope)
                state = replace(state, entered=True)
            entered.append(state)
        states = tuple(entered)
        eligible = {state.active for state in states if not state.deferred}
        blocked_joins = set()
        while any(not state.deferred and nodes[state.active]['kind'] != 'Stop' for state in states):
            states, eligible = self._advance(routine, states, eligible, scope, depth, context,
                                             stored, scanned, pulses, shared_active, blocked_joins)
            current = self.positions[routine.key]
            if not self.until_false or current.paused or current.reset_to is not None:
                break
            if not eligible:
                ready = {state.active for state in states if state.started_ms is not None}
                if not any(join not in blocked_joins and ready.issuperset(finals)
                           for join, finals in graph['convergences'].items()):
                    break
        self._remaining_actions(routine, scope, depth, context, stored, scanned, pulses)
        self._save_invocation(routine, states, stored, pulses, shared_active)

    def _advance(self, routine, states, eligible, scope, depth, context, stored, scanned, pulses,
                 shared_active, blocked_joins):
        graph = routine.diagram
        nodes = graph['nodes']
        convergence_choices = graph.get('convergence_choices', {})
        ready_steps = {state.active for state in states if state.started_ms is not None}
        steps = {state.active: (self._refresh_step(nodes[state.active], state, scope)
                                if state.active in eligible and nodes[state.active]['kind'] == 'Step' else state)
                 for state in states}
        departed = set()
        following = []
        activated = set()
        for state in steps.values():
            if state.active in departed:
                continue
            if state.deferred:
                following.append(state)
                continue
            step = nodes[state.active]
            join = graph['joins'].get(state.active)
            if join is not None and join not in blocked_joins:
                finals = graph['convergences'][join]
                if ready_steps.issuperset(finals):
                    chosen = self._choose_transition(routine, convergence_choices.get(join, (join,)),
                                                     scope, depth, context)
                    if chosen is not None:
                        for identity in finals:
                            self._leave(routine, nodes[identity], steps[identity], scope, depth, context,
                                        stored, scanned, pulses, shared_active, first=identity not in ready_steps)
                        departed.update(finals)
                        destinations = self._transition_targets(routine, chosen, scope)
                        activated.update(state.active for state in destinations if not state.deferred)
                        following.extend(destinations)
                        continue
                    blocked_joins.add(join)
            if state.active not in eligible or step['kind'] == 'Stop':
                following.append(state)
                continue
            chosen = self._choose_transition(routine, graph['choices'].get(state.active, ()), scope, depth, context)
            if chosen is None:
                following.append(self._actions(routine, step, state, scope, depth, context,
                                               stored, scanned, pulses, shared_active,
                                               first=state.active not in ready_steps))
                continue
            self._leave(routine, step, state, scope, depth, context, stored, scanned, pulses,
                        shared_active, first=state.active not in ready_steps)
            destinations = self._transition_targets(routine, chosen, scope)
            activated.update(state.active for state in destinations if not state.deferred)
            following.extend(destinations)
        return tuple(following), activated

    def _save_invocation(self, routine, steps, stored, pulses, shared_active):
        # Keep control requests issued by subroutines during this invocation.
        current = self.positions[routine.key]
        position = replace(current, steps=tuple(steps), stored=tuple(stored.items()), pulses=frozenset(pulses),
                           shared_active=frozenset(shared_active), step_through=None)
        if position != current:
            self.engine.set_instruction_record(self.positions, routine.key, position)


def description():
    return {'profile': 'v35-5580-sequential-chart',
            'supported': ['initial step', 'directed sequence and loop', 'BOOL ST transition', 'ladder or ST transition JSR with EOT',
                          'free-standing text boxes and attached chart comments',
                          'reused BOOL transition result tags within one chart',
                          'opt-in simulation of saved SFC transition and simultaneous path forces',
                          'session-local SFC force installation, replacement and removal',
                          'one-invocation Step Through for a reached transition or a held path',
                          'typed SbrRet parameter copies, including indexed elements, at chart invocation boundaries',
                          'default and user-defined selection priorities',
                          'simultaneous paths with selection, loops and matched nested groups',
                          'direct transition jumps to a simultaneous split, including between groups in the same lane',
                          'prioritized selection after top-level and nested simultaneous convergences',
                          'non-stored and stored ST and Boolean actions', 'shared non-stored Boolean actions',
                          'ST instruction calls and JSR from ST actions',
                          'reset of a stored action',
                          'rising, falling and both-edge pulse actions',
                          'time-delayed and time-limited actions with tag presets',
                          'stored timing with DS, SD and SL', 'step and action preset expressions',
                          'latched step high and low time alarms with tag or expression limits',
                          'optional Step, Stop and Action activation counts and Step maximum completed time',
                          'continuing step SA status and last-scan LS status for Programmatic Reset and Don’t Scan',
                          'packed Step, Action and Stop Status with named BOOL aliases',
                          'automatic postscan of non-retentive ST assignments, ladder coils and timers, ST/FBD enables and qualified AOIs',
                          'automatic reset of called charts independent of the Run-entry restart position',
                          'SFP pause and resume with optional step and action PauseTimer flags',
                          'SFR reset to an initial step, named step or Stop, with optional Reset members',
                          'Stop for a whole chart or a simultaneous path, including alternatives to a convergence'],
            'execution': 'CurrentActive or UntilFalse with supported DontScan, ProgrammaticReset and AutomaticReset profiles'}
