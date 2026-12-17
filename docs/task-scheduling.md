# Continuous and periodic task scheduling

App `26.1029.220520` executes mixed Standard Continuous and Periodic tasks using
a deterministic, serial simulation clock. This supports common multi-task
projects without assigning invented CPU durations or claiming native scheduler
equivalence. A separate [instruction-only EVENT profile](event-tasks.md) now
supports immediate higher-priority and deferred lower/equal-priority Event tasks
at logical task boundaries. Safety execution remains blocked.

## Runtime inhibition

[SSV Task InhibitTask](task-inhibition.md) controls Standard Continuous/Periodic
releases. Runtime flags are checked at each boundary; the current body completes,
phase continues while inhibited and missed releases are discarded. GSV reads the
live flag. System Lab exposes ladder and ST controls. Other SSV forms remain open.

## Try Task Lab

Choose **Task lab** in the header, then **Step scan**. The example contains one
Continuous task, a 10 ms Periodic task at priority 2 and a 25 ms Periodic task
at priority 5. After three 10 ms steps, BackgroundCount/FastCount/SlowCount are
3/3/1. FastTimer.ACC is 20 ms, and each Program's first-scan counter is 1.

```powershell
py -3.13 -X utf8 source/launch.py --sample TaskLab --data-dir .local/task-lab
```

The **Coverage → Task scheduling** view shows each task's rate, priority,
inhibition, execution count and next release. The API state and coverage export
contain `task_schedule`; rung and ST traces include `task` and `release_ms`.
The displayed scan counter counts simulation steps. Per-task counts show the
number of task executions, which may differ from the step count.

Choose **System lab** for [GSV configuration reads](gsv-configuration.md)
alongside the same mixed task rates. These reads do not change the scheduler
or add watchdog enforcement. Task Lab remains the scheduling-only example.

## Release rules

- One to 32 Standard tasks, with at most one Continuous task. This is the
  software model's bound; individual controller capacities need qualification.
- Periodic rates are integral milliseconds from 1 through 60,000. Priorities
  are 1 through 15, with 1 first at a coincident release. Missing source Priority
  uses the model default 10; this does not manufacture missing native metadata.
- The first Periodic release occurs one period after modeled Run entry.
  Releases remain anchored to that epoch across simulation steps.
- Each advance executes all releases in `(previous time, new time]`, in
  timestamp order. Coincident Periodic releases use priority, then source order.
- The Continuous task executes one complete pass at the end of each advance,
  after due Periodic tasks. Its run frequency therefore depends on step size.
- Programs execute in each task's configured order. A Program may be scheduled
  only once. Inhibited tasks retain configuration and execute no normal logic,
  but are validated and prescanned at Run entry. A project with all tasks
  inhibited can advance time without normal execution, within the release budget.
- A single active Periodic task retains the existing interface contract: each
  step must equal its configured rate. Mixed/multiple-task projects accept any
  supported whole-millisecond step and dispatch releases within that interval.
- At most 4,096 potential task releases, including inhibited slots, are permitted
  in one advance, sharing the engine's
  instruction budget. Excessive advances are rejected; releases are not silently
  dropped. Use smaller steps for fast task rates.

Prescan initializes scheduled Programs, including inhibited tasks, at Run entry. `S:FS` is true for
each Program's first actual execution after that entry, including a Periodic
Program that does not run during the first simulation step. A Program-to-Run
transition rearms first scans and restarts Periodic phase at the current
simulation time. An isolated routine harness bypasses task scheduling.

Timer elapsed calculations use the actual modeled release timestamps, so a
large outer step does not force every timer execution to the same end time.
External queued inputs currently apply at the simulation-step boundary; there
is no asynchronous physical I/O update inside the advance.

## Program parameter connections

In a v35 ControlLogix 5580 project, Standard base tags, fixed members, array
elements and packed bits can connect at Program boundaries. Both ends must
have matching selected data types and array dimensions.
The model supports BOOL, integer, REAL, LREAL and time/date values, as well
as supported strings, basic records and explicitly defined UDTs. Each
aggregate copy has independent storage and preserves omitted values.

- An Input address takes one connection from a controller tag, Public
  parameter, or Output parameter. Separate members can have separate sources.
  A connection to an entire record or word overlaps all of its members or
  bits. The receiving Program samples Inputs before its main routine runs.
  If one refresh could overwrite another source, the emulator captures the
  affected source at Program entry. Both Inputs then receive the same values
  in either connection order.
- One Output can supply multiple Inputs. A higher-priority Event Program
  that interrupts the producer samples its last completed Output, even if
  the producer has changed an array element or record member in place. An
  Input wired to a Public alias samples the live value, including when an
  Output alias shares that backing storage.
- An Output also can publish to controller tags and Public parameters
  when its Program finishes. Outputs from one Program can publish to distinct
  fields, array elements or bits of the same tag. Overlapping destinations,
  including a whole record and a member or a whole word and a bit, block
  execution. Different Programs can publish to a shared destination in
  completion order. If a publication writes to another Output's backing
  address, the emulator captures the affected Output value before the first
  publication. Controller tags, Public parameters and constant InOuts receive
  that value regardless of connection order. These updates and Input copies
  roll back with the advance on failure.

The scheduler supplies the same values to ladder, Structured Text, FBD and
SFC. A skipped Program retains its parameter values. The isolated routine
harness reads the saved tags directly. Project preflight reports unresolved
or unqualified buffered connections, including variable subscripts and
incompatible types. Packed-bit destinations require a known BOOL and a
known backing word so the copy preserves the other bits. Aggregate copies
count toward the advance's instruction budget. Interruption within a hardware
copy remains unqualified.

[Rockwell Program Parameters manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm021_-en-p.pdf#page=15)
· [Output connection restrictions](https://www.rockwellautomation.com/en-nz/docs/studio-5000-logix-designer/37-01/contents-ditamap/studio-5000-logix-designer/tag-editor-and-data-monitor/troubleshoot-tags/failed-to-set-parameter-connection-properties.html)
· [L5X connection format](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=316)

### Module tags in Program connections

A fixed module input address such as `RemoteRack:4:I.Data.3` can supply a
buffered Input or a read-only InOut. A Program Output can publish to a
matching address in a module output image, such as `Local:2:O.1`. Fixed
controller aliases can name these addresses. The connections use the tag
schema already loaded into emulator memory. Module input images are read-only
through Program connections, and packed-bit writes preserve neighboring bits.

When a qualified simulated output is Running, the existing
[task-end snapshot](device-io.md#task-end-output-snapshots) includes the
Program's published value. A later scan fault rolls back both the image and
the pending snapshot. Vendor module layout generation and cyclic hardware
traffic remain open. [Rockwell Program Input and Output connection examples](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm021_-en-p.pdf#page=15)

### Program parameter aliases

A Public parameter can alias a fixed Standard controller tag or a Local tag
in the same Program, including a supported member, element or packed bit.
A Public parameter can also name a fixed controller alias chain.
For example, when Public parameter `\Cell.Recipe` aliases a controller array,
`\Cell.Recipe[2]` in a connection addresses that array's third element. The
alias uses its backing storage for Output publications, buffered Input
sources and live InOut bindings. The backing tag's type and write protection
apply, and two destination aliases to overlapping fields share the same
overlap check.

An Input alias can select a fixed scalar in a Standard Local tag in its
own Program. The emulator supports BOOL, REAL, all eight integer types,
and TIME32, TIME, LTIME, DT and LDT. Copies preserve every integer bit
and use the matching time/date type's original ticks. At Program entry, the connection
copies into the backing value, which is visible through ordinary local
logic or a live InOut binding. The connected address keeps its write guard,
including when another Program tries writing through a separate Public
alias. Other elements and bits are unaffected by that guard.

A scalar Output alias can select the same kinds of Local storage as an
Input alias. A higher-priority Event that reads an Input supplied by this
Output, or a constant InOut bound to it, sees the previous completed
value while the producer works on its live backing tag. At completion,
the Output can also publish to controller and Public destinations. A failed
advance rolls back the backing and published values. A direct Output alias
read also sees the completed value. A Public alias to the same local storage
continues to show the live value. Direct Output aliases are read-only,
including through a local alias in the calling Program.

Fixed controller-scoped aliases can supply buffered Inputs, receive Output
publications, and serve as live InOut targets. A chain of controller
aliases can select a supported tag, member, element, or bit. The connection
uses the resolved address for type, dimension, overlap, and rollback
checks. Constant declarations anywhere in the chain prohibit publication
and writable InOut bindings. Project preflight rejects cycles and variable
subscripts.

[Rockwell Public parameter rules](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm021_-en-p.pdf#page=22)
· [Rockwell Input and Output alias target rules](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-02/contents-ditamap/studio-5000-logix-designer/tag-editor-and-data-monitor/troubleshoot-tags/failed-to-modify-props-parameter-local-tag.html)
· [Rockwell extended scalar parameter types](https://www.rockwellautomation.com/en-ro/docs/studio-5000-logix-designer/38-03/contents-ditamap/studio-5000-logix-designer/tag-editor-and-data-monitor/troubleshoot-tags/failed-to-create-a-new-tag.html)

Project validation checks all supported fixed scalar Input and Output alias
declarations, including aliases with no connection row. An Input and an
Output can share Local storage. Two Inputs or two Outputs cannot claim the
same element or bit, or claim both an integer and one of its packed bits.
Distinct members, elements and bits can have their own aliases.

### Direct Program parameter access

Ladder operands and expressions, Structured Text, FBD references, and SFC
actions and Boolean transitions can use `\Program.Parameter` for Standard
Input, Output and Public parameters in the v35 ControlLogix 5580 profile.
These references require no connection row. Input and Public references
use live storage, so Event tasks can see updates while a Program is running.
A direct Output read from another Program sees the last completed value,
even during an Event interrupt. The owner continues to work on its live Output.
A live subscript is evaluated in the calling Program, even when the selected
array belongs to another Program.

For example, `MOV(Target,\Worker.Request)` can write an unconnected Input.
`Ready := \Worker.Request > 0;` can read it. Another Program can still read a
connected Input through this syntax, but cannot write its connected fields.
Writes and completed Output values roll back if the advance fails. Direct
Output references are read-only. When an Output is directly referenced,
only that Output is eligible for an entry snapshot. A scalar Output alias
snapshots its selected value or packed bit. Supported arrays, strings and
records preserve their members, bits and omitted values. Aggregate
snapshot work counts toward the existing scan budget. Local tags and InOut
parameters remain private to their own Program.

[Rockwell direct access documentation](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm021_-en-p.pdf#page=28)

### Program InOut bindings

A writable Standard Program InOut can bind to one matching writable
controller tag, Input or Public parameter. A scalar can bind to a fixed member,
array element or packed bit. An array binds to an entire array of the same
type and dimensions. InOut accesses use the target's live memory, including
in the isolated routine harness. For example, a higher-priority Event can
read an updated target while another Program is still executing. Writes
participate in the same advance rollback as ordinary tag writes.

An InOut bound to an Input sees the value after that Input is refreshed at
Program entry. Logic in the Input's owning Program can write its own Input.
Other Programs can write only the parts that have no buffered connection.
For example, with a connection to `Recipe.Target`, another Program can
still write the separate `Recipe.ManualOffset` member through an InOut.
The write check covers overlapping whole values, members, elements, and bits.

Preflight reports unbound parameters, duplicate bindings, and mismatched
types or shapes. A constant InOut can read a writable or constant controller
tag or Public parameter. A writable target can still change through its own
tag address. The constant InOut and its aliases reject writes, including to
selected elements and bits.

A constant InOut can also bind to a matching Output or fixed Output member.
It starts from the saved value and receives a fresh copy when the producer
finishes. A higher-priority Event that interrupts the producer sees its
previous completed Output. If a later routine faults, the publication rolls
back with the advance. The isolated routine harness uses the saved
publication. A [Program parameter alias](#program-parameter-aliases) can be an
InOut target when its resolved storage qualifies.
[A configured controller MESSAGE](ladder-message.md#program-inout-connections)
can also bind to a writable scalar MESSAGE InOut. It keeps one configuration,
queue and status record across both references.

**Timer, counter and one-shot records.** A live InOut can bind to compatible
`FBD_TIMER`, `FBD_COUNTER` and `FBD_ONESHOT` tags. Structured Text and FBD
both use the resolved record and its existing timer or edge history.
A fault later in the advance restores the record and that history together.
Instructions that update the record require a writable binding. This also
supports user-defined types containing these records, including arrays
nested within the user-defined type. A Program can bind the whole structure
and choose a member at runtime. Another Program can bind a fixed member of
the same structure through a Public alias. These schemas are supported for
live references in this profile.
[Rockwell Program InOut reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm021_-en-p.pdf#page=23)
· [Rockwell Input parameter usage rules](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-02/contents-ditamap/studio-5000-logix-designer/tag-editor-and-data-monitor/troubleshoot-tags/input-parameter-usage-rules.html)

## Rollback and reporting

Interval validation counts due releases from their current phase and period.
The scheduler builds the ordered release list once when the advance executes.
If any executed instruction fails, the whole simulation advance rolls back
memory, timer/clock state, first-scan state, release phase and task counts. This retains the existing
model policy rather than reproducing a native controller's partial execution
or fault handler behavior. A failed advance cannot silently consume future work.

Task execution counts and next releases are simulation diagnostics. Existing
native Task measurement/status services retain their guarded single-task
profile; multi-task counts are not substituted into unimplemented native fields.
Program host-time measurements remain separate from simulated release times.

## Periodic task diagnostics

As of `26.1119.170432`, ladder and ST can read `Task.Status` and
`Task.OverlapCount` for a named Standard Periodic task, or use `THIS` from
its own scheduled Program. Standard AOIs can also use
[GSV through THIS](current-instance-gsv.md#aoi-task-diagnostics).

```text
GSV(Task,FastTask,Status,FastStatus);
GSV(Task,THIS,OverlapCount,ActiveOverlaps);
SSV(Task,THIS,OverlapCount,ResetValue);
```

Both GSV attributes write a scalar DINT zero because periodic releases in
the emulator run serially without modeled execution duration. SSV accepts a
known DINT zero for either attribute. Reached nonzero values and bad
references follow normal advance rollback. The qualified Event task
[status](event-task-status.md) and [overlap count](event-overlap-count.md)
continue to report modeled Event triggers and active requests separately.
Native periodic overlap detection requires execution-time and preemption models.
See [Rockwell's Task object reference](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/access-the-task-object.html).

## Validation checkpoint

Focused scheduler and Event cases cover mixed rates, priority/FIFO ordering,
Program first scans, inhibition, timer elapsed values, ST trace context, source
guards, budgets, rollback and routine-replacement state preservation. Real HTTP
lifecycle checks exercise Task Lab and Event Lab. These checks validate the
software model; native controller timing and SDK acceptance are separate.

## Remaining scheduler work

CPU instruction-level preemption, equal-priority time slicing, execution costs,
deadline overlaps, watchdog enforcement, other event triggers/queues, system overhead
and Safety scheduling remain unfinished. Periodic releases are instantaneous
serial executions at their timestamps. First-release phase, Continuous frequency
and tie ordering are explicit model policies requiring independent native
comparison before claiming controller parity.

Rockwell's [task programming manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm005_-en-p.pdf)
describes controller task types, priorities and preemption. Those native rules
are a reference for future work; this initial scheduler does not implement all
of them. See [implementation](../source/logixlab/task_scheduler.py),
[runtime integration](../source/logixlab/runtime.py) and
[focused scheduler cases](../source/tests/test_task_scheduler.py).
