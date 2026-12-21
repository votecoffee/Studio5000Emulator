# Ladder MCR zones

The emulator supports Master Control Reset in v35 ControlLogix 5580 ladder.
A common layout puts MCR() at the end of a conditional opening rung, then
uses a standalone MCR() to end the zone.

```text
XIC(ZoneEnable)MCR();
XIC(ZoneInput)OTE(ZoneOutput);
TON(ZoneTimer,?,?);
OTL(ZoneLatch);
MCR();
ADD(AfterZone,1,AfterZone);
```

Every routine starts with normal scanning. An MCR with false input toggles the
override for subsequent rungs. An MCR with true input leaves it unchanged.
During the override, instructions still scan with false input, including in
parallel paths. A standalone MCR always restores normal execution.

An MCR preceded by conditions also works inside the zone. If scanning is
already forced false, that MCR ends the override without reading its gate.
During normal scanning, a false gate starts an override and a true gate leaves
normal scanning in place. If the override runs through the last rung, it
clears when the routine returns.

## Effects and scope

Existing false-execution rules apply: OTE clears its bit; TON resets; RTO and
counter accumulators retain their values while their enable/edge state follows
false execution. OTL/OTU, arithmetic writes, RES, JSR and EVENT do not perform
their true-path action. FIFO/shift controls receive their normal false scan.
Required instruction-state reads and existing validation rules remain in force.

The gate is sampled when its MCR executes with normal scanning. Editing it
later in the body has no effect until that MCR is reached again.
The zone does not reassert Program first scan when re-enabled.

Zone state is local to each routine invocation. Supported RLL AOI routines use
their own plans. An AOI invoked in a disabled zone receives false power and can
execute its configured EnableInFalse routine normally; its own zones start
independently, and the caller's disabled state resumes afterward. Prescan has
no MCR action and still initializes body instructions lexically.

Trace rows in planned routines include `mcr_forced_false`. Coverage reports
describe the profile and count planned zones. These are software diagnostics;
native override registers, CPU timing and full scan/fault parity are unverified.

## Accepted layout and control flow

MCR has no operands and must be the last unbranched instruction of its rung.
An MCR rung may contain XIC/XIO, AFI, supported comparisons, LIM, MEQ or CMP
before the MCR, including branches of those condition instructions. Outputs
and other side effects on the MCR rung remain unqualified. A conditional MCR
changes the same override as the previous MCR. There is no nested zone state.

### Jumps and labels

JMP can move within a zone, skip a complete zone, or leave an enabled zone.
Skipped rungs retain their outputs. A disabled zone gives JMP false input
and continues scanning its body.

A leading LBL can mark the opening rung or an MCR ending. A jump to the
opening rung evaluates its gate normally. The emulator blocks entry from
outside after the opening rung, including a jump straight to the ending.
For this check, a conditional MCR keeps later rungs in the same region until
a standalone MCR or routine end.

### Return, temporary end and loop break

RET, TND and BRK can appear in the body of an MCR zone. When the zone forces
false input, they scan without transferring control or reading RET values.
On true input, RET returns to the caller with its declared values and TND ends
the current routine. BRK exits the nearest active ladder FOR in the current
task, skipping that iteration's index increment. Normal call rules still
apply, including the first-instruction requirement for SBR and required
return values for JSR.
Malformed forms block before scanning, including in unreachable code.

The existing instruction budget applies even to disabled instructions. Faults
roll back output/control changes, time and scheduling; a retry gets fresh local
zone state. Supported routine replacement rebuilds the zone plan from new logic.
ST/FBD forms, other controller profiles and Safety execution remain unfinished.
This profile does not model physical I/O power control.

## Try Control Lab

Choose **Control lab** and step. ZoneEnable and ZoneInput start true. ZoneOutput
turns on, ZoneLatch latches, ZoneScans counts enabled scans and ZoneTimer runs.
AfterZone counts every successful scan outside the zone.

Set ZoneEnable=false and step. ZoneOutput clears and ZoneTimer resets, while
ZoneLatch and ZoneScans retain their values. AfterZone keeps increasing. On
re-enabling, the counter can detect a new rising input; it does not gain a new
Program first scan. ZoneInput independently controls output/timer/counter rungs
when the zone is enabled.

ZoneDivisor defaults to 1. Zero is harmless to the body division while the zone
is disabled, but faults when enabled. Correct it before retrying. The existing
shift and FIFO examples run before this zone; a later zone fault rolls their
changes back too. See [ControlLab.L5X](../source/samples/ControlLab.L5X),
[zone validation](../source/logixlab/mcr.py) and
[execution](../source/logixlab/runtime.py).

The installed v35 MCR help and Rockwell's
[MCR reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/program-control-instructions/master-control-reset--mcr-.html)
describe false execution, endings and routine/AOI scope. Software checks do not
establish native Studio/controller acceptance of this bounded implementation.
