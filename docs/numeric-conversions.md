# Numeric conversions and byte ordering

The v35 ControlLogix 5580 software profile supports these forms:

```text
FRD(Source,Dest);                 // Ladder, 8/16/32/64-bit packed -> integer
TOD(Source,Dest);                 // Ladder, integer -> 8/16/32/64-bit packed
SWPB(Source,REVERSE,Dest);         // Ladder and ST, INT/DINT
SWPB(Source,WORD,Dest);
SWPB(Source,HIGHLOW,Dest);
```

In an [authored ladder AOI Prescan routine](controller-handlers.md#recover-a-nested-ladder-aoi-array-fault),
an omitted index in FRD, TOD or SWPB skips the rest of the AOI invocation
before the instruction writes its result. Earlier initialization survives.
At a resolved address FRD and TOD still require a source value, and SWPB can
pass an omitted source value through to the entire destination.

In ladder AOI Logic or EnableInFalse, a reached null InOut can raise
[Type 4 Code 95](controller-handlers.md#recover-a-null-aoi-inout-access)
before the result is written. A false rung skips the live operands.

## BCD conversions

FRD reads an 8/16/32/64-bit bit pattern and weights its 2/4/8/16 nibbles by decimal
powers. The installed v35 definition explicitly includes hex digits A–F: source
16#1234567E produces 12345684. A signed source is interpreted through its full
declared pattern; DINT -1 produces 166666665 and LINT -1 produces
16666666666666665. FRD does not reject nondecimal nibbles.

TOD packs nonnegative decimal values within the destination's digit capacity.
The exact input ranges are 0..99 for SINT/USINT, 0..9999 for INT/UINT,
0..99999999 for DINT/UDINT and 0..9999999999999999 for
LINT/ULINT. Signed destinations retain the packed bit pattern: in DINT, 80000000 produces
-2147483648, and 99999999 produces -1717986919 (16#99999999). FRD reverses this
packing for ordinary decimal digits. Neither conversion needs an initialized
destination value.

The qualified ladder combinations are:

| Instruction | Source | Destination |
| --- | --- | --- |
| FRD | Any of the eight integer tag types or bounded DINT/32-bit radix/decimal or radix L/U/UL immediate | Writable SINT/INT/DINT/LINT/USINT/UINT/UDINT/ULINT scalar |
| TOD | Any of the eight integer tag types or bounded DINT/32-bit radix/decimal or radix L/U/UL immediate | Writable SINT/INT/DINT/LINT/USINT/UINT/UDINT/ULINT scalar |

FRD decodes all nibbles of the declared source width, including signed DINT
sources and A-F digits. A DINT-range decoded value written to SINT or INT
retains the low destination bits. For example, 16#128 decodes to 128 and stores
-128 in SINT. Other destination conversions check the decoded value against
the destination range.

TOD consumes the integer decimal value directly, without a float32 conversion:
SINT 99 packs to DINT 16#99, INT 32767 packs to DINT 16#32767, and either
round-trips through FRD into its original signed type. [Array-index FRD/TOD](array-index-functions.md)
add a separate checked DINT expression profile; standalone BCD expressions
remain unqualified. FRD/TOD calls are unavailable in ST, matching the installed
v35 language list. Existing [FBD conversion records](fbd-conversions.md) retain
their separate DINT-only BCD contract; no new FBD forms are added here.

### Ladder saturation and status

For all integer destinations, a negative TOD input stores zero. A positive
input above 99,999,999 stores packed nines in byte, word and 32-bit
destinations. For LINT and ULINT, the threshold is 9,999,999,999,999,999.
These clamps set `S:V` and continue the rung. When the project enables
`ReportMinorOverflow`, the task also sees `S:MINOR`. `S:N` and `S:Z` describe
the stored value. A signed packed result can therefore set `S:N` even when the
source is positive. FRD also updates `S:N` and `S:Z` from its stored value.
It sets `S:V` when a SINT or INT result differs from the decoded integer
and raises `S:MINOR` if overflow reporting is enabled. This is the emulator's
application of the DINT-to-SINT/INT conversion rule to decoded values that
fit DINT. A value that fits its destination clears `S:V`. See the
[Rockwell conversion reference](https://www.rockwellautomation.com/en-ie/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/math-conversion-instructions/convert-to-bcd--to-bcd-.html)
[replacement guide](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm100_-en-p.pdf#page=168)
and [DINT narrowing rules](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/37-00/contents-ditamap/data-conversions.html).

The installed v35 TOD table specifies the byte and word clamp above the
32-bit threshold. Intermediate narrow input ranges, from 100 through
99,999,999 for byte destinations and 10,000 through 99,999,999 for word
destinations, use scan rollback. FRD range errors beyond the modeled SINT/INT
conversions also roll back. A later error rolls back a completed saturated
write. Native fault records and controller parity remain unverified.

## Exact 64-bit BCD

App `26.1103.082411` adds the wide/unsigned combinations above. A 64-bit packed
result holds sixteen decimal digits, including values beyond floating-point
precision. For example, 9007199254740993 packs as `16#9007199254740993`:
ULINT stores 10378291982571407763 and LINT stores -8068452091138143853. Either
packed type decodes back to the original decimal value. ULINT `16#FFFFFFFFFFFFFFFF`
decodes to 16666666666666665 by weighting its sixteen A-F-capable nibbles.

DINT/UDINT retain eight-nibble capacity even with a 64-bit decimal source.
See [Ladder saturation and status](#ladder-saturation-and-status) for
out-of-range inputs and signed destination narrowing. Both instructions take
integer operands.

Unsuffixed source immediates retain signed-DINT decimal or 32-bit radix bounds.
An unsuffixed literal is still a 32-bit pattern for FRD, even with a 64-bit result.
Aliases, selected array/UDT members, constant sources and supported AOI local/
InOut bindings retain structural preflight, lazy false/prescan reads, complete
unknown-result writes and whole-advance rollback. In-place conversions capture
the source before writing. FBD keeps the shared helpers' DINT defaults and gains
no wide form; ST FRD/TOD remain unavailable.

Enable `WideConversions` in **Conversion lab**. The default signed/unsigned
round trips yield 9007199254740993, `WideWeighted` yields 16666666666666665,
and `UnsignedPacked` yields 2576980377 (`16#99999999`). Set `WideDecimal` to
9999999999999999 to exercise full capacity. Raise it to 10000000000000000
to see both round trips clamp to 9999999999999999 and `WideOK` clear.
Wide watches use decimal text.

The 64-bit weighted-nibble software model extends the documented 32-bit formula
to sixteen nibbles using the listed LINT/ULINT operand types. Native calculation,
import, status, fault and lifecycle parity still need qualification.

## Byte and word packed BCD

App `26.1103.214730` adds SINT/USINT and INT/UINT packed operands, completing
all 64 integer source/destination type pairings for each ladder instruction.
FRD interprets exactly the declared pattern: SINT -1 weights FF and produces
165, INT -1 weights FFFF and produces 16665. A-F digits retain their weighted
values. A decoded 165 stores -91 in SINT and sets overflow. It fits USINT or
DINT and is stored as 165 with overflow clear.

TOD qualifies nonnegative inputs up to the packed destination's decimal capacity:
99 in a byte and 9999 in a word. Signed results preserve those packed bits:
99 becomes SINT -103 (99 hex), and 9999 becomes INT -26215 (9999 hex). FRD can
decode either signed pattern into a sufficiently large destination. In-place
round trips capture each source before writing. Each conversion remains exact
integer arithmetic, without float32 intermediates.

This extends the existing width-based software model. Installed v35 help 14674
and 14675 list the operand types; their native saturation/overflow behavior and
the FRD description's 32-bit formula do not establish narrow calculation parity.
The documented byte and word clamps follow the
[ladder saturation rules](#ladder-saturation-and-status). FRD range errors
outside the signed narrowing rule roll back the advance. Native result bits,
minor-fault records and partial effects remain unverified. FBD keeps the shared
helpers' DINT defaults, and ST FRD/TOD remain unavailable.

In **Conversion lab**, step with SmallBCD false; SmallBCDIndex=99 remains dormant.
Set SmallBCDIndex=1, enable SmallBCD and step. SmallBytePacked[1] becomes -103,
SmallByteUnsigned becomes 153, SmallWordSigned becomes -26215 and
SmallWordUnsigned becomes 39321. SmallDecoded holds [99,99,9999,9999]; byte-array
guards 11 and 77 remain. Set SmallDecimal=100 or SmallWordDecimal=10000 to observe
whole-advance rollback; correct the value and retry. Disable SmallBCD before
selecting an invalid index to retain the values. See
[byte/word tests](../source/tests/test_small_bcd.py).

## Typed source immediates

App `26.1105.073842` accepts decimal L/l (LINT), U/u (UDINT) and UL (ULINT,
case insensitive) constants in the ladder FRD and TOD source operands. FRD
uses the declared width. `FRD(-1L,Weighted)` produces 16666666666666665,
while `FRD(4294967295U,Weighted)` produces 166666665. TOD uses the numeric
value. `TOD(9007199254740993UL,Packed)` writes the exact pattern
`16#9007199254740993` to a ULINT destination.

Preflight checks the declared literal range. Reached instructions apply TOD's
destination capacity and FRD's destination conversion rules. False rungs skip live
indices, and full writes establish unknown elements. The literal profile is
extended by the [typed radix source profile](#typed-radix-bcd-sources) below.

Enable `ImmediateConversions` in **Conversion lab** and step. The
**TypedImmediateConversions** routine writes the packed pattern to
`ImmediatePacked[1]` and decodes it to `ImmediateDecoded`. Element 0 stays
unknown and element 2 retains 903. The same routine contrasts floating L/l
and unsuffixed inputs in [TRN](lreal-truncate.md). The operand references are
installed v35 help 14454, 14674 and 14675. Native acceptance remains open.

## Typed radix BCD sources

App `26.1113.004109` accepts attached binary/octal/hexadecimal L/l, U/u and
UL/ul/Ul/uL constants as ladder FRD/TOD sources. LINT/ULINT use 64-bit source
patterns and UDINT uses 32 bits. Short patterns zero-fill; signed LINT top-bit
interpretation follows the [radix source rules](radix-mov-literals.md#typed-radix-mov-sources).

FRD decodes the complete declared pattern, including weighted A-F nibbles.
`FRD(16#FFFF_FFFFU,Result)` yields 166666665, while a full 64-bit all-ones L or
UL yields 16666666666666665. TOD uses the numeric value. Into a LINT or ULINT
destination, an all-ones L source stores zero because its value is -1, while
the same pattern as a UL source stores sixteen packed nines.
`TOD(16#0020000000000001UL,Packed)` preserves 9007199254740993 exactly and
packs `16#9007199254740993` without floating math.

The destination type determines TOD's decimal capacity and how the packed bits
are interpreted. FRD uses the same destination rules for tags and constants.
Overwide or invalid source words block false rungs. False/prescan skip live indices/data; full writes establish unknown
results. Aliases, selected elements, AOI bindings, source capture and whole-advance
rollback retain existing behavior. SWPB, BCD expressions/index/file consumers,
ST calls, FBD defaults and general literal parsing are not extended. The viewer
preserves exact declared source values only in qualified operand contexts.
Native typed-radix import, numerical/status/fault and lifecycle parity remain
unverified.

Enable ImmediateConversions in **Conversion lab**. The existing exact round trip
now uses a hexadecimal UL input, and ImmediateWeighted uses an octal signed
all-ones source. ImmediateRadixDecoded is 9007199254740993; ImmediateWeightedDword
is 166666665. A binary source packs 99 into ImmediateBytePacked (153), then
decodes to ImmediateByteDecoded (99). Set ImmediateLateDivisor to zero for
rollback after every conversion; restore one to retry. Existing indexed guards
and REAL/LREAL truncation examples retain their behavior.

### Grouped DINT source words

In the v35 ControlLogix 5580 ladder profile, unsuffixed binary, octal and
hexadecimal words in FRD and TOD accept spaces between digit groups. Short
words zero-fill to 32 bits. An unsuffixed word with bit 31 set has a
negative DINT value. [Rockwell immediate values](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/37-00/contents-ditamap/immediate-values.html)

`FRD(16#FFFF FFFF,Result)` decodes the eight nibbles and yields 166666665.
`TOD(16#FFFF FFFF,Packed)` uses the DINT value -1 and applies the
negative-input clamp to zero. An attached `U` suffix makes the same word
a UDINT value of 4294967295. The ladder monitor preserves the authored
grouping and displays the immediate's numeric value.

False and prescan paths skip live destination indices. Enabled calls still
validate the selected destination and apply the existing result and status
rules. Native instruction acceptance remains unverified.

## Byte orders

SWPB sources require INT or DINT tags. INT destinations may be INT or DINT;
DINT sources require DINT destinations. Source immediates and other types are
unsupported. Each selector swaps an INT's two bytes and sign-extends the swapped
INT result when stored in DINT. For a DINT, the selectors give these patterns:

| Selector | Input 16#12345678 | Result |
| --- | --- | --- |
| REVERSE | ABCD | 16#78563412 (DCBA) |
| WORD | ABCD | 16#56781234 (CDAB) |
| HIGHLOW | ABCD | 16#34127856 (BADC) |

Selectors are literal enum names, case-insensitive; use HIGHLOW without a slash.
In-place swapping captures the source before writing. In ladder and ST, an
omitted source value writes an unknown value to the selected destination for all
three selectors, including INT-to-DINT sign extension. Other array elements and
UDT members retain their values. Scalar array, indirect-index, UDT member, alias
and supported AOI bindings use the same rules.
ST FOR validation includes SWPB destination writes in bound/step protection.

## Operand selection

Preflight checks declared scalar types/shapes, index grammar, destination
permissions, immediate bounds and SWPB selectors without evaluating saved dynamic
indices or reading tag values. False ladder rungs and prescan skip live operands.
An unknown or out-of-range saved dynamic index can remain until an enabled call
reaches it. Nonnegative literal indices retain their bounds checks. Missing
references, invalid grammar/types/shapes, read-only destinations, excluded
immediates and invalid selectors remain blocked, including on false rungs.

Enabled calls check actual source and destination indices. FRD and TOD require
known source data. Full result writes can populate previously unknown selected
elements or members while preserving unwritten siblings. Existing aliases, UDT
members and AOI local/InOut bindings follow the same rules. A handler can clear a reached array
subscript fault in [FRD or TOD](controller-handlers.md#recover-bcd-size-and-truncation-array-faults)
or [SWPB](controller-handlers.md#recover-fll-clr-and-swpb-array-faults) during
a whole-project ladder scan and skip the result write.
Uncleared bounds faults, required unknown values, range errors and later faults
roll back the entire advance and existing AOI bindings, including SWPB writes from
omitted sources. Preflight restores its prior structural context after success and
errors. FRD/TOD remain unavailable as ST calls.

## Scans and demo

Prescan and false ladder rungs retain destination data. A true rung or executed
ST call updates once per execution. Unknown required values, uncleared bounds
faults and later faults retain whole-advance data/time/scheduler rollback. Native status/fault
parity and other controller profiles remain unfinished.

Choose **Conversion lab** and **Step scan**. Inspect Decimal/Packed/Decoded,
Weighted, Reverse/Words/HighLow, and the sign-extended INT result. A called ST
routine swaps two INT array elements into DINTs, retaining a guard element of
999. Disable Enable to retain the ladder results while the ST routine continues.
ByteDecimal/BytePacked/ByteDecoded and WordDecimal/WordPacked/WordDecoded
add narrow round trips; NarrowOK checks them. RawByteBCD separately decodes
into RawByteDecoded. Set RawByteBCD to 296 (16#128) to see the SINT result
wrap to -128 while the scan continues. Set it to 295 (16#127) to see 127.
False Enable retains ladder results while the called ST routine still runs.
The separate `IndexedConversions` section starts disabled with `ConversionIndex`
99 and unknown result arrays. Set the index to 0, then enable the gate:
`IndexedDecimal[0]` 1234 produces `IndexedPacked[0]` 4660 (16#1234),
`IndexedDecoded[0]` 1234 and `IndexedSwapped[0]` 305397760 (16#12340000).
Unwritten siblings remain unknown. Index 2 demonstrates 80000000 packing into
signed DINT -2147483648 and decoding back; its WORD byte swap is 32768. Invalid
enabled indices fault and roll back; correct them and retry.

See [ConversionLab.L5X](../source/samples/ConversionLab.L5X) and
[implementation](../source/logixlab/numeric_conversions.py).

The baseline was checked against installed v35 help 14674 (TOD), 14675 (FRD)
and 14686 (SWPB). The published Rockwell
[SWPB reference](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/move-logical-instructions/swap-byte--swpb-.html)
provides context for later releases. Software checks do not establish native
controller or Studio acceptance.

[BCD CPT expressions](cpt-bcd.md) now have a separate v35 5580 narrow-integer
profile. CPT parser opt-in keeps other expression consumers and wider/REAL forms
separate; array-index functions retain their existing conversion rules.

[BCD CMP expressions](cmp-bcd.md) now add scoped FRD/TOD conversion
operators to integer relations and Boolean composition. File/ST expressions,
floating/wide mixtures and native parity retain separate requirements.

[BCD file expressions](file-bcd.md) now qualify FRD/TOD in narrow FAL/FSC
operands for existing ALL/numeric/INC modes. Conversion and progress/rollback
rules are explicit; wider types, ST and native parity remain separate.
