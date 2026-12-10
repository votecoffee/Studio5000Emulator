# Aggregate FLL record fills

The v35 ControlLogix 5580 L81E–L85E ladder profile supports bounded FLL zero
fills of TIMER, COUNTER, CONTROL, STRING, PID and explicit nested qualified UDT records.
Zero values come from declared schemas, so omitted saved BOOLs become false
and REAL members become 0.0. Unknown values do not determine output types.
See [implementation](../source/logixlab/numeric_fill.py) and
[checks](../source/tests/test_aggregate_fill.py).

```text
FLL(0,Records[Start],Length);
```

Source can also be a scalar SINT/INT/DINT tag whose executed value is zero.
Length immediates accept decimal and grouped binary, octal and hexadecimal
DINT forms. Constant sources are allowed. The [all-ones form](#all-ones-record-fills) has a
narrower record profile. The [numeric record form](#unpadded-numeric-record-patterns)
accepts SINT, INT, DINT and REAL patterns for aligned numeric UDTs. Length is scalar SINT/INT/DINT or an
integer immediate in 0..100000.

## All-ones record fills

App `26.1112.192411` also supports `FLL(-1,Records[Start],Length)` for records
containing only signed/unsigned integers, BOOLs, their arrays, TIMER, COUNTER,
CONTROL and nested integral UDTs. Signed fields receive -1, unsigned fields their
maximum pattern and Boolean fields true. The source can be a scalar SINT/INT/DINT
tag holding -1. An unsuffixed DINT word such as `16#FFFF_FFFF` is equivalent
to the decimal -1. Existing zero fills also accept grouped zero words and retain
their broader record/string profile.

The logical integral profile covers integral and Boolean members. Its
unsupported literal patterns are rejected structurally. A dynamic source
is checked when consumed. Qualified ladder byte layouts decode each field
using its own type and range.
False calls and zero lengths retain their existing lazy source rules. A source
or length stored inside the destination is captured before writes. Clipping,
independent record storage, AOI bindings, scalar-work limits and rollback apply.
The fill changes represented data; it does not initialize private instruction
histories or qualify packed native layouts. Native partial effects remain open.

The source basis is installed v35 FLL help 14512, which describes unconverted
structure patterns, and the [Rockwell FLL reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html).

<a id="32-bit-record-patterns"></a>
<a id="unpadded-numeric-record-patterns"></a>

## Aligned numeric record patterns

Ladder FLL can repeat the bytes of a scalar SINT, INT, DINT or REAL
across whole explicit UDT records. The
[aligned numeric layout](clipped-fills.md#aligned-numeric-udt-base-tags)
supports 8-, 16-, 32- and 64-bit fields, including nested records and
one-dimensional member arrays. Field offsets include any padding so
each field receives the pattern bytes at its declared position.
Length counts elements of the starting structure. The resulting byte span
clips at the qualified base tag. Aliases can address that storage.
A standalone scalar UDT receives one record.

A REAL tag supplies its stored image, including infinity and NaN payloads
written by a byte copy. These patterns apply to whole records and fills
that reach later fields in an enclosing layout. REAL immediates still
require finite values.

`FLL(16#3F80_0000,Records[1],2)` writes pattern `0x3F800000` to each field in the
two reached records. Their REAL fields read as 1.0. Their DINT and UDINT fields
read as 1065353216. A DINT pattern of `16#1234_5678` contributes bytes
`78 56 34 12` in order. If the record starts with two SINT fields and an INT,
they receive `16#78`, `16#56` and `16#1234`. Dynamic lengths and sources
are captured before the first store. The
existing scalar-member budget and scan rollback apply.

### Starting at a nested record

A ladder fill starting at a whole structure member can pass the end of
that member or member array within the outermost qualified enclosing
layout. This can be a nested record inside a parent whose layout is
unavailable.
The requested span is Length times the starting record size, including
its padding. Alignment bytes consume part of the span. A final partial
field keeps its remaining bytes and needs those bytes to be known.
An omitted pattern sets fully covered fields unknown. If it reaches only
part of a field, the advance faults and rolls back. Logical fallback
fills still clip to the selected record or array.
[Rockwell FLL reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html).

### Ladder AOI Local and InOut patterns

Within a ladder Add-On Instruction, a qualified whole-record fill can
repeat the byte pattern into an AOI Local or a writable InOut record.
An InOut fill updates the caller's backing tag. A Local fill updates the
selected instance. Logical and byte-pattern fills clip at the storage bound
to the Local or InOut operand. A scalar binding to one array element fills
that record alone.
For example, a two-element Local array with a fill starting at element 1
receives one record even if the requested Length is larger.
[Rockwell Add-On Instructions reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm010_-en-p.pdf#page=9).

A fault later in the advance restores all affected records and parameter
bindings. This profile uses the existing ladder AOI execution and lifecycle
rules. Native controller execution remains unverified.

### Packed flags in whole-record patterns

A whole-record ladder fill can apply the source's byte pattern to an
explicit UDT containing numeric fields, scalar BOOLs, BOOL member arrays or
named BIT members backed by hidden signed or unsigned integer hosts. The model follows the
[packed byte positions used by COP/CPS](numeric-copies.md#packed-scalar-bool-fields-in-ladder).
For example, a DINT source with bytes `01 03 40 80` sets array flags
0, 8, 9, 22 and 31 in the first word of an aligned BOOL array. In a
33-element BOOL array, flag 32 receives bit 0 of the next word.

Length uses the starting record size, and the fill clips at the bound
base tag. Each filled record has its own storage.

### TIMER, COUNTER and CONTROL patterns

A whole-record ladder fill can repeat SINT, INT, DINT or REAL byte
images through selected TIMER, COUNTER and CONTROL records. The same layouts
work inside explicit UDTs whose other fields qualify for a whole-record
pattern. Each record uses its [modeled status word and two signed DINT fields](numeric-copies.md#ladder-timer-and-counter-byte-copies).

For example, `FLL(16#2501_0203,QueueControls[0],1)` writes `0x25010203` to LEN
and POS, and sets DN, UL and FD. The model writes represented flags and
discards the low 24 bits of the CONTROL status word.
[Rockwell CONTROL layout reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm085_-en-p.pdf#page=34).
The destination timer keeps its own elapsed-time history. Ordinary timer,
counter and queue instructions read the filled values when they next execute.

### Whole-string patterns

In ladder, a whole STRING or qualified custom string receives the repeated
source bytes in its DINT LEN and every SINT in DATA. This includes strings
inside a qualified UDT. Length uses the starting string record size, and the
fill clips at the qualified base tag. The layout includes
alignment bytes, which have no represented tag values.

`FLL(3,Labels[1],1)` sets LEN to 3 and the first four DATA bytes to
`03 00 00 00`, then repeats that byte pattern through the remaining DATA.
A later string instruction checks LEN against the string capacity. If a
pattern writes an oversized LEN, that value is still visible through the raw
tag fields. A string consumer can fault when it reaches the record, and an
uncleared fault rolls back the advance.

<a id="precise-udt-zero-fills"></a>

## Whole UDTs with time and date fields

App `26.1112.210459` extends zero FLL to explicit UDTs containing LREAL and
TIME32/TIME/LTIME/DT/LDT members, including nested arrays and records. FLL(0,...)
establishes floating zero for LREAL and exact integer zero ticks for time/date
members. It can initialize unknown members from the declared schema without
reading their saved values. Other records and unselected windows are retained.

In **Record lab**, disable CopyPart and SyncCopyPart, then enable ClearCopiedPart.
CopiedPart, including Position and Timestamp, becomes typed zero. Disable the
clear gate before resuming either copy. The existing ST call extension uses the
same schema and FOR-write protection; native FLL ST availability is unchanged.

A whole qualified ladder UDT can also receive the repeated byte image of a
scalar SINT, INT, DINT or REAL. The layout uses the
[same field widths and alignment as ladder COP and CPS](numeric-copies.md#time-and-date-fields-inside-ladder-udts).
For example, `FLL(5,Events[1],2)` places `0x0000000500000005` in aligned
eight-byte time or date fields in the selected records, in each field's
own tick unit. Length uses the starting record size and clips at the
qualified base tag.

Each decoded tick value must fit its declared type before any record is
stored. An all-ones pattern is valid for signed durations. It is outside
the range of DT and LDT, so reaching such a fill rolls back the advance.
An omitted source marks every represented field of the selected records
unknown. False calls and zero lengths keep their existing lazy source
behavior. The same v35 scalar operand types apply.
[Rockwell FLL reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html).
The [matching COP/CPS profile](aggregate-copies.md#precise-udt-fields)
preserves these fields without conversion.

## PID zero fills

App `26.1112.221244` extends zero FLL to logical PID records, including arrays,
selected/aliased elements, explicit nested UDTs and existing AOI local/InOut
bindings. CTL becomes DINT zero, and every modeled REAL field and DATA[17] element
becomes floating zero. Missing saved fields do not determine these types. Full
writes establish unknown records, and each filled element owns its own DATA array.

The existing structural/lazy operand checks, captured source/count/window,
logical clipping, scalar work limits, existing ST FOR protections and whole-advance
rollback apply. Zero length resolves the destination without consuming the source
value. Integer source tags must evaluate to zero on a data-moving call. An
all-ones pattern is excluded for PID and any UDT containing PID; other nonzero,
floating, wide or Boolean sources retain their existing exclusions. A constant
invalid pattern blocks preflight; dynamic unused sources remain lazy.

FLL does not clear private PID history directly. Zero CTL clears INI, so the next
PID invocation follows its ordinary initialization path. The zero record has no
valid scaling spans or positive UPD: configure it or load a valid
[PID preset](aggregate-copies.md#pid-records) before an enabled calculation.
Clearing a record is not a reset of unrelated CV tags or other loop instances.
Native packed layouts, internal-state reset, synchronization, math status and
partial-fault parity remain unqualified. Existing emulator ST FLL calls share the
model; this does not establish native ST instruction availability.

In **PID lab**, set Execute false, enable ClearLoop and Step. Loop's fields become
zero while CV retains its prior value. Clear ClearLoop, enable LoadTuning and
Execute, and Step to calculate CV=90 from the bundled preset. Clear LoadTuning
before the next step. ClearLoop precedes LoadTuning, so enabling both can also
clear and then restore the preset before PID runs. The clear gate defaults false.
FaultDivisor=0 rolls back the clear, preset load and loop calculation together.

The source basis is installed v35 FLL help 14512 and Rockwell's
[FLL reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html),
which describes zeroing structures. Typed logical records and the history policy
above define this emulator profile. See [focused cases](../source/tests/test_pid_fill.py).

## Record contents and selection

Supported explicit UDTs can contain BOOL, signed/unsigned integer, REAL, LREAL
and time/date members, their arrays, basic TIMER/COUNTER/CONTROL/string records and other
explicit basic UDTs. Explicit DINT LEN/SINT DATA user strings are included.
PID is included only in the zero profile above. Other operational records, AOI
instance aggregates and unresolved member schemas remain excluded. Schema nesting is limited to 32 levels.

Logical fills replace complete records, including all string DATA entries.
TIMER/COUNTER fields receive typed zero/false values. Top-level CONTROL retains
its existing logical-default FLL result; nested CONTROL members receive typed
zeros. This preserves the prior CONTROL contract. Each filled element owns its
own record storage. Unselected elements and surrounding members retain their
values, including unknowns.

Whole arrays and selected elements, row-major multidimensional traversal,
member regions, aliases and existing AOI local/InOut bindings use canonical
storage. Oversized lengths stop at the selected logical region for
[logical aggregate operations](clipped-aggregates.md). Aligned ladder fills
can follow the [qualified base-tag layout](#starting-at-a-nested-record).
Native packed layouts and partial effects remain unverified.

Structural preflight checks declared schemas, types, permissions, index grammar
and literal bounds without reading saved source/length values or dynamic indices.
Invalid static starting addresses remain blockers. False ladder rungs and
prescan skip the fill and its live operands. True calls capture the length,
complete destination window and source pattern before storing anything, including
when source or length aliases a field that the fill will clear.

Zero length resolves the live destination and skips the source value and its
live index. When a qualified ladder byte-pattern fill reaches a source cell
whose initial value was omitted from the export, every represented field in
the selected records becomes unknown. This includes each packed flag and
both LEN and DATA in strings. The records keep their declared shape, and a
later known fill can establish their values. The source address and length
must still resolve. Schema-based fills need a known source to select their
zero or all-ones pattern.

## Work limits and rollback

Each actual scalar member filled consumes one advance-budget unit.
An out-of-bounds ladder operand can [skip the fill after a fault clear](controller-handlers.md#recover-fll-clr-and-swpb-array-faults).
Uncleared faults, invalid regions or lengths, budget failure, unknown or
unsupported consumed sources and later instruction faults restore earlier
writes, AOI bindings, time and scheduling within the modeled advance. Completed prescan is a separate lifecycle boundary.

FLL changes represented tag data. It does not qualify native resets of private
instruction histories, operational state, packed ABIs, native partial effects,
fault continuation or full controller parity. Other controller profiles and
languages retain their previous behavior. [Numeric FLL](numeric-fill.md) keeps
its separate numeric-conversion rules. No new ST/FBD calls are added.

## Data lab

Choose **Data lab** and step once with FillAggregates false. Its aggregate
source, length and selected records remain unknown, and AggregateIndex=99 is
dormant. Set AggregateIndex=1, AggregateLength[0]=1 and AggregateSource[0]=0,
then enable FillAggregates and step:

| Destination | Result |
| --- | --- |
| ZeroRecords[1] | BOOL/BOOL-array members false, integer members zero, REAL 0.0, typed TIMER/COUNTER fields zero/false |
| ZeroTimers[1] | PRE/ACC zero and EN/TT/DN false |
| ZeroCounters[1] | PRE/ACC zero and CU/CD/DN/OV/UN false |
| ZeroStrings[1] | LEN zero and all 82 DATA entries zero |

ZeroRecords[0].Count=111 and ZeroRecords[2].Count=999 remain guards; untouched
timer/counter/string elements stay unknown. Disable FillAggregates before
changing AggregateIndex to 99 to retain results. Re-enable to observe a bounds
fault, correct the input and retry. An unknown consumed length faults
transactionally. An omitted source cell marks the selected fields unknown.
With the fill enabled, a source of 1 sets the selected
record's Count to 1 and the selected string's LEN to 1, with its first DATA
byte set to 1. See [DataLab.L5X](../source/samples/DataLab.L5X).

Installed Logix Designer v35 help 14512 provides the FLL operand and structure
fill reference. Declared-schema zeroing, logical boundaries and work/rollback
rules are explicit software-model policies; these tests do not establish native
Studio/controller equivalence.
