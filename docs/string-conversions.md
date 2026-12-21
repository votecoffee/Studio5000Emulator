# String case and REAL conversions

The explicit v35 ControlLogix 5580 profile adds these ladder and Structured Text
calls. Operands are scalar tags, including supported aliases, indexed array
elements, UDT members and existing AOI InOut/input/output bindings.

```text
LOWER(Source,Dest);
UPPER(Source,Dest);
STOR(Text,RealValue);
RTOS(RealValue,Text);
```

Strings use STRING or an explicit user type with scalar DINT LEN and a
one-dimensional SINT DATA array. Numeric operands must be REAL tags. Immediate
and general ST expression operands, wider numeric types and FBD calls remain
unfinished. See [implementation](../source/logixlab/string_conversions.py).

In an [authored ladder AOI Prescan routine](controller-handlers.md#recover-a-nested-ladder-aoi-array-fault),
DTOS, STOD, LOWER, UPPER, STOR and RTOS skip the rest of the AOI invocation
before writing a result if an omitted index prevents operand selection.
Earlier initialization survives.

## Case and storage

LOWER maps ASCII A-Z to a-z; UPPER maps a-z to A-Z. Other bytes, including NUL,
punctuation and values 128..255, remain unchanged. Empty input is valid. Source
text is captured before writing, including in-place and alias destinations.

Writes replace LEN and active result bytes, retaining unused destination DATA,
including unknown tail bytes. Output must fit the declared capacity. An unknown
destination LEN/active byte can be established by a write, while unknown active
source bytes or invalid LEN fail explicitly. Constant sources are allowed;
constant destinations remain blocked. [Operand selection](string-operations.md#operand-selection)
checks shapes and permissions without saved values or dynamic indices in the
v35 5580 profile; reached calls still require their actual inputs.

In scheduled Standard v35 5580 ladder, LOWER and UPPER validate source LEN and
report Type 4 Code 52 if the result exceeds destination capacity, even if
active source bytes are missing from the export. The rung continues with the
previous output. Once the result fits, conversion needs every active byte.
[LOWER reference](https://www.rockwellautomation.com/en-ro/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/ascii-conversion-instructions/lower-case-lower.html)
and [UPPER reference](https://www.rockwellautomation.com/en-ro/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/ascii-conversion-instructions/upper-case-upper.html).

Prescan, false ladder rungs and skipped ST branches retain outputs. Reached
calls execute each scan and ladder output follows input power. ST FOR checks
include these destination writes when protecting bound/step dependencies.

## Decimal and REAL policy

STOR finds the first contiguous decimal run, with an optional adjacent minus
sign and decimal point. Leading text/control bytes are skipped; later groups
separated by delimiters are ignored. For example, W=-12.5 kg / 99 produces
-12.5. Commas and letters are delimiters. For example, `2e+3` gives `2.0`
and `-1.25E-3` gives `-1.25`. This follows the first-group rule in
[Rockwell's STOR reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/ascii-conversion-instructions/string-to-real-stor.html).
The emulator rounds the exact decimal directly to binary32, with halfway
values rounding to the even significand. This preserves the correct result
for decimals just above or below a midpoint and near the largest finite REAL.
Very small values can round to signed zero. Native STOR rounding at these
boundaries remains unverified.

Empty/no-digit input and malformed decimal/sign runs still fail. Exact native
behavior for these cases remains unverified.
In scheduled ladder, STOR records Code 53 for a decimal outside the finite REAL
range and keeps the previous output. A reached oversized source LEN records
Code 51 with the same behavior.

RTOS uses a deterministic software formatting policy: finite binary32 values
are rounded to nine significant decimal digits, with exponents expanded to
fixed notation. Redundant fractional zeros are omitted and signed zero is
preserved as -0. This policy round-trips finite REAL values through STOR,
including subnormals. Small user strings may be too short for expanded output.

The installed v35 example 15.3001 becomes 15.3001003 in this profile. That one
example does not establish native formatting for all values: exact native
precision, trailing zeros, exponent spelling and target-specific cases remain
unverified. The coverage report explicitly marks native_formatting_parity false.
This format is not offered as a complete controller formatting contract.

A cleared Type 4 Code 20 in a ladder string conversion
[skips its result write](controller-handlers.md#recover-string-operation-and-conversion-array-faults).
Unhandled conversion errors roll back the whole modeled advance, including
earlier text/numeric/AOI writes, time and scheduler state. Native fault
continuation and partial writes remain unverified.

## STOD decimal input

Ladder and ST `STOD(Text,IntegerTag)` write the whole-number part of the
first signed decimal run to a SINT, INT or DINT tag. A leading decimal point
starts a number with a zero whole-number part. For example, `W=-.75/99` gives
`0`, and `W=-12.75/99` gives `-12`. This follows the non-fractional-part
rule in installed v35 help 14549 and the published [STOD reference](https://www.rockwellautomation.com/en-cz/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/ascii-conversion-instructions/string-to-dint-stod.html).
The software writes zero when the input has no numeric run.

In scheduled ladder, including AOIs, a reached oversized source LEN reports
Type 4 Code 51. Numeric overflow reports Code 53. The simulator applies the
documented STOD destination clear by storing zero on those faults. STOR keeps
its prior REAL result. Both continue the rung and record the fault in the
calling Program. The fault sets `S:MINOR` and preserves the arithmetic flags
from preceding instructions. Actual destination and flag behavior on a native
v35 fault remains unverified. Outside scheduled ladder, a reached Code 51 or
53 uses transactional rollback.

### Ladder math status

After a successful STOD or STOR write, contacts later on the same ladder rung
can test `S:N` for a negative stored result and `S:Z` for zero. This includes
REAL values that round to zero. A successful conversion clears `S:V` and
preserves `S:C` under the emulator's existing rung status rules. A skipped
conversion leaves the current flags available to other branches. ST calls
produce no ladder status. Native flag lifetime and fault-path effects remain
unverified. [Rockwell math status flags](https://www.rockwellautomation.com/en-in/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/math-status-flags.html)

### Partially exported strings in ladder

In a scheduled Standard v35 ControlLogix 5580 ladder Program, STOD and STOR
can use the known bytes before the first missing active DATA byte if they
already establish the first numeric group. This includes ladder AOI Logic and
EnableInFalse routines, including nested calls with InOut string bindings.
A known delimiter can end the group.
For STOD, a decimal point following the integer digits also establishes the
whole-number part, as in `WT=-12.` followed by unknown bytes.

If a missing byte could start or extend the first number, the scan rolls back.
In a known prefix such as `2e`, the `e` already ends the first group. STOR
can return `2.0` even when later bytes are unknown. Structured Text requires
the full active string.

## DTOS with REAL input

In the v35 ControlLogix 5580 software profile, `DTOS(RealTag,Text)` uses the
stored binary32 value and rounds to a signed DINT before formatting decimal
text. Halfway values round to the nearest even integer. For example, 2.5 gives
`2`, 3.5 gives `4`, and -3.5 gives `-4`. Ladder and ST share the conversion.
REAL immediates and wider types are outside the supported form. The existing
SINT/INT/DINT sources and bounded DINT immediates continue to work.

A reached call with an unknown or nonfinite input, DINT overflow, or insufficient
output capacity rolls back the modeled advance. False ladder rungs and skipped
ST branches retain the last output. The model uses the documented [DTOS
conversion](https://www.rockwellautomation.com/en-se/docs/studio-5000-logix-designer/38-02/contents-ditamap/instruction-set/ascii-conversion-instructions/dint-to-string-dtos.html)
and [REAL-to-integer rounding rule](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/elementary-data-types.html).
Native overflow and math-status behavior remain unverified.

## String Lab

Select String lab and step once. Convert gates the new ladder calls and the ST
conversion block; set it false to retain the previous results.

| Input | Ladder / ST result |
| --- | --- |
| CaseText = aBc 09 | Lowered / StLowered = abc 09 |
| CaseText = aBc 09 | Uppered / StUppered = ABC 09 |
| NumericText = W=-12.5 kg | ParsedReal / StParsedReal = -12.5, ParsedInteger / StParsedInteger = -12 |
| RealSource = 15.3001 | FormattedReal / StFormattedReal = 15.3001003 |
| RealSource = 15.3001 | RoundedText / StRoundedText = 15 |

Existing FIND/INSERT/DELETE examples remain. See [StringLab.L5X](../source/samples/StringLab.L5X)
and [string editing](string-operations.md).

The baseline uses installed v35 help 14548, 14561, 14562 and 14563. Rockwell's
published [RTOS reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/ascii-conversion-instructions/real-to-string-rtos.html)
provides context. Software tests do not establish native controller or Studio
acceptance.
