# Process alarm

ALM provides four independent level alarms and two rate-of-change alarms
for a REAL input. Structured Text and FBD run on one ALARM backing record
per instruction instance. Level and rate calculations are shared with
ladder ALMA. This software profile targets v35 ControlLogix 5580.
[Rockwell ALM reference](https://www.rockwellautomation.com/en-ie/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/process-control-instructions/alm.html)

Level alarms turn on at their configured threshold and clear past it by
more than Deadband in the opposite direction. Rate alarms use the change
from the preceding sample divided by ROCPeriod, in units per second. The
first reached scan or a changed period establishes a baseline. A zero
period disables rate sampling. This implementation uses positive ROC
limit magnitudes following the direction comparisons in the v35
state diagram. A zero magnitude disables that direction.

An invalid period, negative deadband or negative rate limit substitutes
zero and sets its status bit. If the computed rate exceeds finite REAL
range, the emulator clears EnableOut and both rate alarms and retains the
last representable ROC until a valid sample is available. A false wired
FBD EnableIn holds published alarms and rate and clears EnableOut. Its
next enabled call evaluates elapsed time from the last reached sample.
On a failed advance, the backing record and the sampled history roll back.

## Process alarm lab

Open **Examples → Process alarm lab**. Advance once at ProcessValue 50 to
establish the rate baseline, then set ProcessValue to 90 and advance
1000 ms. Both implementations report high and high-high alarms and a
positive rate of 40. Lower ProcessValue to 85 to see high-high retained
at the deadband edge, then lower it to 84 to clear high-high.

Exact native sampling and overflow behavior, packed layouts and native
alarm integration remain unverified.
