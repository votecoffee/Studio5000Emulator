"""Common mode selection and limits for analog process controllers."""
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
