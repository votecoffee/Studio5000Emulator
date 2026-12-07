# Development

The tested development environment is Windows with Python 3.13. The application
runtime uses the standard library. UI assets are plain HTML, CSS and JavaScript.
The PLC artwork lives in `source/web/icons/`. The multi-size ICO contains the
original 16–256 pixel PNG frames and is used by the Windows executable and tray;
the browser serves the same ICO as its favicon and PNG variants in the header.
Both the executable build and appliance image include these assets.

The running version comes from `source/logixlab/__init__.py`. Bump it for each
committed application revision; the HTML, API, tray tooltip and session receipt
use that exact value. Rebuild the executable after changing it, and restart the
app to activate new Python code. An existing process retains its loaded version.

## Run and test

From the repository root:

```powershell
py -3.13 -X utf8 source/launch.py --sample TextLab --data-dir .local/session
```

From `source/`:

Use affected modules for ordinary iterations, for example:

```powershell
py -3.13 -X utf8 -m unittest discover -s tests -p 'test_task*.py' -v
```

Run the complete behavioral suite at milestones, or when failures or changes to
shared behavior justify broader checks:

```powershell
py -3.13 -X utf8 -m unittest discover -s tests -v
```

The 2026-12-07 checkpoint for app `26.1207.083756` discovered 7,681 Python
tests on Windows and distributed them across eight isolated processes.
7,679 passed, and the two Linux-only socket tests were skipped. All 111
viewer tests passed. HTTP checks matched source and Windows results for
class-level TCP/IP reads, invalid attributes, and unavailable interface
data. The VMware runtime files and image checksum were verified.

The 2026-11-19 checkpoint for app `26.1119.172950` ran 6,863 Python tests
on Windows against commit `79383cb`. Two Linux-only socket tests were skipped.
The run reported 602 failures across 24 test methods. Three HTTP tests timed
out during server startup and passed on retry. Two arithmetic matrices and
19 guard tests still expected older integer-conversion and expression rules.
Their updated expectations passed, including all 880 matrix cases. All 83
viewer tests passed. The baseline was followed by targeted reruns of the 24
affected methods.

The Windows executable was smoke-tested against the Module Status Lab.
Task-end output snapshots paused and resumed while IOT captures continued.
The VMware image passed its checksum and embedded file checks against the
baseline. This checkpoint covers software behavior and packaged artifacts.

The 2026-11-12 milestone for app `26.1112.231317` ran 6,478 Python tests
against an unchanged source baseline, with two platform skips. Two HTTP checks
had outdated expectations: aggregate FLL's rejected-source message now lists
zero and -1, and the mixed-integer expression report now includes FAL/FSC.
After aligning those expectations, all 14 affected HTTP and mixed typed-integer
checks passed. All 51 viewer tests also passed. No execution algorithm needed
correction in this milestone; the full baseline was followed by focused checks,
not a second full-suite run.

Coverage descriptions now include qualified PID record copies, zero fills and
queue snapshots, matching typed mixed-integer constants, integer file operations
and the separate LREAL/simple-wide-index profiles. These software results do
not establish native Studio or physical-controller equivalence.

The bundled Conveyor, Data, AOI, Call, Text, Network, Structure, Layout and Flag
labs are public L5X fixtures. Native ACD inputs and generated ACD variants remain
local.

AOI connectivity checks include `test_native_aoi_routines.py`: separate parent
namespaces, original format-54 identities, signed TCP discovery, optional legacy
descriptions, unavailable protected children and rejected writes. The independent
inventory client applies a shared Routine budget across AOIs and Programs.

Download identity tests in `test_source_object_verification.py` and
`test_device_payload.py` cover scope, cached source changes, partial Symbol
coverage and atomic temporary-object rejection. These checks use no native SDK.
`test_native_auxiliary_symbols.py` additionally checks bounded original component
bindings, import forwarding and the separation from public/runtime tag discovery.
`test_native_tables.py` checks the original format-38 Table inventory, explicit
collections, source validation and unchanged public/model Table catalogs.

## Native SDK acceptance probe

### Saved download reconnection

Version `26.1023.203747` adds `--save-downloaded-acd`. Following a successful
source-equivalent download, the probe saves a new `downloaded.ACD`, closes the
SDK project, reopens that file and verifies Go Online. Cleanup returns Offline.
The original ACD and the probe's input copy remain unchanged. Use a new private
output directory for every attempt:

```powershell
py -3.13 -X utf8 source/tools/probe_native_sdk.py --project .local/Controller.ACD --url http://127.0.0.1:8786 --path 'Emulator\192.0.2.8\Backplane\0' --operation download --save-downloaded-acd --output .local/native-probes/download-save
```

Use the current emulator's driver and address. The flag is download-only and
does not enable general project replacement. The receipt independently checks
the saved file hash, its changed download UID, preserved source-correlation
anchors and the SDK's successful reopen/Online result. It reports failed save
or reconnection outcomes without repeating the native operation.

The saved file represents that specific installed model. The emulator's
installation remains memory-only: reset, reconfiguration, reload or restart
clears it. The original pre-download ACD can fail Go Online because its download
identity is stale. This workflow does not establish full upload, Studio GUI
monitoring or persistence of the emulator model across restarts.

### Other probe options

Version `.151` adds `--save-uploaded-acd` for an upload case. After `UploadAsync`
succeeds, the helper goes Offline, saves a new `uploaded.ACD`, closes and reopens
it through the SDK, verifies Offline again and exports `uploaded.L5X`. Both
files belong to the new private output folder; existing files are not replaced.
An upload failure skips this save sequence. Saving or reopening is not retried.

The report checks the artifact hashes, native reopen receipt and bounded L5X
structure under `saved_uploaded_acd_verified`. This establishes saved/reopened
artifacts, not equivalent uploaded logic or values; `uploaded_logic_equivalence`
remains `NOT ASSESSED`. Compare the exported L5X with the original project
separately. Original controller-source and merge-baseline checks still apply.
The option is rejected for connection, download, mode and edit operations.

The `.151` private minimal upload fixture passes `UploadAsync`, but its
`SaveAsAsync:uploaded.ACD` trial reports `LgxSrv_E_UNHANDLED_EXCEPTION` and stops
the SDK service before creating an ACD. The report remains failed, with
`upload_result_persistence="failed"`; no saved/reopened artifact or complete
upload is claimed. Original files and emulator state are preserved, endpoint
cleanup is confirmed, and post-fault SDK Offline cleanup is skipped. This save
trial is not repeated after the fault. Its temporary Controller/clock/Task
responses remain unshipped.

Version `.135` adds an upload-only [separate offline merge target](upload-merge-targets.md)
with independent emulator-source and private-working-copy hash checks.

Upload/download cases also retain [transfer-specific checkpoints and an offline
analysis report](native-transfer-diagnostics.md), independent of the SDK result
and cleanup confirmations.

For long upload/download diagnostics, optional
[compressed transfer recording](transfer-trace-recording.md) preserves cursor
pages while the single native SDK process runs.

The optional `tools/probe_native_sdk.py` runs the public Logix Designer SDK
against an already running, source-bound LogixLab endpoint. It requires Windows,
the .NET 8 SDK and a separately installed compatible Logix Designer SDK. The
client package is pinned to `2.1.974`; SDK binaries are never included in this
repository or the app. The installed SDK's local NuGet feed is detected under
the public Documents folder; `--sdk-feed` selects another local feed.

Import the matching ACD into LogixLab, enable the L85E anonymous native read-only
endpoint, and disable protocol and Device I/O writes. Use the current UI URL and
the actual Linx path for that endpoint:

```powershell
py -3.13 -X utf8 source/tools/probe_native_sdk.py --project .local/Controller.ACD --url http://127.0.0.1:8786 --path 'Emulator\192.0.2.8\Backplane\0'
```

The address above is a documentation example; substitute the emulator IP. The
probe checks the endpoint address, port, profile, source ACD/L5X hashes, instance
and read-only policies before calling the SDK and again afterward. Version `.63`
also requires zero TCP clients, an available free lease, zero inhibit mask and
disabled project-transfer, edit, tag-write and mode-change authority. It builds its
helper and opens an ACD copy in a new ignored `.local/native-probes/` directory.
Windows helper processes run without console windows. No service is stopped or
reconfigured.

The default connection test records Go Online, connected state, controller mode,
Go Offline and cleanup state. Add `--tag "Controller/Tags/Tag[@Name='Example']"`
to test a generic online byte-array read; repeated `--tag` options are supported.
Version `.84` adds `--tag-read-type BOOL`, `DINT` or `REAL` to call the matching
typed SDK getter. The default `BYTE_ARRAY` keeps the generic byte-array API.
The selected type applies to every `--tag` in that invocation. Typed reads
require a connection case with at least one tag; upload/download/edit/mode
cases cannot select a typed getter. Reports retain the requested API type and
the actual method result. A typed getter does not establish native addresses.
Use `--operation upload` for a separate upload attempt. Version `.63` adds
`--operation download` to call the public SDK's `DownloadAsync` against that same
source-bound endpoint. This tests programming preparation while the endpoint's
project-transfer authority remains disabled. Its temporary coordination lease
and Run Mode Inhibit can be exercised. Version `.64` adds owner-scoped
[preparation](programming-preparation.md) and retention of source-established
disabled redundancy. Full native download is unfinished; the current
implementation stages supported definition values and accepts temporary
[Resilient Transport setup](resilient-transport.md) and
[bounded device fragments](transport-fragments.md) on class `0x412`. Device
processing, library-data and active metadata writes remain unsupported. Version
`.70` adds [structural payload inspection](device-payload-inspection.md), shared
by the runtime's denied `0x06` operation and an offline summary tool.
Version `.71` adds [temporary Template models](template-staging.md) in the
runtime. Descriptor and contiguous-write checks do not interpret compiled types
or enable batch execution.
Version `.72` adds [temporary Diagnostics Message models](diagnostic-staging.md).
They publish atomically with the temporary Templates and remain separate from
active controller diagnostics.
Version `.73` adds [object graphs](object-staging.md), reciprocal references and
scoped coordination checks, published atomically with the other models.
This expected
SDK failure still produces exit code one. Upload/download probes reject `--tag`.
Tag setters remain outside this tool. Version `.78` adds an
[online-edit diagnostic](native-online-edits.md) with a generated NOP-only
`AcceptEdits` request and an independent `LeaveEdits` comparison; finalizing and
assembling edits remain unavailable.

Version `.74` adds explicit `--operation modes` for
[Remote Run/Program validation](controller-mode.md). This case executes logic:
SDK Run must advance scans, SDK Program must freeze them, and webpage API
Run/Program must read back through the SDK. It requires an executable project
stopped in Remote Program, with a 1..100 ms interval and external writes disabled.
It restores Program and Offline, preserves the source ACD, and retains the
resulting emulated tag values and scan history. Other operations do not request
mode changes and require unchanged modeled values/time.
The SDK caches externally changed modes until its next background status poll;
the mode probe allows up to eight seconds for each expected readback.
Version `.75` extends this probe to two SDK Run/Program cycles and checks the
controller's committed prescan count, consumed first-scan flag and idempotent
webpage Run requests. It requires the `.75` Run-entry status fields.
Cleanup allows up to 40 seconds for Linx transports that remain open after
Forward Close until the endpoint's 30-second idle timeout. This wait still
requires zero TCP clients, a free uninhibited lease and empty temporary state,
and rechecks the bound source and instance on every poll.

For example, run the same probe with the explicit operation:

```powershell
py -3.13 -X utf8 source/tools/probe_native_sdk.py --project .local/Controller.ACD --url http://127.0.0.1:8786 --path 'Emulator\192.0.2.8\Backplane\0' --operation download
```

`summary.json`, `sdk-result.json`, before/after app state and protocol traces,
and build/SDK logs remain private. These files contain project paths and tag
values. SDK results include each step, error types/messages, timings and
timestamped events. Exit zero requires the requested steps to succeed, cleanup
to confirm Offline, endpoint cleanup and source/model checks to pass. Endpoint
cleanup passively waits up to eight seconds for asynchronous socket closure,
lease release, a zero inhibit mask, closed Resilient Transport setup with no
allocated fragment buffer, zero fragment counts/byte totals and empty
advertised descriptor/value stages.
Any advertised payload-inspection state must also be idle and empty, with no
execution or signature-verification authority.
Any advertised Template stage must be empty, with installation and definition
exposure disabled.
Advertised diagnostic stages must also be idle and empty, with installation and
definition exposure disabled.
An advertised object stage must also be idle and empty, with reference-validation
state reset, closed temporary coordination and installation disabled.
An advertised [download image](download-image.md) must be idle with no allocated
tables, retained records, source binding or temporary readback. Initial-value
transfer, compiled-routine installation and commit authority remain disabled.
Admission also checks those stages and rejects active transfer/commit authority.
`cleanup_confirmed` records that check;
it does not turn an unsupported operation into a success. The source-copy hashes,
tags, scans, model time, change history and mode must remain unchanged.
Failed tag reads, upload or download are retained as failures even when
connection succeeds. A timeout is incomplete;
inspect the retained diagnostics before starting another attempt. Concurrent
client traffic can contribute to the endpoint's request-count delta. These
results do not establish Studio GUI monitoring or native controller equivalence.
Reports hash the helper sources and runtime files, including its managed DLL;
the .NET apphost EXE alone does not identify the executed implementation.
Version `.83` retains `native_sdk_diagnostic_codes` from both exception chains
and logged import XML. The top-level import exception can omit the useful
mnemonic reported inside an `ImportLog` event. The sorted, unique code list
records those diagnostics without inferring which packet caused them.
Version `.79` checks that `LdSdkService` is Running before creating the SDK
helper or opening a native project. This check reads service status only.
Version `.82` stops further tag reads and ordinary Offline calls after an
observed fatal/server-faulted SDK exception. It still attempts project disposal
and records `sdk_server_faulted` separately from `native_sdk_offline_confirmed`
and endpoint `cleanup_confirmed`. Cleared emulator sockets do not prove that
the SDK reached Offline. This guard does not repair the underlying SDK fault.
The [isolated research session probe](research-session-probe.md) can exercise
the custom emulator's signed protocol without that service; its results remain
separate from native Studio acceptance.

The helper closes backend HTTP connections explicitly and permits at most three
attempts for pure session-token and observation reads after a transport error.
Recovered read failures are recorded as `backendReadRecoveries`. SDK operations
and controller-mode commands are never retried. An initial `.79` mode test
failed on a prematurely ended backend HTTP read after successful SDK mode
cycles. A fresh test passed all 17 steps and 114 verified signed requests with
no recovered reads; the first failure's cause remains unconfirmed.

The `.79` suite runs 1,118 tests: two skips on Windows and four on Linux, where
three additional independent-client tests require optional `cryptography`.
The rebuilt appliance passes 301 live wire checks. All 66 application modules
and served browser assets match source, and the Windows artifact includes the
new modules with the matching version. An independent client using a fresh key
and the server's ordinary nonce passes 18 real TCP checks, including preparation
and typed readback of all 904 records in the retained device payload.

Native `.79` connection/Offline passes nine steps and 81 verified requests.
Tag reads remain unavailable across 83 requests; upload still fails across 199,
and download fails across 182 after temporary image preparation succeeds.
Those cases confirm cleanup. The mode repeat described above confirms both SDK
and webpage Run/Program propagation. The isolated edit test verifies 98 signed
requests but again faults the SDK and leaves native cleanup unconfirmed;
explicit emulator cleanup restores the main listener. Source ACD hashes remain
unchanged. Native SDK testing was paused at that revision; complete transfers and online edits
remain unimplemented.

Version `.80` adds source-bound [Task identities and settings](task-metadata.md),
an independent [upload inventory reader](upload-inventory-client.md) and an
[offline download capture comparator](download-replay.md). This iteration passes
91 focused tests covering those changes and related routing/import/appliance
behavior. The full suite was not rerun. The signed research session passes
21 owned TCP checks, including the Task Inhibit read and all 904 temporary
download results. A separate upload inventory replay reads three scalar values
in 23 requests while preserving source, model and scan state. The rebuilt
appliance passes 11 focused wire checks; all 68 application modules and served
browser assets match source and the packaged Windows version. Native SDK use
remains paused, so these results do not establish native transfer or online-edit
acceptance.

Version `.81` adds ordered source-bound Task Program lists, explicit periodic
rates and positive watchdog settings in exact microseconds. The independent
inventory reader checks Task catalogs, native Program links, unknown references
and duplicate scheduling while retaining unavailable bindings. Its four owned
TCP scenarios complete 139 verified signed exchanges. The iteration passes
43 focused tests (27 Task and 16 inventory tests); the full suite was not rerun.
Task execution slot attribute 16 remains unavailable. Native SDK use remains
paused, and the upload/download/edit acceptance boundaries are unchanged.

Version `.102` extends the independent inventory reader with paginated Template
definitions, multidimensional atomic arrays and raw UDT value bytes. It passes
45 focused tests covering decoder bounds, actual signed TCP reads and cleanup
after malformed replies. Separate source-bound array and structured-project
probes pass 34 signed checks each. The structured temporary-download probe
passes 44 signed checks, prepares 911 records and completes 70 inventory reads
while preserving source files and model state. These probes use no SDK or
Windows services. The full suite was not rerun; native transfer acceptance and
typed UDT value decoding remain unfinished, and SDK testing remains held.

Version `.103` adds an SDK-free supported-edit case to the combined research
probe. Forty-seven focused tests cover real independently keyed TCP activation,
repeated replacements, source changes, denied targets and a lost commit reply
without retries. The source-bound structured-project case completes 44 transfer
checks, 911 temporary record readbacks and 70 inventory requests; its separate
disposable edit app completes 15 signed checks plus fresh-session readback,
next-scan execution, inventory and an edited L5X export/reload. Synthetic code
containers test only the custom model's contract. The main app and original
source pair are preserved; native SDK acceptance remains unassessed while SDK
testing is held. The full suite was not rerun.

Version `.104` adds source-bound UDI Definition IDs and read-only AOI metadata.
Seventy-four focused tests cover identity parsing, source/manifest consistency,
protected headers, real signed reads, import/reload and affected client/appliance
behavior. A separate unchanged offline project supplies 68 original IDs and
three protected headers through research-profile loopback TCP, with no scans or
SDK calls. Signed exchange checks use a matching L85E fixture. The combined
structured-project probe still passes 44 transfer checks, 911 temporary records
and 15 edit checks; inventory now completes 72 requests including AOI discovery.
Native Studio acceptance and compiled AOI upload remain unassessed; SDK testing
is held, and the full suite was not rerun.
The frozen `.81` protocol probe passes 24 signed checks plus 56 independent
inventory reads against the retained source pair. The rebuilt appliance passes
15 focused wire checks; all 69 application modules and the served/packaged
browser assets match source and version.

Version `.82` adds [Program-scoped native Routine identities and limited legacy
Executable descriptions](executable-metadata.md). The independent inventory
reader preserves Program scope when child IDs overlap and checks each nested
catalog independently. The iteration passes 100 focused routing, import,
appliance and inventory tests, plus 32 SDK-probe tests. The full suite was not
rerun. The signed research session passes 30 owned TCP checks and 60 independent
inventory reads, including preparation/readback of all 904 temporary download
results. The rebuilt appliance passes 19 focused wire checks; all 71 application
modules, served browser assets and packaged Windows version match source.

SDK testing resumed for `.82`. Connection/Offline succeeds in nine steps with
79 verified signed requests. Native tag reads still report
`RxDA_E_NO_ONLINE_ADDRESS` across 81 requests. Upload still fails controller
collection across 197; download still fails device transfer across 180 after
preparing all 904 records, 16 tables, two routines and 15 linked symbols.
All these cases confirm endpoint cleanup and unchanged source/model state.

The rebuilt fault-aware helper separately passes connection/Offline with 79
verified requests and an explicit native Offline confirmation. An isolated
`AcceptEdits` attempt verifies 95 signed requests and reports
`XMLSrv_E_IMPORT_ABORTED_NO_CHANGES`; its import log contains
`RxCsE_ASA_ATTRIBUTE_LIST_ERROR`. The import interval includes an unsupported
Controller attribute 31 read. This identifies a missing field without proving
it alone causes the import failure. This attempt reports no fatal SDK exception,
confirms native Offline and endpoint cleanup, and preserves the source/model.
The isolated instance is stopped and the main listener restored. Full native
transfers, tag monitoring and active online edits remain unfinished.

Version `.83` adds the explicit source-bound [overflow-reporting
setting](controller-overflow-setting.md) requested by online import. The
iteration passes 38 focused Controller configuration/mode tests and 33 SDK-probe
tests. The full suite was not rerun. The independent signed session passes 31
owned TCP checks and 60 inventory reads, including preparation/readback of all
904 temporary download results. The rebuilt appliance passes 22 focused wire
checks; all 71 application modules and served/packaged version/assets match
source. The isolated native import reads the new field, then reports
`RxCsE_ASA_NO_PERMISSION` at a denied Controller service `0x55`. It verifies
99 signed requests, confirms native Offline and endpoint cleanup, and preserves
the source/model. No fatal SDK fault is reported in that attempt.

Fresh `.83` SDK connection/Offline succeeds across 79 verified requests. Tag
reads still fail online-address discovery across 81; upload still fails
controller collection across 197; download still fails device transfer across
180 after preparing all 904 records. A separate `LeaveEdits` NOP import while
online succeeds across 93 requests. That result establishes a local pending
import on the private SDK project, not controller acceptance. Each case confirms
native Offline and endpoint cleanup, unchanged source/model state, and no
reported fatal/server-faulted SDK exception. Complete native tag monitoring,
upload/download and active edits remain unfinished.

Version `.84` adds source-bound [Program preparation
reservations](program-reservations.md), subordinate to the Controller edit
reservation. They block Run while held, retain zero active changes and clear
with their owning context. The iteration passes 107 focused reservation,
Controller mode, routing and SDK-probe tests. The full suite was not rerun.
The independent signed session passes 33 checks and 60 inventory reads,
including all 904 temporary preparation results. The rebuilt appliance passes
24 focused wire checks; all 71 application modules and served/packaged
version/assets match source.

Two isolated native experiments supplied a hypothetical Controller `0x55`
reply, absent from the public app. The first exposed the Program Semaphore
path; the second used its implemented reservations and advanced to a denied
Program attribute-27 UDI Stack Size write. The second verifies 103 signed
requests and confirms native Offline and endpoint cleanup with unchanged
source/model. Separate BOOL and DINT getters, using the updated probe against
the prior `.83` runtime, each verify 80 requests and still report
`RxDA_E_NO_ONLINE_ADDRESS`, with confirmed cleanup and no fatal SDK fault.
These results do not establish accepted edits or native tag monitoring.

Fresh `.84` native connection/Offline succeeds across 79 verified requests.
The SDK/webpage Run/Program case also succeeds across 113, checking actual scan
advancement, prescan counts and Program stops in both directions. It retains
the resulting modeled execution history and restores Program and Offline.
Download still fails device transfer across 180 after preparing all 904 records;
cleanup clears the image, lease, inhibit and Program reservations. All three
cases confirm native Offline and endpoint cleanup with no reported fatal SDK
fault. Source ACD bytes remain unchanged. Native upload and local pending-edit
import were not repeated in this focused iteration; their `.83` results remain
separate from `.84` acceptance.

Version `.85` adds an owned Controller edit-preparation phase and a zero
Program UDI-stack proposal for complete, unprotected projects without AOIs.
Program holds, phase lifetime and Run inhibition share the same lease;
cleanup removes all temporary proposals. Active stacks and routines are
unchanged. The iteration passes 133 focused tests and 37 independent signed
checks, 60 inventory reads and all 904 temporary download-record results.
The full suite was not rerun. The SDK trace parser also retains outer wrapper
errors separately from signed inner failures, with no MAC-authentication claim.
After that parser change, 44 affected edit/probe tests pass, including its new
outer-fragment rejection test: 134 distinct focused cases pass in this iteration.

The rebuilt `.85` appliance and packaged executable share the current version
and browser assets; all 71 running application modules match source. Its 27
focused wire checks pass. Fresh native connection/Offline succeeds across 79
verified requests, and SDK/webpage mode control succeeds across 113 with actual
scan and prescan checks. Native upload still fails controller collection across
197; download still fails device transfer across 180 after all 904 temporary
records are prepared. These four cases confirm native Offline and endpoint
cleanup with no reported fatal SDK fault. Mode testing retains its execution
history and restores Program; the original ACD remains unchanged.

An isolated `.85` native import accepts edit preparation and the zero Program
stack proposal, then fails at the first compiled Routine fragment across 103
verified requests. Source/model are unchanged and endpoint cleanup completes;
native Go Offline returns `RxE_COMM_NOTOPEN` and remains unconfirmed for that
case. Project close succeeds and no fatal SDK exception is reported. The
isolated application is stopped and the guest's temporary SSH forwarding
extension restored. Compiled edit transfer and active controller edits remain
unfinished.

Version `.86` separates compiled edit fragments from the download receiver.
Its source-bound RLL target must remain under the owner's Program reservation
and open preparation phase. The bounded receiver retains bytes and completion
hashes, rejects installation, and clears storage with reservation/context
cleanup. The iteration passes 159 focused tests, 39 independent signed checks,
60 inventory reads and all 904 temporary download-record checks; the full
behavioral suite was not rerun.

An isolated native import using public `.86` sources delivers all 11 fragments
of a 4,304-byte container, then fails at the explicit installation boundary
across 111 verified requests. Independent offline reassembly matches the
receiver's hash; its ELF candidate is a 4,284-byte ARM ELF32 relocatable object
with 14 sections and 42 symbols. No native instructions are executed or linked.
An additional private final-receipt hypothesis exposes a different 688-byte
Routine transfer setup; that experiment fails too and its changed reply is
absent from the public app. Both edit cases preserve source/model state,
confirm endpoint cleanup and project close, report no fatal SDK fault, and
leave native Offline cleanup unconfirmed. The isolated applications are stopped.

The rebuilt `.86` main appliance passes 27 focused wire checks; all 72 running
application modules, served browser assets and executable version match source.
Fresh native connection/Offline succeeds across 79 verified requests, and
SDK/webpage Run/Program control succeeds across 113 with real scan/prescan
checks. Download still fails device transfer across 180 after preparing all
904 records. These three cases confirm native Offline and endpoint cleanup
and report no fatal SDK fault. The resulting mode-test execution history is
retained and Program is restored. Native upload was not repeated; its `.85`
controller-collection failure remains separate from `.86` acceptance.

Version `.87` adds paired compressed Routine source staging, active format-177
DataType IDs, supported six-word IOI translation and a detached execution-plan
check. Source and code share their storage limits, owner/target binding and
absolute deadline. Preflight/cleanup require both to be empty. The iteration
passes 186 focused tests, 41 independent signed checks, 60 inventory reads and
all 904 temporary download-record checks. The full suite was not rerun.

An isolated native import using final public `.87` sources receives the
4,304-byte compiled container and a 692-byte source container in 13 fragments.
The 1,790-byte XML decodes into 10 rungs; all 27 object references resolve using
the original symbol/routine identities and 242 native DataType IDs. Candidate
planning succeeds without touching active execution. Independent reconstruction
matches the recorded content/neutral-text hashes; the original nine parsed
rungs are unchanged after the inserted NOP. The import still fails at the
installation boundary across 115 verified requests. Project close and endpoint
cleanup succeed; native Offline reports `RxE_COMM_NOTOPEN` and remains
unconfirmed for this case. No fatal SDK fault is reported. Earlier isolated
captures used a modified code receipt or a decoder-only `.87` snapshot and do
not establish acceptance of the final implementation.

The rebuilt `.87` main runtime passes 27 wire checks. All 73 application
modules, served assets and the executable version match source. Native
connection/Offline succeeds across 79 verified requests; SDK/webpage mode
control succeeds across 113 with scan/prescan checks. Download still fails
device transfer across 180 after 904 temporary records are prepared. These
three cases confirm native Offline and endpoint cleanup with no reported fatal
SDK fault. Mode-test history is retained and Program is restored. Native upload
was not repeated; earlier controller-collection failures remain separate.

Version `.88` acknowledges validated source storage, parses signed control 8
and retains the observed [post-source record](edit-post-source.md). The opaque
record shares the existing ownership, source binding, capacity and deadline;
its receipt does not update native identities or accept active edits. Unknown
inner operations receive signed errors without invalidating the session.
The iteration passes 201 focused tests, 44 independent signed checks, 60
inventory reads and all 904 temporary download-record checks. The full suite
was not rerun.

An isolated native import using final public `.88` application sources retains
the 4,304-byte code container, 692-byte source and 20-byte post-source record.
All 27 object references resolve to 10 candidate rungs and the execution-plan
check passes. The case verifies 120 signed requests, then fails at Controller
`0x59` with four zero payload bytes. Its contract remains unresolved and the
public endpoint denies it. Unlike `.87`, native Go Offline/readback succeeds;
endpoint cleanup also completes, source/model are unchanged and no fatal SDK
fault is reported. The earlier receipt-only hypotheses are private diagnostic
evidence, separate from this final-source result. Active source replacement,
accepted controller edits, Test, Untest and Assemble remain unfinished.

The rebuilt `.88` main runtime passes 27 wire checks; all 73 application
modules, served assets and the packaged version match source. A fresh native
connection/Offline succeeds across 79 verified requests. Upload still fails
controller collection across 197; download still fails device transfer across
180 after preparing all 904 temporary records. All three cases confirm native
Offline and endpoint cleanup, preserve source/model and report no fatal SDK
fault. The runtime is left stopped in Program. Native mode cycling was not
repeated in this iteration; its earlier results remain separate.

Version `.89` adds [atomic Program-mode RLL replacement](supported-routine-edits.md).
Completed, validated candidates survive Program release under the owning
Controller lease. The observed zero-payload-word `0x59` profile rechecks source
bindings and runtime revision, validates a detached engine with preserved live
values/history, and publishes it under the scan lock. Access defaults off and
has a dedicated webpage control. Active logic receives a separate revision and
digest; the original artifact binding remains unchanged and no file is written.

The isolated native SDK `AcceptEdits` import succeeds across 119 verified signed
requests. It inserts `MOV(123,SpeedSetpoint);`, preserves the original nine rung
ASTs and other routine, and leaves values/scan history unchanged at activation.
An independent subsequent scan changes the setpoint from 50 to 123. Native
Offline/readback and endpoint cleanup succeed with no reported fatal SDK fault.
The private empty-success hypothesis remains separate from this actual
replacement/execution evidence. Full native edit lifecycle and GUI acceptance
are still unverified.

The milestone software suite runs 1,263 tests successfully, with two expected
Linux-only listener checks skipped on Windows. The independent source-pair
check passes 44 signed checks, 60 inventory reads and all 904 temporary
download-record checks, with edit application disabled. Browser JavaScript
syntax checks pass. These checks are separate from native SDK acceptance.

The rebuilt `.89` main runtime passes 27 wire checks. All 74 application modules,
served assets and the packaged version match source. Fresh native
connection/Offline passes across 79 verified requests; two-way Run/Program
control and scan/prescan checks pass across 112. Both confirm Offline and
endpoint cleanup with no reported fatal SDK fault. Mode-test history is retained
and Program is restored. The isolated edited routine is separate from the
original main demo. Upload/download were not repeated in this milestone; their
earlier incomplete native results remain separate.

Version `.90` extends the supported-edit diagnostic with `--second-edit-code`
and `--reconnect-edits`. Both require `--operation edits --apply-supported-edits`
and enabled supported edit access. The second insert uses the same open SDK
project and routine; `--reconnect-edits` performs Offline/Online after each
insert, including the final one. For example, append:

```powershell
--operation edits --apply-supported-edits --edit-code 'MOV(123,SpeedSetpoint);' --second-edit-code 'MOV(456,Parts.PRE);' --reconnect-edits
```

Use matching existing tags/routines in an isolated demo. A fresh ACD-copy case
requires unmodified runtime logic (revision 0); sequential inserts remain in
the same native project. Per-insert snapshots verify the exact new rung AST,
all preceding rungs, revision increments and preserved values/history/config.
Reconnection must preserve the full edited model. A success call without these
checks is insufficient. Separate trace intervals retain each import's result.
Transient transport failures can retry pure local trace reads; SDK imports and
mode requests are never automatically repeated.

The two-import case succeeds both with reconnect (315 verified signed requests)
and while continuously online (159). The latter then executes both inserted
instructions in one emulator scan. Original ACD hashes and the separate main
demo are preserved, with clean native Offline/readback and no reported fatal
SDK fault. These results cover the same open SDK project and the custom
execution model; persistent edited-project round trips, Studio GUI editing and
the full edit lifecycle remain unverified. The iteration passes 133 focused
software tests; the full milestone suite was not repeated.

The rebuilt `.90` main runtime passes 27 live wire checks. Its 74 application
modules, served webpage and Windows package match source. A fresh SDK
connection/Offline case passes across 79 verified signed requests with unchanged
logic/values, clean connection cleanup and no reported fatal SDK fault. The main
demo remains stopped in Program at logic revision 0, with supported edit access
enabled. Isolated edited instances are stopped. Upload/download and Run/Program
mode cycling were not repeated in this iteration.

Version `.91` adds checked `--edit-insert-position`/`--edit-replace-count` ranges,
`--second-edit-program`/`--second-edit-routine`, and corresponding
`--second-edit-insert-position`/`--second-edit-replace-count` options. Positions
are zero-based; counts must fit the loaded routine after preceding predicted
edits. The default NOP diagnostic still allows only a zero-position insert.
These options require explicitly enabled supported edits and validate every
target/range before invoking native operations. For the demo, append:

```powershell
--operation edits --apply-supported-edits --edit-code 'MOV(123,SpeedSetpoint);' --edit-insert-position 1 --edit-replace-count 1 --second-edit-code 'MOV(456,Parts.PRE);' --second-edit-routine Reporting --second-edit-replace-count 1 --reconnect-edits
```

The first replacement case stopped at the additional Metadata Definition
request with unchanged active logic and clean Offline. The supported
[temporary metadata profile](edit-post-source.md#replacement-metadata) now lets
the native case complete both replacements and reconnects across 307 verified
signed requests. It retains one opaque metadata record per edit without active
metadata writes. Both imported instructions execute, and a saved
[L5X working copy](edited-logic-l5x.md) reloads into a separate emulator and
executes them again from original initial values. The main demo and original
ACD are preserved. Native Studio L5X import, GUI editing and the full native
edit lifecycle remain unverified. The iteration passes 142 focused software
checks and browser JavaScript syntax validation; the full suite was not run.

The rebuilt `.91` main runtime passes 27 live protocol checks; its 75 application
modules, served webpage and Windows package match source. A fresh SDK
connection/Offline case succeeds across 79 verified signed requests. Upload
still fails controller-collection processing (197), and download still fails
device transfer (180); both preserve the model and confirm Offline/endpoint
cleanup without a reported fatal SDK fault. An additional 22 existing metadata
staging/value tests pass, bringing targeted software checks to 164. The main
demo remains in Program at revision 0, with supported edit access enabled.
Isolated edited instances are stopped; the original ACD is unchanged.

Version `.92` adds `--save-edited-acd` and repeatable `--post-edit-tag` options.
Both require `--operation edits --apply-supported-edits`. For a demo replacement
followed by an insertion in the same routine, append:

```powershell
--operation edits --apply-supported-edits --edit-code 'MOV(123,SpeedSetpoint);' --edit-insert-position 1 --edit-replace-count 1 --second-edit-code 'MOV(456,Parts.PRE);' --second-edit-insert-position 2 --reconnect-edits --save-edited-acd
```

The save option runs after Go Offline and creates new private
`emulator-edited.L5X`, `edited.ACD` and `reopened.L5X` files through native SDK
import/save/reopen. Its receipt and the reopened source must pass
[logic and initial-value checks](edited-logic-l5x.md#optional-native-acd-save-diagnostic)
before `saved_edited_acd_verified` is true. It does not save the original native
project or automatically load the new source into the emulator.

For one accepted edit, [direct native edit persistence](native-edit-persistence.md)
uses `--save-native-edits-acd SOURCE.L5X` with a matching saved-download
`--connection-target` and `--reconnect-edits`. It saves the same SDK project,
reopens its ACD and verifies Online. Source/values and fixed correlation anchors
are checked independently, allowing the native Copy UID change. This option is
separate from `--save-edited-acd`, which imports a neutral L5X; they cannot be
combined. Neither path resolves complete edited-controller upload.

`--post-edit-tag "Controller/Tags/Tag[@Name='SpeedSetpoint']"` diagnoses a DINT SDK
read after imports/reconnects and before final Offline. Up to eight bounded
XPaths are accepted. Read failures mark the overall diagnostic failed while
retaining separate `supported_edit_applied` evidence and attempting ordinary
cleanup; a fatal SDK fault prevents further native operations. This is separate
from the connection-only `--tag` option.

The mixed-edit save case succeeds across 313 verified signed requests. Native
save/reopen preserves the edited ASTs and initial tag values. Rebinding a private
emulator to the resulting ACD/L5X pair permits a fresh SDK connection/Offline
case across 79 requests; one subsequent emulator scan executes both changes.
The post-edit tag-read repeat applies both edits across 316 requests but fails
`RxDA_E_NO_ONLINE_ADDRESS`, confirming that monitoring remains unfinished.
All cases confirm native Offline and endpoint cleanup without a reported fatal
SDK fault. The main demo and original ACD remain unchanged. The iteration passes
49 focused software tests; the full suite was not run.

The rebuilt `.92` main runtime passes 27 live protocol checks. All 75 application
modules, served webpage and Windows package match source and version. Its fresh
SDK connection/Offline case succeeds across 79 verified signed requests, with
unchanged model state, confirmed cleanup and no reported fatal SDK fault. The
main demo remains stopped in Program at logic revision 0 with supported edit
access enabled; isolated edited instances are stopped. Upload/download and
Run/Program cycling were not repeated in this focused iteration.

Version `.93` adds [source-bound CPT expression translation](routine-source.md#cpt-expression-references).
For the isolated demo's original nine-rung routine, the native edit diagnostic
can append the two checked rungs with:

```powershell
--operation edits --apply-supported-edits --edit-code 'CPT(SpeedCommand,(SpeedSetpoint*2)+7);' --edit-insert-position 9 --second-edit-code 'XIC(StartPB)ADD(SpeedCommand,10,SpeedCommand);' --second-edit-insert-position 10 --reconnect-edits
```

The native case succeeds across 314 verified signed requests. Its edit-time
checks preserve values, scan history and unrelated routines. Three later scans
produce SpeedCommand 107, 137 and 157 as queued device inputs change; HTTP
snapshots and per-transaction receipts confirm application at scan boundaries.
An exported L5X reloads and reproduces 107/137 from the original initial values.
Final native Offline and endpoint cleanup succeed without a reported fatal SDK
fault. The iteration passes 70 focused tests; the full suite was not run.

Before this fix, the native CPT transfer reached source decoding but failed
reference translation. That case preserves the active model and closes the
endpoint, while native Go Offline returns `RxE_COMM_NOTOPEN` and remains
unconfirmed. A separate private cache-refresh experiment still fails
`RxCL_E_CANNOT_UPLOAD_PHYS_ADDR` before tag-address requests; it confirms native
Offline and model preservation. Its correlation override is not shipped.
These failures do not establish monitoring support. Original ACD data and the
separate main demo remain preserved.

The rebuilt `.93` main runtime passes 27 live protocol checks. All 75 application
modules, served webpage and Windows executable match source and version. Its
fresh SDK connection/Offline case succeeds across 79 verified signed requests,
with unchanged logic/values, confirmed cleanup and no reported fatal SDK fault.
The main demo remains stopped in Program at revision 0 with supported edit
access enabled. Isolated candidates are stopped and external writes are
disabled. Upload/download and Run/Program cycling were not repeated in this
focused iteration.

Version `.94` extends the supported edit profile to
[CMP expressions and static array operands](supported-routine-edits.md#comparisons-and-array-operands).
For the original nine-rung demo, append:

```powershell
--operation edits --apply-supported-edits --edit-code 'CMP(SpeedSetpoint>55)MOV(111,SpeedCommand);' --edit-insert-position 9 --second-edit-code 'CMP((SpeedSetpoint+5)>=65)ADD(SpeedCommand,9,SpeedCommand);' --second-edit-insert-position 10 --reconnect-edits
```

The comparison case succeeds across 314 verified signed requests and reproduces
all three tested outcomes after L5X export/reload. A separate array-demo case
succeeds across 315 and verifies indexed reads/destinations, CMP/CPT expressions,
queued external array writes and export/reload. Both reach revision 2 without
changing values or executing scans at import. Native Offline and endpoint
cleanup succeed with no reported fatal SDK fault. The new array ACD is generated
and reopened offline in private storage; original demo sources remain preserved.

Before each translation fix, an isolated unsupported import verifies the new
[signed rejection path](edit-post-source.md) across 120 requests. Both preserve
the model and confirm native Offline/endpoint cleanup. Container receipt remains
separate from execution-plan validation and activation. The iteration passes
131 focused software tests; the full suite was not run. Native tag monitoring,
upload/download and Test/Untest/Assemble remain unfinished.

The rebuilt `.94` main runtime passes 27 live protocol checks. All 75 application
modules, served webpage and Windows executable match source and version. A
fresh SDK connection/Offline case succeeds across 79 verified signed requests,
preserving model state and confirming cleanup without a reported fatal SDK
fault. The original main demo remains stopped in Program at revision 0 with
supported edit access enabled. Test candidates are stopped, external writes
are disabled and temporary SSH forwarding is restored. Upload/download and
Run/Program cycling were not repeated in this focused iteration.

Version `.78` also uses the Linux kernel's read-only address dump to discover
secondary IPv4 addresses and their actual prefixes. The network objects no
longer depend on an ioctl that returns only an adapter's primary address.
Loopback subnet matching remains available. A valid network-object response
does not establish that Linx has registered that address as a usable native
communications path; test that separately before a transfer or edit probe.

The temporary download image now backs the service `0x06` preparation response;
the next result request remains unsupported. Online import can acquire a
separate selector-1 reservation, without active edits or download authority.
See the [download](download-image.md#native-boundary) and
[edit](native-online-edits.md) results for the current native failure boundaries,
including the fatal SDK import result and its incomplete cleanup.

The `.78` suite runs 1,081 tests, with two Windows skips and one Linux skip.
Independent temporary download storage, source checks and readback, coherent
clock fields, online-edit probe admission/cleanup and Linux address enumeration
are covered. Native transfer/edit outcomes require the separate SDK tests.
The rebuilt `.78` appliance passes 294 live wire checks, including coherent
system time and denied unsigned edit reservations. All 64 application modules
and served browser assets match source; the Windows artifact contains the new
modules and matching version. Web Run advances scans with one prescan, and
Program freezes them. Fresh SDK tests on this rebuilt instance remain pending
SDK-service restoration after the fatal isolated edit test; previous candidate
results are retained separately.

The `.73` suite runs 976 tests, with two Windows skips and one Linux skip.
The normal-source SDK attempt models all 904 batch records, validates reciprocal
links and preserves scoped Symbols/Routines, then denies execution. Cleanup
returns Offline with unchanged source/model and empty temporary stages. See
[object-graph validation](object-staging.md#validation-and-remaining-work).
The rebuilt `.73` runtime passes 291 wire checks and the nine-step SDK
connection/Offline sequence. Download verifies 181 signed requests and models
all 904 records before the execution denial. All four public SDK cases confirm
Offline cleanup, empty temporary stages and preserved source/model. Application
modules and served webpage match source; the Windows artifact contains the new
module and matching version. Isolated substituted acknowledgements used for
next-request research are absent from this build.

The `.72` suite runs 960 tests, with two Windows skips and one Linux skip.
The normal-source SDK download attempt models 136 Diagnostics Messages and
242 Templates, covering 863 of 904 records. The 41 other records remain
unsupported. The batch is denied; cleanup returns Offline with unchanged
source/model and empty temporary stages. See
[Diagnostics Message validation](diagnostic-staging.md#validation-and-remaining-work).
The rebuilt `.72` runtime passes 291 wire checks and the nine-step SDK
connection/Offline sequence. Download verifies 180 signed requests, models all
136 Diagnostics Messages and retains execution denial. All four public SDK
cases confirm Offline cleanup, empty temporary stages and preserved source/model.
Application modules and the served webpage match source; the Windows artifact
also contains the new module and matching version.

The `.71` suite runs 949 tests, with two Windows skips and one Linux skip.
The normal-source SDK download attempt models 242 temporary Templates and
346,596 opaque definition bytes, then retains execution denial for the batch.
The source/model remain unchanged and cleanup empties all temporary state. See
[Template staging validation](template-staging.md#validation-and-remaining-work).
The rebuilt `.71` runtime passes 291 wire checks and the nine-step SDK
connection/Offline sequence. Download verifies 181 signed requests and models
all 242 Templates before the expected execution denial. The connection,
tag-read, upload and download cases each confirm Offline cleanup, empty
temporary stages and preserved source/model. Application modules and the served
webpage match source; the rebuilt Windows artifact also contains the new module.

The `.70` suite runs 939 tests, with two Windows skips and one Linux skip.
The normal-source SDK attempt decodes all 904 batch-record paths, including six
scoped records, then retains the execution denial with no records applied. See
[payload inspection validation](device-payload-inspection.md#validation-and-remaining-work).
The rebuilt endpoint passes 291 wire checks and the nine-step SDK connection
probe. Download verifies 181 signed requests and records one structural
inspection of 904 records before its execution denial. The connection, tag-read,
upload and download cases each confirm Offline cleanup, idle inspection state
and unchanged source/model.

The `.69` suite runs 924 tests, with two Windows skips and one Linux skip.
The normal-source SDK attempt completes temporary fragment staging and reaches
a denied device-operation request (`0x06`). See the
[fragment contract and validation](transport-fragments.md#validation-and-next-boundary).
The rebuilt runtime passes 291 wire checks and the nine-step SDK connection
probe. Download verifies 181 signed requests and confirms empty fragment staging
after its expected device-operation failure. The final connection, tag-read,
upload and download verification cases confirm Offline cleanup and preserved
source/model state. An earlier upload attempt exceeded the eight-second TCP
cleanup window; its incomplete report was retained and the repeated upload
confirmed cleanup within that window.

The `.68` suite runs 910 tests, with two Windows skips and one Linux skip.
The final-source candidate passes Resilient Transport setup and fails at an
unsupported segmented device-data container. The rebuilt runtime passes 287 wire
checks and the nine-step SDK connection/Offline probe. Download verifies 155
requests and confirms closed transport and empty temporary state after its
expected failure. All four probes preserve source/model state and confirm
Offline cleanup. See the
[transport contract and validation](resilient-transport.md#validation-and-next-boundary).

The `.67` suite runs 901 tests, with two Windows skips and one Linux skip.
The rebuilt endpoint passes 284 wire checks and the nine-step connection/Offline
probe. Download stages 432 definition values before failing at unsupported
Resilient Transport setup. All four probes confirm empty staging, cleanup and
unchanged source/model state. See [current value validation](metadata-values.md#validation-and-next-boundary).

The `.66` suite runs 887 tests, with two Windows skips and one Linux skip.
The rebuilt endpoint passes 281 wire checks and the nine-step connection/Offline
probe. Download accepts 23 staged definitions and fails at the unsupported
metadata-value write. All four public probes confirm cleanup and unchanged
source/model state. See [current metadata validation](metadata-staging.md#validation-and-remaining-work).

The `.65` suite runs 877 tests, with two Windows skips and one Linux skip.
The rebuilt endpoint passes 277 wire checks and the nine-step connection/Offline
probe. Download reaches Metadata Definition creation after descriptor staging;
library-data writes remain denied. All four public probes confirm cleanup and
unchanged source/model state. See [current native validation](library-staging.md#validation-and-remaining-work).

The `.64` suite passes all 861 tests, with two Windows skips and one Linux skip.
The rebuilt endpoint passes 273 wire checks and repeats the nine-step SDK
connection/Offline sequence. Download now accepts preparation and unchanged
redundancy before failing `RxCsE_DOWNLOAD_OF_LIBRARYOBJS_FAILED` at library
Create. All four public probe cases confirm endpoint cleanup and unchanged
source/model state. See [current acceptance details](programming-preparation.md#validation-and-next-gap).

The `.63` suite runs 853 tests on Windows and Linux, with two and one expected
platform skips. New tests cover operation selection, busy or programmable
targets, asynchronous closure, persistent leases, target replacement and trace
retention after cleanup failure. The rebuilt runtime passes 268 wire checks.
The public CLI completes all nine connection/Offline steps with 81 verified
signed requests. Tag-read and upload probes still fail across 83 and 197
requests. The public download probe verifies 104 requests, accepts Run Mode
Inhibit and fails `RxCsE_ASA_NO_PERMISSION` at Controller service `0x60`.
All four probes report `cleanup_confirmed: true`, preserve original/copy hashes
and model state, and confirm SDK Offline cleanup. The final lease is free with
zero inhibit mask and no TCP clients. Packaged/served assets and app version
match source; FactoryTalk Linx and the SDK service remained running.

Windows appliance subprocesses use `tools.vmware_appliance.background_options()`
to request `CREATE_NO_WINDOW`; apply the same policy to private SSH validation
scripts. Preserve stdout/stderr and exit-status checks. Launcher regressions
cover the persistent tunnel's process options, diagnostics on failure and an
actual Windows child process with no console. That OS-specific check is skipped
on Linux.

`ethernet_counters.py` reads bounded `e1000e` tables on demand and caches them for
one second. Its API distinguishes observed values from unimplemented wire-zero
fields. Counter reads and API snapshots share an immutable sample; invalid or
failed refreshes remove expired availability. See the
[counter model and limitations](ethernet-counters.md) before extending driver
mappings or interpreting a zero as a measurement.

`aoi_catalog.py` inspects original complete source before permitting an empty
UDI Definition (`0x338`) list. `alarm_catalog.py` applies the same conservative
alarm-absence check to instruction and tag-alarm catalogs; `io_map.py` admits
an empty module list only without external I/O configuration. Keep these source
checks independent of runtime type filtering. Their native read-policy entries
authorize discovery only. See [native inventory discovery](native-inventory.md)
for schemas, source boundaries and deployed validation.

`data_log_catalog.py` checks both `Trends` and the native v35 `DataLogs` section.
`native_rejections.py` collects only structural IDs for pre-dispatch failures,
separately from ordinary CIP errors. Native Timeline UID acknowledgements retain
every source header field and never initialize or replace UIDs. See
[native session policy](native-session-policy.md) before extending these paths.

Nested I/O Connection paths retain a separate `io_map_instance` in the live
parser, attribute-gap summaries and native rejection summaries. Keep that scope
when dispatching or diagnosing the child; do not flatten it into a global class.
Only a source-checked class-revision read is supported. See
[I/O Connection discovery](io-connection-discovery.md) for the namespace and limits.

`programming_lease.py` keeps one native context's coordination ownership under
the endpoint lock. Close, invalidation, reload and stop paths clear ownership;
expiry is also checked before state inspection or another acquisition. The
`controller_instance` path field is distinct from Program and I/O Map parents.
The lease does not authorize a project write. See
[programming coordination](programming-coordination.md) before extending
download preparation or transfer dispatch.

The owning lease's `run_inhibit` mask overlays Controller attribute `7`; it is
separate from immutable source configuration. `Application.command('step')`
checks it before applying device inputs or advancing logic. Keep cleanup paths
and source-generation checks shared with lease ownership. See
[Run Mode Inhibit](run-mode-inhibit.md) for the signed setter contract and the
scan/input-queue guards. The same lease owns `.64` preparation, which overlays
Controller attribute `26`. Begin requires the inhibit; end clears preparation
without clearing the inhibit. Attribute `9` acknowledgements require the owner
to be prepared and retain a source-established disabled redundancy setting.
Keep this coordination state independent of immutable configuration and future
transfer staging. See [download preparation](programming-preparation.md) for
the current library Create boundary and lifecycle tests.

Version `.65` puts only bounded library descriptors in `library_staging.py`.
The owning lease clears them on preparation exit, inhibit clearing and all lease
cleanup paths. Keep these descriptors independent of the loaded project and
filesystem. `signed_messages.TransferEnvelope` covers only the observed
`0x39` format/control; unsupported controls fail before dispatch. Its live policy
requires an already bound context and preserves library-data write denials.
See [library staging](library-staging.md) for limits, vectors and native evidence.

`metadata_staging.py` keeps bounded definition names alongside the library stage.
Both share lease cleanup and source checks. Active catalog reads remain separate;
staging never changes the loaded project or accepts proposed property values.
Class `0x349` uses UDINT IDs/replies, independently of library UINT instances.
See [metadata staging](metadata-staging.md) before extending value transfer.

Version `.67` extends `metadata_staging.py` with exact bulk/single value framing
and atomic, bounded proposals for staged definition objects only. Keep active
catalogs, source metadata and tag memory independent of these proposals. The
probe's `validate_staging` checks both empty counts and scoped authority before
admission and cleanup. See [staged values](metadata-values.md) for supported types,
selectors, resource limits and native validation.

## Device I/O

`device_io.py` holds immutable scalar snapshots and a bounded input queue.
Application mutation paths capture committed state; consumer JSON encoding and
HTTP/MQTT I/O run outside `app.lock`. Input transactions are drained before each
scan, with root-value rollback if a batch fails. `device_http.py` exposes scoped
tokens and cached/queued routes. The optional `tools/mqtt_bridge.py` runs in its
own process with bounded outgoing/incoming queues. See [Device I/O](device-io.md)
for the wire schema, sampling limits and optional real-broker validation.

## ACD symbol identity

`data_table.py` encodes the supported read-only Data Table fields. The router
builds scoped catalogs through existing symbol type/access checks, excluding
aliases from storage instances. IDs reuse the model's Symbol IDs and never
stand in for physical addresses. See [Data Table scope and limits](connectivity.md#data-table-catalog).

Its bounded scalar address space has separate model descriptor/value regions.
Value reads use current committed memory under the application lock; they never
read host or controller memory. Only ordinary nonconstant scalar atoms receive
these allocations. A zero-selector `0x4F` request must read the complete scalar
within the negotiated reply budget. Keep all other tag kinds and selectors
unavailable until their layouts and transfer semantics are implemented.

`native_symbols.py` reads the optional `TagInfo.XML` schema 1.0 stream using the
bounded container reader shared with `native_project.py`. It accepts root
controller Symbol paths and Program/Symbol paths, with separate IDs per scope.
Compressed members are limited to 4 MB and expanded XML to 16 MB; DTDs, entities,
duplicate names/IDs and conflicting program mappings are rejected. It never
extracts archive paths or imports native binaries.

The importer hashes the original ACD and binds each manifest to the converted
L5X hash. Server validation precedes project replacement. Instance reads and
enumeration use those IDs when present, with no generated fallback for missing
entries. Plain L5X fixtures retain their model-generated catalogs. Native type
handles/layouts and compiled memory addresses are separate from this logical
mapping; preserving IDs does not prove the SDK's online address cache is valid.

## Offline CIP capture inspection

The optional capture inspector reads completed PCAP/PCAPNG files through a
separately installed [Wireshark TShark](https://www.wireshark.org/docs/man-pages/tshark.html).
It uses offline decoding with name resolution disabled. Wireshark remains a
development tool; the application runtime has no new dependency.

From the repository root:

```powershell
py -3.13 -X utf8 source/tools/inspect_cip_capture.py --capture .local/reference.pcapng --out .local/reference-report.json
```

Use `--tshark` to select its executable when it is unavailable on `PATH` or in
the usual Windows installation directory. Keep captures and reports under
ignored `.local/` storage. Capture-file extensions are also ignored repository-wide.

The report includes numeric object paths, service codes, response statuses,
byte counts, hashes and frame references. By default it omits addresses, symbol
names and message bytes. `--include-payloads` adds full CIP bytes to the private
report when investigating an unknown service.

Pairing requires an explicit TShark response-to frame reference, the same TCP
stream and matching request/response service codes. Missing or conflicting
evidence stays unpaired. Only one outer CIP message per frame is analyzed;
multiple PDUs and unsupported paths are listed as skipped. Report format 2 also
decodes one observed Message Router `0x36` or `0x37` layer, exposing the counter
and embedded service/path/status fields. Successfully paired wrapper replies
must echo that counter and match the embedded reply service. Malformed or unknown
envelopes retain the outer evidence and an explicit structural error. Symbol
names and bytes remain omitted by default, including inside decoded envelopes.

Report format 3 also decodes observed `0x38` batch offset tables and correlates
ordered child replies, including outer `0x1E` and embedded errors. Batches are
limited to 256 children and 65,519 total message bytes. Their child descriptions
use `children` and `child_count`; single-message envelopes retain `inner`.
Nested wrappers are not decoded recursively. Malformed batches keep their outer
evidence without exposing partially decoded children. Default privacy settings
apply to every child.

Every decoded envelope says **integrity: NOT VERIFIED**. The capture inspector
does not accept session keys or verify MACs. The separate pure Python codec in
`source/logixlab/signed_messages.py` provides `verify_request(raw, key,
expected_sequence=...)` for local known-key tests. It checks HMAC-SHA1 over the
complete CIP request before the final MAC, with an exact expected counter.
Callers own session state and replay tracking; the codec retains neither.
Version `.22` adds `verify_response(raw, key, request=...)` and
`encode_response(request, inner, key)`. They correlate the embedded service and
echoed counter, preserve embedded CIP errors and check or produce the MAC over
the complete reply before its final 20 bytes. These functions never dispatch an
operation. Native positive/negative denial tests establish request/reply MAC
compatibility for both `0x36` and `0x37`; registration and confirmation semantics
remain separate work. Version `.24` supports structural
batch parsing through `parse_request` and `parse_response`, returning a
`BatchEnvelope`. Version `.30` adds batch MAC verification and
`encode_batch_response`, using the complete message and one counter per batch.
The optional native read-only mode dispatches single and batch reads without
claiming confirmation-proof verification or peer authentication. See the
[observed envelope layout](connectivity.md#offline-signed-envelope-codec).

Embedded services inside other routed requests or Multiple Service Packets
require separate inspection. The tool does not infer embedded vendor-service
meanings or successful Studio Go Online, and it never executes decoded requests.

Version `.112` replaces expanded TShark JSON with compact fields containing
frame number, TCP stream, response-to references and raw outer CIP bytes.
This permits larger upload recordings without duplicating every dissected byte.
All input frames are counted, including frames without CIP; `limits` reports
`input_frames_read` and `packet_bound_reached`. Reaching the bound means analysis
may have stopped before the end. Multiple PDUs or response references remain
ambiguous; the reader never selects one arbitrarily.

Paired Time Sync class `0x43`, instance `1`, Get Attribute List replies also
include `time_sync_attribute_list`, both for plain requests and inside one
observed signed layer. The decoder preserves order, duplicates, individual
errors and exact field boundaries. Status `0x06` contains a strict requested
prefix and reports `remaining_attributes`; status `0x0A` contains the complete
list with individual errors. It does not merge separate requests into a clock
snapshot. Default rows contain only attribute ID, status, byte count and value
hash. `--include-payloads` also includes field bytes.

The bounded layouts cover the requested attributes `1` through `28` and `102`
through `105`: scalar widths, counted port arrays, descriptions and vendor
structures. The plain installed v35 Time Synchronize definitions establish
their fields. A successful reference upload additionally establishes the partial
reply boundary and the compact vendor port-address encoding: attribute `104`
transmits its counted address bytes, while the port records in attributes `25`
and `26` reserve 16 bytes per address. Successful unknown fields, oversized
counts, truncated values, mismatched order and trailing data retain an explicit
structural error; their remaining boundaries are never guessed. This analysis
does not interpret identities, offsets, delays or clock discipline, or supply
those values to the runtime.

Analysis is bounded to 64 MiB input, 250,000 input frames, 128 MiB compact
TShark output, 1 MiB per output line and 60 seconds of TShark execution.
Capture completeness is reported as unassessed. The input hash
must remain unchanged during analysis; copying a finished capture avoids races
with a live capture writer. Validation includes synthetic request/reply,
malformed-header, ambiguous-pairing and privacy checks. Reference PLC projects,
captures and native connection receipts remain local.

The `.112` reader processed a completed 107,064-frame reference recording,
paired all 35,400 observed CIP exchanges and decoded the two Time Sync lists
without skipped CIP frames or reaching the packet bound. Separate disposable
SDK upload trials substituted Time Sync revision 5, then Time Sync revision 5
and Controller revision 15 together. Both still failed Controller collection,
with native Offline, endpoint cleanup and source/model preservation confirmed
and no reported fatal SDK fault. The runtime retains its implementation
revisions; the experiments neither establish a failure cause nor complete upload.
The rebuilt `.112` runtime separately passes a 78-request native SDK connection
and Go Offline check, with source/model preservation and endpoint cleanup.
All 62 affected capture and signed-envelope tests pass; the full suite was not
run for this diagnostic iteration.

## Optional protocol probes

Version `.115` also frames [Controller collection attribute lists](native-transfer-diagnostics.md#collection-attribute-lists)
for Extended Device, TCP/IP Interface, Ethernet Link and PLC message mapping.
Default capture reports retain only field IDs, statuses, lengths and hashes.
Explicit raw-field output follows the existing `--include-payloads` option.
Unsupported successful fields retain structural errors instead of guessed
offsets. The shared decoder also enriches native transfer checkpoint reports.

The probes use the optional `pycomm3` client. Version 1.2.16 is used by the
existing acceptance scripts; it is not an application dependency.

```powershell
py -3.13 -m pip install pycomm3==1.2.16
New-Item -ItemType Directory -Force .local/checks
Set-Location source
py -3.13 -X utf8 tests/interop_pycomm3.py --out ../.local/checks/atomic.json
py -3.13 -X utf8 tests/interop_logix_identity.py --out ../.local/checks/identity.json
py -3.13 -X utf8 tests/interop_atomic_transfers.py --out ../.local/checks/transfers.json
py -3.13 -X utf8 tests/interop_structure_reads.py --out ../.local/checks/structures.json
py -3.13 -X utf8 tests/interop_structure_writes.py --out ../.local/checks/structure-writes.json
py -3.13 -X utf8 tests/interop_user_strings.py --out ../.local/checks/user-strings.json
py -3.13 -X utf8 tests/interop_numeric_layouts.py --out ../.local/checks/layouts.json
py -3.13 -X utf8 tests/interop_catalog_revision.py --out ../.local/checks/catalog.json
py -3.13 -X utf8 tests/interop_packed_bits.py --out ../.local/checks/flags.json
py -3.13 -X utf8 tests/interop_device_locator.py --out ../.local/checks/locator.json
```

By default the scripts create isolated loopback targets. The transfer probe
builds an atomic tag-cache adapter from supported wire attributes; this is
distinct from native firmware-address tag upload. It exercises automatic array
fragmentation and generic CIP mask writes. The installed client's malformed
single-scalar and high-level mask request paths are rejected by the endpoint;
the acceptance script uses valid client paths and records that distinction.

Automatic-port targets (`port=0`) choose a shared TCP/UDP port with up to eight
bind attempts. A failed attempt releases its sockets before selecting another
port. Explicit ports are used exactly as requested; an unavailable port returns
an error rather than moving the listener.

The structure probe creates an isolated read-only Structure Lab endpoint. It
uses the installed client's template parser to discover nested UDTs, decode
records and arrays, fragment reads over a 256-byte Class 3 connection, and observe
a modeled scan. It does not exercise native firmware-address tag upload.

The structure-write probe also creates an isolated loopback target. It transfers
a 1,072-byte nested-record array with automatic fragmentation, writes small
records through Multi Service, checks wrong-handle and read-only rejection,
observes a scan consuming a written field, and restores the input records.
It uses the same documented-attribute catalog adapter. The installed pycomm3
1.2.16 single-write builder duplicates payload bytes for small writes; the probe
uses its valid Multi Service path rather than relaxing endpoint length checks.

The user-string probe imports a generated public LEN/DATA fixture into an
isolated loopback target. It uses the independent client's template parser and
string codec for scalar, array and nested reads, automatic fragmented array
reads/writes on a 24-byte connection, and rejection of a read-only tag write.
The behavioral tests also cover individual member restrictions, unknown backing
bytes, split atoms, padding and rollback. Built-in STRING transfers remain
unsupported.

The numeric-layout probe verifies all nine supported numeric widths, nested
alignment, exact 64-bit values, and fragmented read/write roundtrips of eight
64-byte records. It also checks direct atomic-array access inside record arrays,
nonzero reserved-padding rejection and scan
propagation, then restores its input records. The model's zero-padding contract
and remaining layout restrictions are documented under
[structured transfers](connectivity.md#structured-transfers).

The catalog-revision probe checks controller class revision/inventory and
comparison attributes, plus File Manager revision and zero storage count using
the client's UINT/UDINT decoders. It then reconnects after
isolated source imports. It verifies
that runtime edits preserve tokens, an added tag shifts symbol instances, and
a changed nested UDT changes the record layout from 64 to 72 bytes. It refreshes
the catalog and reads the new member and record array. Fixtures in the repository
remain unchanged; generated project copies and receipts stay local.

Live write probes require an explicit `--write`, a loopback target and endpoint
writes enabled. The transfer probe expects Network Lab and restores changed
inputs. Do not point test clients at production controllers.

The packed-bit probe uses the client's template parser and structure codec to
read and write Flag Lab's 336-byte record array over a 256-byte connection. It
checks multiple hosts, sparse bit numbers, nested arrays, direct atomic flag
writes, rejection of unused host bits, read-only access and modeled scan
propagation, then restores its input records. Like the other structure probes,
it uses the documented-attribute catalog adapter; native tag upload and Studio
Go Online remain separate work.

The device-locator probe uses an independent Class 3 client against a temporary
read-only endpoint. It checks start, replacement and stop requests, invalid
durations and lengths, and preservation of application memory. It does not
operate the FactoryTalk Linx interface. Browser checks should also cover the
global banner, tab changes, cancellation, expiry and page reload during an
active request.

The network-object probe checks Port Object class/instance data and actual local
TCP/IP configuration through an independent Class 3 client. Node addresses are
compared with that client's own EPATH encoder. MAC reads match the selected
interface or return an explicit unavailable status on loopback. It rejects unknown
ports, unknown attributes and configuration writes while preserving modeled
memory:

```powershell
py -3.13 -X utf8 tests/interop_network_objects.py --out ../.local/network-objects.json
```

The optional Linux broadcast probe creates a temporary read-only endpoint on an
explicitly selected local Ethernet IP and an automatic port. It sends discovery
datagrams through that interface to the PLC IP, subnet broadcast and limited
broadcast. It checks reply sources, equivalent payloads, ignored malformed
requests and preserved application memory. Run it inside the host-only backend,
using its actual address in place of the documentation address below:

```sh
python3 -X utf8 tests/interop_broadcast_discovery.py --bind-address 192.0.2.128 --out ../.local/broadcast-discovery.json
```

It does not test the Linx UI's range-browse behavior or Studio Go Online.

See the [community assessment](community-projects.md#reusable-conversion-comparison)
for the separate read-only comparison tool used to evaluate converter output.

## Optional ACD conversion

Configure `l5xgit` through **Import settings**, the `LOGIXLAB_CONVERTER` environment
variable, or `PATH`. Saved Import settings take precedence over automatic
environment/PATH discovery. No checkout-specific converter path is built in.

ACD conversion requires separately installed native tooling and compatible
Studio 5000/SDK availability. Conversion operates on a private copy and records
source/export hashes in the private import directory.

Optional `native_*_scenario.py` scripts accept explicit inputs and output paths.
For example, from `source/`:

```powershell
py -3.13 -X utf8 tests/native_import_scenario.py --acd ../.local/projects/ConveyorDemo.ACD --work-dir ../.local/native-import
```

The input must be the native ACD counterpart of the public Conveyor Demo L5X.
Native import acceptance does not establish native instruction execution parity.
See [connectivity documentation](connectivity.md) for the separate SDK connection
diagnostic.

## Executable build

Before a new app revision, stamp one release version in the source directory:

```powershell
Push-Location source
py -3.13 -m logixlab.versioning --stamp
Pop-Location
```

Versions use `YY.MMDD.HHmmss` in the release workstation's local time. Commit the
stamped `source/logixlab/__init__.py` and use that same version when building the
executable and preparing the appliance. Builds and application startup preserve
the stamp so all delivery targets agree. The initial browser title, page header,
tray tooltip/menu and Windows executable display it. Windows numeric version
fields split the time into `YY, MMDD, HHmm, ss` to fit their 16-bit limits; string
properties retain the full `YY.MMDD.HHmmss` value.

```powershell
py -3.13 -m pip install pyinstaller
powershell -NoProfile -File source/build.ps1
```

Run the command from the repository root. The output is `dist/LogixLab.exe`, and
`START.cmd` launches it. Only the public L5X demos are bundled. Native SDK build
folders, generated ACDs, local receipts and private inputs stay out of source
control.

Source checks and packaged-executable checks are different validation steps.
Record which runtime was actually exercised when reporting a result.
