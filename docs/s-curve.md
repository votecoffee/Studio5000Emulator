# S-curve

SCRV uses an S_CURVE record in Structured Text and Function Block Diagram.
It shares the simulator's clock and linear ramp calculation with RLIM.
With smoothing active, the model bounds the next rate by the remaining
braking distance and the configured jerk, then integrates the mean rate
for the scan. Near the target, it clamps the final output step to the
setpoint and settles the rate. The final step and mid-ramp changes are
software approximations. [Rockwell SCRV reference](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/drives-instructions/s-curve--scrv-.html)

Algebraic mode selects AccelRate for increasing output and DecelRate for
decreasing output. Absolute mode distinguishes increasing and decreasing
magnitude and handles reversals by passing through zero. The model uses a
linear ramp for zero jerk or when jerk times the scan interval reaches the
selected rate limit. A zero rate limit holds output.

Initialize holds InitialValue with zero rate. HoldMode is sampled when
HoldEnable becomes true. An immediate hold sets the rate to zero. A smooth
hold reduces the rate to zero under the configured jerk while the output
continues to move. Disabled FBD calls hold output, rate and history.

Open **S-curve lab** in Examples. Its default 0.25 second interval, jerk 2
and rate limit 2 produce the first three outputs 0.0625, 0.25 and 0.5625
in both languages. Change HoldRamp and ImmediateHold to compare the
two hold modes.

Negative rate settings are treated as zero with status diagnostics. The
model supports Periodic or elapsed timing and explicit oversampling.
Real-time sampling, native rounding, limit and hold transitions, exact
discrete coefficients, packed layout, and fault parity remain open.
