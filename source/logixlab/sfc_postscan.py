"""Compile and execute the postscan operations supported by SFC Automatic Reset."""

from dataclasses import dataclass

from . import (
    array_sort, array_statistics, bit_logic, bit_transfer, comparisons, control_operations,
    fbd_aois, fbd_bitwise, fbd_blocks, fbd_boolean, fbd_compare, fbd_convert, fbd_math,
    file_arithmetic, file_bit_compare, file_search, function_blocks, real_math,
    scalar_math, sequencer_operations,
    st_accumulate, st_bit_moves, st_capture, st_cc, st_counter, st_curves, st_derivative, st_digital,
    st_discrete, st_filter, st_imc, st_mmc, st_moving, st_oneshot, st_pi, st_pide,
    st_position_proportional, st_process_alarm, st_ramp_soak, st_rate,
    st_scale, st_select, st_signal, st_split_range, st_timers,
    string_conversions, string_operations,
)
from .model import ModelError, Op, operand_problem, operations
from .alarm_instructions import MODELS as ALARM_MODELS
from . import alarm_operands, alarm_set
from .numeric_conversions import INSTRUCTIONS as LADDER_CONVERSIONS
from .numeric_copy import static_reference
from .structured import walk

CLEAR_ENABLES = (st_timers.INSTRUCTIONS | st_counter.INSTRUCTIONS | st_oneshot.INSTRUCTIONS
                 | st_bit_moves.INSTRUCTIONS | st_select.INSTRUCTIONS
                 | st_scale.INSTRUCTIONS | st_signal.INSTRUCTIONS | st_rate.INSTRUCTIONS
                 | st_derivative.INSTRUCTIONS | st_filter.INSTRUCTIONS | st_capture.INSTRUCTIONS
                 | st_moving.INSTRUCTIONS | st_digital.INSTRUCTIONS
                 | st_accumulate.INSTRUCTIONS | st_discrete.INSTRUCTIONS
                 | st_position_proportional.INSTRUCTIONS | st_split_range.INSTRUCTIONS
                 | st_pi.INSTRUCTIONS | st_pide.INSTRUCTIONS | st_imc.INSTRUCTIONS | st_cc.INSTRUCTIONS
                 | st_mmc.INSTRUCTIONS | st_ramp_soak.INSTRUCTIONS
                 | st_process_alarm.INSTRUCTIONS
                 | {'DEDT'})
FBD_CLEAR_ENABLES = CLEAR_ENABLES | fbd_boolean.INSTRUCTIONS | {'MUX'}
# The v35 SEL and HMIBC tables specify no postscan action.
FBD_NO_POSTSCAN = (fbd_math.INSTRUCTIONS | fbd_compare.INSTRUCTIONS | fbd_convert.INSTRUCTIONS
                    | (fbd_bitwise.INSTRUCTIONS - FBD_CLEAR_ENABLES) | {'SEL', 'HMIBC'})
LADDER_TIMERS = ('TON', 'TOF')
SHARED_NO_POSTSCAN = (string_operations.INSTRUCTIONS | string_conversions.INSTRUCTIONS
                      | array_sort.INSTRUCTIONS
                      | {'COP', 'CPS', 'FLL', 'SIZE', 'CONCAT', 'MID', 'DTOS', 'STOD',
                         'GSV', 'SSV', 'SFP', 'SFR', 'EVENT', 'UID', 'UIE', 'IOT', 'MSG', 'HMIBC'})
ST_NO_POSTSCAN = SHARED_NO_POSTSCAN | {'SBR', 'RET', 'TND', 'EOT', 'SWPB'}
LADDER_NO_POSTSCAN = (
    (bit_logic.INSTRUCTIONS - {'OTE'})
    | bit_transfer.INSTRUCTIONS | scalar_math.INSTRUCTIONS | real_math.INSTRUCTIONS
    | LADDER_CONVERSIONS | control_operations.INSTRUCTIONS | sequencer_operations.INSTRUCTIONS
    | array_statistics.INSTRUCTIONS | file_arithmetic.INSTRUCTIONS | file_search.INSTRUCTIONS
    | file_bit_compare.INSTRUCTIONS
    | comparisons.INSTRUCTIONS | SHARED_NO_POSTSCAN
    | {'AFI', 'NOP', 'RTO', 'CTU', 'CTD', 'SBR', 'RET', 'TND', 'EOT', 'BRK',
       'MOV', 'CLR', 'CPT', 'RES', 'CMP', 'TRN', 'DTR', 'JMP', 'LBL', 'MCR', 'XRP', 'XRN'}
)


@dataclass(frozen=True)
class PostscanAOI:
    operation: Op
    fbd: bool
    logic: tuple


@dataclass(frozen=True)
class PostscanRoutine:
    logic: tuple


@dataclass(frozen=True)
class PostscanChart:
    key: str


def plan(engine, body, scope):
    programs = {}
    visiting = set()
    memory = engine.memory

    def collect(routine, scope, stack=()):
        steps = []

        def require_fixed(ref, label):
            if not static_reference(memory, ref, scope, follow_aliases=True, follow_bindings=True):
                raise ModelError(f'SFC Automatic Reset requires a fixed {label} for {ref}')

        def reset(ref, timer=None):
            if timer is None and alarm_operands.is_operand(ref):
                alarm_operands.destination(engine, ref, scope)
            else:
                require_fixed(ref, 'destination')
                memory.check_writable(ref, scope)
            steps.append((ref, timer))

        def reset_enables(ref):
            for field in ('EnableIn', 'EnableOut'):
                reset(f'{ref}.{field}')

        def reset_alarm_set(op):
            if problem := operand_problem(op):
                raise ModelError(problem)
            for field in alarm_set.FIELDS:
                reset(f'{op.args[1]}.{field}')

        def interpolate(op):
            for ref in op.args:
                require_fixed(ref, 'FGEN operand')
            st_curves.validate(engine, op, scope)
            steps.append(op)

        def addon(op, *, fbd=False):
            if op.name in stack or len(stack) >= 32:
                raise ModelError(f'Recursive or excessively nested AOI in SFC Automatic Reset: {op.name}')
            nested_stack = stack + (op.name,)
            with engine.addons.postscan_frame(op, scope, fbd=fbd, validate=True) as (definition, frame, _):
                logic = collect(definition.routines['logic'], frame, nested_stack)
                if definition.modes['Postscan']:
                    engine.addons.validate_postscan(definition, frame, nested_stack)
            steps.append(PostscanAOI(op, fbd, logic))

        def call(op, allowed):
            if op.name in engine.project.aois:
                addon(op)
            elif op.name in ('JSR', 'FOR'):
                if stack:
                    raise ModelError(f'{op.name} within an AOI is unsupported')
                if op.name == 'FOR':
                    key, _, _ = engine.calls.loop_spec(op, scope)
                else:
                    key, _, _ = engine.calls.call_spec(op, scope)
                callee = engine.project.routines[key]
                if callee.kind == 'SFC':
                    steps.append(PostscanChart(key))
                    return
                if key in visiting:
                    raise ModelError(f'Recursive JSR/FOR in SFC Automatic Reset at {key}')
                if len(visiting) >= 32:
                    raise ModelError('SFC Automatic Reset JSR/FOR nesting limit exceeded')
                if key not in programs:
                    visiting.add(key)
                    programs[key] = PostscanRoutine(collect(callee, scope))
                    visiting.remove(key)
                steps.append(programs[key])
            elif op.name not in allowed:
                raise ModelError(f'SFC Automatic Reset postscan for {op.name} is unsupported')

        if routine.kind == 'ST':
            for statement in walk(routine.statements):
                if statement.kind == 'assign' and statement.reset:
                    reset(statement.target)
                elif statement.kind == 'call':
                    op = statement.op
                    if op.name == 'FGEN' and op.name not in engine.project.aois:
                        interpolate(op)
                    elif op.name == 'ASO' and op.name not in engine.project.aois:
                        reset_alarm_set(op)
                    elif op.name in ALARM_MODELS and op.name not in engine.project.aois:
                        if problem := operand_problem(op, kind='ST'):
                            raise ModelError(problem)
                        reset(op.args[0] + '.EnableOut')
                    elif op.name in CLEAR_ENABLES and op.name not in engine.project.aois:
                        problem = operand_problem(op)
                        if problem:
                            raise ModelError(problem)
                        reset_enables(op.args[0])
                    else:
                        call(op, ST_NO_POSTSCAN)
        elif routine.kind == 'RLL':
            for rung in routine.rungs:
                for op in operations(rung['nodes']):
                    if op.name == 'ASO' and op.name not in engine.project.aois:
                        reset_alarm_set(op)
                    elif op.name in ('OTE', 'PID', *LADDER_TIMERS, *ALARM_MODELS) and op.name not in engine.project.aois:
                        problem = operand_problem(op)
                        if problem:
                            raise ModelError(problem)
                        if op.name == 'PID':
                            reset(op.args[0] + '.EN')
                        elif op.name in ALARM_MODELS:
                            reset_enables(op.args[0])
                        else:
                            reset(op.args[0], None if op.name == 'OTE' else op.name)
                    else:
                        call(op, LADDER_NO_POSTSCAN)
        elif routine.kind == 'FBD':
            nodes = {node['id']: node for node in routine.diagram.get('nodes', ())}
            for ident in routine.diagram.get('order', ()):
                node = nodes[ident]
                kind = node['kind']
                if kind == 'JSR':
                    call(function_blocks.jump(node), ())
                elif kind == fbd_aois.KIND:
                    addon(fbd_aois.operation(node), fbd=True)
                elif kind == 'Block' and node['type'] == 'FGEN':
                    interpolate(fbd_blocks.block_op(node))
                elif kind == 'Block' and node['type'] in ALARM_MODELS:
                    reset(node['operand'] + '.EnableOut')
                elif kind == 'Block' and node['type'] in FBD_CLEAR_ENABLES:
                    reset_enables(node['operand'])
                elif kind == 'Block' and node['type'] in FBD_NO_POSTSCAN:
                    continue
                elif kind not in ('IRef', 'ORef', 'Function'):
                    name = node.get('type', kind)
                    raise ModelError(f'SFC Automatic Reset postscan for FBD {name} is unsupported')
        else:
            raise ModelError(f'SFC Automatic Reset postscan for a {routine.kind} routine is unsupported')

        return tuple(steps)

    return collect(body, scope)


def execute(engine, steps, scope, *, initializing=False, depth=0):
    if depth > 32:
        raise ModelError('SFC Automatic Reset nesting limit exceeded')
    for step in steps:
        engine.sequential_charts._charge()
        if isinstance(step, PostscanRoutine):
            execute(engine, step.logic, scope, initializing=initializing, depth=depth+1)
        elif isinstance(step, PostscanChart):
            if not initializing:
                callee = engine.project.routines[step.key]
                engine.sequential_charts.postscan_nested_chart(callee, scope, depth+1)
        elif isinstance(step, PostscanAOI):
            if initializing:
                continue
            with engine.addons.postscan_frame(step.operation, scope, fbd=step.fbd) as (definition, frame, address):
                engine.memory.write(address + '.EnableIn', False)
                engine.memory.write('EnableOut', False, frame)
                execute(engine, step.logic, frame, depth=depth+1)
                if definition.modes['Postscan']:
                    engine._execute_routine(definition.routines['postscan'], frame, depth+1, address)
        elif isinstance(step, Op):
            # v35 FGEN executes during an actual postscan, including with
            # stored EnableIn clear. Prescan clears enables without interpolating.
            if initializing:
                st_curves.prescan(engine, step, scope)
            else:
                st_curves.execute(engine, step, scope)
        else:
            target, timer = step
            if timer is None:
                engine.structured.clear_nonretentive(target, scope)
            else:
                engine._reset_ladder_timer(timer, target, scope)
