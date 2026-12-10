# Array statistics

The explicit v35 ControlLogix 5580 ladder profile supports:

```text
AVE(Array,Dimension,Dest,Control,?,?);
STD(Array,Dimension,Dest,Control,?,?);
```

Sources use SINT/INT/DINT/REAL arrays. AVE accepts writable scalar
SINT/INT/DINT/REAL results; STD requires a writable REAL result.
Scans use live CONTROL.LEN/POS. See [CONTROL import initialization](control-operations.md#literal-len-and-pos-on-import) and
[implementation](../source/logixlab/array_statistics.py).

In ladder AOI Logic or EnableInFalse, a reached null InOut can raise
[Type 4 Code 95](controller-handlers.md#recover-a-null-aoi-inout-access)
before changing the result or CONTROL. False or EN/DN/ER-inhibited calls
can skip null sample and result operands. Their CONTROL operand still
follows the applicable rung rules.

## Dimension and calculation

Use a fully subscripted element in a one-, two- or three-dimensional
array. Dimension is immediate 0, 1 or 2 and must exist in that array. AVE and STD
accept grouped unsuffixed binary, octal and hexadecimal DINT words, such as
`16#0000 0001` for dimension one. Only the
selected subscript increases; other subscripts stay fixed. For example,
`AVE(Grid[0,1],0,Mean,Control,?,?)` with LEN=2 averages Grid[0,1] and Grid[1,1].
It does not flatten the array into adjacent rows.

The complete LEN region must fit that dimension within the selected member.
At most 4096 values are processed per operation. Numeric UDT array members and
sibling result members are supported. Constant input arrays are legal;
destinations cannot overlap the source array or the operation's own CONTROL
record, including LEN/POS aliases. Disjoint result and control members may
share the same enclosing tag. [Aliases, indirect starts and RLL
AOI arrays](statistics-references.md) now execute, with explicit latch, index
consumption, dimension, binding and rollback rules.

The emulator reads samples from the resolved array window without building a
tag reference for each value. Shape checks do not snapshot the read-only
source for rollback. A required omitted value reports its address.

AVE requires at least one value and calculates the mean. STD requires at least
two and calculates sample deviation: `sqrt(sum((x-mean)^2)/(N-1))`. This follows
the installed v35 formula rather than population deviation. Inputs, accumulation,
intermediate squared differences and results use float32 in this software
profile; native precision and bit-for-bit parity remain unverified.

An integer AVE result rounds the float32 mean to the nearest whole number,
with exact halves going to the nearest even value: 2.5 becomes 2, 3.5 becomes
4, and -2.5 becomes -2.

### Narrow integer destinations

When the rounded mean fits DINT, SINT and INT destinations keep its low bits.
For example, 127.5 rounds to 128 and stores as SINT -128. A conversion that
changes the signed value sets `S:V` for the current rung and reports a minor
overflow when configured. AVE completes with DN set and ER clear. A mean
that rounds outside DINT range still faults and rolls back the advance.
[Rockwell data conversion rules](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/37-00/contents-ditamap/data-conversions.html)

Integer results retain the same float32 accumulation order as REAL results.
For example, DINT samples [16777216,1,-16777216,2] produce a modeled float32
mean of 0.5 and an integer result of 0; an exact integer sum would differ.
A one-element DINT source of 2147483647 first rounds to 2147483648, so a DINT
result fails its range check. Wider intermediates and native precision remain
unqualified. STD is not widened by the integer AVE profile.

### Integer AVE with omitted samples

For a SINT, INT or DINT source and an integer destination, AVE can complete
when the omitted samples cannot change the rounded mean. It evaluates two
completions in the usual float32 accumulation order, using the source type's
minimum for every omitted sample in one and its maximum in the other.
Both must round to the same value and fit the destination.

For a 256-element SINT window with 255 zeros and one omitted sample, the
possible mean ranges from -0.5 to 127/256. Both endpoints round to zero.
With 255 elements, the minimum mean rounds to -1 and the sample is required.
AVE leaves source samples untouched. REAL sources or results and STD still
require their selected samples.

## AVE error latches

AVE latches EN/ER, clears DN and retains its result on float32 accumulation
overflow or when LEN exceeds the available samples along the selected dimension.
POS records the failing sample offset or the first unavailable offset from the
start. The rung continues true and earlier ladder/AOI work is retained. The
live destination address is validated before the range-error latch. A range
overrun leaves all samples untouched and retains an unknown result.

AVE retains its error state on a false rung. Correct the input range or values
and execute CONTROL RES to clear EN/ER/POS before a fresh call. This differs
from STD's false-rung rearm. Held error states skip live source/result operands.
A later fault still rolls back the entire advance, including both latches and
AOI output transfers. Means outside the rounded DINT range still roll back.

Invalid starting subscripts retain Type 4 Code 20. Unsupported cursors and
lengths above 4096 use scan rollback.
Native intermediate precision, partial results/read order, packed traversal,
exact error positions and math flags remain unqualified. The source basis is
installed v35 AVE help 14507 and its false-rung flowchart, also documented in the
[Rockwell AVE reference](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-average-ave.html).

## STD arithmetic overflow

App `26.1112.172716` latches STD EN/ER, clears DN and leaves the destination
unchanged if a float32 calculation overflows after all selected source values
have been read and converted. POS records the zero-based sample offset at the
failing sum, squared difference or variance accumulation. The source array and
earlier ladder writes remain intact; the rung continues true.

Held error state skips another calculation. A false rung or CONTROL RES clears
the latch and resets POS; correct the samples before a fresh call. An unknown
destination remains unknown until a successful calculation writes it. Unknown
source samples, invalid references, excluded ranges and later faults still use
whole-advance rollback. AVE has its [own reset and error behavior](#ave-error-latches).

The two-pass float32 order and retained result are explicit software behavior.
Native intermediate precision, partial results, exact error positions and math
status remain unqualified. Installed v35 help 14501 documents ER on expression
overflow. [Rockwell STD reference](https://www.rockwellautomation.com/en-id/docs/factorytalk-design-studio/current/contents-ditamap/instructions/instruction-set/array-file-misc-instructions/std.html).

<a id="std-one-dimensional-range-overruns"></a>

## STD range overruns

STD latches EN/ER and clears DN when LEN exceeds the samples available from
a valid start along the selected dimension.
POS records the first unavailable offset relative to that start. The range is
checked before sample reads; the destination and source retain their values,
including unknowns. Live destination-address checks still precede the latch.
Other instructions continue and no Program/controller fault handler is invoked.

Held EN/ER retains the error and skips live source/result operands. Correct the
range and use a false rung or CONTROL RES to rearm the calculation. A later
fault still rolls back the whole advance, including the error latch and AOI
output transfers. This also applies to the modeled AOI array forms.

Invalid starting subscripts retain their Type 4 Code 20 handler path.
Lengths above 4096 and other invalid cursors use scan rollback. The selected
dimension bounds the emulator's range check. Native partial results, read order
and exact cursor behavior remain unqualified. The source basis is installed v35
STD help 14501 and the [Rockwell STD reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-standard-deviation-std.html).

## Operand selection

In an [authored ladder AOI Prescan routine](controller-handlers.md#recover-sort-and-statistics-array-faults),
an omitted source, result or CONTROL index can skip the rest of the AOI
invocation. The skipped instruction leaves its result and CONTROL fields intact.

[Statistics operand selection](statistics-operands.md) adds structural preflight
for result references. False and EN/DN/ER-inhibited calls skip live result
indices; fresh calculations resolve actual results before reading samples and
full writes establish unknown elements. Prescan resolves the CONTROL
address and [skips out-of-bounds selections](controller-handlers.md#skip-out-of-bounds-control-records-during-prescan).
Runtime still requires the actual CONTROL address and the flag, length and
position values it consumes.

## CONTROL transitions

A fresh operation requires POS=0 with EN/DN/ER clear. A true rung completes
the operation in that advance, sets EN/DN, clears ER and sets POS=LEN.
Held EN/DN retains the result; ER inhibits execution until cleared. Partial
POS/resume is not implemented.

Prescan clears AVE EN/DN; when ER is already clear, it also clears the other
logical control flags. AVE retains saved POS. On a false rung, AVE clears
EN/DN/ER/POS only when DN is set and ER is clear, matching the installed v35
false flowchart. Otherwise those values remain unchanged.

STD prescan clears EN/DN/ER and retains POS. Its false rung clears EN/DN/ER/POS.
Both instructions retain LEN and array data. RES can reset logical control state
while retaining LEN and data.

In a whole-project ladder scan, a handler can
[clear a reached array subscript fault](controller-handlers.md#recover-sort-and-statistics-array-faults)
and skip both the result write and CONTROL update. A reached negative
STD LEN or POS raises [Type 4 Code 21](controller-handlers.md#recover-negative-sort-and-deviation-cursors)
before writing the result or changing CONTROL. Other invalid cursors,
unknown values and unrecovered faults roll back the modeled advance.
AVE [errors](#ave-error-latches), STD [range overruns](#std-range-overruns)
and arithmetic overflow use
their documented error latches. Native partial results, precision,
math flags and complete fault classifications remain unfinished.
Wider types, partial-state execution and broader AOI forms remain open.
Neither instruction is available as an ST call or FBD instruction.

## Stats Lab

Choose **Stats lab** and **Step scan**. Set Calculate on and step: Average is 5,
sample Deviation is approximately 2.581989, ColumnMean is 7, RowMean is 10,
and Ready is true. The Values guard element remains 999.

Change Values[0] to 14 while Calculate stays true: results remain latched.
Set Calculate off and step, then on and step to recalculate Average=8.
Reset clears the four independent control records while retaining lengths
and sample data. ByteAverage, WordAverage and DintAverage use separate controls
and RoundingValues[0..3], initially [1,2,3,4]: all three results round 2.5 to 2.
Change RoundingValues[0] to 5, rearm Calculate false/true, and the mean 3.5 rounds
to 4. RoundingValues[4] is a guard and remains 777. Reset also resets these three
controls. A mean of 127.5 demonstrates SINT rollback; correct the samples and
retry with the controls still fresh. See [StatsLab.L5X](../source/samples/StatsLab.L5X).

The baseline uses installed v35 help 14507 (AVE), 14501/14536 (STD/formula)
and 14492 (All Mode), including the AVE false flowchart. Rockwell's published
[General Instructions reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm003_-en-p.pdf)
and published [AVE operands](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/array-file-misc-instructions/file-average-ave.html)
provide context. Rounding uses the existing [REAL-to-integer rule](math-operations.md);
newer published types do not expand the v35 profile. These software checks do not establish native
controller or Studio acceptance.
