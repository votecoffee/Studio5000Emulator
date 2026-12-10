# File sorting

The v35 ControlLogix 5580 software profile supports ascending SRT sorting:

```text
SRT(Array,Dimension,Control,?,?);   // Ladder neutral text
SRT(Array,Dimension,Control);       // Structured Text
```

CONTROL.LEN/POS supply saved values. ST's three operands are normalized to the
same internal instruction shape without reinitializing LEN/POS. Use fully
subscripted SINT/INT/DINT/REAL arrays with one to three dimensions.
[Aliases, indirect starts and AOI arrays](sort-references.md) now execute with
explicit sampling, boundary and conservative FOR-effect rules.
Ladder SRT in an AOI can recover a reached null reference as
[Type 4 Code 95](controller-handlers.md#recover-a-null-aoi-inout-access)
without changing the sort window or CONTROL. A false or held ladder call
can skip the absent array.
Only the selected dimension varies; the other subscripts stay fixed. Ladder and
ST accept grouped unsuffixed DINT radix words for the immediate dimension. Both the
array and CONTROL must be writable. See [implementation](../source/logixlab/array_sort.py).

## Supported operation

The qualified whole-region profile requires nonnegative LEN and POS=0, with at
most 4096 values inside the selected dimension/member. Sorting reads the
resolved window before writing and journals its stores for rollback. Integer
ordering uses the exact declared values. REAL ordering includes negative and
positive infinity. A selected NaN faults because it has no numeric order,
and equal values retain their order, including signed zeros.

With LEN=1, a valid selected element can stay unknown if its value was
omitted from the export. In a longer SINT, INT or DINT window, any number
of omitted elements can remain unknown when every known value equals the
type's minimum or maximum. For example, `[unknown, 127, -128, unknown]`
sorts to `[-128, unknown, unknown, 127]`. A known value between the type's
limits makes the positions of omitted values ambiguous and the scan faults.
Longer REAL windows still require known values. The sort leaves guard
elements and other rows, columns and members untouched.

With LEN=0, SRT checks the selected starting address and completes with EN
and DN set, without comparing or writing array elements. This lets a program
pass a collection count that is still zero. A valid start is still required,
and a nonzero POS still falls outside the whole-region profile. Native
zero-length status behavior remains unverified.
[Rockwell SRT reference](https://www.rockwellautomation.com/en-za/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-sort-srt.html)

Ordinary prescan does not initialize state. Ladder executes on a rising EN
condition. Held true retains the array. A false rung clears EN/DN and retains ER/POS.
ER inhibits sorting until cleared. Success sets EN/DN and retains POS=0 in this
software profile. The installed reference does not establish the native final
internal sort cursor; native POS/partial-state parity remains unqualified.

In an [authored ladder AOI Prescan routine](controller-handlers.md#recover-sort-and-statistics-array-faults),
an omitted window or CONTROL index skips the rest of the AOI invocation.
The skipped sort leaves the array and CONTROL fields intact.

Each executed ST call performs false then true, so repeated calls sort again
without an explicit rearm. An unexecuted IF branch leaves the instruction state
alone. FOR validation treats the whole selected array member as a possible
write when protecting tag-based bounds/step, including guard elements outside
the current LEN. The written CONTROL EN/DN fields are tracked separately;
unchanged LEN/POS may still supply loop bounds.

In a whole-project ladder scan, a handler can
[clear a reached array fault](controller-handlers.md#recover-sort-and-statistics-array-faults)
and skip sorting. This includes a valid start whose LEN extends beyond the
selected dimension or array member. A member overrun sets CONTROL.ER for
the handler before the sort reads or writes any elements. Repair the range
and clear ER to allow a retry. A reached negative
LEN or POS raises [Type 4 Code 21](controller-handlers.md#recover-negative-sort-and-deviation-cursors)
and sets ER before the handler runs. The array remains unchanged on a
successful clear. Correct the cursor and clear ER to enable a later sort.
Uncleared faults, other invalid cursors, required unknown values and NaNs
use whole-advance rollback. Native exceptional-value ordering, partial writes
and internal status/cursor behavior remain unqualified.
[Alias/indirect and AOI array starts](sort-references.md) now execute. Wider/unsigned
types and FBD forms remain unqualified. Numeric UDT array members and CONTROL
aliases are supported; parent-array FOR effects are conservative.

## Stats Lab

The existing **Stats lab** now includes sorting alongside AVE/STD:

1. Set Sort and TextSort on, then step. SortValues becomes `[2,4,6,8,999]`.
   Only column one of SortGrid is sorted: `[[6,4,2],[12,10,8]]`.
2. Change SortValues[0] to 10 and SortGrid[0,1] to 20, then step while inputs stay
   on. Ladder retains the changed SortValues order; ST sorts the column again.
3. Set Sort off and step, then on and step. SortValues becomes `[4,6,8,10,999]`.

Reset clears the control records while retaining LEN and backing data. See
[StatsLab.L5X](../source/samples/StatsLab.L5X). The original mean/deviation examples
remain described in [array statistics](array-statistics.md).

The baseline uses installed v35 help 14502. Rockwell's published
[SRT reference](https://www.rockwellautomation.com/en-no/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/array-file-misc-instructions/file-sort-srt.html)
also describes the ladder transition and executed ST call behavior. The
[Rockwell 5580 replacement guide](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm100_-en-p.pdf#page=177)
describes the member boundary and ER behavior. Native execution remains unverified.
