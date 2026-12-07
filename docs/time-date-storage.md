# Ladder time and date storage

LogixLab models scalar time and date tags in Standard v35 ControlLogix 5580
projects (L81E through L85E). MOV accepts temporal tags and typed literals, CLR
writes zero ticks, and EQU, NEQ, LES, LEQ, GRT and GEQ compare time operands
within one family. ADD and SUB handle the duration and timestamp combinations
below.
The operations also work on selected array elements, explicit UDT members and
aliases. A zero date represents the UTC epoch.

| Type | Storage unit | Literal example |
| --- | --- | --- |
| TIME32 | Microseconds, 32-bit duration | T32#-1ms_501us |
| TIME | Microseconds, 64-bit duration | T#1s_250ms_7us |
| LTIME | Nanoseconds, 64-bit duration | LT#1s_42ns |
| DT | Microseconds from the UTC epoch | DT#2026-01-01-00:00:00.000_001 |
| LDT | Nanoseconds from the UTC epoch | LDT#2026-01-01-00:00:00.000_000_001 |

Duration components use underscores and descending units. TIME32 accepts
±2,147,483,647 microseconds. TIME and LTIME accept signed durations through
31 days, 12 hours, 59 minutes and 59 seconds plus the maximum fractional
second for the type. DT and LDT accept UTC times from January 1, 1970 through
the end of December 31, 2250, at their respective precision. Date literals
without an offset use UTC in the emulator. An explicit (UTC+HH:MM) or
(UTC-HH:MM) offset converts to UTC before the range check. See installed
Logix Designer v35 help 414477 and 14452 and
[Rockwell's time and date type reference](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/time-and-date-data-types.html).

Decorated L5X scalar and array values accept matching typed literals or
decimal tick counts. The tag watch, change history, inspector and HTTP
state/snapshot use decimal text to preserve all digits. The ladder inspector
shows the exact parsed ticks and declared type for each valid time literal.
Enter a decimal tick count when editing from the browser. A matching typed literal is also accepted by the local write API.

[Simulated ladder MSG Data Table reads and writes](ladder-message.md#supported-configuration-and-timing)
copy exact stored ticks between endpoints of the same time or date type.

## Structured Text time and date assignments

In the v35 ControlLogix 5580 emulator profile, Structured Text can assign a
scalar tag or typed literal within the duration family (TIME32, TIME, LTIME)
or the timestamp family (DT, LDT). An assignment such as
`Stamp := LDT#2020-10-25-11:05:20.123_456_789;` copies exact nanosecond ticks
when Stamp is LDT. If Start is DT, `PreciseStart := Start;` scales each
microsecond to 1000 nanoseconds when PreciseStart is LDT. Narrowing requires
whole destination ticks and a result within the declared range.

Aliases, members and indexed elements use the normal reference rules.
A reached assignment can establish an unknown destination. A direct tag copy
can also carry an omitted value through when every source tick fits the
destination exactly. Preflight checks the declared types and scalar shape, and a skipped branch leaves live indices
and source values unevaluated. Fractional or out-of-range results fault on
execution and roll back the advance.

A non-retentive `[:=]` destination clears to zero ticks during modeled
prescan. A later fault restores the advance's earlier writes. See
[ST arithmetic](time-date-conditions.md#structured-text-time-and-date-arithmetic)
for permitted mixed-precision operations. ST assignments require a scalar
destination.
Rockwell describes [Structured Text uses of time and date data](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/time-and-date-data-types.html).
Native v35 assignment behavior remains unverified.

## Exact mixed operands

MOV scales ticks within the duration family (TIME32, TIME, LTIME) or the
timestamp family (DT, LDT). A nanosecond-to-microsecond move requires an exact
multiple of 1000. Out-of-range or fractional results fault on a reached rung
and preserve the modeled advance. The exact-only rule is the emulator's
conversion policy.

A LINT tag can supply raw microsecond ticks to DT or raw nanosecond ticks to
LDT. A DT or LDT tag or typed date literal can copy its raw ticks to LINT.
No unit change occurs on either bridge: LINT has no stored unit metadata. For
example, LINT 1767225600000001 moves to DT as 2026-01-01 00:00:00.000001 UTC
and moves back unchanged. Moving that same number to LDT instead interprets it
as nanoseconds. Ordinary DT/LDT moves still scale units exactly. DT/LDT calendar
range checks remain in force; invalid raw timestamps roll back the advance.

The raw LINT bridge uses ladder MOV with declared LINT and date tags, selected
elements, UDT members and aliases, or typed DT/LDT source literals.
Installed v35 help 14688 and 414477 document the timestamp interoperability and
the direct DT bridge for legacy microsecond tags. Native overflow/status and
fault continuation remain unverified.
See [Rockwell's LINT and time guidance](https://www.rockwellautomation.com/en-za/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/time-and-date-data-types.html).

Comparisons within one family use exact nanoseconds, so a one-nanosecond
difference is visible even when the other operand is in microseconds.

Preflight checks types, scalar shape, permissions, literal bounds and index
grammar. False rungs and prescan skip live values and indices. A complete MOV
or CLR can establish an unknown selected element. Bad indices, required
unknown values and later faults roll back the advance.

### Comparing legacy LINT timestamps

EQU, NEQ, LES, LEQ, GRT and GEQ accept a scalar LINT tag on either side of
a DT or LDT tag or typed literal. The LINT stores nanoseconds since the UTC
epoch and must fit the LDT calendar range. For example,
`GEQ(LegacyNanoseconds,StartDate)` compares the raw LINT ticks with the DT
value scaled from microseconds to nanoseconds. Projects that store legacy
microseconds in a LINT can first use the raw MOV bridge to a DT tag.

Aliases and indexed elements follow ordinary ladder reference rules.
Omitted or out-of-calendar-range LINT data faults when the comparison is
reached. An omitted DT can still yield a determinate result against a known
valid LINT when their tick precision rules out equality. The mixed profile
requires a timestamp and a declared LINT tag. Pure LINT comparisons
keep their signed integer semantics. Native comparison parity remains
unverified. See installed v35 help 414477 and
[Rockwell's time and date type reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/time-and-date-data-types.html).

### Direct comparisons with omitted values

The six ladder relations can compare two references to the same omitted
time/date tag, including through aliases and live indices. If one operand
is known, the declared range of an omitted operand can fix the ordering.
For example, every TIME32 is less than `LT#1h`. Tick precision also matters
for equality. An omitted DT cannot equal an LDT whose nanoseconds fall
between microsecond ticks. A result that could change with the missing
value still faults.

### Ladder MOV with an omitted source

A reached MOV can write an unknown destination when the export omitted the
selected source and every possible source tick would fit the destination
exactly. This includes same-type moves, TIME32 to TIME or LTIME, TIME to
LTIME, DT to LDT, and DT or LDT to raw LINT. A move from LINT into a date
still requires a value for the calendar range check. Precision- or
range-reducing moves also require the source value. Indices must resolve,
and a later fault rolls back the destination write.

## Exact time arithmetic

ADD and SUB consume time tags or typed literals in the v35 5580 ladder profile.
They calculate in integer nanoseconds, then convert the result once to the
declared destination precision and check its range.

| Operation | Source types | Result type |
| --- | --- | --- |
| ADD or SUB | Two durations | Duration |
| ADD or SUB | One timestamp and one duration | Timestamp |
| SUB | Two timestamps | Signed elapsed duration |

### Legacy LINT source tags

In temporal ADD and SUB, either source can be a scalar LINT tag holding
UTC nanoseconds. It is treated as a timestamp and checked against the LDT
calendar range before calculating the result. For example,
`ADD(LegacyStamp,LT#1ns,NextStamp)` advances a legacy timestamp by one
nanosecond when NextStamp is LDT. `SUB(NewStamp,LegacyStamp,Elapsed)` can
write a signed LTIME duration.
An omitted LINT must be supplied even if both sources refer to the same tag,
because the operation still has to check the calendar range.

### Legacy LINT timestamp destinations

ADD and SUB can write raw UTC nanoseconds to a scalar LINT destination when
one source is a timestamp and the other is a duration. At least one source
uses a declared time/date tag or typed literal. For example,
`ADD(LegacyStamp,LT#1ns,LegacyStamp)` advances the timestamp in place.
The result must fit the LDT calendar range. A calculated duration requires a
duration destination. All-LINT arithmetic retains its signed integer semantics.

### Precision and lifecycle

SUB preserves source order. ADD of two timestamps is rejected. The
signed-duration result for two timestamps is the emulator's interpretation
of timestamp subtraction. An exact result can combine sub-microsecond sources
into a whole-microsecond value. Fractional destination ticks, a timestamp
outside the supported calendar range or a duration beyond its type range
fault and roll back the advance. SUB can write zero when its two source
references select the same omitted duration or date. The destination and
both source addresses still have to resolve.

### Arithmetic with an omitted source

Ladder ADD and SUB can carry omitted time/date operands through to an
unknown result when every possible result fits the destination exactly.
For example, an omitted TIME32 plus one
nanosecond fits LTIME over the entire TIME32 range. The same operation into
TIME would require fractional destination ticks, so it faults. Subtraction
checks the source order and both result extremes. A raw LINT source still
needs a value for the calendar check. With two omitted TIME32 tags,
either a sum or a difference fits TIME but may exceed TIME32. A subtraction
that selects the same cell on both sides still returns zero.

Structural validation checks both source types, scalar shape, destination
permissions and literal bounds. False rungs and prescan skip saved source
values and live indices. Reached operations can write unknown destinations
and preserve unwritten siblings. Legacy LINT microseconds can use the
separate raw MOV bridge into DT first. See installed v35 help 14623 (ADD),
14616 (SUB) and 414477 and
[Rockwell's time and date rules](https://www.rockwellautomation.com/en-za/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/time-and-date-data-types.html).

In **Data Lab**, enable TimeDateDemo and step. The TimeAndDate routine copies
a duration, writes date literals and compares timestamps one nanosecond apart.
LongStamp reads 1767225600000000001, EarlierNano is true, ShortDelay reads
-1501 and TimeToClear reads zero. ConvertedDuration reads 1250007000 and
DurationMatches is true. TimestampTicks and BridgedStamp retain the exact
LongStamp ticks. PromotedWallStamp reads 1767225600000001000. DurationTotal
reads 1248506 microseconds and DurationDelta reads -749993 microseconds.
NextStamp is one nanosecond after WallStamp, and NanoDelta reads 1.

## Legacy microsecond timestamp example

In **Data Lab**, MicrosecondBridge starts false and MicrosecondIndex starts at
99. Set the index to 1, enable the gate and step. MicrosecondTicks moves into
MicrosecondStamps[1] as DT and back to MicrosecondReadback without scaling.
Both read 1767225600000001; the neighboring DT guard ticks remain 101 and 999.
LiteralMicrosecondTicks receives the same value from a typed DT literal.
The first complete move establishes the initially unknown array element.

MicrosecondDivisor=0 faults after the moves and restores the entire advance;
restore 1 to retry. An enabled index of 99, an unknown input, or a negative or
out-of-calendar-range raw LINT timestamp likewise faults transactionally.
Disable the gate before returning its index to 99. Source and destination
selection retains normal false/prescan behavior and destination permissions.
See [the fixture](../source/samples/DataLab.L5X) and
[focused cases](../source/tests/test_time_mov_bridge.py).

## Reading timestamps and durations with GSV

[WallClockTime.CurrentValue](wall-clock-gsv.md) and [Task.StartTime](task-start-gsv.md)
can write DT directly. [TimeSynchronize clock reads](wall-clock-gsv.md#timesynchronize-clock-reads)
add CurrentTimeMicroseconds into DT and CurrentTimeNanoseconds into LDT,
without reducing nanosecond precision. Task.MinimumInterval and Task.MaximumInterval can
write TIME. [Program and Task scan durations](scan-time-gsv.md) can write
TIME32. These reads use integer microseconds, check the destination range
and keep the existing clock and measurement sources. In **System lab**,
enable ReadTypedTimes and step to see these reads and an exact DT-to-LDT MOV.

Lossy conversion, broader clock attributes, native packed layouts and CIP
time/date access remain separate. Native Studio/controller acceptance is
unverified.

[Time/date CMP/FSC conditions](time-date-conditions.md) now compare temporal
tags within duration or timestamp families using exact nanoseconds, with BOOL and
STRING/user-string composition. Existing lazy references, eager required sides,
ALL/numeric/INC progress and whole-advance rollback remain. Temporal literals,
arithmetic in expressions, numeric mixtures and native parity remain separate.

[Typed temporal CMP/FSC thresholds](time-date-conditions.md#typed-thresholds-and-dates)
now accept bounded T32/T/LT/DT/LDT literals, including negative durations,
fractional dates, UTC offsets and constant-only conditions. Exact nanosecond
comparisons, eager operands, existing file progress and rollback remain; generic,
ST/index/CPT/FAL temporal expressions and native parity stay separate.

[Temporal expression arithmetic](time-date-conditions.md#temporal-arithmetic-and-results)
adds bounded exact duration/date addition and subtraction across CPT/CMP/FAL/FSC.
CPT/FAL time/date results require the matching family, exact destination ticks
and declared range; temporal failures roll back the advance. ST/FBD/SFC,
unsupported operators and native parity remain separate.
