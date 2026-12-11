"""Common mode selection and limits for analog process controllers."""
from dataclasses import dataclass

from .st_select import program_control

def clamp(value, low, high):
    return min(high, max(low, value))


def select_owner(read, previous):
    return program_control(previous['program'] if previous else False, read('ProgProgReq'),
                           read('ProgOperReq'), read('OperProgReq') and not read('OperOperReq'),
                           read('OperOperReq'))


def select_mode(read, previous):
    program = select_owner(read, previous)
    return program, requested_mode(read, program, previous['mode'] if previous else 'Manual')


def requested_mode(read, program, old, *, cascade=True):
    if read('ProgHandReq'):
        return 'Hand'
    if read('ProgOverrideReq'):
        return 'Override'
    prefix = 'Prog' if program else 'Oper'
    for name in ('Manual', 'Auto', 'CasRat') if cascade else ('Manual', 'Auto'):
        if (name != 'CasRat' or read('AllowCasRat')) and read(prefix + name + 'Req'):
            return name
    if old in ('Hand', 'Override') or (old == 'CasRat' and not read('AllowCasRat')):
        old = 'Manual'
    return old


@dataclass
class Channel:
    name: str
    mode: str
    control: float
    target: float
    low: float
    high: float
    eu_min: float
    eu_span: float
    up: float
    down: float
    fault: bool
    initializing: bool
    previous_cv: float

    def constrain(self, requested, dt):
        if self.initializing:
            return clamp(requested, 0.0, 100.0), False, False
        up = self.up > 0 and dt > 0 and requested - self.previous_cv > self.up * dt
        down = self.down > 0 and dt > 0 and self.previous_cv - requested > self.down * dt
        if up:
            requested = self.previous_cv + self.up * dt
        if down:
            requested = self.previous_cv - self.down * dt
        return clamp(requested, self.low, self.high), up, down


def prepare_channel(name, read, flag, bound, previous, program, bad_loop, *, model_unavailable=None):
    previous_cv = previous['cv'] if previous else 0.0
    mode = requested_mode(lambda field: read(field[:4] + name + field[4:]), program,
                          previous['mode'] if previous else 'Manual', cascade=False)
    fault = flag(name + 'Faulted', read(name + 'Fault'))
    flag(name + 'HandFBFaulted', read(name + 'HandFBFault'))
    eu_min, eu_max = read(name + 'EUMin'), read(name + 'EUMax')
    eu_invalid = flag(name + 'EUSpanInv', eu_min == eu_max)
    if mode == 'Auto':
        bad_model = model_unavailable() if model_unavailable else False
        if bad_loop or fault or eu_invalid or bad_model:
            mode = 'Manual'
    initializing = not (fault or eu_invalid) and (
        previous is None or previous['fault'] or read(name + 'InitReq'))
    if initializing and mode == 'Auto' and read('ManualAfterInit'):
        mode = 'Manual'

    limit = mode == 'Auto' or (mode == 'Manual' and read('CVManLimiting'))
    cv_low, cv_high = read(name + 'LLimit'), read(name + 'HLimit')
    flag(name + 'LimitsInv', not 0 <= cv_low < cv_high <= 100)
    low = clamp(cv_low, 0.0, 100.0) if limit else 0.0
    high = clamp(cv_high, low, 100.0) if limit else 100.0
    up, down = read(name + 'ROCPosLimit'), read(name + 'ROCNegLimit')
    flag(name + 'ROCLimitInv', min(up, down) < 0)
    target = bound(name + 'Target', 0.0, 100.0)
    if initializing:
        control = (read(name + 'InitValue') - eu_min) * 100 / (eu_max - eu_min)
    elif mode == 'Auto':
        control = previous_cv
    else:
        field = {'Hand': 'HandFB', 'Override': 'OverrideValue'}.get(mode, 'Prog' if program else 'Oper')
        control = read(name + field)
        flag(name + field + 'Inv', not low <= control <= high)
    if not (initializing or fault or eu_invalid):
        if read(name + 'WindupHIn'):
            high = clamp(previous_cv, low, high)
        if read(name + 'WindupLIn'):
            low = clamp(previous_cv, low, high)
    return Channel(name, mode, control, target, low, high, eu_min, eu_max - eu_min,
                   up if limit else 0.0, down if limit else 0.0, fault, initializing, previous_cv)
