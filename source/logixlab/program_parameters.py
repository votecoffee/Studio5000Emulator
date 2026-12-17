"""Buffered Program connections shared by the task scheduler."""
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from itertools import chain
import re

from .calls import shape
from .fifo_values import record_type
from .integer_math import CONTROLLERS
from .model import INT_BITS, Memory, ModelError, PRIMITIVE_ARRAY_TYPES, UnknownValueError
from .numeric_fill import scalar_count
from .time_values import TYPES as TIME_TYPES


NAME = r'[A-Za-z_][A-Za-z_0-9]*'
MODULE_TAG = rf'{NAME}(?::[0-9]{{1,3}})?:[IiOo]'
SELECTION = rf'(?:\.(?:{NAME}|[0-9]{{1,3}})|\[[0-9]{{1,6}}(?:\s*,\s*[0-9]{{1,6}}){{0,2}}\])*'
CONTROLLER_ENDPOINT = re.compile(rf'(?P<tag>{MODULE_TAG}|{NAME})(?P<selection>{SELECTION})')
PROGRAM_ENDPOINT = re.compile(rf'(?P<tag>{NAME})(?P<selection>{SELECTION})')
PARAMETER_ALIAS_TYPES = frozenset(('BOOL', 'REAL', *INT_BITS, *TIME_TYPES))
LIVE_INSTRUCTION_RECORDS = frozenset(('FBD_TIMER', 'FBD_COUNTER', 'FBD_ONESHOT'))


@dataclass(frozen=True)
class Address:
    key: str
    parts: tuple
    ref: str
    dtype: str
    dims: tuple
    size: int

    @property
    def bit(self):
        return bool(self.parts and isinstance(self.parts[-1], tuple))

    def read(self, memory):
        if self.bit:
            try:
                return memory.read(self.ref, mutable=False)
            except UnknownValueError:
                return None
        return memory.at(self.key, self.parts, mutable=False)

    def check_module_write(self):
        if self.key.endswith(':i'):
            raise ModelError(f'Module Input image is read-only for Program connections: {self.ref}')

    def store(self, memory, value):
        if self.bit:
            if value is None:
                raise ModelError(f'Unknown source for Program connection to packed bit {self.ref}')
            memory.write(self.ref, value)
        else:
            memory.store(self.key, self.parts, value)


@dataclass(frozen=True)
class InputCopy:
    source: Address
    destination: Address
    buffered: bool


def declared_endpoint(project, reference):
    reference = reference.strip()
    explicit = reference.startswith('\\')
    base, dot, tail = reference.removeprefix('\\').partition('.')
    match = CONTROLLER_ENDPOINT.fullmatch(reference.removeprefix('\\'))
    scope = ''
    # A bare dotted path may be a controller member or a Program parameter.
    if dot and (explicit or match is None or match['tag'].lower() not in project.tags):
        if re.fullmatch(NAME, base):
            scope, match = base, PROGRAM_ENDPOINT.fullmatch(tail)
    if match is None:
        raise ModelError(f'Expected a fixed tag endpoint, found {reference!r}')
    name, suffix = match.group('tag', 'selection')
    key = f'Program:{scope}.{name}'.lower() if scope else name.lower()
    tag = project.tags.get(key)
    if tag is None:
        raise ModelError(f'Unknown endpoint {reference!r}')
    if tag.tag_class != 'Standard' or (
        tag.scope and project.programs[tag.scope]['class'] != 'Standard'
    ):
        raise ModelError('Endpoints must be Standard tags in Standard Programs')
    return tag, suffix, tag.usage if tag.scope else 'Controller'


def controller_alias_target(project, tag, selection, protected):
    seen = set()
    while tag.alias:
        key = tag.key.casefold()
        if key in seen:
            raise ModelError(f'Controller alias cycle at {tag.key}')
        seen.add(key)
        if tag.constant and protected is None:
            protected = tag
        match = CONTROLLER_ENDPOINT.fullmatch(tag.alias.strip())
        if match is None:
            raise ModelError(f'Controller alias {tag.key} requires a fixed controller target')
        target = project.tags.get(match['tag'].casefold())
        if target is None or target.tag_class != 'Standard' or target.problem:
            raise ModelError(f'Controller alias {tag.key} requires a supported Standard controller target')
        tag = target
        selection = match['selection'] + selection
    return tag, selection, protected


def endpoint(memory, endpoint_spec, addresses, *, live_reference=False):
    tag, suffix, usage = endpoint_spec
    project = memory.project
    base, selection = tag, suffix
    protected = tag if tag.constant else None
    if tag.alias and usage in ('Input', 'Output', 'Public'):
        pattern = CONTROLLER_ENDPOINT if usage == 'Public' else PROGRAM_ENDPOINT
        match = pattern.fullmatch(tag.alias.strip())
        if match is None:
            allowed = 'local or controller' if usage == 'Public' else 'local'
            raise ModelError(f'{usage} alias {tag.key} requires a fixed {allowed} target')
        name = match['tag'].lower()
        base = project.tags.get(f'Program:{tag.scope}.{name}'.lower()) or project.tags.get(name)
        if base is None:
            raise ModelError(f'Unknown {usage} alias target {tag.alias!r} for {tag.key}')
        if usage != 'Public' and (base.scope != tag.scope or base.usage != 'Local' or base.tag_class != 'Standard'):
            raise ModelError(f'{usage} alias {tag.key} must target a Standard Local tag in its Program')
        if base.tag_class != 'Standard' or (base.scope and base.usage != 'Local'):
            raise ModelError(f'Public alias {tag.key} must target a Local tag or controller tag of Standard class')
        selection = match['selection'] + suffix

    if not base.scope and base.alias and usage in ('Controller', 'Public'):
        base, selection, protected = controller_alias_target(project, base, selection, protected)
    if tag.problem or base.alias or base.problem:
        raise ModelError(f'Endpoint {tag.key!r} requires a supported base tag')
    base_type = base.dtype.upper()
    additional_records = LIVE_INSTRUCTION_RECORDS if live_reference else ()
    if base_type not in PRIMITIVE_ARRAY_TYPES and not record_type(
        project, base_type, additional_records=additional_records
    ):
        raise ModelError(f'{base.dtype} lacks a supported logical value-copy schema')
    key, parts, dtype = memory.resolve(base.key + selection)
    parts = tuple(parts)
    address_key = key, parts
    if address_key not in addresses:
        bit = parts and isinstance(parts[-1], tuple)
        value = None if bit else memory.at(key, parts, mutable=False)
        size = scalar_count(value) if isinstance(value, (dict, list)) else 0
        addresses[address_key] = Address(key, parts, memory.address(key, parts), dtype.upper(), shape(value), size)
    address = addresses[address_key]
    if usage in ('Input', 'Output') and tag.alias:
        if suffix:
            raise ModelError(f'{usage} alias {tag.key} requires a whole scalar parameter endpoint')
        if address.dims or address.dtype not in PARAMETER_ALIAS_TYPES:
            raise ModelError(f'{usage} alias {tag.key} requires a supported BOOL, integer, REAL or time/date scalar')
    return address, tag, usage, protected or (base if base.read_only else None)


def bind_inouts(project):
    """Resolve Program references before any engine copies initial values."""
    publications = []
    if not any(tag.scope and tag.usage == 'InOut' for tag in project.tags.values()):
        return [], publications
    # This lookup borrows declared values. It resolves only fixed addresses
    # and never copies or writes the controller's initial tag data.
    memory = Memory(project, starting_values={key: tag.value for key, tag in project.tags.items()},
                    _borrow_initial_values=True)
    problems, bindings, addresses = [], {}, {}
    for left, right in project.parameter_connections:
        try:
            first = declared_endpoint(project, left)
            second = declared_endpoint(project, right)
        except ModelError:
            # The regular connection preflight reports malformed endpoints.
            continue
        if 'InOut' not in (first[2], second[2]):
            continue
        if first[2] != 'InOut':
            first, second = second, first
        formal, suffix, _ = first
        target, target_suffix, target_usage = second
        try:
            if project.version != '35' or project.processor.upper() not in CONTROLLERS:
                raise ModelError('Program InOut requires the v35 ControlLogix 5580 software profile')
            if suffix:
                raise ModelError('Bind the entire InOut parameter')
            if formal.key in bindings:
                raise ModelError(f'{formal.key} allows one binding')
            if formal.problem != 'Unbound Program InOut':
                raise ModelError(f'{formal.key} requires a valid Program InOut declaration')
            if formal.dtype.upper() == 'MESSAGE':
                # The configured controller tag owns both the record and queue.
                if (formal.constant or formal.inout_dimensions or target_suffix
                        or target_usage != 'Controller' or target.key.casefold() not in project.message_configs):
                    raise ModelError('MESSAGE InOut requires a writable scalar binding to a configured controller MESSAGE')
                bindings[formal.key] = formal, target.key, None
                continue
            if target_usage == 'Output':
                if not formal.constant:
                    raise ModelError('Output target requires a constant Program InOut')
            elif target_usage not in ('Controller', 'Input', 'Public'):
                raise ModelError('Program InOut requires a controller tag, Input or Public parameter')
            if formal.inout_dimensions and target_suffix:
                raise ModelError('Program InOut arrays require a whole array target')
            selected, _, _, protected = endpoint(memory, second, addresses, live_reference=target_usage != 'Output')
            if not formal.constant:
                selected.check_module_write()
                if protected is not None:
                    raise ModelError('Writable Program InOut requires a writable target')
            if formal.dtype.upper() != selected.dtype:
                raise ModelError('Program InOut and its target require matching data types')
            if formal.inout_dimensions != selected.dims:
                raise ModelError('Program InOut and its target require matching array dimensions')
            publication = selected if target_usage == 'Output' else None
            bindings[formal.key] = formal, selected.ref, publication
        except ModelError as error:
            problems.append(f'Program connection {left!r} / {right!r}: {error}')
    for formal, reference, publication in bindings.values():
        if publication is not None:
            # Give the receiving parameter storage for the last completed
            # Output. Normal memory tracking covers publication and rollback.
            formal.value = deepcopy(publication.read(memory))
            publications.append((publication, formal.key.lower()))
        else:
            formal.alias = reference
        formal.problem = ''
    return problems, publications


def direction(first, second):
    for source, dest in ((first, second), (second, first)):
        if ((dest[2] == 'Input' and source[2] in ('Output', 'Public', 'Controller'))
                or (source[2] == 'Output' and dest[2] in ('Public', 'Controller'))):
            return source, dest
    raise ModelError('Expected a supported Input or Output parameter connection')


class DestinationClaims:
    """Track destinations that must not share storage within one copy group."""

    def __init__(self):
        self.paths = set()
        self.prefixes = set()

    def overlaps(self, address):
        return (address.key, address.parts) in self.prefixes or any(
            (address.key, address.parts[:length]) in self.paths
            for length in range(len(address.parts))
        )

    def claim(self, address):
        if self.overlaps(address):
            return False
        self.paths.add((address.key, address.parts))
        self.prefixes.update((address.key, address.parts[:length])
                             for length in range(len(address.parts) + 1))
        return True


def overlapping_sources(connections, destinations):
    return tuple(dict.fromkeys(source for source, _ in connections if destinations.overlaps(source)))


def alias_overlap_problems(memory, addresses):
    project = memory.project
    claims = defaultdict(DestinationClaims)
    for tag in project.tags.values():
        usage = tag.usage
        if (not tag.alias or usage not in ('Input', 'Output') or not tag.scope
                or tag.tag_class != 'Standard' or project.programs[tag.scope]['class'] != 'Standard'):
            continue
        try:
            address, _, _, _ = endpoint(memory, (tag, '', usage), addresses)
        except ModelError:
            # The endpoint or operand check reports unsupported aliases when used.
            continue
        if not claims[usage].claim(address):
            yield f'{tag.key}: {usage} alias overlaps another {usage} alias at {address.ref}'


class ProgramConnections:
    def __init__(self, memory, *, enabled):
        project = memory.project
        self.inputs = defaultdict(list)
        self.outputs = defaultdict(list)
        self.buffered = defaultdict(set)
        self.inout_outputs = defaultdict(list)
        self.overwritten_inputs = {}
        self.overwritten_outputs = {}
        self.direct_outputs = defaultdict(list)
        self.problems = []
        if project.version != '35' or project.processor.upper() not in CONTROLLERS:
            if project.parameter_connections:
                self.problems.append('Program connections require the v35 ControlLogix 5580 software profile')
            return

        addresses = {}
        if enabled:
            self.problems.extend(alias_overlap_problems(memory, addresses))
            for source, dest in project.program_inout_publications:
                producer = project.tags[source.key].scope.casefold()
                self.inout_outputs[producer].append((source, dest))

        supplied_inputs = defaultdict(DestinationClaims)
        published_outputs = defaultdict(DestinationClaims)
        seen = set()
        for first, second in project.parameter_connections:
            try:
                ends = (declared_endpoint(project, first), declared_endpoint(project, second))
                if any(usage == 'InOut' for _, _, usage in ends):
                    continue
                source, dest = direction(*(endpoint(memory, end, addresses) for end in ends))
                read, source_tag, source_usage, _ = source
                write, dest_tag, dest_usage, protected = dest
                if read.dtype != write.dtype:
                    raise ModelError('Endpoints require matching data types')
                if read.dims != write.dims:
                    raise ModelError('Endpoints require matching array dimensions')
                write.check_module_write()
                if protected is not None:
                    if protected.consumed_from is not None:
                        raise ModelError(f'Consumed destination {protected.key} is read-only')
                    raise ModelError(f'Destination {protected.key} is constant')

                if dest_usage == 'Input':
                    receiver = dest_tag.scope.casefold()
                    if not supplied_inputs[receiver].claim(write):
                        raise ModelError(f'Input {write.ref} allows one sourcing connection per overlapping address')
                    memory.connected_input_paths.setdefault(write.key, set()).add(write.parts)
                    if enabled:
                        buffered = source_usage == 'Output'
                        self.inputs[receiver].append(InputCopy(read, write, buffered))
                        if buffered:
                            self.buffered[source_tag.scope.casefold()].add(read)
                else:
                    producer = source_tag.scope.casefold()
                    if (read, write) in seen:
                        raise ModelError('Duplicate parameter connection')
                    if not published_outputs[producer].claim(write):
                        raise ModelError(f'Outputs overlap at {write.ref} in Program {source_tag.scope}')
                    if enabled:
                        self.outputs[producer].append((read, write))
                    seen.add((read, write))
            except ModelError as error:
                self.problems.append(f'Program connection {first!r} / {second!r}: {error}')

        for receiver, connections in self.inputs.items():
            # Keep live and buffered reads distinct even when their addresses match.
            overlapping = tuple(connection for connection in connections
                                if supplied_inputs[receiver].overlaps(connection.source))
            if overlapping:
                self.overwritten_inputs[receiver] = overlapping
        for producer, destinations in published_outputs.items():
            overlapping = overlapping_sources(chain(
                self.outputs.get(producer, ()), self.inout_outputs.get(producer, ())
            ), destinations)
            if overlapping:
                self.overwritten_outputs[producer] = overlapping

    def register_direct_outputs(self, memory):
        for key, size in memory.direct_output_sizes.items():
            self.direct_outputs[memory.project.tags[key].scope.casefold()].append((key, size))

    def charge(self, engine, size):
        engine.budget -= size
        if engine.budget < 0:
            raise ModelError('Program connection scalar-member budget exceeded')

    def begin(self, program, engine, active_outputs):
        memory = engine.memory
        for key, size in self.direct_outputs.get(program, ()):
            self.charge(engine, size)
            value = memory.direct_output_root(key)
            memory.active_direct_outputs[key] = deepcopy(value) if size else value
        # A higher priority event may sample these outputs while their Program
        # is still running. In that case the buffer retains the last completed value.
        for source in self.buffered.get(program, ()):
            self.charge(engine, source.size)
            value = source.read(memory)
            active_outputs[source] = deepcopy(value) if source.size else value
        # Sample live sources that an earlier Input copy could overwrite.
        # Previously buffered Outputs already have independent storage.
        captured = self.capture(engine, dict.fromkeys(
            connection.source for connection in self.overwritten_inputs.get(program, ())
            if not connection.buffered or connection.source not in active_outputs
        ))
        for connection in self.inputs.get(program, ()):
            source = connection.source
            self.charge(engine, source.size)
            if connection.buffered and source in active_outputs:
                value = active_outputs[source]
            else:
                value = captured[source] if source in captured else source.read(memory)
            with memory.program_write_context(program):
                connection.destination.store(memory, value)

    def capture(self, engine, sources):
        captured = {}
        for source in sources:
            self.charge(engine, source.size)
            value = source.read(engine.memory)
            captured[source] = deepcopy(value) if source.size else value
        return captured

    def complete(self, program, engine, active_outputs):
        memory = engine.memory
        for key, _ in self.direct_outputs.get(program, ()):
            del memory.active_direct_outputs[key]
        for source in self.buffered.get(program, ()):
            del active_outputs[source]
        # A publication can overwrite the backing storage of another Output.
        # Preserve those completed values before any destination is changed.
        captured = self.capture(engine, self.overwritten_outputs.get(program, ()))
        for source, dest in self.outputs.get(program, ()):
            self.charge(engine, source.size)
            value = captured[source] if source in captured else source.read(memory)
            dest.store(memory, value)
        for source, dest in self.inout_outputs.get(program, ()):
            self.charge(engine, source.size)
            value = captured[source] if source in captured else source.read(memory)
            memory.publish_program_output(dest, value)

    def description(self):
        return {
            'input_connections': sum(map(len, self.inputs.values())),
            'output_connections': sum(map(len, self.outputs.values())),
            'inout_output_connections': sum(map(len, self.inout_outputs.values())),
            'direct_output_tags': sum(map(len, self.direct_outputs.values())),
            'policy': 'Input copies at Program entry; Output publication at completion',
        }
