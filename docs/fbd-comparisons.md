# FBD comparisons and limit testing

EQU, NEQ, GRT, GEQ, LES, LEQ and LIM execute as FBD Blocks in the bounded v35
ControlLogix 5580 REAL profile. FBD_COMPARE and FBD_LIMIT have dedicated
logical models with BOOL results. Missing saved fields stay unknown; declaration
shapes do not replace exported omissions.

| Block | Logical record | REAL inputs | BOOL outputs |
| --- | --- | --- | --- |
| EQU / NEQ / GRT / GEQ / LES / LEQ | FBD_COMPARE | SourceA, SourceB | EnableOut, Dest |
| LIM | FBD_LIMIT | LowLimit, Test, HighLimit | EnableOut, Dest |

Both records also contain BOOL EnableIn. Binary comparisons use their named
relation over represented float32 inputs, without an equality tolerance. Signed
zero values compare equal. Rounding can make two supplied numbers represent the
same REAL value. The [tagless Function profile](function-blocks.md#tagless-function-lab)
supports the six binary relations and LIM on promoted numeric inputs.

Binary comparisons in both forms accept stored NaN and signed infinities.
A NaN on either side makes NEQ true and the other five relations false.
Signed infinities order below or above finite values. A binary comparison
Block can receive these values through a REAL wire or a numeric wire from
LREAL to its REAL input. [Rockwell FBD NEQ scan rules](https://www.rockwellautomation.com/en-ie/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/compare-instructions/not-equal-to--ne-.html)

LIM includes both boundaries. With LowLimit <= HighLimit, Dest is true when
LowLimit <= Test <= HighLimit. Reversed limits select the outside region:
Test >= LowLimit or Test <= HighLimit. Equal limits select their exact value.
Both the LIM block and LIM_F accept signed infinities as ordered values.
For example, negative and positive infinity as limits include every known
numeric value. A NaN on any of the three inputs yields false. On the block,
NaN also clears EnableOut, as specified in the installed v35 help. The next
enabled scan with ordered inputs recomputes both outputs.

Every required operand must be known, including the other inputs when one is
NaN. As with binary comparisons, the block accepts a stored exceptional value
through a REAL wire or from an LREAL wire to its REAL input. The tagless function
applies its normal input type selection. [Rockwell LIMIT reference](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/compare-instructions/limit--limit-.html)

Prescan retains comparison enables/Dest, following the installed v35 N/A tables.
Connected false EnableIn clears EnableOut and retains Dest; unwired EnableIn is
true. Skipped calls retain visible results. Direct Dest writes can survive a
disabled/skipped call and are replaced on the next enabled comparison. The new
blocks have no hidden state. Run entry preserves their represented fields while
existing selector/timer families apply their own lifecycle rules.

Dest and EnableOut can drive BOOL ORefs, selector controls, timer controls and
other qualified BOOL pins. Exact wire types remain required. Whole-advance
rollback includes comparison flags, earlier/later graph changes, downstream
selector/timer histories, time, trace and scheduling. Supported detached RLL
caller replacement preserves that state. The [FBD graph rules](function-blocks.md)
still apply.

Choose **FBD comparison lab** for `FBDCompareLab.L5X`: 33 roots, nine blocks,
29 drawing nodes and 41 wires. A/B feed all six relations. GRT drives a SEL
between OffValue 0 and OnValue 100. LIM tests A against LowLimit 0/HighLimit 10
and drives a 20 ms TONR. With initial A 6/B 2, SelectedValue is 100 and the
third 10 ms step reports TimerDone. BlockEnable gates all blocks; ExecuteGraph
skips the routine; ResetTimer resets the timer separately from comparison truth.
FaultDivisor zero demonstrates a late error; restore it to 1 to retry.

The graph inventory is 63 blocks: 23 shared ST-call names, 34 common RLL
names and six FBD-only forms. RLL remains 101 and ST calls
29. Later-version mnemonic aliases are not enabled by this v35 increment.
The 222-entry type catalog now has 54 dedicated bounded models and 168 entries
without one; this does not establish complete emulation of those types.

Schemas, BOOL pins and lifecycle tables were checked against installed v35 help
14588.htm, 14589.htm, 14596.htm, 14599.htm, 14604.htm, 14608.htm and 14610.htm,
with Rockwell's [general-instruction reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm003_-en-p.pdf)
as corroboration. Full native lifecycle/nonfinite/fault behavior, packed layouts,
Studio import/Verify and transfer/edit parity remain unqualified.
