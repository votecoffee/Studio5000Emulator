# Position proportional

POSP drives simulated open and close pulses from the difference between a
setpoint and measured position. A Structured Text call and a Function Block
Diagram block use the same solver and a writable POSITION_PROP backing tag.
The software profile targets v35 ControlLogix 5580. [Rockwell POSP reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/process-control-instructions/posp.html)

POSP scales the measured position and setpoint to engineering-span
percentages. When a cycle expires, the solver divides the absolute
position error by the selected open or close rate in percent per second.
It adds configured deadtime following a stopped, reversed or non-full
same-direction pulse. The maximum duration caps the result and the
minimum duration suppresses short pulses. Only one direction can be
active. Reaching the setpoint or the direction's travel limit stops the
pulse immediately on the scan that observes it. A pulse stopped early
stays off until the next cycle.

The simulator initializes the first call with both outputs off and starts
measuring elapsed time there. A step spanning several cycles computes one
new pulse using current inputs and preserves the phase remainder. A zero
cycle clears the timer and durations. Invalid configuration or scaling
sets the corresponding Status bits. A false wired EnableIn holds the
FBD outputs and clears EnableOut. A failed advance rolls back both
the pulse history and the tag outputs.

## Position proportional lab

Open **Examples → Position proportional lab**. Advance once, then advance
1000 ms. With the default setpoint of 60, measured position of 20 and
open rate of 80 percent per second, both routines generate a 0.5-second
open pulse. Set OpenLimit during the pulse to stop it early. Lower
Setpoint below ActualPosition and advance to the next cycle to observe
a close pulse.

Native cycle-edge ordering, unusual scaling and overflow behavior,
prescan/postscan parity and packed record layout remain unverified.
