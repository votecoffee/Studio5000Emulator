# Sequencer operand selection

The v35 ControlLogix 5580 L81E–L85E ladder profile validates SQI/SQO/SQL
without consuming saved mask or payload indices. Declared types, scalar shapes,
permissions, literal bounds, pseudo-operands and existing overlap restrictions
remain checked. See [implementation](../source/logixlab/sequencer_operations.py)
and [checks](../source/tests/test_sequencer_operands.py).

```text
XIC(Advance)SQO(Table[0],Masks[MaskIndex],Outputs[OutputIndex],State,?,?);
XIC(Check)SQI(Table[0],Masks[MaskIndex],Inputs[SourceIndex],State,?,?);
XIC(Teach)SQL(Learned[0],Values[SourceIndex],TeachState,?,?);
```

This extends [table-start selection](sequencer-references.md) to masks and
separate scalar payloads. DINT tables, SQO destinations and SQI/SQL source rules
remain; masks retain SINT/INT/DINT tags and bounded immediate patterns. No new
types, conversion algorithms, instruction mnemonics or ST/FBD/SFC forms are added.

## Paths that consume operands

Preflight checks declared shapes without live dynamic indices or saved numeric
data. False calls skip live masks and payloads. Existing invalid CONTROL-state
paths also skip them while applying their established ER/data-retention policy.

Reached SQI and SQO paths check the selected row address before reading
the actual mask. A zero mask skips table-row values and live compared-source
or SQO-output references. With a nonzero mask, SQI can match an omitted DINT
row when the source resolves to the same cell. Sign-extension constraints can
also [rule out a match](sequencer-sources.md#partially-exported-sqi-inputs)
with an omitted SINT or INT. Other comparisons require known values.
For SQO, a full 32-bit mask replaces the destination with the selected row,
including an omitted row. Partial masks require the row and the previous
output value.

SQL checks the reached row against the selected array or member before
reading its source. An omitted source writes an unknown row. Any index needed
to select a source or destination must resolve. Held true SQL
calls reload current data, and held true SQO calls reapply the current row and
mask to the current destination. Their POS does not advance again without a
new enable edge. A changed indirect payload or mask index therefore matters
on a held true call; these are not queue load/unload latches.

A reached SQI requires the live CONTROL address when its rung is true.
SQO and SQL also require the address on false rungs so they can clear EN.
When SQO or SQL prescan can select the CONTROL, it sets EN. Prescan skips that
write for an [out-of-bounds selection](controller-handlers.md#skip-out-of-bounds-control-records-during-prescan)
or an [omitted index](controller-handlers.md#omitted-sequencer-and-statistics-control-indices).
SQI has no prescan write. Runtime LEN/POS/EN reads and row and edge rules
still apply. SQO and SQL prescan and all three sequencers journal their changed
CONTROL fields at the selected address. Indirect payload references see field
updates made earlier in the same call. The journal captures those fields
without copying the containing array or structure.

## Boundaries and recovery

Aliases, constant sources and supported AOI local/InOut references retain
canonical storage and frame scope. In whole-project ladder scans, a handler
can [clear a reached subscript or SQL row fault](controller-handlers.md#recover-sequencer-array-faults)
after the emulator restores CONTROL. The skipped instruction leaves table and
destination values untouched. Unrecovered faults, required unknown values and
later errors roll back data, flags, time, scheduler and AOI bindings.
Completed prescan is a separate boundary.

SQI/SQO set ER when the reached row falls outside the table. All three
instructions can use a valid row with a longer configured LEN. Native packed
layouts, invalid-state and fault parity, other profiles and broader source
types remain outside this sequencer execution profile.

## Sequence lab

Choose **Sequence lab** and step once. Its called **IndirectOperands** routine
has three gated examples. MaskIndex, OutputIndex and SourceIndex start at 99;
saved mask/input/output values are unknown. Disabled examples skip them.

Set MaskIndex=1, Masks[1]=-1, OutputIndex=1, SourceIndex=1,
FeedbackInputs[1]=1 and TeachInputs[1]=67. Enable IndexedAdvance, IndexedCompare
and IndexedTeach, then step:

| Value | Result |
| --- | --- |
| IndexedOutputs[1] | 1 from the current pattern row |
| IndexedMatches | true |
| IndexedLearned[1] | 67 |
| IndexedSequenceControl.POS / IndexedTeachControl.POS | 1 / 1 |

While those gates stay true, change IndexedPatterns[1]=4,
FeedbackInputs[1]=4 and TeachInputs[1]=77. Another step reapplies/reloads those
values with both positions still 1. Guards 999 and the startup learned value
111 remain. Disable IndexedTeach, then set Masks[1]=0 and both payload indices
to 99: output remains unchanged and comparison passes after table checks.
Restore the indices before restoring a nonzero mask. Unknown required values
or invalid live indices fault transactionally and can be corrected and retried.
See [SequenceLab.L5X](../source/samples/SequenceLab.L5X).

Rockwell's [SQO reference](https://www.rockwellautomation.com/en-ua/docs/studio-5000-logix-designer/38-02/contents-ditamap/instruction-set/sequencer-instructions/sequencer-output--sqo-.html)
describes enable-edge positioning and enabled masked output updates. Structural
unknown handling, zero-mask address selection and transactional boundaries here
are explicit software policies, not native Studio/controller acceptance.

[Sequencer source types](sequencer-sources.md) add explicit narrow payload and
full-pattern rules; no FIFO REAL conversion or non-DINT SQO result is admitted.
Structural/lazy selection and rollback above remain unchanged.
