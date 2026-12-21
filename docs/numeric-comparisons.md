# Numeric ladder comparisons

[Typed bitwise operands](typed-bitwise-operands.md) extend the integer pattern
profile in app `26.1104.182610`: decimal L/U/UL constants preserve their declared
widths in AND/OR/XOR/NOT/MEQ. The arithmetic range-preservation rules remain
separate from these bit-pattern conversions.

[Typed integer operands](typed-integer-operands.md) extend this profile in app
`26.1104.180138`: decimal L/U/UL constants participate in the existing complete
source-range checks and exact integer calculations. Other consumer and narrowing
profiles retain their scope.

The v35 ControlLogix 5580 software profile validates EQU, NEQ, LES, LEQ, GRT,
GEQ, LIM, MEQ, ISNAN and ISINF structurally. Saved numeric values may remain unknown at import.
Declared types, scalar shape, static references and existing immediate/profile
restrictions are still checked, even on false rungs.

False rungs and ordinary prescan skip operand values and live indices. False
relations also skip operand type lookup for string comparisons. In ladder AOI
Logic or EnableInFalse, a reached null reference can recover through a
[Type 4 Code 95 handler](controller-handlers.md#recover-a-null-aoi-inout-access).
Downstream OTE instructions still clear their coils when rung power is false. True calls
resolve their addresses and read the values required for the comparison.
Required unknowns and invalid indices roll back earlier writes, coils, task and
time state, and existing AOI bindings.

In an [authored ladder AOI Prescan routine](controller-handlers.md#recover-a-nested-ladder-aoi-array-fault),
an omitted index in a direct relation, LIM, MEQ, CMP, ISNAN or ISINF skips
the rest of the AOI invocation and preserves earlier initialization. A
missing value at a resolved address still faults if the comparison needs it.

The six standalone relations also have a
[string tag and literal profile](string-operations.md#ladder-string-comparison-literals).
String ordering uses active bytes.

## NaN and infinity

Direct ladder comparisons can read exceptional values stored in a REAL or
LREAL tag. With NaN in either operand, NEQ goes true and EQU, LES, LEQ, GRT
and GEQ go false. LIM goes false with NaN in any of its three operands,
including reversed limits. The software orders negative infinity below
finite values and positive infinity above them.
[Rockwell controller guide, page 171](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm100_-en-p.pdf)
[Rockwell LIM reference](https://www.rockwellautomation.com/en-ie/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/compare-instructions/limit--limit-.html)

A known NaN also determines all six direct comparisons and LIM when the other
operands have omitted saved values. An enabled instruction still validates
every address, including live indices.

For a REAL or LREAL cell whose value was omitted, LES and GRT are false when
both operands resolve to that cell. This holds for finite values, infinities
and NaN. EQU, NEQ, LEQ and GEQ still need the value because their results
depend on whether it is NaN.

ISNAN goes true for NaN. ISINF goes true for positive or negative infinity.
Each takes one scalar REAL or LREAL tag. False rungs skip reading the source.
The predicates leave the source and math status flags alone.
[Rockwell ISNAN reference](https://www.rockwellautomation.com/en-za/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compare-instructions/is-not-a-number--isnan-.html)
[Rockwell ISINF reference](https://www.rockwellautomation.com/en-ua/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compare-instructions/is-infinity--isinf-.html)

Use `ISNAN(Quotient)OTE(QuotientIsNaN);` after a
[floating DIV](scalar-math.md#floating-div-with-a-zero-divisor).
Ladder `CMP` can also read a REAL or LREAL tag directly on either side of a
relation. For example, `CMP(Quotient<>Quotient)OTE(QuotientIsNaN);` detects a
NaN, and `CMP((Quotient>Limit)&&Ready)OTE(High);` can compare a stored infinity
within a Boolean condition. Required operands are still evaluated eagerly.
Numeric arithmetic and math functions inside the condition require finite inputs.
A [direct CMP relation](lreal-expressions.md#floating-cmp-with-omitted-operands)
can use a known NaN or the declared range of an omitted integer tag.
[Rockwell CMP reference](https://www.rockwellautomation.com/en-nl/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compare-instructions/compare--cmp-.html)

### ISNAN and ISINF in CMP and FSC expressions

Use either predicate as a Boolean operand in Ladder CMP and FSC. Each
predicate takes one scalar REAL or LREAL tag reference, including an array
element or alias. A reached predicate reads the stored floating-point value
directly. Missing saved values can fault the scan, and FSC rolls back its
search position if it reaches an unreadable element.

```text
CMP(IsNAN(Reading)||IsINF(Reading))OTE(ReadingInvalid);
FSC(Find,?,?,ALL,(Times[Find.POS]>Threshold)&&IsINF(Readings[Find.POS]));
```

The v35 ControlLogix 5580 emulator shares the check with the standalone Ladder
instructions. Native v35 acceptance remains unverified.
[Rockwell CMP and FSC operators](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/compare-instructions/valid-operators.html)

## Mixed numeric conditions

In the v35 ControlLogix 5580 software profile, ladder CMP and FSC keep the
operand types of each independent comparison in a mixed integer and floating
Boolean condition.
For example, a mask can use logical integer bits while a separate comparison
uses REAL, or a LINT comparison can distinguish adjacent counts above 2^53
while a separate comparison uses LREAL.

```text
CMP(((StatusWord AND 3)=1)&&(Speed>1.25))OTE(Ready);
FSC(Find,?,?,ALL,(Counts[Find.POS]=Target)&&(Temperature>20.0L));
```

Promotion still applies within each comparison, and every reached Boolean
operand is evaluated. A fault in a later comparison rolls back the advance,
including the FSC position. Native v35 precision for these combinations remains
unverified. [Rockwell CMP reference](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compare-instructions/compare--cmp-.html)

## Mixed floating comparisons with omitted integers

The six direct ladder relations can use the declared range of one omitted
integer operand when REAL or LREAL selects floating-point comparison. For
example, `GEQ(Count,0.0)` is true for an omitted UINT Count, and
`EQU(Count,0.5L)` is false. The emulator validates the selected address
and leaves the tag value omitted.

Ordering compares both ends of the declared range after promotion. For
example, the ULINT maximum rounds to 2^64 in both precisions, so a strict
comparison against that endpoint still needs the saved value. Equality and
inequality also check whether the known operand is an integer-valued float
within the promoted range.

### Structured Text and SFC comparisons

In the v35 ControlLogix 5580 profile, a Structured Text comparison can read
NaN or signed infinity directly from a scalar REAL or LREAL tag. This also
applies to SFC transitions and actions that use Structured Text, and to ST
inside an add-on instruction. For example, `Bad := Reading <> Reading;`
sets `Bad` for NaN. `AboveLimit := Reading > Limit;` treats positive infinity
as greater than every finite value. Negative infinity sorts below finite
values. With NaN, inequality is true and the other five relations are false.

This uses the same relation operators as ladder CMP and preserves the
precision of each expression profile. A calculation such as
`(Reading + 1.0) > Limit` still requires a finite `Reading`. Boolean
composition still evaluates both operands. Native v35 execution remains
unverified. [Rockwell comparison reference](https://www.rockwellautomation.com/en-ro/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/compare-instructions/not-equal-to--ne-.html)

### Floating LIM with an omitted integer

LIM can use the declared integer range with one omitted Low, Test, or High
operand and two known operands. It checks the order of promoted values at
both known boundaries, including equality, before deciding the result.
For an omitted SINT Count, `LIM(0.25,Count,0.75)` is false and
`LIM(0.75,Count,0.25)` is true because no SINT promotes into the gap.
`LIM(0.75,Count,-0.5)` still needs the saved value because zero falls in the
gap. Live indices must resolve, and the scan rolls back if the outcome
depends on the omitted value.

### Floating LIM with a shared omitted integer

When Test and either limit resolve to the same omitted integer cell, Test
is at an inclusive endpoint after promotion and LIM is true. This includes
aliases and live indices that select the same cell. When both limits resolve
to that cell, LIM checks whether its promoted value can equal the known Test.
For example, `LIM(Count,0.5L,Count)` is false for any integer Count.
`LIM(Count,1.0L,Count)` still needs the value.

With a known floating value and two distinct omitted integer cells, both
results are possible. Every pair of supported integer types shares the
range 0 through 127, so exchanging two distinct values on the same side
of the known value can change the outcome. A known NaN still forces false.

## Mixed integer ordering and limits

Standalone EQU, NEQ, LES, LEQ, GRT, GEQ and LIM accept mixed integer tags in the
v35 5580 profile when the highest-ranked operand type can represent the complete
declared range of every input. The rank, from low to high, is SINT, USINT, INT,
UINT, DINT, UDINT, LINT, ULINT. A larger common type is not invented when no
operand has that type; saved values do not relax declared-range checks.

For example, DINT -1 compares less than LINT 4294967295; UDINT 4294967295 equals
LINT 4294967295. UINT 65535 compares greater than DINT -1. INT/USINT and all-
unsigned width mixtures can retain their numeric values. SINT/USINT, DINT/UDINT
and LINT/ULINT pairs remain blocked because their highest-ranked unsigned type
cannot represent every negative source value. Adding an actual LINT operand to
a LIM can cover DINT/UDINT ranges; adding ULINT cannot cover a signed tag's range.

No floating-point conversion or bitwise zero extension is used. Comparands are
read-only, including constant tags, selected array/UDT members, program aliases
and AOI Input/InOut/local bindings. LIM remains inclusive: reversed limits select
values at or outside the endpoints, and equal endpoints select only that value.
Mixed narrow/wide limits retain exact adjacent 64-bit values.

Structural validation permits unknown saved values. False/prescan skip operand
values and dynamic indices, and downstream OTE coils still clear. Enabled
comparisons resolve their addresses. LIM requires both limit values.
In whole-project ladder scans,
[a cleared Type 4 Code 20 skips the comparison](controller-handlers.md#recover-contact-coil-ons-and-comparison-array-faults)
and preserves incoming rung power. Reached unknowns, unrecovered faults and
later errors restore prior writes/coils, task/time state and AOI bindings.
Comparisons only read their source operands.

Homogeneous and existing narrow/REAL rules remain separate. Mixed limits also
accept bounded constants as described below. Lossy signed/unsigned conversion,
REAL/LREAL mixtures, ST/CPT/CMP/FBD forms, other targets and native status/fault/
lifecycle parity remain unqualified. MEQ uses the separate bit-pattern rules below.
The report exposes `numeric_comparisons.mixed_integer_ordering`.

Enable **MixedRelations** in **Integer lab** for six relation and three limit
examples. Initially the six relations and `RelationInRange` are true;
`RelationExactLimit` and `RelationReversed` are false. Raising `RelationHigh` to
9007199254740993 makes the exact limit true. Setting `RelationTest` to 2 or 8
makes the reversed limit true. Disabling the gate clears all nine coils.

## Bounded constants in mixed limits

LIM can combine two different integer tag types with a constant in the Low,
Test or High position. For example, `LIM(0,WideValue,UpperLimit)` accepts a LINT
Test tag and a DINT High tag. `LIM(LowLimit,5,HighLimit)` accepts DINT/LINT limit
tags. Each constant must be an integer in signed DINT range and representable
in the highest-ranked **tag** type. Decimal and existing binary/octal/hexadecimal
integer spellings follow this same value rule; radix patterns above signed DINT
range do not acquire a negative interpretation.

Constants do not select a larger common type or relax complete tag-range checks.
Thus a zero constant cannot authorize a DINT/UDINT or LINT/ULINT mixture, and a
negative constant cannot be used with a highest-ranked unsigned tag type. Larger,
typed and REAL/LREAL constants remain outside this mixed profile. Homogeneous
LIM, binary comparison immediates and narrow/REAL rules keep their respective
profiles. MEQ uses the bit-pattern rules below.

A known Test or limit does not skip another required unknown operand. False
rungs and ordinary prescan skip values and live indices; true LIM consumes every
source. Comparands stay read-only, including aliases and AOI sources. Scan faults
roll back runtime changes; completed deferred prescan effects precede that scan
transaction and remain visible. Native lifecycle equivalence is unverified.

Enable **RelationConstants** in **Integer lab** for eight gated examples. Six
outputs start true; `LimitConstantReversed` and `LimitConstantExact` start false.
Setting `RelationTest` to 2 makes the reversed endpoint true. Setting `SignedInput`
to 65535 makes the exact-value test true. The original value 9007199254740993
remains exact when it exceeds the UINT high limit. Disabling the gate clears all
eight outputs. The report describes this boundary in
`numeric_comparisons.mixed_integer_ordering.constants`.

## Mixed integer tag widths

App `26.1103.081017` allows all tag-only combinations of SINT, INT, DINT, LINT,
USINT, UINT, UDINT and ULINT in ladder MEQ for the v35 ControlLogix 5580 profile.
Source, Mask and Compare are read-only inputs: constant tags, aliases, selected
array/UDT members and existing AOI Input/InOut/local bindings are accepted.
Each declared pattern is zero-extended before comparing `(Source & Mask)` with
`(Compare & Mask)`. Negative DINT values retain 32 bits when combined with a
64-bit operand; negative LINT values retain 64 bits. No floating-point conversion
is used, so adjacent 64-bit values remain distinguishable.

An enabled MEQ checks all addresses. When it compares different operands, it
reads the mask. If the mask selects no bits within a comparand's declared
width, its masked value is zero even when the export omits the saved value.
A zero mask therefore returns true once all addresses are valid. A mask that
selects any stored bit still requires that comparand's value.
[Rockwell MEQ reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/compare-instructions/mask-equal-to--meq-.html)

For example, SINT -1 under a ULINT mask of 65536 matches LINT 0, because the
byte pattern contains only eight set bits. DINT -1 under LINT -1 matches ULINT
4294967295, rather than the full 64-bit all-ones pattern.

[Plain and typed immediates](typed-bitwise-operands.md#plain-immediates-with-wide-tags)
also mix with all eight types. The mask, source and compare operands each
accept signed DINT and 32-bit radix constants. For example,
`MEQ(Source,16#FFFF_FFFF,1)` tests the low 32 bits of a ULINT or LINT source.
Previously accepted homogeneous LINT calls preserve their existing signed
immediate promotion. REAL/LREAL operands remain outside MEQ's integer profile.

LIM includes both endpoints; reversed low/high limits select the outside ranges.
Equal limits select the single matching value.

Arithmetic comparisons keep their existing numeric conversion rules. Complete
arithmetic promotion and native status/fault/lifecycle behavior remain unqualified.
Other controller profiles and
string comparisons keep their separate paths. No ST call or FBD form is added.
The API report exposes this bounded profile under `numeric_comparisons`.

Choose **Data lab** and enable `CompareEnable`. `MaskedMatch`, `InRange` and
`CompareEqual` show masked, range and ordinary equality tests. With the gate
false, set `CompareIndex` outside the array and step: the coils clear without
consuming the invalid index. Enabling the gate then reports a modeled fault;
correct the index to retry.

Enable `MixedCompare` for three additional examples. Initially `MixedMaskMatch`
is true and `MixedExactMatch`/`MixedWidthMatch` are false. Set `MixedExpectedExact`
to 9007199254740993 and `MixedExpected` to 4294967295: the exact and width tests
become true and the first test becomes false. Disabling the gate clears all three
coils. Wide tag values are exchanged as decimal strings to retain precision.

Reference basis: installed Studio 5000 v35 **Compare Instructions** (14591),
**Mask Equal To (MEQ)** (14602), and **Limit (LIM)** (14610). The published
[MEQ reference](https://www.rockwellautomation.com/en-nl/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compare-instructions/mask-equal-to--meq-.html)
also documents narrow zero extension and false-rung propagation. Software-model
and HTTP checks do not establish native controller equivalence.

[Mixed LREAL comparisons/LIM](mixed-lreal-comparisons.md) promote numeric tag
inputs to binary64 when at least one input is LREAL. This includes both source
orders and any limit position; large integers can round before comparison.
Immediates and CMP/ST expressions remain separate.

[Matching-tag LREAL ladder math](lreal-math.md) adds a separate finite binary64
profile for seven basic operations and six direct relations/LIM. Other operand forms,
immediates, ST/CPT/CMP and native precision/status/lifecycle parity remain open.

[Integer constants with LREAL](lreal-constants.md) additionally qualify signed
DINT-range literals for binary arithmetic, direct relations and LIM. Floating,
typed and larger literals remain excluded; an actual LREAL source is required.

[REAL comparison promotion](mixed-real-comparisons.md) additionally converts
numeric tag/constant operands to float32 when a REAL tag is present and no
LREAL input selects binary64. Integer-only ordering remains exact.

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

## MEQ of the same integer address

When Source and Compare resolve to the same integer address, they match under
any mask, including when the export omits the comparand or mask value. This
applies to aliases and live array indices. An enabled rung still validates
all references and the actual mask address. If one live index selects a
different element on a later scan, MEQ requires the mask and any selected
comparand values for that scan.

## Direct comparisons with omitted integer values

In the v35 ControlLogix 5580 software profile, standalone EQU, NEQ, LES,
LEQ, GRT and GEQ can evaluate with one omitted integer tag when every
value in its declared range gives the same result. For example,
`LES(PartCount,128)` is true for an omitted SINT. `EQU(PartCount,128)`
is false, while `EQU(PartCount,127)` still needs the actual value.
The same rules apply when the omitted tag is the second operand.

When both operands resolve to the same omitted integer cell, EQU, LEQ and GEQ
return true. NEQ, LES and GRT return false. For example, `EQU(FirstCount,Counts[Slot])`
returns true if `FirstCount` aliases `Counts[0]` and `Slot` is zero, even when
`Counts[0]` has no saved value. Each scan resolves the current addresses.

The range check uses exact signed and unsigned bounds, including 64-bit
endpoints. Both operand addresses and the instruction's type and conversion
rules still apply. An invalid address or a result that depends on an omitted
value stops and rolls back the advance. This covers the emulator's direct
integer comparisons with incomplete exports. Native runtime parity remains
unverified.

### Integer CMP and FSC with omitted operands

Direct integer relations in ladder CMP and FSC use the same exact ranges
and shared-cell checks. For example, `CMP(Count<128)` is true for an omitted
SINT Count. `CMP(FirstCount=Counts[Slot])` is true when the current addresses
identify the same omitted cell. Narrow integer and qualified wide or mixed
expressions retain their existing type and constant checks.

The rule applies to a tag used directly as a relation operand. Arithmetic
such as `Count+1` still requires the stored value, and sibling expressions
are evaluated eagerly. FSC preserves first-match order by faulting and
rolling back whenever an omitted value could change the current result.

### BOOL equality with omitted values

For the v35 ControlLogix 5580 profile, ladder CMP and FSC can decide a direct
BOOL comparison when both references resolve to the same omitted cell.
`CMP(FirstFlag=Flags[Slot])` is true when `FirstFlag` aliases `Flags[0]` and
`Slot` is zero. The same operands with `<>` yield false. This also works with
packed integer bits and within qualified integer, floating-point and temporal
conditions.

The comparisons leave the stored value omitted. Invalid addresses, distinct
cells whose values are required, and other expressions that need the omitted
value still fault. Boolean composition evaluates both sides.

## LIM with an omitted integer Test

Ladder LIM can decide the result from known integer limits and the entire
declared range of an omitted Test tag. For normal limits, a Test range
entirely inside the inclusive limits returns true. A disjoint range returns
false. For reversed limits, the instruction accepts the values outside the
open gap between them. Adjacent reversed integer limits leave no gap.
[Rockwell LIM reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/compare-instructions/limit--limit-.html)

For example, `LIM(-128,Count,127)` is true for an omitted SINT, and
`LIM(128,Count,-129)` is false. `LIM(1,Count,0)` is true for
every integer, while `LIM(1,Count,-1)` requires the actual Test value because
zero is inside the gap.

### LIM with omitted limits

Integer LIM can use the declared ranges of omitted lower or upper limits as
well. For an omitted SINT Limit, `LIM(Limit,200,300)` is true and
`LIM(Limit,200,150)` is false. Every possible limit is at most 127.
`LIM(Limit,128,-129)` is true across all possible reversed limits.

When Test and either limit resolve to the same omitted cell, the test is
true. If both limits resolve to the same omitted cell, a Test outside that
cell's range always returns false. Aliases and live indices follow the same
rules. Unresolved addresses and comparisons that could change with the
omitted values roll back the advance.

Floating-point LIM also handles [one omitted integer](#floating-lim-with-an-omitted-integer),
[two references to the same omitted integer](#floating-lim-with-a-shared-omitted-integer)
or a [known NaN](#nan-and-infinity).
The omitted-value behavior is part of the emulator's software model.
