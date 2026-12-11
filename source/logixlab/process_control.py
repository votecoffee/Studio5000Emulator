"""Common mode selection and limits for analog process controllers."""
from .st_select import program_control

def clamp(value, low, high):
    return min(high, max(low, value))


def select_mode(read, previous):
    program = program_control(previous['program'] if previous else False, read('ProgProgReq'),
                              read('ProgOperReq'), read('OperProgReq') and not read('OperOperReq'),
                              read('OperOperReq'))
    if read('ProgHandReq'):
        return program, 'Hand'
    if read('ProgOverrideReq'):
        return program, 'Override'
    prefix = 'Prog' if program else 'Oper'
    for name in ('Manual', 'Auto', 'CasRat'):
        if (name != 'CasRat' or read('AllowCasRat')) and read(prefix + name + 'Req'):
            return program, name
    old = previous['mode'] if previous else 'Manual'
    if old in ('Hand', 'Override') or (old == 'CasRat' and not read('AllowCasRat')):
        old = 'Manual'
    return program, old
