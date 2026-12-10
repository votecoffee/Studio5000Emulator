# Masked moves and bit fields

LogixLab models the v35 ladder forms `MVM(Source,Mask,Dest)` and
`BTD(Source,SourceBit,Dest,DestBit,Length)` for SINT, INT and DINT scalar operands.
They execute on true rungs and retain destinations on false rungs and during
ordinary controller prescan.
The implementation is in [bit_transfer.py](../source/logixlab/bit_transfer.py).

## Supported forms

MVM selects source bits with the mask and preserves destination bits elsewhere.
Each signed operand is interpreted at its declared width before zero extension;
for example, a SINT mask of -1 selects only eight bits of a DINT destination.
Result bits are stored at the destination width, including its signed top bit.
High bits outside that width are discarded; native overflow/status reporting
is not modeled.

BTD takes immediate integer positions within each declared operand's width and
an immediate length of 1..32. Source bits above its width contribute zero.
Destination bits outside the selected field are preserved; excess bits are
discarded within that scalar and never spill into the next array element.
Overlapping moves use the source value before the write.

Source and mask immediates accept signed DINT decimal values or nonnegative
32-bit `2#`, `8#` and `16#` patterns. Tags can address ordinary scalars, array
elements, UDT members, aliases and supported AOI parameter/InOut bindings.
Indirect array subscripts follow the existing bounded reference rules.

On v35 ControlLogix 5580, MVM and BTD accept space-grouped DINT radix words
in the source, MVM mask and BTD position/length operands. A word such as
`16#FFFF FFFF` selects all 32 bits as an MVM mask. BTD positions and length
must still fit their respective integer ranges. The monitor shows the exact
operand text and its decoded DINT value. See installed v35 help topic 14454
and Rockwell's [immediate value reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/immediate-values.html).

Types and shapes are checked before execution. BOOL/bit references, REAL, wide
and unsigned types, whole aggregates and read-only destinations are blocked.
BTD positions and length cannot be tag operands. MVM/BTD calls remain blocked
in ST. Their distinct [ST/FBD MVMT/BTDT families](target-bit-moves.md) have
separate bounded support and operand/lifecycle contracts.

## Operand selection

For the v35 ControlLogix 5580 (L81E–L85E) profile, preflight checks declared
scalar types/shapes, index grammar, destination permissions, immediates and BTD
field bounds without evaluating saved dynamic indices or reading operand values.
False rungs and ordinary prescan skip live operands. Unknown or out-of-range saved dynamic
indices can remain until an enabled transfer reaches them. Nonnegative literal
indices still undergo bounds checks. Invalid declarations, references, grammar,
field specifications and read-only targets remain blocked, including while false.

On a true rung in an [authored ladder AOI Prescan routine](controller-handlers.md#recover-a-nested-ladder-aoi-array-fault),
an omitted source, mask or destination index skips the rest of the AOI invocation
before the transfer writes its destination. Earlier initialization is retained.

A reached null AOI InOut in `MVM` or `BTD` can raise
[Type 4 Code 95](controller-handlers.md#recover-a-null-aoi-inout-access) before
the destination changes. The Program fault handler can clear it.

Enabled transfers retain their existing runtime address checks for source, mask
and destination, before any zero-mask value optimization. A zero MVM mask skips
source/old-destination **values** after their addresses are valid. It does not
permit invalid or unknown indices. When a nonzero MVM mask selects only bits
above the declared source width, v35 5580 writes zero to those destination bits
without requiring the source value. Partial writes require preserved destination
bits to be known; full writes need no old destination value. These rules apply to
existing aliases, selected array elements, UDT members and AOI local/InOut bindings.
The structural context is restored after success and validation errors; other
controller profiles retain their prior validation path.

## Unknown values and faults

A partial write requires the preserved destination bits to be known. A full
replacement can establish an unknown destination, and a zero MVM mask is a
no-op.

In the v35 5580 model, an omitted source makes the entire destination unknown
when every destination bit is copied from that source. For example,
`BTD(Input,8,Result,0,16)` can copy an omitted DINT field to an INT result.
An omitted source combined with preserved or zero-filled bits still causes a
scan rollback whenever the result depends on those bits. The rollback restores
earlier changes, task scheduling and AOI bindings. These omitted-value rules
describe emulator behavior.

### Moves that preserve the destination

In the v35 5580 model, MVM preserves an omitted value when the source and
destination resolve to the same cell, even with an omitted mask. BTD does
the same when the source and destination bit offsets also match. For
example, `BTD(FirstWord,4,Words[Index],4,8)` can continue if `FirstWord` and
`Words[Index]` refer to the same omitted word.

For distinct cells, an omitted MVM mask can still leave the destination
intact if source and destination agree in every bit the mask could select.
For example, a SINT mask can only select the low eight bits of a DINT
destination. Known source bits are zero-extended for this check. If a
selectable bit could change, the mask value is required.

Enabled moves still validate live indices, scalar types and destination write
permission. Shifting an omitted field to a different bit position still
requires its value.

## Bit Lab

Open **Bit lab** in the webpage and choose **Step scan**. The authored
[BitLab.L5X](../source/samples/BitLab.L5X) packs a signed byte and word, extracts
fields, preserves a status word, moves overlapping bits and drops destination
excess. `MixedMask` and `LowWord` use grouped radix operands. Its first scan produces:

| Tag | Expected value | Bit pattern |
| --- | --- | --- |
| Status | 305397930 | `123400AA` |
| Packed | -305397590 | `EDCC00AA` |
| LowWord | 170 | `00AA` |
| HighByte | -19 | `ED` |
| MixedMask | -171 | `FFFFFF55` |
| Overlap | 9028 | `00002344` |
| Truncated | -15150 | `C4D2` |
| BitOK | true | — |

Enable the separate `IndexedTransfers` section after setting `TransferIndex`
to 0. Its saved index starts at 99 while disabled, and result arrays start
unknown. Input 305419896 (`12345678`) establishes `TransferMoved[0]` 305419896
and the extracted INT `TransferBits[0]` 13398 (`3456`), retaining unknown siblings.
An enabled invalid index faults and rolls back; select a valid index and retry.

The scope follows installed Logix Designer v35 help topics 14691 (MVM) and
14677 (BTD). Rockwell's published [MVM reference](https://www.rockwellautomation.com/en-in/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/move-logical-instructions/masked-move--mvm-.html)
and [BTD reference](https://www.rockwellautomation.com/en-pl/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/move-logical-instructions/bit-field-distribute--btd-.html)
also describe these bit-selection rules. Later documentation does not extend
the emulator's v35 type/profile claims. Software tests and the sample do not
establish native controller or Studio instruction acceptance.
