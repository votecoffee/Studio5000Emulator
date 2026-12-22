"""ST and FBD analog process alarm indicators for the v35 software model."""
from .analog_conditions import level_condition, roc_conditions, sample_roc
from .integer_math import CONTROLLERS
from .model import ModelError
from .real_math import real
from .st_accumulate import MAX_REAL

INSTRUCTIONS = frozenset(('ALM',))
LEVELS = ('HH', 'H', 'L', 'LL')
ROC_OUTPUTS = ('ROCPosAlarm', 'ROCNegAlarm')
OUTPUTS = ('EnableOut', *(level + 'Alarm' for level in LEVELS), *ROC_OUTPUTS, 'ROC', 'Status')
FIELDS = {
    **dict.fromkeys(('EnableIn', *OUTPUTS), 'BOOL'),
    **dict.fromkeys(('In', *(level + 'Limit' for level in LEVELS), 'Deadband',
                     'ROCPosLimit', 'ROCNegLimit', 'ROCPeriod', 'ROC'), 'REAL'),
    'Status': 'DINT',
}
STATUS_ALIASES = {'InstructFault': 0, 'DeadbandInv': 1, 'ROCPosLimitInv': 2,
                  'ROCNegLimitInv': 3, 'ROCPeriodInv': 4}
STATUS_BITS = {name.lower(): bit for name, bit in STATUS_ALIASES.items()}


def default():
    value = {name: name == 'EnableIn' if kind == 'BOOL' else 0.0 if kind == 'REAL' else 0
             for name, kind in FIELDS.items()}
    value.update(HHLimit=MAX_REAL, HLimit=MAX_REAL, LLimit=-MAX_REAL, LLLimit=-MAX_REAL)
    return value


def validate(engine, op, scope):
    if engine.project.version != '35' or engine.project.processor.upper() not in CONTROLLERS:
        raise ModelError('ALM requires the v35 ControlLogix 5580 software profile')
    if len(op.args) != 1:
        raise ModelError('ALM requires one ALARM tag')
    key, parts, dtype = engine.memory.check_writable(op.args[0], scope)
    record = engine.memory.at(key, parts)
    if dtype != 'ALARM' or not isinstance(record, dict) or set(record) != set(FIELDS):
        raise ModelError('ALM requires one writable logical ALARM record')
    if 'alarm' in engine.project.udts:
        raise ModelError('Redefined ALARM structures remain unqualified')
    return key, parts, record


def prescan(engine, op, scope):
    _, _, record = validate(engine, op, scope)
    record.update(EnableIn=False, EnableOut=False)


def execute(engine, op, scope, *, check_destination=None):
    key, parts, record = validate(engine, op, scope)
    identity = ('ST-ALM', key, tuple(parts))
    value = real(record['In'])
    band, positive, negative, period = (real(record[name]) for name in
                                         ('Deadband', 'ROCPosLimit', 'ROCNegLimit', 'ROCPeriod'))
    status = 0
    for name, invalid in (('DeadbandInv', band < 0), ('ROCPosLimitInv', positive < 0),
                          ('ROCNegLimitInv', negative < 0), ('ROCPeriodInv', not 0 <= period <= 32767)):
        if invalid:
            status |= 1 << STATUS_ALIASES[name]
    band = max(band, 0.0)
    outputs = {}
    for level in LEVELS:
        alarm = level + 'Alarm'
        prior = record[alarm]
        if type(prior) is not bool:
            raise ModelError('ALM ' + alarm + ' must be known BOOL')
        outputs[alarm] = level_condition(value, real(record[level + 'Limit']), band if prior else 0.0,
                                         high=level.startswith('H'))

    previous = engine.last_timer.get(identity)
    roc = sample_roc(previous, period if 0 < period <= 32767 else 0.0, value, engine.time_ms)
    rate = roc.rate if roc else 0.0
    overflow = rate is None
    rise, fall = roc_conditions(0.0 if overflow else rate, positive, negative)
    if check_destination is not None:
        check_destination(key, parts + ['Status'])
    record.update(outputs, EnableIn=True, EnableOut=not overflow, ROCPosAlarm=rise, ROCNegAlarm=fall,
                  Status=(status | 1) if status else 0)
    # Preserve the last representable ROC while an overflow is indicated by EnableOut.
    if not overflow:
        record['ROC'] = rate
    if roc is None:
        engine.discard_instruction_state(identity)
    else:
        engine.set_instruction_state(identity, roc)


def description():
    return dict(profile='v35-5580-alm-software', instructions=['ALM'], languages=['ST', 'FBD'],
                record=dict(FIELDS), native_runtime_parity=False,
                status_aliases={name:f'Status.{bit}' for name, bit in STATUS_ALIASES.items()},
                alarms='Four independent level alarms with deadband and two signed rate-of-change alarms',
                timing='Elapsed simulation time gates rate sampling, using the configured ROCPeriod as denominator')
