# Array size and truncation

The v35 ControlLogix 5580 software profile adds these common ladder forms:

```text
SIZE(Grid[0,0],1,Columns);
SIZE(Message,0,Capacity);
SIZE(Message.DATA[0],0,Capacity);
TRN(RealValue,WholeValue);
```

SIZE reads the dimensions of the closest logical array, including member arrays
and string DATA storage. Selected elements retain that array's declared rank and
dimensions; leaf values and string LEN are not consumed. One to three dimensions,
aliases and existing AOI InOut/local bindings are supported. Results can be
SINT, INT, DINT or REAL in ladder and ST. SIZE returns logical element counts.

In an [authored ladder AOI Prescan routine](controller-handlers.md#recover-a-nested-ladder-aoi-array-fault),
an omitted source, dimension or destination index in SIZE, or an omitted
source or destination index in TRN, skips the rest of the AOI invocation.
Earlier initialization survives. A required value at a resolved address and
an invalid SIZE dimension still roll back prescan.

## Narrow SIZE destinations

SIZE converts its DINT count to the destination type. SINT and INT keep the low
8 or 16 bits and interpret them as signed. A dimension of 128 stores -128 in
SINT, and a dimension of 32769 stores -32767 in INT. DINT and REAL use the full
count, with the usual float32 rounding for REAL. SIZE preserves existing math
status flags, including `S:V` and `S:MINOR`.
[Rockwell SIZE reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/size-in-elements-size.html)
[Rockwell data conversion rules](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/37-00/contents-ditamap/data-conversions.html)

## Direct string capacity

As of `26.1119.165909`, a scalar STRING or supported user-defined string can
be passed directly to SIZE with dimension 0. The result is the declared
capacity, even if LEN and every DATA byte are unknown. This also works through
an alias or a string member in a selected UDT. The selected member's address
must be valid when the instruction executes.

A string array and its directly selected elements keep their existing array
dimensions. For example, SIZE on either `Labels` or `Labels[1]` returns 2 for a
two-element string array. Use `Labels[1].DATA` to obtain that element's string
capacity. In an AOI, SIZE starts at the bound parameter's storage. A scalar
InOut bound to `Labels[1]` reports the string capacity within the AOI. An array
InOut reports the actual dimensions of its bound array. The v35 examples
use explicit DATA operands. Native verification of the emulator's direct
scalar form remains open.

The documented dimension operand is an immediate 0, 1 or 2. Ladder and ST can
express it as a grouped unsuffixed binary, octal or hexadecimal DINT word,
such as `SIZE(Grid,16#0000 0001,Columns)`. Values must select a declared dimension.
The ladder monitor shows the decoded dimension. The existing emulator
extension accepting a SINT/INT/DINT dimension tag remains available, with rank and
range checked when executed. This extension is not claimed as native syntax.

## Ladder TRN

TRN truncates toward zero at the stored REAL or LREAL precision. It can write
SINT, INT, DINT, LINT, USINT, UINT, UDINT, ULINT, REAL and LREAL.
Floating results preserve signed zero. NaN and infinity in source
tags are supported for floating and signed integer results. Bounded DINT
and finite REAL immediates use float32. A finite floating L/l constant uses
binary64. See [LREAL truncation](lreal-truncate.md) for destination examples.
ST uses the TRUNC expression separately.

<a id="real-trn-into-sint-or-int"></a>

### REAL and LREAL TRN into SINT or INT

TRN discards the fractional part of a REAL or LREAL operand before converting
the whole result. If that result fits DINT, SINT and INT store its low bits. For
example, TRN of 127.9 to SINT stores 127 with `S:V` clear. TRN of 128.9 to
the same destination stores -128, sets `S:V`, and continues the rung.
`S:N` and `S:Z` reflect the stored value. If `ReportMinorOverflow` is
enabled, narrowing also sets the task's `S:MINOR` flag.

For LREAL sources this uses the truncated binary64 value. For example,
TRN of the constant 16777217.875L to SINT stores 1. A REAL source first
represents the value as 16777218 and stores 2. Results outside DINT range
and other destination types use checked conversion. Native parity remains open.
[Rockwell truncation reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/math-conversion-instructions/truncate--trn-.html)

Preflight checks types, shape and permissions without consuming saved scalar
values or live indices. False rungs and ordinary prescan retain outputs. Executed
full writes can establish unknown destination values. A handler can
[clear a reached array subscript fault](controller-handlers.md#recover-bcd-size-and-truncation-array-faults)
during a whole-project ladder scan and skip the result write. Reached unknown
sources, uncleared faults, excluded ranges and later failures roll back the
complete advance.

Choose **Data lab**, enable `InspectData`, and inspect `SizeResult`,
`StringCapacity`, `TruncatedWide` and `TruncatedUnsigned`. The API report exposes
the profile under `size_truncate`.

The source basis is the installed Studio 5000 v35 instruction help, **Size In
Elements (SIZE)** (14517) and **Truncate (TRN)** (14671). Focused software tests
and HTTP checks do not establish native controller equivalence. Native overflow
values, math status, fault classification and lifecycle parity remain unqualified.
