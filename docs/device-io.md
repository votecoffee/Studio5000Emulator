# External monitoring and device simulation

LogixLab publishes committed tag snapshots and accepts queued input transactions.
Use this interface for a separate robot, servo, sensor or other device simulator.
The PLC engine remains the source of truth for modeled memory.

Monitoring uses immutable cached snapshots. Readers never acquire the simulation
lock or walk live memory. JSON encoding and network transmission happen outside
that lock. The optional MQTT bridge runs in another process, so a disconnected
broker or slow subscriber cannot hold the simulation lock.

This is a best-effort software interface, not a real-time motion bus. Snapshot
capture still has a fixed copying cost. It publishes current state, with bounded
buffers and coalescing; it does not record every intermediate tag transition.

## Immediate output captures

Ladder and Structured Text IOT support whole controller output tags. Use `Local:2:O` for a local
rack slot, `NetworkOutput:O` for a named module with an explicit IPv4 route,
or `RemoteRack:5:O` for slot 5 in a qualified remote ControlLogix rack.
The remote route may use the controller's Ethernet port or a qualified local
bridge.

The project must contain the complete output tag and an unambiguous route.
For a remote rack slot, set the simulated connection for the **module in
that slot** to Running. Device I/O identifies the capture by that module's
name and the full output tag. A faulted or inhibited upstream adapter or
bridge prevents capture until the path is available again.

Supported output images contain a scalar, a flat array or a flat user-defined
record with up to 64 scalar cells. The allowed cell types are BOOL, SINT, INT,
DINT, USINT, UINT, UDINT and REAL. The image must be fully known when the
instruction runs.

IOT captures the value at the instruction. The capture is published after the
scan commits and can differ from the live tag at the end of that scan. The
Device I/O tab and the cached device snapshot show the latest committed image
per output tag. The snapshot field is immediate_outputs. Each row includes
module, tag, value, scan, simulation_ms and a per-tag sequence. Multiple calls
can advance the sequence more than once in one scan. A faulted scan discards
its pending images. Resetting or replacing the project clears them. A false
rung, a skipped ST call or a closed connection leaves the prior image and
sequence in place. In ST, call `IOT(Local:2:O);` where the snapshot is needed.

Try **Module status lab**. Set ModeCommand to 1 and ApplyMode to true, then set
RackOutput to Running in **Device I/O**. Set SendImmediate to true and step.
Expand **Last immediate outputs (IOT)** to see 17. The live Local:2:O tag
ends the scan at 29.

The delivery is an instruction-time snapshot for a simulated device.
Cyclic module traffic, RPI resets, vendor module layouts and AOI calls remain
outside this profile.

[Rockwell IOT reference](https://www.rockwellautomation.com/en-za/docs/studio-5000-logix-designer/38-00/contents-ditamap/instruction-set/input-output-instructions/immediate-output--iot-.html)

### Produced tag event captures

In a complete v35 ControlLogix 5580 project, ladder and Structured Text can
call `IOT(PeerValue)` on a Standard controller-scoped Produced DINT or REAL.
The tag can be a scalar or a flat array of up to 125 elements. Its
`ProduceInfo` must declare a positive `ProduceCount` and
`ProgrammaticallySendEventTrigger="true"`. Capture requires known values
for the whole tag.

The Device I/O **Last immediate outputs (IOT)** panel and the
`immediate_outputs` snapshot show the instruction-time value at scan
commit with the declared `data_type`, `source: "Produced Tag"`, and
`event_trigger: true`. A new IOT
call advances the sequence even when its data matches the previous send.
If the scan fails, the previously committed value and sequence remain
visible. No simulated module connection is required. A software peer can
relay the snapshot using the [local peer relay](#relay-between-two-logixlab-sessions)
or [Consumed tag delivery](#deliver-a-consumed-tag). Peer discovery and native
connection management remain open.
[Rockwell produced-tag IOT flow](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm005_-en-p.pdf#page=66)

### Deliver a Consumed tag

A software peer can deliver a whole Standard controller-scoped Consumed
DINT or REAL scalar or flat array of up to 125 elements. The loaded v35
ControlLogix 5580 project must declare the source in `ConsumeInfo` with
`Producer`, `RemoteTag` and a valid `RPI`. Device delivery timing follows the
simulation advance. The Consumed memory stays read-only for ordinary logic
and generic tag writes.

Use the same opt-in, write token and request envelope as
[device writes](#submit-a-device-input). Send this payload as the
`consume` field in place of `writes`. Use the Producer name assigned
in the receiving project's I/O tree.

```json
{
  "tag": "PeerInput",
  "producer": "PeerPLC",
  "remote_tag": "PeerValue",
  "data_type": "DINT",
  "value": 17,
  "event_trigger": true
}
```

The emulator validates the source, declared type and whole value before
changing memory. Set `event_trigger` to `false` for data-only delivery.
Set it to `true` to request a configured
[Consumed Tag Event](event-tasks.md#consumed-tag-notifications), even when
the value is unchanged. Use one request ID per send and reuse that ID when
retrying the same HTTP request. Multiple notifications received together
coalesce to one release per task. Native connection establishment, cyclic
RPI and automatic routing between peers remain open.
[Rockwell ConsumeInfo fields](https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/1756-rm014_-en-p.pdf#page=130)

### Relay between two LogixLab sessions

Open the producer and consumer projects in separate LogixLab sessions.
Use each session's loopback URL. In the consumer, enable external tag
writes in **Device I/O**. From a repository checkout with Python 3.13,
start the relay and wait for its `ready` message before executing IOT
in the producer.

```powershell
py -3.13 source/tools/peer_relay.py --source http://127.0.0.1:8786 --receiver http://127.0.0.1:8787 --producer-name PeerPLC --produced-tag PeerValue --consumed-tag PeerInput
```

`PeerPLC` is the producer name in the consumer's `ConsumeInfo`. The
relay forwards each observed new Produced tag sequence, copies the captured
value and type, and reports `queued` followed by the receiver's receipt.
The consumer applies the delivery on its next advance. Keep it running or
step it manually. Start one relay per tag pair.

The relay starts from the current capture when either project changes.
Only one delivery waits for acknowledgement, and a sequence that was
superseded before the relay observed it contributes to
`skipped_sequences`. This makes the relay suitable for scan testing with
observable sends. Polling can coalesce bursts of IOT calls. An ambiguous
transfer checks its existing receipt and reports `unknown` if it cannot
recover one. The relay uses the software Device I/O API over loopback.
Native cyclic delivery and controller connection management remain open.

#### Cyclic Produced tag updates

Add `--cyclic` to the relay command to also send data at the receiving
Consumed tag's configured RPI. The relay uses the producer's simulated
clock and the latest committed Produced value. Cyclic updates work with
or without an event-enabled Produced tag. They carry data only, so the
consumer's Event task still requires an IOT notification or another configured trigger.

When one poll spans several RPI deadlines, the relay sends the latest
value once and keeps the configured cadence. A new IOT capture is queued
first when cyclic data is also due. Unknown cells leave the consumer's
previous value in place. This is a software timing model over the local
Device I/O API. [Rockwell RPI and IOT behavior](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm005_-en-p.pdf#page=68)

## Task-end output snapshots

When a scheduled Standard task finishes with output processing enabled, the
emulator samples the current whole output tags of effectively Running modules
using the same route and shape rules as IOT. The project must explicitly
declare the task's initial `DisableUpdateOutputs` setting. Unknown output
images and blocked routes leave the prior sample in place, if any.

The cached Device I/O API returns the latest committed sample per tag under
`task_outputs`, with the task name, value, scan, simulation time and a
separate per-tag sequence. Samples from all releases in a failed advance
roll back. Reset or project load starts a fresh set of samples.

In **Module status lab**, use the steps above to run RackOutput and enable
SendImmediate. **Last immediate outputs (IOT)** shows 17 at the instruction.
**Last task-end outputs** shows 29 after MainTask finishes. This models
the task boundary for a software device simulator. Native RPI scheduling and
cyclic module traffic remain open.
See [Rockwell's task output processing guide](https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/1756-pm005_-en-p.pdf).

### Changing task output processing

Version `26.1119.172950` supports these calls from ladder and Structured Text:

```text
SSV(Task,THIS,DisableUpdateOutputs,TaskOutputDisableCommand);
GSV(Task,THIS,DisableUpdateOutputs,TaskOutputDisabled);
```

Use `THIS` for the current task or name a qualified Standard Continuous,
Periodic or instruction-only Event task with an explicit initial setting.
The SSV source is a scalar DINT tag. Zero enables task-end capture and
any nonzero value disables it. GSV reads the effective setting as 0 or 1
in the same advance, and the new setting applies when the task completes.
IOT retains its own instruction-time behavior.

In **Module status lab**, enable `SetTaskOutputProcessing` and set
`TaskOutputDisableCommand` to 1 or 0. Step and check `TaskOutputDisabled`
and the sequence under **Last task-end outputs**. A failed advance restores
the previous setting and snapshot. Run entry and supported routine
replacement retain the setting. Reset or reload restores the imported value.

## Start with MQTT

Use an MQTT 3.1.1 broker, such as [Eclipse Mosquitto](https://mosquitto.org/).
The broker is separately managed; LogixLab does not install or start a broker.
Monitoring works with any number of broker subscribers without adding a polling
client to the PLC engine for each subscriber.

From the repository root, create an optional bridge environment:

```powershell
py -3.13 -m venv .local/mqtt-venv
.local/mqtt-venv/Scripts/python.exe -m pip install -r source/requirements-mqtt.txt
.local/mqtt-venv/Scripts/python.exe source/tools/mqtt_bridge.py --source http://127.0.0.1:8786 --broker 127.0.0.1 --topic-prefix logixlab/plc
```

Use the current app URL for `--source`. The example port is the appliance's
default UI tunnel; desktop sessions may use another port. The bridge accepts a
loopback source URL, including the appliance's local tunnel. It never needs a
Studio connection or the application's simulation-control token.

For external writes, enable **Device I/O → Allow external tag writes → Apply
device access** in the webpage, and start the bridge with `--allow-writes`.
Source launches can instead use `--device-writes`. These settings are independent
of EtherNet/IP write access and native Studio's read-only session.

The bridge defaults to a 100 ms polling/publishing interval. Use `--interval-ms`
to change it, within 20–60000 ms. It keeps one MQTT QoS-1 packet in flight, one
latest pending snapshot/status per topic, and at most 64 pending acknowledgement
topics. Paho's own queue and in-flight limits are also one. Broker outages do
not accumulate an unbounded history. A reconnect republishes the latest image.

For broker authentication, set `LOGIXLAB_MQTT_USERNAME` and
`LOGIXLAB_MQTT_PASSWORD` in the bridge process's environment. `--tls` enables
TLS with system certificate authorities; set the appropriate broker `--port`.
Use separate prefixes for separate PLC instances. Configure broker permissions
so device tools can publish commands and read snapshots/acknowledgements.

| Topic under the configured prefix | Direction | Meaning |
| --- | --- | --- |
| `snapshot` | PLC → devices | Retained complete snapshot, including app/project identity, sequence, scan, simulated time and tag quality |
| `status` | Bridge → devices | Retained source connection/write status and wall-clock freshness; an MQTT Will marks unexpected bridge disconnection |
| `commands` | Device → PLC | Non-retained atomic write transaction; requires both write enable switches |
| `acks/<request_id>` | PLC → device | Non-retained queued/applied/rejected result; QoS-1 duplicates are possible |

Consumers must check `status`, snapshot `captured_at`, `instance_id` and
`project_generation`. A retained snapshot can outlive its source. A stopped scan
does not imply that the bridge is disconnected. `scan` and `simulation_ms` show
simulation progress; wall-clock timestamps show observation freshness.

## Submit a device input

Read the current `instance_id` and `project_generation` from a snapshot, then
publish a transaction to `commands` with **retain=false**:

```json
{
  "request_id": "robot1-cycle-42",
  "instance_id": "<current snapshot instance_id>",
  "project_generation": 1,
  "ttl_ms": 5000,
  "writes": [
    {"tag": "Program:Cell.Robot1.Ready", "value": true},
    {"tag": "Program:Cell.Robot1.ActualPosition", "value": 125.5}
  ]
}
```

The example names must exist in the loaded project. Root tags, static array
elements and structure members are supported, including modeled strings.
Assign each device its own input tags and monitor the PLC's command/output tags.

The HTTP side accepts at most 64 pending transactions, with up to 128 scalar or
string writes per transaction and 64 KiB per request. At most four transactions
are applied before each scan, in arrival order. Access checks reuse the same
external-access rules as CIP, including aliases, constants and hidden/AOI
members. Overlapping destinations in one batch are rejected. If any write is
invalid, the entire batch is rolled back. Rollback records the storage locations
each write changed, so updating one array element does not require copying the
whole array.

Writes wait while the simulation is paused. **Run** or **Step scan** consumes
them; the bridge cannot start scans, change modes or replace projects. Inputs
expire after 5000 ms by default; `ttl_ms` accepts 1–60000. Reset, execution-scope
changes, project replacement and disabling writes reject pending transactions.

An applied receipt identifies `applied_before_scan`. It means the inputs were
committed before that scan; PLC logic may overwrite them during the scan. A
failed scan rolls back logic to the already-committed input values and publishes
the fault with that state.

`request_id` is idempotent while its receipt is retained: an identical retry
returns the previous result, and different content with that ID returns conflict.
The source retains the latest 256 receipts. The bridge tracks up to 64 pending
receipts. This is a bounded acknowledgement interface, not a durable command log;
do not reuse expired IDs. Retained command replays are ignored by the bridge.

## Direct HTTP clients

All device routes use the existing loopback HTTP port and host/origin checks.
They are available without MQTT or additional runtime packages.

| Route | Authorization | Result |
| --- | --- | --- |
| `GET /api/device-io/session` | Local session | Scoped read token and, when enabled, write token |
| `GET /api/device-io/snapshot` | Read token | Cached JSON image; use `If-None-Match`/`ETag` for HTTP 304 when unchanged |
| `POST /api/device-io/write` | Write token | HTTP 202 queued receipt, or a previous terminal receipt for an identical retry |
| `GET /api/device-io/requests/<request_id>` | Read token | Current acknowledgement; HTTP 404 after receipt eviction |

Pass scoped tokens in `X-Logix-Device-Token`. They do not authorize the control
API. Write tokens rotate on enable/disable and project-generation changes.
Refresh the device session after an authorization error. Tokens are not MQTT
payloads. Source app state contains only non-secret Device I/O status.

Snapshots include primitive leaf values, data types and good/unknown/bad quality.
Wide integer values retain their decimal-text representation. Unknown values are
null. Capture is bounded to 50,000 leaves and an 8 MB encoded payload;
`truncated`/`error` explicitly report omitted data. Snapshot reads never trigger
capture. Producers capture committed command boundaries and sample intermediate
boundaries within a multi-scan batch.

## Other adapters

The snapshot and transaction interface is transport-independent. An OPC UA
adapter can expose typed subscriptions and writes using it; a DDS adapter can
serve device-simulation ecosystems that already use DDS. A SQL consumer can
store a historian without putting database writes in the scan path. These
adapters are planned, not implemented. SQL is not used as live PLC memory.

MQTT distributes messages; it does not make Studio 5000's native tag-address
cache valid. Native Studio/SDK monitoring remains separate work.

## Validation

The `.93` [native edit test](supported-routine-edits.md#cpt-and-conditional-arithmetic)
also exercises the direct HTTP interface against an edited execution model.
Queued setpoint/button updates remain absent from snapshots until a scan.
The next scans produce the expected CPT/conditional-arithmetic outputs and
applied receipts identifying each boundary. External writes are disabled after
the isolated test. This validates that integration case; native SDK tag-address
discovery and MQTT transport acceptance remain separate checks.

The `.94` array case additionally writes two indexed DINT inputs in each queued
batch. Snapshots remain unchanged before the scan, receipts identify the applied
boundary, and the edited MOV/CMP/CPT logic produces the expected array output.
A false comparison retains the previous destination value. Export/reload
reproduces the cases with original initial data. These are isolated HTTP and
execution-model checks, separate from native Studio tag monitoring.

The standard suite tests reader independence from the runtime lock, consistent
snapshots, queue bounds, expiry, atomic rollback, access checks, idempotency,
source changes and scoped HTTP tokens. The optional real-broker check starts an
isolated app and bridge against an explicitly supplied loopback test broker:

```powershell
.local/mqtt-venv/Scripts/python.exe source/tests/interop_device_mqtt.py --broker-port 1883 --out .local/mqtt-validation.json
```

It uses a unique test prefix and public NetworkLab fixture, then cleans its
retained topics. It verifies queued/applied acknowledgements, logic seeing device
inputs, output monitoring, invalid/duplicate/stale writes and late subscribers.
It does not connect to physical devices or establish native controller parity.

Version `0.6.0-connectivity.32` passed all 589 suite tests on Linux; Windows
passed 587 with two platform-specific skips. All nine real-broker integration
checks passed. The rebuilt appliance also passed cached HTTP reads, scoped
authorization, paused-input queuing and cancellation checks, preserving its
initial tag values. The existing eight-step native SDK Go Online/Go Offline
sequence passed on that build; native Studio tag monitoring remains unresolved.

Protocol references: [MQTT 3.1.1](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html),
[Paho client API](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html),
[OPC UA subscription model](https://reference.opcfoundation.org/specs/OPC-10000-4/5.14.1).
