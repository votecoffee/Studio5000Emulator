# Studio5000Emulator

<img src="docs/media/logixlab-logo.svg" width="72" height="72" align="right" alt="LogixLab logo">

**[Download LogixLab for Windows](https://github.com/votecoffee/Studio5000Emulator/releases/latest/download/LogixLab.exe)**
(x64 portable executable) · [Release notes and SHA-256 checksum](https://github.com/votecoffee/Studio5000Emulator/releases/latest)

An experimental offline Logix v35 emulator with a browser UI and local EtherNet/IP endpoint.

Execute supported ladder, Structured Text, FBD and SFC logic, inspect scan
traces and connect external device simulators. The app and executable use the
name **LogixLab**.

![LogixLab running the ConveyorDemo ladder logic with the motor output on and five parts counted in Tag Watch](docs/media/logixlab-screenshot.png)

## Conveyor demo

Open the bundled project, step the conveyor startup timer, pulse the part sensor
five times, and stop the conveyor. The animation shows the ladder power flow and
tag values from the same scans.

![ConveyorDemo starts the motor, counts five part sensor pulses, and stops](docs/media/conveyor-demo.gif)

## Release highlights

Versions use `YY.MMDD.HHmmss`. The running version appears in the browser title,
page header, Windows tray and executable properties; all use the same value.

[Program parameter connections](docs/task-scheduling.md#program-parameter-connections)
pass whole values or fixed members, array elements and bits between scheduled
Programs. Ladder, Structured Text, FBD and SFC can also use
[direct Input, Output and Public references](docs/task-scheduling.md#direct-program-parameter-access).
Already-modeled module tags such as `Local:2:O` and `RemoteRack:4:I.Data.3`
can connect to Program parameters.
Queued Device I/O changes to a Running module input can also
[release a configured Event task](docs/event-tasks.md#simulated-module-input-changes).
Ladder and Structured Text IOT can
[capture configured produced tags](docs/device-io.md#produced-tag-event-captures)
in the Device I/O feed.
A peer simulator can [deliver a whole Consumed tag](docs/device-io.md#deliver-a-consumed-tag)
and request its Event task.
The [local peer relay](docs/device-io.md#relay-between-two-logixlab-sessions)
connects a Produced tag to a Consumed tag in a second LogixLab session.
It can send cyclic data at the receiver's configured RPI alongside IOT notifications.
Program connections support fixed controller alias chains, including through Public parameters,
as well as scalar Input and Output aliases.
Project validation checks same-usage scalar Program aliases for overlapping Local storage, even without connections.
A direct read of a scalar Output alias sees its last completed value. Scalar
aliases also support wide integers and exact time/date values.
Outputs from the same Program must publish to distinct storage. If a publication overlaps another
Output's backing address, the emulator captures the affected source before publishing.
Input refreshes also capture sources that another refresh could overwrite.
During Event preemption, Inputs wired to Public aliases sample live values
even when an Output alias to the same storage still publishes its prior value.
InOut bindings can reference controller tags, Public parameters, and
Program Inputs. Read-only InOuts can also receive a Program's last completed
Output. Ladder, Structured Text, FBD and SFC use the same storage.

Scan rollback and change history track isolated scalar writes and record
replacements without copying their entire containing tag, including records
whose members were written earlier in the same scan.

**Development focus: core execution across ladder, Structured Text, FBD and SFC.**
Prioritize the major language gaps and mixed-language projects before finer
implementation details. Full emulation remains ahead of further Studio 5000
connectivity work.
The current model has 118 built-in ladder instruction entries, a bounded
Structured Text subset, multi-sheet FBD signal graphs with feedback and typed subroutine transfers, and SFC execution
with sequences, default and user-defined selection priorities, shared BOOL
transition result tags, nested simultaneous
paths, and stored, pulse and timed actions. Arithmetic, comparisons and bit operations use
[shared calculations across languages](docs/execution-model.md#shared-arithmetic-and-routine-execution).
Direct Structured Text copies between REAL and LREAL preserve stored NaN and
signed infinity.
[Direct REAL and LREAL comparisons](docs/numeric-comparisons.md#structured-text-and-sfc-comparisons)
handle NaN and signed infinity in ladder, Structured Text and SFC.
SFC backing tags can use fixed typed array indices such as `StepStates[16#1U]`.
`SFR` can target the same step through an equivalent literal index or a fixed alias.
Stored SFC actions and their `R` actions can also refer to the same record
through different fixed aliases.
The chart monitor follows fixed backing addresses for live timers, alarms,
counts, and action state while displaying the authored operands.
SFC action indicators also show values through fixed aliases.
Direct Structured Text assignments of these values to integers report both
declared types and roll back the scan.
An integer assignment of `TRN(tag)` or `TRUNC(tag)` also identifies the
truncation function when the source is nonfinite.
[ISNAN and ISINF](docs/numeric-comparisons.md#isnan-and-isinf-in-cmp-and-fsc-expressions)
also work as Boolean operands in Ladder CMP and FSC expressions.
[Structured Text string assignments](docs/string-operations.md#structured-text-assignments-between-string-types)
can copy active text between string types with different capacities.
[Boolean conditions](docs/execution-model.md#mixed-numeric-comparisons-in-boolean-conditions)
can combine integer masks, exact LINT comparisons and floating-point comparisons in Structured Text and SFC.
[Ladder CMP and FSC](docs/numeric-comparisons.md#mixed-numeric-conditions) also preserve the types of independent comparisons.
[Floating math functions](docs/wide-st.md#floating-math-functions-with-integer-inputs)
such as `LOG` accept wide integer inputs in Structured Text and SFC.
[`TRUNC`](docs/wide-st.md#integer-truncation) preserves wide integer values in both languages.
[Structured Text CASE](docs/st-case-selection.md#execution-and-faults) can route a stored NaN or infinity to ELSE.
[Incremental FAL and FSC](docs/file-incremental.md#resume-an-enabled-saved-control)
can resume from a clean saved in-progress CONTROL after a new rung edge.
[Saved FSC matches](docs/file-incremental.md#resume-a-saved-fsc-match) retain their position until the inhibit is cleared and a new edge occurs.
A file operation saved after rearming can take its next step on the first true scan.
[Time and date comparisons](docs/time-date-conditions.md#structured-text-time-and-date-comparisons)
can share Ladder CMP and FSC expressions, Structured Text conditions and SFC transitions with numeric comparisons.
[HMI Button Control](docs/hmi-button.md) runs in ladder, Structured Text and FBD using a simulated button state.
[Digital and analog alarms](docs/ladder-alarm.md#structured-text-and-function-block-diagram)
share their alarm logic across ladder, Structured Text and FBD.
[Tag-based alarm lab](docs/tag-based-alarms.md) shows discrete, level,
deviation, and [rate-of-change alarms](docs/tag-based-alarms.md#rate-of-change-conditions)
from L5X, with ASO commands from ladder and ST and [configurable timed shelving](docs/tag-based-alarms.md#timed-shelving) in Coverage.
[Operator controls in Coverage](docs/tag-based-alarms.md#operate-an-individual-alarm-from-coverage)
act on one alarm at a time, and [recent alarm events](docs/tag-based-alarms.md#review-recent-alarm-events)
show state changes and diagnostic faults, with the sampled input, severity, and associated tag values.
Saved alarm messages, classes, and groups appear in Coverage and JSON exports.
Recent events fill supported message variables from their recorded values.
[UDT and Add-On Instruction instances](docs/tag-based-alarms.md#inherited-definitions)
can inherit these alarms as scalar tags, array elements, or
[nested records](docs/tag-based-alarms.md#alarms-on-nested-records).
Each instance keeps its own settings and runtime state.
[ASO inside Add-On Instructions](docs/tag-based-alarms.md#aso-inside-add-on-instructions)
uses the calling instance's alarm set and local edge state.
[Alarm status and counts](docs/tag-based-alarms.md#read-alarm-state-from-logic)
are available to ladder and Structured Text from the last completed evaluation.
Structured Text and SFC transitions accept a single operator with an alarm operand.
[Function Block Diagram](docs/tag-based-alarms.md#wire-alarms-in-function-block-diagram)
can wire alarm status, settings, and program commands.
[Alarm timestamps](docs/tag-based-alarms.md#read-alarm-timestamps)
record detection, acknowledgment, return to normal, count reset, and shelving.
[Alarm diagnostics](docs/tag-based-alarms.md#diagnose-alarm-inputs-and-settings)
report bad input quality and invalid configuration in Coverage and PLC logic.
[Alarm sets](docs/tag-based-alarms.md#read-the-highest-severity-alarm)
report the highest-severity active alarm's name and type to ladder and Structured Text.
[Alarm tuning from logic](docs/tag-based-alarms.md#tune-an-alarm-from-logic)
updates an alarm's limit, deadband, delays, acknowledgment requirement, latching, or digital trip value.
[Program command bits](docs/tag-based-alarms.md#command-an-individual-alarm)
let ladder and Structured Text acknowledge, reset, or inhibit an individual alarm.
**PLC language lab** runs all four languages in one scheduled program.
[**Multi-sheet FBD lab**](docs/function-blocks.md#read-and-write-a-tag-in-one-invocation)
shows IRefs reading a tag's previous value while an ORef publishes its new value.
Sheet 2 includes an attached note and a free-standing note.
Its third sheet demonstrates [exact time and date transfers](docs/function-blocks.md#time-and-date-wires).
Sheet 4 shows [numeric wire conversion](docs/function-blocks.md#numeric-wire-conversions),
including integer widening, zero extension at a bitwise input, and rounding a REAL signal to DINT.
Change `LookupIndex` to pick the REAL offset and `OutputIndex` to pick
which element of `RoundedBySlot` receives the result.
Floating-point output references preserve NaN and signed infinity across REAL and LREAL tags.
[**FBD feedback lab**](docs/function-blocks.md#feedback-lab) shows a tagless
function and a scalar input reference both reading a block's previous output.
The coverage report identifies multi-block loops with every wire marked as feedback.
[**FBD function lab**](docs/function-blocks.md#tagless-function-lab)
chains arithmetic and comparison functions and increments and compares 64-bit counts.
[**FBD logic function lab**](docs/function-blocks.md#tagless-logic-function-lab)
combines a status mask, numeric limits and an inhibit with tagless gates and demonstrates a 64-bit mask.
Tagless AND, OR, XOR and NOT also accept REAL and LREAL inputs.
[**FBD advanced function lab**](docs/function-blocks.md#tagless-advanced-function-lab)
shows angle conversion, sine, truncation, and an exact ULINT power feeding a square root.
[**FBD wired subroutine lab**](docs/function-blocks.md#wired-subroutine-parameters)
passes a value through JSR, SBR, a function and RET using diagram wires.
JSR, SBR and RET wires support indexed scalar array elements.
FBD JSR and RET input wires use checked numeric and exact time/date
conversions before the subroutine transfer. FBD SBR and JSR output pins
can also publish exact time/date conversions to output references. Floating-
point JSR, RET, and AOI wires preserve stored NaN and signed infinity. A
nonfinite value sent to an integer faults with the wire and destination type.
FBD `TRN` and `TRN_F` report the source pin and both types when rejecting
NaN or infinity.
Wired parameters, writable AOI InOut bindings, and output references can
write distinct elements of the same array.
Input references sample parameter tags before JSR or RET wires update them.
Feedback wires can feed JSR enable and parameter inputs and wired RET sources.
[**FBD AOI lab**](docs/function-blocks.md#add-on-instruction-lab)
wires an FBD-defined Add-On Instruction that calls a Structured Text AOI and
updates a shared tag through `InOut`. The FBD body also reads and writes
an indexed local array. FBD calls in programs and AOI bodies can also bind an
`InOut` to a selected scalar array element. Output references and writable
`InOut` arguments can share an array with distinct fixed or indexed destinations.
`PreviousSharedTotal` shows the value sampled before the AOI updates `SharedTotal`.
Numeric AOI pin wires use the same conversions as built-in FBD blocks.
**Parallel SFC lab** shows
two active paths rejoining at a shared transition. Set `RepeatRequest`
to jump back to the same split after convergence. Check **Enable simulation
SFC forces** to hold one path at the split. **Nested SFC lab** shows an
inner split and rejoin while the outer sibling lane continues. **SFC chained
groups lab** shows an inner convergence choosing whether to start a second
split in the same lane.
**Parallel choice
SFC lab** shows a lane retrying or stopping while its sibling runs.
**Stored SFC action lab** shows
actions continuing across steps until a reset and displays live action indicator tags.
**Stored timed SFC lab** shows
delays and time limits crossing step boundaries. The Logic Monitor shows how
many times each action activated. **SFC preset expression lab**
shows step and action timers recalculating their presets from live tags.
**SFC subroutine call lab** shows an action passing parameters to Structured
Text and running FBD and ladder routines in the same scan.
[**SFC parameter lab**](docs/sequential-function-charts.md#parameters-on-a-called-chart)
shows an FBD caller passing values to a chart and receiving its count and completion flag.
Called charts can also receive inputs into indexed array elements and return indexed values.
**SFC transition call lab** uses [EOT from ladder and Structured Text](docs/sequential-function-charts.md#subroutine-calls-from-transitions)
to decide when the chart advances.
**SFC pause lab** shows ladder pausing a chart, Structured Text resuming it,
and `GSV` reading both states. Set `PauseTimer` on the step or delayed action
to hold its timer during the pause. The lab also shows ladder and ST reading
the [packed SFC status](docs/sequential-function-charts.md#packed-status-words).
**SFC priority lab** shows how saved transition forces affect branch selection
when simulation forces are enabled. Use **Apply force change** in the Logic
Monitor to install or remove a simulation override.
**SFC join choice lab** shows two branches rejoining before choosing whether
to repeat or stop.
Use **Queue Step Through** in the Logic Monitor to override an eligible
transition or release one held path on the next chart scan.
Saved [SFC text boxes and attachments](docs/sequential-function-charts.md#chart-comments) appear in the Logic Monitor. Same-type copies preserve omitted bytes and length.

**SFC reset lab** resets a chart to its initial step, a named step or a Stop,
and shows the pending reset target while paused.
**SFC last-scan lab** shows continuing scans and runs the step's cleanup logic
when `FinishRequest` fires a transition or `ResetToStop` requests an `SFR` reset.
Imported SFC transitions and [computed timer expressions](docs/sequential-function-charts.md#computed-timer-presets)
accept Structured Text comments and multiline expressions.
**SFC automatic reset lab** clears non-retentive ST commands and a ladder coil
on action exit while retaining results from ladder move and math instructions.
[**SFC mixed postscan lab**](docs/sequential-function-charts.md#automatic-reset)
shows Automatic Reset clearing timer and Boolean gate enable flags while
retaining FBD math, comparison, selector, and signal-conditioning results,
including rate limiter, derivative, and moving average outputs. It also shows
a flip-flop and accumulator retaining their state and a BCD conversion
chain holding its results when the action ends. The ladder routine also
shows one-shot state surviving the exit while its downstream coil clears.
Ladder and ST array and string operations keep their results on exit.
Ladder math results and the state of queues, stacks, shift registers,
sequencers, and file operations also hold on exit. System-value access and
chart control run during normal action scans. Discrete device and pulse
blocks clear their enables and retain their last outputs. A wired PI
regulator holds its output and integral state when the action ends, and
an array-backed ramp/soak profile retains its current segment and timing.
The Function Generator runs a final interpolation using the v35 postscan rule.
Ladder PID holds its control output while its enable clears, and event triggers
run only during normal action scans.
A queued ladder message can finish after exit. Immediate-output captures
come from normal action scans.
Ladder alarms and the FBD process alarm retain their last alarm state on exit.
Ladder loops postscan their target once, clearing nonretentive outputs.
[**SFC AOI postscan lab**](docs/sequential-function-charts.md#add-on-instruction-postscan)
shows a batch AOI clearing its local state and a second AOI handling both
bound and absent InOut references when an action ends.
[**SFC nested reset lab**](docs/sequential-function-charts.md#automatic-reset-of-a-called-chart)
shows a parent chart resetting a child chart so it can run again, with Most Recent selected for Run entry.
**SFC action instruction lab** runs a timer, counter and one-shot directly in an
ST action and shows their enable status clearing at step exit.
**SFC until-false lab** crosses two true transitions in one scan and waits
at the next false condition.
**SFC step alarm lab** flags a step that runs too long and one that ends
before its minimum time.
**SFC parallel stops lab** shows a shared Boolean action staying on while
either parallel path is still running.
[**SFC nested stops lab**](docs/sequential-function-charts.md#simultaneous-paths-and-monitor)
shows independent Stops, activation counts, and the longest completed Step time.
[Run the language labs](docs/sequential-function-charts.md).
See the [comprehensive capability checklist](docs/emulation-coverage.md),
[instruction inventory](docs/emulation-instructions.md),
[222-entry predefined type inventory](docs/predefined-data-types.md) and
[roadmap](docs/roadmap.md).

Existing native SDK connection, transfer and routine-edit profiles remain
experimental and preserved. Their acceptance does not establish full runtime
emulation or general Studio GUI compatibility. Detailed prior results are in
[native compatibility checkpoints](docs/native-compatibility-checkpoints.md)
and [connectivity history](docs/connectivity-history.md).
Development is maintained on `main`.

**Edit draft** on an ordinary ladder routine lets you insert and move
instructions on the wires, resize branches, edit operands, and manage branch legs.
The Insert menu uses the emulator's ladder instruction catalog and includes
Add-On Instructions defined in the loaded project.
Add, duplicate, move, or delete rungs and edit their comments.
Copy and paste rungs between editable ladder routines in the same project.
Undo and redo cover each draft change.
Save and reopen draft JSON against the original project and routine.
Use **Review changes** to compare draft rungs with the loaded routine.
Use **Validate draft** to check your changes. In Program mode, **Apply draft**
replaces the loaded routine in memory, including supported AOI calls.
**Save edited L5X** downloads a separate working copy with the original tag
initial values. [Ladder draft guide](docs/logic-viewer.md#offline-ladder-drafts)

**Appliance startup recovery** now handles a timed-out VMware guest-address
query through the existing MAC-matched DHCP and pinned SSH fallback. Startup
keeps its bounded retry window and version checks; see
[appliance startup](docs/vmware-appliance.md).

**Ladder time and date tags** support exact ADD/SUB, moves, comparisons and raw
LINT timestamp bridges for DT microseconds and LDT nanoseconds. In **Data Lab**,
enable `TimeDateDemo` for duration arithmetic, or set `MicrosecondIndex=1` and
enable `MicrosecondBridge` for an exact legacy timestamp round trip.
[Direct ladder comparisons](docs/time-date-storage.md#direct-comparisons-with-omitted-values)
can resolve some omitted operands through their address, range or tick precision.
[Temporal MOV](docs/time-date-storage.md#ladder-mov-with-an-omitted-source)
can carry an omitted source through exact same-type and widening moves.
[Temporal subtraction](docs/time-date-storage.md#exact-time-arithmetic) yields
zero when both operands select the same omitted duration or timestamp.

[Structured Text time and date assignments](docs/time-date-storage.md#structured-text-time-and-date-assignments)
copy scalar tags or typed literals within the duration or timestamp family at exact destination precision.
[Structured Text comparisons](docs/time-date-conditions.md#structured-text-time-and-date-comparisons)
use exact ordering in Boolean assignments and conditions.
[Structured Text time and date arithmetic](docs/time-date-conditions.md#structured-text-time-and-date-arithmetic)
supports one addition or subtraction with exact destination ticks.

**Literal ladder CONTROL settings** initialize LEN/POS when importing supported
shifts, queues, sequencers, statistics and file operations. **Control lab**
demonstrates a bit shift and FIFO with values supplied by the rung.
[CONTROL initialization](docs/control-operations.md#literal-len-and-pos-on-import)

**Literal ladder timer and counter presets** seed PRE/ACC when loading an L5X
project. Decimal, binary, octal, and hexadecimal DINT literals can seed
direct or statically aliased records. In **Timer lab**, enable
`LiteralPresets` to exercise the initialized timer and counter. See [literal presets on import](docs/ladder-timers.md#literal-presets-on-import).

**Wide integer SQR and XPY** preserve exact input values through calculation.
In **Integer lab**, enable `ExactRootPowerEnabled` and step. See
[wide integer roots and powers](docs/math-operations.md#wide-integer-roots-and-powers).

**REAL inputs** can write LINT and unsigned integer results in nineteen ladder
math forms. In **Integer lab**, enable `RealIntegerEnabled` and step. See
[REAL math with integer results](docs/real-destination-math.md#wide-and-unsigned-integer-results).

**LREAL inputs** select binary64 calculation in nineteen ladder math forms
with REAL or integer results. In **Wide expression lab**, enable
`Binary64ResultEnabled` and step. See [REAL and integer results](docs/lreal-math-literals.md#real-and-integer-results).

**Signed DINT radix words** now work in ladder arithmetic and comparisons:
`16#FFFFFFFF` means -1, while `16#0000FFFF` remains 65535. In **Wide expression
lab**, set `DintRadixIndex=1`, enable `DintRadixEnabled` and step. See
[full DINT words](docs/typed-integer-operands.md#unsuffixed-dint-radix-words).

**TimeSynchronize GSV reads** now expose software UTC microseconds and
nanoseconds to ladder and ST, including DT/LDT tags. ReadSyncStatus also reads
configured enable/priorities, synchronization status and the PTP port count.
See [status and settings](docs/gsv-configuration.md#timesynchronize-status-and-settings). In **System lab**, set
`SyncIndex=1`, enable `ReadSyncClock` and step. See
[clock reads](docs/wall-clock-gsv.md#timesynchronize-clock-reads).

**Controller UTC setting** supports SSV WallClockTime CurrentValue, DateTime,
and UTC-qualified LocalDateTime and CSTOffset. Changes commit with the scan,
and later clock reads in the same scan use the pending value. In **System lab**, set
SetClock to apply ClockSetpoint once. See [controller clock setting](docs/wall-clock-set.md).

**Typed integer expressions** now accept binary/octal/hexadecimal L/U/UL
constants in CPT, CMP, FAL and FSC, with exact integer values and existing
type checks. See [radix expressions](docs/ladder-wide-expressions.md#typed-radix-expressions).

**Typed conversion constants** work in FRD, TOD and TRN. Ladder FRD/TOD also accept
[binary/octal/hexadecimal L/U/UL sources](docs/numeric-conversions.md#typed-radix-bcd-sources)
and [grouped DINT source words](docs/numeric-conversions.md#grouped-dint-source-words). In **Conversion lab**,
enable `ImmediateConversions` and step to see a 16-digit BCD round trip and
compare REAL and LREAL truncation. See [BCD conversions](docs/numeric-conversions.md#typed-source-immediates)
and [LREAL truncation](docs/lreal-truncate.md).

**Typed bit patterns** now work in AND, OR, XOR, NOT and MEQ. Decimal and
[binary/octal/hexadecimal L/U/UL](docs/typed-bitwise-operands.md#typed-radix-masks)
constants retain their declared widths when combined with integer tags and
legacy patterns; see [typed bitwise operands](docs/typed-bitwise-operands.md).

**Typed integer arithmetic and comparisons** now accept decimal and
[binary/octal/hexadecimal L/U/UL](docs/typed-integer-operands.md#typed-radix-integer-operands) constants
under the existing range-preserving integer rules, with exact division and
ordering beyond floating precision. See [integer operands](docs/typed-integer-operands.md).

**Typed integers in REAL ladder operations** now work across nineteen math forms
and seven comparisons, using declared integer ranges and existing float32
conversion. See [REAL integer constants](docs/real-integer-literals.md).

**Mixed REAL ladder expressions** now accept wide integer tags and typed
decimal/radix constants in CPT, CMP, FAL and FSC, with float32 intermediates
and existing file progress/retry rules. Try MixedRealEnabled in **Wide expression
lab**; see [REAL expressions](docs/real-expressions.md). Math functions such as
SIN, LOG and RAD also select REAL without a floating operand. Enable
FunctionRealEnabled with FunctionRealIndex=1 for integer-input examples.
[REAL CPT results into SINT or INT](docs/real-expressions.md#cpt-into-sint-or-int)
round at the final store and raise `S:V` on narrowing.
Selected REAL/LREAL CMP and FSC also combine numeric and STRING/user-string
relations. Try StringNumericEnabled with StringNumericIndex=1; see
[mixed string conditions](docs/real-expressions.md#string-conditions-alongside-numeric-math).
[Direct FSC comparisons](docs/file-search.md#nan-and-infinity-in-direct-comparisons)
use the ladder CMP rules for NaN and signed infinity at each reached row.
[Exact integer/string conditions](docs/ladder-wide-expressions.md#string-conditions-with-exact-integer-math)
add the same composition to integer CMP/FSC while preserving values above 2^53.
Try IntegerStringEnabled with IntegerStringIndex=1 in **Wide expression lab**.
[Time/date conditions](docs/time-date-conditions.md) also add exact temporal tag
relations to CMP/FSC, including BOOL and string checks. Direct temporal
operands use the declared range and tick precision when a value is omitted.
[Legacy LINT timestamps](docs/time-date-conditions.md#comparing-legacy-lint-timestamps)
are accepted when a time/date operand selects a temporal CMP or FSC condition.
[Structured Text](docs/time-date-conditions.md#legacy-lint-timestamps-in-structured-text)
can read, write and compare legacy LINT timestamps in temporal expressions.
[Unary duration signs](docs/time-date-conditions.md#unary-duration-signs-in-structured-text)
support exact positive and negative duration assignments in Structured Text.
[Structured Text CASE](docs/st-case-selection.md#omitted-integer-selectors)
can select a branch for an omitted integer when its entire range leads to the same branch.
[Arithmetic comparisons](docs/time-date-conditions.md#comparing-arithmetic-expressions-with-omitted-operands)
can also resolve when every possible time value gives the same answer.
Try TemporalEnabled
with TemporalIndex=1 in the same sample.
[Typed time/date thresholds](docs/time-date-conditions.md#typed-thresholds-and-dates)
now work directly in CMP/FSC, including UTC offsets and constant-only conditions.
Try TimeLiteralEnabled with TimeLiteralIndex=1.
[Temporal arithmetic](docs/time-date-conditions.md#temporal-arithmetic-and-results)
adds elapsed-time and future-timestamp expressions across CPT/CMP/FAL/FSC.
[CPT and FAL](docs/time-date-conditions.md#legacy-lint-timestamp-sources) accept
legacy LINT timestamp sources and can write timestamp results directly to LINT.
Direct time/date copies in CPT, FAL and ST can carry omitted values through
exact same-type and widening conversions.
A [single temporal addition or subtraction](docs/time-date-conditions.md#one-addition-or-subtraction-with-an-omitted-operand)
can also carry one or both omitted operands when every possible result fits exactly.
[Nested CPT and FAL calculations](docs/time-date-conditions.md#nested-arithmetic-with-omitted-operands)
can carry omissions when every intermediate fits its range and the final
result fits the destination's precision. A missing value can cancel out
when repeated references resolve to the same cell.
Try TemporalMathEnabled with TemporalMathIndex=1, including exact result conversions.
The six direct ladder relations also compare [legacy LINT timestamps](docs/time-date-storage.md#comparing-legacy-lint-timestamps)
with DT or LDT using exact nanoseconds.
Ladder [ADD and SUB](docs/time-date-storage.md#legacy-lint-source-tags)
accept those legacy timestamps as sources and can write timestamp results
directly to LINT.
[Temporal ADD and SUB](docs/time-date-storage.md#arithmetic-with-an-omitted-source)
also carry omitted time/date values through operations whose entire result
range fits the destination exactly.
[Checked integer math](docs/scalar-math.md#checked-integer-input-conversions) now
accepts narrower or mixed-signedness results when inputs and results fit exactly.
Try CheckedMathEnabled with CheckedMathIndex=1 in **Integer lab**.

**Floating comparison constants** now select REAL across six ladder relations
and LIM, including constant-only calls and mixed integer tags. Try
RealCmpEnabled in **Wide expression lab**; see [REAL comparison constants](docs/real-comparison-literals.md).

**Narrow integer math results** now share the REAL calculation profile: a REAL
input or floating constant selects float32 math, then nearest-even conversion
to SINT, INT or DINT with range checks. Try NarrowRealEnabled in **Integer lab**;
see [narrow REAL results](docs/real-narrow-results.md).

**REAL radix sources** now work in nineteen ladder math forms and REAL-tag
comparisons/LIM, with declared sign/width before float32 rounding. Try
RealRadixEnabled in **Wide expression lab**; see [REAL radix math](docs/real-radix-math.md).

**LREAL comparison constants** now include binary, octal and hexadecimal integer
thresholds with declared signed widths across six relations and LIM. An LREAL
tag or floating L/l constant selects binary64, with declared source precision
and inclusive/reversed limits; see [comparison constants](docs/lreal-comparison-literals.md).

**LREAL ladder math constants** now work across nineteen arithmetic, power,
root, logarithm, angle and trigonometric instructions. Decimal typed integers
and floating L/l constants preserve their source precision; see
[LREAL math constants](docs/lreal-math-literals.md).

**Radix MOV constants** now interpret binary, octal and hexadecimal values as
32-bit DINT patterns when unsuffixed; attached L/U/UL selects LINT, UDINT or
ULINT widths. Short patterns are zero filled, signed top bits are interpreted,
and the ladder viewer retains exact values. See [radix moves](docs/radix-mov-literals.md).

**Typed MOV constants** now support decimal L/U/UL integers and finite LREAL
floating constants, with declared source precision and existing numeric conversion.
The viewer preserves typed constants and exact integer digits. LINT and ULINT
sources [round directly to REAL](docs/numeric-storage.md). The same rounding
applies to [REAL arithmetic](docs/real-destination-math.md) and [REAL comparisons](docs/mixed-real-comparisons.md).
See [typed MOV constants](docs/typed-mov-literals.md).

**Wide integer constants in file expressions** now work in FAL transforms and
FSC searches with matching LINT/UDINT/ULINT operands, exact values and existing
ALL/numeric/INC progress. See [file integer constants](docs/file-integer-literals.md).

**Typed integer constants in LREAL expressions** now use checked L/U/UL values
with binary64 calculation and final numeric conversion. Wide expression lab
contrasts rounded floating results with exact integer results; see
[typed constants and LREAL](docs/lreal-integer-literals.md).

**Wide integer constants** now work in matching-type ladder CPT/CMP: decimal
L/U/UL suffixes retain full integer precision and checked ranges. Wide expression
lab adds exact constants, comparisons and recovery examples; see
[ladder integer constants](docs/ladder-integer-literals.md).

**LREAL expressions** now execute in ladder CPT/CMP with finite binary64
arithmetic, mixed numeric tags, [checked integer/REAL results](docs/lreal-results.md)
and copied AOI parameters. [Typed AOI input constants](docs/aoi-constants.md)
now preserve decimal and binary/octal/hexadecimal L/U/UL values, plus finite
LREAL inputs; choose **AOI constants lab** to try them.
For a Type 4 Code 20 [array fault inside a ladder AOI](docs/controller-handlers.md#recover-a-nested-ladder-aoi-array-fault),
the handler can clear faults from common ladder instructions and resume after
the outermost AOI. This includes output coils, one-shots, timers, counters,
data transition, array sizing, numeric conversions, standalone math, strings,
array statistics, sorting, file arithmetic, file search, FIFO/LIFO queues,
bit shifts, sequencers, bit diagnostics, supported GSV/SSV forms, PID and alarms.
An out-of-range argument at a reached ladder AOI call can also invoke the
handler before the callee starts. An Input copy fault restores earlier
copies and the prior bindings. An Output copy fault reverses that call's
Output copies after the body runs. Recovery also covers faults inside
ladder EnableInFalse routines and preserves false rung-out.
Nested ladder AOI timers also support Type 4 Code 34 recovery for
negative PRE or ACC on a timing rung.
Nested FAL, FSC, SRT and STD support Type 4 Code 21 recovery for
negative CONTROL.LEN or CONTROL.POS.
Ladder prescan skips the rest of an AOI after an eligible array fault
during parameter transfer or an authored Prescan routine.
[AOI prescan](docs/controller-handlers.md#recover-a-nested-ladder-aoi-array-fault)
also skips an invocation if an omitted parameter index prevents binding
or interrupts a later Input or Output copy, including AOIs called from an
authored ladder Prescan routine. Moves, copies, fills, bit transfers,
comparisons including ISNAN and ISINF, contacts, coils, one-shots, scalar
arithmetic, bitwise operations,
CPT, standalone math, numeric conversions, SIZE, TRN, supported ASCII string
instructions, timers, counters, RES, bit shifts, FIFO/LIFO operations,
sequencers, array statistics, SRT, FAL, FSC, FBC, DDT and DTR can also skip
the rest of the AOI invocation when an omitted array or packed-bit index
prevents selection.
FBC and DDT check indirect CONTROL overlap during the AOI call, including
records selected by the caller through an alias. Prescan leaves both controls
untouched if the current selections coincide.
[GSV and SSV](docs/controller-handlers.md#recover-gsv-and-ssv-array-faults)
also skip the rest of the authored ladder AOI invocation on an omitted
operand index. WallClockTime settings commit when prescan succeeds.
[PID](docs/ladder-pid.md) preserves its record, output and solver history when
an omitted index interrupts an authored prescan call.
[ALMD and ALMA](docs/ladder-alarm.md#ladder-alarms-in-add-on-instructions)
preserve the alarm record, pending commands and earlier samples on the same path.
[FBD AOIs](docs/function-blocks.md#add-on-instruction-lab) can read and write
fixed SINT, INT and DINT bits and read exact wide integer literals.
[FBD AOI wires](docs/function-blocks.md#time-and-date-wires) carry and convert
time and date values through nested AOIs. Named FBD AOI InOut bindings can
also pass fixed or indexed time and date cells of the declared type.
[Ladder and ST AOI parameters](docs/aoi-constants.md#numeric-output-conversions)
can forward stored NaN and signed infinity. Copied numeric Input tags and
Outputs support checked conversions across signed and unsigned integers,
REAL and LREAL.
[Time and date AOI parameters](docs/aoi-constants.md#time-and-date-parameters)
support exact precision changes and LINT date-tick transfers in ladder and
Structured Text.
Enable `RunTimeExample` in **AOI Constants Lab** to step through an exact
timestamp update with a duration passed by reference.
[Grouped DINT words](docs/aoi-constants.md#grouped-dint-inputs) also work for
required scalar Inputs in ladder and Structured Text.
[Constant InOut parameters](docs/aoi-constants.md#constant-inout-parameters)
give AOI logic read-only access to referenced caller data. Inside a Structured Text FOR loop, a constant InOut can read the counter.
[Nullable AOI InOut parameters](docs/aoi-constants.md#tag-backed-can-be-null-parameters)
accept a matching tag or literal `0`. Ladder `XRP` and `XRN` guard accesses based
on whether the caller supplied a reference. Supported ladder instructions,
including queues, sequencers, string operations, array statistics, file/bit
diagnostics, PID, ladder alarms and MSG, report reached null operands through
[Type 4 Code 95 fault recovery](docs/controller-handlers.md#recover-a-null-aoi-inout-access).
[One-dimensional InOut arrays](docs/aoi-constants.md#one-dimensional-inout-arrays)
can bind larger same-type arrays and read their actual length with SIZE.
[Scalar string InOut bindings](docs/size-truncate.md#direct-string-capacity)
report the string capacity when SIZE runs inside the AOI.
AOI binding checks inspect instance and InOut shape without copying their tags.
[False ladder AOI calls](docs/aoi-constants.md#false-ladder-calls) can copy
required inputs while leaving unused output and InOut indices unevaluated.
[AOI Input and Output aliases](docs/aoi-constants.md#aliases-to-scalar-local-tags)
can share a scalar local value, including a UDT member, a fixed array element,
a TIMER, COUNTER, or CONTROL field, a fixed integer bit, or a named UDT BIT
member backed by a hidden signed or unsigned integer.
They can also expose LEN or a fixed DATA byte of a local predefined string.
[Numeric AOI outputs](docs/aoi-constants.md#numeric-output-conversions)
copy between SINT, INT, DINT, and REAL in v35 ControlLogix 5580 ladder and
Structured Text calls. A nonfinite value sent to an integer parameter faults
with the destination parameter and type in the diagnostic.
[Packed BOOL outputs](docs/aoi-constants.md#packed-bool-output-destinations)
copy directly to writable SINT, INT, and DINT bits in v35 ControlLogix 5580
ladder and Structured Text calls.
[Routine call constants](docs/indirect-routine-calls.md#typed-radix-parameters)
share the exact type contract. [Floating constants](docs/lreal-literals.md) now support
REAL defaults and explicit LREAL suffixes in CPT/CMP. Wide expression lab
adds precision and fault-recovery examples; see [LREAL expressions](docs/lreal-expressions.md).

**Integer square-root expressions** now retain narrow integer arithmetic.
Control lab contrasts integer and REAL results; see [integer roots](docs/ladder-integer-roots.md).

**Integer powers** now execute in bounded narrow CPT/CMP and FAL/FSC
expressions. Control lab includes a gated example with file search and atomic
fault recovery; see [integer expression powers](docs/ladder-integer-power.md).

The [logic viewer](docs/logic-viewer.md) includes AOI definition/instance headers,
named visible parameters, input/output roles and status indicators. Built-in
instructions have descriptive titles and named operands. Program-local tags
and AOI InOut values retain their scope, and JMP instructions link to their labels. It uses Studio-style ladder symbols, rails
and branch wiring, ST syntax coloring and FBD pin connections. Select a node
for operand details; zoom and fit the document. Ladder topology has explicit
instruction/junction nodes, typed ports and edges for a future node and wire
editor. The current monitor remains read-only.

[Scan-time GSV reads](docs/scan-time-gsv.md) expose Program and Task
LastScanTime/MaxScanTime in DINT and TIME32. A zero-source SSV clears either
measurement. **System lab** demonstrates reads and resets in ladder and ST.
[AOIs can read caller timing](docs/current-instance-gsv.md#aoi-timing-reads)
through THIS, including Task start time and interval extrema.

[Object identity GSV](docs/gsv-configuration.md#object-identity-reads) reads
Program and Routine names plus Task registry slots in ladder and ST.
**System lab** shows how Routine THIS follows a called routine. Inside an
AOI it reads the active Logic, Prescan or EnableInFalse routine name. Program
and Task THIS Name reads inside an AOI follow its scheduled caller.
[Task configuration reads inside AOIs](docs/current-instance-gsv.md#aoi-task-configuration)
also follow the caller, including live period, priority and watchdog changes.
[Task Status and OverlapCount reads](docs/current-instance-gsv.md#aoi-task-diagnostics)
expose live Event diagnostics or the serial Periodic baseline.
[AOI definition GSV](docs/gsv-configuration.md#aoi-definition-reads)
reads the name, revision, vendor, last-edit time and exported signature of a
Standard AOI. Use its definition name in Program logic or THIS inside the AOI.

[Controller source flags](docs/gsv-configuration.md#controller-source-flags)
read the project settings for producer RPI, redundancy, test-edit retention,
and firmware-update inhibition in ladder and ST.

[Controller-only Module status](docs/gsv-configuration.md#controller-only-module-status)
adds LEDStatus and ForceStatus reads in ladder and ST. DINT destinations keep
their upper word. [Named Module status](docs/gsv-configuration.md#named-module-status)
reads the Mode word and reports Inhibited or Waiting for qualified modules.
Waiting means a modeled parent or ancestor is inhibited or faulted. Ladder
and ST can set Mode with SSV and read it back in the same scan.
[IOT in ladder and Structured Text](docs/device-io.md#immediate-output-captures)
captures virtual output data for running local, named IPv4 and remote rack modules. The **Module status lab**
demonstrates these states and reads local and Ethernet routes, including
[a slot in a remote chassis](docs/gsv-configuration.md#remote-controllogix-backplane-path).
[Task-end output snapshots](docs/device-io.md#task-end-output-snapshots)
reflect the same qualified modules when the Task enables automatic output processing.
Ladder and ST can change that setting during a scan with
[`SSV Task DisableUpdateOutputs`](docs/device-io.md#changing-task-output-processing).
Use the [simulated connection input](docs/gsv-configuration.md#simulated-module-connection)
to exercise Running, Faulted, FaultCode and FaultInfo in ladder and ST.
The Device I/O tab sets the simulated input and displays the effective state.
[Ladder and Structured Text MSG](docs/ladder-message.md) run simulated data-table reads and
writes to the simulated controller over THIS, its declared local backplane
slot, or the active emulator endpoint's IPv4 address. It supports runtime
MESSAGE.Path changes and connected requests with
optional per-control caching. **Message lab** shows message status in
the ladder viewer, runtime target and index changes, exact LINT writes,
finite LREAL reads, exact unsigned and time/date transfers, multidimensional
array transfers and simulated timeouts with ladder-controlled retries.
An in-process data-table request can transfer up to 32 KiB.
Its CIP Generic Identity reads include class metadata and the virtual hardware revision and firmware build.
Ladder and Structured Text GSV and SSV can read and set the length-prefixed ConnectionPath,
setup timeout, connected packet rate and response timeout multiplier,
including through an AOI's MESSAGE InOut. A short
live ConnectionPath array window reports Type 4 Code 6 on SSV or Code 7 on GSV. Ladder can copy the packed FLAGS word
and use its TO bit to cancel a request or EN_CC to control connection reuse.
The simulated throttle admits 16
requests at a time and retries waiting messages. The lab exercises program-local
message controls, matching strings, and UDT records with packed BOOLs, nested
strings, time and date values, or TIMER, COUNTER, and CONTROL fields. It also shows
selected numeric UDT members through direct addresses or aliases.
Local data-table transfers support matching predefined STRING, STRING_16
and STRING_32 as whole tags and UDT members.
Either data-table operand can
select a complete string or UDT member, including an array span, through a
member alias or a member path on an alias to its parent record.
The lab demonstrates CIP Generic
reads of virtual controller identity, mode, UTC clock, Time Sync, Controller
change detection, port diagnostics, TCP/IP configuration and Ethernet Link
metadata. It supports runtime attribute selection, ordered lists and SINT,
INT, DINT or LINT reply buffers addressed directly or through static aliases
and numeric UDT members. A buffer with a `[*]` selector takes its starting
position from the MESSAGE control's LocalIndex.
[Program InOuts](docs/ladder-message.md#program-inout-connections) can bind to a
configured controller MESSAGE for ladder and Structured Text calls. MSG payloads
also follow fixed Program InOut bindings to controller tags.
Structured Text and FBD can run [timer, counter and one-shot records](docs/task-scheduling.md#program-inout-bindings)
through writable Program InOuts, including within nested user-defined types.
[Ladder AOIs](docs/ladder-message.md#ladder-aois) can execute MSG through a
writable MESSAGE InOut parameter. An authored prescan can queue a request
for service after Run entry. The MSG faceplate shows the bound tag, and its
instruction details show live queue status and error codes.
[Simulated loss of a required Running module](docs/gsv-configuration.md#required-module-loss-during-run)
trips a latched I/O major fault during whole-project Run, including when a
[simulated upstream fault interrupts a required connection](docs/gsv-configuration.md#required-module-loss-through-an-upstream-fault).
Restore the affected connections and use **Clear I/O major fault** to return to
Program with current tag values. A [required connection blocked by a simulated fault at Run entry](docs/gsv-configuration.md#required-module-fault-at-run-entry)
trips before prescan. A [ladder controller fault handler](docs/controller-handlers.md#simulated-io-fault-capture)
can capture and clear the active simulated I/O fault using DINT words or a
[structured fault record](docs/controller-handlers.md#read-and-clear-a-structured-fault-record).
Its main routine can [call ladder diagnostic subroutines](docs/controller-handlers.md#call-ladder-diagnostic-subroutines)
and commit their tag writes and fault clearing together.
A separate [ladder Program fault routine](docs/controller-handlers.md#recover-a-ladder-mov-array-fault)
can clear out-of-bounds MOV, [COP/CPS](docs/controller-handlers.md#recover-cop-and-cps-array-faults),
[JSR](docs/controller-handlers.md#recover-a-jsr-argument-fault),
[arithmetic](docs/controller-handlers.md#recover-a-ladder-arithmetic-array-fault),
[bitwise](docs/controller-handlers.md#recover-a-ladder-bitwise-array-fault),
[FLL, CLR and SWPB](docs/controller-handlers.md#recover-fll-clr-and-swpb-array-faults),
[contact, coil, ONS and comparison](docs/controller-handlers.md#recover-contact-coil-ons-and-comparison-array-faults),
[OSR and OSF](docs/controller-handlers.md#recover-osr-and-osf-array-faults),
[timer, counter and reset](docs/controller-handlers.md#recover-timer-counter-and-reset-array-faults),
[shift and queue](docs/controller-handlers.md#recover-shift-and-queue-array-faults),
[sequencer](docs/controller-handlers.md#recover-sequencer-array-faults),
[file arithmetic and search](docs/controller-handlers.md#recover-file-arithmetic-and-search-array-faults),
[bit diagnostics and data transition](docs/controller-handlers.md#recover-bit-diagnostic-and-data-transition-array-faults),
[sorting and statistics](docs/controller-handlers.md#recover-sort-and-statistics-array-faults),
[BCD, size and truncation](docs/controller-handlers.md#recover-bcd-size-and-truncation-array-faults),
[standalone math](docs/controller-handlers.md#recover-standalone-math-array-faults),
[string operations and conversions](docs/controller-handlers.md#recover-string-operation-and-conversion-array-faults),
[system values](docs/controller-handlers.md#recover-gsv-and-ssv-array-faults),
[PID and alarms](docs/controller-handlers.md#recover-pid-and-alarm-array-faults)
and [FOR](docs/controller-handlers.md#recover-for-array-faults)
operands to continue at the next instruction. The Controller Fault Handler can
[recover an uncleared array fault](docs/controller-handlers.md#escalate-an-uncleared-program-fault).
The [ladder monitor marks the skipped instruction](docs/logic-viewer.md#fault-recovery-in-the-ladder-monitor)
and shows the cleared fault code in its details.
[Ladder string fault diagnostics](docs/string-operations.md#ladder-capacity-diagnostics)
identify selected Type 4 Codes 51, 52, 53 and 56. Scheduled v35 ladder CONCAT
clips an oversized result and continues the rung with Code 51. An oversized
LEN in a standalone string comparison also reports Code 51. NEQ returns
true and the other five relations return false. Both behaviors also apply in
ladder AOIs, with the minor record attributed to the calling Program.
Standalone comparisons can use partially exported strings when lengths or the first differing byte
settle the result. MID, DELETE, LOWER, UPPER, DTOS and RTOS also continue
with Code 52 when a result does not fit, preserving the destination.
MID, DELETE, LOWER, UPPER, FIND and INSERT likewise preserve their result
and continue when a source LEN produces Code 51. On Code 51 or 53, scheduled
ladder STOD clears the integer destination and STOR keeps the prior REAL.
Both record the minor fault and continue the rung.
[Aggregate LEDStatus](docs/gsv-configuration.md#simulated-module-ledstatus)
summarizes a complete simulated module inventory.

[Controller device GSV](docs/gsv-configuration.md#controller-device-identity)
reads the loaded 5580 model's catalog name, product code, packed firmware
revision, device type and vendor, plus the virtual EtherNet/IP serial number.
[Controller device status](docs/gsv-configuration.md#controller-device-status)
uses the same mode word as the emulator's EtherNet/IP endpoint.
**System lab** demonstrates ladder and ST.

[Wall-clock GSV reads](docs/wall-clock-gsv.md) expose UTC microseconds and
calendar fields to ladder and existing ST calls through the same host clock
as the CIP endpoint. In **System lab**, enable ReadClock to fill a calendar
record with [named DINT fields](docs/wall-clock-gsv.md#calendar-records)
and read [software CST and its UTC offset](docs/wall-clock-gsv.md#coordinated-system-time).
`ReadClock` also reads the [UTC daylight-saving policy](docs/wall-clock-gsv.md#daylight-saving-policy-reads).
ReadTypedTimes shows a DT timestamp, its exact LDT conversion and typed Task
measurements.

[BCD file expressions](docs/file-bcd.md) add FRD/TOD transforms and searches
in ALL, numeric and INC modes. **Control lab** includes a BcdFiles routine.

[BCD CMP expressions](docs/cmp-bcd.md) add integer conversions inside ladder
comparisons and Boolean conditions. **Bit lab** demonstrates live match coils.

[BCD CPT expressions](docs/cpt-bcd.md) add integer FRD/TOD operators, nesting
and arithmetic. **Bit lab** demonstrates conversions and rollback recovery.

[Sequencer source types](docs/sequencer-sources.md) qualify SINT/INT/DINT
SQL/SQI sources and complete 32-bit patterns, with sequencer-specific guards.
**Sequence lab** demonstrates signed teaching, masks and held updates.

[Array-index functions](docs/array-index-functions.md) add FRD, TOD and SQR
with checked DINT arguments/results and matching snapshot values. **Bit lab**
includes nested conversions, rounded roots and fault recovery.

[Array-index expressions](docs/array-index-expressions.md) support exact
division and bitwise operators on checked narrow or wide integer operands,
including zero-extension of narrower masks in compatible mixed-width expressions.
Integer subscripts support MOD, ABS, TRN/TRUNC, checked powers, and typed radix literals.
Fixed typed indices also participate in load-time checks for overlapping FBD
outputs and writes to active ST loop counters.
ST also uses the clipped numeric COP/CPS destination window to check fixed
loop bounds when source and destination use typed literal indices.
An ST loop bound may read cells outside the largest range SRT can reach along
its selected dimension when the sort start is fixed.
ST loop validation also follows fixed destination aliases to check the clipped
FLL write range.
With a fixed start and a tag-supplied FLL count, loop validation protects
only elements from that start to the end of the destination region.
Fixed-address validation accepts mixed-case `Program:` qualifiers and
module-style tag names such as `Local:2:O` in aliases.
Numeric COP/CPS validation protects ST loop bounds across parent records when
an indirect destination can select different records.
With a fixed destination and copy count, an indirect COP/CPS source only
protects the destination cells the copy could reach.
With fixed numeric or record COP/CPS addresses, the shorter region also limits writes
when the length comes from a tag. Literal zero has no write effect.
An indirect source and tag-supplied count still leave cells before a fixed
copy destination outside the write range.
Within ST loops, indirect numeric COP/CPS enforce the 32 KiB limit when
the instruction resolves its live addresses.
For record COP/CPS, it follows fixed source and destination aliases and checks
only the records the shorter copy window can reach.
Eligible ladder instructions route subscript power overflow to the existing
Type 4 Code 20 handler. Wide subscripts also support exact integer
SQR/SQRT and homogeneous-width FRD/TOD.
Repeated subscripts reuse parsed syntax. Each evaluation reads distinct tag
references before arithmetic.
**Bit lab**
demonstrates lazy operands and rollback. Enable `RunStRadixIndex` in **Integer lab**
to try [grouped signed DINT words](docs/array-index-expressions.md#signed-radix-words-in-subscripts)
as array offsets, masks and indirect bit indices. Fixed radix indices take part
in load-time overlap and incremental CONTROL checks. Eligible ladder instructions
can route [array subscript overflow](docs/controller-handlers.md#recover-an-array-subscript-overflow)
to a Type 4 Code 20 fault handler. When the controller export enables minor
overflow reporting, ladder logic can also test `S:MINOR` during that scan.

[REAL-result math](docs/real-destination-math.md) adds float32 input conversion
for basic arithmetic, power and eleven unary forms across integer/REAL sources.
**Integer lab** demonstrates precision, wide values and recovery.

[REAL comparison promotion](docs/mixed-real-comparisons.md) adds numeric tag
mixtures for six ladder relations and LIM, including float32 rounding before
comparison. **Integer lab** shows precision, collapsed limits and precedence.

[LREAL arithmetic results](docs/lreal-destination-math.md) select binary64 for
ADD/SUB/MUL/DIV/MOD/NEG/ABS and XPY across numeric tags and bounded integer
constants, including calls without a LREAL source. **Integer lab** has examples.

[Numeric unary inputs with LREAL results](docs/lreal-unary-sources.md) extends
eleven ladder math forms to all numeric tag types and signed DINT-range
constants. **Math lab** demonstrates roots, angles, logs, trig and fault recovery.

[Mixed LREAL powers](docs/mixed-lreal-power.md) adds XPY with numeric tag pairs
and signed DINT-range constants, with a LREAL result. Ladder XPY also accepts
NaN and infinity in either floating tag operand.
**Math lab** includes precision, wide-integer rounding and fault examples.

[Integer constants with LREAL](docs/lreal-constants.md) adds signed DINT-range
constants to five binary ladder operations, six relations and LIM. **Integer lab**
includes both source orders, limits, precision and fault recovery.

[Mixed comparisons with LREAL](docs/mixed-lreal-comparisons.md) adds six direct
ladder relations and inclusive/reversed LIM across numeric tag types.
**Integer lab** demonstrates precision, promotion rounding and fault recovery.

[Mixed numeric arithmetic with LREAL](docs/mixed-lreal-math.md) adds five binary
ladder operations with numeric tag sources and a LREAL result. **Integer lab** includes conversion, precision and fault examples.

[LREAL byte copies](docs/lreal-copy.md) adds COP/CPS binary64 images, integer
round trips and partial writes. **Byte copy lab** includes precision, selected
outputs, infinity bit patterns and late-fault examples.

[LREAL truncation](docs/lreal-truncate.md) preserves binary64 sources for ladder
TRN, with signed/unsigned integer and REAL/LREAL results. TRN supports NaN and
infinity from tags and preserves the sign of floating zero. **Math lab**
includes precision, selected-output and late-fault examples.

[LREAL roots, powers, logarithms and trigonometry](docs/lreal-advanced.md) adds
twelve matching-tag ladder forms without a REAL intermediate. **Math lab**
includes precision, selected outputs and late-fault examples. Standalone
ladder ASN and ACS return NaN for inputs outside their valid range. SQR,
DEG, RAD, SIN, COS and TAN also handle NaN and infinity from floating tags.

[LREAL ladder arithmetic and comparisons](docs/lreal-math.md) adds seven math
operations, six relations and LIM for matching LREAL tags. **Integer lab**
includes precision, selected-output and fault-recovery examples.

[Finite LREAL storage](docs/lreal-storage.md) adds binary64 ladder MOV/CLR,
numeric conversions and atomic tag reads/writes. **Integer lab** demonstrates
precision retention, REAL narrowing and guarded selected outputs.

[Task start and interval GSV](docs/task-start-gsv.md) adds named/THIS ladder and
ST reads of StartTime, MinimumInterval and MaximumInterval, including DT
starts, TIME intervals and paired TIME32 interval destinations. Ladder and ST
can also reset either interval or the reported Task start timestamp from a
known-zero source. **System lab** includes word windows, resets and rollback.

[Event overlap counts](docs/event-overlap-count.md) adds live ladder/ST reads
and zero resets, including THIS and separate status/counter behavior. **Event
lab** includes guarded count and reset controls.
[Periodic task diagnostics](docs/task-scheduling.md#periodic-task-diagnostics)
support the same attribute names with zero readings under serial scheduling.

[Event task timing](docs/event-task-timing.md) adds last/maximum interpreter
durations and Program/Task THIS reads for instruction-only Events. **Event lab**
compares named ladder, ST and THIS snapshots with inhibition and rollback.

[Configured Event timeouts](docs/event-tasks.md#configured-timeouts) let an
instruction-triggered Event task run when no trigger arrives. **Event lab**
shows a 35 ms timeout, its latched Status bit and deadline changes after EVENT.
Use [runtime timeout settings](docs/event-tasks.md#runtime-timeout-settings)
to change the period or disable the fallback from ladder or Structured Text.

[Event task inhibition](docs/event-task-inhibition.md) adds live named/THIS
controls, queued-request checks and Event configuration reads. **Event lab**
includes controls for inhibit, enable and self-inhibition.

[Event task status](docs/event-task-status.md) adds ladder/ST trigger and active
overlap reads and clears, including THIS inside instruction-only Event tasks.
**Event lab** demonstrates latched bits and transactional read-clear behavior.

[Current-instance GSV](docs/current-instance-gsv.md) lets ordinary scheduled
ladder/ST routines use THIS for supported Program timing and Task settings.
[Multi-task scan timing](docs/scan-time-gsv.md) adds independent last/maximum
Task duration reads; inhibited tasks retain their last completed measurements.
**System lab** demonstrates reads from its background and periodic contexts.

[Basic record queues](docs/basic-record-queues.md) copy matching TIMER, COUNTER
and CONTROL records, including nested UDT members. **Record lab** demonstrates
detached snapshots and typed clearing in FIFO/LIFO storage.

[Numeric queue conversions](docs/queue-conversions.md) let ladder FIFO/LIFO
load and unload different SINT/INT/DINT/REAL types. DINT-range REAL results
can round and narrow to SINT or INT while retaining math flags, edge behavior,
and rollback. [Numeric FFU](docs/control-operations.md#fifo-pair) can shift
omitted inactive slots while unloading known data. **Control lab** includes
an example for both queues and stacks.

[Clipped numeric fills](docs/clipped-fills.md) let FLL stop oversized requests
at the selected array boundary. Flat numeric arrays use a journaled bulk fill.
An omitted integer or matching REAL source
fills complete destination elements as unknown. Ladder [FLL starting at a numeric UDT member](docs/clipped-fills.md#aligned-numeric-udt-base-tags)
can repeat the converted byte pattern across aligned fields of different
widths and preserve unwritten bytes in the final field. Ladder [COP/CPS](docs/numeric-copies.md#ladder-32-bit-udt-members)
can span the same field types and clip at both the source and destination base tags.
Ladder [64-bit COP/CPS](docs/numeric-copies.md#ladder-64-bit-udt-members) span
LINT, ULINT and LREAL fields. [Naturally aligned mixed-width records](docs/numeric-copies.md#ladder-mixed-width-udt-members)
can combine 8-, 16-, 32- and 64-bit fields when the layout needs no padding.
For [whole aligned numeric UDT records](docs/aggregate-fill.md#aligned-numeric-record-patterns),
ladder FLL repeats the SINT, INT, DINT or REAL source's byte pattern through every field.

[Ladder FIND](docs/string-operations.md#find-search-suffixes) can return zero
from partially exported strings when no match is possible. A reached ladder
[DELETE](docs/string-operations.md#ladder-capacity-diagnostics) with zero quantity
reports Type 4 Code 56. The simulator preserves the destination and continues the rung.

[Integer CPT, CMP, FAL and FSC](docs/integer-expressions.md#integer-arithmetic-with-omitted-operands)
can resolve selected arithmetic and bitwise operations on omitted integer tags.
[Integer XPY](docs/math-operations.md#integer-xpy-with-an-omitted-operand) writes one
for an omitted base with exponent zero or an omitted exponent with base one.
[Wide integer file operations](docs/integer-files.md) add exact LINT and
unsigned FAL transforms and wide FSC comparisons, including values beyond
floating-point integer precision.

[UID/UIE interrupt control](docs/interrupt-control.md) lets nested critical
sections defer higher-priority EVENT work until their outer UIE.

[Indirect FOR operands](docs/ladder-loops.md#runtime-selected-operands) let ladder
loops select index and bound elements at runtime with explicit sampling and
transactional rollback. The [ladder monitor shows the held index and last bound reads](docs/logic-viewer.md#for-loop-operand-values).

[Indirect routine arguments](docs/indirect-routine-calls.md) let JSR callers
select input and return elements at runtime with copied values and captured
call-entry addresses. Two JSR return operands can select distinct elements
of the same array. Ladder and Structured Text SBR and RET select the callee's
indexed elements when their transfer runs. The [ladder monitor shows captured call operands](docs/logic-viewer.md#call-operand-values)
when a transfer has executed. [Typed routine constants](docs/indirect-routine-calls.md#typed-numeric-constants)
add exact LINT/unsigned and binary64 values to JSR inputs and RET outputs.
[Grouped DINT words](docs/indirect-routine-calls.md#grouped-dint-parameters)
can also supply those transfers in ladder and ST. [Packed BOOL parameters](docs/indirect-routine-calls.md#packed-bool-parameters)
can copy individual bits of signed integer words.
[Time and date parameters](docs/indirect-routine-calls.md#time-and-date-tags)
retain exact ticks through matching JSR, SBR and RET tag transfers.
[Typed time and date literals](docs/indirect-routine-calls.md#typed-time-and-date-literals)
can supply JSR inputs and RET values.

[Statistics operand selection](docs/statistics-operands.md) defers dormant
AVE/STD result indices and establishes unknown REAL/integer result elements.
[AVE error latches](docs/array-statistics.md#ave-error-latches) retain results
on arithmetic overflow or an overrun of the selected dimension. CONTROL RES
rearms AVE.
[STD arithmetic overflow](docs/array-statistics.md#std-arithmetic-overflow)
latches CONTROL.ER/POS, retains the result and allows ladder execution to continue.
[STD range overruns](docs/array-statistics.md#std-range-overruns) record the
first unavailable sample offset and retain the result. A false rung or RES
rearms STD.
[SRT range recovery](docs/controller-handlers.md#recover-sort-and-statistics-array-faults)
raises Type 4 Code 20 when LEN extends past the selected dimension or member,
so a handler can repair the range. A member overrun sets CONTROL.ER, which
logic clears before the next sort.

[Sequencer operand selection](docs/sequencer-operands.md) defers dormant mask
and payload indices while preserving held output and teach updates. SQI,
SQO and SQL check the reached row within the selected array or member.
Sequencers journal CONTROL field changes without copying the containing tag.
A row overrun sets ER for SQI/SQO or raises a
[recoverable Type 4 Code 20 fault](docs/controller-handlers.md#recover-sequencer-array-faults) for SQL.
SQL sets ER for the fault handler when the row overruns an array member.

[Omitted shift and queue CONTROL indices](docs/controller-handlers.md#omitted-shift-and-queue-control-indices)
can be initialized in ladder after loading a project.
[Omitted sequencer and statistics CONTROL indices](docs/controller-handlers.md#omitted-sequencer-and-statistics-control-indices)
likewise defer record selection during prescan for SQO, SQL, AVE and STD.
[CONTROL prescan recovery](docs/controller-handlers.md#skip-out-of-bounds-control-records-during-prescan)
skips out-of-bounds selections in shifts, queues, sequencers, statistics, and
bit diagnostics. FBC and DDT also skip both CONTROL writes during prescan if
[either indirect index is omitted](docs/controller-handlers.md#omitted-fbc-and-ddt-control-indices).
[DTR prescan](docs/data-transition.md#prescan-and-false-execution)
also skips the reference write for omitted or out-of-bounds source, mask and
reference indices. [PID prescan](docs/ladder-pid.md)
leaves the saved PID records intact when their index is omitted or out of bounds.
[CONTROL operand selection](docs/control-operands.md) defers shift and FIFO/LIFO
payload indices until needed and lets false CONTROL resets skip live addresses.
[Indexed bit-shift sources](docs/control-operations.md#source-bits-in-indexed-control-records)
can read a separate CONTROL element under the same tag.
CONTROL resets, bit shifts and idle queue calls journal individual CONTROL
fields. FIFO/LIFO transfers journal the selected CONTROL record.
A [shift or queue access past an array](docs/controller-handlers.md#recover-shift-and-queue-array-faults)
can raise a recoverable Type 4 Code 20 fault. FFL and LFL check the slot
selected by POS. BSL, BSR, FFU and LFU check the window specified by LEN.
In the v35 5580 profile, a slot or window that overruns an array member
sets ER for the fault handler.

[Clipped record operations](docs/clipped-aggregates.md) stop logical COP/CPS
and zero FLL at the selected region. **Data lab** demonstrates source-limited
copies with preserved neighboring records.

[Matching aggregate copies](docs/aggregate-copies.md), including
[LREAL and time/date UDT fields](docs/aggregate-copies.md#precise-udt-fields), give COP/CPS structural
validation, lazy live operands, complete unknown-value copies and bounded work
for basic records, strings and nested UDTs.
[Matching ladder copies from nested records](docs/aggregate-copies.md#ladder-copies-starting-at-nested-records)
can follow the aligned byte span and propagate forward through padding and
partial fields within a shared layout, including overlapping AOI InOut
bindings. A supported record array inside a UDT with an unavailable layout
can also supply or receive its own bounded byte span.
Whole-record copies and fills through a scalar AOI InOut stay within its bound
record, including when the caller passes an array element.

[All-ones record fills](docs/aggregate-fill.md#all-ones-record-fills) add `FLL(-1,...)`
for integral/Boolean records, with exact unsigned fields and existing clipping/rollback.
[Aggregate zero fills](docs/aggregate-fill.md) initialize unknown TIMER, COUNTER,
CONTROL, strings and explicit UDTs with declared member types. **Data lab** adds
guarded record, timer, counter and string fill examples.

[Ladder timers](docs/ladder-timers.md) validate PRE/ACC in timing states.
Timer and counter calls record field updates for rollback, including in arrays.
The first timing scan starts the clock, and the next scan checks completion.
**Timer lab** shows ladder delay, retention and pause with clock-history
rollback and
[DINT accumulator saturation](docs/ladder-timers.md#existing-clock-policy).
[TOF prescan](docs/ladder-timers.md#consumed-values) copies the current
preset to the accumulator and clears the status bits.
A handler can clear
[negative timing values](docs/controller-handlers.md#recover-negative-timing-values)
in whole-project ladder as Type 4 Code 34.
[Ladder GSV and SSV MinorFaultRecord](docs/controller-handlers.md#read-modeled-program-minor-faults)
read a scheduled Program's latest modeled minor fault by name or `THIS`.
Ladder GSV reports Type 4 Code 7 when a valid runtime index leaves too little
room for a fault record, device name or module path. Module Path zeroes the
base destination array. Fault-record and device-name buffers keep their values.
A write with known zero Type and Code clears the selected record. An in-bounds
source with fewer than 11 DINTs remaining records Type 4 Code 6 and skips the
clear. [FaultLog](docs/controller-handlers.md#read-and-reset-the-controller-minor-fault-summary)
exposes the independent controller-wide minor-fault bitmap and event count.

[Ladder counters and resets](docs/ladder-counters.md) retain DN during overflow
or underflow until a wrap in the opposite direction clears both flags.
A latched counter can preserve unknown values on paths that skip the preset
comparison. **Counter lab** adds ladder counting and resets
that initialize unknown timer/counter fields while preserving PRE. v35 5580
[ladder prescan](docs/controller-handlers.md#skip-timer-and-counter-array-faults-during-prescan)
skips omitted or out-of-bounds timer and counter indices and continues
initialization.

[Numeric COP/CPS selection](docs/numeric-copies.md#operand-selection) defers saved
lengths and indices until reached. **Byte copy lab** includes an indexed ladder
byte round trip with unknown inputs and outputs, alongside its ST examples.

[Radix sources in standalone LREAL math](docs/lreal-math-literals.md#radix-sources)
extend the same declared-width decoding to nineteen math instructions, including
source-selected binary64 calculations with checked REAL/integer results.

[Radix constants in LREAL expressions](docs/lreal-integer-literals.md#radix-constants)
add binary, octal and hexadecimal DINT/LINT/UDINT/ULINT words to CPT/CMP/FAL/FSC
under the existing declared-range and binary64 conversion rules.

[Mixed integer roots and powers](docs/ladder-wide-expressions.md#mixed-integer-roots-and-powers)
also allow compatible tag widths, such as a LINT base with a DINT exponent,
while retaining full-range type checks and exact integer calculations.

[Wide integer roots and powers](docs/ladder-wide-expressions.md#integer-roots-and-powers)
add SQR and bounded nonnegative powers to homogeneous ladder CPT/CMP/FAL/FSC,
using exact integer calculations even above floating-point precision.

[Wide BCD expressions](docs/cpt-bcd.md#wide-integer-expressions) add FRD/TOD
to homogeneous LINT and unsigned CPT/CMP/FAL/FSC expressions, retaining exact
64-bit values and the existing file progress and rollback rules.

[Signed DINT radix expressions](docs/ladder-wide-expressions.md#unsuffixed-dint-radix-expressions)
add full 32-bit binary, octal and hexadecimal words to ladder CPT, CMP, FAL
and FSC integer expressions. For example, `7+16#FFFFFFFF` evaluates to 6.
Wide expression lab includes gated arithmetic and comparison examples.

[Ladder wide expressions](docs/ladder-wide-expressions.md) add exact homogeneous and bounded mixed
LINT/unsigned CPT and CMP forms for v35 5580. Ladder MEQ additionally mixes
all eight integer tag types with zero extension and exact 64-bit masks. **Ladder wide expression lab**
demonstrates values beyond floating-point precision, high-bit masks and fault recovery.

[Event tasks](docs/event-tasks.md) add EVENT calls in ladder/ST for qualified
instruction-only tasks. **Event lab** demonstrates immediate higher-priority
dispatch, deferred lower/equal-priority work, first scans and request diagnostics.
[Structured Text FOR loops](docs/execution-model.md#indirect-structured-text-for-operands)
support wide signed and unsigned counters.
[These loops](docs/event-tasks.md#structured-text-for-loops) can
trigger and mask events directly or through called routines, with rollback if
dispatch changes active loop operands. [Subroutine calls with tag-based FOR
bounds](docs/execution-model.md#subroutine-calls-in-structured-text-for-loops)
also check the active counters, live limits and increments across each call. Nested calls check SBR and RET destinations and Structured Text writes even when the stored value would stay the same. The v35 ControlLogix
5580 profile supports [indirect FOR operands](docs/execution-model.md#indirect-structured-text-for-operands).
The counter holds its selected element for the duration of the loop, and limits
and increments can read runtime-selected elements.
Indexed scalar instruction destinations, including SIZE and SWPB, also check for an active counter.
Assignments and nested loops cannot overwrite an active counter. Structured Text AOI calls check Input copies, writes in Structured Text AOI bodies, and copied Outputs. Writable InOut bindings are checked at call entry. FLL, COP, CPS, and SRT check their resolved destination ranges before writing. Structured Text GSV reads also check their resolved destinations, including configuration, status, and message attributes. Timers and CTUD check their live accumulator writes. BTDT, MVMT, MAVE, MSTD, SCL, HLL, PMUL, and the rate, filter, integration, totalization, derivative, curve, delay, enhanced selection, split-range, discrete device, PI, SOC, POSP, RMPS, ALM, PIDE, IMC, CC, and MMC instructions check their live integer outputs. Text assignments and string instructions check LEN and the DATA bytes they write. Same-type string copies check the entire record.

[System-value reads](docs/gsv-configuration.md) add explicit Task/Controller
configuration through GSV in ladder and ST. **System lab** shows task rates and
watchdogs in microseconds, typed priorities, names and controller settings.

[Ladder digital alarms](docs/ladder-alarm.md) import scalar `ALARM_DIGITAL`
records and run ALMD minimum duration, latching, acknowledgment, reset,
enable/disable, [suppression](docs/ladder-alarm.md#suppression),
[timed shelving](docs/ladder-alarm.md#shelving) and
[UTC event timestamps](docs/ladder-alarm.md#timestamps). Choose **Alarm lab**
to step through both polarities and inspect timestamps and
[alarm diagnostics](docs/ladder-alarm.md#diagnostics).
The same example runs [ladder ALMA level alarms](docs/ladder-alarm.md#analog-level-alarms)
with low-low, low, high and high-high limits, directional delay and deadband.
An unfinished level delay restarts after a false rung.
The faceplate shows the live [rate of change](docs/ladder-alarm.md#rate-of-change)
and separate rising and falling conditions. Operators can
[shelve individual ALMA conditions](docs/ladder-alarm.md#analog-alarm-shelving)
for a set duration. The ALMA instruction inspector shows exact
[UTC event timestamps](docs/ladder-alarm.md#analog-alarm-timestamps). ALMD and
ALMA journal individual alarm fields for scan rollback.
**AOI Alarm lab** runs both instructions through
[InOut alarm record bindings](docs/ladder-alarm.md#ladder-alarms-in-add-on-instructions).

[String conversions](docs/string-conversions.md) add LOWER/UPPER and STOR/RTOS
in ladder and Structured Text, including user strings and existing AOI bindings.
[STOR rounds the first decimal group directly to REAL](docs/string-conversions.md#decimal-and-real-policy),
so `2e+3` gives `2.0`.
**String lab** demonstrates case conversion, decimal/REAL exchange,
[DTOS with REAL tags](docs/string-conversions.md#dtos-with-real-input),
[STOD decimal parsing](docs/string-conversions.md#stod-decimal-input),
[ladder and AOI STOD/STOR with partial exports](docs/string-conversions.md#partially-exported-strings-in-ladder),
[same-rung conversion flags](docs/string-conversions.md#ladder-math-status),
[MID copy windows](docs/string-operations.md#mid-copy-windows),
[DELETE retained windows](docs/string-operations.md#delete-retained-windows) and
[lazy indexed string operands](docs/string-operations.md#operand-selection).
[Scheduled ladder FIND](docs/string-operations.md#find-search-suffixes) can
return a confirmed first match or prove that no match exists when an export
omits source bytes.
[Scheduled ladder MID, DELETE, LOWER and UPPER](docs/string-operations.md#ladder-capacity-diagnostics)
report Code 52 from the result length when the destination is too small.
Ladder INSERT also checks the two source lengths against destination capacity
before reading their bytes.
[Ladder string MOV](docs/string-operations.md#ladder-string-mov) copies tags or
single-quoted literals and clips the result to the destination capacity.
The [six ladder string relations](docs/string-operations.md#ladder-string-comparison-literals)
also accept literals on either side. Enabled instructions can populate unknown string destinations while retaining
unused bytes; false rungs skip dynamic indices and saved operand values.
[Ladder CMP](docs/string-operations.md#ladder-cmp-with-partial-strings) can also use decisive lengths and bytes within string-tag relations.
[Ladder FSC](docs/file-search.md#partially-exported-strings) uses those rules at each search position.
Both support partially exported string operands in scheduled ladder AOIs.
A known mismatch can settle equality after an omitted byte. Ordering uses
unsigned byte bounds when both extremes yield the same result.

[Mixed integer FAL](docs/integer-files.md#mixed-integer-fal) adds exact compatible
source types, including LINT arrays with DINT adjustments. Stats Lab exposes
WideFileDelta for this profile. [Matching typed constants](docs/ladder-wide-expressions.md#matching-typed-constants)
also work with compatible mixed source tags in CPT/CMP and FAL/FSC.
[FAL integer result conversion](docs/integer-files.md#integer-result-conversion)
keeps the expression's width and range-checks the completed result against the destination.
For example, an expression over DINT and INT tags can store its result in a LINT array.
[File arithmetic](docs/file-arithmetic.md) adds FAL ALL/numeric/INC modes for
indexed array transforms, scalar accumulation and arithmetic/bitwise expressions.
[FAL indirect CONTROL selection](docs/file-arithmetic.md#indirect-control-and-result-addresses)
protects the active record throughout the call while allowing disjoint writes.
[Matching REAL and LREAL copies](docs/file-arithmetic.md#matching-real-and-lreal-copies)
preserve the stored floating-point bits and carry omitted values through FAL.
[Direct integer copies](docs/file-arithmetic.md#direct-integer-copies) carry
omitted values when the destination can represent the full source type range.
Each iteration uses one resolved destination for its result and recovery.
**Stats lab** demonstrates full-array, scan-distributed and
[incremental transforms](docs/file-incremental.md), including
[binary64 FAL with LREAL](docs/file-arithmetic.md#binary64-expressions) and
checked REAL and integer results. [Completed INC source controls](docs/file-incremental.md#initial-state-and-lifecycle)
can hold their saved results and rearm from element zero after false cleanup.
[REAL FAL overflow](docs/file-arithmetic.md#real-overflow-and-retry) retains completed
elements, latches ER and retries the failing position after repair, including a
[finite LREAL result that overflows REAL storage](docs/file-arithmetic.md#binary64-result-narrowing).

[Integer CMP and FSC](docs/numeric-comparisons.md#integer-cmp-and-fsc-with-omitted-operands)
can resolve omitted operands from their declared ranges or shared addresses.
[BOOL equality in CMP and FSC](docs/numeric-comparisons.md#bool-equality-with-omitted-values)
can compare two references to the same omitted BOOL or packed bit.
[Floating-point comparisons of a shared omitted value](docs/lreal-expressions.md#floating-cmp-with-omitted-operands)
cover promoted integers in CMP/FSC and strict ordering of REAL or LREAL in ladder comparisons.
[Floating file search](docs/file-search.md#floating-searches-with-omitted-integers) can
continue past an omitted integer when its range proves the row does not match.
[File search](docs/file-search.md) adds FSC ALL/numeric/INC modes, match/inhibit
state and resumable searches using the existing comparison grammar. Narrow
scalar comparisons read each numeric or BOOL operand once. **Stats lab**
shows ALL/numeric searches and one comparison per enable edge in INC mode,
including [binary64 searches with LREAL](docs/file-search.md#binary64-searches).
Program and Controller fault handlers can clear a reached
[negative FAL/FSC cursor](docs/controller-handlers.md#recover-a-negative-file-cursor)
as Type 4 Code 21. FAL and FSC journal their CONTROL field changes while keeping
each iteration's position visible to its operands.

[Indirect file CONTROL indices](docs/file-incremental.md#indirect-control-selection)
can be initialized after load, with INC startup checks at live selection.
The [FAL and FSC numeric mode](docs/file-incremental.md#mode-comparison) accepts
grouped radix counts such as `16#0000 0002` for two elements per scan.

[File sorting](docs/array-sort.md) adds SRT in ladder and Structured Text, with
exact integer ordering and selected array dimensions. REAL sorts include signed
infinities. Integer sorts can place omitted values when every known value
is the type's minimum or maximum.
A zero-length sort checks its starting address and completes without changing
the array. A one-element sort can keep an omitted value. **Stats lab** demonstrates
ladder enable edges and ST sorting on each executed call. [Sorting references
and AOIs](docs/sort-references.md) add alias/indirect starts, one/two/three-dimensional
InOut/local arrays and conservative ST FOR write protection. Choose **AOI sort lab**
to compare independent instances and selected axes. Whole-project ladder
[negative SRT/STD cursor recovery](docs/controller-handlers.md#recover-negative-sort-and-deviation-cursors)
routes Type 4 Code 21 through the fault handlers.

[Indexed statistics overlap checks](docs/statistics-operands.md#overlap-with-indexed-records)
let AVE and STD read from one record and write to another under the same tag.
Load-time validation follows fixed AOI bindings to catch overlapping destinations
in file operations, queue unloads, and sequencer outputs.
[Statistics references and AOIs](docs/statistics-references.md) extend AVE/STD to
alias/indirect arrays and independent one-, two- and three-dimensional InOut/local
AOI data. AVE, STD and SRT select dimensions within the AOI binding. A bound
row of a matrix can be used as a one-dimensional array. Preflight rejects
scalar InOut operands. Choose **AOI statistics lab** to compare latched means,
deviations and selected axes.

[Array statistics](docs/array-statistics.md) add ladder AVE and sample STD with
REAL sample deviation and SINT/INT/DINT/REAL averages, including nearest-even
integer conversion. [Narrow AVE results](docs/array-statistics.md#narrow-integer-destinations)
retain the low bits and report overflow when a rounded DINT-range mean exceeds
the destination's range. [Integer AVE with omitted samples](docs/array-statistics.md#integer-ave-with-omitted-samples)
can complete when both bounds give the same in-range rounded result.
**Stats lab** demonstrates averages,
deviation, row/column selection and CONTROL rearming. AVE, STD and SRT read
directly from the selected array window and journal their CONTROL field changes.

[Integer expressions](docs/integer-expressions.md) add exact narrow division in
ST/CPT/CMP and FAL/FSC consumers. **Math lab** compares truncation, remainder,
REAL promotion and cross-language results.

[Common ladder math](docs/math-operations.md) now accepts SINT/INT/DINT/REAL
results, with ties-to-even integer rounding and transactional range checks.
**Math lab** demonstrates integer roots and halfway results. The profile includes
ladder SQR, XPY, logs, angle
conversions and trigonometry. **Math lab** compares ladder, CPT and ST values,
including the v35 absolute-value rule for negative square-root inputs. The twelve
standalone ladder math instructions validate dynamic indices structurally and
skip their values while false or in prescan. Set `MathIndex` to 1 and enable
`IndexedMath` to try selected root/power writes into unknown result arrays.

[REAL ladder bitwise operands](docs/scalar-math.md#real-operands-in-ladder-bitwise-instructions)
round to DINT before AND, OR, XOR and NOT, with optional REAL results.
Enable RealBitwise in **Bit lab** to see the conversions. The
[LREAL forms](docs/scalar-math.md#lreal-operands-in-ladder-bitwise-instructions)
use signed LINT and demonstrate exact integer results above 2^53.
[Mixed floating and integer forms](docs/scalar-math.md#mixed-floating-and-integer-bitwise-operands)
include unsigned results and typed integer immediates.

[Basic scalar arithmetic and bitwise operations](docs/scalar-math.md) validate
unknown values structurally, skip false-rung operands and establish full numeric
destinations. Integer-tag `AND`/`OR`/`XOR`/`NOT` mix all eight signed/unsigned
integer types using declared widths, zero extension and destination low bits.
[Integer ladder AND and OR](docs/scalar-math.md#and-and-or-with-omitted-source-values)
can store a complete result when an omitted source cannot affect any stored bit.
[Integer XOR and MEQ](docs/scalar-math.md#xor-of-the-same-integer-address)
can evaluate when both source references resolve to the same value in storage,
including an array element omitted from the export.
Enable `MixedBitwise` in **Bit lab** for exact 64-bit and signed/unsigned examples.
`BitwiseWidths` shows narrow cases. `WideMaskEnabled` demonstrates
[plain 32-bit masks with wide tags](docs/typed-bitwise-operands.md#plain-immediates-with-wide-tags),
including MEQ. Enable
`BasicMath` in **Math lab** for eleven common operations.
[Widening integer arithmetic](docs/scalar-math.md#widening-integer-tag-arithmetic)
allows mixed integer tags when the destination covers every source type range.
Enable `MixedArithmetic` in **Integer lab** for exact LINT/DINT and unsigned
examples across ADD/SUB/MUL/DIV/MOD/NEG/ABS. Enable `ArithmeticConstants`
for mixed tag/constant examples: signed DINT literals must fit the destination,
while the destination covers every source tag type's full range.
[Integer MUL](docs/scalar-math.md#integer-mul-with-an-omitted-factor)
can write zero when one factor is zero and the other was omitted.
[Integer DIV with an omitted dividend](docs/scalar-math.md#integer-div-with-an-omitted-dividend)
can write zero when the divisor magnitude exceeds the dividend's declared range.
[Integer SUB and MOD](docs/scalar-math.md#integer-sub-and-mod-with-omitted-values)
can write zero for a shared omitted integer operand or a unit divisor.
Ladder `MOD` supports mixed numeric sources and integer, REAL and LREAL results
in the v35 5580 profile. Enable `RealModulo` for fractional remainders and rounded
results. A zero divisor writes zero and continues the rung for
[integer MOD](docs/scalar-math.md#integer-mod-with-a-zero-divisor) and
[floating MOD](docs/scalar-math.md#finite-real-remainder). Reporting must be
enabled in the controller export to set the task's modeled `S:MINOR` bit.
[Integer DIV with a zero divisor](docs/scalar-math.md#integer-div-with-a-zero-divisor)
copies the dividend and continues the rung under the same reporting policy.
[Floating DIV with a zero divisor](docs/scalar-math.md#floating-div-with-a-zero-divisor)
can write NaN or signed infinity to REAL or LREAL. Signed integer destinations
get zero, the maximum or the minimum, according to the result.
[Standalone floating ladder arithmetic](docs/scalar-math.md#arithmetic-on-nan-and-infinity)
can consume these values in ADD, SUB, MUL, DIV, NEG and ABS.
[Floating MOD](docs/scalar-math.md#nan-and-infinity-in-mod) also handles NaN and
infinity and retains the v35 zero-divisor rule.
[Ladder S:C](docs/scalar-math.md#carry-after-integer-add-and-sub) reads carry or
borrow from integer ADD or SUB. OTE and OTL can also write the rung's carry flag.
[Ladder S:N and S:Z](docs/scalar-math.md#zero-and-negative-results) test the
stored result of supported scalar math and moves. OTE, OTL and OTU can write
these flags independently on the same rung.
[Ladder S:V](docs/scalar-math.md#overflow-status) reports modeled overflow from
narrowing moves, clipped strings and supported zero-divisor results on the
same rung. Contacts read it and OTE, OTL and OTU can write it.
[Integer ADD and SUB](docs/scalar-math.md#signed-add-and-sub-overflow) also set
`S:V` when a SINT, INT or DINT result wraps.
[Integer ABS and NEG](docs/scalar-math.md#absolute-value-and-negation-at-the-signed-minimum)
set the flag and continue when the result wraps at the signed minimum.
[Integer MUL](docs/scalar-math.md#multiply-into-sint-or-int) also reports when
a DINT-range product is truncated into SINT or INT.
[Integer DIV and MOD](docs/scalar-math.md#divide-and-modulo-into-sint-or-int)
report the same narrowing for DINT-range quotients and remainders.
[Standalone REAL arithmetic](docs/scalar-math.md#real-arithmetic-into-sint-or-int)
rounds before narrowing to SINT or INT and raises `S:V` on destination overflow.
[Advanced REAL math](docs/math-operations.md#real-results-into-sint-or-int) uses
the same conversion for standalone roots, powers, logarithms, and angle instructions.

[Numeric move and clear](docs/numeric-storage.md) support signed/unsigned integer
and REAL/LREAL scalar MOV conversions, typed CLR zeros and full writes to unknown
destinations. [REAL MOV into SINT or INT](docs/numeric-storage.md#real-moves-into-sint-or-int)
rounds before narrowing and reports destination overflow. MOV preserves NaN and infinities in floating destinations and
converts them to zero or a signed integer limit. Enable `MoveNumeric` in
**Data lab** to try the finite conversions.

[Ladder contacts and coils](docs/bit-logic.md) allow unknown BOOL values during
validation, establish complete coil values and read one-shot history only when
needed. [Bit-instruction prescan](docs/controller-handlers.md#skip-coil-and-one-shot-array-faults-during-prescan)
skips unresolved destinations with omitted or out-of-bounds indices and continues initialization.
**Bit lab** adds contact, latch and rising/falling pulse examples.

[Numeric ladder comparisons](docs/numeric-comparisons.md) validate unknown values
without consuming them on false rungs, including MEQ and LIM dynamic indices.
[Direct integer comparisons](docs/numeric-comparisons.md#direct-comparisons-with-omitted-integer-values)
can resolve operands that select the same omitted integer cell, or use an omitted
tag’s declared range when it determines the outcome.
[Integer LIM](docs/numeric-comparisons.md#lim-with-omitted-limits)
uses declared ranges for omitted Test and limit operands when all possible
values give the same result.
Direct ladder comparisons and `CMP` relations handle NaN and infinity stored
in REAL or LREAL tags. A known NaN also determines the six direct comparisons
and LIM when other saved values are omitted. Mixed floating comparisons and LIM
can also use the promoted range of one omitted integer. LIM can resolve
two operands that refer to the same omitted integer cell. `ISNAN` and `ISINF`
test a single floating tag. [Floating CMP](docs/lreal-expressions.md#floating-cmp-with-omitted-operands)
can resolve direct relations from a known NaN or an omitted integer range.
Enable `CompareEnable` in **Data lab** to try mask, range and equality tests.
Enable `MixedCompare` for signed/unsigned MEQ examples, including adjacent
64-bit values. All three operands are read-only; wide immediate restrictions remain.
[Mixed integer ordering and limits](docs/numeric-comparisons.md#mixed-integer-ordering-and-limits)
use the highest-ranked source tag type when it covers every input range. Enable
`MixedRelations` in **Integer lab** for six comparisons and three LIM examples.
[Bounded constants in mixed limits](docs/numeric-comparisons.md#bounded-constants-in-mixed-limits)
can occupy any LIM operand position. Enable `RelationConstants` for eight examples.
[Mixed integer CMP conditions](docs/ladder-wide-expressions.md#mixed-integer-cmp)
combine exact comparisons with Boolean logic. Enable `MixedConditions` for eight examples.
[Numeric CPT/CMP selection](docs/integer-expressions.md#operand-selection) keeps saved
unknowns and dynamic indices dormant on false rungs. **Ladder wide expression lab**
adds an `ExecuteIndexed` section for full writes, faults and recovery.
[Mixed expression arithmetic](docs/ladder-wide-expressions.md#mixed-integer-arithmetic)
adds CPT/CMP calculations with explicit intermediate checks. Enable
`MixedExpressionMath` in that lab for nine examples.

[Array size and truncation](docs/size-truncate.md) support selected arrays,
string capacity reads, lazy unknown-value handling and signed/unsigned TRN results.
[Narrow SIZE destinations](docs/size-truncate.md#narrow-size-destinations)
store the low bits of the array count in SINT or INT and preserve math status.
[REAL and LREAL TRN into SINT or INT](docs/size-truncate.md#real-and-lreal-trn-into-sint-or-int)
discard the fraction before narrowing DINT-range results and report destination
overflow. [OTU(S:V)](docs/scalar-math.md#overflow-status) clears the current
rung's overflow flag while retaining the task's minor-fault status.
In **Data lab**, enable `InspectData` to see array and string DATA sizes.
SIZE, AVE, STD and SRT accept grouped DINT immediates for the array dimension.

[Numeric file fills](docs/numeric-fill.md) support integer narrowing and REAL
rounding into SINT or INT, with structural validation and lazy operand reads.
[REAL-to-REAL fills](docs/numeric-fill.md#matching-real-source-and-destination)
preserve signed zeros, infinities and NaN payloads.
Grouped binary, octal and
hexadecimal DINT sources also work in FLL and
[numeric queue loads](docs/queue-conversions.md). The same immediate formats
work for FLL, COP and CPS lengths. In **Data lab**, enable
FillNumeric to compare guarded byte, word, signed and rounded REAL fills.

[Numeric conversions](docs/numeric-conversions.md) support 8/16/32/64-bit packed BCD.
All eight integer types work as ladder FRD/TOD sources and destinations.
**Conversion lab** adds gated byte/word round trips with signed packed bits.
[Ladder TOD](docs/numeric-conversions.md#ladder-saturation-and-status) clamps
negative inputs to zero and sufficiently large positive inputs to packed nines
for all eight integer destinations. Ladder FRD keeps the low bits of DINT-range
results stored in SINT or INT. TOD sets overflow when it clamps, and FRD sets
it when narrowing changes the decoded value.
Enable `WideConversions` in **Conversion lab** for exact 16-digit round trips,
saturation and weighted hexadecimal nibbles. The profile also includes
INT/DINT SWPB byte ordering in ladder and ST. SWPB carries an omitted source
forward as an unknown destination value. Choose **Conversion lab** to inspect
packed BCD, byte orders and sign extension.
The ladder forms validate dynamic indices structurally and skip live operands
while false or in prescan. Set `ConversionIndex` to 0 and enable
`IndexedConversions` for selected BCD round-trip and byte-swap results.

[CONTROL, bit shifts and FIFO](docs/control-operations.md) add BSL/BSR, numeric
FFL/FFU, LFL/LFU and CONTROL reset with explicit edge and bounds rules.
BSL and BSR shift packed word windows within the selected array or array
member and preserve bits outside LEN.
[BSR and FFU member overruns](docs/controller-handlers.md#recover-shift-and-queue-array-faults)
set CONTROL.ER and can recover through Type 4 Code 20 in the v35 5580 profile.
FFL and LFL resolve the current slot directly in one-dimensional arrays.
LFU resolves the newest slot directly after checking the configured stack length.
Empty FFU checks the length without building slot addresses. Nonempty FFU
reads the resolved slots in one pass and retains their values for rollback.
[Integer queues and stacks](docs/queue-conversions.md#selection-and-failures)
carry omitted payloads through load and unload as unknown.
[Matching REAL queues and stacks](docs/queue-conversions.md#matching-real-values)
also carry omitted payloads and preserve exact floating-point bit patterns.
[Matching string/UDT payloads](docs/record-queues.md) are copied at the store.
[Alias and indirect array starts](docs/queue-references.md) now work in these
ladder shift/queue forms for v35 5580. **Queue reference lab** demonstrates
changing windows, aliases, edge suppression and rollback.
[AOI queue execution](docs/aoi-queues.md) adds selected one-dimensional InOut
and saved local arrays with indices scoped to the binding. A matrix row bound
as a one-dimensional InOut confines transfers and shifts to that row. Choose
**AOI queue lab** to compare two independent queue/stack/shift instances.
[AOI FAL/FSC execution](docs/aoi-file-operations.md) adds bounded ALL, numeric
and INC transforms/searches with per-CONTROL progress. Indirect CONTROL
selection uses caller indices at binding time and copied AOI inputs inside
the instruction body.
**AOI file lab** shows two independent scaled arrays, local scratch data and
match inhibition.
Choose **Control lab** to inspect shifts and queues. **Sequence lab** demonstrates
a stack plus [DINT SQO/SQI/SQL](docs/sequencer-operations.md) for masked pattern
outputs, feedback comparison and teaching a table. SQL carries omitted source
values into the table. Full-mask SQO carries omitted rows to the output.
[SQI can resolve some comparisons with omitted values](docs/sequencer-sources.md#partially-exported-sqi-inputs).
[SQI and SQO can proceed with an omitted mask](docs/sequencer-sources.md#sqi-and-sqo-with-an-omitted-mask)
when every bit it could select already matches.
[SQO destinations in shared records](docs/sequencer-references.md#sqo-destinations-in-shared-records)
can address a disjoint member of the UDT that holds the selected pattern table.
[FFU and LFU destinations in shared records](docs/queue-references.md#unload-destinations-in-shared-records)
allow queue data and output in separate members of the same UDT.
[Sequencer references and AOIs](docs/sequencer-references.md)
add alias/indirect starts, caller-scope indices and independent InOut/local tables.
When a matrix row is bound as a one-dimensional AOI table, SQO, SQI and SQL
keep the CONTROL.POS offset within that row.
One-dimensional tables resolve the current entry directly, including at large
CONTROL.POS values.
Choose **AOI sequencer lab** to exercise masked outputs, teaching and feedback
through two instances.

[String search and editing](docs/string-operations.md) add FIND, INSERT and
DELETE in ladder and ST, including explicit user strings and in-place edits.
String writes journal the edited string even when it belongs to a larger UDT array.
[Grouped radix immediates](docs/string-operations.md#grouped-radix-positions-and-quantities)
can supply Start and Quantity in FIND, INSERT, MID and DELETE where those fields apply.
Choose **String lab** for a combined ladder/ST example. Enable `FindWindow` to
[search a known suffix](docs/string-operations.md#find-search-suffixes) after an
unknown prefix; `FindResult` starts at 5 and moves to 7 when `FindStart` is 6.

[Masked moves and bit fields](docs/bit-transfer.md) add ladder MVM/BTD for
SINT/INT/DINT values, including mixed widths, grouped DINT radix constants
and scalar/member/array operands. [Full-width transfers](docs/bit-transfer.md#unknown-values-and-faults)
can carry an omitted source value to the destination.
[Moves that preserve the destination](docs/bit-transfer.md#moves-that-preserve-the-destination)
allow MVM and same-offset BTD on a shared omitted cell. MVM can also skip an
omitted mask when all selectable bits already match.
Ladder MVM and [MEQ](docs/numeric-comparisons.md#mixed-integer-tag-widths) can
use zero-filled bits when the mask selects no stored bits from an operand.
Choose **Bit lab** to try packing and extracting data. In the v35 5580 profile,
false/prescan skip saved dynamic indices; enabled transfers keep address and
preserved-bit checks. Set `TransferIndex` to 0 and enable `IndexedTransfers`
for selected full writes into unknown result arrays.
[Data transition](docs/data-transition.md) adds DINT DTR change detection,
including reference updates during prescan and false scans. A full mask can
copy an omitted source during those phases. On a true rung, that mask reports
no change when both operands select the same omitted DINT.
A known zero source lets DTR refresh the reference even when the mask value
was omitted.
DTR and [ladder sequencers](docs/sequencer-operations.md) support grouped DINT
radix immediates in their source and mask operands.
[FBC/DDT references and AOIs](docs/bit-diagnostic-references.md) add alias/indirect
starts, disjoint windows within one array and stable per-call result windows.
AOI source, reference and result operands select elements within their own
array bindings, including matrix rows passed as one-dimensional InOut arrays.
Choose **AOI bit diagnostics lab** to compare independent result lists and
local/external learning.

[File bit diagnostics](docs/file-bit-compare.md) add FBC/DDT array comparisons,
recoverable input and result overruns, invalid result status, and result writes
at physically valid positions even at or past LEN. Both support result-list
wrapping in all or one-mismatch mode, and DDT can learn reference bits.
Both instructions sample each reached DINT word once per call. FBC can match
two references to the same word when its saved value is omitted. Both
journal CONTROL field changes at mismatches and completion.
An input or result-member overrun exposes compare ER to the fault handler.

[Continuous/periodic scheduling](docs/task-scheduling.md) now runs mixed
Standard tasks at deterministic simulated release times. Choose **Task lab**
in the header to try the 10/25 ms example and inspect per-task counts in
Coverage. [Instruction-only EVENT tasks](docs/event-tasks.md) have a separate
bounded profile. General CPU preemption, other event sources and Safety remain unfinished.

[Wide integer ladder execution](docs/integer-execution.md) and
[wide Structured Text](docs/wide-st.md) support exact LINT and unsigned
arithmetic, comparisons and bitwise operations for the v35 ControlLogix 5580
model. ST also supports [range-preserving mixed integer arithmetic and comparisons](docs/wide-st.md#mixed-integer-expressions).
Assignments between integer types [check the destination range](docs/wide-st.md#integer-assignments).
Mixed-width ST `AND`, `OR`, and `XOR` [zero-extend narrower tag patterns](docs/wide-st.md#mixed-width-bitwise-expressions),
including in [CASE selectors](docs/st-case-selection.md#selectors-with-mixed-integer-widths).
The standard DINT expression profile also accepts [SINT and INT bitwise operands](docs/wide-st.md#narrow-signed-bitwise-operands)
in ST and SFC conditions.
[ST and SFC string comparisons](docs/string-operations.md#structured-text-comparisons-with-partial-strings)
can resolve incomplete exports when known lengths or bytes determine the result.
The same condition can combine a string comparison with a wide integer,
REAL or LREAL comparison.
[Time and date conditions](docs/time-date-conditions.md#structured-text-time-and-date-comparisons)
can combine exact temporal comparisons with BOOL and string operands.
Ladder `CMP` and `FSC` also use [partial string comparisons](docs/time-date-conditions.md)
when their condition includes a time or date comparison.
**Integer lab** compares RLL/ST results and demonstrates exact
[decimal, binary, octal and hexadecimal L/U/UL integer literals](docs/st-integer-literals.md).
Enable `RunStDintRadix` to try a [signed DINT radix word](docs/st-integer-literals.md#signed-dint-radix-words)
in a mask and CASE label.
Enable `RunStPower` to try [exact wide integer powers](docs/wide-st.md#integer-powers)
or `RunStRoot` to inspect [integer square-root rounding](docs/wide-st.md#integer-square-roots).
Enable `RunStDouble` to try [binary64 Structured Text](docs/lreal-expressions.md#structured-text)
with mixed numeric tags and typed integer constants. `RunStDoubleNarrow`
demonstrates checked result conversion to DINT and REAL.
Enable `RunStRealWide` to try [mixed binary32 ST expressions](docs/real-expressions.md#structured-text).
Complete mixed-type arithmetic,
additional expression forms and native math flags remain unfinished.

[Numeric CASE selection](docs/st-case-selection.md) supports exact integer,
float32 REAL and binary64 LREAL comparisons with immediate lists, ranges and
first-match execution. **Integer lab** demonstrates mixed-width integer
selectors, adjacent ULINT and LREAL values, and ULINT-to-REAL midpoint rounding. **Text lab** demonstrates
float32 ranges and late-fault rollback.
[Temporary End](docs/ladder-loops.md#temporary-end-in-ladder-and-structured-text)
ends the current ladder or ST routine when reached. Execution resumes in the
caller or at the next scheduled program.

[Periodic task rate changes](docs/gsv-configuration.md#changing-a-periodic-task-rate)
use SSV with immediate GSV readback and a new release phase after the advance
commits. In **System lab**, enable ApplyFastRate to change FastTask from
10 ms to 20 ms.

[Task priority changes](docs/gsv-configuration.md#changing-a-task-priority)
use SSV and GSV for qualified Periodic and Event tasks. In **System lab**,
enable ApplySlowPriority to change SlowTask from priority 5 to 1. The next
advance uses the new order for coincident releases.

[Task watchdog settings](docs/gsv-configuration.md#changing-a-task-watchdog)
support SSV writes in exact microseconds and immediate GSV readback. In
**System lab**, enable ApplyWatchdog to change BackgroundTask's setting.
A command of zero selects the Continuous default of 5 seconds.

[Runtime task inhibition](docs/task-inhibition.md) adds SSV Task InhibitTask in
ladder and ST, live GSV readback, and rollback with task progress. **System lab**
provides independent controls for its Fast and Slow tasks.

[Program DisableFlag](docs/program-disable.md) pauses individual scheduled
Programs in ladder and ST while their Tasks continue releasing. **System lab**
demonstrates both controls, activation of a Program imported disabled, and
first-scan behavior. Ordinary Programs with an omitted Disabled field start
enabled in the emulator. AOIs can read their calling Program's flag through
GSV Program THIS.

[String and UDT queues](docs/record-queues.md) extend FIFO/LIFO to complete
matching records, including custom strings, arrays and exact 64-bit fields.
[Queue and CONTROL in the same UDT](docs/record-queues.md#queue-and-control-in-the-same-udt)
supports separate members for the array, CONTROL, input and output.
Choose **Record lab** to try part tracking, a stack and a text FIFO, including
[LREAL positions and exact time/date UDT fields](docs/record-queues.md#precise-positions-and-timestamps)
and [PID snapshots](docs/record-queues.md#pid-payloads) within part records.

[Ladder MCR](docs/master-control.md) supports conditional endings and zones
that continue through the end of a routine. RET, TND and BRK also follow
their rung-input rules inside a zone. JMP can leave an enabled zone or
target a labeled MCR opening rung. **Control lab** shows output clearing,
retained values, timer/counter behavior and whole-advance rollback.

[Structured Text timers](docs/st-timers.md) add TONR, TOFR and RTOR with logical
FBD_TIMER records, reset/retention, status bits and simulated elapsed time.
Choose **Timer lab** to compare on/off delays, pause/resume and fault rollback.

[Structured Text up/down counting](docs/st-counter.md) adds CTUD with logical
FBD_COUNTER records, sampled edges, reset, signed wraparound and rollback.
Choose **Counter lab** to try the count inputs and outputs.

[Structured Text edge one-shots](docs/st-oneshot.md) add OSRI/OSFI with logical
FBD_ONESHOT records, startup suppression, reached-call pulses and rollback.
Choose **Pulse lab** to try rising/falling edges and skipped calls.

[Structured Text analog scaling](docs/st-scaling.md) adds SCL with logical SCALE
records, range alarms, output limiting, status aliases and rollback.
Choose **Scale lab** to try raw/engineering ranges and invalid-range recovery.

[Structured Text signal conditioning](docs/st-signals.md) adds HLL limits, SNEG
selectable negation and SSUM weighted sums with three logical record types.
Choose **Signal lab** to combine limits, negation, selected gains and bias.

[Structured Text rate limiting](docs/st-rate-limiter.md) adds RLIM with a logical
RATE_LIMITER record, separate ramp rates, bypass and period/oversample timing.
Choose **Rate lab** to try ramps, timing diagnostics and clock rollback.
[S-curve lab](docs/s-curve.md) compares SCRV jerk, holds and ramp direction in ST and FBD.

[Ladder FOR/BRK](docs/ladder-loops.md) adds indexed subroutine loops, nested
early exits, shared limits and transactional rollback. Choose **Loop lab** to try
ascending/descending ranges and conditional breaks. The initial value, terminal
value, and step also accept grouped DINT words.

[Moving statistics](docs/st-moving-statistics.md) runs MAVE uniform and weighted
averages and MSTD population deviation in ST and FBD. Choose **Moving statistics lab**
to compare their outputs and inspect the REAL sample queues.

[Structured Text maximum/minimum capture](docs/st-capture.md) adds MAXC/MINC
with retained extrema, reset baselines and transactional history. Choose
**Capture lab** to try extrema, held resets, skipped calls and fault recovery.

[ST and FBD LPF software filtering](docs/st-low-pass-filter.md) supports three
filter orders with periodic and oversample timing, diagnostics, and rollback.
Choose **Filter lab** and set `CallGraph` to compare the two routines on a
step input. **High-pass filter lab** exercises HPF orders 1 through 3 in ST
and FBD. **Notch filter lab** compares orders 2 and 4 on a sampled signal.
**Lead-lag filter lab** compares first- and second-order LDL2 step responses.
**Timed lead-lag lab** compares LDLG using lead and lag times, gain and bias.
These instructions share a [bilinear solver](docs/st-low-pass-filter.md).
Native numerical parity remains unverified.

[Structured Text Boolean memory](docs/st-digital-memory.md) adds DFF/JKFF clocked
state and reset-/set-dominant latches with complements and transactional history.
Choose **Digital lab** to try clock edges, Clear, dominance and skipped calls.

[Structured Text accumulation](docs/st-accumulation.md) adds UPDN totals and
INTG timed integration with hold, initialization, limits, alarms and rollback.
Choose **Accumulator lab** to try both instructions. [FBD accumulation](docs/fbd-accumulation.md)
adds the same models to graphs, with an **FBD accumulation lab** for totals,
integration, initialization, holds and BOOL diagnostics. **Totalizer lab** compares
ST and FBD TOT with time scaling, start, stop, reset and target flags.
[Discrete device lab and Three-state device lab](docs/discrete-device.md) compare
D2SD and D3SD in ST and FBD with command permissives and simulated feedback.
[Pulse multiplier lab](docs/pulse-multiplier.md) compares PMUL rollover and
fractional pulse carry in both languages.

[Structured Text process signals](docs/st-process-signals.md) adds ESEL healthy-input
selection and DERV rate of change. Choose **Process lab** to try selection modes,
Program/Operator requests, bypass, timing and fault recovery. [FBD process signals](docs/fbd-process-signals.md)
add the same ESEL/DERV models to graphs, with an **FBD process lab**.

[Curves and transport delay](docs/st-curves-delay.md) supports FGEN piecewise
conversion and DEDT sampled delay in Structured Text and FBD. Choose **Curve
and delay lab** to switch curve tables and compare the two chains.

[ST and FBD PI regulation](docs/st-pi-regulation.md) shares a software regulator
with gain shaping, holds and output limits. Choose **Regulator lab** and enable
`CallGraph` to compare the two outputs on the same process error.
[Multivariable control lab](docs/multivariable-control.md) compares two coupled
process variables and three bounded outputs in ST and FBD.
[Coordinated control lab](docs/coordinated-control.md) compares three-output
allocation and limit handoff in ST and FBD.
[Internal model control lab](docs/internal-model-control.md) compares
first-order process prediction and disturbance correction in ST and FBD.
[Enhanced PID lab](docs/enhanced-pid.md) compares velocity-form regulation,
initialization and output limits in ST and FBD.
[Process alarm lab](docs/process-alarm.md) compares level alarms, deadband and
sampled rate of change in ST and FBD.
[Ramp and soak lab](docs/ramp-soak.md) compares an array-defined two-segment
process profile in ST and FBD.
[Position proportional lab](docs/position-proportional.md) compares open and close
pulses and feedback stops in ST and FBD.
[Split-range pulse lab](docs/split-range.md) shows the ST and FBD SRTP heating and
cooling outputs at the same simulated scan times.
[Second-order controller lab](docs/second-order-controller.md) compares SOC lag,
lead and integration in ST and FBD.

[Ladder PID](docs/ladder-pid.md) adds bounded P/PI/PID calculations, scaling,
limits, alarms and software manual tracking. PID journals changes to record
fields and DATA slots for scan rollback. [Derivative and deadband](docs/pid-dynamics.md)
include PV/error rates, a [modeled derivative smoothing filter](docs/pid-dynamics.md#derivative-smoothing)
and zero-crossing output holds.
[Numeric operands and tieback](docs/pid-operands.md) add integer PV/CV and hardware
manual mode. [PID record copies](docs/aggregate-copies.md#pid-records) support
matching COP/CPS, including nested UDTs, with independent destination solver history.
[PID zero fills](docs/aggregate-fill.md#pid-zero-fills) clear represented fields before
configuration or preset loading.
Choose **PID lab** for independent REAL/INT loops, preset/snapshot copies and Boolean mode
controls. [PV tracking and inhold](docs/pid-restart.md) add manual SP tracking and
explicit output-readback initialization. [One-way PID cascade](docs/pid-cascade.md)
and [ladder AOI PID](docs/aoi-pid.md) add master/slave scaling and independent
InOut/local records; module behavior, native filter coefficients and cascade feedback
remain unfinished.

[Numeric COP/CPS byte copies](docs/numeric-copies.md) preserve whole omitted
values across widths and preserve REAL and LREAL
bit patterns, including NaN payloads and infinities, across mixed-type copies
and partial destination writes. One-dimensional copies locate the requested
window directly, including when it starts near the end of a large array.
Matching flat arrays use a journaled bulk copy that preserves overlap behavior.
Ladder copies starting at a numeric UDT member account for alignment padding
and can reach adjacent fields in the base tag. Matching complete numeric
fields propagate forward through overlapping spans, including contiguous
records with mixed numeric types.
[Whole numeric UDT operands](docs/numeric-copies.md#whole-numeric-udt-operands-in-ladder)
can receive a raw byte buffer or the byte image of a different numeric UDT.
[Nested records with a supported layout](docs/numeric-copies.md#nested-records-inside-an-unqualified-parent)
can exchange bytes when the parent layout is unavailable. Ladder COP, CPS
and FLL can start at a whole record or numeric member and follow the
outermost supported layout within the operand's binding.
[Time and date fields in ladder UDTs](docs/numeric-copies.md#time-and-date-fields-inside-ladder-udts)
retain exact ticks and alignment in those byte copies.
[Whole string operands](docs/numeric-copies.md#whole-string-operands-in-ladder)
can copy LEN and all backing DATA bytes between strings and numeric buffers,
including predefined STRING_16 and STRING_32 and strings inside supported UDTs.
Ladder copies can also start at LEN, a DATA element or another numeric
member in the same layout.
[Packed scalar BOOL fields](docs/numeric-copies.md#packed-scalar-bool-fields-in-ladder)
and [BOOL member arrays](docs/numeric-copies.md#packed-bool-member-arrays-in-ladder),
along with [BIT mappings to hidden integer hosts up to 64 bits](docs/numeric-copies.md#explicit-bit-hosts-in-ladder),
can participate in byte copies of supported UDTs. When overlapping spans
cover matching complete packed fields, a forward copy can initialize
successive records from the first record.
Unused positions in a BOOL member array's final 32-bit word read as zero.
[Ladder TIMER and COUNTER byte copies](docs/numeric-copies.md#ladder-timer-and-counter-byte-copies)
transfer PRE, ACC and modeled status bits between numeric buffers and
12-byte records, including records inside UDTs.
[Ladder CONTROL byte copies](docs/numeric-copies.md#ladder-control-byte-copies)
also transfer LEN, POS and status flags used by sequencer and queue logic.
[Ladder AOI byte copies](docs/numeric-copies.md#ladder-aoi-byte-copies)
support qualified Local and InOut records, their numeric members and raw byte buffers.
[Ladder FLL member fills](docs/clipped-fills.md#packed-fields-in-ladder-member-fills)
can repeat a converted pattern through packed flags, string bytes and
TIMER, COUNTER or CONTROL records in the same base tag.
[Time and date fields](docs/clipped-fills.md#time-and-date-fields-in-ladder-member-fills)
within that span retain exact tick units and validate complete and partial writes.
[Whole-record FLL patterns](docs/aggregate-fill.md#packed-flags-in-whole-record-patterns)
also initialize packed BOOL arrays and named BIT fields in explicit numeric UDTs.
[REAL tag patterns](docs/aggregate-fill.md#aligned-numeric-record-patterns)
preserve stored infinity and NaN bits when filling a whole ladder record.
[A whole-record fill starting at a nested member](docs/aggregate-fill.md#starting-at-a-nested-record)
can reach later fields in the qualified enclosing layout.
[Whole UDTs with time and date fields](docs/aggregate-fill.md#whole-udts-with-time-and-date-fields)
use the aligned source byte pattern and validate each decoded tick value.
Whole TIMER, COUNTER and CONTROL records support the same pattern fills,
including records nested in qualified UDTs.
[Whole-string FLL patterns](docs/aggregate-fill.md#whole-string-patterns)
also fill the LEN word and every backing DATA byte in standard and custom strings.
An omitted source value marks all represented fields unknown in a qualified
[whole-record pattern fill](docs/aggregate-fill.md#record-contents-and-selection).
[Ladder AOI whole-record patterns](docs/aggregate-fill.md#ladder-aoi-local-and-inout-patterns)
work with Local tags and writable InOut records.
[AOI member fills](docs/clipped-fills.md#ladder-aoi-member-fills)
also support byte spans within the bound Local or InOut storage.
Choose **Byte copy lab** to inspect a packed
packet and see an integer bit pattern produce infinity.

[FBD bitwise operations](docs/fbd-bitwise.md) adds DINT AND/OR/XOR/NOT, masked
comparison MEQ and explicit-target MVMT. Choose **FBD bitwise lab** for bit
patterns, masked merging and BOOL-driven selector/timer behavior.

[FBD comparisons](docs/fbd-comparisons.md) run EQU/NEQ/GRT/GEQ/LES/LEQ/LIM
with REAL inputs and BOOL results. They accept NaN and signed infinity.
NaN clears both outputs on the LIM block. The **FBD comparison lab**
connects conditions to a selector and timer.

[ST/FBD target bit moves](docs/target-bit-moves.md) adds BTDT field transfer
and ST MVMT calls. Choose **Target bit move lab** to compare both languages
with dynamic bit positions, masks and explicit target values.

[FBD conversions](docs/fbd-conversions.md) include MOD remainder, TRN truncation
and TOD/FRD BCD conversion. A zero MOD divisor produces zero and records a
minor fault. Choose **FBD conversion lab** for remainder-to-integer and
packed BCD roundtrip examples.

[FBD advanced math](docs/fbd-advanced-math.md) adds roots, powers, logarithms,
angle conversion and trigonometry over the existing REAL records. Choose
**FBD advanced math lab** for connected angle conversions and domain recovery.

[FBD arithmetic](docs/fbd-arithmetic.md) adds finite REAL ADD/SUB/MUL/DIV/ABS/NEG
with typed logical records, retained prescan values and an **FBD arithmetic lab**.
FBD DIV and DIV_F return the typed dividend and record a minor fault for a zero
divisor. The DIV block clears EnableOut. Broader native fault and math-flag
behavior remain unfinished.

[FBD selector graphs](docs/function-blocks.md) add SEL/MUX, typed wires and
manual/automatic selection. Choose **FBD selector lab** to switch signal sources
and inspect the executing graph.

[FBD signal conditioning](docs/function-blocks.md) adds SCL, HLL, SNEG and SSUM
with connected enables and BOOL diagnostic outputs. Choose **FBD signal lab**
for a scale/limit/negate/sum chain.

[Stateful FBD blocks](docs/fbd-stateful.md) add TONR/TOFR/RTOR, CTUD and
OSRI/OSFI with shared clocks/edge histories and transactional rollback. Choose
**FBD timer/counter lab** to exercise pulses, counting and timer behavior.

[FBD rate limiting and extrema](docs/fbd-rate-capture.md) adds RLIM, MAXC and MINC
with shared ST history, BOOL diagnostics and the **FBD rate/capture lab**.

[FBD Boolean logic](docs/fbd-boolean.md) adds BAND/BOR/BNOT/BXOR plus
DFF/JKFF/RESD/SETD. Choose **FBD Boolean lab** for truth tables, sampled clocks
and dominant latches.

## Table of Contents

- [Conveyor demo](#conveyor-demo)
- [Release highlights](#release-highlights)
- [Background](#background)
- [Install](#install)
- [Usage](#usage)
- [Current Support](#current-support)
- [External Device Simulation](#external-device-simulation)
- [Development](#development)
- [Roadmap](#roadmap)
- [Maintainers](#maintainers)
- [Contributing](#contributing)
- [License](#license)

## Background

Studio5000Emulator is being built toward a custom Logix emulator, starting with
explicitly supported instructions and data types. It combines deterministic
local scans, a logic monitor, tag editing, coverage reports and protocol tracing.
Unsupported features are reported before execution where possible.

L5X execution uses Python's standard library. ACD import is optional and converts
a private copy through separately installed native tooling. The execution engine
runs independently after import and does not depend on FactoryTalk Logix Echo.

## Install

### Portable Windows executable

Download and open **LogixLab.exe** to launch the app in your browser. The
portable build includes the sample projects and runs L5X files without a
separate Python installation. ACD import uses the optional converter listed
below. [Windows releases and checksums](https://github.com/votecoffee/Studio5000Emulator/releases/latest)

### Run from source

#### Dependencies

- Windows and Python 3.13 for the tested source workflow.
- Optional ACD import: compatible Studio 5000/Logix Designer SDK tooling and an
  `l5xgit` converter. Configure it in **Import settings**, with
  `LOGIXLAB_CONVERTER`, or by placing `l5xgit` on `PATH`.
- Optional executable build: PyInstaller.
- Optional independent protocol probes: `pycomm3`.

```powershell
git clone --branch main https://github.com/votecoffee/Studio5000Emulator.git
cd Studio5000Emulator
.\INSTALL-AND-RUN.cmd
```

On Windows, double-click **INSTALL-AND-RUN.cmd** in the project root, or run it
as above. It finds Python 3.13 (installing it for the current user through
Windows Package Manager if needed), creates an ignored `.venv`, installs
PyInstaller there, builds the current source and opens LogixLab. Missing
dependencies require internet access. If `winget` is unavailable, install
Python 3.13 with pip and the Python launcher first.

Use `INSTALL-AND-RUN.cmd -InstallOnly` to prepare the executable without
launching a session. After setup, `START.cmd` opens the existing build;
rerun `INSTALL-AND-RUN.cmd` after updating the source to rebuild it.
ACD conversion and the optional VMware appliance need their separate setup.

No additional Python packages are needed to run L5X projects or bundled demos.
To run directly from source, use `py -3.13 -X utf8 source/launch.py`.
See [development guidance](docs/development.md) for optional tooling, including
an offline CIP capture inspector with bounded signed-envelope decoding for
connection research. Its format-4 reports preserve nested object paths and
requested attribute IDs while keeping symbols, values and raw bytes private by
default. These analysis features do not establish native Studio Go Online.
An optional [native SDK acceptance probe](docs/development.md#native-sdk-acceptance-probe)
records connection, tag-read, upload, download-preparation and online-edit attempts against the running emulator
using private ACD copies and reports.
The Linux appliance also exposes a documented subset of
[Ethernet diagnostic counters](docs/ethernet-counters.md) from its virtual NIC
driver. Ladder MSG can read the latest cached counters without querying the
driver during a scan. The API identifies unavailable fields and sample age.
Read-only [native inventory discovery](docs/native-inventory.md) now covers
source-checked empty I/O, alarm and Add-On Instruction catalogs.
[Data Logging and native policy diagnostics](docs/native-session-policy.md)
include acknowledgements that retain an existing source Timeline UID.
[Nested I/O Connection discovery](docs/io-connection-discovery.md) preserves
parent scope, and [native coordination](docs/programming-coordination.md)
provides an exclusive session lease and a source-backed Local link-address read.

[Source-equivalent download](docs/download-image.md#source-equivalent-installation)
validates the prepared object graph, typed values, settings and routine source
before replacing the loaded demo's interpreter state. Native compiled code stays
opaque. General replacement with another project remains unsupported.

[Remote Run/Program control](docs/controller-mode.md) starts and stops actual
scans, and local controls report the same state through the native endpoint.
[Run-entry initialization](docs/run-entry.md) rearms `S:FS` and performs bounded
prescan once per transition. Historical transfer checkpoints and their limits
are kept in the [connectivity history](docs/connectivity-history.md).

## Usage

Choose a bundled demo from **Examples** or open a complete L5X export. Check
**Coverage**, then use
**Step scan** or **Run**. Edit inputs in **Tag Watch** and inspect the logic trace.
**Program** stops continuous scans and preserves the current values. The same
state is used by native Remote Run/Program requests. Scanning runs in the app
and continues with the webpage closed.
Entering Run performs modeled prescan, which can reset non-retentive values and
execute enabled AOI Prescan routines. A preview or failed prescan restores the
previous instruction history and any file progress changed by the AOI routines.
Repeated Run requests do not repeat prescan.
During each simulation advance, LogixLab snapshots individual tags as the logic
writes to them or accesses their mutable records. A failed scan restores the
saved values. Change history compares only the tags captured during that advance.
Scan rollback also records only the instruction history entries it changes, such
as timer timestamps, alarm and PID state, Structured Text counter and one-shot
edges, and ladder file-instruction progress and retries.
For supported Studio edits, select **Connectivity → Allow supported Studio edits**
before connecting. This profile replaces an existing standard RLL routine in
**Program** mode. Changes stay in memory; reload the original project to restore
its logic. Native SDK import is tested; the Studio GUI edit workflow is unverified.
The browser title and header show the running app's full timestamp version;
the header also shows the PLC endpoint IP. On Windows,
its tray icon offers
**Open app** and **Quit LogixLab**; hover over it to see the version and session
address. The icon may appear under the taskbar's hidden-icons arrow.

Use **End session** or **Quit LogixLab** to stop the app and its protocol endpoint.
Closing a browser tab leaves the app running; reopen it from the tray. `--no-tray`
disables the icon for headless runs.

Original project files are preserved. Settings and imported copies normally live
under `%LOCALAPPDATA%\LogixLab`; `--data-dir` selects another private directory.

For a separate PLC IP while Linx retains the host's port 44818, use the optional
[VMware host-only appliance](docs/vmware-appliance.md). After preparation,
`START-VM.cmd` starts it with a localhost browser tunnel and Windows tray controls.
On Windows, its SSH tunnel and helper commands run without console windows.
The appliance answers ICMP ping on its guest IP for IP-scanner discovery. See
[ping and IP scanners](docs/vmware-appliance.md#ping-and-ip-scanners) for the
network to scan. The executable, tray, browser tab and webpage use the PLC
simulator icon bundled with the app.

### CLI

Start a demo with checkout-local session storage:

```powershell
py -3.13 -X utf8 source/launch.py --sample TextLab --data-dir .local/session
```

Generate an offline coverage report:

```powershell
py -3.13 -X utf8 source/launch.py --report source/samples/TextLab.L5X
```

Start the Network Lab's read-only EtherNet/IP endpoint:

```powershell
py -3.13 -X utf8 source/launch.py --sample NetworkLab --eip-port 44818 --eip-profile logix-v35-l85e --data-dir .local/network-session
```

The HTTP UI binds to `127.0.0.1`. The protocol endpoint defaults to that address;
**Bind IP** or `--eip-bind` selects another IPv4 address belonging to this PC.
See [Linx coexistence](docs/connectivity.md#linx-coexistence-and-addresses) if
another application owns port 44818. Protocol access starts disabled unless
requested. Tag writes require **Allow tag writes** or
`--eip-writes`. Use the **Connectivity** tab to start/stop the endpoint and export
its trace. See [connectivity documentation](docs/connectivity.md) for the supported
services, identity profiles and remaining Studio handshake work.
Unsupported attribute reads now show their object, field IDs and read counts in
Connectivity, with the full bounded summary in the exported trace.
For saved upload exchanges, [Change Log sequence inspection](docs/native-change-log.md#inspect-a-saved-sequence)
checks cursor links, repeated queries and rejections offline. It keeps opaque
records separate from demonstrated history or native upload acceptance.
Linux endpoints can restart on the same IP and port after closing connected
clients; a conflicting active listener still prevents startup.

### Build an executable

```powershell
py -3.13 -m pip install pyinstaller
powershell -NoProfile -File source/build.ps1
.\dist\LogixLab.exe
```

The build places the executable under `dist/`. `START.cmd` launches that build.
Source-authored L5X demos are bundled; generated ACD files are kept local.

## Current Support

| Area | Available behavior |
| --- | --- |
| Projects | v35 L5X import; optional native ACD-to-L5X conversion on a copy |
| Execution | Supported RLL/ST forms, routine calls, AOIs and deterministic Continuous/Periodic releases and qualified immediate/deferred EVENT dispatch |
| Inspection | Coverage checks, tag watch, traces, snapshots and routine harnesses |
| EtherNet/IP | Unicast and Linux broadcast discovery, sessions, Class 3 messaging and atomic tag services |
| Connected reply sizes | Standard/Large Forward Open replies use their negotiated size up to 4,000 bytes, including sequence and signed-message overhead |
| Atomic transfers | Reads/writes, fragmented transfers and integer OR/AND mask updates |
| Structured transfers | Aligned numeric UDTs, explicit user LEN/DATA strings, packed Boolean flags and fragmented reads/writes |
| Native compatibility | Experimental anonymous metadata/tag reads and bounded Run/Program control; fresh keys, checked single/batch MACs and counters; peer authentication unverified |
| Offline protocol analysis | `0x36`/`0x37` singles, `0x38` batches, observed `0x39` transfers and `0x3A` read chunks with bounded detached assembly; decoded captures never execute |
| ACD correlation | Source-bound Change Log identifiers and TagInfo symbol IDs; controller/program instance paths use imported IDs; native SDK passes project identity comparison for the tested demo |
| Upload discovery | Existing-project SDK upload verified for bounded fixtures; a value snapshot retains Online correlation using a matching saved baseline. An Offline Program rebuild saves/reopens without that baseline and requires a download before Online. Direct general uploaded-project saving and arbitrary projects remain unfinished |
| Download preparation | Three source-checked batches, task/controller/setup metadata, Map and Change Log headers, and bounded installation with exact scalar, numeric-array, supported structure and structure-array values; general project replacement remains unsupported |
| Routine metadata | Original scoped Type/instance values, opaque source metadata, live header references and guarded ordinary RLL edit/pause/unsigned state; compiled logic and native signature verification remain unavailable |
| AOI metadata | Original definition and scoped Routine IDs, clean model state, explicit revision/vendor headers and available Routine descriptions; compiled definitions and native AOI edits remain unavailable |
| Native status | Source-checked empty I/O force/LED and SFC force status; module connections, SFC forcing and force writes remain unsupported |
| PLC message mapping | Source-checked empty PCCC mapping descriptors; configured mappings and PCCC commands remain unsupported |
| Time Sync | Source-backed PTP enable/priorities, read-only local UTC time and explicit unsynchronized/empty-port state; PTP networking remains unsupported |
| Catalog refresh | Controller class revision/inventory and source-bound comparison tokens |
| Identity revisions | Read-only virtual hardware revision and profile firmware build, alongside source-based major/minor revision |
| Controller configuration | Source-backed legacy SecurityCode, name/description and read-only pass-through configuration; limited Metadata Definition discovery; security enforcement and pass-through routing remain unsupported |
| Change detection | Explicit source mask and simulator-owned Audit Value. [GSV reads](docs/controller-gsv.md#destinations-and-execution) populate omitted destinations when reached. SDK mode/import updates and upload field reads verified on `.144`. State Detection signatures remain unsupported. |
| Get System Value | Ladder/ST audit values and [Task/Controller settings](docs/gsv-configuration.md). Prior `.145` native acceptance applies to audit reads. Qualified Standard tasks support [inhibition](docs/task-inhibition.md), [Periodic rate changes](docs/gsv-configuration.md#changing-a-periodic-task-rate) [task priority changes](docs/gsv-configuration.md#changing-a-task-priority) and [watchdog settings](docs/gsv-configuration.md#changing-a-task-watchdog). |
| Software device metadata | Read-only location/locale and empty trusted-slot/operator state, explicitly identified as emulator defaults |
| File Manager | Read-only class discovery; reports zero emulated storage devices |
| Network metadata | Read-only CIP port/node addresses, IPv4 status/configuration, verified Linux DHCP/DNS flags and actual adapter MAC |
| Device locator | Network-triggered blinking webpage banner with timed expiry and cancellation |
| Studio online | Native SDK Go Online, bidirectional Run/Program control, Go Offline, installed scalar BOOL/SINT/INT/DINT/LINT/REAL reads and bounded source-equivalent transfers verified for demo and expanded fixtures; Studio GUI acceptance and general tag/rung monitoring remain unverified |
| Supported routine edits | Opt-in Program-mode Standard RLL replacement, including logic changes around existing import-time preset instructions. Tested SDK imports include consecutive edits, replacement across routines, and reconnection with the updated project. Supports edited L5X working-copy export |

Coverage depends on the actual project and execution scope. Preemptive/event scheduling,
motion, physical I/O, CIP Safety, FBD/SFC and broad native runtime parity remain
outside the current model. Unknown data and unsupported forms are not silently
replaced with assumed behavior.

Read the [execution model](docs/execution-model.md) before interpreting scan
results, and the [protocol contract](docs/connectivity.md) before using clients.

### External Device Simulation

The **Device I/O** tab enables queued external input writes. External monitors
read consistent cached snapshots without taking the scan lock. A separate MQTT
bridge distributes tag values and accepts atomic input batches from robot,
servo and other device simulators. Writes apply between scans, with scoped
tokens, expiry, duplicate detection and queued/applied/rejected acknowledgements.

See [setup, MQTT topics and the HTTP API](docs/device-io.md). The MQTT dependency
is optional; the app runtime remains standard-library-only. OPC UA/DDS adapters
and a SQL historian are future extensions of the same interface.

## Development

The code, public L5X fixtures, tests and browser assets are under `source/`.
Shared technical documentation is under `docs/`. Build output goes to `dist/`.
See the [community project assessment](docs/community-projects.md) for reusable
components, licensing and conversion-validation results.

Run the behavioral suite from the repository root:

```powershell
Set-Location source
py -3.13 -X utf8 -m unittest discover -s tests -v
```

With Node.js installed for development, run the dependency-free viewer checks
from the project root:

```powershell
node --test source/tests/web/*.test.cjs
```

The `26.1207.083756` Windows regression checkpoint passed 7,679 Python tests
with two platform skips. All 111 viewer tests passed.
See the [validation details](docs/development.md#run-and-test) and
[viewer architecture and planned graph editor](docs/logic-viewer.md).

Store machine-specific notes, private PLC files, settings, captures and test
receipts in ignored `.local/` storage. Generated builds and local reports are
excluded from Git. See [CONTRIBUTING.md](CONTRIBUTING.md) for checks and repository
conventions.

## Roadmap

1. Establish runnable core coverage for ladder, Structured Text, FBD and SFC.
   Exercise each language in a normal scheduled Program and in mixed-language
   projects.
2. Fill the largest remaining language gaps, including common ladder and ST
   instruction forms, additional FBD blocks and feedback endpoints, and SFC branching
   and actions.
3. Qualify detailed operand, status, fault and lifecycle behavior against
   explicit fixtures and reference evidence.
4. Build generic cyclic I/O and device models, including EDS mappings, POINT I/O
   and FANUC handshakes; then virtual drive/motion execution.
5. Qualify mixed-feature projects with explicit conformance evidence.
6. Resume broader Studio uploads/downloads and the complete online-edit lifecycle.

Follow the [full-emulation tracker](https://github.com/votecoffee/Studio5000Emulator/issues/1).

The [full remaining-work inventory](docs/emulation-coverage.md) includes current
limitations and specialized controller profiles. The [milestones](docs/roadmap.md)
define acceptance gates. Preserve existing connectivity and external HTTP/MQTT
interfaces while executing this plan.

## Maintainers

[@votecoffee](https://github.com/votecoffee)

## Contributing

Questions, bug reports and pull requests are welcome through
[GitHub Issues](https://github.com/votecoffee/Studio5000Emulator/issues) and
[pull requests](https://github.com/votecoffee/Studio5000Emulator/pulls).
Please read [CONTRIBUTING.md](CONTRIBUTING.md), use minimal synthetic fixtures,
and include relevant verification with changes.

## License

[MIT](LICENSE) © 2026 votecoffee.
