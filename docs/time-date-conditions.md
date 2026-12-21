# Time/date ladder conditions

The bounded v35 ControlLogix 5580 software profile supports exact temporal tag/literal
relations in CMP and FSC. Existing temporal storage, direct comparisons and
standalone ADD/SUB retain their separate profiles.

| Family | Tag types | Stored tick | Comparison |
| --- | --- | --- | --- |
| Duration | TIME32, TIME | microsecond | Exact integer nanoseconds |
| Duration | LTIME | nanosecond | Exact integer nanoseconds |
| Timestamp | DT | microsecond | Exact integer nanoseconds |
| Timestamp | LDT | nanosecond | Exact integer nanoseconds |

All six relations are supported within one family. A TIME tag can compare with
LTIME, and DT with LDT. Negative durations preserve their sign; dates preserve
their absolute ticks. No float conversion or precision loss occurs. A single
condition may combine separate duration and timestamp comparisons using BOOL
tags, !/NOT and eager AND/OR/XOR or symbolic Boolean operators. BOOL ordering and
comparisons across timestamp/duration/numeric categories remain blocked.

```text
CMP((FineDuration>CoarseDuration)&&!Inhibited)OTE(Expired);
FSC(Find,?,?,ALL,(Times[Find.POS]>Threshold)&&(Counts[Find.POS]>=MinimumCount));
```

Each independent numeric comparison uses the existing CMP or FSC expression
rules. An exact LINT relation and a REAL relation can both appear alongside
a time/date relation, and neither changes the other's precision. Reached
comparisons still evaluate both sides and preserve their usual missing-value
and arithmetic-fault behavior.

STRING and declared DINT LEN/SINT DATA strings retain case-sensitive lexical
relations over active bytes. LEN and active bytes must be known and valid;
unused bytes are not consumed. Both Boolean sides remain required even when one
already determines the result. Required unknown values, bounds, invalid strings
and later faults roll back the modeled advance. False/prescan paths skip saved data
and live indices. Aliases, selected array elements, UDT members and qualified
AOI bindings keep their existing address rules. FSC retains ALL/numeric/INC,
first-match inhibit/resume, held/done skips and numeric false continuation.

Direct temporal operands in a comparison follow the
[omitted-value rules](time-date-storage.md#direct-comparisons-with-omitted-values).
For example, two aliases of the same omitted date compare equal. An omitted
TIME32 still compares less than LT#1h, and it cannot equal LT#1ns because it
stores whole microseconds. Unresolved comparisons still fault.

### Comparing legacy LINT timestamps

A time/date tag or typed literal selects the temporal CMP or FSC profile.
In that profile, scalar LINT tags represent UTC nanoseconds and must contain a
known value in the LDT calendar range. For example,
`CMP(LegacyStamp>StartDate)` compares a legacy LINT with a DT at nanosecond
precision. `CMP((LegacyStamp-PreviousStamp)>T#10ms)` compares the elapsed time
between two legacy timestamps with a typed duration.

An omitted DT can still compare unequal to a known legacy timestamp that falls
between microsecond ticks. Pure numeric LINT conditions keep their signed
integer semantics.

### Comparing arithmetic expressions with omitted operands

CMP and FSC can resolve a comparison of time or date expressions when every
possible value gives the same answer. For example, `(Delay+LT#1ns)>Delay` is
true for an omitted TIME32 Delay. Comparing `Delay+LT#1ns` with `T#0us` for
equality is false because the result always falls between microsecond ticks.
Each intermediate must fit its time or date range, and both operands must resolve
all live indices. FSC can use a resolved result to stop at the first matching
element, even when that element's time value was omitted.

The temporal expression profile requires at least one temporal tag or typed
temporal literal. Constant-only conditions are supported. Bare numeric constants
have no implicit time unit. Unsupported temporal operators, arithmetic that
mixes temporal and numeric values, FBD execution, new controller profiles and native
numerical/status/fault/layout/lifecycle parity remain separate.

Scheduled ladder `CMP` and `FSC` use the shared string comparator when a
time or date condition also compares string tags. For example,
`(Elapsed>T#1s)&&(PartCode<>ExpectedCode)` can resolve the string relation
from differing lengths or a known differing byte in an incomplete export.
Both string lengths must be valid. A reached indeterminate relation faults
the scan and rolls back the search cursor and other writes.

In **Wide expression lab**, set TemporalIndex=1 and TemporalEnabled=true.
TemporalDurationMatch, TemporalStampMatch and TemporalCombined become true:
1001 ns exceeds 1 us, and the LDT timestamp exceeds its DT counterpart by 1 ns.
TemporalLimits is a TIME array. The combined result also compares the shared
StringNumericCodes[1] and CODE_12 StringNumericNeedle. Set TemporalHighDuration
to 1000 ticks for equality, or TemporalHighStamp to 1767225600000001000 ticks
for timestamp equality. These are raw stored ticks at their declared precision.
TemporalIndex=99 or TemporalLateDivisor=0 demonstrates rollback. TemporalInhibit
clears all three results while retaining eager required operands.

The report exposes this scope at numeric_comparisons.time_date.conditions.
See [temporal storage](time-date-storage.md), [condition parser](../source/logixlab/conditions.py),
[temporal evaluator](../source/logixlab/time_values.py),
[FSC](../source/logixlab/file_search.py) and
[focused cases](../source/tests/test_time_conditions.py).

## Structured Text time and date comparisons

In the v35 ControlLogix 5580 emulator profile, a Structured Text Boolean
assignment or condition can use direct time/date comparisons with `=`, `<>`,
`<`, `<=`, `>` or `>=`. It accepts scalar tags, aliases, indexed elements
or typed literals. Duration types compare with other durations and timestamp
types with other timestamps. Both operands use exact integer nanoseconds
during the comparison, so one-nanosecond differences survive.

ST conditions and SFC transitions can combine those comparisons with BOOL
tags, BOOL literals, [string relations](string-operations.md#structured-text-comparisons-with-partial-strings)
and numeric comparisons. For example,
`Ready AND (Delay > T#1s) AND (Count >= Target) AND (Command <> 'Idle')`
evaluates each operand. Each time/date relation takes direct operands. Numeric
comparisons use the regular ST evaluator with their own integer or floating-point
precision, so a REAL comparison does not round a separate LINT comparison.
For a legacy LINT timestamp, a direct comparison to DT or LDT provides the
timestamp context, as in `SavedTicks = StartDate`.

Preflight checks the operands even in a skipped branch. A skipped condition
leaves live indices and values unevaluated. The same omitted-value rules apply
to each relation between direct operands. Invalid selections and missing
values that can affect the result roll back the advance.
Rockwell documents [single-operator ST time/date expressions](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/time-and-date-data-types.html).
Native v35 comparison behavior remains unverified.

## Typed thresholds and dates

Qualified ladder CMP/FSC accepts T32#, T#, LT#, DT# and LDT# literals using the
existing bounded storage syntax. Prefixes and UTC are case-insensitive. Duration
components descend from days to nanoseconds; TIME32/TIME retain microsecond
precision and LTIME supports nanoseconds. Negative durations put the sign after
the prefix, for example LT#-1us_1ns. Existing declared ranges remain required.
Dates support fractional seconds, grouped fractions and explicit UTC offsets.

```text
CMP(FineDuration>T#1us)OTE(Expired);
CMP(Stamp>=DT#2026-01-01-08:00:00(UTC+08:00))OTE(AfterStart);
FSC(Find,?,?,ALL,(Times[Find.POS]>LT#1ns)&&(Codes[Find.POS]=ExpectedCode));
```

Every constant is checked at declared precision/range before conversion to exact
integer nanoseconds. UTC offsets are normalized by the existing date parser;
they do not change the emulator or host clock. Both operands can be constants.
Same-family relations and eager Boolean/string rules are unchanged. Invalid
constants block a routine even on false rungs. Generic, ST, index, CPT and FAL
parsers retain their separate defaults. Qualified CPT/FAL arithmetic is described
below. The lexer also opts in through their existing complete expression flags,
leaving consumer cache keys unchanged. No floating conversion is introduced.

In **Wide expression lab**, set TimeLiteralIndex=1 and TimeLiteralEnabled=true.
DurationMatch, StampMatch, ConstantMatch and Combined become true (all have the
TimeLiteral prefix). The routine reuses TemporalHighDuration/HighStamp/Limits and
StringNumericCodes/Needle. It demonstrates tag/constant, constant-only, UTC-offset,
cross-precision and selected string composition. Index99 or LateDivisor0 tests
rollback. Changing a shared time value or code is reflected on the next step.

## Temporal arithmetic and results

CPT/CMP/FAL/FSC support exact temporal + and - expressions, including typed
constants and duration unary signs. Allowed combinations are duration +/-
duration, date +/- duration, duration + date, and date - date. Two dates cannot
be added, and a date cannot be subtracted from a duration. Multiplication,
division, functions and numeric/time mixtures remain excluded.

Each temporal node uses exact integer nanoseconds within the existing canonical
LTIME duration or LDT timestamp range. This is an explicit software-model policy,
not native intermediate-width or status qualification. Timestamp differences
must fit the modeled duration range; dates cannot underflow the epoch. Comparisons
and eager BOOL/string composition consume the resulting families as before.

```text
CPT(Elapsed,StopStamp-StartStamp);
CPT(NextStamp,StartStamp+LT#1ms);
CMP((StopStamp-StartStamp)>T#1s)OTE(Expired);
FAL(Calc,?,?,ALL,Next[Calc.POS],Stamps[Calc.POS]+LT#1ns);
```

CPT/FAL destinations must be scalar TIME32/TIME/LTIME for durations, or DT,
LDT, or a qualified legacy LINT for dates. The result must fit its declared
range and land on whole destination ticks. Complete writes establish
unknown destination cells. An omitted source can be copied through a direct
tag reference if every source tick fits the destination exactly. For example,
CPT and FAL can copy an omitted DT into an LDT destination. A subtraction of
two direct references to the same omitted duration or date gives zero,
including in Structured Text and through aliases or valid live indices. False/prescan and existing file modes
retain lazy reads. Required unknowns, precision/range errors and later faults
roll back the advance,
including earlier FAL cells and CONTROL progress. Earlier successful numeric/INC
advances stay committed. Temporal failures do not use FAL's REAL ER/prefix retry.

### Legacy LINT timestamp sources

CPT and FAL accept a scalar LINT source tag as a UTC timestamp in nanoseconds
in a temporal expression. For example,
`CPT(NextStamp,LegacyStamp+LT#1ns)` can write LDT and
`CPT(Elapsed,NewStamp-LegacyStamp)` can write LTIME. Exact assignment to DT
requires whole microseconds. Legacy LINT tags that store microseconds can use
the [raw MOV bridge](time-date-storage.md#exact-mixed-operands) to DT before
participating in a temporal expression.

Every reached LINT timestamp needs a known value in the LDT calendar range,
including when two references point to the same cell. In an ordinary numeric
CPT or FAL, LINT tags retain their integer semantics.

### Legacy LINT timestamp destinations

A time/date tag or typed literal can select a temporal CPT or FAL expression
with a scalar LINT destination. The expression must produce a timestamp, and
the destination stores UTC nanoseconds in the LDT calendar range. For example,
`CPT(LegacyStamp,StartDate+LT#1ns)` scales a DT StartDate to nanoseconds
before applying the offset. An omitted timestamp can propagate when all
possible results fit the calendar range, including in selected FAL cells.

### One addition or subtraction with an omitted operand

CPT, FAL and Structured Text assignments can carry omitted direct time
or date operands through a single addition or subtraction. Every possible
result must fit the destination's tick precision and range. For example,
`CPT(Total,DelayA+DelayB)` can write an unknown TIME when the export omitted
both TIME32 tags. An indexed source must still resolve. FAL processes the
unknown result as a completed cell, and a later fault rolls back the
destination writes and CONTROL progress for the advance.

### Nested arithmetic with omitted operands

CPT and FAL can carry an unknown result through nested addition, subtraction,
and unary duration signs. Every possible intermediate must stay in its
canonical LTIME or LDT range. Only the final result must align with the
destination's tick precision. For example, `(Delay+LT#1ns)+LT#999ns` can
write an unknown TIME when Delay is an omitted TIME32. The final offset is
one whole microsecond even though the first addition uses nanosecond precision.

Repeated references to an omitted cell share the same value in the calculation,
including through aliases and live indices. For an omitted TIME32 Delay,
`(Delay+LT#1ns)-Delay` can write one nanosecond to LTIME. Each intermediate
must still fit its own range. The same expression with an omitted LTIME Delay
faults because the initial addition could overflow. Live indices must resolve
before the emulator can identify their cells.

In **Wide expression lab**, set TemporalMathIndex=1 and TemporalMathEnabled=true.
Elapsed=1ns, Next=1767225600000001001ns, Total=2001ns, Negative=-1ns,
Selected[1]=2001ns and Match=true (all have TemporalMath prefix). The routine uses
shared TemporalHighStamp/Stamp/HighDuration. Enable TemporalMathCoarseEnabled
to demonstrate rejected fractional TIME ticks; change TemporalHighDuration to
1000ns to obtain an exact Coarse=2us. Index99 and LateDivisor0 demonstrate rollback.
The report exposes temporal_expressions. FBD/SFC temporal arithmetic and native
precision/status/fault/layout/lifecycle parity remain unqualified.

## Structured Text time and date arithmetic

In the v35 ControlLogix 5580 emulator profile, an assignment can use one
`+` or `-` between scalar temporal tags, selected elements or typed literals.
Adding or subtracting durations produces a duration. Subtracting two dates
also produces a duration. Adding a duration to a date in either order or
subtracting a duration from a date produces a date.

```text
FineStamp := StartStamp + LT#1ns;
Elapsed := FineStamp - StartStamp;
```

Operands and results use exact integer nanoseconds within the shared LTIME
and LDT bounds. The destination must have the result's family, fit its
declared range and represent the result in whole ticks. For instance,
assigning `T#1us + LT#1ns` to TIME faults because 1001 nanoseconds is a
fractional microsecond. A reached fault rolls back earlier writes in the
same advance. Unreached branches leave live indices and values unevaluated.

### Unary duration signs in Structured Text

An assignment can apply unary `+` or `-` to one duration tag, selected
element or typed duration literal. For example, `Offset := -Delay;`
negates a TIME32 Delay and can store it as TIME32, TIME or LTIME when the
result fits exactly. With an omitted source, every possible result must fit
the destination's precision and range before the emulator can write an
unknown result.

Chained operations and mixed arithmetic with ordinary numbers are outside
this profile. Native Studio 5000 v35 behavior remains unverified.

### Legacy LINT timestamps in Structured Text

An explicit time/date tag or literal can select temporal arithmetic or a
comparison. A typed time/date destination can also select a temporal
assignment. In this profile, scalar LINT tags hold UTC nanoseconds and must
fit the LDT calendar range. For example:

```text
LegacyNext := StartDate + LT#1ns;
Elapsed := EndDate - LegacyStart;
Done := LegacyNext > StartDate;
```

Assignments can copy a timestamp between LINT and DT/LDT or calculate a
timestamp or duration with one addition or subtraction. A DT destination
requires exact microseconds. A raw LINT source must have a known,
calendar-valid value. A typed timestamp omitted from an export can carry
through to a LINT destination when every possible result fits. Ordinary LINT
arithmetic retains its signed integer semantics.
