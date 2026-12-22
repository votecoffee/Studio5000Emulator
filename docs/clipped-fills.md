# Clipped numeric fills

App `26.1103.201221` lets numeric FLL requests stop at the end of the selected
logical array/member or scalar in the v35 L81E–L85E software profile.

```text
FLL(Source,Values[3],100000);
```

For a five-element Values array, this fills elements 3 and 4. Earlier elements
stay unchanged. A scalar destination receives one value even if the requested
length is larger. Whole-array starts and fully selected one/two/three-dimensional
starts use row-major order. Member arrays use their own boundary outside the
ladder base-tag profile below.

<a id="flat-dint-base-tags"></a>
<a id="32-bit-udt-base-tags"></a>
<a id="unpadded-numeric-udt-base-tags"></a>

## Aligned numeric UDT base tags

In v35 ControlLogix 5580 ladder, a fill can start at a SINT, INT, DINT or REAL
member of an explicit numeric UDT with a supported layout.
It can reach later fields of any supported numeric width. The model supports
eight levels of nested records, one-dimensional member arrays and up to three
dimensions on the base-tag array. FLL follows declaration order for members
and row-major order for arrays. It stops at the end of the resolved base tag.
An alias uses its backing tag.

The model converts the source to the selected member's type once and repeats
that byte pattern. Length times the starting member's width determines the
requested byte count. For example, starting at a REAL member with source 1
writes 1.0 there and writes 1065353216 to a following DINT reached by the
fill. Alignment padding counts toward the byte limit and shifts where
the pattern reaches the next field. Padding has no tag value. A fill
starting at a SINT can end partway into a following INT, which keeps its
high byte. Partially filled fields need known prior bytes.

For example, a SINT[3] member at a four-byte boundary has one byte of
trailing padding. If a SINT guard follows it, a fill of length 2 starting
in the last array element reaches that element and the padding. Length 3
reaches the guard as well. When a record ends in padding, a fill must
cross those bytes before it reaches the next record in an array.

In a record with `Head`, `Values[3]` and `Tail`, `FLL(7,Packet.Values[1],3)`
writes `Values[1]`, `Values[2]` and `Tail`. For a record array,
`FLL(7,Packets[1].Tail,3)` reaches `Packets[2].Head` and
`Packets[2].Values[0]` when element 2 exists. In a two-by-three array,
`FLL(7,Packets[0,2].Tail,3)` similarly reaches `Packets[1,0].Head` and that
record's first value. An instruction starting at `Packet.Rows[i].Tail`
can continue into the next nested row or the following enclosing member. The
start may use a live index.

The model uses the base-tag limit and array memory order from installed v35
help topics 14512 and 14461 and the [Rockwell UDT alignment rules](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=62).
If the base layout is unavailable, a numeric member can start at the
outermost supported nested layout inside the binding. The fill may
continue into later rows in that array and stops at its end. An operand
with no supported enclosing layout uses the logical member boundary.
The emulator's ST extension uses that logical boundary. Native controller
execution and partial effects remain unverified.

### Ladder AOI member fills

A ladder AOI can start a numeric fill at a member of a qualified Local or
writable InOut record. The byte span stops at the end of the Local or the
resolved InOut argument. For example, if an InOut is bound to
`Envelope.Rows`, a fill starting at `Rows[1].Count` inside the AOI can reach
later records in that array. Fields of `Envelope` outside the bound argument
keep their values. Local fills use only the selected instance's Local tag.
[Rockwell Add-On Instructions reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm010_-en-p.pdf#page=9).

## Packed fields in ladder member fills

A fill starting at a qualified SINT, INT, DINT or REAL member can also
reach packed scalar BOOL fields, BOOL arrays and named BIT hosts. It uses
the byte positions described in [Numeric COP/CPS byte copies](numeric-copies.md#packed-scalar-bool-fields-in-ladder).
For example, a fill starting at the DINT before a packed BOOL array uses
the same converted DINT pattern for both the initial member and the words
holding the flags. The fill writes only flags in bytes it reaches.

The same spans can include string LEN and backing DATA, plus modeled TIMER,
COUNTER and CONTROL fields. A SINT start at the last DATA element of a
string can fill that byte, cross alignment padding and update part of the
next numeric field. The untouched bytes of that field must be known.
String operations check LEN when they consume the string. A fill that
starts at a numeric member still counts Length in units of that member.
Whole-record FLL uses the [separate aggregate rules](aggregate-fill.md).

## Time and date fields in ladder member fills

A ladder FLL starting at a qualified numeric member can reach TIME32,
TIME, LTIME, DT and LDT fields later in the base tag. The repeated pattern
uses the [same widths and alignment as ladder COP and CPS](numeric-copies.md#time-and-date-fields-inside-ladder-udts).
For example, `FLL(5,Events[1].Header,10)` starts at a DINT and writes ten
four-byte words. An aligned eight-byte time field within the span receives
`0x0000000500000005` in its declared tick unit.

A partial field retains the bytes outside the fill and requires those
bytes to be known. An omitted source leaves complete covered fields
unknown. A partial field with omitted bytes or a decoded value outside
its time or date range faults and rolls back the advance. This profile
starts at a numeric member and uses the v35 scalar source and destination
operand types. Native time and date fill behavior remains unverified.
[Rockwell FLL reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html).

## Operands and capture

Source/destination types remain SINT, INT, DINT and REAL. The installed
v35 FLL table does not qualify wide/unsigned operands. Length remains a scalar
SINT/INT/DINT or bounded DINT immediate with runtime value 0..100000. Negative,
unknown or larger values fault; the simulator limit is not removed by clipping.
Invalid starting indices still fault, including with length zero.

An executed fill samples length, selects the complete clipped window, then
samples/converts the source once before any stores. A source or length inside
the destination cannot change that window midway through filling. The window
uses the [numeric FLL conversion rules](numeric-fill.md#conversion).
Complete writes can populate previously unknown destinations. An omitted
integer source or matching REAL source can make each fully reached field
unknown. A partial field needs known incoming and retained bytes.
Zero length validates the destination and skips the source.
False/prescan paths retain their existing lazy operand rules.

Existing aliases and RLL AOI InOut/local arrays share clipping. Uncleared
bounds faults, conversion errors and later faults restore values, bindings,
time, traces and scheduler state for the complete advance. [Aggregate zero fills](clipped-aggregates.md) also clip to the selected logical
region, using declared records and their separate scalar-member work budget.

## Existing emulator ST extension

The emulator's ST FLL extension uses the same clipped window rules and checks
that rounded REAL values fit the destination.

ST FOR validation now protects the complete clipped numeric window. A static
start and literal count identify exact cells, including through alias chains
with fixed subscripts, including aliases to module-style tags such as
`Local:2:O`. The `Program:` qualifier is case-insensitive. Dynamic lengths and
indirect selections, including
indirect aliases, conservatively cover the member and enclosing parent
arrays. This can reject some disjoint live selections. Literal zero has an empty
write effect, while runtime destination validation remains required. Other
instruction types and native loop timing remain separate.

## Data lab

ClipNumeric is disabled initially, with ClipIndex=99 and ClipLength=100000.
Set ClipIndex to 3 and enable ClipNumeric, then Step. ClipValues changes from
[11,22,33,44,55] to [11,22,33,120,120]; ClipScalar becomes 22136 after the same
DINT source converts to INT. The source is 16#12345678.

Set ClipIndex=1 and ClipSource=-1 and Step again: elements 1..4 and ClipScalar
become -1, while element 0 remains 11. Disabling ClipNumeric skips invalid live
indices. ClipLength=100001 still produces an explicit simulator limit fault.

The baseline is installed v35 help 14512 and Rockwell's
[FLL reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html).
The numeric conversion, logical clipping boundary and ST write-effect checks
are bounded software behavior; native controller equivalence remains unverified.
