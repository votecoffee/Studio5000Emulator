"""Simulated position-proportional pulse generation for ST and FBD."""
from .integer_math import CONTROLLERS
from .model import ModelError
from .pulse_timing import advance_cycle, bounded_duration, duration_limits
from .real_math import real
from .st_accumulate import MAX_REAL

INSTRUCTIONS = frozenset(('POSP',))
FIELDS = {
    **dict.fromkeys(('EnableIn', 'EnableOut', 'OpenedFB', 'ClosedFB', 'OpenOut', 'CloseOut'), 'BOOL'),
    **dict.fromkeys(('SP', 'Position', 'PositionEUMax', 'PositionEUMin', 'CycleTime', 'OpenRate',
                     'CloseRate', 'MaxOnTime', 'MinOnTime', 'Deadtime', 'PositionPercent',
                     'SPPercent', 'OpenTime', 'CloseTime'), 'REAL'),
    'Status': 'DINT',
}
OUTPUTS = ('EnableOut', 'OpenOut', 'CloseOut', 'PositionPercent', 'SPPercent', 'OpenTime', 'CloseTime', 'Status')
STATUS_ALIASES = {
    'InstructFault': 0, 'CycleTimeInv': 1, 'OpenRateInv': 2, 'CloseRateInv': 3,
    'MaxOnTimeInv': 4, 'MinOnTimeInv': 5, 'DeadtimeInv': 6, 'PositionPctInv': 7,
    'SPPercentInv': 8, 'PositionSpanInv': 9,
}
STATUS_BITS = {name.lower(): bit for name, bit in STATUS_ALIASES.items()}


def default():
    record = {name: False if kind == 'BOOL' else 0.0 if kind == 'REAL' else 0
              for name, kind in FIELDS.items()}
    record.update(EnableIn=True, PositionEUMax=100.0)
    return record


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('POSP requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 1:
        raise ModelError('POSP requires one POSITION_PROP tag')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    record = engine.memory.at(key, parts)
    if dtype != 'POSITION_PROP' or not isinstance(record, dict) or set(record) != set(FIELDS):
        raise ModelError('POSP requires one writable logical POSITION_PROP record')
    if 'position_prop' in engine.project.udts:
        raise ModelError('Redefined POSITION_PROP structures remain unqualified')
    return key, parts, record


def prescan(engine, op, scope):
    _, _, record = validate(engine, op, scope)
    record.update(EnableIn=False, EnableOut=False)


def _scaled_inputs(record):
    low = real(record['PositionEUMin'])
    span = real(record['PositionEUMax']) - low
    position, setpoint = real(record['Position']), real(record['SP'])
    if span == 0:
        return 0.0, 0.0, 1 << STATUS_ALIASES['PositionSpanInv'], True

    position = 100 * (position - low) / span
    setpoint = 100 * (setpoint - low) / span
    position_fits = abs(position) <= MAX_REAL
    setpoint_fits = abs(setpoint) <= MAX_REAL
    status = (int(not 0 <= position <= 100) << STATUS_ALIASES['PositionPctInv']
              | int(not 0 <= setpoint <= 100) << STATUS_ALIASES['SPPercentInv'])
    return (real(position) if position_fits else 0.0,
            real(setpoint) if setpoint_fits else 0.0, status, position_fits)


def execute(engine, op, scope, *, check_destination=None):
    key, parts, record = validate(engine, op, scope)
    identity = ('ST-POSP', key, tuple(parts))
    state = engine.last_timer.get(identity)
    now = engine.time_ms
    position, setpoint, status, position_fits = _scaled_inputs(record)
    cycle, open_rate, close_rate = (real(record[name]) for name in ('CycleTime', 'OpenRate', 'CloseRate'))
    status |= (int(cycle < 0) << STATUS_ALIASES['CycleTimeInv']
               | int(open_rate < 0) << STATUS_ALIASES['OpenRateInv']
               | int(close_rate < 0) << STATUS_ALIASES['CloseRateInv'])
    cycle = max(cycle, 0.0)
    minimum, maximum, invalid_min, invalid_max = duration_limits(
        real(record['MinOnTime']), real(record['MaxOnTime']), cycle)
    deadtime = real(record['Deadtime'])
    invalid_deadtime = not 0 <= deadtime <= maximum
    status |= (int(invalid_max) << STATUS_ALIASES['MaxOnTimeInv']
               | int(invalid_min) << STATUS_ALIASES['MinOnTimeInv']
               | int(invalid_deadtime) << STATUS_ALIASES['DeadtimeInv'])
    if invalid_deadtime:
        deadtime = 0.0

    opened, closed = record['OpenedFB'], record['ClosedFB']
    if type(opened) is not bool or type(closed) is not bool:
        raise ModelError('POSP limit feedback must be known BOOL values')
    valid_demand = position_fits and not status & (
        (1 << STATUS_ALIASES['PositionSpanInv']) | (1 << STATUS_ALIASES['SPPercentInv']))
    can_open = valid_demand and open_rate > 0 and not opened and position < min(setpoint, 100)
    can_close = valid_demand and close_rate > 0 and not closed and position > max(setpoint, 0)

    phase_ms, expired = advance_cycle('POSP', now, state, cycle)
    open_time = close_time = 0.0
    open_out = close_out = False
    if state and cycle:
        open_time, close_time = state['open_time'], state['close_time']
        if expired:
            prior_open, prior_close = open_time, close_time
            open_time = close_time = 0.0
            if can_open:
                duration = (setpoint - position) / open_rate + (deadtime if prior_open < cycle else 0)
                open_time = real(bounded_duration(duration, minimum, maximum))
            elif can_close:
                duration = (position - setpoint) / close_rate + (deadtime if prior_close < cycle else 0)
                close_time = real(bounded_duration(duration, minimum, maximum))
        # A pulse stopped by feedback stays off until the next cycle.
        open_out = can_open and (expired or state['open_out']) and phase_ms < open_time * 1000
        close_out = can_close and (expired or state['close_out']) and phase_ms < close_time * 1000

    if status:
        status |= 1 << STATUS_ALIASES['InstructFault']
    if check_destination is not None:
        check_destination(key, parts + ['Status'])
    record.update(EnableIn=True, EnableOut=position_fits, Status=status,
                  PositionPercent=position, SPPercent=setpoint, OpenTime=open_time,
                  CloseTime=close_time, OpenOut=open_out, CloseOut=close_out)
    engine.set_instruction_state(identity, dict(at=now, phase_ms=phase_ms, open_time=open_time,
                                               close_time=close_time, open_out=open_out, close_out=close_out))


def description():
    return dict(profile='v35-5580-posp-software', instructions=['POSP'], languages=['ST', 'FBD'],
                record=dict(FIELDS), native_runtime_parity=False,
                status_aliases={name:f'Status.{bit}' for name, bit in STATUS_ALIASES.items()},
                timing='Sample a new pulse width at the cycle boundary; sampled feedback may end an active pulse early',
                outputs='Mutually exclusive open and close pulses with position and setpoint scaling')
