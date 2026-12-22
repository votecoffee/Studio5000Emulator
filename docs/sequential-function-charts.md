# Sequential Function Charts

**PLC language lab** runs all four Logix languages in one scheduled Program.
Ladder calls an FBD routine that passes `StartRequest` to `StartPermissive`, then
runs an SFC and calls a separate Structured Text routine to report completion.
The chart itself also executes an ST action.

1. Open **Examples → PLC language lab** and select **Cycle** in the project explorer.
2. Set `StartRequest` in Tag Watch and step once. **Working** becomes active.
3. Step at the default 10 ms interval. The non-stored action sets `Running`
   and increments `WorkScans`. The **Working** step reaches its 30 ms preset
   and transitions to **Complete**. The ladder clears `Running` and the ST
   report sets `Finished`.
4. Reset the lab and set both `StartRequest` and `BypassWork`. Step once to
   reach **Complete** directly. The leftmost transition takes precedence
   when both conditions are true.

## Parallel SFC lab

Open **Examples → Parallel SFC lab** and set `StartRequest`. The chart activates
**LeftDelay** and **RightReady** together. Step at 10 ms to see the left path
advance to **LeftReady** while `RightPasses` keeps increasing. Set `Release` to
let the paths rejoin and reach **Complete**. Setting `Release` early still lets
both final steps run before they leave.

### Repeat a simultaneous group

In **Parallel SFC lab**, set `RepeatRequest` before leaving **AfterJoin**.
The repeat transition jumps straight back to the split and starts both lanes
again, even if `StartRequest` is now false. Clear `RepeatRequest` to finish
at **Complete** after the next pass.

Multiple transitions can enter the same simultaneous split. A top-level
shared convergence can also jump directly to a split. Each entry starts
fresh lane timers and applies the current path forces. Entries to a nested
split must stay within the same parent lane. A nested convergence can enter
the next split directly when both groups belong to that lane.
[Rockwell SFC programming manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=20)

### Saved simultaneous path forces

Reload **Parallel SFC lab** and check **Enable simulation SFC forces**.
Set `StartRequest` and `Release`, then step. **LeftDelay** shows
**Held by force** while **RightReady** runs. Clear the checkbox to start
the held lane on the next chart scan. Both lanes still have to reach their
final steps before the shared transition can fire.

The emulator accepts `Force="false"` on a saved L5X simultaneous
divergence leg. A held lane keeps its place at the split with its step
timer and actions inactive. Disabling forces starts it at its first step
without rechecking the split condition. Enabling forces applies to future
split entries. A chart reset discards held positions. Native v35
acceptance remains open.
[Rockwell L5X leg Force attribute](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=273) ·
[Rockwell simultaneous path force behavior](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=79)

## SFC join choice lab

Open **Examples → SFC join choice lab**. Set `StartRequest`, then step
until **LeftReady** and **RightReady** are active. With `Release` false,
both lanes keep scanning. Set `Release` and `RepeatRequest` to start
another pass. Clear `RepeatRequest` to reach **Complete** on the next join.

A simultaneous convergence can feed a selection directly.
After each final step has run, the chart checks the outgoing transitions
in their configured priority order. The first true transition advances
the group. The Logic Monitor lists the choices and exposes each ready
transition to Step Through.
[Rockwell IEC 61131-3 SFC feature list](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm018_-en-p.pdf#page=33)

### Step Through

In **Parallel SFC lab**, select the chart in the Logic Monitor and step
once with `StartRequest` false. Choose the `StartRequest` transition,
click **Queue Step Through**, and step again to start the split.
With saved forces enabled, select **Held path · LeftDelay** and queue it
to release that lane while keeping the saved force enabled.

The simulator accepts one request per chart. It applies on the next
invocation. A transition uses the override when reached in normal priority
order, and a convergence still requires all its final steps to have run.
If another branch wins, the request expires. A paused chart rejects new
requests, and a reset clears pending ones. A failed scan rolls back the
override along with the chart state. The browser can queue the request for
a manual step or while the simulator is running.
[Rockwell Step Through command](https://www.rockwellautomation.com/en-cz/docs/studio-5000-logix-designer/39-00/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/step-through-command.html) ·
[Rockwell SFC programming manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=78)

### Edit forces in the simulator

Select an SFC in the Logic Monitor. Pick a **Force target**, choose **TRUE**,
**FALSE**, or **Remove force**, then select **Apply force change**.
Simultaneous paths accept FALSE or removal. The enable checkbox controls
whether installed overrides take effect. Removing a force from a held path
allows it to start on the next chart invocation.

Force edits apply to the current simulator engine. The imported L5X stays
intact. Reloading the project, using the app's Reset command, or changing
the execution scope restores the imported force list and disables forcing.
Running a chart's `SFR` instruction clears chart positions and keeps the
simulation force list.
[Rockwell Remove Force command](https://www.rockwellautomation.com/en-pl/docs/studio-5000-logix-designer/38-01/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/remove-force-command.html) ·
[Rockwell Force FALSE command](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/37-01/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/force-false-command.html)

## Chart comments

The Logic Monitor displays saved L5X text boxes beside their attached steps,
transitions, actions, or SBR/RET boundary. Notes attached to branch elements
appear below the chart alongside free-standing comments. Free-standing notes
follow their saved top-to-bottom and left-to-right order. The **Comments**
control shows or hides these notes. Notes do not change chart execution.

[Rockwell L5X text box and attachment attributes](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=274)

## Nested SFC lab

Open **Examples → Nested SFC lab**. Set `StartRequest` and step once to
activate **LeftBefore** and **RightReady**. Set `SplitRequest` and step again.
The left lane splits into **InnerLeft** and **InnerRight** while
`RightScans` keeps counting on the right lane. Set `CloseInner` and
`CloseOuter`, then step four times to see the inner pair rejoin at
**LeftReady** before the outer group reaches **Complete**.

## SFC chained groups lab

Open **Examples → SFC chained groups lab**. Set `StartRequest` and
`SplitRequest`, then step twice to reach **InnerLeft** and **InnerRight**.
Set `CloseInner` and step twice. The inner convergence starts **VerifyLeft**
and **VerifyRight** directly, while **RightReady** keeps incrementing
`RightScans`. Set `CloseVerify` and `CloseOuter` to let both groups finish.

Reload the lab and set `SkipVerify` before closing the inner group. The
first viable exit advances to **LeftReady** while **RightReady** keeps
scanning. `CloseOuter` can now finish the chart without `CloseVerify`.

The emulator checks that each group has its own convergence and that the
chain and all its selections stay in one parent lane. Each new group uses
normal path forces and waits for its own final steps before it can converge.
Direct split-to-split chains must be acyclic and reach a step or terminal
split. Native v35 import of this exact topology remains unverified.

## Parallel choice SFC lab

Open **Examples → Parallel choice SFC lab**. Set `StartRequest` and
step to start both lanes. Set both `RequestRetry` and `AcceptResult`
and step. The left lane enters **RetryWork** because retry has priority.
Set `RetryComplete` and step to return to **ChooseResult**. Clear
`RequestRetry` so the left lane can accept the result on its next scan.
`RightScans` increases while the right lane waits at **RightReady**.
Set `Release` once both lanes are ready to let them rejoin.

Reload the lab, set `StartRequest`, `AbortRequest`, `AcceptResult`, and
`Release`, then step twice. The left lane stops at **Aborted** while
`RightScans` continues to increase. Clear `StartRequest` and use
`ResetRequest` for one scan to clear both lane positions. Clear
`AbortRequest` before starting again to let both paths reach the join.

## SFC priority lab

Open **Examples → SFC priority lab** and step once with all three inputs
true. The chart stops at **RightSelected**, which is first in its saved
priority list. Reload the lab, turn off `AllowRight`, and step to see
**LeftSelected** win. The Logic Monitor lists conditions in evaluation order.

All three transitions write their results to `TransitionResult`. Each
evaluated transition publishes its own BOOL result. The tag keeps the last
result written during the scan, and a transition skipped by priority leaves
it alone. The Logic Monitor trace still records each evaluation separately.
[Rockwell example with a reused transition tag](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=279)

### Saved transition forces

Reload **SFC priority lab**, turn off `AllowLeft` and `AllowCenter`, then
check **Enable simulation SFC forces** and step once. The saved FALSE force
holds the right transition. The left condition is false. The saved TRUE
force then selects **CenterSelected**.

For a saved L5X `Transition` with `Force="true"` or `Force="false"`, the
emulator uses that value in place of the reached transition's condition
or JSR result. It writes the effective result to the backing tag and
marks the trace entry as forced. Transition priority and simultaneous
convergence readiness still apply. The toggle starts unchecked on import,
Reset, or a change of execution scope. It affects the current simulation
only. See [saved simultaneous path forces](#saved-simultaneous-path-forces)
for the same toggle on a branch.
[Rockwell L5X transition Force attribute](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=269) ·
[Rockwell Force TRUE command](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/37-02/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/force-true-command.html)

## Stored SFC action lab

Open **Examples → Stored SFC action lab** and step once to start the stored
actions. Set `StartRequest` and step again. The chart enters **Processing**,
and `HoldStatus.Q` stays on while the ST action keeps incrementing
`StoredScans`. Set `ResetRequest` and step twice to reach **ResetSignal** and
run its resets. Both stored actions go inactive and `StoredScans` holds at 3.
Set `FinishRequest` after the resets have run to finish the chart.

The Logic Monitor displays each action's configured `IndicatorTag`
using the current tag snapshot. In this lab, `HoldStatus` shows the
program-local string `HoldMessage`, and `CountStored` shows the controller
tag `StoredScans`. A fixed alias keeps its exported label and displays the
value of its resolved tag. Use **Values** to show or hide the indicators. An
unavailable value appears as `?`. Imported `InitialStep` and `IsBoolean`
flags accept `Yes` and `No` as well as `true` and `false`.
[Rockwell action indicator tags](https://www.rockwellautomation.com/en-ro/docs/studio-5000-logix-designer/37-02/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/define-the-steps-of-an-sfc-process/add-actions-for-each-step/action-properties---general.html)

## Pulse SFC action lab

Open **Examples → Pulse SFC action lab**. The first step increments
`Entries` and `Edges` once and pulses `EntryPulse.Q`. A second step
with `Advance` still false clears the pulse. Set `Advance` and step
again. `Exits` becomes 1, `Edges` becomes 2, and `ExitPulse.Q` is on
for that invocation.
The monitor shows `CountEdges.Count` reaching 2, once for each pulse.

## Timed SFC action lab

Open **Examples → Timed SFC action lab** and step at 10 ms. The
**TimingWindow** step runs `LimitedAction` at 0 and 10 ms. At 20 ms,
the ST action stops incrementing `LimitedScans`, and the Boolean
`DelayedAction.Q` turns on. Set `Advance` to leave the step and clear
the active action. The monitor shows elapsed time against each `PRE`.

## Stored timed SFC lab

Open **Examples → Stored timed SFC lab** and step once at 10 ms to arm
three timed actions. Set `Advance` and step to **CarryTimers** before the
20 ms delay. `LocalDelay` stays off, `CarriedDelay` turns on at 20 ms
and `CarriedLimit` stops running at 30 ms. The ST counter `CarryScans`
holds at 3. Set `ResetRequest` and step twice to clear the stored action.
The action counts are `LocalDelay.Count = 0`, `CarriedDelay.Count = 1`,
and `CarriedLimit.Count = 1`.

## Executable profile

The Standard v35 ControlLogix 5580 profile reads saved L5X `SFCContent` and uses
its directed links. A connected chart has one initial step. It supports
sequences, default and user-defined selection branches, simultaneous paths with
matched convergences, Stop and links back to earlier steps.
Transitions use Boolean Structured Text expressions or a single JSR to a
ladder or ST routine. Steps can contain
non-stored and stored Boolean actions and actions with ST statement bodies and direct instruction calls.
A reset references a stored action in the same chart by its fixed backing
address. Fixed aliases and equivalent literal subscripts can name the same
record. Pulse,
time-delayed and time-limited qualifiers also support Boolean actions and ST bodies.
A ladder, Structured Text, or FBD JSR can call a chart and pass parameters
through its saved SBR/RET element.

The profile uses **CurrentActive** or **UntilFalse** execution with **Don't Scan**,
**Programmatic Reset** or bounded **Automatic Reset** last-scan behavior.
Each invocation checks selection transitions until one is true. Default
priorities use left-to-right transition positions. A selection divergence
with `Priority="UserDefined"` uses the order of its serialized `Leg` entries
in this emulator. A step runs its non-stored actions when all transitions
are false. [Rockwell transition priority settings](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/39-00/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/define-the-steps-of-an-sfc-process/set-the-priority-of-sequences-on-a-selection-branc/set-sequence-priorities.html)
The first true transition advances the chart without
rerunning the outgoing actions. The next step's action body runs on a later
invocation. A Stop holds the chart. Run entry honors InitialStep or the position
retained in this simulator session under MostRecent. Fresh imports start from
the chart's initial step.

A stored action latches the first time its step's actions execute. It runs once
per reached chart invocation after that, including at Stop, until a reached
reset clears it. A reset suppresses a stored body that has yet to run in that
invocation. Actions on active steps run in their chart order, then any remaining
stored actions run in latch order. Under DontScan, an outgoing step can be
skipped when its transition is already true. A reset clears the action's A and
Q bits without changing the values previously written by its body. MostRecent
retains the latches on Run entry. InitialStep clears them.
[Rockwell guidance for storing and resetting actions](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=43)

`P1` runs once on a step's first continuing invocation. `P0` runs once
before a step exits, including when a shared parallel convergence fires.
`P` runs at both of those points. If a transition is true on the first
invocation, only the outgoing pulse runs under DontScan. Pulse status
clears on the next reached chart invocation, including at Stop. The emulator
sets `A` for both body and Boolean pulses and sets `Q` for Boolean pulses.
[Rockwell last-scan behavior](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=38)

`D` starts on the first continuing invocation at or past `PRE` and
remains active until the step exits. `L` runs while elapsed time is below
`PRE` and stops at the first sampled time at or past it. A timed action
uses an editable nonnegative DINT preset in milliseconds. Each threshold,
once reached, stays effective through the current step activation.
The simulator measures elapsed time from the step's first invocation and
holds the last action timer sample after departure or an `L` expiry.
Run entry restarts the timer.
[Rockwell action qualifier reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/define-the-steps-of-an-sfc-process/add-actions-for-each-step/assign-a-qualifier-to-an-action.html)

Stored timed actions arm on the first continuing invocation. `DS` must reach
its delay while its step is still running before it latches. `SD` can finish
waiting after the step exits, and `SL` can keep running after exit until its
limit. A matching `R` resets an active action or cancels a pending delay.
Retention also applies at Stop and on a MostRecent restart. InitialStep restart
clears the stored timers. [Rockwell SFC programming manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=28)

When an exported action tag declares a DINT `Count`, the emulator increments
it once per activation or pulse. Waiting out a delay and running a cleanup
scan leave the count as it was. A delay counts when the action starts, including
an `SD` that starts after its step has left. An `R` action clears the stored
action's active state. Counters roll from 2,147,483,647 to zero and follow the
same Run-entry restart rules as Step and Stop counters. [Rockwell Action Count semantics](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=27)

### Computed timer presets

Choose **SFC preset expression lab** and step in 10 ms increments. The
`TimingWindow` step computes 40 ms from `StepBaseMs + StepExtraMs`.
`DelayedAction` computes 30 ms from `DelayBaseMs + DelayExtraMs`. Its
Boolean output turns on at 30 ms, then clears when the chart reaches
`Complete` at 40 ms. To see a preset change during a step, set
`DelayExtraMs` to 0 after two scans. The action starts on the next scan
at 20 ms. The chart shows elapsed time and the current preset, with the
expression in the timer tooltip.

The emulator reads L5X `PresetUsesExpr` and the ST expression in
`Preset/STContent` on steps and timed actions. A disabled flag uses
the backing tag's existing `PRE`. The emulator evaluates a step's
expression on each active invocation and an action's expression whenever
its qualifier checks the threshold, including a retained timing action
after step exit. It converts the numeric result to a nonnegative DINT
in milliseconds and writes it to `PRE`. An evaluation failure rolls back
the entire scan.
[Rockwell SFC timing expressions](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=63)

Step and action presets, step alarm limits, and transition conditions accept
the ST comment forms `//`, `(* … *)`, and `/* … */` across their exported
`Line` elements. The importer removes comments before evaluating the expression
or identifying a transition `JSR`. [Rockwell ST comments](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/structured-text-attributes/st-components--comments.html)

### Direct instructions in actions

A non-Boolean action can call supported ST instructions through the same
operand validation and execution as an ST routine. The action's qualifier
controls when those instructions are reached. Startup prescans the action's
ST body. `SBR` and `RET` belong inside routines called by the action.

Open **Examples → SFC action instruction lab** and advance twice at 10 ms.
Set PulseRequest before the second scan to see the counter increment and
the one-shot pulse while the timer accumulates 10 ms. Set FinishRequest
and advance again. The chart clears CyclePulse and the three instructions'
EnableIn and EnableOut bits. Timer accumulator, counter total, and one-shot
output retain their last values.

Automatic Reset qualifies direct or called ST `TONR`, `TOFR`, `RTOR`,
`CTUD`, `OSRI` and `OSFI` with fixed record addresses. On action
shutdown it clears their enable bits. The simulator retains their represented
state and history. Under Don't Scan, the action's last outputs remain
visible after exit. [Rockwell action reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/sfc-instructions/action.html) ·
[Rockwell TONR postscan](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/timer-and-counter-instructions/timer-on-delay-with-reset--tonr-.html) ·
[Rockwell OSRI postscan](https://www.rockwellautomation.com/en-ie/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/bit-instructions1/osri.html)

### Subroutine calls from actions

Choose **SFC subroutine call lab** and step once. The `Calculate` action
passes `RawValue` and `Gain` to the `ComputeScale` Structured Text routine.
Its FBD callee passes the result through, and its ladder callee increments
`CompletedCalls`. The action receives 21 in `ScaledValue` on the first
scan. Set `Finish` to true before the next scan to exit the step and reach
`Complete`.

An ST action can use `JSR` with the same argument counts, type checks and
by-value transfers as a standalone ST routine. Calls use the enclosing
program's scope and run when the action qualifier executes its body.
Called routines participate in reachability checks and prescan. Cycles
are rejected at load and a fault in a call rolls back the scan.
[Rockwell SFC action reference](https://www.rockwellautomation.com/en-pl/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/sfc-instructions/action.html)

### Parameters on a called chart

Open **Examples → SFC parameter lab**. Step once to add the default
`Increment` of 3 to `BatchTotal`. Set `Increment` to 5 and step again.
`BatchTotal` becomes 8. Set `FinishRequest` and step to receive
`BatchDone` from the chart's Stop. Open `BatchChart` in the Logic Monitor
to see the last values passed through SBR and RET.

The saved L5X `SbrRet` element lists comma-separated `In` destinations and
`Ret` sources. Both accept fixed and live array indices, including
multidimensional selections. Return sources can also be typed constants.
An SFC can have one such element. The caller and callee must match in count,
type and dimensions. The emulator copies inputs on a reached call before the
chart evaluates transitions or actions, and returns values after the invocation
finishes. A `JSR` captures the caller's return destination at entry. The chart
selects its input cells before copying inputs and its return source cells after
it executes, so a chart action can change which cell is returned. A reached
call to a paused chart or to a chart at Stop still uses
these boundaries. Skipped calls and prescan perform no transfers. A fault
rolls back both the parameter copies and the chart position. Native parity for
indexed, paused and stopped transfers remains unverified.
[Rockwell L5X SbrRet reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=269)

### Subroutine calls from transitions

An exported transition condition can contain one `JSR`. The target is a
same-program ladder or ST routine. It can receive typed inputs through
SBR. It returns the transition decision with `EOT(StateBit)`. StateBit must
resolve to a scalar BOOL tag. The transition uses EOT for its result.

Each evaluation begins false. If the routine reaches EOT with a true bit
and, in ladder, a true rung, the routine ends and the chart advances.
A false bit or false rung leaves the routine running. If the call ends
without a true EOT, the transition stays false. An ordinary routine call
treats EOT as a no-op, including a normal JSR inside the transition's callee.
The chart publishes the result to the transition's saved BOOL tag when it
has one. A failed advance rolls back the chart position and tag writes.
[Rockwell SFC transition calls](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=32)

Open **Examples → SFC transition call lab** and step once with StartRequest
clear. The ST routine runs and the chart stays in Waiting. Set StartRequest
and step to Running. Set FinishRequest with Permit clear and step to see
the false rung hold the chart. Set Permit and step to reach Complete.

Native L5X import and exact scan behavior remain unverified.

### Pause and resume from logic

Choose **SFC pause lab** and open `ComputedSequence` in the routine explorer.
Step once, set `PauseRequest` true, and step twice. `TimingWindow` stays
selected and shows **Paused**, with elapsed time still at 0 ms. Clear
`PauseRequest`, set `ResumeRequest` true, and step once. The timer samples
30 ms and the delayed action starts. The next step reaches `Complete`.

Reload the lab and set `TimingWindow.PauseTimer` and
`DelayedAction.PauseTimer` before repeating the sequence. The first resumed
scan now samples 10 ms on both timers. The delayed action waits until it
reaches 30 ms of running time. Set just one flag to see the timers diverge.

Use `SFP(Chart,1)` to pause an SFC routine in the same program and
`SFP(Chart,0)` to resume. Ladder executes the instruction on a true rung.
Structured Text executes it when reached. While paused, the chart holds
its active position and last sampled values without evaluating transitions or
actions. When it resumes, default step and action timing includes elapsed
simulation time during the pause. Resume preserves a chart already at Stop.
[Rockwell SFP reference](https://www.rockwellautomation.com/en-ca/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/program-control-instructions/pause-sfc--sfp-.html)
[Rockwell SFC timer execution](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=50)

An exported BOOL `PauseTimer` on an `SFC_STEP` or timed `SFC_ACTION`
lets that timer exclude the paused interval. The emulator samples each
flag when the routine resumes. This also applies to stored action timers
that remain active or pending after the originating step exits.
[Rockwell Step timer properties](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-02/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/define-the-steps-of-an-sfc-process/connect-steps/step-properties---general.html) ·
[Rockwell Action timer properties](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/define-the-steps-of-an-sfc-process/add-actions-for-each-step/action-properties---general.html)

Use `GSV(Routine,ComputedSequence,SFCPaused,ChartPaused)` to read the
current pause state. `SFCResuming` reads 1 after an `SFP` resume and
returns to 0 after the chart completes its first resumed invocation. In
the pause lab, `ResumeBeforeChart` and `ResumeInsideChart` both read 1
on resume, and `ResumeAfterChart` reads 0. A chart skipped by its caller
keeps the resume status pending until it executes.

Both attributes accept a named SFC routine in the current scheduled
program and an exact scalar INT destination. Ladder and ST can read
these attributes. The emulator uses `SFP` for the state change.
[Rockwell Routine object](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/input-output-instructions/access-the-routine-object.html)

### Reset to a step or Stop

Choose **SFC reset lab** and open `ComputedSequence`. Step once to latch
`StoredSignal`. Turn on `AdvanceRequest` and step to `Inspect`, then turn
on `FinishRequest` and step to `Complete`. The stored action is still
active at Stop. Clear the two transition requests and turn on
`ResetInspection`. The next scan resets the chart to `Inspect` and clears
the stored action. Clear `ResetInspection` and turn on `ResetInitial` to
restart at `TimingWindow`.

To see the reset target in the Logic Monitor, clear the transition requests,
set `PauseRequest` and `ResetToStop`, then step. `Complete` shows **Reset target**.
Clear those two requests, set `ResumeRequest`, and step. The marker clears
and `Complete` shows **Stopped**.

Use `SFR(Chart,0)` to select the initial step or provide the backing tag
of a step or Stop outside simultaneous paths. The target matches the resolved
address, so a fixed alias or an equivalent literal subscript selects the same
step. Ladder queues the reset
on a true rung and ST queues it when reached. At its next invocation the
chart clears its stored and pulse actions, resets elapsed timers, preserves
presets and selects the new position. If the L5X includes the BOOL `Reset`
member, it marks the requested step or Stop until the chart runs. An existing pause stays in effect until
`SFP(Chart,0)` resumes execution. A reset from within a called action routine
takes effect on the next invocation of that chart.
[Rockwell SFR reference](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/program-control-instructions/reset-sfc--sfr-.html) ·
[Rockwell Step and Stop reset status](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=48)

### Programmatic last scan

Choose **SFC last-scan lab** and step once. `WorkAction` sets `CommandActive`.
Step again with `FinishRequest` clear. `Work.SA` turns on and
`ContinuingScans` increments.
Set `FinishRequest` and step again. The outgoing action runs its cleanup
branch, clears `CommandActive`, and increments `LastScans` before the chart
reaches `Complete`. `ObservedFinalFlags` records the values seen by the
action during that scan. `ObservedLastSA` reads false and
`ContinuingScans` stays at 1.

Reload the lab, step once, then set `ResetToStop` and step again. Its ST
driver requests `SFR(LastScanSequence,Complete)`. The same cleanup logic
clears `CommandActive` and increments `LastScans` before the chart resets
to `Complete`.

With a decorated BOOL `SA` member, a Step reports a continuing scan
after its first scan and clears the flag on departure. With a decorated
BOOL `LS` member, **Programmatic Reset** exposes the last-scan flag to
the outgoing actions. **Don't Scan** exposes it to falling-edge actions
that run on departure, including the falling edge of a `P` action.
[Rockwell SFC Step flags](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=18)

With `SFCLastScan="ProgrammaticReset"`, the emulator executes eligible
actions one last time on an outgoing step, including each lane of a shared
convergence. The step exposes `LS` during its outgoing actions when the
export includes that member. A closing ST action sees `A` set and `Q`
clear. A Boolean action keeps `Q` set during its final scan. Final action
status clears on the next chart invocation.

Stored actions continue across transitions until reset or until their time
limit expires. An active stored action shut down by an `R` qualifier and
an active time-limited action reaching its deadline get one final invocation.
The emulator evaluates cleanup as ordinary logic. A fault in that logic
rolls back the scan and chart transition.
[Rockwell programmatic reset](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=39)

For a whole-chart `SFR` in Programmatic Reset mode, the emulator runs final
actions for steps that have already scanned, fires their falling pulses,
then finalizes active stored actions. It cancels pending delayed actions and
clears action status before taking the new position. A pause remains in
effect. A new reset requested by cleanup takes effect on the next chart
invocation. The timing of these combined behaviors still needs native v35
verification.

### Automatic reset

Choose **SFC automatic reset lab** and step once. The action sets
`InlineCommand`, its ST subroutine sets `TextCommand`, and its ladder
subroutine energizes `LadderCommand`. Set `FinishRequest` and step again.
The chart reaches `Complete` and clears all three commands. `RetainedScans`
stays at 1, `ReturnedValue` keeps the last returned value, and the ladder
results in `BatchResult` and `RetainedBatch` remain at 4.

Called ladder routines can use `MOV`, `CLR`, `ADD`, `SUB`, `MUL`, `DIV`,
`CPT` and `RES`. They execute on powered rungs during the action's normal
scan. During postscan, the emulator leaves their destinations as they were
and skips operand evaluation. For example, setting `BatchDivisor` to 0
in the same scan as `FinishRequest` does not run the lab's `DIV`.
[Rockwell MOV execution](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/move-logical-instructions/move--move-.html) ·
[Rockwell CPT execution](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compute-math-instructions/compute--cpt-.html) ·
[Rockwell RES execution](https://www.rockwellautomation.com/en-in/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/timer-and-counter-instructions/reset--res-.html)

With `SFCLastScan="AutomaticReset"`, the emulator clears fixed destinations
of `[:=]` assignments and `OTE` coils during postscan. It follows supported
`JSR` calls into ST, ladder and FBD routines without passing inputs or returns during cleanup.
Ordinary `:=` assignments retain their values. Cleanup runs when an active
action shuts down on step exit, on time-limit expiry, on a stored-action
reset, or when `SFR` resets the chart. A pulse runs normally and receives
its cleanup on the next chart invocation.

Choose **SFC mixed postscan lab** and step twice at 10 ms. Then set
`FinishRequest` and step once to stop the chart. Its action calls an FBD
routine that runs a ladder subroutine. Ladder `TON` and `TOF` clear
`EN`, `TT` and `DN`. `TON.ACC` clears to zero and `TOF.ACC` takes the
current `PRE`. Ladder `RTO`, `CTU` and `CTD` keep their state during action cleanup.

ST and FBD `TONR`, `TOFR`, `RTOR`, `CTUD`, `OSRI` and `OSFI` clear
`EnableIn` and `EnableOut` and keep their other fields. FBD wires and
tagless functions are skipped during cleanup. In the lab, `PublishedElapsed`
keeps the FBD output last written during a normal action scan.

Supported `FBD_MATH` and `FBD_MATH_ADVANCED` blocks retain their inputs,
enable bits and destination during postscan. The lab's `DIV` publishes
4 to `PublishedQuotient`. If you set `BlockDivisor` to 0 along with
`FinishRequest`, the chart still stops and the division block retains
its last result.
[Rockwell FBD DIV execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/compute-math-instructions/divide--div-.html) ·
[Rockwell FBD LOG execution](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/advanced-math-instructions/log.html)
Ladder `EQU`, `NEQ`, `LES`, `LEQ`, `GRT`, `GEQ`, `CMP`, `LIM` and `MEQ`
also run only during the normal action scan. Postscan skips their conditions
and still clears downstream non-retentive outputs. The FBD comparison and
limit blocks retain their inputs, enable bits and result. In the mixed lab
`QuotientRange` tests the division result against its limits. When the
action ends, its result remains true and `LadderOn.ACC` returns to zero.
[Rockwell comparison execution](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/compare-instructions/equal-to--eq-.html) ·
[Rockwell limit execution](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/compare-instructions/limit--limit-.html)

On the second FBD sheet, the lab's Boolean `BNOT` clears `EnableIn` and
`EnableOut` and keeps its last input and output. The same rule applies to
`BAND`, `BOR`, `BXOR` and the supported ST and FBD target bit moves
`MVMT` and `BTDT`. FBD `AND`, `OR`, `XOR`, `NOT` and `MEQ` retain their full
records. Changing `GateInput` or `BitMask` on the exit scan leaves the
published values alone.
[Rockwell FBD BNOT execution](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/move-logical-instructions/boolean-not--bnot-.html) ·
[Rockwell FBD AND execution](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/move-logical-instructions/bitwise-and--and-.html) ·
[Rockwell target bit move execution](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/move-logical-instructions/bit-field-distribute-with-target--btdt-.html) ·

On the third FBD sheet, `BatchChoice` feeds `BatchMux`. Step twice to
publish 7.0. Set `ChannelRequest` to 0 and step again to see the multiplexer
hold its last result and report status 3. Set `FinishRequest` and step.
In the v35 profile, `SEL` retains its full record. `MUX` and `ESEL`
clear `EnableIn` and `EnableOut` and retain their results and diagnostics.
ST `ESEL` calls share the same cleanup. No wires are evaluated on exit.
[Rockwell SEL execution](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/select-limit-instructions/sel.html) ·
[Rockwell MUX execution](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/select-limit-instructions/mux.html) ·
[Rockwell ESEL execution](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/select-limit-instructions/esel.html) ·

On the fourth FBD sheet, `SCL` scales 80 to 8.0 and `HLL` limits it to
6.0 and sets the high alarm. On action exit, both blocks clear
`EnableIn` and `EnableOut` and keep their last inputs, outputs and alarms.
The same cleanup applies to `SNEG`, `SSUM` and `PMUL`, including calls
in Structured Text. The pulse multiplier keeps its previous sample and
fractional pulse remainder. Wires keep their last written values during
cleanup.
[Rockwell SCL execution](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/process-control-instructions/scl.html) ·
[Rockwell HLL execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/select-limit-instructions/hll.html) ·

The same sheet passes the limited signal through `RLIM`. Step once at the
default input, then set `RawSignal` to 20 and step again. The rate limiter
moves from 6.0 to 5.0. Set `FinishRequest` and step to clear its enable
bits while holding the last output and timing sample. `SCRV` also keeps
its last output, rate and ramp state. Both instructions use the same cleanup
in ST and FBD.
[Rockwell RLIM execution](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/select-limit-instructions/rlim.html) ·
[Rockwell SCRV execution](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/drives-instructions/s-curve--scrv-.html) ·

The rate limiter also feeds `DERV`. When the ramp falls from 6.0 to 5.0
over the configured half-second interval, the derivative publishes -2.0.
On action exit, postscan clears `DERV` enable bits and holds the previous
sample and output without running the wiring. `LPF`, `HPF`, `NTCH`,
`LDL2` and `LDLG` use the same cleanup and keep their filter history.
These rules apply in both ST and FBD.
[Rockwell DERV execution](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/filter-instructions/derivative--derv-.html) ·
[Rockwell LPF execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/filter-instructions/low-pass-filter--lpf-.html) ·
[Rockwell automatic reset and postscan](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=41)

On the fifth FBD sheet, `MAVE` averages the raw signal. Step with the
default value of 80, set `RawSignal` to 20 and step again to publish 50.
Set `FinishRequest` and step to clear `SignalMean.EnableIn` and
`SignalMean.EnableOut`. The result and sample buffer hold at 50 and
`[20, 80, 0]`. `MSTD`, `MAXC`, `MINC` and `DEDT` follow the same
rule in ST and FBD.
[Rockwell MAVE execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/statistical-instructions/mave.html) ·
[Rockwell DEDT execution](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/process-control-instructions/dedt.html)

On the sixth FBD sheet, step once with `ClockInput` clear, then set it
and step again. `DFF` latches `ClockedState.Q` true, and `UPDN` has
accumulated 6 in `SignalTotal.Out`. Set `FinishRequest` and step. Both
instructions clear their enable bits and keep those values. In the v35
profile, `JKFF`, `RESD`, `SETD`, `INTG` and `TOT` use the same
cleanup in ST and FBD. No clock edge, reset request, or accumulation is
processed during cleanup.
[Rockwell DFF execution](https://www.rockwellautomation.com/en-no/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/logical-and-move-instructions/d-flip-flop--dff-.html) ·
[Rockwell UPDN execution](https://www.rockwellautomation.com/en-au/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/drives-instructions/up-down-accumulator--updn-.html)

On the seventh FBD sheet, `TOD` packs the default `DecimalInput` of
123 and `FRD` decodes it back to 123. `TRN` truncates `RawSignal` to a
DINT. On action exit all three blocks retain their full records, including
enable bits. Ladder `TOD`, `FRD`, and `TRN` and ladder and ST `SWPB`
also keep their destinations. Try setting `DecimalInput` to -1 on the
same scan as `FinishRequest`. The chart stops with the last conversion
results because postscan reads no conversion inputs or wires.
[Rockwell FRD execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/math-conversion-instructions/convert-to-integer--bcd-to-.html) ·
[Rockwell SWPB execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/move-logical-instructions/swap-byte--swpb-.html)

The called ladder routine also uses `AND`, `OR`, `XOR`, `NOT`, `MVM`
and `BTD`. Their destinations hold on exit even if `BitMask` changes.
`ONS`, `OSR` and `OSF` keep their storage bits. The output operands of
`OSR` and `OSF` hold, while the separate `OTE` driven by `ONS` clears.
To see the difference, step with `ClockInput` clear, set it true and step,
then set `FinishRequest` and step again. `RisePulse` stays true and
`OneShotCoil` clears.
[Rockwell AND execution](https://www.rockwellautomation.com/en-in/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/move-logical-instructions/bitwise-and--and-.html) ·
[Rockwell MVM execution](https://www.rockwellautomation.com/en-in/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/move-logical-instructions/masked-move--mvm-.html)

The ladder and ST routines use `COP`, `CPS` and `SIZE` to prepare
and measure snapshots. Ladder `FLL` fills the first three elements with
`BitMask` before the copy. With the default inputs, `LadderSnapshot`
is `[20, 30, 3, 99]` and `TextSnapshot` is `[20, 30, 0, 99]`.
Both size tags read 4. On the same scan as `FinishRequest`, change
`ArraySource[1]` or set `TransferLength` to -1. Both snapshots hold and
the chart reaches Stop because postscan skips these instructions.
[Rockwell COP and CPS execution](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/array-file-misc-instructions/copy-synchronous-copy-file--cps-.html) ·
[Rockwell FLL execution](https://www.rockwellautomation.com/en-dk/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html)

With the default `LabelNumber` of 42, the ladder routine formats it
with `DTOS` and inserts it into `LadderLabel` with `INSERT`. The
called ST routine extracts the digits with `MID`, parses them back to
42 with `STOD` and publishes `PART42` with `UPPER`. On action exit
the string and numeric destinations hold and the ladder `LabelReady`
coil clears. `CONCAT`, `FIND`, `DELETE`, `LOWER`, `STOR` and
`RTOS` also keep their results during postscan in both languages.
[Rockwell INSERT execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/ascii-string-instructions/insert-string--insert-.html) ·
[Rockwell MID execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/ascii-string-instructions/middle-string--mid-.html)

The called ladder routine also runs standalone arithmetic and math.
With `MathInput` set to 100, `SQR` produces 10, `LOG` produces 2, and
`XPY` raises the root back to 100. Set `MathInput` to 0 on the same
scan as `FinishRequest`. The chart reaches Stop, the math destinations
hold and `MathReady` clears. The other qualified ladder operations
`MOD`, `NEG`, `ABS`, `LN`, `DEG`, `RAD`, `SIN`, `COS`, `TAN`,
`ASN`, `ACS` and `ATN` also leave their results during postscan.
[Rockwell SQR execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/compute-math-instructions/square-root--sqrt-.html) ·
[Rockwell LOG execution](https://www.rockwellautomation.com/en-in/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/advanced-math-instructions/log.html)

Ladder `BSL` and `BSR`, FIFO `FFL` and `FFU`, LIFO `LFL` and
`LFU`, and sequencer `SQO`, `SQI` and `SQL` keep their data and
`CONTROL` fields during postscan. Step once with `AdvanceData` clear,
then set it and step again. The queue and stack each contain 42 at
position 1, and `SequenceValue` is 20. Set `UnloadData` and
`FinishRequest` on the same scan. The queue and stack stay loaded, the
sequencer holds its position and output, and the `SequenceMatch` coil
clears.
[Rockwell SQO execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/sequencer-instructions/sequencer-output--sqo-.html) ·
[Rockwell FFL execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/array--file--shift-instructions/fifo-load--ffl-.html)

On the first scan, ladder `AVE` and `STD` publish 20 and 10,
`FAL` fills two entries of `FileMapped` and `FSC` finds the first
value at or above `FileLimit`. Set `FinishRequest` before the second
scan. `MapControl.POS` holds at 1, `FileMapped` holds `[20, 40, 0, 0]`,
and the downstream `FileMatch` coil clears. Ladder `FBC` and `DDT`
keep their results, cursors and reference data. Ladder and ST `SRT`
keep the sorted arrays and sort controls without reading or sorting
new values on exit.
[Rockwell FAL execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-arithmetic_logic-fal.html) ·
[Rockwell FSC execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-search-and-compare-fsc.html) ·
[Rockwell SRT execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-sort-srt.html)

Ladder and ST `GSV` and `SSV` use the existing system-value
handlers during the normal action scan. In the mixed lab, the ladder
routine writes and reads back the simulated task watchdog at 125,000
microseconds, then the ST routine sets it to 250,000 microseconds.
Changing the request tags on the same scan as `FinishRequest` leaves
the last watchdog setting and the readback tags in place. Postscan
skips the reads and writes.
[Rockwell GSV and SSV execution](https://www.rockwellautomation.com/en-ie/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/get-system-value--gsv--and-set-system-value--ssv-.html)

Ladder and ST `SFP` and `SFR` issue pause and reset requests during a
normal action scan. Postscan skips both instructions. In the mixed lab,
set `AdvanceControlTarget` and step to put the second chart at
`ControlInspect`. Set `HoldControlTarget`, `ResetControlTarget`,
`FinishControlTarget` and `FinishRequest`, then step once. The main
chart stops and the second chart reaches `ControlDone` on its own call,
because the exiting action issues neither request.
[Rockwell SFP execution](https://www.rockwellautomation.com/en-in/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/program-control-instructions/pause-sfc--sfp-.html) ·
[Rockwell SFR execution](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/program-control-instructions/reset-sfc--sfr-.html)

On the eighth FBD sheet, `D2SD` drives `DeviceBlock.Out` true on the
first scan. Clear `RequestDeviceOn` and set `FinishRequest` on the same
scan. The block clears `EnableIn` and `EnableOut` and holds its last output
and feedback timer. Postscan skips both wires. `D3SD`, `SRTP` and `POSP`
also clear only their enable bits in ST and FBD, retaining their last
device or pulse outputs and internal timing state.
[Rockwell D2SD execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/process-control-instructions/d2sd.html) ·
[Rockwell SRTP execution](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/process-control-instructions/srtp.html)

On the ninth FBD sheet, `PI` drives `PublishedRegulator` to 9.0 after two
normal scans with the default input. Set `RegulatorInput` to 50,
`PublishedRegulator` to 99, and `FinishRequest` to true before the next scan.
Postscan clears the regulator's enable bits and holds its previous output
and integral. It skips the wires, so `PublishedRegulator` stays at 99.
`SOC`, `PIDE`, `IMC`, and `CC` use the same enable cleanup in ST and FBD
while retaining their outputs, status, and model history.
[Rockwell PIDE execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/process-control-instructions/pide.html) ·
[Rockwell SOC execution](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/drives-instructions/second-order-controller--soc-.html)

On the tenth FBD sheet, `RMPS` publishes 10.0 after two 10 ms scans
with the default profile. Change `ProfileRamps[0]` to -1,
`PublishedProfile` to 99, and `FinishRequest` to true before the next scan.
Postscan clears both enable bits and preserves the output, segment, soak
time, and status. The profile tables keep their edited values, and
`PublishedProfile` stays at 99 because postscan skips the output wire.
The same enable cleanup applies to `RMPS` in ST and to `MMC` in ST and
FBD. `MMC` retains its control variables and model history.
[Rockwell RMPS execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/process-control-instructions/rmps.html) ·
[Rockwell MMC execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/process-control-instructions/mmc.html)

On the eleventh FBD sheet, `FGEN` publishes 50.0 on the first 10 ms
scan. Before the next scan, set `CurveInput` to 10, clear `CurveEnabled`,
set `CurveY[1]` to 300, and set `FinishRequest` to true. The v35
installed help (topic 14798) specifies that `FGEN` runs interpolation
during postscan with both enables set. In the emulator, it uses the
record's last input of 5 and the updated table, so `ExitCurve.Out` becomes
150.0. The input and output wires are skipped, so `PublishedCurve`
remains 50.0. Structured Text uses the same interpolation during postscan
and skips ordinary assignments.

The ladder routine also runs `PID` against `LadderRegulator`. With
the default input, the first 10 ms scan writes 45.0 to `PIDOutput`.
Set `RunActionEvent` before that scan to dispatch `ActionEventTask` once
through `UID`, `EVENT`, and `UIE`. Set `FinishRequest` for the next
scan. Postscan clears `LadderRegulator.EN` at its fixed record address
and retains the output, other record fields, and solver history.
`ActionEvents` stays at one. Ladder and ST skip `UID`, `EVENT`, and
`UIE` during postscan.
[Rockwell PID execution](https://www.rockwellautomation.com/en-ro/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/special-instructions/proportional-integral-derivative--pid-.html) ·
[Rockwell EVENT execution](https://www.rockwellautomation.com/en-ie/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/program-control-instructions/trigger-event-task--event-.html) ·
[Rockwell UID/UIE execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/program-control-instructions/user-interrupt-disable--uid--user-interrupt-enable.html)

With the simulated `ActionOutput` module connection set to Running, set
`RunActionTransfer` and scan once. The ladder action queues a local
`MSG` and uses `IOT` to capture 17 from `Local:2:O`. Set
`FinishRequest` before the next scan. The queued message completes at
the normal scan boundary and writes 17 to `TransferReply` on the third
scan. Postscan skips both instructions, so the `IOT` capture count stays
at one. Task-end output processing follows the task settings independently.
[Rockwell MSG execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/message--msg-.html) ·
[Rockwell IOT execution](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/input-output-instructions/immediate-output--iot-.html)

The ladder routine also runs digital `ALMD` and analog `ALMA`.
With the default inputs, one 10 ms scan activates the digital alarm
and the analog high alarm. Clear `AlarmDemand`, set `AlarmPressure` to
50, and set `FinishRequest` before the next scan. The emulator maps the
ladder postscan rung-clear behavior to `EnableIn` and `EnableOut` on
each record. Alarm indicators, timestamps, pending acknowledge requests
and internal history hold. Ladder AOIs use the same cleanup on their
bound alarm tags.
[Rockwell ALMD execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/alarm-instructions/digital-alarm---almd.html) ·
[Rockwell ALMA execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/alarm-instructions/analog-alarm---alma.html)

The twelfth FBD sheet uses the same pressure input with the process
alarm `ALM`. Step once at 10 ms, set `AlarmPressure` to 89, and step
at 125 ms. `ProcessAlarm.HAlarm` is true and `ProcessAlarm.ROC` is 32.
Set `AlarmPressure` to 50, clear `PublishedAlarmHigh`, and set
`FinishRequest` before the next scan. The emulator clears the block's
enable flags and retains its alarm outputs and rate history. The wires
are skipped, so `PublishedAlarmHigh` stays false. ST `ALM` uses the
same cleanup. The emulator's ST `FLL` extension skips the fill during
postscan, preserving the destination values.
[Rockwell ALM execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/process-control-instructions/alm.html)

The ladder routine's `FOR` calls `ActionLoop` twice on the first scan,
then `BRK` exits at index 1. On action exit, Automatic Reset postscans
the target once, clearing `ActionLoopActive` while holding the index and
visit count. Postscan visits ladder rungs in order, including nonretentive
outputs inside jumped sections and MCR zones. It skips `DTR`, so
`ActionReference` holds even if `BitMask` changes on exit. `ISINF` and
`ISNAN` also skip their operand reads.
[Rockwell FOR execution](https://www.rockwellautomation.com/en-no/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/for-break-instructions/for--for-.html) ·
[Rockwell JMP and LBL execution](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/program-control-instructions/jump-to-label--jmp--and-label--lbl-.html) ·
[Rockwell DTR execution](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/special-instructions/data-transition--dtr-.html)

#### Add-On Instruction postscan

Choose **SFC AOI postscan lab** and step once. The chart calls an FBD
routine whose AOI sets `Batch.Active` and publishes 7. Set `FinishRequest`
and step again. Automatic Reset clears `Batch.Active` through the AOI's
`[:=]` assignment. The authored `Postscan` routine observes the cleared
flag, sets the instance's `LastValue` to -1 and increments `Cleanups`
through an InOut reference. `Published` keeps 7.

The same action runs two ladder instances of `OptionalBatchCleanup`.
`BoundCleanup` receives `OptionalRecord` and writes 7 on the normal scan.
`UnboundCleanup` receives literal `0` for its nullable InOut. On exit,
the authored routine uses `XRP` to write -1 through the bound reference
and `XRN` to set `UnboundCleanup.UsedFallback`. A nested ladder AOI can
forward the absent reference. When a reference is absent, keep its data
accesses under a reference guard in the authored routine.

The profile supports Standard AOIs reached through ST, ladder and FBD
with fixed instance addresses and fixed addresses for present InOuts.
It uses the same automatic
cleanup operations for primary Logic, then runs the enabled authored
routine as normal logic. Postscan uses existing instance inputs and
outputs, clears the enable flags before entering Logic, and skips the
call-site value copies and FBD wires. Postscan faults roll back the scan.
Native enable and parameter parity remain open.
[Rockwell AOI scan modes](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm010_-en-p.pdf#page=46)

#### Automatic reset of a called chart

Choose **SFC nested reset lab**. Set `StartRequest` and step twice.
`ParentWork.X` and `ChildCommand` turn on, and the child returns 3 to
`PublishedTotal`. Set `FinishChild` and step once to reach `ChildDone`.
Set `LeaveParent` and clear `StartRequest`, then step again. The parent
returns to `ParentIdle`, the child returns to `ChildWork`, and
`ChildDone.X` clears. To run another batch, clear `FinishChild` and
`LeaveParent`, set `StartRequest`, and step twice.

When the calling action shuts down, the child postscans its active, stored
and pending-pulse actions. The reset clears the child chart's timing and Stop
flags and positions it at the initial step for the next normal call. Retentive
data and the last values passed across the call boundary are kept during
cleanup. The same reset path serves direct action calls and calls through
qualified ladder, ST or FBD subroutines.
[Rockwell nested SFC reset behavior](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=47)

This works with either restart setting. The lab uses **Most Recent**. If you
switch from Run to Program and back to Run while the child is at `ChildDone`,
the child stays there until the parent action ends. **Restart at Initial Step**
also returns the chart to the initial step on Run entry.
[Rockwell Run-entry restart settings](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=73)

### Execute until a false transition

Choose **SFC until-false lab** and set `StartRequest`. One scan crosses
`Ready` and `Configure` and stops advancing at `AwaitRelease`.
`SetupScans` and `WaitScans` both read 1. Set `ReleaseRequest` and scan again
to reach `Complete`.

With `SFCExecutionControl="UntilFalse"`, a chart continues from newly active
steps within the same PLC scan. The simulation clock stays at the task release
time. A parallel path waiting at a false transition runs its continuing
actions once during the invocation, while eligible siblings can advance.
A shared transition is eligible after every final step has executed at least
once. A chart returns when it can make no further progress or when an
action subroutine requests a pause or reset. A continuously true cycle
uses the existing instruction budget and rolls back if it exceeds it.
[Rockwell SFC execution settings](https://www.rockwellautomation.com/en-dk/docs/studio-5000-logix-designer/38-02/contents-ditamap/studio-5000-logix-designer/controller-properties/editing-controller-properties/controller-properties-dialog-box---sfc-execution-t.html)

### Step time alarms

Choose **SFC step alarm lab** and step three times at 10 ms. `Work` shows
**High time alarm** when its elapsed timer reaches the computed 20 ms limit.
Turn on `AdvanceRequest` and step to `Inspect`. Then turn on
`FinishRequest` and step immediately. `Inspect` shows **Low time alarm**
because it ended before its 30 ms minimum. Both flags stay visible after
the chart reaches `Complete`.

With `AlarmEn` set on the step tag, the emulator latches `AlarmHigh` at
or above `LimitHigh`, and `AlarmLow` at departure below `LimitLow`.
A zero limit disables its comparison. Each limit can use a saved DINT tag
value or an exported ST expression. The emulator samples the high
expression while the step is active and the low expression at departure.
Clear a latched flag by writing it false. An ongoing high-limit violation
can set it again on the next scan.
[Rockwell step alarm properties](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-02/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/define-the-steps-of-an-sfc-process/connect-steps/step-properties---general.html)

### Simultaneous paths and monitor

Simultaneous paths run through independent sequences with per-step timing.
The chart checks the shared transition only after the final step of every
path has run. If that transition is false, the final steps keep running.
If it is true, the paths leave together. A lane can contain another
simultaneous group with its own convergence. The inner group rejoins
into its owning lane and any other lanes keep running. In CurrentActive,
each outer convergence checks the position at the beginning of the invocation,
so an inner join cannot complete an outer group in the same invocation.
A lane may use selection branches, nested groups and loops. Each lane in a
group with a shared convergence has a single entry and one final step wired
to that convergence. Every step must have a route to its lane's ending.
Each lane keeps a single entry even when it contains a selection convergence.
The emulator also accepts a lane that can select a Stop or a nested
terminal split as an alternative to reaching its wired final step. In
that case the other lanes continue scanning. The shared transition still
requires all the wired final steps, so it cannot release from a Stop.
[Rockwell simultaneous branch execution](https://www.rockwellautomation.com/en-nl/docs/studio-5000-logix-designer/37-00/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/define-the-steps-of-an-sfc-process/connect-steps.html) ·
[Rockwell Stop in a simultaneous branch](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/define-the-steps-of-an-sfc-process/end-an-sfc.html)

A split can end in independent Stops, including a split inside another lane.
Each lane can choose among its own Stop elements or lead into another
terminal split. A stopped lane leaves its `SFC_STOP.X` set while sibling
lanes keep scanning. Stored actions still run after all lanes stop.
Use `SFR` to restart the chart and clear the Stop positions.
[Rockwell Stop behavior](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=46)

Choose **SFC parallel stops lab**. Set `StartRequest` and step twice.
Both paths run the same non-stored Boolean action, `PathsRunning`.
Set `FastDoneRequest` and step. The monitor shows `FastComplete` as
**Stopped** and `SlowPath` as **Active**. `PathsRunning.Q` stays on and
`PathsRunning.Count` stays at 1. Set `SlowDoneRequest` and step to turn
the shared action off.

The emulator combines the `A` and `Q` status of all occurrences of the
same non-stored Boolean action tag within one chart, including final scans
under Programmatic Reset. `Count` tracks activations of the shared tag.
[Rockwell Boolean actions](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=26)

In **SFC nested stops lab**, set `StartRequest` and step twice to activate
`FastPath`, `InspectPath`, and `SlowPath`. Set `FastDoneRequest`, then
`InspectDoneRequest`, stepping after each. The two inner paths reach their
Stops while `SlowScans` keeps counting on the outer sibling. Set
`SlowDoneRequest` and step to stop the third path. Clear `StartRequest`,
set `ResetRequest`, and step to return to `Waiting` and clear all three
Stop flags.

The Logic Monitor shows `Count` on Steps and Stops with the DINT member in
their backing tags. Each entry increments it once, and the counter rolls
from 2,147,483,647 to zero. A Step's optional `TMax` records the longest
completed activation in milliseconds. In this lab, each Stop count stays
at 1 while the chart waits there. Returning to `Waiting` through `SFR`
increments its count and retains the previous maximums and Stop counts.
Program-to-Run clears these diagnostics with **Restart at Initial Step**.
**MostRecent** retains them and does not count the resumed Step or Stop again.
[Rockwell SFC diagnostics](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=18) ·
[Rockwell Step timer maximum](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/studio-5000-logix-designer/sequential-function-chart-editor/define-the-steps-of-an-sfc-process/connect-steps/step-properties---general.html)

Use decorated backing tags with fixed addresses. Array elements accept plain,
typed decimal, and radix literal subscripts. Aliases must resolve to a fixed
address so successive scans update the same chart state record.
The monitor displays the exported operand and reads live status fields from
the resolved backing record.
The runtime updates `X`, `FS`, `T` and `DN` on
steps, using the tag or computed `PRE`. It updates `A` and `Q` on actions,
`X` on Stop, and optional scalar BOOL result tags that transitions may share
within the same chart. A failed scan rolls back
the position and tag writes along with other scan changes. The Logic Monitor
shows active steps or Stop, highlights active stored and pulse actions and lists selection
transitions in priority order.

General postscan for other instructions, SFR targets within simultaneous paths,
native binary layouts, and other scan modes are outside this initial profile. Native acceptance remains
unverified. [Rockwell SFC programming manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf) ·
[Rockwell L5X chart format](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=256)

### Packed status words

With a decorated `Status` DINT on an `SFC_STEP`, `SFC_ACTION`, or
`SFC_STOP`, the named flags and the corresponding `Status` bits share
storage. For example, `DelayedAction.Q` and `DelayedAction.Status.30`
read the same bit. Writing a named flag preserves the other bits. An
export that supplies both the word and individual flags must agree on
their saved values. Backing tags exported with individual BOOL members
can still be used, including in the same chart as packed tags.

Open **SFC pause lab** and advance at 10 ms per scan. `StepStatusInAction`
samples `TimingWindow.Status` in the ST action, including the first-scan
bit. The ladder coil `DelayedReady` follows bit 30 of `DelayedAction.Status`
after the action's 30 ms delay. When the chart reaches Stop, `Complete.X`
and `Complete.Status.31` turn on. Bit 31 is the sign bit of the DINT.
`PauseTimer` remains an independent exported BOOL. The `OV` alias can be
read and written, while step timer rollover is outside the simulated profile.
[Rockwell SFC status member tables](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf#page=18)
