# FBD arithmetic

ADD, SUB, MUL, DIV, ABS and NEG execute as FBD Blocks over finite REAL values in
the bounded v35 ControlLogix 5580 graph. Two logical records now have dedicated
models: FBD_MATH and FBD_MATH_ADVANCED. Their represented fields are typed;
saved omissions remain unknown instead of inheriting declaration defaults.

| Block | Logical record | REAL inputs | REAL output |
| --- | --- | --- | --- |
| ADD / SUB / MUL / DIV | FBD_MATH | SourceA, SourceB | Dest |
| ABS / NEG | FBD_MATH_ADVANCED | Source | Dest |

Both records also contain BOOL EnableIn and EnableOut. Binary arithmetic uses
SourceA then SourceB; ABS takes magnitude and NEG changes sign. Inputs and each
block result round to float32; operations use host-double intermediates. Thus
connected blocks receive the represented rounded result of the preceding block.
Known finite values are required. Every consumed operand is read, including a
multiplier paired with zero. These blocks have no hidden history.

Prescan performs no math-specific value changes, following the installed v35
tables' N/A entries. Enables and Dest retain through prescan and Run entry.
Connected false EnableIn clears EnableOut and retains Dest; unwired EnableIn
executes. Skipped routines retain visible values. Explicit Dest writes survive
disabled/skipped calls and are replaced by the next enabled calculation.

With a zero divisor, DIV publishes the REAL dividend and clears EnableOut.
The advance continues, so downstream blocks can consume Dest and following
ladder logic can observe `S:MINOR`. In a scheduled Program this records Type 4
Code 4, following the installed v35 DIV help topic `14621.htm`. The
[tagless DIV_F](function-blocks.md#wide-numeric-arithmetic-and-comparisons) uses
the same result and fault rule with its inferred numeric type.

Nonfinite inputs and REAL overflow roll back the advance. Native EnableOut
behavior for other overflows, math flags, underflow/subnormals, nonfinite
results and complete lifecycle/fault parity remain unqualified.

Other graph blocks retain their existing prescan behavior. Graph wires, all
destinations, enables, earlier block changes, later RLL errors, time and task
scheduling participate in the existing transaction. Periodic/Event/harness calls
and supported detached RLL caller replacement use the same stateless math model.
The [FBD graph rules](function-blocks.md) still apply.

Choose **FBD arithmetic lab** for `FBDMathLab.L5X`: 23 roots, six blocks, 19 nodes
and 23 wires. It calculates `(A+B-Offset)*Gain/Divisor`, then NEG and ABS. Initial
values 6, 2, 1, 3 and 3 yield Sum 8, Difference 7, Product 21, Quotient 7,
Negative -7 and Magnitude 7. BlockEnable gates all six; ExecuteGraph skips the
routine. Set Divisor to zero to see Quotient and Magnitude become 21 and the
divider's EnableOut clear. Set FaultDivisor to zero to trigger a later ladder
fault that rolls back the entire advance, including the divider's result and
minor-fault record.

The graph inventory is 63 blocks: 23 names shared with existing ST-call entries,
34 existing RLL names and six FBD-only forms. RLL remains 101 and
ST calls 29 in that checkpoint. The separate [tagless Function profile](function-blocks.md#tagless-function-lab)
adds DINT and REAL arithmetic. Integer Block wires, wider arithmetic and
packed/native transfer layouts remain open.
No one-record RLL/ST call overloads are added by these FBD forms.
[Advanced math](fbd-advanced-math.md) adds twelve forms over the same records,
using shared ladder host functions with float32 values between blocks.

Schemas, operands and prescan tables were checked against installed v35 help
14598.htm, 14616.htm, 14618.htm, 14619.htm, 14621.htm and 14623.htm, alongside
Rockwell's [general-instruction reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm003_-en-p.pdf).
The synthetic lab has no native Studio import/Verify or controller-equivalence proof.
