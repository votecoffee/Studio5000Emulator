# DINT ladder data transition

App `26.1030.081135` adds DTR to the bounded v35 ControlLogix 5580 profile.
Source and Mask are DINT scalar tags, signed decimal immediates, or
unsuffixed 32-bit binary, octal, and hexadecimal words. Grouped digits such
as `16#FFFF FFFF` are accepted. Reference
is a writable DINT scalar tag, array element or represented member. Existing
aliases, indirect element references, program locals and AOI bindings apply.

```text
XIC(TransitionEnable)DTR(TransitionSource,TransitionMask,TransitionReference)OTE(TransitionPulse);
XIC(TransitionPulse)ADD(TransitionCount,1,TransitionCount);
```

DTR compares the selected source bits with the entire previous reference. A
difference on a true rung produces true rung-out and saves the masked source
as the new reference. An unchanged comparison produces false rung-out. This
detects changes in either direction; it needs no separate one-shot bit.

## Prescan and false execution

During prescan and false execution, DTR refreshes the reference from Source
AND Mask and produces no pulse. A source change while the preceding condition
is false is therefore already recorded when the condition becomes true.
Run entry primes the reference again without advancing simulated time.
The model's deferred import preview preserves the saved values until Run entry.

Load checks operand declarations and constant indices without reading saved
indirect indices. If an omitted or out-of-bounds source, mask or reference
subscript prevents address selection, DTR keeps the saved reference and
prescan continues. Earlier ladder logic can supply a missing index. Every
reached normal call still requires all three addresses, including on a false
rung. A later prescan with valid indices primes the selected reference normally.

In an authored ladder AOI Prescan routine, a reached omitted index skips
the rest of that AOI invocation on either rung state. Earlier initialization
writes survive and DTR leaves its reference intact. If comparison or masking
requires a value omitted at a resolved address, prescan still rolls back.

A disabled MCR body still calls DTR with false power, so its reference refresh
still occurs. Skipping the instruction with JMP or an uncalled subroutine has
different behavior: normal execution never reaches that site. Existing lexical
prescan visits the routines included in the engine's execution plan.

Each site uses its explicit Reference operand. Separate references are independent;
sites sharing one reference observe earlier writes in scan order. Overlapping
source/mask/reference bindings are read before replacement. AOI prescan and
EnableInFalse routines use the existing parameter and reference bindings.

## Values, faults and qualification

Bit comparisons cover all 32 bits. Results with bit 31 set are stored as signed
DINT values. Decimal immediates must fit a signed DINT; hexadecimal, octal and
binary bit patterns can cover all 32 bits. Narrow, unsigned, LINT, REAL, BOOL,
whole-array and constant-reference operands are rejected in this profile.
Other controller profiles and ST/FBD calls remain unqualified.

All three addresses are checked before the instruction reads the mask. With a
known zero mask, the masked source is zero even when the export omits Source.
A true rung compares this zero with the entire prior Reference and pulses
if Reference was nonzero. With a full 32-bit mask, false execution and prescan
copy an omitted Source to Reference as unknown. A true rung with a full mask
reports no change if Source and Reference resolve to the same omitted DINT,
including through aliases and live indices. Partial masks require a known
source, and true comparisons between distinct locations require both values
unless the masked source is already known.

With a known zero Source and an omitted Mask, the masked source is zero.
Prescan and false rungs refresh Reference to zero. A true rung still reads
Reference and pulses only when it changes. A nonzero Source still requires
the mask, and all operand addresses must resolve.

In a whole-project scan, a handler can
[clear a reached array subscript fault](controller-handlers.md#recover-bit-diagnostic-and-data-transition-array-faults)
and skip the reference write. A later fault rolls back reference changes,
downstream outputs and other writes with the existing whole-advance
transaction. Prescan also rolls back as a unit if it fails.

Coverage reports include `data_transition`; traces show DTR's incoming and
outgoing rung conditions. Full native operand, status, fault and timing parity
has not been established.

## Try Bit Lab

Choose **Bit lab** and step once. Change TransitionSource to 1 and step:
TransitionPulse turns on and TransitionCount increments. A second unchanged
step clears the pulse. TransitionMask starts at 255; changes above bit 7 do
not trigger it. Change the mask to choose other bits.

Set TransitionEnable=false and change the source. Stepping updates
TransitionReference while the pulse stays false. Re-enabling with that same
source produces no stale pulse. Set FaultDivisor=0 to demonstrate a late scan
fault; correct it to 1 before retrying. The reference, transition count and
earlier packing writes all participate in rollback.

See [BitLab.L5X](../source/samples/BitLab.L5X),
[implementation](../source/logixlab/data_transition.py) and
[checks](../source/tests/test_data_transition.py). The installed v35 help and
Rockwell's [DTR reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/special-instructions/data-transition--dtr-.html)
document the instruction's comparison and prescan/false reference updates.
Software checks remain separate from native controller acceptance.
