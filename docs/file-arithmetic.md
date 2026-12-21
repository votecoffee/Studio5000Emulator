# File arithmetic and logic

The explicit v35 ControlLogix 5580 ladder profile supports:

```text
FAL(Control,?,?,ALL,Dest[Control.POS],Source[Control.POS]*Gain+Bias);
FAL(Control,?,?,16#0000 0002,Dest[Control.POS],Source[Control.POS]);
FAL(Control,?,?,ALL,Sum,Sum+Source[Control.POS]);
```

Scans use live CONTROL.LEN/POS, which can receive
[literal initializers](control-operations.md#literal-len-and-pos-on-import).
ALL processes the remaining positions in one call. A positive
DINT immediate selects the number of iterations per scan in numeric mode,
including grouped binary, octal and hexadecimal values. LEN is bounded to
4096 and each iteration also consumes the global instruction budget.
Each iteration resolves its destination once for validation, recovery and the
write. Indirect addresses are evaluated again at the next position, so later
iterations can still observe earlier writes.
See [implementation](../source/logixlab/file_arithmetic.py).

[Mixed integer FAL](integer-files.md#mixed-integer-fal) also accepts compatible
source tag types under the existing common-range/subtree rules.
[Integer result conversion](integer-files.md#integer-result-conversion)
range-checks each finished expression against its integer destination.
SINT, INT and DINT tag expressions retain DINT intermediates when storing
results in LINT or unsigned destinations.
ALL, numeric and INC modes retain exact arithmetic, lazy reads and rollback.

[Integer arithmetic with omitted operands](integer-expressions.md#integer-arithmetic-with-omitted-operands)
can establish a result at the current cursor when its value is fixed. For example,
`FAL(Ctl,?,?,ALL,Values[Ctl.POS],Values[Ctl.POS]*0)` can initialize omitted
integer elements to zero. A later fault restores those elements and CONTROL
progress.

## Scan state

Prescan has no initialization. The bounded software profile starts at saved POS
when EN is clear and resumes after the last computed position when EN is set.
DN latches when the last position is computed. Held true with DN set retains
the destination. A false call after completion clears EN/DN/POS. ER inhibits
both execution and false-rung cleanup; RES can clear it. IN/FD/EU/EM/UL are not
used or changed by FAL.

After starting, numeric mode continues its per-scan iterations even when rung
input is false. Completion with false input clears EN immediately and retains
DN/POS until the next false call. An incomplete false ALL call clears EN without
computing. Rung output always follows incoming power, independently of DN.
Zero LEN and an initial POS equal to LEN complete without evaluating data.

The software profile retains the last computed POS on completion. Installed
v35 prose and flowcharts present the final cursor differently; native final-POS
parity remains unverified. A handler can
[clear a reached array subscript fault](controller-handlers.md#recover-file-arithmetic-and-search-array-faults)
in a whole-project scan after the emulator restores the CONTROL and every
destination from the current call. A reached negative LEN or POS can be
[cleared as Type 4 Code 21](controller-handlers.md#recover-a-negative-file-cursor).
Unrecovered faults, other cursor errors and arithmetic errors outside the
[REAL overflow profile](#real-overflow-and-retry) roll back the advance. Native
fault records, complete overflow classification and partial effects remain unqualified.

## REAL overflow and retry

App `26.1112.195720` latches ER and clears DN when a reached float32 expression
calculation overflows with a REAL destination. POS identifies the attempted
iteration. Earlier writes from that call remain, the failing destination is
unchanged and the rung continues with its incoming power. The profile applies
to ALL, numeric and INC modes, including supported AOI bodies and aliases.

Repair the input/expression and clear ER to retry the attempted position. ALL
and numeric calls retain their existing power rules; INC also needs an observed
false-to-true enable edge. Retrying does not recompute an earlier completed
prefix or skip the failing element. CONTROL RES clears the pending retry.

Pending retry is private simulator state keyed by the captured CONTROL address.
Run entry, prescan preview and routine replacement preserve it. A later fault
rolls it back with tag data and ordinary INC progress. A cleared array fault
restores pending retry along with the current call's CONTROL and writes.
It is not reconstructed from native hidden CONTROL bits or saved partial data.

Unknown values, zero divisors, array faults, budget limits, integer overflow
and binary64 calculation errors retain their existing fault policies.
Native arithmetic precision, nonfinite values, exact overflow positions,
partial result bits and math-status behavior remain unqualified. The source
basis is installed v35 FAL help 14504 and the
[Rockwell FAL reference](https://www.rockwellautomation.com/en-ua/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-arithmetic_logic-fal.html).

### Binary64 result narrowing

As of `26.1112.202711`, a finite LREAL calculation that overflows when stored into
a REAL destination also latches ER and leaves the attempted cell unchanged.
Completed prefix writes remain committed. Repair the source or expression and
clear ER to retry that position under the same ALL/numeric/INC power rules.
Aliases, selected output cells and supported RLL AOI bindings use the same policy.

For example, an LREAL array value of 1e100 multiplied by two is a valid binary64
result, but cannot be stored in REAL. The failing output keeps its prior value;
replacing the source with 3 and clearing ER permits that output to become 6.
This does not extend the policy to integer-result overflow, nonfinite binary64
calculations, domain errors or native arithmetic/status acceptance.

## Expressions and destinations

FAL reuses the bounded CPT grammar and SINT/INT/DINT/REAL scalar types. Integer
arithmetic uses DINT intermediate values; REAL expressions use float32 rounding.
Integer division now follows the [narrow expression profile](integer-expressions.md).
[Matching LINT/unsigned expressions](integer-files.md) now use a separate exact
integer profile. Narrow [power and BCD expression forms](integer-expressions.md)
have separate bounds. [Binary64 expressions](#binary64-expressions) extend the
numeric profile below. Native conversion and status behavior remain open.

Destination references resolve for each current POS, including numeric UDT
members and multidimensional arrays. Scalar destinations can accumulate or be
overwritten by successive iterations. Reads and writes occur in sequence:
overlapping source/destination arrays can propagate a value through later
positions. There is no operation-wide source snapshot.

Type validation uses structural subscripts and restores the memory mode even
when validation fails. Actual data reads are deferred until execution. An
unknown destination can be overwritten; an unknown required source fails.
Constants remain read-only. Array accesses remain within the selected member
or dimension.

### Indirect CONTROL and result addresses

FAL selects its CONTROL record at the start of each call. Destinations are
resolved on every reached iteration and checked against that same record,
even if advancing POS changes the index used to select the control. FAL can
write to a disjoint record under the same tag. Preflight rejects overlaps it
can establish without live indices. A reached overlap rolls back the advance,
including writes completed earlier in the call. Native controller behavior
for indirect CONTROL selection remains unverified.

[INC mode](file-incremental.md) now supports one iteration per enable edge for
idle or completed source controls, with separate transactional progress and RES
integration. [Clean enabled saved INC controls](file-incremental.md#resume-an-enabled-saved-control)
can resume after a new rung edge. Other saved partial states and ST/FBD FAL calls remain blocked.
[RLL AOI execution](aoi-file-operations.md) now supports exact InOut and
represented local operands with the same bounded expressions and modes.
No private native edge state or target-specific fault behavior is fabricated.

An omitted index in an authored ladder AOI Prescan routine
[skips the rest of that invocation](controller-handlers.md#recover-file-arithmetic-and-search-array-faults).
FAL restores any destinations it wrote during the interrupted call and
preserves previously completed calls.

## Matching REAL and LREAL copies

A FAL expression consisting of a single scalar tag reference copies its stored
value when the source and destination are both REAL or both LREAL.

```text
FAL(Ctl,?,?,ALL,Output[Ctl.POS],Input[Ctl.POS]);
```

The copy preserves signed zero, infinities and NaN payloads. An omitted source
element writes an unknown value to the destination. FAL still resolves both
addresses on each reached iteration, and a bad or unknown subscript faults.
ALL, numeric and INC retain sequential reads and writes and the existing
scan rollback rules. Arithmetic and mixed-type conversions still require
usable numeric inputs.

The installed v35 help describes FAL array copies. Preservation of exceptional
bit patterns and omitted values is documented here for the emulator.
Native exceptional-value behavior remains unverified.
[Rockwell FAL copy examples](https://www.rockwellautomation.com/en-ua/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-arithmetic_logic-fal.html)

## Direct integer copies

A single integer tag reference can carry an omitted value through FAL when
every value of the source type fits the destination. This includes matching
integer types and range-preserving conversions such as DINT to LINT and
USINT to INT. A known value copies exactly, including LINT and ULINT values
above 2^53.

```text
FAL(Ctl,?,?,ALL,WideOutput[Ctl.POS],DintInput[Ctl.POS]);
```

If a conversion can overflow for some source values, FAL needs a known
value for its range check. For example, DINT to USINT requires the actual
input because it could be negative or greater than 255. An invalid address,
required omitted value or out-of-range result rolls back the scan. ALL,
numeric and INC use the same copy rule and retain their normal progress.

## Binary64 expressions

App `26.1105.172023` adds LREAL to ladder FAL in ALL, positive numeric
and idle-source INC modes. An LREAL destination, LREAL source tag or floating
L/l literal selects the [binary64 evaluator](lreal-expressions.md) for every
numeric node. REAL tags and unsuffixed floating literals keep their float32
precision before promotion. Typed L/U/UL integer constants are range-checked
before conversion, and large integers can round during binary64 conversion.

Each completed iteration converts its result once to the destination type.
All eight integer types, REAL and LREAL are supported. Integer results round
to nearest with ties to even and must fit the destination. Finite binary64
arithmetic, mixed numeric operands and the existing functions use the same
limits as CPT. Numeric bitwise operators and FRD/TOD remain outside the LREAL
profile. Existing integer-only and REAL FAL calculations retain their rules.

Each iteration resolves its live operands at CONTROL.POS. Later iterations
can see earlier writes to overlapping arrays. False or held calls that do no
work skip the expression, while an active numeric call still continues on a
false rung. Finite [REAL result-store overflow](#binary64-result-narrowing) uses
the ER/retry policy above. Required unknowns, invalid references, other range
errors and later faults roll back that advance, including written cells, CONTROL progress and
existing AOI bindings. Prior successful scans stay committed.

In **Stats lab**, enable `Binary64Transform` to write the first three
`Binary64Mapped` cells to 2^-52, 1.5 and 2.5. Set `Binary64Divisors[1]` to 0
before enabling to fault on the second element and restore the first write.
Restore the divisor to 1 and retry. Enable `Binary64Batch` for one REAL result
per scan (1.5, 3.0, 4.0), including continuation after a false rung. Pulse
`Binary64Step` three times with false scans between edges for DINT results
1, 2 and 4. The three guard cells stay at 901, 902 and 903.

See [binary64 FSC](file-search.md#binary64-searches) for searches using the
same numeric precision. Native fault, cursor and Studio import behavior
remain unqualified for these file expressions.

## Stats Lab

Select Stats lab, set Transform and BatchTransform on, and step once.
MappedValues becomes [5,9,13,17,999]. BatchValues becomes [5,9,0,0,999]: numeric
mode has processed two positions. Set BatchTransform off and step again; the
active operation still finishes as [5,9,13,17,999]. Its next false scan clears
DN/POS. Transform stays done until it is set off and scanned.

Both examples use Values*Gain+Bias with Gain=2 and Bias=1. The fifth element is
outside LEN=4 and remains unchanged. Reset clears control state and retains
lengths and array data. See [StatsLab.L5X](../source/samples/StatsLab.L5X).

The baseline is installed v35 help 14504 and its true/false/ALL/numeric/INC
flowcharts. Rockwell's published [FAL reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-arithmetic_logic-fal.html)
provides context. Software tests do not establish native controller or Studio
acceptance.

[BCD file expressions](file-bcd.md) now qualify FRD/TOD in narrow FAL/FSC
operands for existing ALL/numeric/INC modes. Conversion and progress/rollback
rules are explicit; wider types, ST and native parity remain separate.

[Selected REAL expressions](real-expressions.md) add wide integer tags and typed
decimal/radix constants to CPT/CMP/FAL/FSC with float32 intermediates. Eleven
math functions also select REAL without a floating operand; ABS/SQR retain their
existing exact integer paths. LREAL priority, exact integer consumers and existing FAL overflow/retry remain separate.

[Temporal expression arithmetic](time-date-conditions.md#temporal-arithmetic-and-results)
adds bounded exact duration/date addition and subtraction across CPT/CMP/FAL/FSC.
CPT/FAL time/date results require the matching family, exact destination ticks
and declared range; temporal failures roll back the advance. ST/FBD/SFC,
unsupported operators and native parity remain separate.
