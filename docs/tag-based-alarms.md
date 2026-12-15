# Tag-based alarms

LogixLab imports directly declared `TRIP` conditions from a controller or
Standard program tag's L5X `AlarmConditions` collection. The input can be
the owning BOOL tag or a fixed BOOL member, element, or integer bit. The
expression can test equality or inequality against zero or one, either
directly or through the saved `Limit`. [Rockwell Import/Export Reference Manual, chapter 7](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=180)

The project evaluates used conditions every 500 ms of simulated time,
including when one advance crosses multiple sample boundaries. PLC tasks
at the same time run first. The first matching sample starts the on-delay
and the first normal sample starts the off-delay. A missing input cancels
an unfinished delay and preserves the published state. Activation counts,
acknowledgment requirements and latching are tracked per condition.
[Rockwell Logix Design Considerations, chapter 13](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=119)

Open **Examples → Tag-based alarm lab**, set `TestSignal` true, and
advance simulated time by 1,000 ms. In **Coverage**, `SignalHigh` becomes
active at 1,000 ms after its first sample at 500 ms. Clear `TestSignal`
and advance another 1,000 ms for the return to normal. Set `StatusWord`
to zero to trip the active-low condition on bit 2 at the next sample.
The simulation state endpoint includes the same rows under
`tag_based_alarms`.

Coverage lists unsupported conditions with their reasons. Analog
conditions, alarms inherited from data type or AOI definitions, alarm
commands including `ASO`, and native event delivery remain open. A
latched alarm remains active until the project is reset in this profile.
