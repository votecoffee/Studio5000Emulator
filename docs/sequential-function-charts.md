# Sequential Function Charts

**PLC language lab** runs all four Logix languages in one scheduled Program.
Ladder calls an FBD routine that passes `StartRequest` to `StartPermissive`, then
runs an SFC and calls a separate Structured Text routine to report completion.
The chart itself also executes an ST action.

1. Open **Examples → PLC language lab** and select **Cycle** in the project explorer.
2. Set `StartRequest` in Tag Watch and step once. **Working** becomes active.
3. Step at the default 10 ms interval. The non-stored action sets `Running`
   and increments `WorkScans`. The **Working** step reaches its 30 ms preset
   and transitions to **Complete**. The ladder clears `Running` and the ST
   report sets `Finished`.

## Executable profile

The Standard v35 ControlLogix 5580 profile reads saved L5X `SFCContent` and uses
its directed links. A connected sequence has one initial step, one outgoing
transition from each step, and a Stop or a link back to an earlier step.
Transitions use Boolean Structured Text expressions. Steps can contain
non-stored Boolean actions and non-stored actions with ST statement bodies.
A ladder JSR can call the chart without parameters.

The profile uses **CurrentActive** execution and **DontScan** last-scan behavior.
Each invocation evaluates the current step's transition once. A false transition
runs its non-stored actions. A true transition advances the chart without
rerunning the outgoing actions. The next step's action body runs on a later
invocation. A Stop holds the chart. Run entry honors InitialStep or the position
retained in this simulator session under MostRecent. Fresh imports start from
the chart's initial step.

Use decorated backing tags. The runtime updates `X`, `FS`, `T` and `DN` on
steps, using the imported or edited `PRE`. It updates `A` and `Q` on actions,
`X` on Stop, and an optional scalar BOOL transition tag. A failed scan rolls back
the position and tag writes along with other scan changes. The Logic Monitor
shows the active step or Stop.

Selection and parallel branches, additional action qualifiers, calls from
action bodies, step alarms, pause/reset instructions, packed layouts, and
other scan modes are outside this initial profile. Native acceptance remains
unverified. [Rockwell SFC programming manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm006_-en-p.pdf) ·
[Rockwell L5X chart format](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=256)
