# Indirect routine arguments

The v35 ControlLogix 5580 L81E–L85E profile supports runtime-selected caller
elements in JSR input arguments and return destinations. Existing ladder and
ST calls share the profile. See [implementation](../source/logixlab/calls.py)
and [checks](../source/tests/test_call_references.py).

```text
XIC(Enabled)JSR(DoubleValue,1,Inputs[InputIndex],Outputs[OutputIndex]);
```

Ladder and ST SBR destinations and RET sources also support indexed elements. Exact
parameter counts, declared types and array dimensions still match. Each
direction permits 40 parameters; JSR/FOR share the existing 25-level nesting
limit and execution budget. Main routines, recursion and AOI call restrictions
retain their existing checks.

## Typed numeric constants

App `26.1112.211906` adds decimal LINT (`L/l`), UDINT (`U/u`), ULINT
(`UL/ul/Ul/uL`) and finite floating LREAL (`L/l`) constants to JSR inputs and
RET return values in the v35 5580 software profile. Examples include
9007199254740993L, 4294967295U, 18446744073709551615UL and 1.0000000000000002L.
The matching SBR destination and JSR return tag must have the exact declared
type. No implicit promotion or narrowing is applied. Ranges are checked during
preflight even on an unreachable call. Unsuffixed inputs retain their existing
bounded DINT/float32 REAL rules.

Constants are read-only values, not output locations. SBR operands and JSR
return destinations still require writable tags. String and aggregate literals, wider FOR operands, other controller profiles and
JSR inside AOIs are outside this increment. Existing ST JSR/RET calls use the
same typed-value transfer rules. Literal values are captured with each resolved
call or return; later faults restore all formal/result writes and call state.

Load **Call lab** and enable TypedCallEnabled. TypedSigned, TypedUnsigned,
TypedLargest and TypedPrecise receive the four values above. The TypedConstants
routine also returns an unsigned and LREAL literal directly. LINT/ULINT values
appear as exact decimal text in transfer traces and API snapshots; LREAL stays
binary64. False calls retain prior values and skip live return indices.

The installed v35 JSR/SBR/RET reference (14612) lists wide numeric immediate
parameters for 5580 controllers. This is a bounded software implementation;
native literal encoding, fault/layout and Studio acceptance remain unverified.

### Grouped DINT parameters

JSR inputs and RET return values also accept grouped, unsuffixed binary,
octal and hexadecimal DINT immediates in ladder and ST. Short words are
zero-filled to 32 bits and then interpreted as signed values. For example,
`16#8000 0000` passes -2147483648 and `8#377 7777 7777` passes -1.
The receiving tag must be a DINT. The ladder viewer displays the decoded
value beside the original operand, and transfer traces record it as a
signed integer.

## Typed radix parameters

App `26.1113.063603` also accepts attached binary, octal and hexadecimal L/l, U/u
and UL/ul/Ul/uL constants with the same exact parameter-type contract. LINT
and ULINT patterns use 64 bits; UDINT uses 32. Short patterns zero-fill and the
LINT top bit represents a negative number. `16#FFFFFFFFL` is positive
4294967295; `16#FFFFFFFFFFFFFFFFL` is -1. Values above 2^53 stay exact.
Invalid digits, overwide patterns and type mismatches block false calls too.
These typed forms apply to immediate transfer operands in the qualified profile.
Native Studio import, numerical/fault and lifecycle parity remain unverified.

Call lab now supplies hexadecimal, octal and binary typed inputs and returns
a hexadecimal UDINT constant directly. TypedCallLateDivisor defaults to one;
zero demonstrates whole-advance rollback after transfer, then one retries.
JSR inputs and RET values retain exact types in existing ladder and ST calls.
SBR destinations and return addresses remain writable references. The viewer
shows constants at these source positions, while live trace samples retain
captured addresses and values.

## Selection and copied values

Structural JSR preflight checks reference grammar, declared shapes, permissions,
literal bounds and parameter compatibility without saved live caller indices.
False ladder rungs, skipped ST calls and prescan skip live caller addresses and
values. Prescan still visits reachable routines without parameter transfers.

Each executed call resolves its current input and return-destination addresses
before input copies or subroutine execution. All input values are then captured
before SBR writes any formal input. Return values go to those captured destination
elements even if SBR or the called logic changes an indexing tag. A later call
selects its addresses again.

This call-entry address policy is an explicit software model. Native address
sampling, task interruption and fault/partial-transfer parity remain unqualified.
It is not a native controller acceptance result.

New explicit indirect arguments select one complete element, including fully
selected multidimensional elements, numeric members and logical records. Dynamic
subarray/row arguments remain blocked; static whole arrays retain their existing
exact-dimension copy behavior. BOOL, numeric and matching logical-record values
use existing parameter types and copied storage. No numeric promotion, packed
ABI or private instruction-history transfer is inferred.

Known scalar inputs are required when copied. Logical records retain represented
unknown fields instead of inventing zeros. Full return writes can establish
unknown destinations. Stored copies own independent nested data. Aliases and
program-local references retain canonical storage and scope.

## Indexed ladder SBR and RET

A ladder callee can receive a value into one selected array element and
return a value from a different live selection.

```text
SBR(Work[InputSlot]);
RET(Work[ResultSlot]);
```

SBR resolves all of its destinations before the first input copy. An input
that overwrites a selector therefore affects later logic, with every
destination in that SBR already fixed. RET resolves and reads its own
operands before the first return write. Only the reached RET uses live
indices. Caller return destinations still come from JSR entry.

Preflight checks the declared shapes and permissions of all transfers.
Overlap checks for indexed operands, including indexes inside an alias,
use the actual locations at call entry for JSR and at transfer time for
SBR and RET. For example, two return destinations that alias different
elements of the same array can be used together. If their selectors resolve
to the same element, the scan rolls back. Fixed overlaps still block during
preflight. Bounds errors and required unknown values also roll back the scan.

### Indexed Structured Text SBR and RET

The v35 ControlLogix 5580 profile also supports runtime-selected callee elements
in Structured Text. An ST subroutine can declare `SBR(Work[InputSlot]);` and
return `RET(Work[ResultSlot]);` through the same transfer rules. Callee
selectors are evaluated when the transfer runs. Caller destinations remain
bound to the addresses selected at JSR entry. Only the reached RET reads its
source values, including when a branch returns early.

Rockwell documents the [Structured Text call and transfer forms](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/program-control-instructions/jump-to-subroutine--jsr---subroutine--sbr---and-re.html).
Native sampling of indirect ST operands remains unverified.

## Time and date tags

The emulator's v35 ControlLogix 5580 profile supports exact copies of
TIME32, TIME, LTIME, DT and LDT tags through ladder and Structured Text
JSR, SBR and RET. Each paired operand has the same declared type and
dimensions. Scalar tags, matching arrays, aliases and runtime-selected
elements use the existing address capture and copy rules.

Values retain their declared microsecond or nanosecond ticks. The ladder
monitor exposes these ticks as exact decimal text. A reached unknown scalar
faults and rolls back the advance. A complete return write can establish a
previously unknown destination.
Rockwell lists time and date parameter types in its
[Studio 5000 v38 instruction help](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/program-control-instructions/jump-to-subroutine--jsr---subroutine--sbr---and-re.html).
Native v35 acceptance remains unverified.

### Typed time and date literals

Ladder and ST JSR inputs and RET values can also use typed literals such
as `T32#-1ms_2us`, `T#1s_3us`, `LT#1ns`,
`DT#1970-01-01-05:30:00.000_001(UTC+05:30)`, and
`LDT#2020-10-25-11:05:20.123_456_789`. The paired tag has the exact
literal type. The emulator checks duration range, date validity and fractional
precision during preflight and resolves UTC offsets before copying exact ticks.
SBR and JSR return destinations require writable tags. A later fault restores
both formal and result values. The ladder monitor displays literal ticks as
exact decimal text. Native v35 literal acceptance remains unverified.

## Packed BOOL parameters

In the v35 ControlLogix 5580 profile, JSR inputs and return destinations,
SBR destinations and RET sources can use BOOL bits of signed SINT, INT and
DINT storage in ladder and Structured Text. For example,
`JSR(CopyReady,1,InputWord.4,OutputWord.[Slot]);` copies the selected input
bit and captures the return bit at call entry. SBR and RET select their own
elements when each transfer runs. Aliases to selected bits are supported.

Each write preserves the other bits in its backing integer. Two distinct bits
can be transferred in one instruction. A repeated destination or a destination
overlapping its whole backing word faults under the existing overlap checks.
The backing word must be known when a bit is read or written.

Rockwell documents [BOOL subroutine parameters](https://www.rockwellautomation.com/en-ie/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/program-control-instructions/jump-to-subroutine--jsr---subroutine--sbr---and-re.html).
Native acceptance and sampling of packed bit operands remain unverified.

## Guards and rollback

System selections, constant destinations and mismatched signatures remain
blocked. FOR has a [separate selection profile](ladder-loops.md#runtime-selected-operands).
Preflight blocks overlapping static selections and whole-tag overlaps.
For explicit indirect elements, JSR checks the actual caller destinations
before entering the routine. Two destinations can select distinct cells of
the same array. If both select the same cell, the scan rolls back before any
callee writes. Cross-parameter overlaps are also checked before each copy.

During whole-project ladder execution, an out-of-bounds array index at
call entry can [skip the JSR after a fault clear](controller-handlers.md#recover-a-jsr-argument-fault).
Uncleared faults, consumed unknown values, actual overlapping return
destinations, missing required returns and later execution failures
restore earlier transfers, data, time, scheduling and call-stack state
within the modeled advance. Completed prescan is a separate boundary. Other controller
profiles retain their static-argument behavior.

## Call lab

Choose **Call lab** and step once. IndirectCall and IndirectPairCall start false;
CallInputIndex and CallOutputIndex start at 99. Selected inputs and results are
unknown without blocking disabled calls.

Set both indices to 1, IndexedCallInputs[1]=7 and RedirectReturn=true. Enable
IndirectCall and step. DoubleSelected receives 7 and writes 14 to
IndexedCallResults[1], although its logic changes CallOutputIndex to 2 before
RET. Result index 2 remains unknown on that first call. Disable IndirectCall
before another step to hold this example, or leave it true to select index 2
on the next call. Disable RedirectReturn to stop changing the indexing tag.

For logical records, disable IndirectCall, set both indices to 1 and
IndexedPairInputs[1].A=23, then enable IndirectPairCall. EchoSelectedPair copies
the selected record: result A is 23 and omitted B stays unknown. Disable the
gate before changing the source to observe independent result storage. Bad
live indices or unknown consumed scalar inputs fault transactionally; correct
them and retry. See [CallLab.L5X](../source/samples/CallLab.L5X).

### Return two values to one array

In **Call lab**, set CallInputIndex to 0 and CallOutputIndex to 2. Leave the
other indirect calls disabled, enable SharedResultCall, and step. The callee
writes 17 to IndexedCallResults[0] and 29 to IndexedCallResults[2].
Set both indices to 2 and step to see the overlap error. The existing
results stay in place. Change CallOutputIndex to 1 and step again. The new
call writes 17 to IndexedCallResults[2] and 29 to IndexedCallResults[1].

Rockwell's [JSR/SBR/RET reference](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/program-control-instructions/jump-to-subroutine--jsr---subroutine--sbr---and-re.html)
describes copied parameters, matching types/dimensions and nesting limits.
The bounded indirect-reference and rollback policies above remain separate
from native Studio/controller equivalence.
