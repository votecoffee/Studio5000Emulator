"""First-order process prediction and inversion for simulated process control."""
from bisect import bisect_right

from .st_filter import first_order_output

DELAY_SAMPLES = 200

def lag(value, previous_input, previous_output, dt, constant):
    if not constant:
        return value
    if not dt:
        return previous_output
    ratio = dt / (2 * constant)
    return first_order_output(previous_output, ratio * (value + previous_input), ratio)


def retain_model(previous, model, clock, cv, gain, tc, deadtime, dt):
    """Track actual selected CV through a lag and a timestamped transport delay."""
    if previous is None or previous['model'] != model:
        output = gain * cv
        return dict(model=model, sent=cv, plant=output, marks=((clock, output),))
    output = lag(gain * cv, gain * previous['sent'], previous['plant'], dt, tc)
    target = clock - deadtime
    marks = previous['marks']
    # Keep one point before the delay boundary plus the bounded active window.
    edge = max(0, bisect_right(marks, (target, float('inf'))) - 1)
    marks = marks[edge:]
    if marks[-1][0] == clock:
        marks = marks[:-1]
    marks = (*marks, (clock, output))[-(DELAY_SAMPLES + 2):]
    return dict(model=model, sent=cv, plant=output, marks=marks)



def delayed_prediction(history, clock, deadtime):
    marks = history['marks']
    edge = max(0, bisect_right(marks, (clock - deadtime, float('inf'))) - 1)
    return marks[edge][1]


def inverse_response(demand, previous_demand, previous_output, dt, gain, time_constant, response):
    filtered = lag(demand, previous_demand, previous_output, dt, response)
    # The filter equation supplies the derivative for the inverse of the lag.
    return (filtered + time_constant * (demand - filtered) / response) / gain, filtered
