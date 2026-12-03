# DINT ladder sequencers

LogixLab models these v35 ControlLogix 5580 forms using logical CONTROL state:

```text
SQO(Array,Mask,Dest,Control,?,?);
SQI(Array,Mask,Source,Control,?,?);
SQL(Array,Source,Control,?,?);
```

Tables and SQO destinations use DINT. [SQI/SQL sources](sequencer-sources.md)
accept SINT/INT/DINT scalar tags, signed DINT integer literals and complete
32-bit radix patterns. Masks accept SINT/INT/DINT tags or 32-bit radix
immediates. Source and mask literals can use grouped digits, such as
`16#FFFF FFFF` or `8#37 777 777 777`. SINT and INT masks are zero-filled.
Scans use live CONTROL.LEN/POS. Imported routines can supply
[literal initializers](control-operations.md#literal-len-and-pos-on-import).
See [implementation](../source/logixlab/sequencer_operations.py) and
[logical CONTROL](control-operations.md).

## Rows and scan behavior

Row zero is the startup row. Cyclic rows run from 1 through LEN, including the
last row, then wrap to one on the next enable edge. The software limit is
4096 configured rows, including row zero. All three instructions check
the reached row against the selected array or structure member before
reading a mask or source or accessing a destination.

For one-dimensional tables, the emulator calculates the reached row directly
from the resolved start and CONTROL.POS. This avoids building addresses for
earlier rows on each scan. SQI and SQO read the row without copying the table
for rollback. SQL records the table when it writes. Existing multidimensional
starts still follow the table's flattened row order.

Prescan sets SQO/SQL EN; a false rung clears EN. With EN clear, a true rung
advances POS and sets EN. SQO writes the masked current row to Dest on every
true scan, retaining unmasked destination bits. SQL reloads the current row
from Source on every true scan. Held true therefore updates data without
advancing POS. DN indicates the last cyclic row.

SQI compares the masked current row with Source, passing rung power only on
equality. It does not advance POS or change EN/DN, so it can share the SQO
position to check feedback. A zero mask passes comparison or leaves SQO output
unchanged without requiring known source/destination data.

## Operand selection

[Sequencer operand selection](sequencer-operands.md) adds structural preflight
for masks and scalar payloads. False/invalid-state paths skip their live
indices. Zero masks skip compared-source and output references after the
reached row address is checked. Held SQO/SQL still consume current data on
every true call when their row is valid.

SQL loads an omitted source as an unknown DINT row. SQO can propagate an
omitted row to the selected output with a full 32-bit mask. A partial mask
needs the row and the previous destination value. SQI can compare the same
omitted row through aliases, or rule out a match when the known row conflicts
with the [signed source's possible values](sequencer-sources.md#partially-exported-sqi-inputs).
Live indices must resolve wherever the instruction selects an operand.
The same rollback rules apply to writes of unknown values.

## Errors and limits

SQO/SQL clear ER on a new enable edge; SQI clears ER on a true evaluation.
Modeled invalid lengths/positions set ER and retain data. Invalid SQI state
also returns false. A row past the end of the table sets ER without data
movement for SQO/SQI. On a held true rung, SQO can resume writing after
the row is repaired and keeps ER set until a new enable edge.
[SQL row overruns](controller-handlers.md#recover-sequencer-array-faults)
raise Type 4 Code 20 with the prior CONTROL state restored. A member row
overrun also sets ER for the handler. A successful held-true retry can write
the repaired row and retain ER until a new enable edge. Uncleared
faults, resource limits, unknown required values and later execution
errors roll back data, flags, time and scheduling.

Input tables may be constant. SQL tables and CONTROL records must be writable.
[Aliases, indirect starts and ladder AOI tables](sequencer-references.md) now
execute with explicit index-consumption and boundary rules. SQO destinations
outside AOIs cannot share the table base tag; disjoint AOI instance members
are supported. Wider source types, ST/FBD forms, other controller profiles and native
CONTROL layout/scan/status parity remain unfinished.

## Sequence Lab

Choose **Sequence lab**, then **Step scan** once. Pulse Advance to cycle Outputs
through low-byte patterns 1, 2 and 4, retaining its upper bits. Set Feedback to
the selected pattern to observe Matches. While Advance stays true, changing
the current Patterns row updates Outputs without moving POS.

Pulse Teach to load TeachValue into Learned; change TeachValue and step while
Teach stays true to reload that row. The sample also includes the numeric stack
described in [CONTROL operations](control-operations.md). Guard values remain
999 outside each configured region. See [SequenceLab.L5X](../source/samples/SequenceLab.L5X).

The baseline was checked against installed v35 help 14703 (SQI), 14704 (SQO)
and 14706 (SQL), including their scan flowcharts. Published Rockwell
[SQO](https://www.rockwellautomation.com/en-ua/docs/studio-5000-logix-designer/38-02/contents-ditamap/instruction-set/sequencer-instructions/sequencer-output--sqo-.html)
and [SQL](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/sequencer-instructions/sequencer-load--sql-.html)
references provide context for later releases. Tests of this bounded software
profile do not establish native controller or Studio acceptance.
