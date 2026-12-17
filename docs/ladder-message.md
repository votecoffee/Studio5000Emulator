# Ladder and Structured Text MSG

LogixLab models CIP Data Table Read and Write for numeric and time/date tags,
matching strings, TIMER, COUNTER, and CONTROL records, and user-defined records. It
also models bounded CIP Generic reads of Identity,
Wall Clock Time, Time Sync, Controller change detection, the Port Object,
the TCP/IP Interface Object and the Ethernet Link Object in whole-project
v35 ControlLogix 5580 execution. It transfers values between tags
in the current project. The `MSG` faceplate shows the
message control and its `EN`, `DN` and `ER` bits.

## Program InOut connections

A Standard Program can bind a writable scalar MESSAGE InOut to a configured
controller-scoped MESSAGE. Use the parameter name in ladder or Structured Text
MSG, GSV and SSV, or pass it to a ladder AOI's writable MESSAGE InOut. For
example, bind a parameter named `ReadPort` to the controller's configured
`ReadControl` and call `MSG(ReadPort)`. Reads of `ReadPort.DN` and
`ReadControl.DN` see the same flags.

The configured controller tag owns the message queue, settings and status.
Prescan uses that tag, and a failed advance rolls back the transfer and its
status together. The connection requires the whole controller tag and a
writable parameter.

[Rockwell Program InOut bindings](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm021_-en-p.pdf#page=23)

## Ladder AOIs

A ladder AOI can use a configured scalar MESSAGE through a writable InOut
parameter. The control may be controller-scoped or local to the calling
Program. Queue state and status bits follow that control record across AOI
calls. The configured local data must also be in scope for the caller.
The faceplate shows the bound MESSAGE tag below the authored operand.
Select the instruction to see the live queue bits, transfer length and
hexadecimal error codes for that instance.

Use the same InOut as the Message instance in ladder GSV and SSV to read
or set ConnectionPath, UnconnectedTimeout, ConnectionRate, or
TimeoutMultiplier. ConnectionRate and TimeoutMultiplier require a connected
control. A later GSV or MSG in the same call sees changes made by SSV.
A request already queued keeps its captured route and timing. If the advance
faults, attribute changes, readbacks, and queue changes roll back together.

A MSG in the AOI's Logic routine resets its bound control during built-in
prescan. If an authored Prescan routine queues a request, a successful Run
transition retains it for service on the next normal advance. Load previews
and failed prescans discard their staged requests.

A scalar MESSAGE InOut used by MSG may be declared `CanBeNull`. The built-in
prescan reset skips a null binding. A reached MSG in normal ladder execution
raises [Type 4 Code 95](controller-handlers.md#recover-a-null-aoi-inout-access)
on either rung state and leaves existing requests in service. To bypass the
instruction entirely, branch around it with a nullable-reference check. An
authored Prescan MSG that reaches a null binding still stops startup. These
rules describe the emulator's in-process message model.

## Structured Text attributes

Structured Text GSV and SSV support the same four Message attributes in
ordinary Program routines and through a writable MESSAGE InOut in an AOI.
For example, pass a DINT tag containing a timeout in microseconds to
`SSV(Message, ReadControl, UnconnectedTimeout, ReadTimeoutUs);`.
The following GSV reads the new setting. A ladder or ST MSG called later in the
scan uses it when it queues a request.

A skipped branch does no attribute I/O. A reached instruction with too
few cells in a live base-array path window reports the existing minor fault
without changing the route or readback. A later scan fault rolls back changes.
The emulator checks FOR limits and increments against the fields or cells
that these instructions can write. It treats aliases and live selectors
conservatively when they might address an overlapping cell.

## Structured Text message calls

Use `MSG(ReadControl);` with a configured MESSAGE tag. For example, clear
a BOOL request flag after calling the instruction so it runs once per request.

```text
IF SendRead THEN
    MSG(ReadControl);
    SendRead := FALSE;
END_IF;
```

An admitted ST request uses the same queue, routes and transfers as ladder.
It continues while the statement is skipped. A second call while it is busy
leaves the active request in service. Completion clears `EN` and sets `DN`
or `ER`, so a later trigger can submit a new request. If the simulator's
queue or throttle is full when called, ST reports `ER` with `ERR=16#0002`
and allows a later call to retry. A fault rolls back both the transfer and its
status. Prescan resets the control and pending request. Native timing and
admission parity remain unverified. [Rockwell MSG reference](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-02/contents-ditamap/instruction-set/input-output-instructions/message--msg-.html)

## Try it

1. Open **Examples → Message lab** and set `SendRead` to `1` in Tag Watch.
2. Step once to queue the read. `ReadControl.EW` and `ReadControl.EN` are set.
3. Step again to start it. `ReadControl.ST` is set and `EW` clears.
4. Step a third time. `ReadValue` changes to `17` and `ReadControl.DN` is set.
5. Set `SendWrite` to `1` and step three times. The write changes `VirtualValue`
   to `42`. Step with `SendRead` false, then set it true and step three times to
   read the new value.

To cancel a read, set `CancelRead` for the scan that queues or starts it. The
sample latches `ReadControl.FLAGS.8`, which is the same bit as `ReadControl.TO`.
At the next step the message completes
with `ER` set, `ERR` equal to `16#00FE`, and the destination retains its value.
Clear `CancelRead` and scan `SendRead` false before issuing another read.

Set `SendConnectedRead` to 1 and step four scans. CachedReadControl opens
a modeled connection and reads 17 into ConnectedValue. Scan the trigger
false, then set it true again. The repeated request takes three scans
because it reuses the cached connection.

After that read completes, clear SendConnectedRead and set
ReleaseConnectedCache for one scan. Rung 23 unlatches
CachedReadControl.EN_CC and releases the retained connection. Clear
ReleaseConnectedCache and set EnableConnectedCache for one scan. Rung 24
latches the bit again. The next read opens a new connection in four scans
and retains it for subsequent reads.

On a fresh Message Lab, set ApplyConnectedTiming and step once. Rung 22
writes a ConnectionRate of 2,500 microseconds and a TimeoutMultiplier of
zero, then reads both settings back into ConnectedRateEcho and
ConnectedMultiplierEcho. Clear ApplyConnectedTiming, trigger the connected
read and step four times at the default 10 ms. The response expires with
ERR 16#00FE. To let the next request finish, clear SendConnectedRead, set
ConnectedMultiplier to 1, apply the settings for one scan and trigger again.
A request that was already queued retains the settings it captured.

On a fresh Message Lab, enable ApplyMessageRoute for one scan. Rung 25
copies LocalMessageRoute into CachedReadControl.Path. Its two bytes select
port 1 and the project controller's slot 0. Clear ApplyMessageRoute and
trigger a read to use this route. Set LocalMessageRoute.DATA[1] to 1 and
apply the route again to select an unsupported slot. The next request
returns ERR 16#0005 and keeps the previous destination value.

ApplyPathBuffer runs the same route change through the Message object on
rung 26. SSV consumes the count and path in MessagePathBuffer. GSV then
writes the live route into MessagePathEcho. The first four bytes are
`[2, 0, 1, 0]` for slot 0 and the rest of the output buffer is zero.
Change MessagePathBuffer[0] to 0 to select THIS on the next request.

With EtherNet/IP enabled, Message Lab can also address the emulator by
its own IPv4 address. Set PortReadControl.Instance to 2 and Attribute to
7, then trigger SendPortRead and step three times. PortReply contains the
encoded port 2 route and PortReadControl.DN_LEN gives its byte count.
Set MessagePathBuffer[0] to that count and MessagePathBuffer[1] to zero,
then copy the returned bytes into MessagePathBuffer starting at index 2.
Pulse ApplyPathBuffer for one scan before triggering SendConnectedRead.

Set `CaptureReadFlags` and `SendRead` on a fresh Message Lab and step three
times. The ladder MOV copies the current `ReadControl.FLAGS` into
`ReadFlagsSnapshot` each scan. The INT word is 132 (EN and EW), then 192
(EN and ST), then 160 (EN and DN).

For the typed examples, set SendTyped to 1 and step three times. The read
copies 2.5 and -7.25 from the program-scoped Samples array into RealReadback.
The write copies the exact LINT value 9007199254740993 into the program-scoped
WideTarget tag. Look for RealReadControl.DN and WideWriteControl.DN in Tag Watch.

Set SendExtendedNumeric to 1 and step three times. DoubleReadControl reads
1.0000000000000002 and negative zero into DoubleReply[1] and DoubleReply[2].
DoubleReply[0] stays at -99.0. UnsignedWriteControl copies the maximum ULINT
value, 18446744073709551615, into UnsignedReply. The controls report eight
and four words in DN_LEN, respectively.

Set SendTimeData to 1 and step three times. TimestampReadControl reads two
LDT values one nanosecond apart into TimestampReply[1] and TimestampReply[2].
DurationWriteControl writes −1,501 microseconds to DurationReply. The
controls report eight and two words in DN_LEN, respectively.

Set SendGridRead to 1 and step three times to read three DINTs across a
row boundary. GridReadback[0,2], GridReadback[1,0] and GridReadback[1,1]
receive 30, 40 and 50 from the program-scoped Grid. The adjacent -1
sentinels stay in place and GridReadControl.DN_LEN reports six words.

Set SendLocalMessages to 1 in a fresh Message Lab and step three scans.
The program-local LocalReadControl reads VirtualValue into
Program:MainProgram.LocalInbox[1]. LocalWriteControl sends the program's
LocalOutbox value of 73 to the controller tag LocalEcho. Both local
buffers have External Access set to None.

Set SendRecord to 1 and step three scans to send the complete MessageRecord
to the program-local RecordInbox and to RecordEcho. Inspect their Batch,
Lot, Ready, Samples and Quality fields in Tag Watch. The bundled record
uses a 32-byte modeled layout, so both controls report 16 words.

Set SendTimedRecord to 1 and step three scans to copy TimedRecordSource to
TimedRecordReply. The complete UDT includes an LREAL measurement, an LDT
timestamp, a TIME32 duration, and a nested TIME array. TimedRecordControl
reports 24 words for the 48-byte modeled record, including alignment padding.

Set SendLabelledRecord to 1 and step three scans to copy LabelledRecordSource
to LabelledRecordReply. The record contains a standard STRING title and a
nested array of five-character custom strings. LabelledRecordControl reports
58 words for the 116-byte modeled record.

Set SendFlagRecord to 1 and step three scans to copy the 64-element BOOL
array and its neighboring fields into FlagRecordReply. Bits 0, 31, 32,
and 63 are set. FlagRecordControl reports eight words for the 16-byte
modeled record.

Set SendStatusRecord to 1 and step three scans to copy a record with nine
consecutive BOOL fields plus a separate Ready field. Flag1, Flag8, Flag9,
and Ready are set in StatusRecordReply. StatusRecordControl reports
four words for the eight-byte modeled record.

Set SendInstructionRecord to 1 and step three scans to copy the TIMER and
COUNTER fields in InstructionRecordSource into InstructionRecordReply.
Timer.ACC receives 345 and Count.ACC receives 8. InstructionRecordControl
reports 14 words for the 28-byte modeled record.

Set SendControlRecord to 1 and step three scans. ControlRecordReply.Cursor
receives LEN 3 and POS 1, and ControlRecordMessage reports eight words for the
complete record. Set AdvanceControlRecord to 1 and step once. SQO advances
the received cursor to POS 2 and writes 22 to ControlSequenceOutput.

Set SendText to 1 and step three scans. TextSource starts at READY.
The two messages copy it to the program-local TextInbox and to TextEcho.
Each control reports 44 words for the full standard STRING record.

Set SendMembers to 1 and step three scans. The read selects Samples through
RecordSendView and RecordInboxView, aliases to the source and destination
records. It copies RecordSource.Samples into the program-local
RecordInbox.Samples array.
The write uses QualitySource and QualityTarget aliases to copy
RecordSource.Quality.Value into RecordEcho.Quality.Value. Other record
members retain their values.

For a runtime index change, scan SendTyped false, then set SetReadIndices
to 1, ReadLocalIndex to 1, and ReadRemoteIndex to 0. Set SendTyped to 1 and
step three times. Ladder MOV writes the MESSAGE index fields before MSG
queues the read. RealReadback[1] and RealReadback[2] receive 100.0 and 2.5.
If you change either index after the first step, the new index takes effect
on the next request.

To retarget a read, start with a fresh Message Lab and queue a read with
SendRead. Set UseAlternateRead to 1 while the request is pending. Ladder MOV
changes ReadControl.RemoteElement to AlternateValue, and the queued request
still reads VirtualValue. Scan SendRead false before triggering again. The
next read returns 64 from AlternateValue. To edit the STRING directly in
Tag Watch, clear UseAlternateRead first.

For a timeout and retry, use the default 10 ms scan interval and start
with a fresh Message Lab. Set ApplyReadTimeout to 1 and step once with
SendRead off. SSV sets UnconnectedTimeout to ReadTimeoutUs (10,000), and
GSV reads it back into the TIME32 tag ReadTimeoutEcho. Set SendRead to 1
and step three times. The read sets ER and leaves ReadValue
untouched. Set ReadTimeoutUs to 20,000 and step with SendRead off. Turn
SendRead on and step three times to retry. ReadValue receives 17 and DN sets.

## CIP Generic Identity read

On a v35 1756-L85E project, ladder MSG can issue Get Attribute Single
(service 16#0E) or Get Attributes All (service 16#01) to Identity class
16#01, instance 1, on THIS. It reads the emulator's L85E identity profile.
The standard reply contains Vendor ID (1), Device Type (2), Product Code
(3), Revision (4), Status (5), Serial Number (6) and Product Name (7).
Status uses the simulated controller mode at the advance that completes
the reply. The modeled Program and Run values are 16#3070 and 16#3060.

Single and list reads of instance 1 also expose Device State (16#08),
virtual hardware revision (16#65, two bytes), and profile firmware build
(16#66, a four-byte little-endian value). These are the emulator's
identity values. Identity instance 0 supports single and list reads of
the class revision, maximum instance, instance count, and maximum class
and instance attribute IDs (1, 2, 3, 6, and 7). Each class-level value is
an unsigned 16-bit little-endian word.

Configure MessageType as CIP Generic with ServiceCode, ObjectType and
TargetObject. Get Attribute Single also requires AttributeNumber. Get
Attributes All ignores a valid hexadecimal placeholder in that field.
Use zero RequestedLength and a writable local SINT, INT, DINT or LINT
DestinationTag. A buffer can be a scalar, array, numeric UDT member or
static alias to one of these. Use all coordinates for a multidimensional
start. The reply starts in the low byte of the selected element and fills
consecutive elements in little-endian order, with the last dimension
varying fastest. The span stays inside the selected array or member. An
alias to a single array element provides just that element. A partial
final element retains its untouched high bytes. A complete element can
replace an unknown value. DN_LEN reports reply bytes. A short destination
reports 16#0011. An unknown partial element reports 16#0003. Both errors
preserve the entire destination. The usual queue, cancel and simulated
timeout rules apply.

Get Attribute List (service 16#03) uses LocalElement as a SINT, INT or
DINT source with the same buffer addressing rules. RequestedLength is
4 through 66 bytes and must match the request. The request consists of
a little-endian 16-bit count followed by 1 through 32 unsigned 16-bit
attribute IDs. The instruction captures the list at admission. REQ_LEN
reports bytes. The reply contains a 16-bit count and, in request order,
each 16-bit ID, its 16-bit status and the value when supported. An
unsupported ID returns item status 16#0014. The emulator stores the reply
and sets ER with ERR 16#000A and the returned DN_LEN in this case. A
malformed request reports 16#0003 and leaves the destination untouched.

A one-dimensional source or destination buffer can use `[*]` to select
its start from the writable DINT LocalIndex member. Both buffers use the
same index if both use `[*]`. Literal indices keep their own start.
A queued request captures LocalIndex with its other fields. An out-of-range
destination start reports 16#0005. A valid start with insufficient space
reports 16#0011. A request source outside its buffer reports 16#0003.
These errors preserve the destination. Prescan preserves LocalIndex and
Reset restores the authored value.

The Generic control exposes Class (INT), Instance (DINT) and Attribute
(INT) as writable members. A queued request keeps the values captured at
trigger time. Later writes affect the next request. An Identity read uses
class 1 with instance 0 for class attributes or instance 1 for device
attributes. An unsupported class or instance completes
with 16#0005. An unsupported single attribute completes with 16#0014.
Neither error changes the reply buffer. Get Attributes All and Get
Attribute List ignore Attribute.
Prescan preserves the live members and Reset reloads the authored values.

In Message Lab, set SendIdentityRead to 1 and step three times. IdentityReply
changes from [-9, 0, 0, -9] to [-9, 35, 11, -9]. The middle bytes are the
major and minor revision. This rung uses IdentityReply[*] with a saved
LocalIndex of 1. Rearm it and set IdentityControl.LocalIndex to 2 to write
the same reply at indices 2 and 3. Enable SendIdentityAll to read all seven
attributes. After three steps IdentityAllReply contains the 26-byte reply,
including the two Program status bytes at indices 9 and 10 when stepping
from Program mode. Enable SendIdentityWord to read the revision into a
DINT. IdentityWordReply changes from 16#11223344 to 16#11220B23 and
IdentityWordControl.DN_LEN reports 2. Enable SendIdentityList to request
Revision and Serial Number together. The rung uses IdentityRequestAlias
and IdentityReplyAlias for the request and reply buffers. IdentityListReply begins with
`[2, 4, 0, 16#0B23, 6, 0, 1, 16#4C4C]` and keeps its last element at 91.
To exercise the item error, rearm the rung and put 65535 in the request
as the signed INT value -1.

To change the selected attribute while a request is queued, start with a
fresh Message Lab, set SendIdentityRead to 1 and step once. Set
ApplyIdentityAttribute to 1 and step twice more. The first request still
returns Revision. Scan SendIdentityRead false and then re-trigger it.
The next request reads Product Code and writes -88 and 0 to the middle
two SINT elements. Those bytes encode product code 168.

## CIP Generic Wall Clock Time

On Message Lab, set SendClockRead and step three times. Rung 29 reads
class 16#8B, instance 1, attribute 7 into ClockReply. The seven DINTs
contain the UTC year, month, day, hour, minute, second and microsecond.
Set ClockReadControl.Attribute to 6 and trigger a new request to read
the 64-bit UTC microsecond counter into the first two DINTs. Attribute 11
returns the same counter. DN_LEN reports 28 bytes for the calendar and
8 bytes for either counter.

Get Attribute Single and Get Attribute List use the emulator's existing
[Wall Clock Time model](wall-clock-policy.md). A list uses one sample of
the host UTC clock at completion for all requested time attributes.
Legacy attributes and UTC policy fields require the existing source
qualification. An unavailable single attribute returns ERR 16#0014 and
preserves the destination. A list records the error per item.

Class and Instance are captured at admission along with the single
attribute or list payload. Ladder can retarget a supported single or list
read among the modeled objects on qualified projects. Wall Clock Time
supports single and list reads. Changing a Get Attributes All request
to class 16#8B reports ERR 16#0008. The clock is read-only and reflects the emulator
host's UTC time.

## CIP Generic Time Sync

Set SendTimeSyncRead in Message Lab and step three times. Rung 30 reads
class 16#43, instance 1, attribute 28 into TimeSyncReply. The first two
DINTs hold a zero local-to-system offset. The last two hold the host UTC
microsecond counter. DN_LEN reports 16 bytes.

Get Attribute Single and Get Attribute List use the same
[Time Sync object data](connectivity.md#time-sync-configuration) as the
emulator's EtherNet/IP endpoint. Attributes 3 and 4 report UTC
microseconds and nanoseconds from one sample when read together. Saved
PTP enable and priorities are available when declared in source. The
disabled-clock fields require an explicit disabled setting. The software
identity is shared across reads for one application session. A standalone
engine without an application identity reports those fields unavailable.

The clock model reports no synchronized master or PTP ports. MSG can read
the modeled settings and clock data. PTP synchronization and clock writes
remain outside this profile.

## CIP Generic Port Object

For the Port, TCP/IP Interface, and Ethernet Link objects, the emulator
validates an exported Get Attribute Single against the selected instance.
A live unsupported attribute completes with ERR 16#0014 and preserves
the destination. A supported attribute can still depend on a current
network binding. Get Attribute List reports unsupported items individually.

Set SendPortRead in Message Lab and step three times. Rung 31 reads
class 16#F4, instance 1, attribute 4 into PortReply. The result is a
length byte followed by the ASCII name Backplane. To read the Ethernet
node address, rearm the rung and set PortReadControl.Instance to 2 and
Attribute to 7. The reply is a padded CIP path containing the active
EtherNet/IP endpoint's bound IPv4 address.

Get Attribute Single, Get Attribute List and Get Attributes All use the
[existing Port Object replies](connectivity.md#port-and-tcpip-interface-metadata).
Instance 0 describes the port inventory. Instances 1 and 2 describe the
modeled backplane and Ethernet port. The emulator reads the current
endpoint binding at completion without querying an adapter during the
scan. Without a binding, the Ethernet node address is unavailable and a
Get Attributes All on that instance reports ERR 16#000C. Backplane and
Ethernet port metadata remain readable. These replies do not enable
routing to another device.

## CIP Generic TCP/IP Interface Object

With EtherNet/IP enabled, set SendTcpIpRead in Message Lab and step three
times. Rung 32 reads class 16#F5, instance 1, attribute 5 into TcpIpReply.
The first five little-endian UDINTs contain the IPv4 address, subnet mask,
gateway and two DNS addresses. A length-prefixed, even-padded domain string
follows. The fields come from the endpoint's selected adapter snapshot.

Class instance 0 supports Get Attribute Single, Get Attribute List and
Get Attributes All. Instance 1 supports single and list reads of status,
configuration capability and control, physical link path, IPv4 configuration
and hostname. Capability and control require a recognized DHCP configuration.
A list from a valid snapshot can return ERR 16#000A with individual status
16#0014 for unavailable attributes. An instance 1 read without an enabled
endpoint, or a configuration read without an adapter snapshot, reports
ERR 16#000C and preserves the destination. Attribute 4 on an enabled endpoint
without verified physical-link data returns an empty path.

Ladder uses the snapshot captured during endpoint startup and refreshed on
endpoint restart. The same field encoders serve inbound EtherNet/IP requests.
See the [TCP/IP object layout](connectivity.md#port-and-tcpip-interface-metadata).

## CIP Generic Ethernet Link Object

With EtherNet/IP enabled, set SendLinkRead in Message Lab and step three
times. Rung 33 reads class 16#F6, instance 1, attribute 3 into LinkReply.
The six reply bytes contain the bound adapter's MAC address in octet order.

Class instance 0 supports Get Attribute Single, Get Attribute List and
Get Attributes All. Instance 1 supports single and list reads of the MAC
address and interface label, plus speed, flags, control, interface type,
state and administration state when the endpoint captured those fields.
The label is a length byte followed by ASCII characters. Readings come
from the startup snapshot and refresh on endpoint restart.

Attributes 4 and 5 read the cached [interface and media counters](ethernet-counters.md)
when the endpoint has published a sample for its bound adapter. A completed
MSG uses the latest published sample and performs no driver I/O. The replies
occupy 44 and 48 bytes respectively. The API reports the sample age and which
counter fields lack a provider.

A missing modeled field on a single read reports ERR 16#000C and
preserves the reply buffer. Missing counter samples report ERR 16#0014 on
a single read. An unavailable field in a list reports per-entry status
16#0014 and a list status of 16#000A. See the
[Ethernet Link field layout](connectivity.md#port-and-tcpip-interface-metadata).

## CIP Generic Controller change detection

Controller class 16#8E, instance 1, exposes AuditValue (attribute 16#1B)
and ChangesToDetect (attribute 16#1C) through Get Attribute Single and
Get Attribute List. Each value occupies eight little-endian bytes.
Use a LINT destination for a single value or read the bytes into a
buffer such as two contiguous DINTs.

In Message Lab, set SendChangeRead and step three times. Rungs 34 and
35 write the current simulator Audit Value to ChangeAuditReply and
the source mask to ChangeMaskReply. The sample's mask is 16#2000,
which selects requested controller mode transitions. The audit read
samples the [simulator epoch](simulator-audit-value.md) at completion.
Reading either attribute does not change the epoch or mask.

An unavailable single attribute reports ERR 16#0014 and preserves the
destination. Lists report individual unavailable statuses and retain
the available results. The same two change-detection fields are
available through [GSV](controller-gsv.md). See the
[Rockwell change detection guide](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm015_-en-p.pdf)
for native Audit Value and Changes to Detect behavior.

## Supported configuration and timing

- Use a scalar Standard controller or Program Local base tag with
  `DataType="MESSAGE"` and `Data Format="Message"` containing
  `MessageParameters`. Each program resolves its own named control before
  looking in controller scope. The model reads
  `MessageType`, `ConnectionPath`, `RequestedLength`, `LocalElement`,
  `RemoteElement`, and optional decimal `LocalIndex` and `RemoteIndex`. Use
  standard CIP communications on THIS, a one-hop backplane route to the
  declared local controller, or a single port 2 hop to the emulator's
  active IPv4 address. A backplane route such as `1,0` requires a unique
  matching Local module with an ICP port 1, a valid slot and a chassis size.
  A saved Ethernet route such as `2,192.0.2.1` requires a literal IPv4
  address, checked against the enabled endpoint when the request queues.
  These routes all execute in-process. Cache requires ConnectedFlag.
  Large packets remain outside this profile.
- MESSAGE.Path is a writable STRING containing raw path bytes. An empty
  string represents THIS in the emulator. Two bytes such as the ladder
  literal `'$01$00'` represent port 1 and slot 0. An Ethernet self route
  starts with 16#12, then the ASCII address length, the dotted-decimal
  address bytes, and a zero pad if that length is odd. Writes through MOV
  or the LEN and DATA members affect the next admitted request. A request
  with invalid bytes, invalid LEN, unknown active DATA or an unsupported
  route reports ERR 16#0005 and leaves its destination untouched. Prescan
  retains the live path and Reset restores the authored path.
- Ladder and Structured Text GSV and SSV access Message ConnectionPath through an 82-element
  contiguous SINT window in a one-dimensional array. The first two bytes
  form an unsigned little-endian count of 0 through 80. The active path
  follows the header. SSV ignores trailing bytes, while GSV writes all 82
  elements and zeroes the unused output. If a valid runtime index leaves
  fewer than 82 cells in a base array, SSV records Type 4 Code 6 and keeps the
  existing path. GSV records Type 4 Code 7 and keeps the destination intact.
  The rung continues and the caller's minor record, `S:MINOR`, and FaultLog
  update. Static short windows and out-of-bounds indices retain their existing
  errors. Unknown active bytes or an excessive count still fault the scan.
  SSV can store an unsupported route for readback. MSG reports its path error
  if triggered. Native short-buffer behavior remains unverified.
- Numeric Data Table endpoints must use matching SINT, INT, DINT, LINT,
  USINT, UINT, UDINT, ULINT, REAL, or LREAL types. The emulator copies
  unsigned integers and finite floating-point values at their stored
  precision. Omitted values and nonfinite floating-point sources reject
  the entire request before any write.
  They can name scalar tags or spans of 1 to 32,767 elements in arrays with
  up to three dimensions. Each in-process Data Table request can transfer
  up to 32,768 modeled bytes. A two- or three-dimensional start must specify every
  coordinate, for example `Grid[0,2]` or `Cube[0,1,0]`, with no additional
  authored index offset. The last dimension varies fastest, so a span can
  cross rows and planes within the tag. A `[*]` selector in a one-dimensional
  array takes its starting position from the corresponding
  writable DINT member, LocalIndex or RemoteIndex. The exported index supplies
  the initial value. A literal subscript keeps its authored start and offset.
  Runtime writes to the index members affect only `[*]` selectors. A new
  fully indexed multidimensional RemoteElement is captured when queued.
  Flat numeric tag arrays use contiguous reads and writes. A transfer
  snapshots its selected source and records changes and rollback through
  the same scan journal as individual stores.
  Completed scans report every changed array cell in index order. The
  retained change history keeps up to 2,000 entries.
- Data Table time/date endpoints must both use the same TIME32, TIME,
  LTIME, DT, or LDT type. The transfer copies the stored ticks exactly.
  TIME32 uses four modeled bytes per element. Each other time/date type
  uses eight. Omitted or out-of-range ticks return ERR 16#0003.
  A mismatched endpoint type returns ERR 16#00FC.
- Numeric and time/date endpoints can select members of explicit UDTs, including paths
  such as `Records[2].Quality.Value` and `Record.Samples[*]`. Every
  array before the final member requires literal coordinates. The final
  array uses the same start and span rules as a direct tag. A
  transfer stays inside that array. Remote access checks the root and
  each member on the selected path, so an unrelated restricted sibling
  does not block access to an allowed member.
- An endpoint can use a static alias to a scalar, an array, a record, or a
  supported UDT member. A member path can follow an alias to its parent,
  such as `SelectedBatch.Samples[*]` or `BatchArray[2].Samples[0]`.
  An alias fixed to one record can still select an array span within a
  member of that record.
  Ordinary aliases resolve in their declaration scope. Fixed Program InOut
  payload bindings use the resolved address from the connection. A controller
  target stays controller-scoped even when its name also exists locally.
  This applies to Data Table sources and destinations and Generic request
  and reply buffers. Remote access checks each alias, the base tag and the
  selected member path. Cycles,
  chains longer than eight aliases, and wildcard targets in AliasFor
  report an invalid path.
- Data Table endpoints can also use the same explicit UDT type. The
  in-process layout sizes complete records with nested numeric, time/date,
  and string members, explicit packed BIT mappings, ordinary BOOL fields,
  and one-dimensional BOOL member arrays. Consecutive scalar BOOLs occupy
  one byte per eight fields or part thereof. An intervening member starts a
  new group. Each BOOL array occupies one modeled 32-bit word per 32 elements
  or part thereof. Omitted BOOL values reject the entire request. See
  [Rockwell's BOOL packing rules](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=61).
  The layout aligns 64-bit
  members on eight-byte boundaries and includes record padding in the transfer
  size. The same element and byte limits apply to complete records. See
  [Rockwell's 5580 alignment rules](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=22).
  A remote write requires every
  visible member to allow Read/Write. Unknown or invalid source members
  reject the entire span before any destination changes. Operational
  records and layouts with unmodeled members remain outside this profile.
  Native EtherNet/IP uses the [structured tag wire profile](connectivity.md#structured-transfers).
- Complete matching TIMER, COUNTER, and CONTROL records can be transferred
  on their own or as members of a UDT. Each uses 12 modeled bytes, with two DINT values
  and a word for the represented status bits. All public fields must have
  known values. On later timer scans, timing uses the destination record's
  own execution history. The
  [Rockwell instruction reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm018_-en-p.pdf#page=93)
  lists the timer and counter fields. The CONTROL copy carries LEN, POS and
  its represented status flags. The destination instructions apply their
  usual bounds and execution rules. See
  [Rockwell's sequencer CONTROL reference](https://www.rockwellautomation.com/en-be/docs/studio-5000-logix-designer/37-00/contents-ditamap/instruction-set/sequencer-instructions/sequencer-load--sql-.html).
- Matching STRING, STRING_16, STRING_32 or explicit `StringFamily` tags support
  scalar and array transfers. A string transfers its LEN and all DATA,
  including any known bytes beyond LEN. Omitted inactive bytes in
  Decorated data stay unknown. Invalid LEN or unknown active bytes return
  ERR 16#0003 before any write. The modeled size includes the four-byte
  LEN, declared DATA capacity and padding to a four-byte boundary.
  Standard STRING uses 88 bytes, STRING_16 uses 20 and STRING_32 uses 36.
  Custom capacities are bounded to 4,096 bytes. Source and destination must
  match by declared type. The same size, active-byte
  validation, and remote access rules apply to string fields in a complete
  UDT, including string arrays. Scalar L5X tags can use
  the `Data Format="String"` form with a decimal Length and quoted data.
  This form supplies zero padding when only the active bytes are present.
- A complete STRING or UDT endpoint can be a tag or a member of an
  explicit UDT, such as `Records[2].Quality` or `Batch.Labels[1]`.
  The selected STRING or record type determines the transfer size.
  A multi-element transfer stays inside the selected array. Either
  endpoint can use a static alias to the scalar, array, or fixed element.
  A fixed-element alias addresses one element. For a span, alias the
  array and put the start selector in LocalElement or RemoteElement.
  The remote endpoint checks External Access on every alias and
  ancestor as well as the selected record.
- Local endpoints name direct Standard controller tags or data in the
  calling Standard program. For a Program Local control, a bare local data
  name resolves in its own program before looking in controller scope.
  For a controller control, a bare name keeps its controller binding.
  Use `Program:<program>.<tag>` in the emulator to explicitly select data
  in the calling program. The same rules apply to the Generic DestinationTag.
  Remote endpoints can also name direct tags in ordinary Standard Programs using
  `Program:<program>.<tag>`. Local writes require a writable tag. Remote reads
  and writes respect External Access. Type mismatches and unknown source
  values set an error before the destination is changed.
- The writable RemoteElement STRING accepts an ASCII symbol of up to 82
  bytes. Queuing captures the symbol and its resolved start together.
  A new literal subscript uses its own start. A new `[*]` selector uses the
  live RemoteIndex. The unchanged exported symbol keeps its saved
  addressing rules. Unreadable or invalid text completes with ERR 16#0005.
  Prescan preserves edited text and Reset reloads the export. Existing
  exported addresses longer than 82 bytes continue to use the saved endpoint.
- The controller advance after the trigger starts the transfer. The following
  advance completes it before task logic runs, sampling the source then. A
  held true rung does not repeat a completed message. A false rung clears
  `EN` once the request is no longer busy, and the next trigger clears the
  previous `DN` or `ER`. Queuing captures both starts. Out-of-range captures,
  including negative indices, set `ER` and `ERR` `16#0005` when the transfer is
  serviced. The destination is preserved. Prescan clears pending requests
  and status while preserving live index values. Reset restores authored indices.
- The INT `FLAGS` word and the named status members share one value. Its
  bit positions are EW (2), ER (4), DN (5), ST (6), EN (7), TO (8) and
  EN_CC (9). EN_CC starts from the saved CacheConnections setting. A write
  through the named bit, FLAGS.9 or the whole word can change EN_CC on a
  connected control. Writes to an unconnected control leave EN_CC clear.
  TO remains writable. The emulator preserves managed status and reserved
  bits. A cancellation clears TO on completion.
- UnconnectedTimeout is a positive DINT in microseconds. Its default is
  30,000,000. The request captures a deadline when queued. Service checks
  the deadline at the beginning of each advance using committed simulated
  time. At or after the deadline, ER sets with ERR 16#00FE and the request
  performs no transfer. A zero or negative setting reports 16#0003 when
  triggered. Prescan retains the live timeout and Reset restores the default.
  A false scan rearms the instruction for a ladder-controlled retry.
- Ladder and Structured Text GSV and SSV support the named Message instance's UnconnectedTimeout
  with a single DINT or TIME32 tag operand. SSV requires a known positive
  value. A later GSV in the same scan reads the setting immediately. A
  pending MSG keeps its captured deadline. A later scan fault rolls back
  the SSV setting and GSV destination together.
- A connected request without a cached connection spends one extra advance
  opening it. UnconnectedTimeout governs setup. When ST sets, the response
  gets a new deadline from `ConnectionRate × 2^(TimeoutMultiplier + 2)`.
  The positive DINT ConnectionRate is in microseconds and defaults to
  7,500,000. The SINT multiplier ranges from 0 through 7 and defaults to
  zero. The request captures both settings at admission. Expiry and
  cancellation use ERR 16#00FE and preserve the destination.
- Ladder and Structured Text GSV and SSV can read and change ConnectionRate (DINT or TIME32
  in microseconds) and TimeoutMultiplier (SINT) on named connected MESSAGE
  controls. The emulator accepts the modeled multiplier range of 0 through
  7. An invalid or unknown source faults the scan. The same scan can read
  accepted values back. Prescan keeps the values and Reset restores the
  defaults. Changes to a setting and its readback roll back with the scan.
- The emulator retains up to 32 successful cached connections, one per
  control tag. A cached request skips setup when it captures the same raw
  path bytes. Admission with a different path discards the old entry and
  requires a new setup, including a switch between THIS and the explicit
  self route. Clearing EN_CC releases its cache entry immediately. A queued or started request can still finish.
  The bit at successful completion determines whether to retain the
  connection. Setting EN_CC after an idle release still requires a new open.
  Errors and cancellation discard that control's entry. Prescan clears
  retained connections and preserves the live setting. Reset also restores
  the saved setting. A full cache leaves newly completed requests uncached.
  Cache, bit and transfer changes commit together with the scan. Physical
  connection establishment and network sharing remain open.
- The simulated throttle admits up to 16 requests per controller advance,
  with a ceiling of 48 admitted requests. A message that cannot enter
  stays enabled with EW, ST and ER clear. It retries on its next instruction
  scan even if the rung is now false. The advance that starts queued
  requests frees their throttle positions. Waiting requests capture their
  address and start their timeout on admission. TO cancels a waiting
  request on its next instruction scan, and prescan clears the wait.
- Completion uses submission order and snapshots the source span before
  changing the destination. Status and data roll back together if a later
  rung faults in the same controller advance.
  Data Table `REQ_LEN` and `DN_LEN` report 16-bit words. Odd byte counts
  round up to a whole word. A LINT uses four words. UDT lengths include
  alignment padding from the emulator's layout.

This profile is an in-process simulation. External routing, network packet
timing, native MESSAGE layouts and Studio 5000 runtime qualification
remain open. Decorated-only MESSAGE fields remain readable as
saved data. The native Message object inventory is separate.

- [Rockwell CIP Port Object fields](https://literature.rockwellautomation.com/idc/groups/literature/documents/um/193-um014_-en-p.pdf)
- [ODVA CIP Time Sync object](https://www.odva.org/wp-content/uploads/2020/06/PUB00123R1_Common-Industrial_Protocol_and_Family_of_CIP_Networks.pdf)
- [Rockwell Wall Clock Time attributes](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm003_-en-p.pdf)
- [Rockwell Get Attribute List request and response example](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm020_-en-p.pdf)
- [Rockwell CIP Generic DINT destination example](https://literature.rockwellautomation.com/idc/groups/literature/documents/um/dnet-um004_-en-p.pdf)
- [ODVA Identity object reference](https://www.odva.org/wp-content/uploads/2020/06/PUB00123R1_Common-Industrial_Protocol_and_Family_of_CIP_Networks.pdf)
- [Rockwell message instruction](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/message--msg-.html)
- [Rockwell connected message timeout formula and units](https://www.rockwellautomation.com/content/dam/rockwell-automation/sites/downloads/pdf/developerguide.pdf)
- [Rockwell MESSAGE tag scope](https://www.rockwellautomation.com/en-ro/docs/studio-5000-logix-designer/37-02/contents-ditamap/studio-5000-logix-designer/tag-editor-and-data-monitor/work-with-tags/enter-an-msg-tag.html)
- [Rockwell Message timing attributes](https://www.rockwellautomation.com/en-pl/docs/studio-5000-logix-designer/38-01/contents-ditamap/instruction-set/input-output-instructions/access-the-message-object.html)
- [Rockwell GSV and SSV syntax in Structured Text](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/get-system-value--gsv--and-set-system-value--ssv-.html)
- [Rockwell GSV and SSV classes inside Add-On Instructions](https://www.rockwellautomation.com/en-gb/docs/studio-5000-logix-designer/38-03/contents-ditamap/studio-5000-logix-designer/add-on-instructions/using-an-add-on-instruction/use-gsv-and-ssv-instructions-inside-add-on-instruc.html)
- [Rockwell communication paths](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/38-03/contents-ditamap/instruction-set/input-output-instructions/specify-the-communication-details.html)
- [Rockwell message configuration and program-scoped addressing](https://www.rockwellautomation.com/en-ua/docs/studio-5000-logix-designer/38-00/contents-ditamap/studio-5000-logix-designer/configuring-message-instructions.html)
- [Rockwell ControlLogix 5580 elementary data types](https://www.rockwellautomation.com/en-mde/docs/studio-5000-logix-designer/37-01/contents-ditamap/instruction-set/elementary-data-types.html)
- [Rockwell 5580 storage widths for time and date types](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm094_-en-p.pdf#page=22)
- [Rockwell CIP data table types](https://literature.rockwellautomation.com/idc/groups/literature/documents/um/2080-um002_-en-e.pdf)
- [Rockwell Logix string types](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm013_-en-p.pdf#page=13)
- [Rockwell CIP Read Tag and Write Tag services](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm020_-en-p.pdf)
- [Rockwell array index configuration](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm012_-en-p.pdf)
- [Rockwell L5X import/export reference](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf)
