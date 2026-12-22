"""Simulated split-range time proportioning for ST and FBD."""
from .integer_math import CONTROLLERS
from .model import ModelError
from .real_math import real
from .pulse_timing import advance_cycle, bounded_duration, duration_limits

INSTRUCTIONS = frozenset(('SRTP',))
OUTPUTS = ('EnableOut', 'HeatOut', 'CoolOut', 'HeatTimePercent', 'CoolTimePercent', 'Status')
FIELDS = {
    **dict.fromkeys(('EnableIn', 'EnableOut', 'HeatOut', 'CoolOut'), 'BOOL'),
    **dict.fromkeys(('In', 'CycleTime', 'MaxHeatIn', 'MinHeatIn', 'MaxCoolIn', 'MinCoolIn',
                     'MaxHeatTime', 'MinHeatTime', 'MaxCoolTime', 'MinCoolTime',
                     'HeatTimePercent', 'CoolTimePercent'), 'REAL'),
    'Status': 'DINT',
}
STATUS_ALIASES = {
    'InstructFault': 0, 'CycleTimeInv': 1,
    'MaxHeatTimeInv': 2, 'MinHeatTimeInv': 3,
    'MaxCoolTimeInv': 4, 'MinCoolTimeInv': 5,
    'HeatSpanInv': 6, 'CoolSpanInv': 7,
}
STATUS_BITS = {name.lower(): bit for name, bit in STATUS_ALIASES.items()}


def default():
    record = {name: False if kind == 'BOOL' else 0.0 if kind == 'REAL' else 0
              for name, kind in FIELDS.items()}
    record.update(EnableIn=True, MaxHeatIn=100.0, MinHeatIn=50.0, MinCoolIn=50.0)
    return record


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('SRTP requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 1:
        raise ModelError('SRTP requires one SPLIT_RANGE tag')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    record = engine.memory.at(key, parts)
    if dtype != 'SPLIT_RANGE' or not isinstance(record, dict) or set(record) != set(FIELDS):
        raise ModelError('SRTP requires one writable logical SPLIT_RANGE record')
    if 'split_range' in engine.project.udts:
        raise ModelError('Redefined SPLIT_RANGE structures remain unqualified')
    return key, parts, record


def prescan(engine, op, scope):
    _, _, record = validate(engine, op, scope)
    record.update(EnableIn=False, EnableOut=False)


def _pulse(read, channel, demand, cycle):
    minimum, maximum, invalid_min, invalid_max = duration_limits(
        read(f'Min{channel}Time'), read(f'Max{channel}Time'), cycle)
    status = (int(invalid_min) << STATUS_ALIASES[f'Min{channel}TimeInv']
              | int(invalid_max) << STATUS_ALIASES[f'Max{channel}TimeInv'])
    start, end = read(f'Min{channel}In'), read(f'Max{channel}In')
    if end == start:
        return 0.0, status | (1 << STATUS_ALIASES[f'{channel}SpanInv'])
    duration = (demand - start) / (end - start) * cycle
    return bounded_duration(duration, minimum, maximum), status


def execute(engine, op, scope, *, check_destination=None):
    key, parts, record = validate(engine, op, scope)
    identity = ('ST-SRTP', key, tuple(parts))
    state = engine.last_timer.get(identity)
    now = engine.time_ms

    def read(name):
        value = record[name]
        if type(value) not in (int, float):
            raise ModelError(f'SRTP {name} is unknown or has the wrong value type')
        return real(value)

    configured_cycle = read('CycleTime')
    cycle = max(configured_cycle, 0.0)
    demand = read('In')
    heat, heat_status = _pulse(read, 'Heat', demand, cycle)
    cool, cool_status = _pulse(read, 'Cool', demand, cycle)
    status = heat_status | cool_status
    if configured_cycle < 0:
        status |= 1 << STATUS_ALIASES['CycleTimeInv']
    if status:
        status |= 1 << STATUS_ALIASES['InstructFault']

    phase_ms, _ = advance_cycle('SRTP', now, state, cycle)
    if state is None or not cycle:
        heat, cool = 0.0, 0.0
    if check_destination is not None:
        check_destination(key, parts + ['Status'])
    record.update(EnableIn=True, EnableOut=True, Status=status,
                  HeatOut=0 < heat and phase_ms <= heat * 1000,
                  CoolOut=0 < cool and phase_ms <= cool * 1000,
                  HeatTimePercent=real(100 * heat / cycle) if cycle else 0.0,
                  CoolTimePercent=real(100 * cool / cycle) if cycle else 0.0)
    engine.set_instruction_state(identity, dict(at=now, phase_ms=phase_ms))


def description():
    return dict(profile='v35-5580-srtp-software', instructions=['SRTP'], languages=['ST', 'FBD'],
                record=dict(FIELDS), native_runtime_parity=False,
                status_aliases={name:f'Status.{bit}' for name, bit in STATUS_ALIASES.items()},
                timing='Elapsed simulated time since the last reached call advances a free-running cycle',
                outputs='Independent heat and cool duty, duration limits and BOOL pulses')
