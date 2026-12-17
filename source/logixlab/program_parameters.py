"""Buffered scalar Program connections shared by the task scheduler."""
from collections import defaultdict
import re

from .integer_math import CONTROLLERS
from .model import ModelError, PRIMITIVE_ARRAY_TYPES


NAME = r'[A-Za-z_][A-Za-z_0-9]*'
ENDPOINT = re.compile(rf'\\?(?:(?P<program>{NAME})\.)?(?P<tag>{NAME})')


def endpoint(project, reference):
    match = ENDPOINT.fullmatch(reference)
    if match is None:
        raise ModelError(f'Expected a whole tag endpoint, found {reference!r}')
    scope, name = match.group('program', 'tag')
    key = f'Program:{scope}.{name}'.lower() if scope else name.lower()
    tag = project.tags.get(key)
    if tag is None:
        raise ModelError(f'Unknown endpoint {reference!r}')
    if tag.tag_class != 'Standard' or (
        tag.scope and project.programs[tag.scope]['class'] != 'Standard'
    ):
        raise ModelError('Endpoints must be Standard tags in Standard Programs')
    if tag.alias or tag.problem:
        raise ModelError(f'Endpoint {reference!r} requires a supported base tag')
    # Controller-scope base tags use their own connection rules.
    return key, tag, tag.usage if tag.scope else 'Controller'


def direction(first, second):
    for source, dest in ((first, second), (second, first)):
        if ((dest[2] == 'Input' and source[2] in ('Output', 'Public', 'Controller'))
                or (source[2] == 'Output' and dest[2] in ('Public', 'Controller'))):
            return source, dest
    raise ModelError('Expected a supported Input or Output parameter connection')


class ProgramConnections:
    def __init__(self, project, *, enabled):
        self.inputs = defaultdict(list)
        self.outputs = defaultdict(list)
        self.buffered = defaultdict(set)
        self.problems = []
        if not enabled or not project.parameter_connections:
            return
        if project.version != '35' or project.processor.upper() not in CONTROLLERS:
            self.problems.append('Program connections require the v35 ControlLogix 5580 software profile')
            return

        supplied_inputs = set()
        seen = set()
        for first, second in project.parameter_connections:
            try:
                source, dest = direction(endpoint(project, first), endpoint(project, second))
                source_key, source_tag, source_usage = source
                dest_key, dest_tag, dest_usage = dest
                dtype = source_tag.dtype.upper()
                if (dtype not in PRIMITIVE_ARRAY_TYPES or dtype != dest_tag.dtype.upper()
                        or isinstance(source_tag.value, (dict, list))
                        or isinstance(dest_tag.value, (dict, list))):
                    raise ModelError('Endpoints require matching scalar data types')
                if dest_tag.constant:
                    raise ModelError(f'Destination {dest_tag.key} is constant')
                if dest_key in supplied_inputs:
                    raise ModelError(f'Input {dest_tag.key} allows one sourcing connection')
                if (source_key, dest_key) in seen:
                    raise ModelError('Duplicate parameter connection')

                if dest_usage == 'Input':
                    supplied_inputs.add(dest_key)
                    self.inputs[dest_tag.scope.casefold()].append((source_key, dest_key))
                    if source_usage == 'Output':
                        self.buffered[source_tag.scope.casefold()].add(source_key)
                else:
                    self.outputs[source_tag.scope.casefold()].append((source_key, dest_key))
                seen.add((source_key, dest_key))
            except ModelError as error:
                self.problems.append(f'Program connection {first!r} / {second!r}: {error}')

    def begin(self, program, memory, active_outputs):
        # A higher priority event may sample these outputs while their Program
        # is still running. In that case the buffer retains the last completed value.
        for source in self.buffered.get(program, ()):
            active_outputs[source] = memory.at(source, (), mutable=False)
        for source, dest in self.inputs.get(program, ()):
            value = active_outputs[source] if source in active_outputs else memory.at(source, (), mutable=False)
            memory.store(dest, (), value)

    def complete(self, program, memory, active_outputs):
        for source in self.buffered.get(program, ()):
            del active_outputs[source]
        for source, dest in self.outputs.get(program, ()):
            memory.store(dest, (), memory.at(source, (), mutable=False))

    def description(self):
        return {
            'input_connections': sum(map(len, self.inputs.values())),
            'output_connections': sum(map(len, self.outputs.values())),
            'policy': 'Input copies at Program entry; Output publication at completion',
        }
