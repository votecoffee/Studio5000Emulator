# Function block signal execution

The v35 ControlLogix 5580 software profile executes a limited FBD graph containing
`SEL`, `MUX`, `SCL`, `HLL`, `SNEG`, `SSUM` and the six
[timer/counter/one-shot blocks](fbd-stateful.md). Choose **FBD selector lab** for
manual/automatic selection or **FBD signal lab** for a scale/limit/negate/sum chain.
[Boolean logic/memory](fbd-boolean.md), [rate limiting/extrema](fbd-rate-capture.md)
and [accumulation and totalization](st-accumulation.md) with [process signals](fbd-process-signals.md) and [basic arithmetic](fbd-arithmetic.md) plus [comparisons/limits](fbd-comparisons.md) and [bitwise/masked operations](fbd-bitwise.md) plus [advanced math](fbd-advanced-math.md) and [conversions/remainder](fbd-conversions.md) plus [target bit moves](target-bit-moves.md) and the shared [LPF/HPF/NTCH/LDL2/LDLG](st-low-pass-filter.md) and [PI](st-pi-regulation.md) solvers plus [moving statistics](st-moving-statistics.md#function-block-diagram) and [curves and delay](st-curves-delay.md#fbd-function-generator) plus [D2SD and D3SD](discrete-device.md) and [PMUL](pulse-multiplier.md) and [SCRV](s-curve.md) plus [SOC](second-order-controller.md) and [SRTP](split-range.md) and [POSP](position-proportional.md) plus [RMPS](ramp-soak.md) and [ALM](process-alarm.md) plus [PIDE](enhanced-pid.md) and [IMC](internal-model-control.md) plus [CC](coordinated-control.md), [MMC](multivariable-control.md), [HMIBC](hmi-button.md), and [ALMD and ALMA](ladder-alarm.md#structured-text-and-function-block-diagram) bring the inventory to 90 blocks. Other FBD instructions and complete native
graph semantics remain unfinished.

## Supported graph

MAVE, MSTD and DEDT use named array bindings on the Block element. A required
StorageArray holds samples. MAVE can also use an optional WeightArray. FGEN binds two X/Y tables
or a single table through its own named array operands. Moving statistics lab and
Curve and delay lab compare the blocks with Structured Text. [Array binding syntax](st-moving-statistics.md#function-block-diagram)

One unprotected `FBDContent` may contain multiple sheets in file order. Each sheet
supports `IRef`, `ORef`, `Block`, `Function`, `AddOnInstruction`, `Wire`, `FeedbackWire`,
and named `ICon` and `OCon` connectors.
L5X `TextBox` notes keep their text and sheet position, and an `Attachment` draws
a dashed line to its element on the same sheet. The **Comments** toggle controls
both. Notes never participate in the scan. [Rockwell Import/Export manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=242)
An FBD `JSR` can call another routine in the same Program. FBD subroutines
receive parameters with `SBR` and return them with `RET`.
SEL uses a logical `SELECT` record and MUX uses `MULTIPLEXER`.
SCL uses `SCALE`; HLL/SNEG/SSUM reuse `HL_LIMIT`, `SELECTABLE_NEGATE` and
`SELECTED_SUMMER`. Their numerical/status calculations are shared with the
[existing ST models](st-signals.md), including [scaling](st-scaling.md).
Drawing IDs must be unique unsigned integers on each sheet. The simulator assigns
distinct trace IDs when drawings on different sheets reuse an ID. Coordinates
are bounded to 10000. Each routine can have up to 512 sheets, 512 nodes and 4096 wires.

Wires connect elements on the same sheet. One wired `OCon` can drive several
`ICon` connectors by name within a routine, on the same sheet or across sheets.
Names match case-insensitively. Signals retain their type across connectors and
depend on the producer even if its sheet appears later. Duplicate producers,
unmatched or unwired connectors, and cycles among current-value wires are rejected before execution.
The viewer shows each sheet with its description and connector names.

References accept static scalar BOOL, signed and unsigned integers, REAL, LREAL and
[time/date values](#time-and-date-wires). Program-local tags, aliases and
static nested/array members work. Built-in block inputs, AOI inputs, and
output references support [numeric wire conversions](#numeric-wire-conversions).
Program routines and FBD AOI bodies also support indexed scalar
[inputs](#indexed-input-references) and [outputs](#indexed-output-references).
JSR, SBR and RET wires can use indexed scalar parameters. Every ORef needs
one input. Unwired block input pins use
the record's current value. Unwired EnableIn is true on each reached invocation.

IRefs and feedback source pins are sampled once before blocks execute. Current-value wire
dependencies determine block order, with numeric drawing ID as a deterministic tie rule. Block outputs
are captured after each block; ORefs are written after all blocks. This software
policy has not been compared with native execution order. Backing records must
be distinct. IRefs can read a scalar member of a backing tag, directly or
through a fixed alias. They can also read a scalar tag used by an ORef. Each
IRef samples at routine entry, so it sees updates from the preceding call even
when the caller runs the routine twice in one controller scan. ORefs require
distinct destinations outside the blocks' backing records and storage arrays.

[Boolean logic and memory](fbd-boolean.md) adds BAND/BOR/BNOT/BXOR and
DFF/JKFF/RESD/SETD, with strict BOOL pins and shared latch/clock state.

## Block behavior

| Block | Behavior |
| --- | --- |
| AND / OR / XOR / NOT / MEQ / MVMT | Signed DINT bitwise results, BOOL masked equality and explicit-target merging; per-family prescan rules. |
| EQU / NEQ / GRT / GEQ / LES / LEQ / LIM | REAL comparisons and inclusive/reversed limits with BOOL Dest and retained prescan values. NaN clears both Dest and EnableOut for LIM. |
| BTDT | DINT bit field transferred into explicit Target; shared ST model, dynamic positions/length and clipped destination excess. |
| MOD / TRN / TOD / FRD | Finite REAL remainder, typed REAL-to-DINT truncation and shared DINT BCD conversion; excluded ranges fail transactionally. |
| SQR / LN / LOG / XPY / DEG / RAD / SIN / COS / TAN / ASN / ACS / ATN | Finite REAL host math shared with ladder; float32 block boundaries and transactional domain failures. |
| ADD / SUB / MUL / DIV / ABS / NEG | Finite REAL math with typed records and retained prescan values; native minor-fault/overflow cases remain excluded. |
| SEL | SelectorIn false selects In1; true selects In2. |
| MUX | Selector 1 through 8 selects the corresponding REAL input. Invalid selectors set Status to 3 and retain the previous enabled output. |
| SCL | Scale raw values into engineering units, optionally clamp raw excursions, and report strict raw-limit alarms/invalid ranges. |
| HLL | Both/high/low limiting with inclusive active alarms and selector/range diagnostics. |
| SNEG | Select the input or its negation. |
| SSUM | Sum selected input/gain pairs in index order, then add Bias. |
| TONR / TOFR / RTOR | Shared logical timer models with explicit elapsed-time and reset/pause/off-delay policies. |
| ESEL / DERV | Shared enhanced healthy-input selection, request arbitration and rate-of-change history. |
| UPDN / INTG | Shared per-call accumulation and trapezoidal integration with initialization, holds, limits and diagnostics. |
| RLIM | Shared ramp/bypass and simulated/oversample timing, with BOOL diagnostics; RTS remains blocked. |
| MAXC / MINC | Retained finite REAL extrema and level-sensitive reset baselines. |
| CTUD | Sampled up/down count edges, reset, DINT wrap and done/overflow/underflow state. |
| OSRI / OSFI | Sampled rising/falling pulses and startup suppression. |
| Connected EnableIn false | Clear enables and retain outputs, status and hidden output history. |

Status aliases are BOOL source pins: MUX InstructFault/SelectorInv; SCL
InstructFault/InRawRangeInv; HLL InstructFault/LimitsInv/SelectLimitInv. They can
drive BOOL ORefs or downstream BOOL inputs. They cannot be driven as inputs.
Unknown Status bits remain unknown and cannot be published as FALSE.
FBD_TIMER additionally exposes InstructFault/PresetInv as BOOL output pins.

An enabled invalid MUX selector uses zero before its first enabled execution.
Subsequent invalid selectors use retained internal output, independently of
direct writes to the visible Out member. Status aliases `InstructFault` and
`SelectorInv` address bits 0 and 1. A valid selection clears those diagnostics.
Only consumed selectors, connected enables and selected values must be known;
unknown unselected inputs can travel on wires. An unknown published output or
nonfinite consumed REAL faults the advance instead of becoming a known zero.

Math/comparison/conversion and AND/OR/XOR/NOT/MEQ prescan retain enables/Dest; MVMT/BTDT and
other qualified blocks clear enables.
Prescan does not copy wires or publish outputs. Run entry
clears hidden output history. Skipped routine calls retain state. Existing RLL/ST
callers, routine harnesses and Standard Continuous/Periodic/instruction-only Event
tasks can execute these graphs. Nodes and wires share the instruction budget.
Whole-advance rollback includes values, selector history and scheduling state;
detached replacement of a supported RLL caller retains graph history.

## Multi-sheet lab

Choose **Examples → Multi-sheet FBD lab** to open `FBDMultiSheetLab.L5X`.
Step once to see `Scale` on Sheet 2 publish `Scaled` to both connectors on
Sheet 1. The starting `RawValue` of 6 produces `MirroredValue` of 12 and
`AdjustedValue` of 13. Change `RawValue` or `Offset` and step again to see
both outputs update.

### Read and write a tag in one invocation

Both sheets read `AdjustedValue` through IRefs while Sheet 1 writes that tag
through an ORef. After the first step, `AdjustedValue` is 13,
`PreviousAdjustedValue` is 0, and `AdjustedDelta` is 13. Change `RawValue`
to 8 and step again. The values are 17, 13, and 4. The SUB block gets the
current adjustment through a wire connector and the previous value through
its IRef. [Rockwell FBD data latching](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm009_-en-p.pdf#page=9)

### Indexed input references

In **Multi-sheet FBD lab**, open Sheet 4. The input `OffsetLookup[LookupIndex]`
selects a REAL offset and latches it at routine entry. The three offsets are
`0.5`, `1.5`, and `-1.5`. With `OffsetCounts` at 2, selecting indices
0, 1, and 2 publishes `RoundedValue` as 2, 4, and 0, respectively.

The emulator checks integer subscript expressions at import and reads their
current values when the program routine runs. An out-of-range or unknown index
rolls back the advance. Indexed IRefs require an explicitly indexed scalar
reference on a fixed base. A local AOI reference can use a subscript written
in the AOI body. Dynamic indices in alias definitions remain outside this
profile. [Rockwell indirect array addressing](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=86)

### Indexed output references

Sheet 4 also sends `RoundedValue` to the array element
`RoundedBySlot[OutputIndex]`. Set `LookupIndex` to 1 and `OutputIndex` to 2,
then step with `OffsetCounts` at 2 to store 4 at `RoundedBySlot[2]`.

The emulator resolves the output addresses after the blocks execute and
before publishing any ORef. An index changed by a block is visible then.
An ORef that updates an index takes effect on the next call. An invalid
index or an overlap between resolved outputs rolls back the advance.
An ORef can share a base array with a writable AOI `InOut` when at least
one of the two addresses uses a live index. At publication, the emulator compares the ORef destination with
the element bound when the AOI ran. A collision rolls back both writes.
Other live bindings and wired parameters still require separate storage.
An AOI can write a local array alongside a separate
nested block record in the same instance. [Rockwell FBD execution order](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm009_-en-p.pdf#page=18)

### Numeric wire conversions

In **Multi-sheet FBD lab**, open Sheet 4. A DINT `OffsetCounts` feeds
the REAL input of `RoundInput`. Its REAL output feeds the DINT
`RoundedValue`. At 2 counts, the block computes 2.5 and publishes 2.
Set `LookupIndex` to 0 and `OffsetCounts` to 3. Step to see the block compute
3.5 and publish 4.

On the same sheet, SINT `SignedByte` fans out to a DINT ORef and the DINT
input of `WordNot`. For `-1`, the ORef stores `-1` in `WidenedCount`.
The NOT block receives `255` and publishes `-256` in `InvertedPattern`.

Built-in block inputs, AOI inputs, and ORefs support conversions among integer,
REAL, and LREAL types. A named connector carries the source type, so each
receiver converts independently. An AOI output retains its declared type
until a receiving pin or ORef converts it. Ordinary integer wires preserve
the numeric value.
The supported AND, OR, XOR, NOT, MEQ, and MVMT blocks zero-extend narrower
integer inputs and preserve bits on equal-width integer inputs.
Floating-point to integer conversion rounds nearest, with ties to even.
The emulator rolls back the advance if a numeric result exceeds the
destination range. BOOL wires require matching types. AOI `InOut` arguments also require matching types. Tagless numeric
functions apply their own operand
promotion. [Rockwell data conversion rules](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/data-conversions.html)

An ORef can publish runtime NaN or signed infinity from a REAL or LREAL wire
to a REAL or LREAL tag, including a selected array element. Wired JSR
inputs, RET sources, and AOI input pins also preserve these values when
both wire endpoints are floating-point. This preserves
the result of a ladder calculation when an FBD routine forwards it to
other logic. Conversion to an integer remains checked and rolls back the
advance for these values. This behavior has been verified in the emulator.

For example, a REAL tag wired to a DINT AOI input supplies `2` for `2.5`
and `4` for `3.5`. A feedback wire from the DINT output to a REAL input
converts the value captured at routine entry. [Rockwell AOI parameter guidance](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=64)

### Time and date wires

In **Multi-sheet FBD lab**, open Sheet 3 and step once. The wire from
`RecordedAt` to `TimestampTicks` copies the exact LDT tick count into a
LINT for use by legacy logic. The other wire converts 25,001 microseconds
in `CycleDelay` to 25,001,000 nanoseconds in `CycleDelayNs`.

An IRef can supply a time/date tag or a typed literal. IRef-to-ORef moves
can change precision within the same duration or date family. Narrowing
requires an exact result within the destination range. DT and LDT can
also exchange raw ticks with LINT. Wired JSR, SBR and RET accept matching
time/date parameter tags and report exact tick counts in the pin monitor.
Wires driving JSR inputs and RET sources, and wires from SBR or JSR
outputs to ORefs, can convert duration or date precision when the result
is exact and within range. They can also bridge
raw date ticks to or from LINT. FBD AOI
Inputs and Outputs also use the shared conversions, including wires inside
nested FBD AOIs. A conversion that loses precision or exceeds the destination
range rolls back the advance.
These wires and calls are emulator extensions to the v35 profile. The
installed v35 help excludes time/date operands in FBD. The v37 help
lists time/date wire moves and calls, so check the target version
before transferring a project. [Rockwell v37 time and date data types](https://www.rockwellautomation.com/en-se/docs/studio-5000-logix-designer/37-00/contents-ditamap/time-and-date-data-types.html)

## Feedback lab

Choose **Examples → FBD feedback lab**. The ADD block takes the value held by
`Correction.Dest` at routine entry and adds `Increment`. The SUB block takes
that scan's sum and subtracts `Trim`. The saved correction value is 10,
so three steps display `Accumulated` values of 12, 14 and 16. Turn off
`ExecuteGraph` to skip the call and hold the total.

Sheet 2 passes that same delayed signal into a tagless ADD_F. Its
`PreviousCorrection` output reads 10, 12 and 14 on those three calls.
The function uses the sampled value even if the SUB block has already run.
`LatchedCorrection` shows the same values through an IRef reading
`Correction.Dest`. A wire from the SUB pin to `Accumulated` carries the
current result. [Rockwell FBD data latching](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/function-block-attributes/latching-data.html)

The dashed wire shows an L5X `FeedbackWire`, corresponding to **Assume Data
Available** in Studio 5000. A wire from a block's output to its own input also
uses the sampled value. A named connector can carry a delayed signal
across sheets when the wire into the receiving block, function, JSR or RET is
marked as feedback. A backed block can feed JSR's `EnableIn` or a wired input
parameter. A wired RET source can use the same delayed signal. The emulator
uses the value sampled at routine entry even when the producer has already
executed. Native Studio 5000 import and execution for these call endpoints
remain unverified.
Feedback takes its initial value from the backing record after prescan and
resamples that record on each reached call. It shares the existing tag rollback
if the advance fails. [Rockwell FBD programming manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm009_-en-p.pdf#page=16)

A loop through multiple blocks needs a current-value wire as well as a
feedback wire. A loop made entirely of feedback wires is a coverage blocker,
including when its wires cross sheets through named connectors. The report
includes the drawing IDs on the loop. A single block can still feed its own
input with its previous output. [Rockwell execution order](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/function-block-attributes/order-of-execution.html)

## Subroutine lab

Choose **Examples → FBD subroutine lab**. The diagram calls `ComputeScale` in
Structured Text with two DINT inputs. That routine sends the product through the
`PublishValue` FBD subroutine and calls ladder logic to count the completed call.
One step returns 21 in `ScaledValue` and increments
`CompletedCalls`. Set `ExecuteCall` false to skip the call and retain both values.

L5X `JSR` elements name the target in `Routine` and list space-separated tag
operands or supported literals in `In` and writable return destinations in
`Ret`. They share the existing JSR contract for parameter validation and
copying. Ladder, Structured Text, FBD and [SFC targets](sequential-function-charts.md#parameters-on-a-called-chart)
can receive and return parameters. The optional
`EnableIn` wire must carry BOOL and defaults true when unwired. Calls share the
existing reachability, recursion, nesting and rollback checks. Prescan covers
reachable targets without performing the call or transferring parameters.

One FBD `SBR` receives its values before the diagram samples its input and
feedback references. One `RET` returns values after the output references are
published. Both execute at these boundaries regardless of sheet placement or
drawing ID. Transfer operands are tag references with static indices, or
supported literals where readable. The unwired boundary form uses `In` for
`SBR` and `Ret` for `RET`. The importer also accepts the reversed attribute
names listed in the Import/Export manual when only one list is populated.
[Rockwell JSR, SBR and RET reference](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/program-control-instructions/jump-to-subroutine--jsr---subroutine--sbr---and-re.html)

### Wired subroutine parameters

A wire that converts NaN or signed infinity to an integer reports the
destination and both declared types. The scan rolls back before the failed
transfer can publish a result.

Open **Examples → FBD wired subroutine lab** and step once. The caller's
JSR sends 7 into the subroutine, where SBR feeds `MUL_F`. RET sends
21 back to the JSR output wire and `Published`. Clear `ExecuteCall` to
hold the result while changing `RawValue`. Re-enable the call to see
the new result. Select a transfer node in the Logic Monitor to see its
last wired values.

Use the configured parameter name as the wire endpoint. Wires can drive JSR
input tags and RET source tags, and can read JSR return tags and SBR input
tags. Each wired parameter uses a scalar BOOL, integer, REAL, LREAL or time/date
address. Numeric wires driving JSR inputs and RET sources use the same
checked conversions as numeric output references. The transfer between
caller and callee still requires matching parameter types. Named connectors can carry the values
across sheets. An enabled JSR copies its wired inputs before the call and
publishes the resulting output values afterward. An indexed JSR output such
as `Results[Slot]` reads the destination selected at call entry, even when
the subroutine changes `Slot`. A disabled JSR reads the saved value at the
currently selected output address. An indexed SBR output reads the cell
selected when inputs were received. RET receives its wired values after
graph execution. For wire-driven JSR inputs and RET sources, the emulator
selects every destination before writing any of those parameters. The transfer
then uses the same selected cells even if one wire updates another wire's
index. Parameter wires and ORefs can write distinct cells in the same array.
The emulator compares the cells selected at each write phase and rolls back
the scan if they overlap. An IRef can read the same cell a wired JSR input or
RET source will update. It latches both the selected cell and its value before
those wires write, using the value available after any SBR input copies.
Writable AOI InOut bindings and wired JSR inputs or RET sources may use
distinct elements of the same array. The emulator checks the addresses as
the writes are reached and rolls back the scan if they overlap. Indexed
parameter writes still require separate storage from backing records and
constant InOut bindings. Prescan
skips the data transfers. Native import and execution of indexed wired
endpoints remain unverified.
[Rockwell FBD subroutine example](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/program-control-instructions/jump-to-subroutine--jsr---subroutine--sbr---and-re.html)

## Tagless function lab

Open **Examples → FBD function lab** and step once. The first sheet divides
`RawCount` by `UnitsPerBatch` and publishes 3 complete batches. The second adds
the calibration offset, giving 3.5, and compares it to the target of 4.0.
Set `RawCount` to 19 and step again to turn `AtTarget` on. Select a function in
the Logic Monitor to inspect its last input and output values.

The executable v35 5580 profile covers 37 tagless functions within the
operand profiles described here, including [`ATAN2_F`](math-operations.md#two-argument-arctangent).
`ADD_F`, `SUB_F`, `MUL_F`, `DIV_F` and `MOD_F` use two input pins.
`ABS_F` and `NEG_F` use one. The six comparison forms are `EQU_F`, `NEQ_F`,
`LES_F`, `LEQ_F`, `GRT_F` and `GEQ_F`. Comparisons output BOOL. The other
end of an outgoing wire must accept the inferred type.

### Wide numeric arithmetic and comparisons

Sheet 3 compares `LifetimeCount` (ULINT) to `LifetimeTarget` (LINT).
The starting values differ by one, and `BeyondLifetimeTarget` turns on.
Set `LifetimeCount` to 9007199254740992 and step again to clear the
flag. The same sheet adds one with `ADD_F` and publishes the exact ULINT
result in `NextLifetimeCount`. The pin monitor displays 64-bit integers
as exact decimal values.

The binary arithmetic functions, `NEG_F`, comparisons and `LIM_F` use
the highest-ranked numeric input type, with DINT as the minimum.
`ABS_F` retains the input type, including narrow integers. Integer
division truncates toward zero, and the remainder follows that quotient.
REAL and LREAL use their declared floating-point precision. The emulator rolls back an advance
if a promoted value falls outside its type, such as a negative LINT
promoted to ULINT. [Rockwell FBD function overloading](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/compute-math-instructions/function-overloading.html)

Functions execute when reached, with every pin wired and no backing tag or
enable pin. Named connectors carry their outputs across sheets. Functions can
receive feedback from a backing record. With a zero divisor, DIV_F publishes
the promoted dividend and MOD_F publishes typed zero. Both continue the advance
and record Type 4 Code 4 in a scheduled Program. Unknown inputs and finite-range
overflow roll back the advance. Additional operand types and native fault
behavior remain open.
[Rockwell FBD programming manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm009_-en-p.pdf#page=22)
[Rockwell L5X Function element example](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=245)

## Tagless logic function lab

Open **Examples → FBD logic function lab** and step once. The sample accepts
the default status word and input value. Set `StatusWord` to 1, set
`SampleValue` outside 2–8, or turn on `Inhibit` to see `Accepted` clear.
Select a gate or comparison to inspect last-scan pin values.

`BAND_F`, `BOR_F` and `BXOR_F` take two BOOL inputs, `In1` and `In2`.
`BNOT_F` takes one BOOL input, `In`. All four publish `Out`.
`AND_F`, `OR_F`, `XOR_F`, and `NOT_F` accept signed and unsigned
integers, REAL, and LREAL. The emulator uses the same conversion as ladder.
It rounds REAL to DINT and LREAL to LINT at their declared source precision,
with ties to even. Results use DINT, UDINT, LINT, or ULINT according to the
highest-ranked converted input. Promotion zero-fills above each converted
or declared integer width. `NOT_F` complements the entire promoted word.
Nonfinite and out-of-range floating inputs fault and roll back the scan.
`MEQ_F` uses the zero-fill rule with integer `Source`, `Mask`, and
`Compare` and returns BOOL.

The bottom of the sheet ORs bit 63 of `WideStatus` with the eight
set bits in `LowStatus` (SINT `-1`). `CombinedStatus` reads
9223372036854776063, and `HighStatusSet` is true. Set `WideStatus` to 0
and step again. The output reads 255, and the high-bit check clears.
[Rockwell FBD bitwise input and output types](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/move-logical-instructions/bitwise-inclusive-or--or-.html) ·
[Rockwell MEQ reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/compare-instructions/mask-equal-to--meq-.html)

`LIM_F` promotes numeric inputs like the other comparisons and
accepts inclusive normal or reversed bounds. The six binary comparison
functions also accept stored NaN and signed infinities. Both comparison forms
publish BOOL `Dest`. All wired inputs must have known values, including both
sides of a gate.
[Rockwell FBD function list](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm009_-en-p.pdf#page=23)

## Tagless advanced function lab

Open **Examples → FBD advanced function lab**. One step produces
`SineValue` 0.5, `Root` 4.0, and `WholeCounter` 5000000000.
On the same sheet, `XPY_F` calculates 3 to the power of 40 and passes the
ULINT result to `SQR_F`. The tag monitor shows `WidePower` as
12157665459056928801 and `WideRoot` as 3486784401. Select a function to
see the input and output types. LINT and ULINT pins display exact decimal values.

`SQR_F` and `XPY_F` use the same ranked types as basic numeric
arithmetic. Integer inputs yield DINT, UDINT, LINT, or ULINT, and
floating-point inputs promote the result to REAL or LREAL. Square root uses
the absolute value and rounds to the nearest integer for an integer result.
`LN_F`, `LOG_F`, `DEG_F`, `RAD_F`, `SIN_F`, `COS_F`, `TAN_F`, `ASN_F`,
`ACS_F`, and `ATN_F` produce REAL for integer and REAL inputs and
LREAL for LREAL inputs. `TRN_F` truncates REAL or LREAL toward zero to
produce LINT. Test results cover finite inputs and transactional overflow.
Native exceptional values and fault/status behavior remain unverified.
[Rockwell FBD function list](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm009_-en-p.pdf#page=22)
[Rockwell Truncate reference](https://www.rockwellautomation.com/en-cz/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/math-conversion-instructions/truncate--trn-.html)

## Add-On Instruction lab

Open **Examples → FBD AOI lab**. The diagram calls `LabBatch`, an FBD-defined
AOI that calls the ST-defined `LabAccumulate` and passes `SharedTotal` by
reference. With the default increment of 3, the first step sets `Total` to 3
and `SharedTotal` to 13. `PreviousSharedTotal` shows 10, the value the IRef
sampled at routine entry. Clear `RunBatch` and step to run the outer
`EnableInFalse` routine. It publishes -1 to `Total` and leaves `SharedTotal`
at 13. Select the block in the Logic Monitor to inspect its instance pins and
`InOut` binding or open the instance's logic.

Inside `LabBatch`, the two references to `SlotTotals[Increment AND 3]`
select one of four private slots. With the default increment of 3, the
second step reads the prior value of 3 and replaces it with 6. Change
`Increment` to 1 to use a different slot. Each AOI instance has its own
array. An IRef or ORef can also select a fixed bit of a local SINT, INT or
DINT as a BOOL, and an IRef can supply a typed wide integer literal without
losing precision. [Rockwell AOI local tags](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm010_-en-p.pdf#page=23)

Standard AOIs with ladder, ST or FBD bodies use the same instance runtime.
The diagram reads the saved `AddOnInstruction` and `InOutParameter` elements.
Required Input and Output parameters need wires. Optional pins may also be
wired. Wires carry matching scalar values and support the numeric and
[time/date conversions](#time-and-date-wires) described above. `InOut` parameters
use named bindings with the existing AOI type, shape and write checks.
An unwired `EnableIn` defaults true. A false wire selects `EnableInFalse` when
defined and enabled. Wired inputs still update, and downstream wires receive
the instance outputs after the call. The AOI's `Prescan` routine can initialize
its instance on Run entry. FBD prescan leaves regular signal wires and output
references dormant. Native Studio import and controller parity remain unverified.
[Rockwell Import/Export reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=235)
[Rockwell AOI scan modes](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/37-02/contents-ditamap/studio-5000-logix-designer/add-on-instructions/add-on-instruction-scan-modes.html)

### Indexed InOut arguments

An FBD call can use a named argument such as `SharedTotals[StationIndex]`
for an `InOut` that expects a scalar. A nested FBD call can index an array that
is local to its caller or passed into the caller as an `InOut`. The emulator
checks the subscript during project validation and evaluates it once per call
in the caller's scope. The callee receives the selected element by reference. Fixed and indexed
time/date cells require an exact type match with the InOut declaration.

Two writable `InOut` arguments in one graph can share an array. When either
argument uses a live index, the emulator compares the bound addresses as the
AOIs run. If both select the same element, the emulator rolls back the scan
and reports the address. Two fixed arguments to the same element are rejected
during validation.
An IRef can read the same element an AOI writes through `InOut`. The IRef
keeps the routine-entry value for the rest of the invocation. [Rockwell FBD data latching](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/function-block-attributes/latching-data.html)

Fixed and indexed ORefs can use that array if the output element is
distinct. The emulator checks the base against other live references
during validation. An invalid live index rolls back the scan. During prescan, an
unavailable index skips that call. [Rockwell AOI parameter reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/studio-5000-logix-designer/add-on-instructions/importing-an-add-on-instruction-definition/instruction-properties-dialog---parameters-tab-ove.html)

## Selector lab

`SelectorLab.L5X` contains 14 root tags, a ladder caller and one FBD sheet with ten
drawing nodes, two blocks and eleven wires. Initially SelectedOutput and
MultiplexedOutput become 10. Set ManualMode to select ManualValue (initially 25).
Channel 1 selects SEL output; channel 2 selects ManualValue; channels 3–8 select
the corresponding values stored in ChannelChoice. Channel 0 holds the prior
MUX output and sets SelectorStatus to 3. BlockEnable disables both blocks;
ExecuteGraph skips the complete call. FaultDivisor zero demonstrates rollback
after the graph has run; restore it to 1 to retry with current inputs.

The webpage displays the graph and highlights enabled blocks from the last scan.
This sample validates the software importer/runtime and HTTP app. Native Studio
import/Verify, controller execution, upload/download and FBD online edits have
not been tested by this increment.

## Signal lab

`FBDSignalLab.L5X` contains 37 root tags, four blocks, 33 drawing nodes and 35
wires. RawInput 5 in the raw range 0–10 maps to Scaled 50 in the engineering
range 0–100. Limits 20/80 leave it unchanged; Negate false passes 50; selected
Trim 2 with Gain 1 and Bias 1 produces Summed 53. Change Negate, selection bits,
limits, ranges, gains and bias to exercise the chain. RawMax 0 holds the prior
scaled output and asserts BOOL diagnostics; invalid LimitMode asserts ModeInvalid.
BlockEnable gates all four blocks; ExecuteGraph skips the routine; FaultDivisor
zero demonstrates whole-advance rollback. Restore it to 1 to retry.

These four adapters add FBD forms to existing models. The
[222-type inventory](predefined-data-types.md) tracks record coverage.
There are 90 FBD blocks, including [HMIBC](hmi-button.md) and [ALMD and ALMA](ladder-alarm.md#structured-text-and-function-block-diagram), which also run in ladder and ST.
ST-only dispatch has 47 entries. The full [instruction inventory](emulation-instructions.md) lists the ladder and ST totals.
Native startup/output-write/disabled/postscan behavior, intermediate precision
and full controller fault/status parity remain unqualified.

## Timer/counter lab

Choose **FBD timer/counter lab** for `FBDStateLab.L5X`: six blocks, 38 root tags,
34 drawing nodes and 39 wires. Rising pulses count toward CountPreset; CountDone
starts OnDelay. TimerInput separately drives retained and off-delay timers. See
[the stateful contract](fbd-stateful.md) for lifecycle, timing and retry behavior.

## Rate/capture lab

Choose **FBD rate/capture lab** for `FBDTrendLab.L5X`: RLIM feeds MAXC/MINC over
23 nodes and 25 wires. See [the rate/capture contract](fbd-rate-capture.md) for
timing modes, reset baselines, enable gaps, BOOL diagnostics and retry behavior.

## Accumulation lab

Choose **FBD accumulation lab** for `FBDTotalLab.L5X`: UPDN and INTG over 29 nodes
and 28 wires. See [the accumulation contract](fbd-accumulation.md) for shared ST
history, startup, initialization, holds, limits, diagnostic pins and rollback.

## Process lab

Choose **FBD process lab** for `FBDProcessLab.L5X`: ESEL feeds DERV over 38 nodes
and 38 wires. See [the process-signal contract](fbd-process-signals.md) for
health-aware selection, wired requests, derivative timing and rollback.

## Arithmetic lab

Choose **FBD arithmetic lab** for `FBDMathLab.L5X`: six blocks over 19 nodes and
23 wires. See [the arithmetic contract](fbd-arithmetic.md) for typed fields,
rounding, prescan retention, enable gates and excluded fault cases.

## Comparison lab

Choose **FBD comparison lab** for `FBDCompareLab.L5X`: nine blocks over 29 nodes
and 41 wires. See [comparisons and limits](fbd-comparisons.md) for typed BOOL
results, inclusive/reversed boundaries, selector/timer wiring and rollback.

## Bitwise lab

Choose **FBD bitwise lab** for `FBDBitwiseLab.L5X`: eight blocks over 28 nodes
and 37 wires. See [bitwise and masked operations](fbd-bitwise.md) for signed
patterns, explicit Target semantics, BOOL dataflow, prescan and rollback.

## Advanced math lab

Choose **FBD advanced math lab** for `FBDAdvancedMathLab.L5X`: twelve blocks,
33 nodes and 38 wires. See [roots/powers/logs/trig](fbd-advanced-math.md) for
units, domains, rounding, lifecycle and recovery.

## Conversion lab

Choose **FBD conversion lab** for `FBDConversionLab.L5X`: five blocks, 16 nodes
and 17 wires. See [remainder/truncation/BCD](fbd-conversions.md) for ranges,
signed bit patterns, typed wires, prescan retention and rollback.

## Target bit move lab

Choose **Target bit move lab** for `TargetMoveLab.L5X`: ST calls and a two-block
FBD chain over twelve nodes and thirteen wires. See [explicit-target bit moves](target-bit-moves.md)
for dynamic field selection, masks, enable differences and shared transactions.

## Remaining work and references

Additional feedback endpoints, explicit execution orders,
other blocks/functions, additional wired parameter types, packed
layouts, broader conversions/references and full native lifecycle/status/fault
parity remain blocked or unqualified. SEL/MUX are not enabled as RLL or ST calls.

The installed v35 SEL/MUX help (14826.htm / 14819.htm) supplies the logical field
and selection descriptions. Its language descriptions are inconsistent with the
family overview; this profile implements the documented FBD form only. XML
element names and wire pins follow Rockwell's
[Import/Export manual, chapter 10](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf).
See [execution coverage](emulation-coverage.md) for the remaining emulator work.
