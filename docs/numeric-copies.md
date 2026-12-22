# Numeric COP/CPS byte copies

COP and CPS support little-endian numeric byte copies in ladder and Structured
Text within the v35 ControlLogix 5580 L81E–L85E software profile. Choose **Byte
copy lab**, or launch with `--sample CopyLab`, for REAL/integer bit images and
a five-byte packet copied into a DINT array.

Transfer sizing was checked against installed Studio v35 COP/CPS help and
Rockwell's [copy reference](https://www.rockwellautomation.com/en-ca/docs/factorytalk-design-studio/current/contents-ditamap/instructions/instruction-set/array--file--misc-instructions/copy-cop-synch-copy-cps.html).
This is a bounded numeric-region model. Native packed aggregate layouts, interruption behavior and fault/partial-effect parity remain open.

## Types and transfer length

Supported numeric elements are SINT, INT, DINT, LINT, USINT, UINT, UDINT, ULINT,
REAL and [LREAL](lreal-copy.md). Mixed-type copies reinterpret byte images.

| Copy | Result |
| --- | --- |
| REAL 1.0 to DINT | 1065353216, the image 0x3F800000 |
| DINT 1065353216 to REAL | 1.0 |
| DINT 0x12345678 to two INTs | 0x5678, 0x1234 |
| SINT -1 to USINT | 255 |

Length is an integer destination-element count from 0 through 100000. In the
v35 ControlLogix 5580 profile, an immediate may be a decimal DINT or an
unsuffixed binary, octal or hexadecimal DINT with grouped digits. For example,
`COP(Src[0],Dst[0],16#0000_0002)` requests two destination elements.
Requested bytes equal Length times destination element width. The actual transfer is the
minimum of that request and the bytes remaining in both numeric regions. The
actual transfer may not exceed 32768 bytes. Large requests can still succeed
when source or destination boundaries clip them to a small transfer.

The final copied source element can contribute only a prefix of its bytes. A
source ending partway through a destination element preserves the destination's
remaining bytes. For example, bytes 1,2,3,4,5 copied to DINTs whose second value
was 0x11223344 produce 0x04030201 and 0x11223305. The partial destination must
have a known prior value so those preserved bytes can be retained. Full
destination elements do not require known old values.

## Regions and overlap

Numeric regions can be scalar tags, members, arrays or member arrays. Array
offsets and one-/two-/three-dimensional row-major traversal are supported.
Program-local tags, aliases, AOI InOut arrays and member arrays inside nested
UDT arrays use their resolved storage identities. One-dimensional copies resolve
the clipped window directly at the selected index. Multidimensional copies
traverse in row-major order within the existing limit.

Regions ordinarily stop at the selected scalar, member or array boundary.
Finite LREAL scalar and array byte images have a
[separate set of focused cases](lreal-copy.md).
[Basic record/string/UDT copies](aggregate-copies.md) now have separate structural
preflight, lazy operands and bounded scalar-member work, while numeric copies
keep the byte-budget and transfer rules on this page.
Other controller profiles retain legacy matching copies; mixed numeric byte
copies require the profile above.

Uniform same-type copies preserve the model's sequential forward propagation:
copying array[0] to array[1] over overlapping elements replicates the first
element through the destination. Backward copies read later source elements
in order. Both COP and CPS use this behavior. For flat arrays of the same type,
the emulator writes the span through the scan journal. If the destination
starts inside the source span, the cells preceding the destination repeat
through the copy. Aliases use their resolved array, and omitted cells retain
their position in the sequence. A later scan fault restores the full span.
Mixed numeric regions encode and validate their destination images before
committing writes.

COP and CPS execute inside one model instruction. This does not establish
native task/I/O interruption behavior, remote-client synchronization or a
complete CPS concurrency model.

<a id="ladder-dint-only-udts"></a>

## Ladder 32-bit UDT members

A numeric member of an explicit Standard UDT can span later members, nested
records and records in an array when every field is DINT, UDINT or REAL.
The model uses declaration order for fields and row-major order for arrays.
It supports up to eight record levels with one-dimensional member arrays.
An alias uses the backing tag. Each operand qualifies independently. The
transfer stops at the smaller remaining span and counts Length in destination
elements. The other operand can use any supported numeric type. A copy that
mixes types reads the source byte images before any writes, including when
operands overlap. A copy entirely within one type retains sequential overlap
and logical unknown propagation.

Rockwell documents the structure alignment behind this profile in its
[Data Access manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm020_-en-p.pdf#page=41)
and the 32-bit element sizes in its
[Design Considerations manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=83).

For example, with `Packet.Values` containing three DINTs followed by a DINT
`Tail`, `CPS(Packet.Values[2],Buffer[0],2)` can copy `Values[2]` and `Tail`
into a DINT buffer. A copy ending halfway through a destination element
preserves its remaining bytes. ST uses logical member selection. Native
execution of these modeled windows remains unverified.

## Ladder 64-bit UDT members

A ladder COP or CPS operand can span LINT, ULINT and LREAL fields in an
explicit Standard UDT made entirely of those types. Each field occupies one
eight-byte slot. The same declaration order, array order, aliases and
base-tag clipping apply as for the 32-bit UDTs. This model uses Rockwell's
[64-bit structure alignment rules](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=61)
and the operand widths listed in installed v35 help topic 14516.

The other operand can use a supported numeric type of a different width.
A partial write to an LREAL field preserves the bytes outside the copied
portion, and mixed copies preserve the exact binary64 payload.

## Ladder mixed-width UDT members

A record can mix SINT, USINT, INT, UINT, DINT, UDINT, REAL, LINT, ULINT and
LREAL. The model aligns scalars to their natural boundaries. It aligns the
start and end of member arrays to at least four bytes, or eight bytes for
64-bit elements. It rounds the record stride to the required alignment,
including for nested records and arrays of records. Each ladder operand
qualifies independently, and copies stop at the shorter remaining base-tag span.

For example, a SINT[3] member array uses four bytes of the span. Copying from
its last element into a SINT buffer puts the element first and an unknown
value second. The following field starts at its aligned position. When the
destination has padding, the copy consumes the corresponding source bytes
without storing tag data for them. A fully overwritten destination cell
becomes unknown when all incoming bytes are unknown. A copy that would
leave only part of a cell unknown faults before storing any values. A partial write with known
incoming bytes retains the unwritten bytes from the destination.
[Rockwell UDT alignment rules](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=62).

Matching complete slots at the same relative offsets in padded windows copy
in forward order. This also applies to contiguous mixed-type spans within
one base tag when each slot has a matching declared type. For instance,
copying from the first DINT member of one record to the same member of the
next record can replicate a seed containing DINT, REAL and ULINT fields.
Copies between different layouts capture the source byte image before
storing any destination fields. ST uses logical member selection.
Native handling of padding bytes and synchronization remain unverified.

Length times the width of the starting destination element determines the
requested bytes. Each subsequent field contributes its own width to the
available span. A copy can end within a wider field and preserve the bytes
beyond the transfer. Source and destination addresses are captured before any
writes.

## Whole numeric UDT operands in ladder

Ladder COP and CPS can copy between a numeric buffer and a whole explicit
numeric UDT element, or between different explicit numeric UDT types.
For example, if `InputRecord` is an eight-byte numeric UDT,
`CPS(InputBytes[0],InputRecord,1)` requests eight bytes. The copy
reinterprets those bytes at the destination field offsets. Length uses
the aligned size of one destination record, including its trailing padding.
The same call can target selected elements in a UDT array. The shorter
remaining base-tag span clips the request, so a short input can leave
later fields or bytes in the final field unchanged.

The backing layout can contain supported numeric fields, nested UDTs and
[supported string members](#whole-string-operands-in-ladder), plus
[consecutive scalar BOOL fields](#packed-scalar-bool-fields-in-ladder). The alignment,
unknown-byte and rollback rules above apply. [Matching whole-record copies](aggregate-copies.md)
have a logical path and a qualified ladder path for nested byte spans.
[Rockwell COP/CPS reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/copy-synchronous-copy-file--cps-.html).

### Nested records inside an unqualified parent

A supported whole record or numeric member can start a byte transfer
inside a parent whose layout is unavailable. The transfer uses the
outermost supported enclosing layout within the operand's binding.
A selected whole record with no supported enclosing layout still has
its own byte span, through the end of its array or scalar record.
The same boundaries apply to aliases and AOI InOut bindings.

For example, `CPS(InputBytes[0],Package.Rows[1],1000)` can fill the
remaining qualified rows in a package that also holds a PID record.
`COP(Package.Rows[1],OutputBytes[0],1000)` can read the same region.
Both retain the existing partial-field, omitted-byte and rollback
rules. A byte copy of the entire package still requires a supported
layout for all of its fields. Native clipping for this case remains
unverified.

`COP(Package.Rows[1].Code,OutputBytes[0],24)` can continue through the
rest of that row and clips at the end of the qualified rows. If those
rows sit inside a supported envelope with a trailing field, the span
can reach that field, even when the envelope itself sits beside a PID
in the same parent UDT. An AOI InOut bound to one numeric element
permits only that element's bytes.

### Time and date fields inside ladder UDTs

A qualified ladder copy can carry TIME32, TIME, LTIME, DT and LDT fields
inside an explicit UDT. TIME32 occupies four bytes. The other four types
occupy eight bytes on eight-byte boundaries. Copies preserve exact stored
ticks and their units, including the microsecond precision of DT and the
nanosecond precision of LDT.
[Rockwell time and date storage widths](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/time-and-date-data-types.html),
[5580 UDT alignment rules](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=22).

The copy starts at a qualified whole record or numeric member. The v35
operand table still governs direct operands. Raw writes validate the
resulting tick range for each time or date field. A partial field update
retains its remaining bytes and requires those bytes to be known. An
invalid result faults and rolls back the advance.

## Whole string operands in ladder

Ladder COP and CPS can copy between a numeric buffer and a whole standard
STRING or explicit custom string, or between different supported string types.
The byte layout starts with the four-byte DINT `LEN`, followed by every byte
of the SINT `DATA` array. A standard STRING occupies 88 bytes, including
82 DATA bytes and two alignment bytes. Predefined STRING_16 and STRING_32
occupy 20 and 36 bytes. Custom strings use their declared DATA capacity,
rounded up to a four-byte boundary after LEN. Length counts
destination elements, so a copy of two standard strings requests 176 bytes.
[Rockwell string configuration and member types](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=90).

For example, a SINT source carrying `[3, 0, 0, 0, 65, 66, 67]` copied into
a whole STRING with Length 1 sets `LEN` to 3 and writes `ABC` to its first
three DATA bytes. The shorter source span preserves the later DATA bytes.
Copies from a whole string include the backing bytes beyond LEN, and source
padding supplies unknown bytes. A raw copy preserves the LEN bytes it receives.
String operations check that value against their existing capacity rules.

This profile covers standalone strings, string arrays, and whole string
members inside explicit UDTs with supported numeric and string layouts.
A whole-record copy counts each string at its aligned size. For example,
a five-character custom string occupies 12 bytes. A following DINT starts
after the string's three padding bytes. A copy starting at the whole
nested string can reach that DINT if the requested byte span extends to it.

`LEN`, `DATA` elements and other numeric fields in a supported record can
start a byte span. For example, `COP(Label.LEN,Words[0],2)` with a DINT
destination copies the length word and the first four DATA bytes. A span
starting at the final DATA element can continue across padding into a
following field or array element. Length uses the selected destination
element width, and the shorter base-tag span clips the request.
[Rockwell COP/CPS base-tag rules](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/copy-synchronous-copy-file--cps-.html).

ST uses logical member selection. Matching string records follow the
[matching aggregate rules](aggregate-copies.md).

## Ladder AOI byte copies

Within a ladder AOI, each byte span stops at the boundary of its resolved
Local or InOut storage. A copy can start at a numeric member and reach
later fields. It can also move bytes between a numeric buffer and a
qualified whole record. For example, an InOut bound to
`Envelope.Rows` can supply a span starting at one row's numeric member.
The request clips to that bound array and the destination's available
bytes. Other fields in `Envelope` stay outside the span.
[Rockwell Add-On Instructions reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm010_-en-p.pdf#page=9).

The selected destination field or record still determines the Length
unit. [Matching aggregate copies](aggregate-copies.md#ladder-copies-starting-at-nested-records)
can use overlapping InOut bindings in the same caller tag. A bounds fault
or a later scan fault restores writes to the caller's InOut records and
the AOI's Local records. Native execution remains unverified.

## Packed scalar BOOL fields in ladder

Qualified explicit UDTs can include consecutive scalar BOOL fields in
their byte-copy span. The emulator packs them in declaration order from
the low bit upward. Nine consecutive flags occupy two bytes. Each
intervening non-BOOL field ends the run, and later fields follow their
natural alignment. [Rockwell UDT packing rules](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=61).

Readback represents unused bit positions as zero and whole alignment
padding bytes as unknown. A write to a packed byte updates the represented
flags and discards bits without a declared flag. Copies between packed
fields preserve individual omitted flags. A numeric destination whose
incoming bits would be partially unknown faults before any stores.

Whole UDTs and numeric members can select spans containing packed scalar
flags. When both operands resolve to the same base tag and cover matching
complete fields with identical byte offsets and declared bit positions,
COP and CPS copy forward through the span. A copy from the first record's
numeric member to the same member of the second record can initialize
successive records with the first record's values. This also applies to
BOOL member arrays and explicit BIT hosts. Numeric member copies with
different layouts or partial fields capture the source before writing.
Matching whole UDTs follow the [matching aggregate rules](aggregate-copies.md),
including byte propagation in an extended copy with a shared layout.

## Packed BOOL member arrays in ladder

One-dimensional BOOL member arrays start on four-byte boundaries and occupy
whole 32-bit words. Index 0 maps to bit 0 of the first word. A 32-element
array occupies one word, and a 33-element array occupies two, so the
following field starts four bytes later. [Rockwell BOOL array packing rules](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=61).

A ladder byte span starting at a whole UDT or a supported numeric member
can carry these arrays through nested records. The copy preserves flags
individually, including omitted values. A short write updates the flags in
the bytes it reaches. On readback, all unused positions within the final
allocated word are zero. For example, the second word of a 33-element
array is 1 when flag 32 is set. Alignment padding outside the array
remains unknown. The same rollback rules apply when an omitted declared
flag would leave an incoming numeric field only partly known.

## Explicit BIT hosts in ladder

Ladder byte spans also support visible BIT members mapped to a preceding
hidden scalar signed or unsigned integer in an explicit UDT. The host takes
one, two, four or eight bytes, aligned to its width. An eight-byte host also
aligns the containing UDT and its array stride to eight bytes. Each visible
member gets the bit specified by
`Target` and `BitNumber`, including when intervening numeric fields or
other hosts appear before the visible member declaration.
[Rockwell L5X member attributes](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=75),
[5580 alignment rules](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=22).

For example, DINT host flags at bits 0 and 31 pack as the little-endian
bytes `01 00 00 80` when both are true. Writes update the visible flags.
Readback uses zero for unused host bits and unknown values for alignment
padding. Omitted flags carry through copies between packed records.
Partly unknown numeric results use the same rollback rules as other packed
fields.

## Ladder TIMER and COUNTER byte copies

TIMER and COUNTER can participate in ladder byte copies as whole operands,
selected array elements or members of a qualified UDT. The model uses
12 bytes per record. PRE and ACC are signed DINTs at offsets 4 and 8.
In the leading status word, TIMER uses bits 31 through 29 for EN, TT and
DN. COUNTER uses bits 31 through 27 for CU, CD, DN, OV and UN.
[Rockwell documents the TIMER copy size and array stride](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/array-file-misc-instructions/copy-synchronous-copy-file--cps-.html).

The emulator reads unrepresented status bits as zero and discards writes
to them. A short copy ending before the visible status bits preserves the
flags. A copy starting at PRE or ACC can continue through the rest of the
base tag. When source and destination represent the same status bit, an
omitted flag carries through the copy. Combining an omitted flag with known
bits in a numeric destination faults and rolls back the advance.

Matching whole records follow the [matching aggregate rules](aggregate-copies.md).
Timer execution history stays with the destination timer. Native private
status bits and timer-clock transfer remain unverified.

## Ladder CONTROL byte copies

CONTROL records occupy 12 bytes in a ladder byte span. The leading word
maps EN, EU, DN, EM, ER, UL, IN and FD to bits 31 through 24. LEN and POS
are signed DINTs at byte offsets 4 and 8. The model reads the low 24 status
bits as zero and discards writes to them.
[Rockwell CONTROL layout reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm085_-en-p.pdf#page=34).

Copies accept whole CONTROL operands, selected array elements and records
inside qualified UDTs. A copy that starts at LEN or POS can continue into the
next record within the same base tag. A reached control instruction reads the
copied fields through its normal scan behavior. For example, an FFU after a
copy consumes the new LEN, POS and EU values from that scan. Omitted flags
use the same rules as TIMER and COUNTER.

## Operand selection

Numeric COP/CPS preflight validates declared types, reference shapes, destination
permissions and length syntax without reading saved numeric values, dynamic
indices or a saved Length tag. Length tags remain scalar SINT/INT/DINT; immediate
lengths remain integers in 0..100000. Literal index bounds and fully static
transfer-cap violations are still diagnosed before execution.
In ST loops, a transfer with an indirect start checks the limit when reached.
The live starting index can leave a shorter region than the structural
validation address.

False ladder rungs and prescan skip live operands. When reached, copies consume
the actual length and source/destination addresses, then apply the existing
clipped region and byte rules. A dynamic length or indirect alias/AOI start can
only determine actual transfer size at execution, including the 32768-byte cap.
Zero length validates both live addresses but reads no numeric values.

Full destination elements can be established from unknown values; partial
elements still need known bytes to preserve. Same-type copies propagate
logical unknowns. Mixed-type copies likewise mark a fully overwritten
destination element unknown when every incoming byte comes from an omitted
source value. If a destination element would combine known and unknown bytes,
or an omitted source would only partly overwrite it, the copy faults before
committing any writes.
Aliased and AOI InOut/local regions use the same rules. Copy faults and later
instruction faults restore earlier writes and AOI bindings within the advance;
completed prescan remains a separate lifecycle boundary. AOI argument binding
and copied inputs retain their separate contract.

Existing ST calls share this validation without new syntax. ST FOR destination
protection retains its existing conservative analysis and separate restrictions.
This changes operand selection, not transfer algorithms, numeric encodings,
aggregate layouts, synchronization or native fault/status/lifecycle claims.

## Floating-point bit patterns and rollback

Known REAL and LREAL byte copies preserve signed zeros,
infinities, and the sign and payload of quiet or signaling NaNs. This includes
partial destination writes, which use the existing bytes of the floating-point
destination. For example, copying UDINT `16#7F80_0001` into a REAL and back
yields the same signaling NaN bit pattern. The tag monitor displays NaN as
`NaN`. Payload bits can be inspected by copying the tag into an integer.

Each actual transferred byte consumes one advance-budget unit. Negative or
invalid lengths, unsupported references, unknown required bytes or budget
exhaustion fault transactionally. The whole advance
restores tags, time, scheduler state and preceding instruction effects. A false
ladder rung and ordinary prescan do not perform the copy.

Structured Text FOR validation accounts for every destination cell, including a
partially written cell. With a fixed length and fixed source and destination
addresses, typed indices such as `Dst[16#1U]` use the same clipped window as
`Dst[1]`. This allows a loop to read an untouched element in its bound.
With a fixed length and destination, an indirect source can shorten the copy.
Validation checks the maximum destination window for that length. Dynamic
lengths with fixed source and destination addresses are checked against the
shorter region and the 32768-byte limit. Indirect destinations use broader
protection. With a fixed destination and an indirect source, a tag-supplied
length protects the remaining destination cells up to the byte limit.
Literal zero has no write effect, and a reached copy still
validates its addresses.
When the destination can select a different parent record, including through
an alias, validation covers the enclosing parent array.

## Byte copy lab

FloatInput is copied to BitPattern and back to Roundtrip. IntegerInput is
reinterpreted as FloatOutput. Bytes[0..4] are copied into Packed using
CopyLength, demonstrating clipped transfers and preserved upper bytes. Further
copies expose the packet as DecodedBytes and UnpackedWords. EnableCopy skips the
group; FaultDivisor provides a late-fault rollback test.

The ST routine also calls a three-rung ladder routine, CopyIndexed. Its
IndexedCopy gate starts false, both indices are 99, and selected lengths/data
are unknown. Step once to observe dormant operands. Set CopyIndex=0,
OutputIndex=0, SelectedLength[0]=4 and SelectedSource[0]=16909060, enable
IndexedCopy and step again:

| Result | Value |
| --- | --- |
| SelectedBytes[0..3] | `4, 3, 2, 1` |
| SelectedRoundtrip[0] | `16909060` |
| CopyMatches | true |

Unused bytes and sibling results stay unknown. Disable IndexedCopy before
changing an index to 99 to retain outputs and clear CopyMatches. Re-enable at
that index to fault; correct it and retry. Unknown consumed length/source values
also fault without leaving earlier ST or ladder writes behind.

The public sample is synthetic. Software tests and live application checks are
separate from native Studio transfer and controller execution acceptance.
