# Execution model

LogixLab is a bounded software model for supported Logix v35 forms. Coverage
reports describe the loaded project and selected scope; they are not a
percentage of native controller compatibility.

## Shared arithmetic and routine execution

Ladder `ADD`, `SUB`, `MUL`, `DIV` and `MOD`, their FBD blocks, and
expressions use [the same binary calculations](../source/logixlab/arithmetic.py).
Each caller resolves its own operands, selects precision, and applies its
result conversion and status rules. Integer division truncates toward zero.
The remainder has the dividend's sign.

Ladder instructions, FBD blocks, and expressions use one set of
[REAL math functions](../source/logixlab/real_math.py) for square roots,
logarithms, trigonometry, and angle conversions. The expression parser
maps ST aliases such as `ASIN` to the corresponding function. Numeric
precision, integer roots, and domain handling follow the active profile.

Ladder and FBD TRN share the conversion that applies source precision
before truncating toward zero. Ladder TRN, FRD, and rounded math results
share the SINT/INT narrowing rule for DINT-range results. The instruction
still selects its destination, records status where applicable, and
handles exceptional values. FBD TRN keeps its signed DINT result range.

The v35 ladder timers and ST/FBD timer records share the active timing
calculation. Ladder caps the accumulator at the DINT limit, while ST
and FBD cap it at the preset. Each profile controls when an interval
starts, which values it reads, and how it updates its status.

Ladder CTU/CTD and ST/FBD CTUD use the same signed DINT counter step.
Ladder holds DN during a latched wrap and clears both flags on an
opposite wrap. CTUD compares ACC with PRE on each call and retains its
wrap flags until reset or an explicit write.

Ladder one-shots and ST/FBD one-shots share edge detection with CTUD
and the ST/FBD flip-flops. Ladder reads its storage bit only when the
input can produce a pulse on the v35 profile. The ST/FBD blocks use
the level saved by their previous executed call.

Ladder comparisons, FBD comparison blocks, and expressions share
[the six relational operations](../source/logixlab/relations.py). Ladder and
FBD also share the inclusive limit test, including reversed bounds. Each
caller still checks operand types and handles unavailable values and enables.

Ladder, FBD and expressions use the same
[binary logic](../source/logixlab/bitwise.py) for `AND`, `OR` and `XOR`. The
operation receives resolved operands. Each caller controls width, eager reads,
unknown-value rules and whether the result is stored as a BOOL or an integer.

Ladder and FBD share masked equality. Ladder, ST and FBD share the
calculation that replaces selected bits in moves and ladder sequencer
output. Each instruction selects its own source width, addresses, and
target. Ladder MVM and BTD preserve the
existing destination bits outside the mask. ST and FBD MVMT and BTDT
take those bits from an explicit Target.

`CPT`, `CMP` and Structured Text share the bounded expression parser.
The syntax and precedence profile belongs to the consuming language or
instruction. SFC transitions and embedded actions use the Structured Text
executor. Ladder and ST AOI routines use the ordinary routine executor
with the AOI instance's parameter and local-tag scope.
[Rockwell expression operators](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/compare-instructions/valid-operators.html)

## Scope and state

[Numeric FLL](numeric-fill.md) uses structural type/shape checks, then samples
length, destination paths and source before writes. Integer narrowing retains
low destination bits; widening preserves signed values. False/prescan skip
live operands; zero length checks the destination but skips the source value.
Unknown destinations can be established; bounds and later faults roll back.

[BCD operand combinations](numeric-conversions.md) permit narrow decimal TOD
inputs and narrow decoded FRD results, plus 32/64-bit packed signed/unsigned
forms with eight/sixteen decimal digits. Calculations use exact integer
arithmetic. The [documented ladder TOD clamps](numeric-conversions.md#ladder-saturation-and-status)
set the overflow flag for all supported widths. FRD keeps the low destination
bits when storing DINT-range values in SINT or INT. Intermediate narrow TOD
range errors and other FRD range errors roll back the advance.

[Integer AVE results](array-statistics.md) convert the existing float32 mean
to SINT/INT/DINT with ties to even and rounded range checks. STD remains REAL.
Canonical results cannot overlap the source array or the operation's CONTROL
record; sibling members and existing AOI bindings remain available.

[Common ladder math](math-operations.md) accepts narrow integer results after
the existing finite float32 calculation. Conversion rounds ties to even; an
out-of-range rounded value rolls back the advance rather than storing native
overflow bits or flags. The language-specific REAL profiles use the shared
binary operations.

[FBC/DDT references and AOIs](bit-diagnostic-references.md) validate canonical
array/control roles. Fresh calls sample input windows once and select a fixed
result window lazily before the first learning/result write. Local and InOut
learning, results and cursors share the existing binding/value transaction.
FBC and DDT journal fields at their resolved CONTROL addresses. Matching bits
advance the local cursor until a mismatch or completion makes POS observable.

[SRT references and AOIs](sort-references.md) use structural preflight and
EN/ER-gated live source selection. ST FOR write effects cover the selected member
and conservatively widen across parent arrays; CONTROL EN/DN are tracked separately.
Executed ST calls retain their false/true transition and whole-advance rollback.

[AVE/STD reference execution](statistics-references.md) checks source shape
without reading live indices during preflight. False or completed/error-latched
operations skip source indices; fresh calls sample the selected numeric dimension.
AOI InOut/local arrays and disjoint results share binding/value rollback, with
a fresh destination-overlap check against the actual selected source.
AVE, STD and SRT journal changes at the selected CONTROL field paths. SRT
records the ER latch before a recoverable negative-cursor fault reaches the
handler.

[Sequencer table references](sequencer-references.md) use structural preflight and
live start sampling on reached SQO/SQI/SQL data operations, including held calls.
Alias suffix indices retain the caller namespace; AliasFor-authored indices retain
the declaration namespace. AOI InOut/local tables share canonical storage and
participate in binding/value rollback.

[AOI FAL/FSC](aoi-file-operations.md) share the ordinary bounded file
algorithms. FAL and FSC journal CONTROL fields at the resolved address. Each
iteration writes POS before evaluating its operands. INC progress uses that
same CONTROL address, including InOut banks
and nested local records, and participates in whole-advance rollback with
AOI bindings. Numeric work can continue on a false call if active; a skipped
AOI suspends execution unless its authored EnableInFalse routine invokes it.

[AOI queues and shifts](aoi-queues.md) use exact InOut bindings and represented
one-dimensional local arrays. Subscripts are evaluated in the AOI frame before
following the bound tag, including nested frame references. Failed advances
restore AOI frames, binding caches and instance metadata as well as values;
failed rebinding therefore cannot become the reported active binding. Run-entry
prescan uses the same journals for tag values, addresses and AOI bindings.
Preview prescan restores those entries even when initialization succeeds. Local
storage is modeled logically, without claiming a native packed instance layout.

[Shift and queue starting references](queue-references.md) use structural
preflight for aliases and dynamic indices, then resolve the actual region
when an operation needs it. False or latched calls do not consume dynamic
start values. Invalid reached windows roll back CONTROL latches, data, time
and scheduling, so correcting the index permits retry of the same edge.

[Ladder wide CPT/CMP/MEQ](ladder-wide-expressions.md) share exact integer
expression evaluation with ST. Each wide numeric intermediate must fit the
matching declared type for CPT/CMP. CMP eagerly evaluates both logical sides;
MEQ accepts all eight mixed integer types and bounded immediates. It reads all
operands even with a zero mask. False rungs skip computation, CPT retains
its destination through prescan, and failures roll back the whole advance.
These software policies do not establish native intermediate/fault parity.

[Ladder PID](ladder-pid.md) uses explicit percent-error equations and UPD
seconds per reached true call. The scan journal tracks individual PID fields
and DATA slots. Cascade master reads do not track that record for mutation.
Hidden solver history rolls back with the public fields. Prescan and false
clear EN, INI false reinitializes, and Run resets history. [Derivative and deadband](pid-dynamics.md) add previous-sample and
zero-crossing state to the same transaction. [One-way cascade](pid-cascade.md)
samples OUT in authored order; [ladder AOIs](aoi-pid.md) resolve canonical
InOut/local PID history with binding rollback. Cascade feedback, smoothing and
native equations/layouts remain unqualified. [Narrow numeric operands and tieback](pid-operands.md)
add explicit float32 promotion, integer CV conversion/deadband zeroing and
hardware manual priority to the same transaction. [Manual PVT and inhold](pid-restart.md)
add SP tracking and readback-driven CV initialization; their SP/CV/history effects
roll back with the advance. Analog module acknowledgement/timing is separate.

[ST PI regulation](st-pi-regulation.md) retains integral, prior input, held output
and clock per resolved record. Holds and saturation affect the integral; Run
resets it, while whole-advance rollback and detached replacement preserve it.
Gain-shaping coefficients and other numerical choices remain native-unqualified.

[ST curves and delay](st-curves-delay.md) read selected piecewise tables and
update active REAL delay-buffer prefixes. Point/sample work is budgeted; array
changes, delay length/binding, pending recovery, time and scheduler state share
whole-advance rollback. Native startup/resize/recovery policies remain unqualified.

[ST/FBD process signals](fbd-process-signals.md) adds ESEL control ownership and DERV
input/clock/output histories. Consumed requests and both histories participate in
whole-advance rollback. Native startup and interacting-condition policies remain
unqualified.

[ST/FBD accumulation](fbd-accumulation.md) maintains per-record UPDN totals and INTG
input/output histories. Reached calls, Periodic/elapsed/oversample time, directional
holds and rollback follow its explicit finite software profile. Native startup,
rounding and interacting-condition precedence remain unqualified.

[ST Boolean memory](st-digital-memory.md) samples flip-flop clocks/data and
applies reset-/set-dominant latch rules with complementary outputs. Per-record
clock/output history shares rollback, Run entry and detached routine replacement.
Initial high clocks are suppressed; Clear still samples Clock.

[ST LPF](st-low-pass-filter.md) uses explicitly chosen bilinear sections for
orders 1/2/3, host-double histories and float32 public values. It is a software
approximation, not a verified native recurrence. Periodic/elapsed/oversample
timing, initialization, internal bounds and section histories share rollback.

[ST MAXC/MINC](st-capture.md) retain finite REAL extrema separately from visible
Out fields. Held Reset supplies a new baseline; skipped calls retain history.
Run entry clears the history, detached routine replacement preserves it, and
failed scans/prescans restore extrema along with ordinary values.

[ST MAVE/MSTD](st-moving-statistics.md) keep samples in visible REAL queues and
the active count in transactional per-record history. Sampling, initialization,
input health and length diagnostics control updates; Run entry resets the count.
Queue writes and count roll back together. Native queue order, resize/hold,
precision, lifecycle and packed-layout parity remain unverified.

[ST RLIM](st-rate-limiter.md) adds rate limiting with per-record previous output
and call time in transactional history. Periodic calls use the configured task
period; Continuous/harness calls use elapsed simulated time; oversample calls
use an explicit interval. Values and history share rollback and Run entry.

[ST HLL/SNEG/SSUM](st-signals.md) add stateless finite-REAL limits, selectable
negation and weighted sums. Inclusive HLL alarms and status-backed diagnostics
are distinct from SCL raw alarms. Whole-advance rollback covers all three records.

[ST SCL](st-scaling.md) adds stateless finite-REAL analog scaling, limiting and
raw-range diagnostics over logical SCALE records. Its values/status share
whole-advance rollback; native precision/overflow/layout parity remains unverified.

[ST OSRI/OSFI](st-oneshot.md) use logical FBD_ONESHOT records and per-record
sampled input history. Reached calls produce rising/falling pulses; skipped
calls retain outputs and history. Run entry reprimes history. Values and edges
share scan/prescan rollback and supported detached routine replacement.

Whole-project execution supports one to 32 Standard Continuous/Periodic and
qualified [instruction-only Event tasks](event-tasks.md),
with at most one Continuous task. Periodic releases follow integral-millisecond
rates and priority ordering at coincident times; each task executes serially.
Continuous logic runs once per simulation step after due Periodic work. An
isolated routine harness bypasses scheduling. See the exact
[release and rollback rules](task-scheduling.md); CPU preemption, event and Safety
tasks remain unfinished.

Import restores represented saved values. Unknown values omitted by an export
remain unknown. Prescan and scan behavior use explicit modeled rules. Runtime
faults stop and roll back the current modeled scan, including parameter copies
and AOI state; native controller fault handling can differ.

The application retains imported values in Program and validates prescan with
a rollback preview. [Run entry](run-entry.md) commits initialization once and
rearms `S:FS` independently for each Program's first actual execution; the first
manual Step also initializes once. Repeated Run requests
do not repeat prescan. A failed prescan restores values and execution context,
keeps the controller stopped and reports a fault.

Scans and prescan have instruction budgets. Traces and tag-change histories are
bounded. The UI logic monitor displays execution evidence from this model, not
native Studio debugger state.

An advance records original values for scalar writes and replacements of
array elements or record members. Rollback and change history can use those
entries without walking the containing tag. It snapshots the full tag if
logic obtains an aggregate for in-place edits, replaces the entire tag,
or tracks more than 64 paths in that tag. Replacing a record after writing
its members folds the earlier values into the record snapshot. Change
history preserves declaration and element order.

## Ladder and calls

Supported ladder forms include bit logic, comparisons, typed math, timers and
counters, copies/fills, expressions, strings, jumps and routine calls. The
project's Coverage view is authoritative for implemented operand forms.

The [integer ladder profile](integer-execution.md) adds homogeneous LINT and
unsigned arithmetic, comparisons and bitwise operations for v35 ControlLogix
5580 identifiers. Integer DIV truncates toward zero without floating-point
conversion. Mixed-type wide operations and native math flags remain blocked;
overflow and divide faults retain modeled scan rollback.

[String conversions](string-conversions.md) add ASCII-only LOWER/UPPER, decimal
STOR and a documented fixed-decimal RTOS software format. Source reads precede
writes; active data must be known and capacities enforced. RLL false calls and
skipped ST branches retain outputs. New ST calls track destination writes in
FOR dependency checks and share existing AOI string/REAL bindings.

[File arithmetic](file-arithmetic.md) adds ladder FAL ALL and numeric modes
using the existing CPT expressions. Destination subscripts resolve at each
CONTROL.POS; later iterations read earlier writes. Numeric work continues on
false rungs. Each iteration consumes the instruction budget; errors retain
whole-advance rollback rather than native partial-write/overflow semantics.
[INC mode](file-incremental.md) adds one iteration per observed enable edge for
idle-source controls. Separate canonical CONTROL progress shares rollback and
RES, survives Run entry and is copied during routine replacement.

[File search](file-search.md) adds ladder FSC ALL and numeric modes. Matches
set FD/IN and hold the current index until IN is cleared; numeric work can
continue while rung input is false. Each comparison consumes the instruction
budget. Unknown data and later failures retain whole-advance rollback. INC
uses the same internal progress profile, with explicit false-edge rearming after
FSC inhibit. Native saved hidden state and mixed CONTROL consumers remain open.

[File sorting](array-sort.md) supports ladder enable edges and three-operand ST
calls. Each executed ST call performs false then true. Integer sorting retains
exact values; selected dimensions and member boundaries constrain the writes.
FOR validation protects the whole selected array member when checking bound/step
dependencies. Native internal sort-position and partial-fault behavior stay open.

[Array statistics](array-statistics.md) add ladder AVE and sample STD with
logical CONTROL. A complete qualified operation varies one declared array
dimension, retains other subscripts, and completes within one advance. Held
EN/DN retains results. AVE and STD have distinct prescan/false-rung rules.
Partial POS/resume and native precision/error side effects remain unqualified.

[Common REAL math](math-operations.md) provides standalone ladder square roots,
power, logs, angle conversion and trigonometry. SINT/INT/DINT/REAL sources and
results use the finite float32 software profile with REAL destinations.
Square roots take the source absolute value, including existing CPT/ST functions.
Domain/overflow failures retain advance rollback; native NaN/infinity, precision
and math-status behavior remain separate work.

[Numeric conversions](numeric-conversions.md) provide ladder BCD forms around
DINT/UDINT/LINT/ULINT packed words and ladder/ST INT/DINT SWPB. Structural preflight checks
declared operands without consuming saved dynamic indices; false/prescan skip
live operands. Enabled calls retain actual indices/source/range checks and full
unknown-result writes, with whole-advance/AOI rollback.
FRD weights eight/sixteen hex nibbles, including A–F; TOD accepts all eight
integer source types and packs eight/sixteen decimal digits by destination
width, retaining signed/unsigned bit patterns and exact 64-bit values. SWPB uses
explicit byte-order selectors and sign-extends swapped INT results to DINT.
[BCD saturation and status](numeric-conversions.md#ladder-saturation-and-status)
describes the ladder model and its remaining native verification.

[Masked moves and bit fields](bit-transfer.md) use declared SINT/INT/DINT
widths, zero-fill, snapshot overlap and preserved destination bits. BTD positions
and length are immediate; its excess bits never wrap to another array element.
v35 5580 preflight validates references structurally; false/prescan skip live
indices/values. Enabled calls check actual addresses before zero-mask value skips.
Full writes establish unknowns; partial writes require preserved bits. Whole-
advance/AOI rollback remains. Other controller paths retain prior validation.
Native math/status/fault qualification remains unfinished; ST/FBD target moves
have [separate support](target-bit-moves.md).

[String search/editing](string-operations.md) supports FIND, INSERT and DELETE
in RLL/ST with one-based byte positions, represented user-string capacities
and captured source text for aliasing. Result writes preserve unused backing
bytes. Unqualified edge cases and native minor faults remain explicit.

[CONTROL operations](control-operations.md) add bounded DINT bit shifts and
matching numeric FIFO/LIFO pairs with separate edge latches, saved LEN/POS and
explicit reset/prescan. The logical members are accessible separately; native
CONTROL layouts and whole-record wire transfers remain unsupported.

[DINT sequencers](sequencer-operations.md) qualify v35 5580 ladder SQO/SQI/SQL.
SQO and SQL advance on an edge and apply the current row while held true.
SQI compares without advancing; cyclic rows 1..LEN follow startup row zero.
Selected-member bounds, mask widths, unknown values and rollback remain explicit.

[EVENT execution](event-tasks.md) synchronously runs a higher-priority task before
the caller's next instruction. Lower/equal-priority requests wait for task returns
and drain by priority, with FIFO Event ties and base releases first at equal
priority. There is one pending execution per Event task; repeated pending requests
coalesce with a diagnostic separate from active overlaps. Queues drain before the
simulation clock advances. Event first scans, diagnostics and writes share the
advance's transaction and budgets. Native time slicing/pending-duplicate semantics,
general CPU timing and external event sources remain open.

[Controller GSV reads](controller-gsv.md) expose the simulator AuditValue and
source ChangesToDetect mask in RLL and ST. They share the CIP values and preserve
all bits in LINT or two DINT elements. [Configuration GSV](gsv-configuration.md)
adds explicit Task/Controller settings with exact INT/DINT/string destinations.
Unqualified values, runtime attributes and broader SSV remain unsupported;
[Task InhibitTask](task-inhibition.md) has a separate runtime profile.

JSR/SBR/RET require exact parameter counts, compatible types and dimensions,
and bounded call nesting. The v35 5580 profile supports
[indirect selected elements in ladder and ST](indirect-routine-calls.md).
Calls cannot target a main routine;
RET in a main routine is blocked. Parameterized subroutines require their caller
when selecting a routine harness.

[Ladder FOR/BRK](ladder-loops.md) calls parameterless routines over inclusive
DINT index ranges. BRK exits the nearest active FOR; RET/TND end only that
iteration. Calls share a 25-level limit, every loop test costs budget, and
preempting tasks use separate call stacks. Index overflow or a later fault
rolls back loop writes and scheduling. Native sampling/watchdog parity remains
unverified. ST FOR/EXIT retains its separate validation and zero-step rules.

RLL/ST AOIs support bounded nested instances, copied Input/Output values, InOut
references, Prescan and EnableInFalse behavior. Optional parameters use saved
instance members. Hidden saved locals omitted by an export remain unknown;
definition defaults do not substitute for missing instance state. Unsupported
AOI forms and Safety AOIs are blocked.

## Integer expression division

[Narrow integer expressions](integer-expressions.md) now use exact truncated
quotients in ST/CPT/CMP, with the same evaluator behavior in FAL/FSC. Existing
REAL promotion rules remain distinct: CPT includes its destination type, while
ST evaluates its expression before destination conversion. Per-node bounds,
eager evaluation, whole-advance rollback and INC retry preserve existing limits.

## Typed ST integer constants

[Decimal L/U/UL literals](st-integer-literals.md) retain their declared type in
the ST syntax tree. They select the existing wide profile even without numeric
tag operands. Signs and ranges are checked together; matching type, per-node
arithmetic bounds, eager evaluation and whole-advance rollback remain explicit.
Other literal formats, instruction arguments and mixed conversions stay open.

## Wide ST integers

[Wide ST](wide-st.md) uses exact homogeneous LINT/unsigned operands and
destination-aware typing for assignments. Every numeric intermediate is bounded;
division/remainder use exact integers and bitwise operations retain width. BOOL
conditions, WHILE/REPEAT and matching AOI/routine bindings share existing control
flow and rollback. Mixed types, wide loop/CASE/index forms and native parity
remain unqualified.

## File bit diagnostics

[FBC/DDT](file-bit-compare.md) compare DINT array bits and record relative
offsets using separate compare/result controls. One mode resumes on enable
edges; all mode completes the range. Full result lists wrap on the next
mismatch. DDT changes only mismatching reference bits; FBC retains reference
data. False/prescan rearms comparison and resets completed cursors without
learning data. Budgets and later faults retain whole-advance rollback.

## Data transition

[DTR](data-transition.md) compares a masked DINT source with the complete prior
reference. A true comparison pulses on change and replaces the reference; false
execution and prescan also refresh it. Disabled MCR bodies therefore update
references while suppressing pulses. Aliases and existing AOI bindings use
ordinary scan order; later faults roll back reference and downstream writes.
Required unknowns fault and native operand/status parity stays unqualified.

## Paired MCR zones

[Master control reset](master-control.md) plans paired ladder zones and forces
every disabled body instruction to receive false power. The ending restores
normal execution. Each routine/AOI invocation has local state; prescan remains
lexical and existing instruction false paths apply. Cross-boundary jumps and
unsupported endings block execution. Budget/fault rollback and detached routine
replacement retain their existing contracts; native override/CPU parity stays open.

## Runtime task inhibition

[SSV Task InhibitTask](task-inhibition.md) changes a separate runtime flag. Each
base release checks it before starting; the current body completes. Periodic
phase continues while inhibited, with missed releases discarded. GSV and exposed
Task read attribute 19 follow the live flag. Later faults roll it back with all
advance progress. Run entry retains flags; reset/reload restores source settings.
Inhibited tasks are still validated and prescanned. Native phase/abort parity
remains unqualified.

## Structured Text counter

[CTUD](st-counter.md) adds a logical FBD_COUNTER record and per-record sampled
edge history. The first reached call primes inputs; later up/down edges count
in that order. Reset consumes held inputs. Run entry primes again, while
skipped calls retain history. Values and edges share advance/prescan rollback
and detached routine-replacement preservation. Native flag/layout parity stays
unqualified; FBD graph and ladder forms remain blocked.

## Structured Text timers

[TONR/TOFR/RTOR](st-timers.md) add three ST-only calls and logical FBD_TIMER
records. Per-record history uses the simulated task-release clock; repeated
calls at one timestamp add no duplicate elapsed time. Reset/retention, skipped
calls and bounded instruction status are explicit. Values and clocks roll back
together, including on prescan failure. FBD graph and native clock/layout parity
remain unqualified.

## Structured Text

Supported forms include assignments, non-retentive `[:=]`, IF/ELSIF/ELSE,
[integer/REAL CASE](st-case-selection.md) selectors/ranges, FOR/BY, WHILE,
REPEAT/UNTIL, nearest-loop EXIT, supported
instruction/AOI calls and mixed ST/RLL subroutine calls. ST is case-insensitive.
Supported comments include `//`, `(* ... *)` and `/* ... */`; unsupported syntax
is checked even in unreachable branches.

CASE evaluates its expression once and executes only the first matching body.
Integer labels retain DINT bounds. REAL expressions and labels use float32
comparison with no added tolerance; labels do not promote an integer expression.
Invalid labels block execution; unknown/faulting selectors roll back an advance.

Typed numeric expressions currently focus on SINT/INT/DINT/REAL, BOOL and
single-byte strings. REAL operations use modeled float32 rules; conversions,
overflow and operand restrictions are explicit. [Homogeneous wide ST](wide-st.md)
has a separate v35 5580 profile. Mixed conversions, remaining wide forms and
whole-array/UDT assignment remain unfinished.

All expression operands are evaluated eagerly. Unknown data or faults cannot be
hidden by an assumed short-circuit path. Loop bounds, static/indirect references,
counter updates and instruction budgets are checked conservatively.

Ordinary `:=` assignments retain imported values until execution. `[:=]`
destinations clear during modeled prescan, including inside conditional code.
Prescan walks lexical ST sites rather than executing normal loop iterations.
Native prescan-order and iteration parity have not been established.

### Mixed numeric comparisons in Boolean conditions

In the v35 ControlLogix 5580 model, independent numeric comparisons in one
Structured Text condition keep separate operand types and precision. For
example, `((StatusWord AND 3) = 1) AND (Speed > 1.25)` evaluates the mask as
an integer alongside the REAL comparison. A separate LINT comparison retains
exact integers above 2^53 even when another comparison uses REAL or LREAL.

The same rule applies to ST inside an add-on instruction and to SFC
transitions. Ladder [CMP and FSC](numeric-comparisons.md#mixed-numeric-conditions)
share the comparison grouping and use their own operators and operand rules.
Reached Boolean operators evaluate both operands. A fault rolls back the
advance. The usual promotion rules apply within each comparison, including
one that mixes integer and floating operands. Native v35 execution remains
unverified.
[Rockwell Structured Text expressions](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/structured-text-attributes/st-components--expressions.html)

### Indirect Structured Text FOR operands

The v35 ControlLogix 5580 emulator profile accepts signed and unsigned
integer counters, including LINT and ULINT. The start, limit, and BY
expressions use their own integer types. A signed BY can decrement an
unsigned counter. The implicit increment is checked against the counter’s
range and rolls back the advance on overflow. Native execution of the wide
counter forms remains unverified.

The v35 ControlLogix 5580 profile accepts a writable array element selected
at runtime as an ST FOR counter. For example, `FOR Counters[Station] := 0 TO 2 DO`
uses the element selected when the loop is entered, including through an array
alias. Each invocation selects its own element. The loop keeps that element
for its tests, implicit increments and Event dispatch checks, even if other
logic changes Station. Instructions within the body resolve their operands as
usual.

The emulator rejects direct body writes whose destination is known to overlap
the active counter. This includes aliases, packed bits and a nested FOR
using the same counter. When an assignment or nested FOR selects its
destination at runtime, it checks the actual cell before writing. A collision
rolls back the advance. The body can still write other elements of the same
array. An AOI with a constant InOut can read the active counter or a tag used
by the limit or increment. Passing literal zero to a nullable InOut adds no
write destination. The AOI binder still validates both arguments.
Structured Text AOI calls also check Input copies into the selected instance
and writes reached in the AOI’s Structured Text body.
For a copied AOI Output, the check uses the live destination after the AOI
body runs. If it selects an active counter, the entire advance rolls back.
A writable AOI InOut is checked against its bound address before the AOI
starts. A constant InOut may read the active counter.
FLL, COP, CPS, and SRT check their resolved destination ranges before writing.
A zero-length operation has no destination cells to check. COP and CPS use
the actual copy size after clipping to the source and destination limits.
GSV reads check resolved destinations, including multiword results, calendar
records, configuration, task and program status, and message attributes.
GSV configuration strings, string-producing instructions, literal assignments,
and cross-type string assignments check LEN and the DATA bytes written by the
result. Same-type assignments copy and check the entire string record.
Structured Text timers and CTUD also protect active counters from accumulator
writes. A timer branch that retains ACC can still update its status. BTDT
and MVMT check Dest. MAVE, MSTD, SCL, HLL, PMUL, RLIM, SCRV, LPF, HPF, NTCH, LDL2, LDLG, INTG, TOT, DERV, FGEN, DEDT, ESEL, SRTP, D2SD, D3SD, PI, SOC, POSP, ALM, and RMPS check Status. RMPS also checks CurrentSeg and
its requested segment fields when manual initialization resets them. PIDE, IMC, CC,
and MMC check the status words written by the modeled call. ESEL also checks SelectedIn
when the call selects an input or computes an average.

A selected counter must be scalar SINT, INT or DINT. If it overlaps a tag used
by the limit or increment, the emulator faults before initializing the counter.
Limits and BY increments can use indirect scalar reads, such as
`TO Limits[Station] BY Increments[Station]`. Live selection checks keep those
reads and their selector tags separate from the active counter. Preflight
conservatively protects every possible destination in an indirectly read tag,
as well as the selector dependencies, from known loop-body writes. Out-of-range
reached subscripts and overlap with the counter roll back the advance.
Rockwell documents the [FOR operand types](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm007_-en-p.pdf).
Native sampling of indirect operands remains unverified.

The dependency check follows alias chains for limits and BY increments. A
selector in `AliasFor` uses the alias's declaring scope, even when the
calling Program has a tag with the same name. A loop body cannot write that
selector. When a called routine reselects a limit, the next loop test checks
the resolved address against the retained counter before continuing. A
collision rolls back the advance even if the old and new limit values match.

In the same v35 5580 profile, nested Structured Text Add-On Instructions
can use an indexed member of an `InOut` UDT array as the counter, limit,
or increment. A periodic ladder routine can call an ST routine that invokes
the AOIs. The selected counter address stays fixed for that loop invocation.
An out-of-range selector or a live limit that resolves to the same member
as the counter rolls back the advance.

A loop can update an independent member in an indexed record that also
holds its limit. For example, a loop bounded by `Rows[Station].Limit` can
write `Rows[Station].Result`. Preflight checks possible array positions and
still rejects writes that can reach the limit, its containing record, or the
selector used to find it.

### Subroutine calls in Structured Text FOR loops

An ST FOR with a tag-based limit or BY increment can call a ladder or
Structured Text subroutine through JSR. For each reached call, the emulator
compares the retained counter cell and the live limit and increment values of
every enclosing FOR before and after the subroutine returns. This includes
nested calls, alias writes and values copied out by RET. Changing a selector
does not change which counter cell is checked. A changed value faults the
advance and restores its writes. Prescan and skipped branches do not execute
the call as a loop iteration.

Direct loop statements retain the existing write-effect checks. Synchronous
SBR and RET check resolved destination addresses before copying, including
same-value writes in nested calls within the same task. Structured Text
callees also check reached writes against their callers’ active counters. Event dispatch within a call also checks the active counters under the
[Event policy](event-tasks.md#structured-text-for-loops).
Rockwell documents [FOR operand forms](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm007_-en-p.pdf).
The subroutine check is an emulator policy. Native sampling and fault behavior
remain unverified.

## Aggregate queue payloads

[String and explicit UDT FIFO/LIFO](record-queues.md) move exact matching logical
elements, preserving represented fields and unknown backing data. Unloads clear
typed zero elements. Copies are detached, bounds/overlap restrictions are checked
and later faults retain whole-advance rollback. Establishing an unknown record
now records per-leaf changes without assuming an earlier dictionary shape.
Native byte layouts, mixed conversions and operational/AOI records stay open.

## Data and imports

[Numeric COP/CPS byte copies](numeric-copies.md) use little-endian regions in the
v35 5580 profile. Actual bytes are clipped by both numeric regions; partial final
elements preserve uncopied bytes. Byte work is budgeted and whole-advance rollback
restores prior writes. Native aggregate ABI/cross-member copying and CPS
synchronization remain unfinished. Matching aggregate copies retain their logical
profile. Strings retain LEN/DATA values, including unknown backing bytes.

L5X files must contain the required project context and saved data. ACD conversion
uses a separately configured converter against a private copy. Source bytes are
preserved and private provenance records identify the import. Native files,
converter logs and project-specific reports are local inputs, not public fixtures.

[Stateful FBD timers/counter/one-shots](fbd-stateful.md) use the existing ST
clock and edge stores by resolved record. Disabled calls retain history; active
timers include elapsed gaps when resumed. TimerEnable false executes its
separate reset/pause/off-delay path. Values, clocks and edges commit or roll
back with the complete advance. Native FBD timing parity remains unqualified.

[FBD bitwise and masked operations](fbd-bitwise.md) use exact signed DINT
patterns and BOOL masked equality. MVMT merges from its explicit Target each
call. Its prescan clears enables; the other five retain enables/Dest. All
required operands must be known, including zero/full-mask cases. Full native
flags/lifecycle/layout/transfer qualification remains unfinished.

[FBD comparisons and limits](fbd-comparisons.md) produce BOOL results from
known finite REAL inputs. Inclusive/reversed LIM boundaries, float32 equality,
enable gates and prescan retention are explicit. Unknown/nonfinite inputs fail
the whole advance; native nonfinite/lifecycle/packed-layout parity is unqualified.

[ST/FBD target bit moves](target-bit-moves.md) add dynamic DINT BTDT fields
and ST MVMT calls. Explicit Target supplies the baseline each time; reached ST
calls force enables, while FBD supports connected gating. Prescan clears enables,
retains Dest and whole-advance rollback includes both languages. ST loop bounds
are protected from overlapping backing-record writes. Native flags/fault/source-
excess/lifecycle/transfer qualification remains unfinished.

[FBD conversions/remainder](fbd-conversions.md) add finite REAL MOD, REAL-to-DINT
TRN and DINT TOD/FRD. TRN truncates toward zero with a representable result;
TOD accepts 0..99999999 and FRD decodes weighted nibbles. Native overflow,
saturation/minor-fault and math-flag behavior remain outside this bounded profile.

[FBD advanced math](fbd-advanced-math.md) shares the ladder host functions for
roots, logs, powers, angle conversion and trig. SQR uses the absolute source;
float32 values pass between blocks. Invalid domains/nonfinite/overflow fail
the whole advance; native fault/status and bit-exact parity remain unqualified.

[FBD arithmetic](fbd-arithmetic.md) uses finite REAL logical records with no hidden
state. Its prescan retains enables/Dest; excluded zero-divisor/overflow cases fail
the whole advance. Native minor-fault/flag behavior remains unqualified.

[FBD rate limiting and extrema](fbd-rate-capture.md) share RLIM previous-output/clock
and MAXC/MINC retained-extrema history with ST calls. Connected enables gate algorithms;
whole-advance rollback and detached RLL replacement preserve that state. RTS remains blocked.

[FBD Boolean logic and memory](fbd-boolean.md) add strict BOOL truth tables and
shared digital clock/latch state. Unknown enabled operands fault without
short-circuit inference. Disabled/skipped calls retain outputs/history; Run
resets history and whole-advance rollback preserves it on failure.

## Function block signals

[FBD signal graphs](function-blocks.md) sample IRefs once, execute
SEL/MUX/SCL/HLL/SNEG/SSUM by wire dependency with numeric-ID ties, and publish
ORefs after all
blocks. Distinct backing records and explicit typed wires prevent ambiguous
implicit dependencies. Enable/status/retained output and whole-advance rollback
are modeled; native scheduling/lifecycle/status/fault parity remains unqualified.

[Array size and truncation](size-truncate.md) use structural preflight for v35
5580 SIZE/TRN. SIZE reads the closest logical array dimensions without its leaf
values; TRN truncates finite float32 toward zero into a representable signed,
unsigned or REAL destination. False/prescan skip live operands. Existing AOI
bindings, unknown destination establishment and whole-advance rollback apply.
Native status/overflow/lifecycle and broader profiles remain unqualified.

[Numeric ladder comparisons](numeric-comparisons.md) separate static checks from
live operands for v35 5580 EQU/NEQ/LES/LEQ/GRT/GEQ/LIM/MEQ. False/prescan skip
values and dynamic indices. An enabled MEQ checks all addresses and reads only
comparands with selected bits. MEQ mixes all eight integer tag types using
zero-extended declared patterns and read-only inputs. Wide operands with
immediates retain homogeneous restrictions. Exact integer masks, limit rules
and AOI rollback are retained.
Complete native promotion/status/fault/lifecycle parity remains unfinished.

[Ladder bit logic](bit-logic.md) validates scalar BOOL shapes/references without
saved values. False contacts/latches skip live operands, while OTE always writes.
ONS/OSR false and OSF true establish state without reading history; pulse-producing
transitions require known storage. Existing prescan and AOI/advance rollback apply.
Partial integer-bit writes still require known backing values.

[Numeric scalar storage](numeric-storage.md) handles v35 5580 MOV/CLR separately
from arithmetic. Integer moves preserve low destination bits, with signed/unsigned
widening; REAL uses float32 and representable nearest-even integer results. False/
prescan skip live operands, and full writes establish unknown numeric values.
Native status/overflow/lifecycle and additional forms remain unfinished.

[Scalar arithmetic/bitwise operand selection](scalar-math.md) validates v35 5580
ADD/SUB/MUL/DIV/MOD/NEG/ABS/AND/OR/XOR/NOT structurally. False/prescan skip live
values/indices; true sources must be known and complete writes establish unknown
destinations. Bitwise tag sources may mix all eight integer types and are zero
extended before calculation. NOT complements after promotion; destination low
bits use signed/unsigned interpretation, with exact 64-bit values. Narrow forms
retain DINT/32-bit radix immediates; wide operands with immediates retain their
homogeneous profile. Arithmetic wide rules and AOI rollback apply. MOD adds finite
REAL-source remainders, float32 input/result conversion and representable narrow
integer results rounded to even. Zero after REAL conversion and nonfinite/range
errors roll back; integer-only remainders retain exact calculation. Complete
arithmetic/remaining bitwise type promotion and native precision/status/fault/
lifecycle remain unfinished.

[Standalone ladder math](math-operations.md#operand-selection) uses structural
preflight for SQR/XPY/logs/angles/trigonometry. Declared operand shape/type,
permissions, index grammar and literal bounds remain checked; false/prescan do
not consume saved dynamic indices or tag values. True math retains actual index,
known-source, finite/domain/result-range checks, full unknown writes and existing
whole-advance/AOI rollback. Calculations and native precision/status boundaries
are unchanged.

## Boundaries

General FBD/SFC, CPU preemption, external Event sources, Safety tasks, motion, physical I/O, produced/consumed
behavior, full native fault/status behavior and Safety execution are not complete.
Offline model results do not establish commissioning, safety approval or native
runtime equivalence. Local explicit messaging has a separate
[protocol contract](connectivity.md).
