# Sequencer source types

App `26.1104.112443` qualifies SINT, INT and DINT sources for SQL and SQI in
the v35 ControlLogix 5580 software profile. Tables remain DINT arrays and SQO
destinations remain writable DINT scalars. Masks keep their existing
SINT/INT/DINT declared-width, zero-filled patterns.

```text
SQL(Table[0],SignedByte,Control,?,?);
SQI(Table[0],16#FF,SignedByte,Control,?,?);
SQL(Table[0],16#FFFF_FFFF,Control,?,?);
SQI(Table[0],16#FFFF_FFFF,16#FFFF_FFFF,Control,?,?);
```

Sequencers now use their own operand rules instead of FIFO numeric-conversion
validation. This blocks REAL and other excluded payload types during preflight,
including on false rungs. It also blocks non-DINT SQO destinations. Those forms
could previously pass validation even though they were outside the documented
sequencer profile. FIFO conversion behavior is unchanged.

SQL retains signed narrow numeric values when loading a DINT row: SINT -1
loads DINT -1, and INT -32768 loads DINT -32768. SQI retains the model's existing
signed-source masked comparison. This extension does not introduce a new SQI
source-extension policy or establish native conversion parity. Short masks
still select only their declared bits; a SINT mask -1 selects eight bits.

Sources also accept signed DINT decimal literals and complete nonnegative
32-bit binary, octal and hexadecimal patterns. SQL stores 16#FFFF_FFFF as DINT
-1 and 16#8000_0000 as DINT minimum. SQI compares the same complete patterns
through its mask. Larger decimal/radix or typed literals, floating/BOOL/wide/
unsigned payloads, whole aggregates and non-DINT tables/results remain excluded.

Structural preflight validates types, shapes, references, permissions and
immediate bounds without reading saved values or dynamic indices. False and
invalid-CONTROL paths skip live payload references. SQI zero masks skip row and
compared-source values and references after the reached row is checked. SQL
can write a known or omitted source to the selected row. A full SQO mask
copies a known or omitted row to its DINT destination. Partial SQO masks
require the source row and the previous destination value.

The reached row may be startup row zero or a cyclic row from 1 through LEN.
Held SQL reloads, held SQO writes and SQI comparisons use that row. Aliases,
UDT members, indirect operands and supported AOI copied inputs, InOut bindings
and local tables follow the same selection rules. Required unknowns,
bad indices and later failures restore data, flags, task progress/timing and
warm AOI state/bindings. Sources and neighboring guards remain unchanged.

## Partially exported SQI inputs

In an [authored ladder AOI Prescan routine](controller-handlers.md#recover-sequencer-array-faults),
an omitted index reached by SQI, SQO or SQL restores the sequencer's CONTROL
fields and skips the rest of the AOI invocation. Operand selection still uses
the position reached by the instruction, and a zero mask can skip live output
selection. Required data at a resolved address retains the existing fault rules.

For a nonzero mask, SQI reports a match if both compared operands select the
same DINT cell, even if the export omitted its value. With a known table row
and an omitted SINT or INT input, SQI can report a mismatch when the mask
selects disagreeing bits among the input's sign bit and its extension bits.
The emulator's signed conversion gives all those bits the same value. For
example, with a SINT input and mask `16#80000080`, a row of `16#00000080` can
never match. A row of zero could match a nonnegative input and still needs
the actual input value. Indeterminate comparisons fault and roll back.

## SQI and SQO with an omitted mask

Each bit within the mask's declared width could be selected. When the
reached row and the compared source agree in every one of those bits,
SQI reports a match. This works when the source resolves to the same
omitted DINT cell as the row. Narrow SQI sources still sign-extend before
comparison.

When the reached row and destination agree in every selectable bit, SQO
leaves the destination unchanged and updates CONTROL on its normal scan
schedule. For example, an omitted SINT mask can select only the low eight
bits of a DINT output. Differences above bit 7 cannot affect the write.

A missing mask remains required when a selectable bit could differ or its
selection could reach an invalid live operand. Such a fault rolls back any
position or flag changes from that scan.

## Sequence lab

Open **Sequence lab** and Step once while NarrowEnabled is false. Set
NarrowIndex=1, enable NarrowEnabled and Step again. Both control positions
become 1. The byte and word tables load -1 and -32768, their match coils are
true, and outputs become 16#123400FF and 16#56788000. The pattern table stores
-1 and NarrowPatternMatch is true. The SQI example uses a grouped hexadecimal
mask and a grouped octal source. Startup rows and out-of-window guards remain.

While held true, write NarrowByteSources[1]=-2 and NarrowWordSources[1]=-1.
The current rows and outputs update without advancing: 16#123400FE and
16#5678FFFF. Disable/Step/enable/Step to advance to row 2 and observe DN. A
subsequent edge wraps to row 1. The one-row pattern sequence wraps to itself.

NarrowIndex starts at 99 while disabled. Enabling before selecting a valid input
faults and rolls back. NarrowLateDivisor=0 demonstrates a failure after earlier
teaching/comparison/output writes; restore it to 1. Disable before returning
the source index to 99. Held outputs remain while match coils clear.

This adds no ST/FBD/SFC form, native CONTROL layout, fault records, status bits
or controller/Studio acceptance claim. Native source conversion, scan ordering,
invalid-state, partial-effect and lifecycle parity remain unverified.

Source basis: installed v35 SQI (14703), SQO (14704), SQL (14706) and Data
Conversions (14451). The published
[Rockwell SQI reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/sequencer-instructions/sequencer-input--sqi-.html)
also lists narrow sources and mask zero extension. Software tests do not prove
native controller equivalence.

See [implementation](../source/logixlab/sequencer_operations.py),
[focused cases](../source/tests/test_sequencer_sources.py),
[existing sequencer behavior](sequencer-operations.md) and
[SequenceLab.L5X](../source/samples/SequenceLab.L5X).
