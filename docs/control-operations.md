# CONTROL, bit shifts, FIFO and LIFO

LogixLab models a logical CONTROL record and these ladder forms:

```text
BSL(Array,Control,SourceBit,?);
BSR(Array,Control,SourceBit,?);
FFL(Source,FIFO,Control,?,?);
FFU(FIFO,Dest,Control,?,?);
LFL(Source,LIFO,Control,?,?);
LFU(LIFO,Dest,Control,?,?);
RES(Control);
```

Length and position are pseudo-operands. A `?` preserves the corresponding
saved member at import. Scans use live CONTROL.LEN/POS. The logical record
contains DINT LEN/POS and BOOL EN/EU/DN/EM/ER/UL/IN/FD. Unrepresented saved members
remain unknown until a supported operation establishes them.
See [implementation](../source/logixlab/control_operations.py).

## Literal LEN and POS on import

In v35 L81E–L85E Standard ladder routines, DINT literals can initialize
CONTROL.LEN/POS in the imported image. Use signed decimal values or 32-bit
binary, octal, or hexadecimal patterns. BSL and BSR initialize LEN only. FFL,
FFU, LFL, LFU, SQI, SQO, SQL, AVE, STD, SRT, FAL and FSC can initialize both
members. FBC and DDT have separate compare and result pairs.

Each literal needs a writable CONTROL record addressed directly or through a
static alias. All indices must be literal. Keep `?` for fields that should
retain their saved values. Identical literals through different references
can initialize the same record. Conflicts block execution and leave the
saved image intact because routine order does not identify the last native
edit. AOI bodies and computed backing indices use the neutral-text
profile. [Routine replacement](supported-routine-edits.md#transaction-and-activation)
can retain an existing initializer through changes to surrounding ladder logic
when the opcode and operands match. The live CONTROL members carry over. Use
neutral pseudo-operands for new or changed initializers.

The regular prescan and execution paths may write POS after import. Reset
recreates the imported image. Resource, data and state checks still apply
when the instruction consumes the members. See the installed v35 help 454960
and [Rockwell pseudo-operand reference](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/pseudo-operand-initialization.html).

## Bit shifts

BSL/BSR operate on a bounded window of DINT words. Word zero contains the lowest
bits. A rising EN edge shifts one bit through the low LEN bits; SourceBit fills
the vacated position and UL receives the displaced bit. Bits outside LEN,
including high bits in the final word and following words, remain unchanged.
The emulator reads resolved DINT words directly and shifts one packed bit
window. An omitted word still reports its address before any data is written.

Prescan and false rungs clear EN/DN/ER/POS and retain array data and UL.
[Omitted CONTROL indices](controller-handlers.md#omitted-shift-and-queue-control-indices)
leave CONTROL fields untouched when prescan cannot select the record. A true
rung with EN already set does not shift again. A new edge sets EN, clears other
control bits and then performs the operation. Success sets DN and POS=LEN.
LEN=0 sets DN, POS=0 and UL=SourceBit without changing data; negative LEN sets ER.
A positive LEN that extends past the selected standalone array or array member can
[raise Type 4 Code 20](controller-handlers.md#recover-shift-and-queue-array-faults)
in the v35 5580 profile. BSL/BSR record changed CONTROL fields at the resolved
address, avoiding a copy of the containing tag. Recovery restores the
pre-instruction fields before the handler, with ER set for a recoverable length
fault. The emulator's work limit uses scan rollback. The selected-member rule
follows the controller-specific
[Rockwell replacement guide](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm100_-en-p.pdf#page=177).

### Source bits in indexed CONTROL records

BSL and BSR can read a bit from a separate CONTROL element under the same tag.
For example, `BSL(Words[0],State[RunIndex],State[FeedIndex].UL,?)` uses the
unload bit of the record selected by FeedIndex. Preflight rejects overlaps it
can determine. A reached shift checks its live source against the CONTROL
selected at call entry. An overlap rolls back the array and status updates.

The check also applies to a zero-length shift, which reads the source into UL.
False rungs and held enables leave the source index dormant. Native behavior for
indirect CONTROL source bits remains unverified.

## FIFO pair

FFL/FFU share a CONTROL with independent EN and EU edge latches. Prescan sets
the respective latch, preventing an initial load/unload until a false scan
rearms it. A held true rung does not repeat data movement.
Both FIFO and LIFO journal CONTROL fields for prescan and idle calls, and
journal the selected record for transfers. The latch and status updates are
visible during a transfer, with the same rollback and live operand order.

FFL writes the source at the current POS and increments POS. In the v35 5580
profile, a load checks that slot within the selected array or structure member
even if LEN exceeds the remaining storage. A reached slot outside the array can
[raise Type 4 Code 20](controller-handlers.md#recover-shift-and-queue-array-faults).
When the slot overruns an array member, the handler can inspect CONTROL.ER
and repair POS or the array start. The load checks the slot before reading
the source.
FFL and LFL resolve the current slot directly for one-dimensional arrays.
Validation inspects the queue shape without saving the array for rollback.
An actual load still records its write so a later fault can undo it.
FFU returns the
first element, shifts the entire configured region down, zeroes its last element
and decrements POS. On an empty unload edge, FFU checks LEN and writes a typed
zero. A one-dimensional empty FIFO needs no slot addresses for that check.
On a nonempty unload, FFU captures the full LEN window directly from its
resolved slots. In the v35 5580 profile it can shift and unload omitted
integer slots as unknown. An omitted REAL slot at or beyond POS can shift
as unknown, while occupied REAL slots still require values. The capture
retains original values for recovery if the destination index faults after
the shift.
DN indicates POS>=LEN; EM indicates empty. LEN<=0 or negative POS sets both
status bits without data movement. POS beyond LEN remains outside the qualified
profile and stops execution. A reached FFU unload with LEN past the selected
array or array member can
[raise Type 4 Code 20](controller-handlers.md#recover-shift-and-queue-array-faults)
before any data moves, including when POS is zero. A member overrun sets ER
for the handler. Exact native invalid-state and edge parity remains open.

Scalar SINT/INT/DINT/REAL sources, destinations and arrays support
[mixed numeric conversions](queue-conversions.md) in the v35 5580 profile.
Other profiles retain matching-type numeric rules. Bounded DINT/finite REAL
load immediates convert when a reached edge needs them. [Matching strings and explicit UDT
records](record-queues.md) add whole logical copies and typed zero clearing for
the v35 5580 profile. [Basic TIMER/COUNTER/CONTROL payloads](basic-record-queues.md)
and UDTs containing them use those matching logical copies. The array region
stays within its selected member. Other operational/AOI record schemas and
native data/history/layout parity remain unfinished.
[One-dimensional AOI queues/shifts](aoi-queues.md) now support exact InOut
bindings and represented local arrays, with scoped indices. [Alias and indirect starts](queue-references.md) are now available
for shifts/FIFO/LIFO in the bounded v35 5580 profile. FFU/LFU can unload to a
[disjoint member of the same tag](queue-references.md#unload-destinations-in-shared-records).

## LIFO pair

LFL/LFU use the same qualified numeric/string/UDT types, bounds and EN/EU edges
as FIFO. LFL loads at POS and increments it using the same slot check. LFU
returns the newest value at POS-1, zeroes only that slot and decrements POS.
Lower entries stay in place. Like FIFO, an integer stack can load or return
an omitted payload as unknown.
An empty unload edge writes zero. Held true does not repeat either operation.
DN/EM and the bounded invalid-state policy follow the FIFO profile above.
LFU raises Type 4 Code 20 for a standalone or member-array overrun and sets ER
for the fault handler.

In one-dimensional stacks, LFU checks that the configured LEN fits and builds
only the slot address at POS-1. An empty unload checks LEN and writes a typed
zero to the destination without building any stack slot addresses.

[Sequence lab](../source/samples/SequenceLab.L5X) demonstrates a three-value stack
and [DINT sequencers](sequencer-operations.md). Step once to rearm, then pulse
Push for each StackValue. Pulse Pop to inspect reverse order through Popped.
The fourth array element is a guard and stays 999.

## Operand selection

In an [authored ladder AOI Prescan routine](controller-handlers.md#recover-shift-and-queue-array-faults),
a reached missing index in BSL, BSR, FFL, FFU, LFL or LFU skips the rest of
the AOI invocation. The instruction's CONTROL changes are undone. FFU and
LFU also undo their queue movement if it exposes a missing destination index.

[CONTROL operand selection](control-operands.md) adds structural v35 5580
preflight for payload references and CONTROL RES. Shift/queue operands are
consumed only on paths that need them; ordinary prescan/runtime CONTROL state
requirements remain. False CONTROL RES skips live indices and true resets
establish unknown POS/flags while retaining LEN.

## Reset, observation and limits

RES clears POS and all CONTROL flags, retaining LEN and array data. FLL of DINT
zero can clear a CONTROL record, including LEN, using declared member types.
Scalar, array and nested CONTROL members can be accessed by logic and the UI;
ordinary symbolic CIP access covers individual atomic members. Native CONTROL
templates, packed byte layouts and whole-record wire transfers remain withheld.

All operations stay within a 4096-element software bound. Static starts retain
their earlier rules. The v35 5580 shift/FIFO/LIFO profile also accepts aliases
and bounded indirect starts, resolved when an edge needs the region. Separate
file consumers retain their own restrictions. [Sequencers](sequencer-references.md)
now support alias/indirect tables and selected one-dimensional AOI arrays, with
live-start consumption on each reached data operation. [AVE/STD](statistics-references.md)
also accept alias/indirect and one/two/three-dimensional AOI arrays; their completed
CONTROL latches skip live source selection until rearmed. [SRT references and AOIs](sort-references.md)
use EN/ER inhibition and independent sort controls, with conservative ST FOR effects.
[FBC/DDT references and AOIs](bit-diagnostic-references.md) allow disjoint logical
array/control members, with separate bit and result cursors and lazy result selection. Known words are required
for shifts and numeric FIFO unload regions. Aggregate
copies preserve represented unknown fields/backing bytes; reached unknown whole
sources still fault. Bounds, source and conversion failures roll back data, control
state, time and task scheduling. Native fault records, partial side effects and
controller timing are separate work. These are RLL forms; ST/FBD calls remain
blocked and Safety execution is unsupported.

## Control Lab

Choose **Control lab**, then **Step scan** once to rearm the FIFO. The left
shift supplies LEN=33 and FIFO Load supplies LEN=3/POS=0 at import. Toggle
ShiftLeft or ShiftRight on and step: the 33-bit examples cross word boundaries
while preserving the final word's upper bits and a guard value of 999. Holding
an input on and stepping again retains the result; toggle off and step to rearm.

For the queue, toggle Load and step for each Incoming value. Set Load off before
using Unload. Each unload edge returns the oldest value through Outgoing;
QueueControl.POS/DN/EM show occupancy. Reset clears control state and retains
backing data. See [ControlLab.L5X](../source/samples/ControlLab.L5X).

The baseline was checked against installed v35 help 14533 (BSL), 14525 (BSR),
14529 (FFL), 14528 (FFU), 14527 (LFL), 14526 (LFU), 14733 (RES) and 454960 (pseudo-operands). Published
Rockwell [BSL](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/array--file--shift-instructions/bit-shift-left--bsl-.html)
and [FFL](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/38-02/contents-ditamap/instruction-set/array--file--shift-instructions/fifo-load--ffl-.html)
references provide additional context. Software tests of this bounded logical
profile do not establish native controller or Studio acceptance.
