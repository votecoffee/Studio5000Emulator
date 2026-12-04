# LREAL expressions

The bounded v35 ControlLogix 5580 model supports finite binary64 calculations
in CPT and [ladder FAL](file-arithmetic.md#binary64-expressions), and comparisons
in CMP and [ladder FSC](file-search.md#binary64-searches).
An LREAL source, floating L/l literal or LREAL CPT/FAL destination selects
binary64 for every numeric node, including constant-only subexpressions.
CPT and FAL can store representable results in all ten numeric destination types;
[final result conversion](lreal-results.md) follows binary64 evaluation. Numeric sources may use
any of the eight signed/unsigned integer types, REAL or LREAL.

```text
CPT(Result,Source+Other/2);
CPT(Result,(1/2)+(1/2));
CPT(Result,SQR(Source)+SQR(Source));
CMP((Source>Other)&&(Enabled OR (Source=Other)))OTE(Matches);
```

## Arithmetic and comparisons

Supported operators are +, -, *, /, MOD and **, with the existing ladder
precedence and left-to-right equal-order grouping. ABS, SQR, TRN, LN, LOG,
SIN, COS, TAN, ASN, ACS, ATN, DEG and RAD use finite binary64 inputs/results.
SQR takes the argument's absolute value. MOD retains the dividend's sign.
The existing software exponent bound is 1024 in magnitude; fractional and
negative exponents are allowed when their results remain real and finite.

Signed DINT-range integer constants convert directly to binary64. The full
negative DINT literal is supported. [Floating constants](lreal-literals.md)
without a suffix use finite REAL precision before promotion; a floating L/l
suffix retains binary64. Explicit LREAL literals can select this profile.
Decimal [L/U/UL integer constants](lreal-integer-literals.md) check their declared
range before binary64 conversion. [Radix words](lreal-integer-literals.md#radix-constants)
use the same conversion after declared-width decoding. Other separators, numeric
bitwise operators, FRD/TOD and newer mnemonic aliases remain separate forms.

Stored REAL tags retain their float32 precision before conversion to binary64.
Integer tags convert directly to binary64, so values beyond its exact integer
range can round. LREAL tags retain binary64 precision, including finite
subnormals and signed zero. Every intermediate must remain finite; an overflow
before a later reducing operation faults the modeled advance.

| Example | Software result |
| --- | --- |
| LREAL destination, (1/2)+(1/2) | 1.0 |
| LREAL source 1.0000000000000002 minus 1 | 2^-52 |
| DINT source 16777217 plus 1 | 16777218.0 |
| Stored REAL source authored as 16777217 plus 1 | 16777217.0 |
| LINT source 9007199254740993 | 9007199254740992.0 |
| ULINT maximum | 18446744073709551616.0 |
| SQR(3)+SQR(3), LREAL destination | approximately 3.4641016151377544 |

CMP and FSC support six numeric relations, BOOL references, BOOL equality/inequality,
logical negation and Boolean composition. Both operands are evaluated eagerly;
an unknown, domain error or zero divisor cannot hide behind an already true or
false Boolean operand. BOOL tags cannot serve as numeric arguments.

In ladder CMP, a REAL or LREAL tag can supply NaN or infinity directly to a
relation. For example, `CMP(Result<>Result)` is true when Result is NaN.
Math inside the condition and FSC require finite operands.
See [NaN and infinity](numeric-comparisons.md#nan-and-infinity).

### Floating CMP with omitted operands

A known NaN determines a direct relation even when the other tag's saved
value is omitted. In ordinary REAL, extended REAL and LREAL conditions,
CMP can also use the declared range of an omitted integer tag.
For example, `CMP(Count>=0.0)` is true for an omitted UINT Count, and
`CMP(Count=0.5L)` is false. If rounding leaves more than one possible
outcome, CMP still needs the value.

When both direct operands resolve to the same omitted integer cell,
promotion produces equal values at either precision. Both CMP and FSC can
decide all six relations in this case. A direct `<` or `>` in CMP also yields
false for a shared omitted REAL or LREAL cell, even if the value could be NaN.
Equality, inequality and inclusive ordering of an omitted floating value
still require its value because those results can change with NaN.

CMP validates live indices and evaluates sibling relations and arithmetic
operands eagerly. An omitted arithmetic input, an invalid index or a zero
divisor still faults the advance. [Floating FSC](file-search.md#floating-searches-with-omitted-integers)
uses the same integer range and shared integer checks. FSC requires finite
floating operands even for strict ordering of a shared cell.

## AOIs, selection and recovery

Scalar LREAL AOI Input/Output parameters are supported in this controller
profile. Matching LREAL inputs retain their precision and finite range. Existing
narrow integer/REAL inputs and REAL immediates retain their conversion rules;
a floating immediate first rounds to REAL. Output destinations must match the
declared type exactly. Parameter arrays remain InOut with exact declared
types/dimensions. Existing required input/output transfers still occur during
their established prescan and EnableInFalse phases; no new call sampling policy
is introduced.

Structural preflight checks types, permissions, grammar and supported shapes
without reading saved numeric values or dynamic indices. False/prescan CPT/CMP
calls skip live operands. Complete writes can establish unknown LREAL outputs.
Aliases, UDT members, selected array cells, copied AOI inputs and InOut/local
storage use the same evaluator. Required unknowns, invalid indices, arithmetic
and later instruction faults restore the complete modeled advance, including
earlier writes, warm bindings, trace and scheduler/timing state.

Direct ladder CPT/CMP and FAL/FSC use this evaluator. FAL and FSC follow their
respective iteration, false-continuation and INC edge rules. Generic condition
caches and other languages use their own profiles.
Other typed literal forms and complete native math flags,
fault records, partial effects, packed layouts and lifecycle equivalence remain
unfinished. Host binary64 calculations are software behavior; these checks do
not establish native numerical or Studio acceptance.

## Wide expression lab

Open Wide expression lab, step once, then set F64Enabled true. The Binary64
routine exposes the table's precision, integer/REAL source rounding and function
examples. F64Results[0] establishes 2^-52; its last cell remains a 901 guard.
F64Matches confirms the precision and mixed-source comparison.

F64DomainFault enables LN of a negative tag; F64OverflowFault enables a nonfinite
product. Clear each flag to recover. Set F64Index=1 and F64LateDivisor=0 to fail
after calculating an unknown selected destination; the cell remains unknown.
Restore the divisor to 1 and retry to establish F64Results[1]=2.0. Disable
F64Enabled before leaving an invalid index or source dormant.

See [sample](../source/samples/WideExpressionLab.L5X),
[evaluator](../source/logixlab/lreal_expressions.py) and
[tests](../source/tests/test_lreal_expressions.py). Installed v35 CPT (14597)
and CMP (14592) help provides the operator/promotion baseline. Rockwell's
[published CPT reference](https://www.rockwellautomation.com/en-hu/docs/factorytalk-design-studio/current/contents-ditamap/instructions/instruction-set/compute-math-instructions/compute--cpt-.html)
provides additional context; installed v35 spellings and the explicit limits
above govern this software profile.

[Typed integer constants in LREAL CPT/CMP](lreal-integer-literals.md) now accept
decimal L/U/UL forms, checking declared integer range before conversion to
binary64. An LREAL tag/literal or destination must select this profile; integer
constants alone retain exact integer rules. Other consumers, typed radix forms
and native numerical/status/fault/lifecycle parity remain separate.


[Mixed string conditions](real-expressions.md#string-conditions-alongside-numeric-math)
now combine binary64 numeric relations with built-in or user string relations in
CMP/FSC. Strings retain active-byte lexical comparisons and eager fault behavior;
numeric selection and binary64 intermediate precision are unchanged.

## Structured Text

The v35 ControlLogix 5580 emulator uses finite binary64 for an ST expression
selected by an LREAL tag, LREAL destination or floating `L` or `l` literal.
It supports LREAL scalar assignments, arithmetic, existing ST math functions,
and comparisons combined with BOOL conditions. For example, the difference
between `1.0000000000000002L` and `1.0L` is exactly 2^-52. Untyped real literals
round to REAL before binary64 evaluation. Unsuffixed DINT-range integers
also work as constants in these expressions.

Once selected, the profile accepts REAL and all eight integer tag types
alongside LREAL. REAL tags contribute their stored binary32 values. Decimal
and radix L/U/UL integer constants are checked against their declared type
before binary64 conversion. Integers beyond 53 significant bits can round.
An integer suffix alone still selects the existing integer rules.

An ST assignment can store the result in any of the ten scalar numeric types.
Evaluation finishes in finite binary64 before the
[final destination conversion](lreal-results.md#final-conversion). Integer
destinations round to nearest even and check the declared range. REAL
destinations round once to finite binary32. Faults during evaluation or final
conversion roll back the scan when reached. Native v35 behavior remains
unverified.
[Rockwell floating-point values reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/floating-point-values.html)

Enable `RunStDouble` in **Integer Lab**. `StDoubleDelta` shows 2^-52 and
`StDoubleAboveOne` becomes true. `StDoubleMixedResult` shows 2 from DINT
16777217 minus REAL 16777216 plus the LINT literal `16#1L`. The corresponding
Boolean comparison, `StDoubleMixedAbove`, also becomes true.
Set `StDoubleDivisor` to zero to exercise scan rollback, then restore one
to retry.

Enable `RunStDoubleNarrow` to see `StDoubleNarrowInt` store 2 after
evaluating 3.5 minus 1.0. `StDoubleNarrowReal` stores 1.0 after rounding
`DoubleInput`. Set `DoubleInput` to a large finite number such as 1e100
to make the REAL conversion fault and roll back the earlier integer write.
Restore the saved input to retry.
