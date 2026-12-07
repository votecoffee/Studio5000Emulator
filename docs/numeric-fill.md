# Numeric file fill

The v35 ControlLogix 5580 ladder profile supports numeric FLL with scalar
SINT/INT/DINT/REAL sources and destinations of those types:

```text
FLL(Source,Destination,Length);
```

Length is a scalar SINT/INT/DINT tag or bounded DINT immediate, with an executed
value in 0..100000. Length immediates accept decimal and grouped binary, octal
and hexadecimal DINT forms. Sources also accept bounded DINT or finite REAL
immediates.
Unsuffixed binary, octal and hexadecimal source words accept grouped digits.
For example, `FLL(16#FFFF_FFFF,Values[0],3)` uses signed DINT -1.
The shorter word `16#FFFF` uses DINT 65535 before any destination conversion.
Whole numeric arrays or selected elements, aliases, member arrays and existing
AOI InOut/local bindings use canonical logical storage. BOOL, wide/unsigned and
aggregate sources are excluded from this numeric profile.

## Conversion

Integer narrowing preserves the low destination bits, including its signed
top bit. DINT 16#12345678 becomes SINT 120 or INT 22136; DINT 128 becomes SINT
-128. Widening sign-extends: SINT -1 becomes DINT -1. The source is sampled once
before stores, including when it overlaps the selected destination window.

Conversions between REAL and integer use finite float32. Integer results round to the nearest integer,
with ties going to even. In ladder FLL, a rounded DINT-range result fills a
SINT or INT window with its low destination bits. For example, REAL 127.5
rounds to 128 and fills SINT elements with -128. FLL leaves the rung's math
flags and the task's minor-fault flag intact. Rounded values outside DINT
range use the existing checked conversion. Integer-to-REAL conversion can
lose precision, as when DINT 16777217 becomes REAL 16777216.0.
[Rockwell FLL reference](https://www.rockwellautomation.com/en-dk/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html)

### Matching REAL source and destination

A REAL-to-REAL fill repeats the stored source pattern, preserving signed
zero, infinity and NaN payloads. If the export omitted the source value,
fully overwritten destination cells become unknown. This also applies to
qualified numeric UDT windows that start at a REAL field. A partial field
still requires its incoming bytes and the retained destination bytes.
REAL-to-integer fills still require a known finite source.

## Selection and lifecycle

Structural preflight checks types, shapes, permissions and immediate bounds
without consuming saved tag values or live indirect indices. False rungs and
prescan retain data and skip live source, length and destination-index values.
An executed call samples length and resolves the complete destination window,
then samples/converts the source once before filling. Thus source/length aliases
inside the destination do not change the operation midway through the fill.

Zero length validates the live destination reference but does not read the
source value or write anything. Unknown selected numeric elements can be
established by a full fill. When a selected SINT, INT or DINT source, or a
matching REAL source, is omitted, the fill writes unknown values to complete
destination elements. Indices and length must still resolve.
An out-of-bounds ladder operand can [skip the fill after a fault clear](controller-handlers.md#recover-fll-clr-and-swpb-array-faults).
Uncleared faults, required unknown values, invalid lengths, REAL range errors and
later faults roll back the complete advance, including AOI local/external
data and binding metadata.
Required copied AOI inputs are still consumed before the body, independently
of an FLL instruction's lazy reads.

The window traverses adjacent rows in row-major order. [Oversized requests
clip](clipped-fills.md) at the selected array or member boundary. Ladder fills in
a [SINT, INT, DINT or REAL member of an aligned numeric UDT](clipped-fills.md#aligned-numeric-udt-base-tags)
can reach later numeric fields of different widths, including nested records.
These spans can include [packed flags, strings and basic instruction records](clipped-fills.md#packed-fields-in-ladder-member-fills).
The fill repeats the selected member's converted pattern and preserves
untouched bytes in a final partial field. If the source is omitted and the
fill would only partly overwrite a field, the whole fill faults before stores.
Invalid starting indices still fault.
Native packed layouts, timing, partial effects and math status remain open.

Flat numeric arrays use a contiguous journaled write for the reached span,
including through an alias. An advance still reports each changed element
in index order and restores the span if a later instruction faults.

[Aggregate zero fills](aggregate-fill.md) have a separate declared-schema
profile. Other controller profiles and languages retain their earlier contracts.
The numeric conversion path does not enable general structure patterns, wide
types or FBD forms. The emulator's ST FLL extension uses clipped windows and
conservative FOR write effects, with checked REAL-to-integer conversion and
the same omitted-value behavior for whole elements.

## Data lab

Load **Data lab**, set FillNumeric true and step. With FillIndex=1 and
FillLength=3, ByteFill[1..3] become 120, WordFill[1..3] become 22136,
SignedFill[1..3] become -1 and RealFill[1..3] become 2. The first and last
elements are guards. Set FillReal to 32767.5 and step to fill RealFill[1..3]
with -32768.

Set FillNumeric false and an invalid FillIndex to retain the results without
consuming that index. Re-enable to see a modeled bounds fault, correct the
index and retry. Existing Data Lab copy, string and flow examples still run.

The source basis is installed v35 help 14512 and the published
[FLL reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html).
These software-model checks do not establish native controller or Studio
acceptance. See [implementation](../source/logixlab/numeric_fill.py).
