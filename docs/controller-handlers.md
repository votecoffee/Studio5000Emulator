# Controller fault handlers

## Recover a ladder MOV array fault

An ordinary v35 ControlLogix 5580 Program can assign a separate ladder
routine with Program `FaultRoutineName`. In whole-project execution,
an out-of-bounds integer subscript in a ladder MOV triggers the assigned
routine with Type 4 Code 20. The fault routine runs in that Program's
scope, so `GSV(Program,THIS,MajorFaultRecord,...)` reads the active
record. The flat and structured operands described below apply.

With an 11-word DINT buffer, these rungs capture and selectively clear
this fault. The packed Type and Code are in word 2.

```text
GSV(Program,THIS,MajorFaultRecord,FaultWords[0]);
EQU(FaultWords[2],1310724)CLR(FaultWords[2])SSV(Program,THIS,MajorFaultRecord,FaultWords[0]);
```

A successful clear skips the faulting MOV and continues at the next
instruction with the incoming rung power. The handler's writes and the
clear commit with the scan. A missing clear or a later execution error
rolls back the scan and preserves the preceding successful clear.
The browser displays the last successful recovery and the trace marks
the skipped MOV.

The bounded profile runs the assigned ladder routine during whole-project
scans and keeps it out of prescan, normal routine calls and the isolated
harness. Other instruction faults, Program fault subroutines and native
fault history remain open.
[Rockwell Major, Minor, and I/O Faults manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm014_-en-p.pdf)

## Recover an array subscript overflow

For an instruction already covered by the ladder array fault handler, an
out-of-range DINT intermediate inside an array subscript can trigger Type 4
Code 20. This includes an index calculation through an array alias. For
example, `MOV(Table[Index+1],Output)` faults if Index is 2147483647.
The handler can clear the fault and repair Index. That visit skips the MOV,
and the next scan uses the repaired index. A handler that leaves the fault
active causes scan rollback.

Ordinary arithmetic result overflow, division by zero in a subscript, and
overflow confined to a packed integer bit selector follow scan rollback.
Structured Text statements retain transactional rollback for index faults.

When the controller export explicitly sets `ReportMinorOverflow="true"`,
the v35 5580 ladder model sets `S:MINOR` before dispatching an eligible
subscript arithmetic overflow to the major-fault handler. The handler
and later rungs in the same task invocation can test the flag with XIC
or XIO. OTE, OTL and OTU can change it. The emulator starts each task
invocation with the flag clear. Ordinary out-of-bounds indices and
exports with disabled or unspecified reporting still use Code 20 alone.
The modeled flag is available in ladder outside AOI bodies. Native
native fault-record and controller status behavior remain unverified.
[Rockwell math status and array subscript faults](https://www.rockwellautomation.com/en-ca/docs/studio-5000-logix-designer/37-01/contents-ditamap/math-status-flags.html)

## Recover COP and CPS array faults

During whole-project ladder execution, an out-of-bounds array operand in
COP or CPS triggers the same Type 4 Code 20 handler path. A successful
clear skips the copy and continues at the next instruction with the
incoming rung power. The destination keeps its prior values even when the
handler corrects the index. A subsequent scan uses the corrected index.

This applies to supported numeric byte copies and matching aggregate
copies. Valid starts still use the existing clipping rules. An invalid
length or another copy error outside the modeled array fault follows the
usual scan rollback. The browser names the skipped instruction.

[Rockwell fault recovery reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-02/contents-ditamap/studio-5000-logix-designer/controller-properties/major-fault-state.html)

## Recover a JSR argument fault

During whole-project ladder execution, an out-of-bounds array index
in a JSR input or return destination triggers Type 4 Code 20 during
argument selection. If a fault handler clears the record, the caller
continues at the next instruction with its incoming rung power. The
callee is skipped and the call performs no input or return transfers.
A later call uses the current indices.

An array fault after entering the subroutine belongs to the instruction
that raised it. For example, a recoverable MOV in the subroutine skips
that MOV and continues inside the subroutine. This profile covers ladder
JSR argument selection. ST calls retain their existing rollback behavior.

[Rockwell JSR fault recovery example](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-02/contents-ditamap/studio-5000-logix-designer/controller-properties/major-fault-state.html)

## Recover a nested ladder AOI array fault

During a whole-project ladder scan, an eligible array fault in an AOI's
ladder Logic or EnableInFalse routine can reach the calling Program fault
routine or Controller Fault Handler as Type 4 Code 20. This includes DINT
overflow while evaluating an array subscript. If the handler clears the
fault, execution resumes after the outermost AOI instruction with its
incoming rung power.

- Data and arithmetic: MOV, CLR, COP, CPS, FLL, ADD, SUB, MUL, DIV, MOD,
  NEG, ABS and CPT.
- Bitwise and bit transfers: AND, OR, XOR, NOT, MVM and BTD.
- Contacts and comparisons: XIC, XIO, EQU, NEQ, LES, LEQ, GRT, GEQ, LIM,
  MEQ and CMP.
- Coils and one-shots include OTE, OTL, OTU, ONS, OSR and OSF.
- Timer and counter coverage includes TON, TOF, RTO, CTU and CTD. RES supports
  TIMER, COUNTER and CONTROL.
- Data transition, sizing and conversions include DTR, SIZE, TRN, FRD,
  TOD and SWPB.
- Standalone math includes SQR, XPY, LN, LOG, DEG, RAD, SIN, COS, TAN,
  ASN, ACS and ATN.
- String operations and conversions include CONCAT, MID, FIND, INSERT,
  DELETE, LOWER, UPPER, DTOS, STOD, RTOS and STOR.
- Array statistics and sorting include AVE, STD and SRT. File arithmetic
  and search include FAL and FSC.
- FIFO and LIFO operations include FFL, FFU, LFL and LFU.
- Bit shifts include BSL and BSR. Sequencers include SQI, SQO and SQL.
- Bit diagnostics include FBC and DDT.
- System values include the supported GSV and SSV forms.
- Process and alarm instructions include PID, ALMD and ALMA.

The faulting instruction and the remaining statements in each interrupted AOI
are skipped. Interrupted invocations also skip their output copies. The
emulator retains local and InOut writes completed before the fault when the
scan commits. A failed clear or subsequent scan error rolls back those writes.
The trace marks the outer AOI call. The fault detail names the originating
routine and the faulting opcode.

Numeric and matching-record COP/CPS and FLL resolve the selected addresses
before writing. A reached invalid address leaves the faulting operation's
destination untouched, including an invalid FLL destination with a zero
length. Scalar arithmetic, CLR, bitwise operations and bit transfers likewise
leave the destination untouched on an array fault. Contacts, comparisons,
bit transfers, OTL and OTU skip indexed operands when their incoming rung is
false. OTE can fault even on a false inner rung because it clears its
destination. If the OSR or OSF pulse destination is out of bounds, the
emulator restores the storage value, including its packed word, before
the handler runs. A retry can still produce the original edge.

Timers and counters can reach indexed operands on a false inner rung
because their state may need to update. On an array fault, the emulator
preserves the records, last timer execution time, counter edge and CONTROL
file progress. A false RES skips the indexed record. Invalid lengths,
division by zero and arithmetic result overflow still cause scan rollback
in the AOI.

DTR can update its reference on either rung state. A bad index preserves the
reference until a later scan can reach it. SIZE, TRN, FRD, TOD and SWPB skip
their result write on an array bounds fault. Invalid SIZE dimensions and
numeric conversion range errors still roll back the scan.

The standalone math instructions skip live operands on a false inner rung.
Recovery skips the result write after an array fault in REAL, LREAL or
checked integer math. Domain and result overflow errors still roll back
the scan.

String operations skip live operands on a false inner rung. An array fault
leaves the destination unchanged, including LEN and all DATA bytes for a
string result. A successful retry preserves unused destination bytes. Existing
string length, capacity, position and numeric range errors still roll back the
scan.

AVE, STD and SRT preserve their result and CONTROL record when a selected
array address faults. An SRT window that extends past the selected dimension
also qualifies for Type 4 Code 20 recovery. A member overrun sets SRT's
CONTROL.ER through the same recovery path. AVE and STD latch their range
error when the selected dimension has fewer than LEN elements from a valid
start and the result address is valid.

FAL and FSC recover reached array faults in ALL, numeric and INC modes.
Recovery restores the faulting call's CONTROL record and any partial FAL
writes before the handler runs. Earlier completed chunks and pending INC
edges remain available when execution reaches the instruction again.
Negative CONTROL.LEN or CONTROL.POS in nested ladder SRT, STD, FAL and FSC
can now reach the handler as Type 4 Code 21. A clear resumes after the
outermost AOI and skips the interrupted Output copies. SRT retains
CONTROL.ER until logic clears it. STD, FAL and FSC preserve their cursor
state and any earlier completed work until the handler repairs the field.

FIFO and LIFO recovery restores the queue and its CONTROL latch before the
handler runs. If the destination index depends on the moved queue, the
unload still evaluates that index after moving the queue and undoes the
move on an address fault. LFU length overruns and FFU member length overruns
set CONTROL.ER for the handler. A queue position greater than LEN still
rolls back the scan.

BSL and BSR preserve the array words and restore their CONTROL record before
the handler runs. A qualified shift length overrun still sets CONTROL.ER. A
cleared fault leaves the triggering edge available for the next attempt. SQI,
SQO and SQL restore CONTROL on a reached array fault, including an SQL row
overrun. SQO and SQL keep their current row when the enable was already set.
SQI and SQO table row overruns retain their instruction-level ER behavior.

FBC and DDT restore both CONTROL records and any result offsets written by
the faulting call. DDT also restores reference bits changed by that call.
A reached source or reference overrun then sets the compare CONTROL.ER for
the handler. A cleared fault allows the next enabled call to retry from the
restored compare and result positions.

GSV resolves the full destination before writing, and SSV reads its source
before changing a system value. An out-of-bounds subscript inside AOI Logic
therefore leaves the destination or setting intact before the handler. The
next enabled call resolves the operand again. A short window at a valid
starting index still rolls back the scan.

PID retains its control output and solver history when an indexed operand
faults. ALMD and ALMA retain their alarm records, pending commands and
qualification history. This includes an ALMD command operand reached on
a false rung inside an enabled AOI. After the handler clears the fault,
the next reached call uses the retained state.

An out-of-bounds subscript during initial binding of a reached ladder AOI
call can also raise Type 4 Code 20 in the v35 ControlLogix 5580 model. Binding
checks the instance and the required arguments before copying inputs, changing
the instance enable bits, or publishing reference bindings. A failing nested
binding leaves the callee untouched and retains writes its caller completed
before reaching the call. If the handler clears the fault, the next reached
call resolves its operands again.

Input parameters are copied in definition order. An earlier copy can change
the subscript of a later Input. If that subscript faults during a ladder
call, the emulator restores the instance's earlier Input copies,
enable bits and previous InOut bindings before invoking the handler.
The body starts only after the Input copies complete.

A ladder AOI also qualifies when an Output destination subscript
faults during copy-out. Outputs resolve in definition order, so a copied
value can affect a later destination index. The emulator reverses the
faulting call's earlier Output copies before invoking the handler. AOI
instance and InOut writes from the completed body are retained if the
handler clears the fault.

Recovery preserves false rung-out when a false call faults during binding
or parameter transfer. A false call without an EnableInFalse routine
copies only its required Inputs and skips Output and InOut selection.
An authored EnableInFalse routine can copy Outputs. A qualifying fault
inside that routine or its nested ladder calls skips the remainder of the
interrupted routines and their Output copies. The false invocation clears
EnableOut before the handler runs.

During whole-project ladder prescan in the v35 5580 model, an array fault
in AOI binding or Input or Output transfer aborts the outermost AOI
invocation. Prescan continues with the next instruction without calling
the Program fault routine or Controller Fault Handler. An interrupted Input
copy restores the instance and prior InOut bindings. An interrupted Output
copy reverses the copies from that call. If a nested binding fails during
Logic prescan, the outer AOI skips its authored Prescan routine and Output
copies.

An omitted Input, Output or InOut index can also prevent binding during
ladder prescan. Load validation checks the declared parameter type, shape
and permissions. If an index is missing during binding, prescan skips the
outermost AOI invocation. An earlier copy can also change the address a later
copy selects. If that change reaches an omitted index, prescan undoes the
interrupted Input or Output transfer as described above. The Output case
retains completed AOI initialization. Earlier ladder logic can supply the
index for normal execution. A missing copied value at a resolved address
still rolls back prescan.

The out-of-bounds recovery rule also applies to eligible instructions in an
authored ladder Prescan routine and in the ladder AOIs it calls. An omitted
index during AOI binding or parameter transfer in those ladder calls uses the
same interruption path. MOV, CLR, COP, CPS, FLL, MVM, BTD, EQU, NEQ, LES, LEQ,
GRT, GEQ, LIM, MEQ, CMP, CPT, [scalar math and bitwise instructions](scalar-math.md),
[standalone math](math-operations.md), [ladder bit instructions](bit-logic.md),
[FRD, TOD, SWPB](numeric-conversions.md), [SIZE and TRN](size-truncate.md),
[string operations](string-operations.md#operand-selection),
[string conversions](string-conversions.md), and
[TON, TOF, RTO, CTU, CTD and RES](#skip-timer-and-counter-array-faults-during-prescan),
[shifts and queues](#recover-shift-and-queue-array-faults),
[sequencers](#recover-sequencer-array-faults) and
[sort and array statistics](#recover-sort-and-statistics-array-faults)
also interrupt the AOI invocation if an omitted array or packed-bit index
prevents operand selection.
The emulator retains earlier initialization and skips the rest of that
invocation, including Output copies. OSR and OSF undo their storage write
if it exposes an omitted index for the pulse output.
Required values at resolved addresses still fault when omitted, including a
block length, an MVM mask that can affect the result, the destination bits
preserved by a partial BTD, or an operand needed to determine a comparison.
COP and CPS can copy omitted values in their supported layouts. Other errors
such as division by zero still roll back startup. Structured Text prescan
remains outside this profile. Native v35 behavior remains unverified.
[Rockwell AOI parameter and scan mode reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm010_-en-p.pdf)
[Rockwell major fault and AOI reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm014_-en-p.pdf)

## Recover a ladder arithmetic array fault

During whole-project ladder execution, ADD, SUB, MUL, DIV, MOD, NEG,
ABS and CPT can raise Type 4 Code 20 for an out-of-bounds source or
destination array subscript. If either fault handler clears the record,
the instruction skips its destination write. The rung continues at the
next instruction with the incoming power. A subsequent scan uses the
current subscript.

The calculation and result conversion still use the existing arithmetic
rules. Zero divisors and arithmetic overflow in the instruction's value
calculation follow the usual scan rollback. Subscript overflow can use
[Type 4 Code 20 recovery](#recover-an-array-subscript-overflow).

[Rockwell array subscript reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/index-through-arrays.html)

## Recover a ladder bitwise array fault

During whole-project ladder execution, an out-of-bounds array subscript
in AND, OR, XOR, NOT, MVM or BTD can raise Type 4 Code 20. If a fault
handler clears it, the instruction skips its destination write and the
rung resumes with the incoming power. This includes an indexed MVM mask
and a destination selected for a partial masked or bit-field write.

A later scan uses the current subscript and the existing instruction
rules for operand widths, masks and untouched bits. Unknown operand
values and other errors outside the modeled array fault follow the usual
scan rollback.

[Rockwell move and logical instructions](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/move-logical-instructions.html)
[Rockwell array subscript reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/index-through-arrays.html)

## Recover FLL, CLR and SWPB array faults

During whole-project ladder execution, a reached out-of-bounds array
subscript in FLL, CLR or SWPB can raise Type 4 Code 20. If either fault
handler clears it, the instruction skips its writes and the rung
continues. The next visit resolves the current array addresses.

FLL resolves the length and destination window before writing numeric
elements or aggregate records. A zero-length fill still checks the
destination and skips the source. A valid oversized length within the
emulator's limits still clips at the modeled logical array boundary.
Invalid lengths and errors outside the modeled array fault use scan
rollback.

[Rockwell FLL reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-fill-fll.html)
[Rockwell CLR reference](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/move-logical-instructions/clear--clr-.html)
[Rockwell SWPB reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/move-logical-instructions/swap-byte--swpb-.html)

## Recover contact, coil, ONS and comparison array faults

During whole-project ladder scans, a reached out-of-bounds array
subscript in XIC, XIO, OTE, OTL, OTU, ONS, EQU, NEQ, LES, LEQ, GRT, GEQ,
LIM, MEQ or CMP can raise Type 4 Code 20. If either handler clears it,
the emulator skips the instruction and passes its incoming rung power
to the next instruction. A faulting coil or ONS leaves the targeted bit
unchanged, including when the bit is part of an integer. The next visit
evaluates the instruction with the current array indices.

XIC, XIO, OTL, OTU and the comparisons skip their array operands when
incoming power is false. OTE and ONS still select their destination
when false. For example, if the handler repairs an invalid OTE subscript
on a false rung, the next visit can clear the selected bit.

[Rockwell array subscript reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/index-through-arrays.html)
[Rockwell OTE reference](https://www.rockwellautomation.com/en-pr/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/bit-instructions1/output-energize--ote-11.html)
[Rockwell major fault recovery reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-02/contents-ditamap/studio-5000-logix-designer/controller-properties/major-fault-state.html)

## Recover OSR and OSF array faults

During a whole-project ladder scan, an out-of-bounds storage or pulse
output subscript in OSR or OSF can raise Type 4 Code 20. If the pulse
output address faults after the storage write, the emulator restores
the original storage value before calling either handler. This also
restores unknown scalar storage and preserves adjacent bits in a packed
integer. The pulse output keeps its previous value.

When a handler clears the fault, the next instruction sees the incoming
rung power. A later valid execution can still emit the pending edge pulse
if the rung input differs from the retained storage in the required
direction. Valid executions still select the output after the storage
write. During prescan, an out-of-bounds destination uses the rule below.

[Rockwell OSR reference](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/bit-instructions1/one-shot-rising--osr-1.html)
[Rockwell OSF reference](https://www.rockwellautomation.com/en-za/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/bit-instructions1/one-shot-falling--osf-1.html)

### Skip coil and one-shot array faults during prescan

The v35 ControlLogix 5580 ladder profile skips OTE, ONS, OSR or OSF
when an omitted or out-of-bounds index prevents a prescan write.
Prescan continues with the next instruction without invoking a Program
or Controller fault handler. For OSR and OSF, the pulse destination
is evaluated after the storage write. If its index is omitted or out of
bounds, the emulator restores the original storage, including unknown
scalar values and adjacent bits in packed integers.

A selected packed bit still requires a known backing integer. Structural
validation still checks type, shape and permissions. If normal execution
reaches an unknown index, the scan rolls back. An out-of-bounds array index
still uses the Type 4 Code 20 path. Native partial-write behavior remains
unverified.

[Rockwell prescan fault reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm014_-en-p.pdf)

## Recover timer, counter and reset array faults

During whole-project ladder scans, an out-of-bounds record subscript
in TON, TOF, RTO, CTU, CTD or RES can raise Type 4 Code 20. If a fault
handler clears it, the emulator skips the instruction and continues
with incoming rung power. This applies on either rung state for timers
and counters. A false RES skips the live subscript.

The skipped instruction leaves record fields, timer timestamps,
counter edge bits and CONTROL incremental progress intact. A later
valid timer call uses the existing elapsed time since its last execution.
A later valid count checks the retained edge bit. RES applies to TIMER,
COUNTER and CONTROL. A valid CONTROL reset uses the same resolved address
to clear the record and its incremental file progress, even if clearing
POS changes the expression that selected it.

Unknown fields use scan rollback. Elapsed-time overflow in the modeled
v35 5580 [TIMER profile](ladder-timers.md#existing-clock-policy) saturates
the accumulator and completes the interval.

### Skip timer and counter array faults during prescan

In the v35 ControlLogix 5580 ladder profile, ordinary prescan skips TON, TOF, RTO,
CTU or CTD when an omitted or out-of-bounds index prevents record selection.
The saved records and index stay as loaded. Prescan continues with the next
instruction without invoking a Program or Controller fault routine.
Structural validation still checks record type, shape and write permissions.

In an authored ladder AOI Prescan routine, a missing index for a reached
TON, TOF, RTO, CTU, CTD or powered RES skips the rest of the AOI invocation.
Earlier initialization survives. The skipped instruction leaves the record
and any associated timing or file-operation state intact. RES on a false rung
still skips its live address. Required fields at a resolved address retain
their existing checks.

Earlier ladder logic can supply a missing index. Every reached normal call
to TON, TOF, RTO, CTU or CTD requires the live address, including on a false rung.
An unknown index rolls back the scan. An out-of-bounds index can raise
Type 4 Code 20 as described above. Native controller behavior remains unverified.

[Rockwell prescan fault reference](https://www.rockwellautomation.com/en-fi/docs/studio-5000-logix-designer/38-02/contents-ditamap/studio-5000-logix-designer/access-remote-i-o/clearing-a-major-fault-during-prescan.html)

### Recover a null AOI InOut access

In the v35 ControlLogix 5580 model, a reached null InOut can raise Type 4
Code 95 during AOI Logic or EnableInFalse. The Program fault routine can
handle access faults from `MOV`, `CLR`, ladder bit instructions,
[comparisons](numeric-comparisons.md) including `CMP`, `CPT`,
[scalar arithmetic and bitwise instructions](scalar-math.md),
[standalone math instructions](math-operations.md), `COP`, `CPS`, `FLL`,
`SIZE`, `TRN`, `TON`, `TOF`, `RTO`, `CTU`, `CTD`, powered `RES`,
[shifts and queues](control-operands.md), [sequencers](sequencer-operations.md),
[`MVM` and `BTD`](bit-transfer.md), [`FRD`, `TOD` and `SWPB`](numeric-conversions.md),
[`CONCAT`, `MID`, `FIND`, `INSERT` and `DELETE`](string-operations.md),
[`DTOS`, `STOD`, `LOWER`, `UPPER`, `STOR` and `RTOS`](string-conversions.md),
supported `GSV` and `SSV` attributes, [`AVE` and `STD`](array-statistics.md),
[`SRT`](array-sort.md), `FAL`, `FSC`, [`FBC` and `DDT`](file-bit-compare.md),
`DTR`, [`PID`](ladder-pid.md), [`ALMD` and `ALMA`](ladder-alarm.md), and
[`MSG`](ladder-message.md#ladder-aois).
The [Controller Fault Handler](#escalate-an-uncleared-program-fault) can also clear it
through the existing fallback. A flat DINT MajorFaultRecord stores
`6225924` (`16#005F_0004`) in word 2.

A clear resumes after the outermost AOI call with its incoming rung power.
The interrupted call skips its Output copies and retains completed local
and InOut writes. The fault detail identifies the routine, instruction and
operand. If `OSR` or `OSF` faults on its pulse destination, it restores
the storage bit before the handler runs, including within a packed integer.
An uncleared fault rolls back the scan.

Copies and fills resolve their source, destination and length before
changing the destination. A reached null operand leaves the entire window
intact, including for matching aggregate copies and fills. A timer fault
preserves the record and its last execution time. A counter fault preserves
the record and its edge history. A powered `RES` fault leaves the addressed
TIMER, COUNTER or CONTROL record unchanged. Shifts, queues and sequencers
restore their CONTROL state when a later operand faults. If an unload
reaches a null destination after moving the queue, it also restores the
queue slots before the handler runs. The next valid call can retry the same
pending edge or position. Masked moves, bit field moves and numeric
conversions leave their destinations intact when an operand is null.
A powered zero-mask `MVM` still checks operand addresses. String
operations resolve the required operands before writing the result. An
absent reference leaves the destination `LEN` and backing `DATA` unchanged,
including when a string is both an input and the destination. A null `GSV`
destination leaves the write window intact. A null `SSV` source leaves the
setting intact. A completed clock `SSV` survives a later fault that a handler
clears in the same normal scan. An authored prescan that faults discards
the staged clock change. [WallClockTime setter behavior](wall-clock-set.md)

`AVE`, `STD` and ladder `SRT` preserve the result, sort window and CONTROL
state when they reach a null operand. A fresh statistics instruction with
an oversized source window still checks the result address before latching
the extent error. A null result raises Code 95 before that latch changes.
False or inhibited calls skip data operands while keeping the instruction's
CONTROL rules.

`FAL` and `FSC` restore the CONTROL fields and any destination writes from the
interrupted call before entering the handler. Numeric mode keeps the work from
earlier scans, including when a pending chunk runs on a false rung. Incremental
mode keeps its previous progress so the next valid call can retry the pending
edge. The CONTROL reference is still needed to apply false-rung and latch
behavior. Data operands are resolved when an array element is processed.

`FBC` and `DDT` preserve both CONTROL records, result offsets and DDT reference
bits when a reached InOut is null. Prior completed enable edges keep their
offsets and bit updates. False and held calls can skip absent data arrays, and
a comparison with no mismatch skips an absent result array. Both CONTROL
addresses are required. `DTR` leaves the reference intact on a null operand
fault, including on a false rung that would refresh the reference.

`PID` resolves the required operands before changing the record, control
variable or solver history. A valid retry resumes from the last completed
sample. `ALMD` and `ALMA` preserve their records, pending commands and
qualification history when they reach a null operand. On a false rung, PID
and ALMA need only the record address. ALMD can evaluate its command operands
on either rung state.

A reached `MSG` with a null control raises Code 95 on either rung state.
It leaves configured MESSAGE records and existing requests alone. The
built-in prescan reset skips an absent control. A reached null MSG in
an authored Prescan routine stops startup and rolls back staged requests.

A false rung skips the operands of copies, fills, size checks, comparisons,
calculations, bit transfers, conversions, string operations, `GSV`, `SSV`, `XIC`, `XIO`,
`OTL`, `OTU`, `RES` and `SQI`. False or
held queue loads skip the payload. A zero-mask `SQO` skips its output.
Timers, counters, shifts, queues, `SQL`, `SQO`, `OTE` and one-shots can
still require a record or bit on a false rung. An ordinary prescan write
through a null operand stops startup.
Native execution remains unverified. [Rockwell general instructions reference, p. 155](https://hiteksol.com/wp-content/uploads/2024/09/Compact-Logix-Programming-Manual.pdf#page=155)

### Recover negative timing values

In the v35 ControlLogix 5580 model, a negative DINT PRE or ACC raises
Type 4 Code 34 when the rung is true for TON/RTO or false for TOF.
The fault is raised before the timer changes its record or last execution
time. The Program or Controller handler can read the record, repair the
tag and clear the fault. In a flat DINT record, word 2 holds
`2228228` (`16#0022_0004`).

A clear skips the current timer call and preserves incoming rung power.
The next valid call uses the elapsed time since its last successful
execution. For a timer in ladder AOI Logic or EnableInFalse, the fault
unwinds to the outermost AOI and skips the interrupted Output copies.
The fault detail identifies the timer's routine and opcode. An uncleared
fault rolls back the scan. False TON/RTO and true TOF follow their specified
output updates without checking PRE or ACC. Native timing, fault and controller
behavior remain unverified.

[Rockwell general instructions reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm003_-en-p.pdf)
[Rockwell timer and counter instruction reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/timer-and-counter-instructions.html)
[Rockwell RES reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/timer-and-counter-instructions/reset--res-.html)

## Read modeled Program minor faults

In a scheduled Standard ladder Program, use
`GSV(Program,THIS,MinorFaultRecord,FaultWords[0])` for the current Program or
supply a scheduled Standard Program name, such as `FastProgram`. Named reads
can address a different Task's Program. They see the record available when the
instruction executes. A later Task release can write a new record in the same
advance. The destination can be a window of 11 contiguous DINTs or the first
member of a fault-record UDT with a LINT or two DINT timestamp words, INT Type,
INT Code and DINT[8] Info.

With `ReportMinorOverflow` enabled, a modeled arithmetic overflow records
Type 4, Code 4 in the Program that executed the instruction. This includes
overflows from a called ladder routine or AOI and a recovered DINT subscript
overflow that also raised a major array fault.

[CONCAT and standalone string relations](string-operations.md#ladder-capacity-diagnostics)
record Code 51 in the calling Program when they execute inside a scheduled
ladder AOI. The caller can read the new record on the same scan. The
instruction fault is independent of `ReportMinorOverflow`. MID, DELETE, LOWER,
UPPER, DTOS and RTOS report Code 52 the same way when the result does not fit.
The emulator retains the destination and continues the rung. MID, DELETE,
LOWER, UPPER, FIND and INSERT use the same continuation when a source LEN
produces Code 51, retaining the previous result. FIND, INSERT, MID and DELETE
also record Code 56 for the qualified position and quantity errors and
continue the rung with the prior result. STOD and STOR record Codes 51 and 53
for oversized source LEN and numeric overflow. STOD clears the destination
and STOR keeps its prior REAL before the rung continues.

If a runtime index starts within a DINT array tag but fewer than 11 elements
remain, GSV leaves the whole destination intact and records Type 4, Code 7 in
the Program that executed it. The rung continues, `S:MINOR` is set, and the
controller's FaultLog records an instruction fault. This behavior is independent
of `ReportMinorOverflow`. Static undersized operands remain preflight errors.
An index outside the array follows the existing array-fault rules instead.

The next ladder instruction can read the record in the same scan. The timestamp
uses the software wall clock in UTC microseconds. The Info words remain unknown
because their native values have not been qualified.

A Program begins with an empty record. Its latest modeled minor fault persists
across successful scans and Run entry. Clearing `S:MINOR` clears the scan flag
and retains the record.

Use `SSV(Program,THIS,MinorFaultRecord,ClearWords[0])` or a Program name to
clear the selected Program's record. The source uses the same layouts as GSV
and must contain known zero Type and Code. The timestamp and Info fields are
ignored for this operation. A following GSV can read the empty record in the
same scan. Other Programs' records, the controller's FaultLog bits and event
count, and the current scan's `S:MINOR` flag retain their values. A later
minor fault in the cleared Program creates a new record.

If a live source index starts within a base DINT array but leaves fewer than
11 elements, the clear is skipped and the executing Program records Type 4,
Code 6. A different target Program keeps its existing record. With `THIS`,
the caller's record shows the new minor fault. The remainder of the rung runs,
`S:MINOR` is set, and the controller FaultLog counts the event. Statically
undersized sources still fail preflight. Out-of-bounds indices and full
sources whose Type or Code is unknown or nonzero follow the existing errors.

A fault later in the advance rolls back the clear, minor fault and tag writes.
A reset or reload establishes a new history. Arbitrary record writes and native
fault-record parity remain unverified for this ladder profile.
[Rockwell Major, Minor, and I/O Faults](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm014_-en-p.pdf#page=23)
[Rockwell Program object](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/access-the-program-object.html)
[Rockwell GSV and SSV fault codes](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/get-system-value--gsv--and-set-system-value--ssv-.html)
[Rockwell ladder GSV and SSV example](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm018_-en-p.pdf)

## Read and reset the controller minor-fault summary

A scheduled Standard ladder Program can access the controller-wide FaultLog
object with an empty instance:

```text
GSV(FaultLog,,MinorFaultBits,FaultBits);
GSV(FaultLog,,MinorEvents,FaultCount);
SSV(FaultLog,,MinorFaultBits,NewFaultBits);
SSV(FaultLog,,MinorEvents,ZeroCount);
```

Use DINT tags for the bitmap and INT tags for the event count. A modeled
instruction fault sets instruction-execution bit 4 and increments the count.
The software count stops at 32,767. Writing a bitmap replaces it, and writing
zero to MinorEvents resets the count. These operations leave the other
summary value, the Program fault records and `S:MINOR` independent. A
manual bit write does not increment the count. Other fault reasons have no
modeled event sources through this interface.

Changes are visible in the same scan, across Programs. A failed advance
rolls back both values and any GSV writes. The summary persists across Run
entry and supported routine replacement. Resetting the engine or loading
a project starts the summary at zero. These are simulated diagnostics.
[Rockwell FaultLog reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/input-output-instructions/access-the-faultlog-object.html)

## Recover shift and queue array faults

A reached out-of-bounds subscript in BSL, BSR, FFL, FFU, LFL or LFU
can raise Type 4 Code 20 in a whole-project ladder scan. The emulator
restores the CONTROL record and any queue elements moved by an unload
before calling the fault handler. If the handler clears the fault, the
next instruction sees the incoming rung power. A later valid call can
still use the retained EN or EU edge state.

This covers the selected CONTROL address, a reached array start, a
load or shift source, and an unload destination, including the write
on an empty unload. Valid unloads still resolve their destination
after moving the queue. False, held and full-load paths retain their
existing rules for when to read an address.

In an authored ladder AOI Prescan routine, an omitted index encountered by
these instructions skips the rest of the AOI invocation. The emulator restores
any changes the instruction made to CONTROL. An unload also reverses its queue
movement if that movement exposed an omitted destination index. Earlier
writes survive.

For v35 ControlLogix 5580 BSL and BSR, a positive LEN that exceeds the bits
remaining in the selected DINT array or array member raises Type 4 Code 20.
The emulator preserves the array and the prior CONTROL state, then sets ER
before entering the handler. A cleared fault leaves the edge available for
the next scan.

FFU and LFU also raise Type 4 Code 20 when a reached unload edge has a LEN
that extends past the selected array or array member, including the
empty-queue path. The queue, destination and prior CONTROL state are retained.
LFU overruns and FFU member overruns set ER for the handler.

In this profile FFL and LFL check the reached slot at the selected array
start plus POS. This includes an array member of a structure. A slot that
fits can load even if LEN extends past the array. An out-of-bounds slot
raises Type 4 Code 20 before reading the source or writing the slot. On a
member extent fault, FFL and LFL set CONTROL.ER after restoring the prior
CONTROL state. The handler can repair POS or the array start so the next
scan can retry the same edge.
Emulator work limits and unknown consumed values use scan rollback.

[Rockwell general instructions reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm003_-en-p.pdf)
[Rockwell FFU reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/array--file--shift-instructions/fifo-unload--ffu-.html)
[Rockwell LFU reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/array--file--shift-instructions/lifo-unload--lfu-.html)
[Rockwell FFL reference](https://www.rockwellautomation.com/en-dk/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array--file--shift-instructions/fifo-load--ffl-.html)
[Rockwell LFL reference](https://www.rockwellautomation.com/en-za/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/array--file--shift-instructions/lifo-load--lfl-.html)

## Recover sequencer array faults

An omitted index reached by SQI, SQO or SQL in an authored ladder AOI Prescan
routine skips the rest of the AOI invocation. The interrupted instruction
undoes its CONTROL changes, including any advance of POS that exposed an
omitted input or output index. Earlier initialization survives.

A reached out-of-bounds subscript in SQI, SQO or SQL can raise Type 4
Code 20 in a whole-project ladder scan. This includes subscripts that
select the CONTROL record, table start, mask, source or destination.
Before either fault handler runs, the emulator restores the CONTROL
fields, including POS, EN, DN and ER. A skipped instruction leaves the
table and destination untouched.

If the handler clears the record, the next instruction receives the
incoming rung power. A later valid call uses the retained edge state
and position. For example, a held SQO can write the same row to a
repaired destination without advancing again. A zero mask still checks
the reached row address and skips the live compared source or destination.

For SQL, a reached row beyond the selected array or member also raises
Type 4 Code 20 before the source is read. A row that fits can be taught
even when LEN extends beyond the table. A cleared fault preserves the
saved position and enable state for the next call. A member row overrun also
sets ER after restoring the prior CONTROL state. SQI and SQO set ER
and skip data access when their reached row overruns the table. SQI also
returns false. An out-of-bounds starting subscript still raises Type 4
Code 20.

[Rockwell general instructions reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm003_-en-p.pdf)
[Rockwell SQO reference](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/sequencer-instructions/sequencer-output--sqo-.html)
[Rockwell SQL reference](https://www.rockwellautomation.com/en-cz/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/sequencer-instructions/sequencer-load--sql-.html)
[Rockwell 5580 replacement guide](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm100_-en-p.pdf#page=177)

## Skip out-of-bounds CONTROL records during prescan

In the v35 ControlLogix 5580 ladder profile, prescan skips an out-of-bounds
CONTROL selection in BSL, BSR, FFL, FFU, LFL, LFU, SQL, SQO, AVE, STD,
FBC or DDT. The instruction leaves its records intact, and prescan
continues without running a Program or Controller fault handler.
FBC and DDT can load with a saved out-of-bounds indirect CONTROL index.
Load validation still checks writable CONTROL structure and known storage
roles. Prescan resolves both actual records and checks that they are distinct
before updating either one.

A missing CONTROL field still fails when the instruction needs it.
Normal scans resolve the live index and use the existing Type 4 Code 20 path
for out-of-bounds indices. Native controller behavior remains unverified.

[Rockwell prescan fault reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-02/contents-ditamap/studio-5000-logix-designer/controller-properties/major-fault-state.html)

### Omitted shift and queue CONTROL indices

In the v35 ControlLogix 5580 emulator, an index omitted from an export can
leave the CONTROL address unavailable during BSL, BSR, FFL, FFU, LFL or LFU
prescan. The instruction leaves the saved CONTROL records untouched, and
prescan continues. Earlier ladder logic can supply the index before the
first reached call. Queue prescan still checks LEN and POS when it can
resolve the record. During a normal scan the instruction needs a valid
CONTROL address, including on a false rung. A missing live index rolls back
that scan.

### Omitted sequencer and statistics CONTROL indices

In the v35 ControlLogix 5580 emulator, SQO, SQL, AVE and STD also skip
their prescan writes when an omitted index prevents them from selecting
a CONTROL record. Prescan continues on the following instructions.
When the record is known, SQO and SQL set EN, AVE reads ER and applies its
history-dependent flag reset, and STD clears EN, DN and ER. Each instruction
requires a valid CONTROL address when reached during a normal scan, including
on a false rung. A missing live index rolls back that scan.

### Omitted FBC and DDT CONTROL indices

FBC and DDT can load when the L5X omits the indirect index for either the
compare or result CONTROL. Load validation checks the declared type and
write permissions. If prescan cannot resolve either address because an
index is omitted, it leaves both saved records intact and continues.
When prescan resolves both records, it checks that they are distinct before
clearing any fields. A normal scan requires both addresses when it reaches
the instruction, even on a false rung. Earlier ladder logic can write the
missing index. A still-unknown index rolls back the scan.

## Recover file arithmetic and search array faults

In an authored ladder AOI Prescan routine, an omitted array or packed-bit
index reached by FAL or FSC skips the rest of that AOI invocation. The
interrupted call restores its CONTROL state and any FAL destination writes,
including a destination written on several rows. Earlier calls keep their
writes and INC progress. A pending FAL arithmetic retry survives the skip.
If a required value is missing at a resolved address, prescan rolls back.

A reached out-of-bounds array subscript in FAL or FSC can raise Type 4
Code 20 in a whole-project ladder scan. This covers ALL, numeric and
INC modes. Before either fault handler runs, the emulator restores the
CONTROL record and any FAL destination values written during that call.
Completed work from earlier calls remains available.

When a handler clears the fault, the next instruction receives the
incoming rung power. An active numeric call can still run on a false
rung. A failed INC iteration leaves its position, pending edge and
private progress as they were before the call. The next valid call
can retry that element.

### Recover a negative file cursor

When a FAL or FSC call reaches iteration with negative CONTROL.LEN or
CONTROL.POS, the emulator raises Type 4 Code 21 before processing any
element. The Program fault routine can capture and selectively clear
that record, or the Controller Fault Handler can clear it when the
Program routine leaves it uncleared. For the flat DINT record,
`FaultWords[2]` contains `1376260` (`16#0015_0004`).

A clear skips the faulting call, preserves incoming rung power and
allows the next scan to use any cursor correction written by the
handler. A missing clear rolls back the scan. Unknown fields, a
nonnegative POS beyond LEN and arithmetic overflow use the existing
scan rollback path. Native Studio and controller behavior remain
unverified.

[Rockwell FAL reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-arithmetic_logic-fal.html)
[Rockwell FSC reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/array-file-misc-instructions/file-search-and-compare-fsc.html)

## Recover bit diagnostic and data transition array faults

If an authored ladder AOI Prescan routine reaches an omitted index in
FBC or DDT, it skips the rest of that AOI invocation. The interrupted
call restores both CONTROL records, including a result cursor reset
before an omitted result index was reached. Earlier AOI initialization
survives. A matching comparison never selects the result array.

A reached out-of-bounds subscript in FBC, DDT or DTR can raise Type 4
Code 20 during a whole-project ladder scan. FBC and DDT also raise this
fault when a reached source or reference bit or a reached result position
falls outside the selected array or member. They resolve the result array
on the first mismatch, before writing offsets or changing reference bits.
Before the handler runs, the emulator restores both CONTROL records and
any result offsets or DDT reference bits written in that call. It sets
compare ER for an input overrun or a result slot beyond the selected array
member. Writes from earlier enable edges remain available.

DTR skips its reference write if an indexed source, mask or reference
faults. Recovery applies when a true scan compares the reference and when
a false scan refreshes it. In each instruction, a cleared fault passes
the incoming rung power to the next instruction. A repaired FBC or DDT call
retries from the restored position and clears compare ER when it starts.

During prescan, DTR skips the reference write when an omitted or
out-of-bounds subscript prevents selection of the source, mask or reference.
Prescan continues without invoking a user fault handler. A reached unknown
subscript rolls back a normal scan. False and true runtime scans still use
the recovery above for out-of-bounds subscripts.

A DTR reached in an authored ladder AOI Prescan routine skips the rest of
that invocation when it cannot resolve an omitted index. The instruction
has made no reference write, and earlier AOI initialization survives.

[Rockwell FBC reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/special-instructions/file-bit-comparison--fbc-.html)
[Rockwell DDT reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/special-instructions/diagnostic-detect--ddt-.html)
[Rockwell DTR reference](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/special-instructions/data-transition--dtr-.html)

## Recover sort and statistics array faults

In an authored ladder AOI Prescan routine, an omitted index reached by
AVE, STD or SRT skips the rest of the AOI invocation. Earlier initialization
survives, and the skipped instruction leaves the result, array and CONTROL
fields intact. AVE and STD still check the result address before latching
a selected window's extent error.

A reached out-of-bounds subscript in SRT, AVE or STD can raise Type 4
Code 20 during a whole-project ladder scan. This includes an indexed
CONTROL record, the start of the selected array dimension and the
result address for AVE or STD. Address selection happens before data
or CONTROL writes, so a handler sees the values from before the call.

When a handler clears the record, the next instruction receives the
incoming rung power. A later valid call can still sort the selected
window or calculate its result on the retained edge. False or
inhibited calls continue to skip live array and result operands
according to the instruction. The CONTROL address is still required.

SRT also raises Type 4 Code 20 when LEN extends beyond the selected
array dimension or member. The handler sees the original array and cursor.
A member overrun sets CONTROL.ER before the handler runs. After repairing
the range, clear ER to retry on a later call.
Unknown consumed values use scan rollback. [AVE error latches](array-statistics.md#ave-error-latches) and
[STD range overruns](array-statistics.md#std-range-overruns) preserve results
and continue without invoking a fault handler, including when LEN exceeds
the selected dimension of a matrix or cube.
The recovery path applies to ladder execution.

### Recover negative sort and deviation cursors

A reached negative CONTROL.LEN or CONTROL.POS in ladder SRT or STD
raises Type 4 Code 21 before sorting or writing the deviation. The
Program or Controller handler can clear the record and continue the
rung with its incoming power.

SRT sets CONTROL.ER before the handler runs. If the fault is cleared,
the ER bit stays set until logic clears it. Fix LEN/POS and clear ER
before the sort can run again. STD leaves its CONTROL and result
unchanged before the handler runs. The next eligible scan can use a
corrected cursor.

An uncleared fault rolls back the scan, including any SRT ER write.
Other invalid cursors, including unsupported positive positions and
AVE cursor errors, use scan rollback. This recovery covers whole-project
ladder. Native Studio and controller behavior remain unverified.

[Rockwell STD reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions/file-standard-deviation-std.html)
[Rockwell SRT reference](https://www.rockwellautomation.com/en-il/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/array-file-misc-instructions/file-sort-srt.html)
[Rockwell array and file instructions reference](https://www.rockwellautomation.com/en-dk/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/array-file-misc-instructions.html)

## Recover BCD, size and truncation array faults

A reached out-of-bounds subscript in FRD, TOD, SIZE or TRN can raise
Type 4 Code 20 during a whole-project ladder scan. This includes indexed
sources and destinations, as well as an indexed dimension tag in the
emulator SIZE extension. If a handler clears the fault, the instruction
skips its result write and the next instruction receives incoming rung
power. A later valid call uses the current operand values and indices.

False rungs skip live operands. Reached unknown values, invalid BCD
ranges, and SIZE dimensions outside the selected array rank use scan
rollback. This recovery applies to ladder calls.

[Rockwell array subscript reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/index-through-arrays.html)

## Recover standalone math array faults

A reached out-of-bounds subscript in SQR, XPY, LN, LOG, DEG, RAD, SIN,
COS, TAN, ASN, ACS or ATN can raise Type 4 Code 20 during a whole-project
ladder scan. Recovery covers indexed sources, either XPY operand and
indexed destinations across the float32, binary64 and exact integer
profiles. When a handler clears the fault, the instruction skips its
result write and the next instruction receives the incoming rung power.

A later valid scan evaluates the current operands. False rungs skip live
operands. Unknown consumed values, invalid math domains, nonfinite
results and overflow use scan rollback.

[Rockwell array subscript reference](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/index-through-arrays.html)

## Recover string operation and conversion array faults

A reached out-of-bounds subscript in CONCAT, MID, DTOS, STOD, FIND, INSERT,
DELETE, LOWER, UPPER, STOR or RTOS can raise Type 4 Code 20 during a
whole-project ladder scan. Recovery covers indexed sources, positions,
quantities and destinations. When a handler clears the fault, the instruction
skips its string or numeric result write and passes incoming rung power to the
next instruction. A skipped string result keeps its LEN and every DATA byte.

A later valid scan evaluates the current operands. False rungs skip live
operands. [Ladder string diagnostics](string-operations.md#ladder-capacity-diagnostics)
describe which Type 4 Codes 51, 52, 53 and 56 can continue. Unknown consumed
values, invalid numeric text and other unhandled errors roll back the scan.
Structured Text uses transactional rollback for these faults.

[Rockwell ASCII string instructions](https://www.rockwellautomation.com/en-id/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/ascii-string-instructions.html)

## Recover GSV and SSV array faults

In an authored ladder AOI Prescan routine, an omitted GSV destination or
SSV source index skips the rest of that AOI invocation. GSV leaves the
destination window intact, and SSV leaves the setting unchanged. Earlier
initialization writes survive. A valid WallClockTime setting is staged
until prescan succeeds.

During a whole-project ladder scan, an out-of-bounds subscript in a GSV
destination or an SSV source can raise Type 4 Code 20. If a fault handler
clears the record, GSV skips the complete destination write and SSV leaves
the system setting untouched. The next instruction receives the incoming
rung power. A later enabled scan resolves the operand again.

False rungs skip live indices. A valid starting subscript with too few
contiguous elements, invalid settings, and unavailable values still use
scan rollback. Structured Text retains its existing rollback behavior.

[Rockwell GSV and SSV reference](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/get-system-value--gsv--and-set-system-value--ssv-.html)

## Recover PID and alarm array faults

A PID reached in an authored ladder AOI Prescan routine skips the rest of
the AOI invocation on an omitted operand index. The interrupted call keeps
its record, output and solver history intact. Earlier calls retain their
completed samples. ALMD and ALMA also skip the rest of the invocation if a
reached index is omitted. Alarm state, pending commands and earlier samples
remain intact. A missing required value at a resolved address still rolls
back prescan.

A cleared Type 4 Code 20 in PID, ALMD or ALMA skips the instruction in a
whole-project ladder scan. PID retains its record, control output and last
solver sample. ALMD and ALMA retain the alarm record, pending operator
commands, and timing or edge history. The rest of the rung receives the
incoming rung power. On a later scan, the instruction uses the current
operands with its last committed history.

Built-in PID prescan and false rungs select only the PID record to clear .EN.
Prescan leaves the record intact if an omitted or out-of-bounds index prevents
selection. It continues without invoking a user fault handler. A reached
unknown index rolls back a normal scan. False and true runtime calls retain
the recovery above for out-of-bounds indices.
ALMD still processes command operands on a false rung. ALMA skips live input and
command operands there. Invalid gains, invalid alarm configuration that
raises a model error, and other failures keep the existing scan rollback
behavior.

[Rockwell PID execution table](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/special-instructions/proportional-integral-derivative--pid-.html#execution)

## Recover FOR array faults

A reached out-of-bounds subscript in a ladder FOR index, initial value,
terminal value or step can raise Type 4 Code 20. If the fault handler clears
it, FOR ends the invocation and the next instruction receives the incoming
rung power. An entry fault preserves the original index, including when
the first terminal or step lookup fails after index initialization.

Once the body has run, a fault in a later terminal or step lookup preserves
completed routine writes and prior index increments. A failed step lookup
does not increment the index. The handler sees the index and body writes
at the point of failure. A later scan starts a new invocation.

Array faults inside the called routine follow that routine's instruction
rules. Unknown values, DINT overflow, and budget exhaustion still roll
back the scan. See [FOR sampling and lifecycle](ladder-loops.md#runtime-selected-operands).

## Escalate an uncleared Program fault

For a modeled array fault, the assigned Controller Fault Handler runs
when the Program fault routine finishes without clearing the record or
when the source confirms that the Program has no assigned fault routine.
The controller handler and its ladder subroutines can use `THIS` or
the handler Program's name to access the active simulated record. It
retains the original Type 4 Code 20 and timestamp. The origin Program
and routine are recorded in the browser's recovery data.

The controller handler uses its own subroutine stack and runs with
`S:FS` false. Both stages share the faulting scan's instruction budget.
If the controller handler clears the record, execution resumes after the
failed instruction and the scan commits both handlers' diagnostic writes.
A handler execution error or an uncleared fault rolls back the scan.
The browser names the routine that cleared the fault.

[Rockwell controller fault handler configuration](https://www.rockwellautomation.com/en-no/docs/studio-5000-logix-designer/37-00/contents-ditamap/studio-5000-logix-designer/controller-properties/configure-a-controller-fault-handler-program.html)

## Simulated I/O fault capture

A complete v35 ControlLogix 5580 export can assign one enabled, unscheduled
Standard Program through Controller `MajorFaultProgram`. Its ladder main
routine executes once when a simulated Type 3 Code 16 or Code 23 fault
latches. The routine runs outside normal task scheduling and prescan. Its
tag writes and trace are recorded at the current scan and simulated time.
The next prescan or scan replaces the trace. If the routine fails, the journal
rolls back its tag writes and the emulator restores the previous trace. The original
I/O major fault remains latched, and its `handler` record reports the
routine, status and any error.

The handler profile accepts contacts, coils, compares, MOV, CLR, ADD, SUB,
MUL, DIV, AFI, NOP and the listed GSV reads. The handler can read named Module
EntryStatus, FaultCode and FaultInfo. To capture the active fault record,
declare a writable DINT array and use its first element.

```text
GSV(Program,THIS,MajorFaultRecord,FaultWords[0]);
```

The read writes 11 DINT words. Words 0 and 1 hold the low and high halves
of the emulator UTC timestamp in microseconds. Word 2 holds Type in its
low half and Code in its high half. The eight fault-specific Info words
are unknown. The browser and HTTP fault record retain the injected module
code and information independently. The read is available inside the
executing handler. Additional I/O fault types and native handler references
remain open.
The existing recovery control can clear a fault after the simulated
connection is restored.
[Rockwell Major, Minor, and I/O Faults manual](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm014_-en-p.pdf)
[Rockwell Program object reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/access-the-program-object.html)

## Call ladder diagnostic subroutines

The handler main can use JSR to call ladder routines in its own Program.
Calls use the normal JSR/SBR/RET rules for typed parameter copies, with a
25-call limit and an instruction budget shared by the handler. Recursive
calls, calls to the main routine and unsupported instructions in called
routines block project execution during validation.

Called routines can read or clear the active MajorFaultRecord just like the
main. Their tag writes, including input and return copies, and a pending
fault clear commit together when the main finishes. An error anywhere in
the call chain discards those writes and its trace. Handler routines stay
outside normal task scheduling, prescan and the isolated routine harness.

[Rockwell JSR, SBR and RET reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm003_-en-p.pdf)

## Read and clear a structured fault record

A user-defined record can declare either a scalar LINT timestamp or two
scalar DINT words in low/high order. Declare scalar INT Type and Code
next, then a one-dimensional DINT[8] Info array. The member names may
vary. Use the record's first timestamp member as the GSV destination or
SSV source. The selected record can be a scalar tag or an element of
an array. The simulator validates the entire declared layout, including
visible members and array extent, before writing any fields.

For a record whose first member is `Timestamp`, these rungs capture
the fault and clear only Type 3 Code 16.

```text
GSV(Program,THIS,MajorFaultRecord,FaultRecord.Timestamp);
EQU(FaultRecord.Type,3)EQU(FaultRecord.Code,16)CLR(FaultRecord.Type)CLR(FaultRecord.Code)SSV(Program,THIS,MajorFaultRecord,FaultRecord.Timestamp);
```

The split timestamp form uses its low word as the operand. Info words
remain unknown in either layout. Both INT fields must contain known zeros
to request a clear. The existing handler commit and rollback rules apply.
[Rockwell fault-record structure and operand guidance](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm014_-en-p.pdf)
[Rockwell LINT timestamp layout](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/access-the-program-object.html)

## Clear an active fault in ladder logic

In the same controller handler, use SSV with THIS or the current handler
Program. For an 11-word DINT source, the packed Type and Code word must be
known zero. For example, after reading the active fault, this rung clears
only Type 3 Code 16.

```text
EQU(FaultWords[2],1048579)CLR(FaultWords[2])SSV(Program,THIS,MajorFaultRecord,FaultWords[0]);
```

The clear commits only after the handler completes. A later failure rolls
back the pending clear and handler writes. A reached SSV with an unknown
or nonzero Type/Code word fails the handler. A GSV in the handler after a
valid SSV sees zero Type and Code. The remaining record words stay read-only.

A cleared 3/16 continues Run at the next scan without another prescan. A
cleared 3/23 lets the current Run request proceed through prescan. The
simulated connection still reports the applied fault, so another
Program-to-Run request can raise a new 3/23. The browser and
`controller.last_cleared_module_fault` report the latest programmatic clear
for the current simulation, with the original type, code and diagnostics.
[Rockwell programmatic fault clearing example](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm014_-en-p.pdf)

## Null native Controller handler references

Version `.111` adds reference-backed reads for absent Controller Power Loss
(attribute 1) and Fault Routine (attribute 6) handlers in native compatibility
mode. A successful v35 reference upload establishes four-byte values for both
fields, including an all-zero null. Nonzero physical references are not copied
or interpreted by the emulator.

## Source and scope

A null is available only when the complete controller export proves that the
corresponding handler is absent. Configured names, UID-only declarations,
context exports, missing source sections and ambiguous case/namespace variants
keep that field unavailable. Ordinary endpoint attributes remain unchanged.
Single reads and ordered lists share the same four-byte value; duplicate list
entries preserve their widths and positions. Setters remain denied.

Connectivity describes `handler_reference_encoding: null_uint32_only`, a
four-byte width and `configured_handler_references: false`. The native reference profile only serves proven null references.

## Aggregate profile

The Controller instance `Get Attributes All` read supports one observed
16-byte profile when both handlers are proven absent:

| Field | Bytes | Model source |
| --- | --- | --- |
| Communications time slice | 2 | Existing source value or declared compatibility default |
| Fault Routine reference | 4 | Proven absent handler |
| Power Loss reference | 4 | Proven absent handler |
| Run Mode Inhibit | 2 | Current programming lease state |
| Connection ID | 2 | Existing anonymous model slot value |
| Opaque zero trailer | 2 | Observed profile constant; meaning remains unresolved |

The trailer does not establish another controller attribute or runtime state.
The aggregate requires an instance path without an attribute and an empty
request body. Incomplete source or a configured handler returns an error.
Changing the owning lease's inhibit state changes the aggregate's inhibit
field; clearing the lease clears it. These reads do not change tags or scans.

The independent inventory reader retains the aggregate bytes and identifies
only an exact successful four-byte zero as `NULL_UINT32`. Other handler replies
stay unresolved. It does not convert opaque references into native addresses.

## Validation boundary

The reference upload includes successful handler and aggregate responses.
Nonzero configured native references remain unavailable. Synthetic source checks, independent signed TCP reads and inventory
tests cover null widths, duplicate lists, withheld configured/context data,
malformed scope/payload, live inhibit readback and unchanged tag/scan state.

The isolated SDK upload receives successful null-handler list reads. A second
case receives the 16-byte aggregate successfully, without the earlier fallback
list. Both still report `RxCsE_UPLOAD_OF_CONTROLLER_COLLECTION_FAILED`.
Successful object replies do not establish successful SDK collection or identify
its remaining cause. Native Offline, endpoint cleanup and source/model
preservation pass without a reported fatal fault. A separate native Go Online/
Go Offline case passes.

Full upload/download, configured handler references, native tag addresses and
Test/Untest/Assemble remain unfinished. The previous Template metadata fault
hypothesis is not retried. Private captures, projects and native references are
not distributed with the repository.
