"""Compile the postscan writes supported for automatic SFC action cleanup."""

from . import function_blocks, st_counter, st_oneshot, st_timers
from .model import ModelError, operand_problem, operations
from .numeric_copy import static_reference
from .structured import walk

CLEAR_ENABLES = st_timers.INSTRUCTIONS | st_counter.INSTRUCTIONS | st_oneshot.INSTRUCTIONS
LADDER_TIMERS = ('TON', 'TOF')


def plan(engine, body, scope):
    targets = {}
    visited = set()
    visiting = set()

    def reset(ref, timer=None):
        if not static_reference(engine.memory, ref, scope, follow_aliases=True):
            raise ModelError(f'SFC Automatic Reset requires a fixed destination for {ref}')
        engine.memory.check_writable(ref, scope)
        targets[ref, timer] = None

    def reset_enables(ref):
        for field in ('EnableIn', 'EnableOut'):
            reset(f'{ref}.{field}')

    def call(op, allowed):
        if op.name == 'JSR':
            key, _, _ = engine.calls.call_spec(op, scope)
            if key in visiting:
                raise ModelError(f'Recursive JSR in SFC Automatic Reset at {key}')
            if key not in visited:
                visiting.add(key)
                collect(engine.project.routines[key])
                visiting.remove(key)
                visited.add(key)
        elif op.name not in allowed or op.name in engine.project.aois:
            raise ModelError(f'SFC Automatic Reset postscan for {op.name} is unsupported')

    def collect(routine):
        if routine.kind == 'ST':
            for statement in walk(routine.statements):
                if statement.kind == 'assign' and statement.reset:
                    reset(statement.target)
                elif statement.kind == 'call':
                    op = statement.op
                    if op.name in CLEAR_ENABLES and op.name not in engine.project.aois:
                        problem = operand_problem(op)
                        if problem:
                            raise ModelError(problem)
                        reset_enables(op.args[0])
                    else:
                        call(op, ('SBR', 'RET', 'TND', 'EOT'))
        elif routine.kind == 'RLL':
            for rung in routine.rungs:
                for op in operations(rung['nodes']):
                    if op.name in ('OTE', *LADDER_TIMERS) and op.name not in engine.project.aois:
                        problem = operand_problem(op)
                        if problem:
                            raise ModelError(problem)
                        reset(op.args[0], None if op.name == 'OTE' else op.name)
                    else:
                        call(op, ('XIC', 'XIO', 'AFI', 'NOP', 'OTL', 'OTU', 'RTO', 'CTU', 'CTD',
                                  'SBR', 'RET', 'TND', 'EOT'))
        elif routine.kind == 'FBD':
            for node in routine.diagram.get('nodes', ()):
                kind = node['kind']
                if kind == 'JSR':
                    call(function_blocks.jump(node), ())
                elif kind == 'Block' and node['type'] in CLEAR_ENABLES:
                    reset_enables(node['operand'])
                elif kind not in ('IRef', 'ORef', 'Function', *function_blocks.TRANSFERS):
                    name = node.get('type', kind)
                    raise ModelError(f'SFC Automatic Reset postscan for FBD {name} is unsupported')
        else:
            raise ModelError(f'SFC Automatic Reset postscan for a {routine.kind} routine is unsupported')

    collect(body)
    return tuple(targets)
