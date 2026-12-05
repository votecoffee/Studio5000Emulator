# Scalar arithmetic and bitwise operand selection

[Typed bitwise operands](typed-bitwise-operands.md) extend the integer pattern
profile in app `26.1104.182610`: decimal L/U/UL constants preserve their declared
widths in AND/OR/XOR/NOT/MEQ. The arithmetic range-preservation rules remain
separate from these bit-pattern conversions.

[Typed integer operands](typed-integer-operands.md) extend this profile in app
`26.1104.180138`: decimal L/U/UL constants participate in the existing complete
source-range checks and exact integer calculations. Other consumer and narrowing
profiles retain their scope.

The v35 ControlLogix 5580 ladder profile validates these existing operations
without requiring saved scalar values or live indices:

| Arithmetic | Integer bitwise |
| --- | --- |
| ADD, SUB, MUL, DIV, MOD, NEG, ABS | AND, OR, XOR, NOT |

Declared scalar types, references, destination permissions and the existing
homogeneous wide/immediate rules remain checked, with the widening tag/constant
arithmetic extension below. Invalid shapes, BOOL operands, unsupported bitwise
floating-point forms and excluded arithmetic type mixes still fail static
validation, including on false rungs. Standalone bitwise integer tags
use the separate mixed-type profile below.

False rungs and ordinary prescan skip operand values and dynamic indices. A true
instruction consumes every required source value. Its complete numeric write
can establish an unknown destination element or member without reading the old
value. Aliases and existing AOI InOut/local bindings use the same storage rules.
Unwritten siblings remain unknown. Reached unknowns, invalid indices, zero
divisors in floating DIV into an unsigned integer, excluded ranges and later
faults roll back the complete advance,
including values, task/time state and existing AOI bindings.

In an [authored ladder AOI Prescan routine](controller-handlers.md#recover-a-nested-ladder-aoi-array-fault),
the operations above and CPT can skip the rest of the invocation when a
missing array index prevents operand selection. Earlier initialization survives.
The interrupted instruction leaves its result and arithmetic flags untouched.
A required value at a resolved address and a divide-by-zero during this
routine still roll back prescan.

Structural validation and operand selection apply to all eleven operations.
Integer division into integer destinations truncates toward zero; integer remainder retains the
dividend's sign. Wide homogeneous and qualified widening-tag arithmetic stay exact.
[Signed ADD/SUB](#signed-add-and-sub-overflow), [MUL into SINT or INT](#multiply-into-sint-or-int)
and [DIV/MOD into SINT or INT](#divide-and-modulo-into-sint-or-int) can wrap and
continue.
[ABS and NEG](#absolute-value-and-negation-at-the-signed-minimum) also continue
at the signed minimum. Other checked integer arithmetic errors roll back the
advance.

## Carry after integer ADD and SUB

On the v35 ControlLogix 5580 profile, `XIC(S:C)` and `XIO(S:C)` read a
ladder rung's carry flag. After a successful integer ADD or SUB, the emulator
uses the destination's bit width. ADD sets carry when the unsigned sum exceeds
that width. SUB sets carry when the unsigned left operand is smaller than the
right operand and subtraction borrows.

For example, `ADD(-1,1,Sum)XIC(S:C)OTE(Carried);` stores zero and sets
`Carried` when `Sum` is DINT. The addition of the two bit patterns produces
a carry even though the signed result fits. `SUB(1,2,Diff)XIC(S:C)OTE(Borrowed);`
stores -1 in DINT `Diff` and sets `Borrowed`.

The last successful integer ADD or SUB on the rung updates the flag.
An inactive instruction or a floating calculation leaves it alone. `OTE(S:C)`
writes the rung condition, and `OTL(S:C)` sets carry when powered. Use a false
OTE to clear carry. Each rung starts clear. Called routines and AOI bodies start
with their own flags, and returning restores the caller's flag. Native mixed-width
flag behavior and overflow continuation remain unverified.
[Rockwell math status flags](https://www.rockwellautomation.com/en-za/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/math-status-flags.html)
[Rockwell carry and borrow reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm015_-en-p.pdf#page=57)

## Zero and negative results

On v35 ControlLogix 5580 ladder rungs, `XIC(S:Z)` tests whether the latest
modeled numeric result stored on the rung equals zero. `XIC(S:N)` tests
whether it is less than zero. Use `XIO` for the inverse. The contacts read the
converted destination value. For example, `DIV(-1.0,4.0,Result)` into DINT
sets `S:Z` because the stored integer is zero. Both floating zeros set
`S:Z`. NaN clears both flags, and negative infinity sets `S:N`.

OTE writes the rung condition to either flag. A powered OTL sets the addressed
flag and a powered OTU clears it. False OTL and OTU retain the flag. These coils
write only the selected flag. For example, `OTL(S:N)OTL(S:Z)` sets both until
another instruction updates them.

Standalone scalar arithmetic and bitwise instructions, standalone roots, powers,
logarithms and trigonometry, TRN, TOD, FRD, and numeric MOV and CLR update both
flags from the stored value when executed. Each rung starts with both clear. Nested routine
and AOI execution preserve the caller's flags.
Expression and other instruction coverage, native status bit details and
overflow effects remain unverified.
[Rockwell math status flags](https://www.rockwellautomation.com/en-dk/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/math-status-flags.html)

## Overflow status

In the v35 ControlLogix 5580 ladder profile, `XIC(S:V)` reads the current rung's
overflow flag and `XIO(S:V)` tests its inverse. `OTE(S:V)` copies rung power
to the flag. `OTL(S:V)` sets it when powered and `OTU(S:V)` clears it when
powered. Both retain the flag when false. Each rung starts clear. A nested
routine or AOI restores the caller's flag when it returns.

Integer MOV sets the flag when the stored value differs from its integer
source. [REAL MOV into SINT or INT](numeric-storage.md#real-moves-into-sint-or-int)
sets it when the stored value differs from the rounded integer.
[REAL and LREAL TRN](size-truncate.md#real-and-lreal-trn-into-sint-or-int)
sets it when the stored low bits change the truncated integer. String MOV
sets it when the source exceeds destination capacity.
[Ladder BCD](numeric-conversions.md#ladder-saturation-and-status) sets it
when TOD clamps to zero or the packed maximum, or when FRD narrows a decoded
value into SINT or INT.
Modeled DIV and MOD with a zero divisor also set it, as does an infinity result
converted to a signed integer limit. A normal modeled numeric result or
unclipped string MOV clears the flag. If the controller export explicitly
enables `ReportMinorOverflow`, setting the flag also raises `S:MINOR` for the
task invocation. Clearing `S:V` leaves that task status intact.

For integer ADD and SUB with a SINT, INT or DINT destination, see
[signed arithmetic overflow](#signed-add-and-sub-overflow). Native fault records
and status qualification remain open.
[Rockwell controller status](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/studio-5000-logix-designer/controller-properties/runtime-controller-configuration-and-status.html)
[Rockwell replacement guide](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm100_-en-p.pdf#page=167)

## Signed ADD and SUB overflow

In the v35 ControlLogix 5580 ladder profile, integer ADD and SUB store the low
bits of the result in SINT, INT and DINT destinations and continue the rung.
For example, ADD of 127 and 1 into SINT stores -128. SUB of -128 and 1 into
SINT stores 127. Both set `S:V`. `S:N` and `S:Z` test the stored value,
and `S:C` reflects carry or borrow independently. With `ReportMinorOverflow`
enabled, the task can also test `S:MINOR`.

LINT and unsigned destinations, the checked wide-to-narrow conversion
profile, and [other checked arithmetic results](#absolute-value-and-negation-at-the-signed-minimum)
retain their range checks. A later error rolls back the advance, including
the wrapped value and downstream coil writes.
[Rockwell math status flags](https://www.rockwellautomation.com/en-se/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/math-status-flags.html)

## Multiply into SINT or INT

For standalone integer MUL in the v35 ControlLogix 5580 ladder profile, a
DINT-range product writes its low destination bits to SINT or INT and
continues the rung. For example, MUL of 64 and 2 into SINT writes -128 and sets
`S:V`. A product that fits the destination clears `S:V`. The stored value
drives `S:N` and `S:Z`, and MUL preserves the rung's carry flag. With
`ReportMinorOverflow` enabled, narrowing also sets the task's `S:MINOR`.

Products beyond signed DINT range and the checked wide-to-narrow conversion
profile retain the existing range checks. Native controller results remain
unverified.
[Rockwell compute/math instructions](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compute-math-instructions.html)

## Divide and modulo into SINT or INT

In the v35 ControlLogix 5580 ladder profile, standalone integer DIV and MOD
can store the low bits of a DINT-range quotient or remainder in SINT or INT.
DIV truncates the quotient toward zero, and MOD gives the remainder the
dividend's sign before converting the result. For example, dividing 25675 by
131 gives a quotient of 195 and a remainder of 130. Stored in SINT, they
become -61 and -126, and both instructions set `S:V`. `S:N` and `S:Z`
reflect the stored value, and the existing carry flag is retained.

With a zero divisor, DIV stores the dividend using the same DINT-range
conversion. MOD stores zero. Both set `S:V`, and the task can read
`S:MINOR` when `ReportMinorOverflow` is enabled. Checked wide-to-narrow
forms and quotients outside DINT range retain their range checks. Native
controller results remain unverified.
[Rockwell DIV reference](https://www.rockwellautomation.com/en-cz/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/compute-math-instructions/divide--div-.html)
[Rockwell MOD reference](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compute-math-instructions/modulo--mod-.html)

## REAL arithmetic into SINT or INT

In the v35 ControlLogix 5580 ladder profile, standalone ADD, SUB, MUL, DIV,
MOD, NEG and ABS can narrow a finite REAL result into SINT or INT. The
instruction rounds the binary32 result to the nearest integer, with ties
going to even. If that integer fits DINT, the instruction stores its low
destination bits and sets `S:V` when the value changes. For example,
`ADD(126.5,1,Byte)` stores -128 in SINT `Byte` and continues the rung.

`S:N` and `S:Z` reflect the stored result. If `ReportMinorOverflow` is
enabled, narrowing also sets the current task's `S:MINOR`. A rounded result
outside DINT range fails the conversion. LREAL arithmetic, other destination
types and expressions use their existing range checks.
[Rockwell data conversions](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/37-00/contents-ditamap/data-conversions.html)
[Rockwell compute/math instructions](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compute-math-instructions.html)

## Absolute value and negation at the signed minimum

In qualified v35 ControlLogix 5580 ladder logic, integer ABS or NEG with a source
equal to the SINT, INT or DINT destination minimum stores that minimum and sets
`S:V`. For example, ABS of -128 into SINT stores -128 because +128 does not fit.
The rung continues with `S:N` set, `S:Z` clear and `S:C` retained. If
`ReportMinorOverflow` is enabled, the task can also test `S:MINOR`.

The same source written to a wider destination gives the positive result when
it fits. Other out-of-range unary results retain their range checks. Native
controller acceptance of the modeled NEG edge case remains open.
[Rockwell ABS reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/compute-math-instructions/absolute-value--abs-.html)

## Integer MOD with a zero divisor

In the v35 5580 ladder profile, an enabled integer MOD with a zero divisor
writes zero and passes rung power through. The instruction still requires both
sources to be known, a valid destination and all applicable integer conversions
to succeed. The task can read `S:MINOR` after the write when the controller
export explicitly enables `ReportMinorOverflow`. The flag starts clear on the
next task invocation. Native fault-record parity remains unverified.
[Rockwell MOD reference](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compute-math-instructions/modulo--mod-.html)

## Integer SUB and MOD with omitted values

In the v35 5580 ladder profile, `SUB(First,Second,Result)` stores zero when
First and Second resolve to the same omitted integer cell. The zero result
sets `S:Z` and clears `S:N`, `S:V` and the subtraction borrow flag `S:C`.

With a known integer divisor of `1` or `-1`, `MOD` stores zero even if the
dividend was omitted. This sets `S:Z`, clears `S:N` and `S:V`, and retains
the rung's existing `S:C`.

Both instructions validate the live operand and destination addresses.
The checked integer profile still requires the value if an input conversion
could reject it. Floating-point arithmetic and the existing zero-divisor
rules retain their operand requirements.

## Integer MUL with an omitted factor

A known integer zero in either source position determines the product when the
other factor's saved value is omitted. This applies to a zero tag or a
qualified integer literal. MUL validates both source addresses and the
destination, writes zero, sets `S:Z`, clears `S:N` and `S:V`, and retains
the rung's `S:C`.

The floating-point and checked integer input-conversion profiles still require
both factor values. They can encounter nonfinite values or failing conversions
even when one factor is zero.

## Integer DIV with an omitted dividend

For range-preserving integer operands in the v35 5580 ladder profile, DIV
writes zero if the known divisor magnitude exceeds every possible dividend
magnitude. For an omitted SINT, a divisor of 129 or -129 gives zero. A divisor
of 128 still needs the dividend because -128 would give -1. DIV checks live
addresses, sets `S:Z`, clears `S:N` and `S:V`, and preserves `S:C`.

A divisor of zero or an omitted divisor still requires its normal operand
checks. Checked input narrowing still requires the saved value. The same
range rule is available in [integer ladder expressions](integer-expressions.md#integer-arithmetic-with-omitted-operands).

## Integer DIV with a zero divisor

In the v35 5580 ladder profile, an enabled integer DIV with a zero divisor
copies the dividend to the destination and passes rung power through. Both
sources must be known, and the destination and any integer conversions must
be valid. The task can read `S:MINOR` after the write when the controller
export explicitly enables `ReportMinorOverflow`. The next task invocation
starts with the flag clear. Native fault-record parity remains unverified.
[Rockwell DIV reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/compute-math-instructions/divide--div-.html)

## Floating DIV with a zero divisor

On a v35 5580 ladder rung, floating DIV with a zero divisor writes NaN when
both converted operands are zero. For a nonzero dividend, the software writes
signed infinity using the signs of the operands. This includes divisors that
round to signed zero in the selected precision. REAL and LREAL store the
exceptional value. SINT, INT, DINT and LINT store zero for NaN, their maximum
for positive infinity and their minimum for negative infinity. A successful
write continues the rung and sets the current task's `S:MINOR` bit if the
controller export explicitly enables `ReportMinorOverflow`.

The web monitor and change history display these values as `NaN`, `Infinity`
or `-Infinity`. A device snapshot reports a scalar exceptional value with bad
quality. A later instruction that requires finite operands can still roll back
the scan. Unsigned conversions, native math overflow flags and fault-record
parity remain unverified.
[Rockwell DIV reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compute-math-instructions/divide--div-.html)
[Rockwell controller replacement guide, pages 152 and 171–172](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm100_-en-p.pdf)

## Arithmetic on NaN and infinity

Standalone ladder ADD, SUB, MUL, DIV, NEG and ABS can read NaN and infinity
from REAL and LREAL tags. The v35 5580 model applies IEEE floating-point
arithmetic. Opposite infinities add to NaN, multiplying infinity by zero
produces NaN, and dividing a positive finite value by negative infinity
produces negative zero. NEG and ABS can change the sign of infinity.

A floating destination receives the result. For signed integer destinations,
NaN becomes zero and infinities become the corresponding signed limit. An infinity
converted to a signed integer sets the task's modeled `S:MINOR` bit when
`ReportMinorOverflow` is explicitly enabled. The zero-divisor rules above apply
when the divisor is zero, including when the dividend is already NaN.

Unsigned destinations reject nonfinite results. Reached operands are still
required and faults roll back the advance. Finite results use the applicable
conversion, including [REAL arithmetic into SINT or INT](#real-arithmetic-into-sint-or-int).
Expressions retain their range checks. Native NaN payloads, math flags and
fault records remain unverified.
[Rockwell floating-point reference](https://www.rockwellautomation.com/en-in/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/floating-point-values.html)

## Widening integer tag arithmetic

Standalone ADD, SUB, MUL, DIV, MOD, NEG and ABS may mix integer tag types when
the destination can represent the **complete declared range** of each source.
This is a v35 5580 ladder profile. It does not infer eligibility from the current
saved values. Signed values keep their sign, unsigned values keep their numeric
value, and no floating-point conversion occurs.

| Destination | Source types whose complete range it covers |
| --- | --- |
| SINT | SINT |
| USINT | USINT |
| INT | SINT, USINT, INT |
| UINT | USINT, UINT |
| DINT | SINT, USINT, INT, UINT, DINT |
| UDINT | USINT, UINT, UDINT |
| LINT | SINT, USINT, INT, UINT, DINT, UDINT, LINT |
| ULINT | USINT, UINT, UDINT, ULINT |

This extends mixed forms involving LINT or unsigned tags. Existing narrow and
homogeneous rules remain available separately. For example, adding DINT -1 to
UDINT 4294967295 into LINT produces 4294967294; negating USINT 255 into INT
produces -255. ABS of DINT -2147483648 into LINT produces 2147483648.
DIV truncates toward zero; MOD follows the dividend's sign. Results must fit the
destination even when its type covers all source ranges. Overflow and
underflow roll back the advance. See [integer DIV](#integer-div-with-a-zero-divisor)
and [integer MOD](#integer-mod-with-a-zero-divisor) for zero-divisor behavior.

Structural checks apply even to false rungs. False/prescan skip live values and
indices; true instructions require each source and may establish an unknown
scalar destination. Selected array elements, UDT members, aliases and existing
AOI InOut/local bindings share these rules. Late faults restore prior writes,
unknown siblings, scheduler state and AOI bindings.

Enable **MixedArithmetic** in **Integer lab** for eight gated examples, including
LINT/DINT exact sums, quotient/remainder, signed/unsigned products, widening NEG/ABS
and an ULINT/USINT difference. The report exposes `scalar_math.widening_arithmetic`.

Larger/typed arithmetic constants, narrowing, mixed signed-to-unsigned destinations, REAL/LREAL
mixtures, complete instruction/ST/CPT/CMP promotion and other controller families
remain separate qualification work. Homogeneous wide immediates keep their
existing signed-DINT, representable-value rules. ST and FBD are unchanged.
Installed v35 Data Conversions (14451) supplies the integer rank/sign-extension
basis; model validation does not establish native runtime equivalence.

## Bounded arithmetic constants

Widening ladder ADD, SUB, MUL, DIV and MOD also accept integer constants mixed
with tag types. Source tags must still have their complete declared ranges
covered by the destination. Each constant must be within signed DINT range
(-2147483648 through 2147483647) and representable in the destination. Its known
value is checked; a positive saved value in a signed tag does not relax the tag
range rule. Both source positions work, retaining noncommutative operand order.

For example, DINT `Count` plus literal 1 into LINT `Total` is supported. USINT 255
plus 1 into UINT gives 256. DIV of DINT -7 by literal 3 into LINT produces -2;
MOD produces -1. Reversing the operands gives 0 and 3 respectively. Integer
calculations never pass through REAL. Existing NEG/ABS and homogeneous constant
forms retain their signed-DINT, destination-representability limits.

False/prescan skip live values and indices, but invalid constant/type/permission
combinations remain static blockers even on false rungs. Multiplication by zero
still requires the tag source; unknown data is not folded away. Full writes can
establish unknown destinations through arrays, UDT members, aliases and AOI
InOut/local bindings. Overflow, underflow, bad indices, unknowns and
later faults retain whole-advance rollback, including AOI bindings and siblings.

Enable **ArithmeticConstants** in **Integer lab** for eight examples, including
reversed operands, unsigned widening, the minimum DINT constant, and existing
ABS behavior. The report includes the constant contract under
`scalar_math.widening_arithmetic.constants`.

Larger decimal constants, typed RLL literals, radix patterns above signed-DINT
range, REAL/LREAL constants, negative constants into unsigned destinations and
tag narrowing or signed-to-unsigned promotion remain unqualified. Use typed tags
for larger values. Existing narrow/homogeneous rules remain separate. ST/CPT/CMP,
bitwise and FBD rules are unchanged; native status, fault and intermediate parity
are not established.

## SINT/INT/DINT bitwise widths

Ladder `AND`, `OR`, `XOR` and `NOT` use declared SINT/INT/DINT source widths.
Smaller source patterns are zero extended before the operation. The result keeps
the destination's low 8/16/32 bits, interpreted as its signed integer type. A
complete result write can establish an unknown destination without reading its
old value. Full SINT/INT/DINT source/result width combinations are modeled.

For example, a SINT value of -1 contributes the pattern 255. OR with a DINT
value of 256 produces 511 in a DINT destination. `NOT` performs complement after
promotion: SINT -1 into DINT becomes -256. A DINT value of 255 complemented into
SINT becomes 0; upper bits are discarded instead of causing a modeled range
fault. Native overflow/math flags remain unqualified.

Immediates are signed decimal DINT values or complete 32-bit binary/octal/hex
patterns. `-1` and `16#FFFF_FFFF` both supply 32 one bits. Larger patterns,
out-of-range decimal literals, REAL/BOOL operands, invalid shapes and constant
destinations remain blocked, even on false rungs. False/prescan skip live
values and indices. Required unknown values, reached invalid indices and later
faults roll back the whole advance and existing AOI bindings.

The narrow forms retain their existing immediate rules. Wide operands with
immediates use the separate homogeneous profile described below. Floating-point
bitwise operands and native status/fault/lifecycle/packed layout qualification
remain unfinished. ST expressions and FBD are unchanged.

Choose **Bit lab** and enable `BitwiseWidths`. Its default inputs produce
`AndWidths` 0, `OrWidths` 131071, `XorWidths` 65791, `NotWidened` -256 and
`NotNarrowed` -1. The report describes this profile under `scalar_math.bitwise`.

## Mixed integer tag widths

When all operands are tags, standalone ladder AND/OR/XOR/NOT may combine
SINT, INT, DINT, LINT, USINT, UINT, UDINT and ULINT sources and destinations.
Selected elements, members, aliases and existing AOI bindings use their declared
types. Source patterns are zero extended; NOT complements after promotion. The
result keeps the destination's low bits and uses its signed/unsigned
interpretation. All calculations stay integer-exact, including 64-bit values
beyond browser-safe numeric precision. LINT/ULINT watches use decimal text.

For example, SINT -1 contributes the bit pattern 255 when ORed with an ULINT value.
NOT of that SINT into ULINT produces 18446744073709551360. XOR of LINT -1 and
UDINT 65536 into LINT produces -65537. Narrowing an all-one LINT into USINT
produces 255. These logical bit conversions do not use arithmetic sign extension.

[Plain integer immediates](typed-bitwise-operands.md#plain-immediates-with-wide-tags)
also mix with all eight integer types. The same section covers MEQ's read-only
mask and comparison operands. Arithmetic and expression rules remain separate.

Structural validation, checked source addresses, false/prescan skipping and full
result writes apply at all widths. Invalid indices, required unknown values and
later faults restore exact values and bindings. REAL/LREAL use the separate
conversion rules below. Native status, fault, lifecycle and packed-layout
behavior and broader controller profiles remain unqualified.

Choose **Bit lab** and enable `MixedBitwise`. Defaults produce `MixedAnd` 0,
`MixedOr` 9007199254741247, `MixedXor` -65537, `MixedNot` 18446744073709551360
and `MixedLow` 255. The mask tag is `MixedDwordMask`. Existing demos remain.

## AND and OR with omitted source values

On v35 ControlLogix 5580, standalone integer ladder AND and OR can write a
complete result when one source value is omitted from the export and the other
source determines every stored bit. The omitted source can only affect bits
within both its declared width and the destination width. AND requires the
known source to have zeros in those positions. OR requires ones there.

For example, when `ByteInput` is an omitted SINT, `AND(ByteInput,256,Result)`
sets a DINT result to zero, and `OR(16#12FF,ByteInput,Result)` sets it to 4863.
`OR(16#12FE,ByteInput,Result)` still requires the byte's low bit and rolls back.
Both operand orders and supported typed immediates follow the same rules.
Successful writes update modeled same-rung math status from the stored value.

Enabled instructions check both source addresses and the destination first.
An invalid or unknown subscript still prevents execution. AND and OR still
require at least one source value. See Rockwell's v35 help topics 14670 and
14687 for the truth tables and integer zero extension.

## XOR of the same integer address

Standalone v35 ControlLogix 5580 ladder XOR stores zero when both integer
sources resolve to the same scalar address. The two references may use
different spellings, aliases or live indices. For example,
`XOR(FirstWord,Words[Index],Result)` can run with an omitted `Words[0]`
if `FirstWord` aliases that element and `Index` is zero. Changing the index
to another element makes the instruction require both values again.

The destination must be an integer, and its address is checked before any
write. The complete store sets modeled same-rung zero status. Floating
operands and expression forms retain their existing behavior. See Rockwell's
v35 help topic 14683 for the XOR truth table and
[MEQ](numeric-comparisons.md#meq-of-the-same-integer-address) for the
corresponding masked comparison.

## Finite REAL remainder

Ladder `MOD` accepts SINT/INT/DINT/REAL sources and SINT/INT/DINT/REAL results
within the v35 5580 profile. A REAL source or floating immediate selects REAL
calculation: convert both inputs to float32, compute a finite remainder using
host `fmod`, then round the result to float32. The remainder follows the
**dividend's sign**, even when the divisor is negative. For example,
`MOD(-7.5,2.0,Result)` produces -1.5; this differs from floor-based modulo.

Integer destinations use nearest-integer conversion, with halfway results
rounded to even. A remainder of -1.5 becomes -2; 2.5 becomes 2. Results outside
the destination's range stop and roll back the complete advance. Full writes
can establish unknown destination elements/members through aliases and AOI
bindings, retaining unwritten siblings. A late fault also restores earlier
remainder writes and existing AOI bindings.

When the divisor converts to zero at the selected precision, REAL and LREAL MOD
write zero and continue the rung, even when the dividend is NaN or infinity. This
includes negative zero and literals that underflow during conversion. The
current task can read `S:MINOR` after the write when the controller export
explicitly enables `ReportMinorOverflow`. The flag starts clear on the next
task invocation. Native fault-record parity remains unverified.

For nonzero finite divisors, the host remainder avoids forming a quotient.
This supports very small divisors without quotient overflow or cancellation.

### NaN and infinity in MOD

With an infinite divisor, the model returns a finite dividend unchanged,
including signed zero. An infinite dividend or a NaN operand yields NaN for
a nonzero divisor. Floating destinations retain NaN, signed integer
destinations receive zero, and unsigned destinations reject NaN and roll back
the advance. Native exceptional results, intermediate rounding and fault
records remain unqualified.
[Rockwell MOD reference](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compute-math-instructions/modulo--mod-.html)
[Host remainder rules](https://docs.python.org/3.13/library/math.html#math.fmod)

Two integer sources retain the existing exact quotient/remainder calculation,
including when the destination is REAL. Homogeneous wide-integer and widening integer-tag operations
retain their separate profiles. Mixed wide/unsigned and REAL operands, mixed LREAL forms,
arithmetic narrowing, additional signed-to-unsigned conversions, typed radix bitwise immediates,
native overflow/status/fault/lifecycle and packed layout parity remain unfinished.
Other controller profiles retain their separate validation paths.

Choose **Math lab** and enable `BasicMath`. `BasicA` and `BasicB` drive eleven
named results for the operations above. Start with 7 and 3 to see sum 10,
quotient 2, remainder 1 and complement -8. The original advanced-math and called
ST examples remain available. Enable `RealModulo` separately to calculate
`ModuloA` (-7.5) modulo `ModuloB` (2): `ModuloResult` is -1.5 and
`ModuloRounded` is -2. The report exposes the profile as `scalar_math`, including
its `real_remainder` contract.

Reference basis: installed Studio 5000 v35 instruction help for these eleven
instructions, including DIV 14621, MOD 14620, NOT 14669, AND 14670, XOR 14683,
OR 14687 and Data Conversions 14451. The
[public MOD reference](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/compute-math-instructions/modulo--mod-.html)
provides additional context; installed v35 help is the version-specific basis.
Software-model and HTTP checks do not establish native controller equivalence.

[Matching-tag LREAL ladder math](lreal-math.md) adds a separate finite binary64
profile for seven basic operations and six direct relations/LIM.
[Mixed-tag binary arithmetic](mixed-lreal-math.md) additionally promotes numeric
tags when at least one input and the result are LREAL. Other mixed forms,
immediates, ST/CPT/CMP and native precision/status/lifecycle parity remain open.

[Integer constants with LREAL](lreal-constants.md) additionally qualify signed
DINT-range literals for binary arithmetic, direct relations and LIM. Floating,
typed and larger literals remain excluded. Direct ordering still requires a
LREAL input; arithmetic can use the [LREAL result](lreal-destination-math.md).

[LREAL arithmetic results](lreal-destination-math.md) additionally select binary64
for basic arithmetic and XPY without a LREAL source, including bounded
constant-only calls. Direct ordering still requires a LREAL input for binary64.

[REAL-result math](real-destination-math.md) additionally selects float32
inputs and result for arithmetic, XPY and eleven unary forms, across all nine
integer/REAL source types and bounded integer/finite floating constants.
A REAL tag or floating immediate also selects float32 for [LINT and unsigned results](real-destination-math.md#wide-and-unsigned-integer-results).
An LREAL input takes priority and selects [binary64 calculation](lreal-math-literals.md#real-and-integer-results)
before conversion to the declared REAL or integer result.

## REAL operands in ladder bitwise instructions

Standalone AND, OR, XOR and NOT accept scalar REAL tags and ordinary REAL
immediates in the v35 5580 software profile. Each REAL source is sampled at
binary32 precision and rounded to a signed DINT, with ties to even. The
operation uses the rounded integer's bits. Narrow integer sources retain
their declared-width zero extension.

An integer destination retains its usual low bits. A REAL destination gets
a signed DINT result when no source has 64-bit width. Out-of-range
conversion faults and rolls back the advance. False rungs and prescan skip
live sources and indices. [Mixed floating and integer forms](#mixed-floating-and-integer-bitwise-operands)
also accept wide tags and typed integer immediates.

In **Bit lab**, enable RealBitwise and step. RealBitInput starts at 3.5 and
rounds to 4. AND, OR, XOR and NOT produce 4, 5.0, 2 and -5.0. Set RealBitInput
to -1.5 to see negative conversion, or enter 2147483648 to exercise rollback.
[Rockwell AND operand reference](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/move-logical-instructions/bitwise-and--and-.html)

## LREAL operands in ladder bitwise instructions

An LREAL tag, decimal floating L/l immediate or LREAL destination selects the
64-bit profile for standalone AND, OR, XOR and NOT. An LREAL source rounds
from binary64 to signed LINT with ties to even. REAL sources still round to
DINT. The operation zero-extends narrower patterns and keeps the low bits
for an integer destination. A REAL or LREAL destination receives the signed
LINT result converted to its declared floating precision.

A reached LREAL value outside LINT range faults and rolls back the scan.
The mixed forms below specify the integer and floating destination rules.

Enable LrealBitwise in **Bit lab**. With the default input 9007199254740992,
OR produces the exact LINT 9007199254740993. NOT's LREAL destination rounds
the integer result -9007199254740993 to -9007199254740992. Enter
9223372036854775808 to exercise overflow and rollback.
[Rockwell OR operand reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/move-logical-instructions/bitwise-inclusive-or--or-.html)

## Mixed floating and integer bitwise operands

Standalone ladder AND, OR, XOR and NOT can combine REAL or LREAL with all
eight signed and unsigned integer types. Integer sources keep their declared
width, including decimal L, U and UL immediates. A REAL source contributes
the 32-bit pattern of its rounded DINT. An LREAL source contributes the
64-bit pattern of its rounded LINT. Both use ties-to-even rounding. Narrower
patterns zero-extend. An integer destination keeps its low bits and interprets
them using its declared type.

A floating destination accepts signed and floating sources. The emulator uses
a signed LINT result when any source or the destination has 64-bit width.
Otherwise it uses signed DINT. It converts that result to REAL or LREAL at
the destination. Unsigned inputs to floating destinations, ST expressions
and native overflow/status behavior remain unqualified.

In **Bit lab**, enable MixedFloatBitwise and step. The default REAL input
-1.5 becomes DINT -2. Combining it with the ULINT high bit produces exact
ULINT 9223372041149743102. The typed ULINT XOR and UDINT AND show their
result widths. For rollback, set MixedFloatInput to 2.5 and
MixedFloatLrealInput to 9223372036854775808. The last instruction faults and
the earlier three results retain their previous values.

[Standalone LREAL radix sources](lreal-math-literals.md#radix-sources) qualify
binary/octal/hex DINT and typed L/U/UL words in nineteen math forms. An explicit
binary64 selector is required; REAL/integer-only and other consumers retain
their contracts. Declared ranges precede conversion; native parity is unverified.

## Checked integer input conversions

ADD/SUB/MUL/DIV/MOD/NEG/ABS in the v35 5580 ladder software profile accept
previously excluded integer source/result combinations when conversion is
lossless for each required input and the result. This profile covers narrower
destinations and non-covering signedness mixes involving a LINT/unsigned tag or
typed integer constant. Existing narrow and complete-range profiles stay separate.

Declared types select the profile; saved tag values never determine static
eligibility. Preflight checks scalar shapes, references, writable destinations
and constant ranges. False/prescan paths skip saved tag values and live indices.
At a true instruction, every input must fit its declared range and the destination
range before exact integer calculation. Known DINT or L/U/UL decimal/radix
constants are checked before execution. Each result must fit its destination.
DIV truncates toward zero and MOD retains the dividend's sign.

For example, LINT 7 plus UDINT 3 can write DINT 10; ULINT 9007199254740993 plus
DINT 2 can write exact LINT 9007199254740995. A positive signed tag may feed an
unsigned result while its current value fits. A negative signed input cannot
convert losslessly to unsigned, including for ABS. Nor does multiplication by
zero permit an out-of-range source. Use a wider destination for those cases.

Complete writes establish unknown selected destinations. All required inputs
are consumed. Unknowns, invalid indices, input/result ranges and later faults
roll back the advance, including previous writes and AOI state.
See [integer DIV](#integer-div-with-a-zero-divisor) and
[integer MOD](#integer-mod-with-a-zero-divisor) for zero-divisor behavior.
Existing aliases, UDT members and qualified AOI bindings retain their address
rules. Floating/time/BOOL/aggregate operands, modular bit-pattern conversions,
other instructions/languages and native overflow/status/fault equivalence are
outside this lossless conversion profile. This is bounded software behavior,
not a claim of general native integer narrowing or saturation/wrapping semantics.

In **Integer lab**, set CheckedMathIndex=1 and CheckedMathEnabled=true. Sum=10,
Difference=4, Product=14, Quotient=2, Remainder=1, Negated=-3, Absolute=7,
Literal=3 and Selected[1]=10 (all use the CheckedMath prefix). Wide is LINT,
Unsigned is UDINT, and results include smaller signed and unsigned types.
Index99 or LateDivisor0 demonstrates rollback. Wide=128 exceeds the SINT product
input range; Wide=-1 cannot feed the UINT ABS result. Repair Wide=7 to retry.
The report describes this at scalar_math.checked_integer_conversion.
