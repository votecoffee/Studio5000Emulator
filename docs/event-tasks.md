# Event tasks

The v35 ControlLogix 5580 software profile supports EVENT(task_name) in ladder
and Structured Text for explicitly configured Standard Event tasks.

```text
XIC(Request)EVENT(WorkEvent);
```

```text
IF Request THEN EVENT(WorkEvent); END_IF;
```

## Source and dispatch profile

The task must declare one canonical `EventInfo` with a qualified trigger and
an explicit `EnableTimeout` flag. Priority and inhibition must be explicit.
Use `EVENT Instruction Only` for a task driven from logic alone. The
`EVENT` instruction can also request an execution of a qualified module
input Event task by its literal task name. Safety and incomplete projects
remain outside the software profile.

When no [UID/UIE mask](interrupt-control.md) is active, a higher-priority target
runs synchronously at the EVENT instruction, at the
same simulated timestamp, before the caller's next instruction. Lower/equal-
priority targets wait for a task return. Ready Event tasks drain by priority,
then FIFO request order. Coincident Periodic releases precede queued Events at
equal priority; higher-priority queued Events run before lower-priority base work.
All pending work drains before moving to the next timestamp.
[Task Priority writes](gsv-configuration.md#changing-a-task-priority) take effect
for arbitration on the next advance. Current requests, UIE drains and
coincident releases all use the priorities captured at advance start.

After a nested higher-priority task returns, newly eligible queued work runs
before the restored caller resumes. Task and first-scan context are preserved.
These are logical boundaries with zero simulated execution cost. Equal-priority
CPU time slicing and native interrupt latency are not modeled.

## Simulated module input changes

In a complete v35 ControlLogix 5580 project, declare the whole modeled input
image of a qualified module as the Event source. For example:

```xml
<EventInfo EventTrigger="Module Input Data State Change"
           EventTag="Local:2:I" EnableTimeout="false" />
```

Set the module to **Running** in Device I/O. Submit [queued device writes](device-io.md#submit-a-device-input)
to members or bits of the input image. A successful transaction that
changes any selected value requests the task at the first simulated
millisecond of the next advance. Multiple changes delivered before that
advance request one execution per task. The task reads the updated image,
including through buffered Program Inputs. Equal-priority Periodic work at
that timestamp executes first.

Unchanged values, rejected transactions, and writes while the simulated
module is disconnected or faulted do not request an Event. Tag Watch
writes are ordinary memory writes. If the advance faults, the device input
remains applied and the trigger stays pending for retry. Task writes,
release counts and timeout changes roll back with the advance. A module
release rearms the configured timeout and leaves the EVENT-instruction
Status bit unchanged.

This profile represents change notifications from simulated devices.
Hardware change-of-state masks, analog sampling and network packet arrival
remain open. [Rockwell module input trigger](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm005_-en-p.pdf#page=41) · [L5X EventInfo fields](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=314)

### Consumed Tag notifications

Set `EventTrigger="Consumed Tag"` and name the whole Consumed tag in
`EventTag`. A [Device I/O peer delivery](device-io.md#deliver-a-consumed-tag)
with `event_trigger: true` requests the task after the data has been applied.
The existing scheduler resolves priority and timeout ordering. A faulted
advance keeps the accepted input and the pending request for retry. A
delivery leaves the EVENT-instruction Status bit unchanged.
[Rockwell consumed data and Event ordering](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm005_-en-p.pdf#page=66)

```mermaid
sequenceDiagram
    participant Caller
    participant WorkEvent
    Caller->>WorkEvent: EVENT(WorkEvent)
    WorkEvent->>WorkEvent: Execute scheduled Programs
    WorkEvent-->>Caller: Complete; resume next instruction
```

Each executed true EVENT requests an execution; there is no implicit one-shot.
Use an explicit ONS or ST edge condition when needed. False rungs, skipped ST
branches and prescan do not trigger. A request for an already active task is
discarded and increments the modeled overlap diagnostic, including cross-task
retriggering from a preempting task.

The software queue holds at most one pending execution per task. Duplicate
requests while pending coalesce and increment a separate diagnostic. This is an
explicit software policy; native pending-duplicate behavior is unverified. Once
the task completes, it can be requested again in the same advance. An inhibited
Event task is ignored. Naming an existing Continuous/Periodic task is a no-op
and does not reschedule it.

EVENT requires a scheduled project task context. WHILE/REPEAT calls share the
instruction budget. Higher-priority Event writes are visible immediately. A
deferred Event waits for the caller to return, so waiting for it in a caller
loop can exhaust the instruction budget. [Ladder FOR](ladder-loops.md) supports
live loop data and separate per-task call stacks.

## Structured Text FOR loops

EVENT, UID, and UIE work in an ST FOR body, including inside conditional
branches and nested loops. The same checks apply when a ladder or ST subroutine
reached through JSR issues the instruction. Immediate and deferred requests
follow the normal priority and interrupt rules.

The scheduler compares the caller's active FOR counters, limit values, and
increments before and after synchronous dispatch by EVENT or the outermost UIE.
A change faults the advance and restores both task and tag state. An Event
queued during the loop can update those tags once the loop exits.
[JSR calls within FOR](execution-model.md#subroutine-calls-in-structured-text-for-loops)
also check the limit and increment across the entire call, including returned
values.

Rockwell documents [EVENT and FOR syntax in Structured Text](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf).
The loop operand check is an emulator policy. Native sampling and timing remain
unverified.

## Configured timeouts

An Event task can declare `EnableTimeout="true"` on
its EventInfo and an explicit `Rate` on the Task element. The emulator
accepts 1 through 60000 whole milliseconds for Rate. At Run entry the
first deadline is one configured interval away. Each completed invocation
starts a fresh interval, whether triggered by EVENT or by timeout.

Deadlines use simulated time and can release a task between Periodic
releases. A long advance can execute several timeout invocations at their
individual timestamps. Coincident work uses the advance-start priorities.
A Periodic release wins a tie with an equally ranked timeout. An already
queued EVENT wins a tie with a timeout at equal priority. If it runs the
same task first, its completion replaces the old deadline. A timeout that
runs first can be followed by a separate explicit EVENT at the same time.
Equal-priority timeout candidates use source order. These tie rules are
deterministic software policies.

An inhibited task skips its timeout and advances to the next deadline.
Enabling it resumes from the next future deadline without replay. Skipped
timeout slots count against the same release budget as other scheduled
work. A fault rolls back deadlines, status, data and execution progress.
Routine replacement retains committed deadlines. Run entry restarts the
deadline and reset or reload restores the initial state.

Timeout execution latches [Status bit 1](event-task-status.md) independently
of explicit EVENT and active overlap. External triggers, fractional-millisecond
intervals and native timing remain open.

See the installed v35 Task object help 14646 and Rockwell's
[Event task configuration](https://www.rockwellautomation.com/en-dk/docs/studio-5000-logix-designer/37-02/contents-ditamap/studio-5000-logix-designer/tasks--programs--and-routines/tasks/edit-task-properties/create-an-event-task.html)
and [Task import/export reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf).

## Runtime timeout settings

Ladder and Structured Text can write `Task.Rate` and `Task.EnableTimeOut`
for a qualified Event task. The target can be a named task
or `THIS` inside the Event task. Both source tags must be DINT. Rate uses
microseconds and must represent a whole period from 1 through 60000 ms.
EnableTimeOut uses zero to disable and any nonzero value to enable.

Source-disabled timeouts start without a modeled period. Write Rate before
enabling one. A reached GSV Rate also requires a defined period. GSV returns
the latest staged rate and enable flag within the same advance. Disabling
preserves the defined rate and any latched Status bits.

Dispatch uses the advance-start settings for the current advance, including
timeouts that become due after a write. A successful commit cancels future
deadlines when disabled. A newly enabled or changed active period starts its
first deadline one effective period after commit. Repeated or reverted writes
preserve the existing phase. A failed advance discards both staged settings
and deadline changes. Run entry and routine replacement retain the settings.
Reset or reload restores the source configuration.

In **Event Lab**, set ApplyTimeoutDemoSettings and step 10 ms. The producer
writes 20000 microseconds and reads it back immediately. Coverage shows the
next deadline at 30 ms. Set TimeoutDemoEnableCommand to 0 and step to cancel
future deadlines. Re-enable using 1. See Rockwell's
[Tasks, Programs, and Routines manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm005_-en-p.pdf)
for the SSV attributes and an example that defines the rate before enabling.

## State, limits and timing

Event Programs participate in prescan and have their own first actual scan.
First-scan flags remain true for the caller when a nested Event task returns;
repeated triggers do not repeat the Event Program's first scan. Timers use the
trigger's simulated timestamp. Inhibited-task prescan retains the existing model
limitation described in [task scheduling](task-scheduling.md).

Periodic/Continuous and Event releases share the 4096-release limit per advance
and the global instruction budget. Writes, timer/first-scan state, execution
counts and active/pending diagnostics commit only when the entire advance succeeds.
Queues are transient to the advance. Faults before draining, inside deferred work
or in later base tasks roll everything back and discard the queue. Deferred
cycles share the same limits and cannot bypass them through queueing. Run
entry rearms first scans and resets scheduler diagnostic counts.

Coverage distinguishes Event tasks, their priority, execution count and
event_instruction_overlaps (active requests discarded) and
event_pending_requests_coalesced (pending duplicates merged). For a
timeout-enabled Event, the next release time shows its current deadline.
[Logical Status GSV/SSV](event-task-status.md) exposes the latched causes and
supports clearing them.
[OverlapCount GSV/SSV](event-overlap-count.md) additionally provides live reads
and zero resets of the active-request counter, separately from Status clearing.
Neither feature expands native Task Status/OverlapCount protocol attributes.
Native interrupt latency, CPU preemption/time slicing, watchdog expiration,
hardware I/O notifications, motion triggers and native peer connections remain unfinished.

[Runtime Event inhibition](event-task-inhibition.md) now checks live flags for
new requests and queued dispatch. Current bodies complete, enabling does not
replay discarded work, and accepted status remains latched.

[Event Task/Program timing](event-task-timing.md) now exposes prior committed
interpreter last/maximum durations in ordinary named/THIS RLL/ST contexts.
Ignored, overlapping, coalesced and canceled requests do not add timing records.

## Event Lab

Choose Event lab. A 10 ms Periodic RLL producer and a Continuous ST producer can
both trigger priority-1 WorkEvent. With both TriggerRLL and TriggerST true, one
10 ms advance executes the event twice. RllSeen observes the first increment;
StSeen observes the second, showing that each EVENT completes before the next
caller instruction. EventFirst increments only on its first execution.

Set SelfTrigger true to request WorkEvent from within itself. EventCount still
increments once per producer request; modeled overlaps increase once per active
self-request.

Set TriggerDeferred true to make the priority-5 Periodic producer request the
priority-10 DeferredEvent twice. One execution remains pending until the producer
finishes. After the first 10 ms step, DeferredCount is 1, RllDeferredSeen is 0 and
StDeferredSeen is 1: the producer read the old value while the later Continuous
Program read the completed Event's value. The pending-duplicate count increases
once per producer release. DeferredFirst increments once and DeferredTimer uses
release timestamps. Turn the producer flags off to stop their explicit requests.

With the producer flags off, TimeoutDemoEvent runs first at 35 ms and then
at 70 ms. TimeoutDemoRuns and TimeoutDemoFirst count releases and first
scans. TimeoutDemoStatus reads 2, TimeoutDemoRateUs reads 35000 and
TimeoutDemoEnabled reads 1. To postpone the first deadline, reset, enable
TriggerTimeoutDemo for the first 10 ms step, and disable the flag. The
explicit request sets Status to 1 at 10 ms. The next timeout runs at 45 ms
and the two latched bits read 3.

See [EventLab.L5X](../source/samples/EventLab.L5X) and
[implementation](../source/logixlab/event_tasks.py).

The baseline uses installed v35 help 14708/19549. Rockwell's published
[EVENT reference](https://www.rockwellautomation.com/en-za/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/program-control-instructions/trigger-event-task--event-.html)
and [task scheduling manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm005_-en-p.pdf),
alongside the [Import/Export task definitions](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf)
provide context. Software checks do not establish native controller/Studio
acceptance or complete event-task semantics.
