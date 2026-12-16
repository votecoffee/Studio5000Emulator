# Tag-based alarms

LogixLab imports directly declared `TRIP`, `HI`, `HIHI`, `LO`, `LOLO`,
`DEV_HI`, `DEV_LO`, `ROC_POS`, and `ROC_NEG`
conditions from a controller or Standard program tag's L5X
`AlarmConditions` collection. The input can be the owning tag or a fixed
member, element, or integer bit. BOOL and bit conditions test equality
or inequality against zero or one, either directly or through the saved
`Limit`. [Rockwell Import/Export Reference Manual, chapter 7](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=180)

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

## Inherited definitions

The controller's L5X `AlarmDefinitions` can supply `MemberAlarmDefinition`
records for Standard UDT and Add-On Instruction tags. A tag uses its
data type's fixed member reference. Each instance gets its own alarm state.
`Required` enables every instance. Optional alarms participate when a linked
`AlarmCondition` saves `Used="true"`. Saved settings such as `Limit` and
`DelayOn` apply to that instance. Input, condition type, expression and
target come from the definition. [Rockwell L5X alarm definition structure](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=189), [Rockwell alarm instance properties](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/behavior-for-alarm-properties-defined-by-alarm-def.html)

In **Tag-based alarm lab**, set both `FeedPump.Pressure` and
`Program:MainProgram.StandbyPump.Pressure` to 90. After 500 ms, only
`FeedPump` trips. `StandbyPump` uses its saved limit of 95. Set
`PumpRunSignal` true to trigger the alarm on the `PumpMonitor` AOI's
`Running` output at the next sample. The inherited alarms use the same
500 ms evaluation, ASO and shelving rules as directly declared alarms.

### Alarms on array elements

Structured arrays inherit one alarm instance per element. A saved
`AlarmCondition` links to the definition and identifies its element in
`Input`, for example `PumpBank[1].Pressure`. The element keeps its own
saved limit, acknowledgment state and activation count. Relative deviation
targets bind to members of the same element. [Rockwell structured array alarms](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/39-00/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/considerations-for-changing-the-data-type-or-other.html)

Set `PumpBank[0].Pressure` and `PumpBank[1].Pressure` to 90 in the lab.
After 500 ms, Coverage shows an active alarm for element 0. Element 1
uses its saved limit of 95. ASO with `PumpBank[1].@AlarmSet` targets
element 1, and `PumpBank.@AlarmSet` targets the array's alarm instances.
[Rockwell indexed alarm-set addressing](https://www.rockwellautomation.com/en-no/docs/studio-5000-logix-designer/37-01/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/access-attributes-from-add-on-instruction-alarm-se.html)

### Alarms on nested records

A nested UDT or AOI uses the alarm definitions on its own data type.
The saved `AlarmCondition` identifies the nested owner through its
`Input` path, for example `PumpStation.Backup.Pressure`. Relative
deviation targets use that same nested owner. [Rockwell nested alarm definitions](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/alarm-definition-list/alarm-definition-list-settings.html)

In the lab, set `PumpStation.Primary.Pressure` and
`PumpStation.Backup.Pressure` to 90. After 500 ms only `Primary`
trips because `Backup` has a saved limit of 95. In program logic,
`PumpStation.Primary.@AlarmSet` addresses the primary record's alarms.
For a nested array such as `Station.Pumps`, ASO can address that array
or one fixed element. [Rockwell nested AOI alarm set addressing](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/access-attributes-from-add-on-instruction-alarm-se.html)

## Analog level conditions

Numeric level conditions accept SINT, INT, DINT, or REAL samples. They
compare the sample to the saved REAL limit using `>`, `>=`, `<`, or
`<=` from the L5X expression. A strict comparison stays strict at the
release threshold. Once a condition activates, its deadband lowers a
high alarm's release threshold or raises a low alarm's release threshold.
Nonfinite samples are treated as unknown. Level conditions use the same
on/off delays, counts, latching and `ASO` requests as discrete conditions.
[Rockwell tag-based alarm configuration help](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/alarm-properties-dialog-box/alarm-properties-dialog-box---general-tab-settings.html)

In **Tag-based alarm lab**, set `TestLevel` to 81 and step 1,000 ms.
`LevelHigh` trips after the 500 ms on-delay. It stays active at 79.
At 78, the 500 ms off-delay starts on the next sample. `LevelLow` trips
at 20 and stays active through 22.

## Deviation conditions

`DEV_HI` picks up when the input reaches the live `TargetTag` plus the
saved limit. `DEV_LO` picks up when the input reaches the target minus
the limit. Both sample the input and target on the same 500 ms boundary.
The target can be a fixed SINT, INT, DINT, or REAL tag, member, or array
element in the alarm's scope. An unknown target cancels an unfinished
delay and preserves the current alarm state. Active conditions apply
their deadband to the moving threshold and accept the same alarm-set
commands as level alarms.
[Rockwell tag-based alarm configuration help](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/alarm-properties-dialog-box/alarm-properties-dialog-box---general-tab-settings.html)

In **Tag-based alarm lab**, leave `DeviationInput` at 50 and lower
`DeviationTarget` to 45. Advance 1,000 ms to activate `DeviationHigh`.
Raise the target to 55 to activate `DeviationLow` at the next sample.
The high condition clears after its off-delay. **Coverage** shows the
sampled input and target.

## Rate-of-change conditions

`ROC_POS` and `ROC_NEG` compare the rate of change of a SINT, INT, DINT, or
REAL input to the saved limit in units per second. The first sample sets
the baseline. Every subsequent 500 ms sample supplies a signed rate from
the change since the previous sample. The model accepts a falling limit
as a signed slope or as a magnitude. The threshold is inclusive, and
zero disables its direction. A missing sample or a disabled alarm
discards the baseline. On/off delays, latching, and `ASO` commands use the
shared alarm evaluator. Rate-of-change conditions require zero deadband
in this profile.
[Rockwell tag-based alarm configuration help](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/alarm-properties-dialog-box/alarm-properties-dialog-box---general-tab-settings.html)

In **Tag-based alarm lab**, advance 500 ms at `RateInput = 50`. Change
`RateInput` to 55 and advance 500 ms to trigger `FastRise` at 10 units/s.
Return the input to 50 and advance 500 ms to trigger `FastFall` at
−10 units/s. **Coverage** displays the calculated rate.

## Alarm Set Operation

`ASO` queues a request on a rising enable edge. The request takes effect
at the next 500 ms evaluation, including when logic requests it at the
same simulated timestamp. A held enable issues a single request. If
opposing enable/disable or suppress/unsuppress requests arrive before
evaluation, the most recent request wins. Independent requests can be
pending together.
[Rockwell Alarm Set Operation help](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/alarm-instructions/alarm-set-operation---aso.html)

Use a separate scalar `ALARM_SET_CONTROL` tag for each invocation. Ladder
uses rung power. ST reads the tag's `EnableIn` member on each reached call,
so call it with that member false to rearm. `EnableOut` follows the sampled
enable and `LastState` records the edge. Prescan and SFC Automatic Reset
clear the control bits.

- `::THIS.@AlarmSet` selects modeled tag-based conditions across the controller.
- `\THIS.@AlarmSet` selects conditions owned by tags in the current program.
- `StatusWord.@AlarmSet` selects the conditions on a single tag.

Record and array alarm sets include their descendant sets. An ASO on
`PumpStation.@AlarmSet` therefore applies to both nested pump records.

Unused conditions and conditions marked as excluded from group operations
skip the request. The immediate operation can be 0 (acknowledge), 1 (reset
a latched condition after its input returns to normal), 2 (enable), 3
(disable), 4 (unshelve), 5 (suppress), 6 (unsuppress), or 7 (clear activation count).
Suppression preserves detection and counts. Unsuppressing an active alarm
can require acknowledgment again.
[Rockwell alarm-set reference syntax](https://www.rockwellautomation.com/en-no/docs/studio-5000-logix-designer/37-01/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/access-alarm-set-attributes.html)

In **Tag-based alarm lab**, set `StatusWord` to zero and step 500 ms.
`BitNotSet` appears as unacknowledged. Set `AcknowledgeAlarms` true
and step to the next sample to acknowledge it from ladder. To clear
activation counts through ST, set `ResetCountControl.EnableIn` true
and advance to the next sample.

### ASO inside Add-On Instructions

In AOI ladder and Structured Text, `THIS.@AlarmSet` selects the active
instance. A fixed local record such as `Child.@AlarmSet` selects only
that nested instance. A local `ALARM_SET_CONTROL` keeps its edge state
with the AOI instance. The request takes effect on the next alarm
evaluation. [Rockwell AOI alarm set addressing](https://www.rockwellautomation.com/en-no/docs/studio-5000-logix-designer/37-01/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/access-attributes-from-add-on-instruction-alarm-se.html)

In **Tag-based alarm lab**, set `PumpRunSignal` true and advance 500 ms.
Then set `PumpAcknowledge` true and advance to the next evaluation.
The AOI's ST call acknowledges `PumpMonitor.PumpRunning`.

## Timed shelving

In **Coverage**, choose **Shelve** beside a used alarm with a configured
duration. The next 500 ms evaluation starts the shelf using the current
`ShelveDuration`, capped by `MaxShelveDuration`. **Reshelve** restarts that
timer. Shelving preserves detection and activation counts. An already
acknowledged alarm stays acknowledged during the shelf. An active alarm
that requires acknowledgment becomes unacknowledged when the shelf ends,
unless it is still suppressed or the same sample acknowledges it.
[Rockwell shelving behavior](https://www.rockwellautomation.com/en-us/docs/studio-5000-view-designer/10-00/studio-5000-view-designer-help-ditamap/use-the-runtime-application/interact-with-alarms/perform-basic-alarm-functions/shelve-an-alarm.html)

In **Tag-based alarm lab**, shelve `BitNotSet`, then step 500 ms to start
its one-minute timer. Set `UnshelveControl.EnableIn` true and advance
to the next evaluation to end the shelf through ST. If a shelve request
and an ASO unshelve reach the same evaluation, unshelve takes precedence.

### Operate an individual alarm from Coverage

Coverage offers **Acknowledge**, **Reset latch**, **Enable** or **Disable**,
**Suppress** or **Unsuppress**, **Shelve** or **Unshelve**, and **Reset count**
for individual alarms. Available actions follow the alarm's state.
For example, trip `BitNotSet` by writing 0 to `StatusWord` in the lab,
then advance 500 ms. Choose **Acknowledge** beside `BitNotSet` and
advance to the next alarm evaluation.

The simulator queues each action for the next 500 ms evaluation. The
read-only `Oper*` and `AlarmCountReset` operands show pending operator
requests and clear when the evaluator consumes them. An individual
request can target an alarm excluded from alarm-set operations.
[Rockwell operator alarm attributes](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/37-00/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/alarm-attributes-that-support-programmatic-access.html)

### Review recent alarm events

Expand **Recent alarm events** under **Coverage** to see which alarms
changed and at what simulated time. The log records activations, returns
to normal, acknowledgment changes, enable and suppress changes, shelving
and reshelving, and count resets. Changes to the same alarm in one
evaluation share a row. A failed simulation advance adds no rows.

Each row shows the input value and effective severity at that evaluation.
The JSON also records the input tag, the digital trip value or numeric
limit, and the sampled target or rate where applicable. These values
reflect the evaluation that changed state, including when a delay
separates first detection from activation.

The history also records when an alarm diagnostic starts or clears.
Each fault transition includes the previous and current status words in
the JSON. A fault that persists across evaluations produces one entry
when it starts and another when it clears. If one fault clears as another
starts, both changes appear in the same row.
[Rockwell alarm fault history](https://www.rockwellautomation.com/en-ua/docs/factorytalk-services-platform/6-60/factorytalk-services-platform-help-ditamap/factorytalk-alarms-and-events-help/use-tag-based-alarm-monitoring/alarm-types/alarm-faults.html)

When an alarm configures `AssocTag1` through `AssocTag4`, the history
captures their values on the evaluation that generates each event. It
supports fixed scalar and string references, including members on the
owning instance of an inherited alarm. JSON preserves the slot number,
tag reference, type, and value. LINT values use decimal strings to keep
all digits, and unavailable values appear as null. An invalid associated
reference is reported on its event entry while the alarm still evaluates.
[Rockwell associated tag settings](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/alarm-properties-dialog-box/alarm-properties-dialog-box---general-tab-settings.html)

In the lab, set `TestLevel` to 65 and `StatusWord` to zero. After a
500 ms advance, the `BitNotSet` event shows the full status word and the
level reading in the **Associated tags** column.

Coverage and JSON exports also include the saved alarm class, FactoryTalk
group, and localized message text from L5X. Saved instance fields take
precedence over definition defaults. Coverage shows the first nonempty
`en-US` message when present and otherwise shows the first nonempty
message in file order. JSON retains all saved language variants.
[Rockwell L5X alarm configuration](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=180)

Alarm history renders supported embedded variables from the event's
sampled input, limit or trip value, severity, condition type, and
associated tag values. JSON retains the original template in `text` and
adds `rendered_text` when substitution changes it. Numeric variables
support decimal places and space or zero fill. String substitution
supports the variable-width form. An unavailable value renders as
`***`. Unsupported forms, including extended properties and fixed-width
strings, stay in the message as written.
[Rockwell alarm message variable codes](https://www.artisantg.com/info/ab_logix5000_controllers_general_instructions.pdf#page=68)

LogixLab keeps the newest 256 rows in memory for the current simulation.
Resetting or loading a project starts a new log. The local state response
also includes the same rows in `tag_alarm_history`, newest first.

Choose **Export alarm history** to download the displayed rows along
with the project name, source hash, app version, and simulation position
as JSON. **Export snapshot** also includes recent events and the current
state of each tag-based alarm.

### Change how long an alarm is shelved

Ladder `MOV`, Structured Text assignments, and FBD output references
can write the DINT settings `ShelveDuration` and `MaxShelveDuration` in
minutes. Logic can read both settings separately. Each shelf or reshelf
request uses the smaller value at the sample that processes it. An active
shelf keeps its scheduled end time until it expires, is unshelved, or is
reshelved. LogixLab treats either setting at zero as unavailable for new
shelf requests and rejects negative values. [Rockwell programmatic alarm attributes](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/37-00/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/alarm-attributes-that-support-programmatic-access.html)

In the lab, enable `ApplyBitAlarmShelf` and scan once. Ladder requests
four minutes, and ST caps it at two. Coverage displays **Shelve for
2 min** next to `BitNotSet`, or **Reshelve for 2 min** if it is already
shelved.

Coverage lists unsupported conditions with their reasons. Remaining work
includes additional writable alarm attributes, more operand consumers,
native event delivery, and native runtime parity.

## Read alarm state from logic

Ladder contacts can read Boolean alarm attributes. Ladder `MOV` can
read numeric and string attributes. Structured Text supports direct reads and simple
expressions. Logic reads the last completed alarm
evaluation. If a task and an alarm sample are due together, that task
reads the previous sample.

- `StatusWord.@Alarms.BitNotSet.InAlarm` reads one alarm. Also supported
  are `Acked`, `InAlarmUnack`, `Suppressed`, `Shelved`, `Disabled`,
  `AlarmCount`, `AckRequired`, `Latched`, and `Used`.
- `::THIS.@AlarmSet.InAlarmUnackedCount` reads a controller-wide count.
  Sets also expose `InAlarmAckedCount`, `NormalUnackedCount`,
  `SuppressedCount`, `ShelvedCount`, `DisabledCount`, and
  `HasUnackedAlarms`. Set reads count used alarms that participate in
  rollups, independent of their participation in ASO operations.
- Inside an AOI, use `THIS` for its own alarms and a fixed member
  reference for a nested instance.

Set `StatusWord` to zero in the lab. Advance 500 ms and then execute
one more scan. Tag Watch shows `BitAlarmActive`, `BitAlarmActivations`,
and `UnackedAlarmCount`. [Rockwell alarm attribute operands](https://www.rockwellautomation.com/en-se/docs/studio-5000-logix-designer/37-01/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic.html)

### Read the highest-severity alarm

`HighestSeverityAlarmName` and `HighestSeverityAlarmType` return STRING
values for the active, unsuppressed member with the highest effective
severity from the last alarm evaluation. If none qualifies, both values are
empty. LogixLab resolves ties in project alarm order and returns the
unqualified condition name and L5X condition code, such as `TRIP` or `HI`.
These string formats and tie handling have yet to be checked on a native
controller. [Rockwell alarm-set attributes](https://www.rockwellautomation.com/en-au/docs/studio-5000-logix-designer/39-00/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/alarm-set-attributes-that-support-programmatic-acc.html)

In **Tag-based alarm lab**, set `StatusWord` to zero and
`PumpStation.Backup.Pressure` to 96. Advance 500 ms, then step once more.
Tag Watch shows `TopAlarmName` set to `BitNotSet` by ladder and
`TopAlarmType` set to `TRIP` by Structured Text. Restore `StatusWord` to 4
and advance to the next evaluation, then step again to see `PressureHigh`
and `HI`. FBD alarm references support scalar Boolean and numeric types.

### Use alarms in expressions

Structured Text and SFC transitions use the same alarm reads. An expression
can reference a Boolean, numeric, or string alarm attribute directly or use one
operator with scalar operands. Examples include
`::THIS.@AlarmSet.InAlarmUnackedCount > 0`,
`StatusWord.@Alarms.BitNotSet.AlarmCount + 1`, and
`StatusWord.@Alarms.BitNotSet.InAlarm AND FinishRequest`.
Use an intermediate tag for additional operations.
[Rockwell simple alarm expression rules](https://www.rockwellautomation.com/en-no/docs/studio-5000-logix-designer/37-01/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/access-individual-alarm-attributes.html)

The lab shows the first two results in `AlarmNeedsAttention` and
`BitAlarmNextCount` after a scan reads the completed sample.

## Tune an alarm from logic

Ladder `MOV` and Structured Text assignments can read and write the
`Limit` and `Deadband` of modeled numeric level and deviation alarms.
They also support `OnDelay` and `OffDelay` in milliseconds on modeled
conditions. A setting read returns the current runtime value. The next
alarm sample uses the new setting. A negative deadband uses zero and
raises `DeadbandInv`. A negative delay faults the simulated advance.
A failed advance restores prior settings,
and a Program-to-Run transition preserves committed settings.
[Rockwell programmatic alarm attributes](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/37-00/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/alarm-attributes-that-support-programmatic-access.html)

In **Tag-based alarm lab**, set `TestLevel` to 77 and step 500 ms.
`LevelHigh` stays normal at its initial limit of 80. Set
`ApplyAlarmTune` true and step another 500 ms. Ladder writes the
`RequestedHighLimit` of 75 and ST writes an on-delay of zero.
`ActiveHighLimit` shows 75 and Coverage shows `LevelHigh` active.

### Change acknowledgment and latching

Ladder coils, Structured Text assignments, and FBD output references can
write `AckRequired` and `Latched`. Logic reads the new settings after
the write, and the alarm applies them on its next 500 ms evaluation.
Clearing `AckRequired` acknowledges a pending alarm, including one that
has already returned to normal. Setting it again requires acknowledgment
on the next activation. Clearing `Latched` lets a normal input clear
the active state after the configured off-delay.

In **Tag-based alarm lab**, enable `ApplyBitAlarmMode` and
`LatchBitAlarm`, then set `StatusWord` to zero and advance 500 ms.
Restore `StatusWord` to 4 and enable `BitAlarmAutoAck`. Advance
another 500 ms. Coverage shows that `BitNotSet` remains active and has
been acknowledged. Clear `LatchBitAlarm` and step another 500 ms to
release it.

### Change the digital trip value

The BOOL `Condition` operand selects the input value that trips a digital
TRIP alarm. Write true for active-high or false for active-low using
ladder coils, Structured Text assignments, or FBD output references.
Logic can read the new value immediately. The alarm uses it at its next
evaluation and follows the usual delay and latch settings. [Rockwell programmatic alarm attributes](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/39-00/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/alarm-attributes-that-support-programmatic-access.html)

In **Tag-based alarm lab**, leave `StatusWord` at 4 and enable
`ApplyBitAlarmMode` and `BitAlarmTripHigh`. Advancing 500 ms makes
`BitNotSet` active because bit 2 is already set. Clear `BitAlarmTripHigh`
and advance another 500 ms to return it to normal with the same input.

## Command an individual alarm

Ladder `OTE`, `OTL`, and `OTU` and Structured Text assignments
can write `ProgAck`, `ProgReset`, `ProgEnable`, `ProgDisable`,
`ProgSuppress`, `ProgUnsuppress`, and `ProgUnshelve`. These Boolean
operands address one condition even when it is excluded from ASO.

`ProgAck` and `ProgReset` queue on a rising edge and take effect at
the next evaluation. A pulse can end before the evaluation. A held bit
requires a new low-to-high transition to issue another request. The
other program bits participate in each evaluation while set. Enable
and Unsuppress take precedence over their opposites, and Unshelve
takes precedence over a pending operator shelf. [Rockwell programmatic alarm attributes](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/37-00/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/alarm-attributes-that-support-programmatic-access.html)

In **Tag-based alarm lab**, set `StatusWord` to zero and advance 500 ms.
Set `AcknowledgeBitAlarm` true, step, and clear it. The ladder coil
addresses `StatusWord.@Alarms.BitNotSet.ProgAck`. Coverage shows that
alarm acknowledged at its next evaluation.

## Wire alarms in Function Block Diagram

An input reference (IRef) can read a supported alarm or alarm-set
attribute. It latches the typed value at routine entry. An output
reference (ORef) can write one alarm's supported settings or program
bits. Output references publish after the blocks execute. A graph that
reads and writes the same alarm setting sees its entry value until the
next invocation. The next 500 ms alarm evaluation processes requests
and uses the new settings. [Rockwell FBD input and output references](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/function-block-attributes/choose-the-function-block-elements.html)

In **Tag-based alarm lab**, enable `UseAlarmFbd` and set
`PumpRunSignal` true. Step 500 ms to evaluate the alarm and then step
again to see `FbdPumpNeedsAttention` and `FbdUnackedAlarmCount`.
Set `AcknowledgePumpFromFbd` true to write the pump's `ProgAck`
through the `AlarmSignals` diagram. The attention output clears
after an invocation reads the acknowledged sample.

## Read alarm timestamps

Alarm timestamps are read-only LINT values in UTC microseconds from the
emulator's WallClockTime. An unset timestamp reads as zero. Copy these
values to LINT tags through ladder MOV, direct Structured Text assignment,
or an FBD input wire. [Rockwell alarm attributes](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/37-00/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/alarm-attributes-that-support-programmatic-access.html)

- `InAlarmTime` records the first detecting sample for the activation
  once its on-delay qualifies. For alarms without an acknowledgment
  requirement, `AckTime` equals that detection time. Other acknowledgments
  record the time of the sample that processes them.
- `RetToNormalTime` and `AlarmCountResetTime` record the samples that
  return the alarm to normal or clear its activation count.
- `ShelveTime` records when shelving begins. `UnShelveTime` records
  its scheduled end or the sample that unshelves it early. Shelf expiry
  uses simulated time.

In the lab, trip `BitNotSet`, then acknowledge it. After the next scan,
Tag Watch shows `BitAlarmDetectedAt` and `BitAlarmAcknowledgedAt`.

## Diagnose alarm inputs and settings

PLC logic can write an alarm's `InFault` and `Severity` and read the
last sampled `Status` word or its named Boolean attributes. Coverage
shows the same diagnostic flags. [Rockwell programmatic alarm attributes](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/37-00/contents-ditamap/studio-5000-logix-designer/alarms/tag-based-alarms/access-tag-based-alarms-in-logic/alarm-attributes-that-support-programmatic-access.html)

| Bit | Attribute | Simulator behavior |
| --- | --- | --- |
| 0 | `AlarmFault` | At least one diagnostic is active. |
| 1 | `InFaulted` | `InFault` reports bad input quality. A known input still evaluates normally. |
| 2 | `SeverityInv` | Severity is outside 1–1000. The effective severity is clamped to that range. |
| 3 | `LimitInv` | A negative live rate limit uses zero. A saved negative falling limit retains its signed-slope interpretation. |
| 4 | `DeadbandInv` | A negative level or deviation deadband uses zero. |
| 5 | `Overflow` | The calculated rate cannot be represented as REAL. A later finite rate clears the flag. |

In the lab, set `StatusWord` to zero and turn on `BitAlarmInputBad`.
Advance to the next 500 ms evaluation, then step once more. Coverage
shows **Input fault**, and `BitAlarmStatus` reads 3 while the alarm
remains active. Clearing `BitAlarmInputBad` clears that diagnostic at
the next evaluation.
