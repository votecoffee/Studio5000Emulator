# File search and compare

The explicit v35 ControlLogix 5580 ladder profile supports:

```text
FSC(Control,?,?,ALL,Array[Control.POS]>=Limit);
FSC(Control,?,?,2#0000 0010,Array[Control.POS]>=Limit);
```

Scans use live CONTROL.LEN/POS, which can receive
[literal initializers](control-operations.md#literal-len-and-pos-on-import).
ALL searches the remaining region in one execution. A positive DINT
immediate selects comparisons per scan for numeric mode, including grouped
binary, octal and hexadecimal values. Each comparison also
consumes the global instruction budget. LEN is bounded to 4096.
The narrow scalar evaluator used by FSC and CMP reads each numeric or BOOL
operand once per comparison. Both sides of Boolean expressions are evaluated.
As FSC advances, each position reads its own live operands.
See [implementation](../source/logixlab/file_search.py).

## Search state

Prescan does not initialize state. A fresh enabled search starts at saved POS;
with EN already set, the next pass resumes after the last compared element.
A true comparison sets FD/IN and leaves POS at the matching element. IN pauses
further work; clear it to resume while enabled. The last element also sets DN.
ER inhibits execution and is not modified by this profile.

This software profile retains the last compared POS after exhaustion, rather
than inventing a universal end-cursor contract. Vendor prose and flowcharts
differ in their cursor presentation; native final-position parity remains
unverified. A supplied POS already equal to LEN completes without comparing.

Numeric mode starts on an enabled scan, then keeps processing its per-scan
budget even if the rung goes false. Completion retains EN when the input is
true and clears EN when it is false. On the next false call with IN clear,
DN/EN/POS reset; FD is retained. In ALL mode, a false incomplete call clears EN
without restarting work. IN or ER inhibits these false-rung changes.

FSC's rung output follows incoming power, independently of a match. Examine
FD/IN/POS in logic to act on a result. Zero LEN completes without reading data.
A handler can
[clear a reached array subscript fault](controller-handlers.md#recover-file-arithmetic-and-search-array-faults)
in a whole-project scan after the emulator restores the search CONTROL.
A reached negative LEN or POS can be
[cleared as Type 4 Code 21](controller-handlers.md#recover-a-negative-file-cursor).
Unrecovered faults and other errors roll back the advance, including other
writes and scheduler state. Native major/minor fault records and partial
effects remain unqualified.

An omitted index in an authored ladder AOI Prescan routine
[skips the rest of that invocation](controller-handlers.md#recover-file-arithmetic-and-search-array-faults).
FSC restores its CONTROL record to the start of the interrupted call.

## Expressions and limits

FSC reuses the bounded CMP grammar: SINT/INT/DINT/REAL arithmetic/comparisons,
BOOL logic and supported STRING/user-string comparisons. CONTROL.POS can index
arrays, including paired arrays in the same expression. Type-checking uses a
structural cursor, so unknown saved data is consumed only when actually compared.
No short-circuit assumption hides a required unknown value or invalid access.

Integer division now follows the [narrow expression profile](integer-expressions.md).
Existing CMP expression limits still apply. [LINT/unsigned searches](integer-files.md)
share the exact wide/mixed CMP profile. [Binary64 searches](#binary64-searches)
add an LREAL-selected profile. Narrow BCD forms are linked below.
[INC mode](file-incremental.md) now supports one comparison per enable edge for
idle-source controls, with explicit inhibit/rearming and transactional progress.
[Clean enabled saves and saved matches](file-incremental.md#resume-a-saved-fsc-match) can resume after a new rung edge.
[Indirect CONTROL indices](file-incremental.md#indirect-control-selection)
can be initialized after load. Native internal state stays unqualified.
[RLL AOI execution](aoi-file-operations.md) now supports exact InOut/local
operands, frame-scoped expressions and canonical per-CONTROL progress.
ST/FBD instruction calls remain unsupported. CONTROL aliases
and constant source arrays are supported; CONTROL must be writable.

### Partially exported strings

In a scheduled Standard v35 5580 ladder Program, each reached FSC string-tag
relation can use the lengths or first differing byte to decide the result.
This includes ladder AOI Logic and EnableInFalse routines.
An equality search can skip a row with a different length or a known mismatch
after an omitted byte. Ordering can skip a row when both unsigned byte
extremes rule out a match. If missing bytes could change the outcome
at the current position, the advance rolls back so the search cannot skip a
possible earlier match. ALL, numeric and INC use the same comparison rules,
including eager Boolean operands. Native partial-export behavior remains
unverified.

### Floating searches with omitted integers

FSC can use the declared range of an omitted integer in a direct REAL or
LREAL relation at the current POS. For example,
`FSC(Ctl,?,?,ALL,Values[Ctl.POS]>127.0L)` can pass an omitted SINT row
because its value cannot exceed 127. An ambiguous row still faults and
rolls back the advance, so the search cannot miss a possible earlier match.

ALL, numeric and INC apply the same rule. Required arithmetic operands and
indices are still checked.

When both direct operands resolve to the same omitted integer cell, its
promoted values compare equal in REAL and LREAL searches. For example,
`FSC(Ctl,?,?,ALL,(Counts[Ctl.POS]=Counts[Slot])&&(Ctl.POS>=1.0L))` can
match when both indices point to the same cell.

### NaN and infinity in direct comparisons

FSC applies the [ladder comparison rules](numeric-comparisons.md#nan-and-infinity)
to REAL and LREAL tags used directly in a relation. A NaN matches `<>`; equality
and ordered comparisons with NaN are false. Positive and negative infinity
participate in normal ordering.

For example, `FSC(Ctl,?,?,ALL,Values[Ctl.POS]>Limit)` skips a NaN row and can
match a later positive infinity. A known NaN can determine the result even
when the value of the other, validly addressed operand was omitted. A shared
omitted REAL or LREAL cell compares false with itself under strict `<` or `>`.

Arithmetic still requires finite inputs. FSC evaluates both sides of Boolean
conditions. An invalid operand or an omitted value that could hide an earlier
match faults and rolls back the advance so the same row can be retried.
These are emulator comparison rules. Native exceptional-value behavior
remains unverified.
[Rockwell FSC reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-search-and-compare-fsc.html)

### Integer searches with omitted operands

An [integer relation](numeric-comparisons.md#integer-cmp-and-fsc-with-omitted-operands)
can use the declared range of an omitted tag or compare two references to the
same omitted cell. A definite hit sets FD/IN at that row, and a definite miss
lets the search continue. When the missing value could change the match, FSC
rolls back the scan and keeps the cursor available for retry.

[Integer arithmetic with omitted operands](integer-expressions.md#integer-arithmetic-with-omitted-operands)
also works inside the search condition. For example,
`FSC(Ctl,?,?,ALL,(Values[Ctl.POS]*0+Ctl.POS)=2)` can reach position 2
when the earlier integer values were omitted. Each position validates its
addresses and evaluates required arithmetic and Boolean operands before
the search can advance or record a match.

### BOOL searches with omitted values

FSC applies [shared BOOL equality](numeric-comparisons.md#bool-equality-with-omitted-values)
at each search position. For example, a direct comparison of two references
to the same omitted bit in the current row can contribute to the match
condition. A comparison that needs an omitted value faults and rolls the
search back.

## Binary64 searches

App `26.1105.174720` adds LREAL comparisons to ladder FSC in ALL, positive
numeric and idle-source INC modes. An LREAL tag or floating L/l literal selects
the [binary64 evaluator](lreal-expressions.md) for all numeric subexpressions.
For example, a saved LREAL value of 1.0000000000000002 is greater than 1.0L.
REAL tags and unsuffixed floating literals retain float32 precision before
promotion. Decimal L/U/UL constants are checked at their declared widths before
conversion. Large integer inputs can round during binary64 conversion.

The expression must produce a BOOL result. The six numeric relations and
Boolean composition work with the same eager operand evaluation as CMP. An
unknown or arithmetic fault on one side still faults when the other side
already determines the Boolean result. Numeric bitwise and FRD/TOD forms
remain outside the binary64 profile. Existing narrow, wide integer, REAL and
string searches use their respective expression rules.

In **Stats lab**, enable `Binary64Find` and step. The search matches at
`Binary64FindControl.POS = 1` and sets FD/IN. Clear IN and step to resume at
position 2 and set DN. Set `Binary64Divisors[1]` to 0 before starting a fresh
search to see the advance roll back. Restore the divisor to 1 and retry.

Enable `Binary64FindBatch` for one comparison per scan. The search continues
after the rung goes false and finds 3.5 at position 2. Enable
`Binary64FindStep` to find the binary64 difference above 1.0 at position 0.
Clear IN, scan with the enable false, then enable it again to find position 1.
Native cursor, fault and Studio import behavior remain unverified.

## Stats Lab

Set Search on and step. SearchControl finds Values[2]=6 above SearchLimit=5,
setting FD/IN. Step again to observe the pause. Clear SearchControl.IN and step
to find Values[3]=8, setting DN as well. Clear IN and set Search off, then step
to reset the cursor; Reset also clears control state while retaining LEN/data.

Set BatchSearch on and step to compare positions 0 and 1 against BatchLimit=9.
Set BatchSearch off and step: the active numeric search still checks positions
2 and 3, completing without a match. The next false scan clears DN/POS.
Values[4]=999 is outside the configured search and remains untouched.
See [StatsLab.L5X](../source/samples/StatsLab.L5X).

The baseline uses installed v35 help 14515 and its true/false/common flowcharts,
plus 14509/14519/14521 mode diagrams. Rockwell's published
[FSC reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/array-file-misc-instructions/file-search-and-compare-fsc.html)
provides context. Bounded software checks do not establish native controller or
Studio acceptance.

[BCD file expressions](file-bcd.md) now qualify FRD/TOD in narrow FAL/FSC
operands for existing ALL/numeric/INC modes. Conversion and progress/rollback
rules are explicit; wider types, ST and native parity remain separate.

[Selected REAL expressions](real-expressions.md) add wide integer tags and typed
decimal/radix constants to CPT/CMP/FAL/FSC with float32 intermediates. Eleven
math functions also select REAL without a floating operand; ABS/SQR retain their
existing exact integer paths. LREAL priority, exact integer consumers and existing FAL overflow/retry remain separate.


FSC also supports [mixed floating and string conditions](real-expressions.md#string-conditions-alongside-numeric-math),
including selected STRING/user-string elements alongside REAL or LREAL numeric
relations. The existing ALL/numeric/INC, first-match inhibit/resume and atomic
rollback rules continue to apply; unused string bytes are not required.

[Exact integer/string conditions](ladder-wide-expressions.md#string-conditions-with-exact-integer-math)
now combine integer arithmetic and STRING/user-string lexical relations in
CMP/FSC, preserving source-selected widths, values above 2^53, eager required
operands, existing ALL/numeric/INC state and whole-advance rollback. ST/string
math/literals and native numerical/status/fault/layout parity remain separate.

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
