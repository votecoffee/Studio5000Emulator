# Pulse multiplier

PMUL uses a PULSE_MULTIPLIER record in Structured Text and Function Block
Diagram. Relative mode scales the change from the previous input. WordSize
selects the signed counter width from 2 to 32 bits. Absolute mode scales the
current input and ignores WordSize. Both modes divide by 100,000 with the
quotient truncated toward zero and retain the signed remainder for the next
call. Multiplier is limited internally to a range of −1,000,000 to 1,000,000.
[Rockwell PMUL reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm006_-en-p.pdf#page=342)

The first relative call seeds the previous position. Initialize clears output
and history. Its release uses InitialValue as the previous position in relative
mode. The software clears the remainder on a mode change and seeds relative
history from the current position. An invalid relative WordSize holds the
previous output and history. Disabled FBD blocks hold both as well.

Out converts the integer quotient to REAL. LostPrecision flags magnitudes above
2²⁴. If the quotient exceeds the modeled signed 32-bit output range, OutOverflow
is set and Out becomes unknown. A consumer that requires a known value can
then fault the advance. The simulator rolls back outputs and history together.
Native infinity propagation, overflow faults, and exact mode and lifecycle
transitions remain unverified.

Open **Pulse multiplier lab** in Examples. Step at the initial position 2047
with a 12-bit word, then set Position to −2048 and step again. Scaled and
GraphScaled both show 1. Set Position back to 2047 for −1. With ScaleFactor
set to 25000, four successive one-count changes produce one whole count.
