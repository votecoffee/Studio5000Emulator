from __future__ import annotations

import argparse
import base64
import copy
import json
import os
import secrets
import sys
import threading
import time
import uuid
import webbrowser
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .importers import convert_acd, default_converter
from .runtime_json import json_values
from .native_project import NativeProjectIdentity
from .native_symbols import NativeSymbols
from .native_types import NativeTypes
from .native_templates import NativeTemplates
from .native_tasks import NativeTasks
from .native_routines import NativeRoutines
from .native_aois import NativeAOIs
from .native_aoi_routines import NativeAOIRoutines
from .native_auxiliary_symbols import NativeAuxiliarySymbols
from .reference_symbols import ReferenceSymbols,RoutineReferenceSymbols
from .native_tables import NativeTables
from .native_diagnostics import NativeDiagnostics
from .native_diagnostic_profiles import NativeDiagnosticProfiles
from .native_diagnostic_objects import NativeDiagnosticObjects
from .native_security_bindings import NativeSecurityBindings
from .native_metadata_definitions import NativeMetadataDefinitions
from .native_metadata_values import NativeMetadataValues
from .device_io import DeviceIO
from .wall_clock import CoordinatedClock
from . import comparisons, gsv_configuration, string_operations, time_values
from .model import ModelError, Project, Branch
from .runtime import Engine
from . import __version__

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
SAMPLES = ('ConveyorDemo', 'LanguageLab', 'ParallelSFCLab', 'SFCJoinChoiceLab', 'NestedSFCLab', 'SFCChainedGroupsLab', 'SFCPriorityLab', 'SFCLaneChoiceLab', 'SFCStoredActionLab', 'SFCPulseActionLab', 'SFCTimedActionLab', 'SFCComputedPresetLab', 'SFCCallLab', 'SFCParameterLab', 'SFCTransitionCallLab', 'SFCPauseLab', 'SFCResetLab', 'SFCLastScanLab', 'SFCAutomaticResetLab', 'SFCActionInstructionsLab', 'SFCMixedPostscanLab', 'SFCAOIPostscanLab', 'SFCNestedResetLab', 'SFCUntilFalseLab', 'SFCStepAlarmLab', 'SFCParallelStopsLab', 'SFCNestedStopsLab', 'SFCStoredTimedLab', 'FBDMultiSheetLab', 'FBDFeedbackLab', 'FBDCallLab', 'FBDWiredCallLab', 'FBDAOILab', 'FBDFunctionLab', 'FBDLogicFunctionLab', 'FBDAdvancedFunctionLab', 'DataLab', 'AOILab', 'AOIConstantsLab', 'CallLab', 'TextLab', 'NetworkLab', 'StructureLab', 'LayoutLab', 'FlagLab', 'IntegerLab', 'TaskLab', 'BitLab', 'StringLab', 'ControlLab', 'SequenceLab', 'ConversionLab', 'MathLab', 'StatsLab', 'SystemLab', 'ModuleStatusLab', 'MessageLab', 'EventLab', 'RecordLab', 'TimerLab', 'CounterLab', 'PulseLab', 'ScaleLab', 'SignalLab', 'RateLab', 'SCurveLab', 'LoopLab', 'MovingLab', 'CaptureLab', 'FilterLab', 'HighPassLab', 'NotchLab', 'LeadLagLab', 'TimedLeadLagLab', 'DigitalLab', 'AccumulatorLab', 'TotalizerLab', 'DiscreteDeviceLab', 'ThreeStateDeviceLab', 'PulseMultiplierLab', 'ProcessLab', 'CurveDelayLab', 'RegulatorLab', 'SecondOrderControllerLab', 'SplitRangeLab', 'PositionProportionalLab', 'RampSoakLab', 'ProcessAlarmLab', 'EnhancedPIDLab', 'InternalModelControlLab', 'CoordinatedControlLab', 'MultivariableControlLab', 'CopyLab', 'SelectorLab', 'FBDSignalLab', 'FBDStateLab', 'FBDLogicLab', 'FBDTrendLab', 'FBDTotalLab', 'FBDProcessLab', 'FBDMathLab', 'FBDCompareLab','FBDBitwiseLab','FBDAdvancedMathLab','FBDConversionLab','TargetMoveLab','WideExpressionLab','QueueReferenceLab','AOIQueueLab','AOIFileLab','PIDLab','AlarmLab','TagAlarmLab','AOIAlarmLab','AOIPIDLab','AOISequencerLab','AOIStatsLab','AOISortLab','AOIBitLab')


def serialize_nodes(nodes):
    rows = []
    for node in nodes:
        if isinstance(node, Branch):
            rows.append({"branch": [serialize_nodes(path) for path in node.paths]})
            continue
        row = {"name": node.name, "args": node.args}
        if node.source_args is not None:
            row["source_args"] = node.source_args
        literals = {}
        for ref in node.args:
            if '#' in ref and len(ref) <= 512:
                value = time_values.display_literal(ref)
                if value is not None:
                    dtype, ticks = value
                    literals[ref] = {"type": dtype + " literal", "value": str(ticks)}
        if node.name == 'MOV' or node.name in comparisons.RELATIONS:
            refs = node.args[:1] if node.name == 'MOV' else node.args
            for ref in refs:
                if len(ref) > 512 or not ref.startswith("'"):
                    continue
                try:
                    value = string_operations.string_literal(ref)
                except ModelError:
                    continue
                literals[ref] = {'type': 'String literal', 'value': value}
        if literals:
            row["literal_values"] = literals
        rows.append(row)
    return rows


class Application:
    def __init__(self, data_dir=None):
        self.data_dir = Path(data_dir or Path(os.environ.get("LOCALAPPDATA", str(Path.cwd()))) / "LogixLab")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.converter = default_converter()
        settings = self.data_dir / 'settings.json'
        if settings.is_file():
            try: self.converter = str(json.loads(settings.read_text(encoding='utf-8'))['converter'])
            except (ValueError, KeyError, OSError): pass
        self.engine = None
        self.provenance = {}
        self.native_project_identity = None
        self.native_symbols = None
        self.native_types = None
        self.native_templates = None
        self.native_tasks = None
        self.native_routines = None
        self.native_aois = None
        self.native_aoi_routines = None
        self.native_auxiliary_symbols = None
        self.native_reference_symbols = None
        self.native_routine_reference_symbols = None
        self.native_tables = None
        self.native_diagnostics = None
        self.native_diagnostic_profiles = None
        self.native_diagnostic_objects = None
        self.native_security_bindings = None
        self.native_metadata_definitions = None
        self.native_metadata_values = None
        self.lock = threading.RLock()
        self.busy = False
        self.generation = 0
        self.endpoint = None
        self.connectivity_lock = threading.RLock()
        self.desktop = {'tray_available': False, 'tray_error': None}
        self.instance_id = uuid.uuid4().hex
        self.coordinated_clock = CoordinatedClock.start()
        self.device_io = DeviceIO(self.instance_id)
        self._io_dirty = False
        self.execution_environment = os.environ.get('LOGIXLAB_ENVIRONMENT', 'desktop')
        self.running = False
        self.allow_routine_edits = False
        self.allow_native_tag_writes = False
        self.scan_interval_ms = 10
        self._scan_condition = threading.Condition(self.lock)
        self._scan_thread = None
        self._closed = False
        self._scan_epoch = 0

    def scan_inhibited(self):
        # Caller owns app.lock; protocol dispatch uses this same lock order.
        if self.endpoint and self.endpoint.native_read_only:
            with self.endpoint.lock:
                return self.endpoint.programming_lease.scan_inhibited(self.generation,self.engine.project.sha256)
        return False

    def install_native_download(self,candidate,installed,expected_engine,lease):
        """Publish one prepared source-equivalent model; caller owns app.lock."""
        if (self.engine is not expected_engine or self.busy or self.running
                or self.controller_state()['mode']!='Program' or not lease.prepared
                or lease.download_namespace is not installed.namespace or lease.download_committed
                or candidate.project is not expected_engine.project or candidate.installed_download is not installed
                or candidate.blockers or candidate.fault or candidate.scan_count or candidate.prescan_count
                or candidate.memory.values!=candidate.project.initial):
            raise ModelError('Native download installation candidate changed')
        installed.check(self.native_project_identity,candidate.project)
        interval=self.default_scan_interval()
        # Native contexts keep their generation to finish the same programming
        # session. Cancel queued external writes and rotate their token at the
        # installation boundary, even though the source tag schema is unchanged.
        self.device_io.bind(self.generation)
        installed.namespace.initial_values=installed.values
        self.engine=candidate;self._io_dirty=True;self._scan_epoch+=1
        self.scan_interval_ms=interval
        lease.download_committed=True

    def controller_state(self):
        mode = self.engine.controller_mode(running=self.running) if self.engine else 'Program'
        module_fault = gsv_configuration.module_major_fault_state(self.engine) if self.engine else None
        cleared_fault = copy.deepcopy(self.engine.last_cleared_module_fault) if self.engine else None
        return {'mode':mode, 'module_major_fault':module_fault, 'last_cleared_module_fault':cleared_fault,
                'last_cleared_program_fault':copy.deepcopy(self.engine.last_cleared_program_fault) if self.engine else None,
                'running':self.running, 'keyswitch':'Remote', 'scan_interval_ms':self.scan_interval_ms,
                'prescan_count':self.engine.prescan_count if self.engine else 0,
                'first_scan_pending':self.engine.first_scan_pending if self.engine else False}

    def default_scan_interval(self):
        return self.engine.fixed_scan_interval() or 10

    def set_controller_mode(self, mode, dt=None, *, remote_request=False):
        # Shared by HTTP controls and verified native requests. Caller owns app.lock.
        if mode not in ('Run','Program'):raise ModelError('Supported controller modes are Run and Program')
        if mode == 'Program':
            changed=self.running
            if self.running:self._scan_epoch+=1
            self.running = False
            if changed and remote_request:self.engine.change_detection.record('remote_mode')
            self._scan_condition.notify_all()
            return
        if self._closed:raise ModelError('Application is shutting down')
        if self.busy or self.engine is None:raise ModelError('Load a project before running')
        if self.engine.fault:
            if self.engine.module_major_fault:
                raise ModelError('Clear the I/O major fault or reset the project before running')
            raise ModelError('Reset the faulted project before running')
        if self.scan_inhibited():raise ModelError('Native programming preparation inhibits scans')
        interval = self.scan_interval_ms if dt is None else dt
        if type(interval) is not int:raise ModelError('Scan interval must be an integer in milliseconds')
        self.engine.validate_interval(interval)
        if self.running and interval == self.scan_interval_ms:return
        changed=not self.running
        if changed:
            if not self.engine.blockers and gsv_configuration.fault_on_run_entry(self.engine):
                self._io_dirty = True
                self.publish_device_io()
                if self.engine.module_major_fault:
                    raise ModelError(self.engine.fault)
            self.engine.enter_run()
            self._io_dirty=True
        self.scan_interval_ms = interval
        self.running = True
        self._scan_epoch+=1
        if self._scan_thread is None:
            self._scan_thread = threading.Thread(target=self._scan_loop,name='LogixLab scans',daemon=True)
            self._scan_thread.start()
        if changed and remote_request:self.engine.change_detection.record('remote_mode')
        self._scan_condition.notify_all()

    def _scan_loop(self):
        with self._scan_condition:
            while not self._closed:
                if not self.running:
                    self._scan_condition.wait()
                    continue
                # Wait releases app.lock. No catch-up burst after a slow scan or import.
                deadline = time.monotonic()+self.scan_interval_ms/1000
                epoch=self._scan_epoch
                while self.running and not self._closed and epoch==self._scan_epoch:
                    remaining = deadline-time.monotonic()
                    if remaining <= 0:break
                    self._scan_condition.wait(remaining)
                if not self.running or self._closed or epoch!=self._scan_epoch:continue
                if self.busy or self.scan_inhibited():
                    self.set_controller_mode('Program')
                    continue
                try:
                    self.device_io.apply(self)
                    self._io_dirty = True
                    self.engine.step(self.scan_interval_ms,running=self.running)
                    self.scan_interval_ms = self.engine.fixed_scan_interval() or self.scan_interval_ms
                    if self.device_io.sample_due():self.publish_device_io()
                except Exception as error:
                    if not self.engine.fault:self.engine.fault = str(error) or type(error).__name__
                    self.set_controller_mode('Program')
                    self.publish_device_io()

    def stop_connectivity(self):
        with self.connectivity_lock:
            if self.endpoint and self.endpoint.enabled:self.endpoint.stop()

    def _network_binding(self):
        endpoint = self.endpoint
        return endpoint.scan_network_binding() if endpoint is not None and endpoint.enabled else None

    def connectivity(self,trace=False):
        return self.endpoint.state(trace) if self.endpoint else {'enabled':False,'address':'127.0.0.1:44818','bind_address':'127.0.0.1',
            'native_reference_symbols':None,'native_routine_reference_symbols':None,'native_diagnostics':None,'native_diagnostic_profiles':None,'native_diagnostic_objects':None,'native_security_bindings':None,'routine_state':None,
            'allow_writes':False,'profile':'research','catalog_revision':None,'file_manager':None,
            'controller_configuration':None,'controller_change_detection':None,'task_configuration':None,'task_timing':None,'native_tasks':None,'native_routines':None,'native_aois':None,'native_aoi_routines':None,'native_auxiliary_symbols':None,'native_tables':None,'executable_configuration':None,'runtime_references':None,'device_metadata':None,'metadata_definition':None,'data_table':None,'pccc_mapping':None,'time_sync':None,'program_forces':None,'io_map':None,'ethernet_counters':None,'aoi_catalog':None,'data_log_catalog':None,
            'native_session':{'enabled':False},'native_correlation':None,
            'metadata_values':None,
            'locator':{'active':False,'remaining_ms':0,'elapsed_ms':0,'request_id':None},
            'counts':{},'unsupported':[],'attribute_gaps':[],'native_rejections':[],'trace_events':0,'studio_go_online':'NOT IMPLEMENTED OR VERIFIED'}

    def close(self):
        with self.lock:
            self.set_controller_mode('Program')
            self._closed = True
            self._scan_condition.notify_all()
        if self._scan_thread and self._scan_thread is not threading.current_thread():self._scan_thread.join(timeout=5)
        self.stop_connectivity()

    def state(self):
        from .routine_edits import description as routine_edit_description
        metadata = {'app_version': __version__, 'desktop': dict(self.desktop),
                    'wall_clock':self.coordinated_clock.utc_description(),
                    'routine_edits':routine_edit_description(self),
                    'native_tag_writes':{'enabled':self.allow_native_tag_writes,'scope':'installed_scalar_program_mode'},
                    'instance_id': self.instance_id, 'project_generation': self.generation, 'execution_environment': self.execution_environment,
                    'device_io':self.device_io.description(), 'controller':self.controller_state()}
        if self.engine is None: return {**metadata, "loaded": False, "converter": self.converter,'connectivity':self.connectivity()}
        e = self.engine
        tags = e.memory.leaves()
        self.publish_device_io(tags)
        metadata['device_io'] = self.device_io.description()
        return {**metadata, "loaded": True, "name": e.project.name, "version": e.project.version,
                "source_sha256": e.project.sha256,
                "processor": e.project.processor, "scan": e.scan_count, "ms": e.time_ms,
                "mode": e.mode, "selected": e.selected, "blockers": e.blockers,
                'sfc_forces': {'installed': sum(map(len, e.sequential_charts.forces.values())),
                               'available': any(e.sequential_charts.force_targets.values()),
                               'enabled': e.sequential_charts.forces_enabled},
                "module_simulation": gsv_configuration.simulated_module_connections(e),
                'entry_routines':e.entries,
                "fault": e.fault, "tags": tags, "trace": e.trace,'connectivity':self.connectivity(),
                'tag_based_alarms':e.tag_alarms.state(),
                'tag_alarm_history':list(reversed(e.tag_alarms.history)),
                'immediate_outputs':list(e.immediate_outputs.values()),
                'task_outputs':list(e.task_outputs.values()),
                "changes": time_values.display_changes(e.changes, tags), "provenance": self.provenance,
                "tasks": e.project.tasks, "task_schedule":e.scheduler_description(), "converter": self.converter,
                'aoi_definitions':{name:{'name':aoi.name,'description':aoi.description,
                    'parameters':[{'name':p.get('Name',''),'type':p.get('DataType',''),
                        'usage':p.get('Usage',''),'dimensions':p.get('Dimensions',''),
                        'required':p.get('Required','false').lower()=='true',
                        'visible':p.get('Visible','false').lower()=='true',
                        'description':p.findtext('Description','')} for p in aoi.parameters]}
                    for name,aoi in e.project.aois.items()},
                'aoi_instances':e.addons.instances,
                'aoi_bindings':{address:{name:target[0] for name,target in e.memory.frames.get(instance.get('scope',''),{}).items()
                                        if isinstance(target,tuple) and len(target)==2 and isinstance(target[0],str) and target[1]==''}
                                for address,instance in e.addons.instances.items()},
                "routines": [{"key": r.key, "kind": r.kind, "problems": r.problems,
                              "active": r.key.lower() in e.active or r.program[4:] in e.addons.active,
                              'harness':(not r.program.startswith('AOI:') and r.key.lower() not in e.project.fault_handler_routines
                                         and r.key.lower() != e.project.program_fault_routines.get(r.program)),
                              'lines':r.lines,'diagram':r.diagram,
                              **({'sfc_active': e.sequential_charts.active(r),
                                  'sfc_paused': e.sequential_charts.is_paused(r),
                                  'sfc_held_steps': e.sequential_charts.held_steps(r),
                                  'sfc_force_options': e.sequential_charts.force_options(r),
                                  'sfc_step_through_targets': e.sequential_charts.step_through_targets(r),
                                  'sfc_step_through_pending': e.sequential_charts.pending_step_through(r),
                                  'sfc_active_steps': e.sequential_charts.active_steps(r)} if r.kind == 'SFC' else {}),
                              "rungs": [{"number": x["number"], "text": x["text"], "comment": x["comment"],
                                         "nodes": serialize_nodes(x["nodes"])} for x in r.rungs]}
                             for r in list(e.project.routines.values())+[r for a in e.project.aois.values() for r in a.routines.values()]]}

    def publish_device_io(self, tags=None):
        # Caller owns app.lock. No socket/JSON work, or consumer callback, here.
        if self.engine is not None and self._io_dirty:
            self.device_io.capture(self.engine,self.generation,tags if tags is not None else self.engine.memory.leaves())
            self._io_dirty = False

    def _require_draft_generation(self, data):
        if (type(data) is not dict or set(data) != {'draft', 'project_generation'}
                or type(data['project_generation']) is not int or data['project_generation'] != self.generation):
            raise ModelError('A draft request requires the current project generation')

    def command(self, action, data):
        if action in ('ladder-draft-open', 'ladder-draft-validate'):
            from . import ladder_drafts

            with self.lock:
                if self.busy: raise ModelError('Import in progress')
                if self.engine is None: raise ModelError('Load a project first')
                self._require_draft_generation(data)
                project, generation = self.engine.project, self.generation
            if action == 'ladder-draft-validate':
                result = ladder_drafts.validate(project, data['draft'])
            else:
                rows = ladder_drafts.reopen(project, data['draft'])
                result = {'rungs': [{**row, 'nodes': serialize_nodes(row['nodes'])} for row in rows]}
            with self.lock:
                if self.busy or self.engine is None or self.engine.project is not project or self.generation != generation:
                    raise ModelError('The loaded project changed during the draft request')
            return result
        if action == 'clock-configure':
            with self.lock:
                if set(data) != {'use_host_utc'} or data.get('use_host_utc') is not True:
                    raise ModelError('Clock configuration supports only use_host_utc=true')
                if self.running or self.busy:
                    raise ModelError('Stop the controller and finish import before resetting its clock')
                self.coordinated_clock.reset_utc()
                return self.state()
        if action.startswith('connectivity-'):
            with self.connectivity_lock:
                if action=='connectivity-stop':
                    self.stop_connectivity()
                    with self.lock:return self.state()
                if action=='connectivity-trace':return self.connectivity(True)
                if action=='connectivity-trace-read':
                    if self.endpoint is None:raise ModelError('Start connectivity before reading a trace cursor')
                    if data.keys()-{'after_event','trace_id','limit'}:raise ModelError('Unknown trace cursor fields')
                    return self.endpoint.trace_page(**data)
                if action=='connectivity-start':
                    from .ethernetip import Endpoint
                    with self.lock:
                        if self.engine is None or self.busy:raise ModelError('Load a project before starting connectivity')
                        if self.endpoint and self.endpoint.enabled:raise ModelError('EtherNet/IP endpoint is already running')
                        endpoint=Endpoint(self,data.get('port',44818),data.get('allow_writes',False),data.get('profile','research'),data.get('bind_address','127.0.0.1'),data.get('native_read_only',False))
                        endpoint.prepare_network_binding()
                        self.endpoint=endpoint.start()
                        return self.state()
                raise ModelError('Unknown connectivity action')
        if action in ("load", "demo"):
            with self.lock:
                if self.busy: raise ModelError("An import is already running")
                self.set_controller_mode('Program')
                self.busy = True
            try:
                if action == "demo":
                    sample=data.get('sample','ConveyorDemo')
                    if sample not in SAMPLES:raise ModelError('Unknown bundled demo')
                    source = BASE / "samples" / (sample+'.L5X')
                    provenance = {"method": "Bundled v35 L5X demo"}
                else:
                    name = Path(data.get("name", "project").replace("\\", "/")).name
                    suffix = Path(name).suffix.lower()
                    if suffix not in (".acd", ".l5x"): raise ModelError("Choose an ACD or L5X file")
                    if suffix == '.acd' and self.execution_environment == 'vmware-host-only':
                        raise ModelError('ACD conversion runs on Windows. Use the Windows VM tray menu Import ACD / L5X, or load a complete L5X export here.')
                    content = base64.b64decode(data["content"], validate=True)
                    if len(content) > 100_000_000: raise ModelError("100 MB upload limit")
                    folder = self.data_dir / "imports" / uuid.uuid4().hex
                    folder.mkdir(parents=True)
                    source = folder / ("source" + suffix)
                    source.write_bytes(content)
                    if suffix == ".acd":
                        converted = folder / "project.L5X"
                        provenance = convert_acd(source, converted, self.converter)
                        source = converted
                    else: provenance = {"method": "Complete L5X upload", "original_filename": name}
                project = Project(source)
                correlation = provenance.get('native_project_identity')
                if action == 'load' and Path(name).suffix.lower() == '.l5x' and 'native_project_identity' in data:
                    correlation = data['native_project_identity']
                native_identity = NativeProjectIdentity.from_manifest(correlation, project.sha256) if correlation is not None else None
                if native_identity: provenance['native_project_identity'] = native_identity.manifest()
                symbol_manifest = provenance.get('native_symbols')
                if action == 'load' and Path(name).suffix.lower() == '.l5x' and 'native_symbols' in data:
                    symbol_manifest = data['native_symbols']
                native_symbols = NativeSymbols.from_manifest(symbol_manifest, project.sha256) if symbol_manifest is not None else None
                if native_symbols:
                    if native_identity and native_symbols.source_acd_sha256 != native_identity.source_acd_sha256:
                        raise ModelError('Native symbol and correlation manifests refer to different ACD files')
                    provenance['native_symbols'] = native_symbols.manifest()
                type_manifest = provenance.get('native_types')
                if action == 'load' and Path(name).suffix.lower() == '.l5x' and 'native_types' in data:
                    type_manifest = data['native_types']
                native_types = NativeTypes.from_manifest(type_manifest, project.sha256) if type_manifest is not None else None
                if native_types:
                    if any(binding and binding.source_acd_sha256 != native_types.source_acd_sha256
                           for binding in (native_identity, native_symbols)):
                        raise ModelError('Native type and project manifests refer to different ACD files')
                    # Keep the full catalog in its own bound object. Polling and
                    # snapshot provenance must not repeat megabytes of members.
                    provenance['native_types'] = native_types.description()
                template_manifest = data.get('native_templates') if action == 'load' and Path(name).suffix.lower() == '.l5x' else None
                native_templates = NativeTemplates.from_manifest(template_manifest, native_types) if template_manifest is not None else None
                if native_templates:
                    native_templates.bind(project, native_types)
                    provenance['native_templates'] = native_templates.description()
                task_manifest = provenance.get('native_tasks')
                if action == 'load' and Path(name).suffix.lower() == '.l5x' and 'native_tasks' in data:
                    task_manifest = data['native_tasks']
                native_tasks = NativeTasks.from_manifest(task_manifest, project.sha256) if task_manifest is not None else None
                if native_tasks:
                    if any(binding and binding.source_acd_sha256 != native_tasks.source_acd_sha256
                           for binding in (native_identity, native_symbols, native_types)):
                        raise ModelError('Native Task and project manifests refer to different ACD files')
                    if (not project.task_configuration.source_complete or
                            set(native_tasks.tasks) != {name.casefold() for name in project.task_configuration.names}):
                        raise ModelError('Native Task identities do not match the complete ordinary Task source')
                    provenance['native_tasks'] = native_tasks.description()
                routine_manifest = provenance.get('native_routines')
                if action == 'load' and Path(name).suffix.lower() == '.l5x' and 'native_routines' in data:
                    routine_manifest = data['native_routines']
                native_routines = NativeRoutines.from_manifest(routine_manifest, project.sha256) if routine_manifest is not None else None
                if native_routines:
                    if any(binding and binding.source_acd_sha256 != native_routines.source_acd_sha256
                           for binding in (native_identity, native_symbols, native_types, native_tasks)):
                        raise ModelError('Native Executable and project manifests refer to different ACD files')
                    configuration = project.executable_configuration
                    expected = {(program.casefold(),name.casefold()) for program in configuration.program_names
                                for name in configuration.routine_names(program,source_sha256=project.sha256)}
                    if (not configuration.source_complete or native_symbols is None
                            or set(native_routines.by_key) != expected
                            or any(native_symbols.programs.get(row.program.casefold()) != row.program_instance
                                   for row in native_routines.rows)):
                        raise ModelError('Native Executable identities do not match the complete ordinary source and Program bindings')
                    provenance['native_routines'] = native_routines.description()
                aoi_manifest=provenance.get('native_aois')
                if action=='load' and Path(name).suffix.lower()=='.l5x' and 'native_aois' in data:
                    aoi_manifest=data['native_aois']
                native_aois=NativeAOIs.from_manifest(aoi_manifest,project.sha256) if aoi_manifest is not None else None
                if native_aois:
                    if any(binding and binding.source_acd_sha256!=native_aois.source_acd_sha256
                           for binding in (native_identity,native_symbols,native_types,native_tasks,native_routines)):
                        raise ModelError('Native AOI and project manifests refer to different ACD files')
                    metadata=project.aoi_catalog.metadata
                    if metadata is None or set(native_aois.definitions)!={row.name.casefold() for row in metadata}:
                        raise ModelError('Native AOI identities do not match the complete AOI source declarations')
                    provenance['native_aois']=native_aois.description()
                aoi_routine_manifest=provenance.get('native_aoi_routines')
                if action=='load' and Path(name).suffix.lower()=='.l5x' and 'native_aoi_routines' in data:
                    aoi_routine_manifest=data['native_aoi_routines']
                native_aoi_routines=NativeAOIRoutines.from_manifest(aoi_routine_manifest,project.sha256) if aoi_routine_manifest is not None else None
                if native_aoi_routines:
                    if native_aois is None or native_aoi_routines.source_acd_sha256!=native_aois.source_acd_sha256:
                        raise ModelError('AOI routine identities require matching AOI parent bindings')
                    expected={(row.name.casefold(),r.name.casefold()) for row in project.aoi_catalog.metadata
                              for r in row.routines or ()}
                    actual={(r.aoi.casefold(),r.name.casefold()) for r in native_aoi_routines.rows}
                    if actual!=expected or any(native_aois.definitions[r.aoi.casefold()][1]!=r.aoi_instance
                                              for r in native_aoi_routines.rows):
                        raise ModelError('AOI routine identities do not match readable source and AOI parents')
                    provenance['native_aoi_routines']=native_aoi_routines.description()
                auxiliary_manifest=provenance.get('native_auxiliary_symbols')
                if action=='load' and Path(name).suffix.lower()=='.l5x' and 'native_auxiliary_symbols' in data:
                    auxiliary_manifest=data['native_auxiliary_symbols']
                native_auxiliary_symbols=NativeAuxiliarySymbols.from_manifest(auxiliary_manifest,project.sha256) if auxiliary_manifest is not None else None
                if native_auxiliary_symbols:
                    native_auxiliary_symbols.require_parents(native_symbols)
                    if any(binding and binding.source_acd_sha256!=native_auxiliary_symbols.source_acd_sha256
                           for binding in (native_identity,native_types,native_tasks,native_routines,native_aois,native_aoi_routines)):
                        raise ModelError('Auxiliary Symbol and project manifests refer to different ACD files')
                    provenance['native_auxiliary_symbols']=native_auxiliary_symbols.description()
                table_manifest=provenance.get('native_tables')
                if action=='load' and Path(name).suffix.lower()=='.l5x' and 'native_tables' in data:
                    table_manifest=data['native_tables']
                native_tables=NativeTables.from_manifest(table_manifest,project.sha256) if table_manifest is not None else None
                if native_tables:
                    native_tables.require_parents(native_symbols)
                    if any(binding and binding.source_acd_sha256!=native_tables.source_acd_sha256
                           for binding in (native_identity,native_symbols,native_types,native_tasks,native_routines,native_aois,native_aoi_routines,native_auxiliary_symbols)):
                        raise ModelError('Data Table and project manifests refer to different ACD files')
                    provenance['native_tables']=native_tables.description()
                diagnostic_manifest=provenance.get('native_diagnostics')
                if action=='load' and Path(name).suffix.lower()=='.l5x' and 'native_diagnostics' in data:
                    diagnostic_manifest=data['native_diagnostics']
                native_diagnostics=NativeDiagnostics.from_manifest(diagnostic_manifest,project.sha256) if diagnostic_manifest is not None else None
                if native_diagnostics:
                    if native_identity is None or any(binding and binding.source_acd_sha256!=native_diagnostics.source_acd_sha256
                            for binding in (native_identity,native_symbols,native_types,native_tasks,native_routines,native_aois,native_aoi_routines,native_auxiliary_symbols,native_tables)):
                        raise ModelError('Diagnostic definitions require matching original Project bindings')
                    provenance['native_diagnostics']=native_diagnostics.description()
                profile_manifest=provenance.get('native_diagnostic_profiles')
                if action=='load' and Path(name).suffix.lower()=='.l5x' and 'native_diagnostic_profiles' in data:
                    profile_manifest=data['native_diagnostic_profiles']
                native_diagnostic_profiles=NativeDiagnosticProfiles.from_manifest(profile_manifest,project.sha256) if profile_manifest is not None else None
                if native_diagnostic_profiles:
                    if native_identity is None or any(binding and binding.source_acd_sha256!=native_diagnostic_profiles.source_acd_sha256
                            for binding in (native_identity,native_symbols,native_types,native_tasks,native_routines,native_aois,native_aoi_routines,native_auxiliary_symbols,native_tables,native_diagnostics)):
                        raise ModelError('Diagnostic profiles require matching original Project bindings')
                    provenance['native_diagnostic_profiles']=native_diagnostic_profiles.description()
                object_manifest=provenance.get('native_diagnostic_objects')
                if action=='load' and Path(name).suffix.lower()=='.l5x' and 'native_diagnostic_objects' in data:
                    object_manifest=data['native_diagnostic_objects']
                native_diagnostic_objects=NativeDiagnosticObjects.from_manifest(object_manifest,project.sha256) if object_manifest is not None else None
                if native_diagnostic_objects:
                    if native_identity is None or any(binding and binding.source_acd_sha256!=native_diagnostic_objects.source_acd_sha256
                            for binding in (native_identity,native_symbols,native_types,native_tasks,native_routines,native_aois,native_aoi_routines,native_auxiliary_symbols,native_tables,native_diagnostics,native_diagnostic_profiles)):
                        raise ModelError('Diagnostic objects require matching original Project bindings')
                    provenance['native_diagnostic_objects']=native_diagnostic_objects.description()
                security_manifest=provenance.get('native_security_bindings')
                if action=='load' and Path(name).suffix.lower()=='.l5x' and 'native_security_bindings' in data:
                    security_manifest=data['native_security_bindings']
                native_security_bindings=NativeSecurityBindings.from_manifest(security_manifest,project.sha256) if security_manifest is not None else None
                if native_security_bindings:
                    if native_identity is None or any(binding and binding.source_acd_sha256!=native_security_bindings.source_acd_sha256
                            for binding in (native_identity,native_symbols,native_types,native_tasks,native_routines,native_aois,native_aoi_routines,native_auxiliary_symbols,native_tables,native_diagnostics,native_diagnostic_profiles,native_diagnostic_objects)):
                        raise ModelError('Security authority bindings require matching original Project bindings')
                    provenance['native_security_bindings']=native_security_bindings.description()
                metadata_manifest=provenance.get('native_metadata_definitions')
                if action=='load' and Path(name).suffix.lower()=='.l5x' and 'native_metadata_definitions' in data:
                    metadata_manifest=data['native_metadata_definitions']
                native_metadata_definitions=NativeMetadataDefinitions.from_manifest(metadata_manifest,project.sha256) if metadata_manifest is not None else None
                if native_metadata_definitions:
                    if native_identity is None or any(binding and binding.source_acd_sha256!=native_metadata_definitions.source_acd_sha256
                            for binding in (native_identity,native_symbols,native_types,native_tasks,native_routines,native_aois,native_aoi_routines,native_auxiliary_symbols,native_tables,native_diagnostics,native_diagnostic_profiles,native_diagnostic_objects,native_security_bindings)):
                        raise ModelError('Metadata Definition binding differs from original ACD')
                    provenance['native_metadata_definitions']=native_metadata_definitions.description()
                values_manifest=provenance.get('native_metadata_values')
                if action=='load' and Path(name).suffix.lower()=='.l5x' and 'native_metadata_values' in data:
                    values_manifest=data['native_metadata_values']
                native_metadata_values=NativeMetadataValues.from_manifest(values_manifest,project.sha256,native_metadata_definitions) if values_manifest is not None else None
                if native_metadata_values:provenance['native_metadata_values']=native_metadata_values.description()
                native_reference_symbols=ReferenceSymbols.from_source(project,native_identity,native_symbols,native_tasks,native_auxiliary_symbols)
                if native_reference_symbols:provenance['native_reference_symbols']=native_reference_symbols.description()
                native_routine_reference_symbols=RoutineReferenceSymbols.from_source(project,native_identity,native_symbols,native_routines,native_auxiliary_symbols)
                if native_routine_reference_symbols:provenance['native_routine_reference_symbols']=native_routine_reference_symbols.description()
                engine = Engine(project,defer_prescan=True,coordinated_clock=self.coordinated_clock,
                                application_instance_id=self.instance_id,network_binding=self._network_binding)
                with self.lock:
                    if self.endpoint and self.endpoint.enabled:
                        from .identity import Identity
                        identity=Identity.from_project(self.endpoint.profile,project)
                        with self.endpoint.lock:
                            self.endpoint.identity=identity;self.endpoint.source_sha256=project.sha256
                    self.engine, self.provenance = engine, provenance
                    self.scan_interval_ms = self.default_scan_interval()
                    self.native_project_identity = native_identity
                    self.native_symbols = native_symbols
                    self.native_types = native_types
                    self.native_templates = native_templates
                    self.native_tasks = native_tasks
                    self.native_routines = native_routines
                    self.native_aois = native_aois
                    self.native_aoi_routines = native_aoi_routines
                    self.native_auxiliary_symbols = native_auxiliary_symbols
                    self.native_reference_symbols = native_reference_symbols
                    self.native_routine_reference_symbols = native_routine_reference_symbols
                    self.native_tables = native_tables
                    self.native_diagnostics = native_diagnostics
                    self.native_diagnostic_profiles = native_diagnostic_profiles
                    self.native_diagnostic_objects = native_diagnostic_objects
                    self.native_security_bindings = native_security_bindings
                    self.native_metadata_definitions = native_metadata_definitions
                    self.native_metadata_values = native_metadata_values
                    self.generation += 1
                    self.device_io.bind(self.generation)
                    self._io_dirty = True
                    if self.endpoint:self.endpoint.close_native_sessions()
                    return self.state()
            finally:
                with self.lock: self.busy = False
        with self.lock:
            if self.busy: raise ModelError("Import in progress")
            if action=='native-tag-writes-configure':
                enabled=data.get('allow_writes')
                if type(enabled) is not bool:raise ModelError('Studio tag write access must be boolean')
                if enabled!=self.allow_native_tag_writes:
                    if self.engine is None or self.running or self.controller_state()['mode']!='Program':
                        raise ModelError('Switch to Program before changing Studio tag write access')
                    if self.endpoint is None or not self.endpoint.enabled or not self.endpoint.native_read_only:
                        raise ModelError('Enable native Studio connectivity before changing tag write access')
                    with self.endpoint.lock:
                        if self.endpoint.state()['active_tcp_clients'] or self.endpoint.programming_lease.live(self.generation,self.engine.project.sha256):
                            raise ModelError('Disconnect native clients before changing Studio tag write access')
                    self.allow_native_tag_writes=enabled
                return self.state()
            if action=='routine-edits-configure':
                enabled=data.get('allow_writes')
                if type(enabled) is not bool:raise ModelError('Supported Studio edits must be boolean')
                if enabled!=self.allow_routine_edits:
                    if self.running:raise ModelError('Switch to Program before changing Studio edit access')
                    if self.endpoint and self.endpoint.enabled:
                        with self.endpoint.lock:
                            lease=self.endpoint.programming_lease
                            if self.endpoint.state()['active_tcp_clients'] or lease.live(self.generation,self.engine.project.sha256):
                                raise ModelError('Disconnect native clients before changing Studio edit access')
                    self.allow_routine_edits=enabled
                return self.state()
            if action == 'device-io-configure':
                self.device_io.configure(data.get('allow_writes',False))
                return self.state()
            if action == "settings":
                self.converter = str(data["converter"])
                (self.data_dir / 'settings.json').write_text(json.dumps({'converter': self.converter}), encoding='utf-8')
                return self.state()
            if self.engine is None: raise ModelError("Load a project first")
            e = self.engine
            if action == 'module-connection':
                generation = data.get('project_generation') if isinstance(data, dict) else None
                if type(generation) is not int or generation != self.generation:
                    raise ModelError('Module connection requires the current project generation')
                if self.scan_inhibited():
                    raise ModelError('Release the native programming preparation before changing module connection input')
                previous_clear = e.last_cleared_module_fault
                result = gsv_configuration.configure_module_connection(e, data, running=self.running)
                if self.running and (e.module_major_fault or e.last_cleared_module_fault is not previous_clear):
                    if e.module_major_fault:
                        self.set_controller_mode('Program')
                    self._io_dirty = True
                    self.publish_device_io()
                return result
            if action == 'module-major-fault-clear':
                if (not isinstance(data, dict) or set(data) != {'project_generation', 'fault_id'}
                        or type(data['project_generation']) is not int or data['project_generation'] != self.generation):
                    raise ModelError('Clear requires the current project generation and fault ID')
                if self.scan_inhibited():
                    raise ModelError('Release the native programming preparation before clearing the I/O major fault')
                gsv_configuration.clear_module_major_fault(e, data['fault_id'])
                self._io_dirty = True
            elif action == 'sfc-forces':
                generation, enabled = data.get('project_generation'), data.get('enabled')
                if type(generation) is not int or generation != self.generation or type(enabled) is not bool:
                    raise ModelError('SFC forces require the current project generation and a Boolean enable state')
                if self.scan_inhibited():
                    raise ModelError('Release the native programming preparation before changing simulation forces')
                if enabled and not any(e.sequential_charts.force_targets.values()):
                    raise ModelError('SFC forces require a chart in the execution scope')
                e.sequential_charts.forces_enabled = enabled
            elif action == 'sfc-force-edit':
                if (not isinstance(data, dict) or set(data) != {'project_generation', 'routine', 'target', 'force'}
                        or type(data['project_generation']) is not int or data['project_generation'] != self.generation
                        or not isinstance(data['routine'], str) or not isinstance(data['target'], str)):
                    raise ModelError('SFC force edit requires the current project generation, routine, target and force')
                if self.scan_inhibited():
                    raise ModelError('Release the native programming preparation before changing simulation forces')
                routine = e.project.routines.get(data['routine'].lower())
                if routine is None or not e.sequential_charts.force_targets.get(routine.key) or e.blockers:
                    raise ModelError('SFC force edit requires a runnable chart in the current execution scope')
                e.sequential_charts.set_force(routine, data['target'], data['force'])
            elif action == 'sfc-step-through':
                generation, key, target = (data.get(field) for field in ('project_generation', 'routine', 'target'))
                if (type(generation) is not int or generation != self.generation
                        or not isinstance(key, str) or not isinstance(target, str)):
                    raise ModelError('Step Through requires the current project generation, routine and target')
                routine = e.project.routines.get(key.lower())
                if routine is None or routine.kind != 'SFC' or routine.key.lower() not in e.active or e.blockers:
                    raise ModelError('Step Through requires a runnable chart in the current execution scope')
                if self.scan_inhibited() or e.fault:
                    raise ModelError('Step Through requires uninhibited, fault-free execution')
                e.sequential_charts.request_step_through(routine, target)
            elif action == "configure":
                engine = Engine(e.project, data.get("mode", "project"), data.get("routine", ""),defer_prescan=True,
                                coordinated_clock=self.coordinated_clock,application_instance_id=self.instance_id,
                                network_binding=self._network_binding)
                self.set_controller_mode('Program')
                self.engine = engine
                self.scan_interval_ms = self.default_scan_interval()
                self.generation += 1
                self.device_io.bind(self.generation); self._io_dirty = True
                if self.endpoint:self.endpoint.close_native_sessions()
            elif action == 'controller-mode':
                self.set_controller_mode(data.get('mode'),data.get('dt'),remote_request=True)
            elif action == "step":
                if self.running:raise ModelError('Switch to Program before stepping manually')
                if self.endpoint and self.endpoint.native_read_only:
                    with self.endpoint.lock:
                        if self.endpoint.programming_lease.inhibit(self.generation,e.project.sha256):
                            raise ModelError('Native programming preparation inhibits scans; release or disconnect the owning client')
                count = int(data.get("count", 1))
                dt = int(data.get("dt", e.fixed_scan_interval() or 10))
                if not 1 <= count <= 1000: raise ModelError("Scan count must be 1..1000")
                self.engine.prepare_step(dt)
                for _ in range(count):
                    self.device_io.apply(self)
                    self._io_dirty = True
                    try: self.engine.step(dt)
                    except Exception:
                        self.publish_device_io(); raise
                    fixed = self.engine.fixed_scan_interval()
                    if fixed is not None:dt = self.scan_interval_ms = fixed
                    if count > 1 and self.device_io.sample_due(): self.publish_device_io()
            elif action == "write":
                e.memory.write(data["tag"], data["value"])
                self._io_dirty = True
            elif action in ('tag-alarm-shelve', 'tag-alarm-command'):
                generation = data.get('project_generation') if isinstance(data, dict) else None
                if type(generation) is not int or generation != self.generation:
                    raise ModelError('Alarm request requires the current project generation')
                if self.scan_inhibited() or e.blockers or e.fault or e.module_major_fault:
                    raise ModelError('Alarm commands require an executable project without an active fault or scan inhibit')
                if action == 'tag-alarm-shelve':
                    e.tag_alarms.request_shelve(data.get('owner'), data.get('name'))
                else:
                    e.tag_alarms.request_operator(data.get('owner'), data.get('name'), data.get('command'))
            elif action == "reset":
                self.set_controller_mode('Program')
                self.engine = Engine(e.project, e.mode, e.selected,defer_prescan=True,coordinated_clock=self.coordinated_clock,
                                     application_instance_id=self.instance_id,network_binding=self._network_binding)
                self.scan_interval_ms = self.engine.fixed_scan_interval() or self.scan_interval_ms
                self.generation += 1
                self.device_io.bind(self.generation); self._io_dirty = True
                if self.endpoint:self.endpoint.close_native_sessions()
            elif action == 'observe':pass
            elif action == "report":
                from .ladder_drafts import instruction_catalog

                report = e.report()
                report["import_provenance"] = self.provenance
                report["ladder_instruction_catalog"] = instruction_catalog(e.project.aois)
                return report
            elif action == "snapshot":
                tags = e.memory.leaves()
                return {"report": e.report(), "import_provenance": self.provenance,
                        "scan": e.scan_count, "ms": e.time_ms, "tags": tags,
                        "changes": time_values.display_changes(e.changes, tags),
                        'tag_based_alarms': e.tag_alarms.state(),
                        'tag_alarm_history': list(reversed(e.tag_alarms.history)),
                        'controller':self.controller_state()}
            elif action == 'ladder-draft-apply':
                self._require_draft_generation(data)
                if self.controller_state()['mode'] != 'Program':
                    raise ModelError('Switch to Program before applying a draft')
                from .ladder_drafts import prepare_apply

                endpoint = self.endpoint
                with endpoint.lock if endpoint else nullcontext():
                    if (endpoint and endpoint.enabled and endpoint.native_read_only
                            and (endpoint.connections or endpoint.programming_lease.live(self.generation, e.project.sha256))):
                        raise ModelError('Disconnect Studio clients and release native programming before applying a draft')
                    candidate = prepare_apply(e, data['draft'])
                    self.engine = candidate
                    self._scan_epoch += 1
                    self._io_dirty = True
            elif action=='export-edited-l5x':
                if self.running:raise ModelError('Switch to Program before saving edited logic')
                if self.endpoint and self.endpoint.enabled:
                    with self.endpoint.lock:
                        if self.endpoint.programming_lease.live(self.generation,e.project.sha256):raise ModelError('Wait for the native edit transaction to finish before saving logic')
                from .logic_export import export
                return export(e)
            else: raise ModelError(f"Unknown action {action}")
            return self.state()


def serve(port=0, open_browser=True, data_dir=None, eip_port=None, eip_writes=False, sample=None, eip_profile='research', tray=True, eip_bind='127.0.0.1',eip_native_read_only=False,device_writes=False):
    app = Application(data_dir)
    if sample:app.command('demo',{'sample':sample})
    if device_writes:app.command('device-io-configure',{'allow_writes':True})
    if eip_port is not None:app.command('connectivity-start',{'port':eip_port,'allow_writes':eip_writes,'profile':eip_profile,'bind_address':eip_bind,'native_read_only':eip_native_read_only})
    token = secrets.token_urlsafe(32)

    def mark_shutdown(reason):
        # A missing HTTP reply is not a request to power off an appliance.
        # Its manager can independently check this explicit, instance-bound
        # intent through SSH after the browser listener has closed.
        with app.lock:
            marker=app.data_dir/'shutdown-request.json'
            pending=marker.with_suffix('.tmp')
            pending.write_text(json.dumps(dict(instance_id=app.instance_id,app_version=__version__,reason=reason)),encoding='utf-8')
            pending.replace(marker)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def send(self, code, content, mime="application/json", headers=None):
            if not isinstance(content, bytes):
                content = json.dumps(json_values(content, exact_integers=True), allow_nan=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            for name,value in (headers or {}).items():self.send_header(name,value)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(content)

        def valid_host(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.valid_host(): return self.send(403, {"error": "Invalid host"})
            path = urlsplit(self.path).path
            if path.startswith('/api/device-io/'):
                from . import device_http
                return device_http.get(self,app.device_io,path)
            if path == "/session.js":
                return self.send(200, f"window.LOGIX_TOKEN = {json.dumps(token)};".encode(), "text/javascript")
            if path == "/api/state":
                if self.headers.get("X-Logix-Token") != token: return self.send(403, {"error": "Session token required"})
                with app.lock: return self.send(200, app.state())
            assets = {"/": ("index.html", "text/html; charset=utf-8"),
                      "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css"),
                      "/ladder-graph.js": ("ladder-graph.js", "text/javascript"),
                      "/ladder-draft.js": ("ladder-draft.js", "text/javascript"),
                      "/instruction-view.js": ("instruction-view.js", "text/javascript"),
                      "/logic-values.js": ("logic-values.js", "text/javascript"),
                      "/logic-view.js": ("logic-view.js", "text/javascript"), "/logic-view.css": ("logic-view.css", "text/css"),
                      "/favicon.ico": ("icons/plc-simulator.ico", "image/vnd.microsoft.icon"),
                      "/icons/plc-simulator-64.png": ("icons/plc-simulator-64.png", "image/png"),
                      "/icons/plc-simulator-128.png": ("icons/plc-simulator-128.png", "image/png")}
            if path not in assets: return self.send(404, {"error": "Not found"})
            name, mime = assets[path]
            content = (BASE / "web" / name).read_bytes()
            if name == 'index.html':
                content = content.replace(b'__LOGIXLAB_VERSION__', __version__.encode('ascii'))
            self.send(200, content, mime)

        def do_POST(self):
            origin = self.headers.get("Origin")
            expected_origin = f"http://127.0.0.1:{self.server.server_port}"
            if urlsplit(self.path).path == '/api/device-io/write':
                if not self.valid_host() or (origin and origin != expected_origin):return self.send(403,{'error':'Invalid device origin'})
                from . import device_http
                return device_http.write(self,app.device_io)
            if not self.valid_host() or self.headers.get("X-Logix-Token") != token or (origin and origin != expected_origin):
                return self.send(403, {"error": "Invalid session"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 140_000_000: raise ModelError("Invalid request size")
                data = json.loads(self.rfile.read(size))
                action = urlsplit(self.path).path.removeprefix("/api/")
                if action == 'quit':
                    mark_shutdown('api')
                    self.send(200, {'closed': True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return
                result = app.command(action, data)
                self.send(200, result)
            except Exception as e:
                self.send(400, {"error": str(e)})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{server.server_port}"
    tray_icon = None
    try:
        if tray:
            from .desktop import TrayIcon
            def quit_from_tray():
                mark_shutdown('tray')
                threading.Thread(target=server.shutdown, daemon=True).start()
            tray_icon = TrayIcon(url, quit_from_tray)
            tray_icon.start()
            app.desktop = {'tray_available': tray_icon.available, 'tray_error': tray_icon.error}
        (app.data_dir / "last-session.json").write_text(json.dumps({"url": url, "pid": os.getpid(),
            'app_version': __version__, 'instance_id':app.instance_id, **app.desktop}), encoding="utf-8")
        if sys.stdout: print(f"LogixLab {__version__}: {url}", flush=True)
        if open_browser: webbrowser.open(url)
        server.serve_forever()
    except KeyboardInterrupt:mark_shutdown('interrupt')
    finally:
        app.close()
        if tray_icon: tray_icon.stop()
        server.server_close()


def main():
    parser = argparse.ArgumentParser(description="LogixLab offline v35 ladder simulator")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument('--no-tray', action='store_true', help='Disable the Windows notification-area icon')
    parser.add_argument("--data-dir")
    parser.add_argument('--sample',choices=SAMPLES)
    parser.add_argument('--eip-port',type=int,help='Start local research EtherNet/IP listener; requires --sample')
    parser.add_argument('--eip-bind',default='127.0.0.1',help='Bind EtherNet/IP to a specific local IPv4 address (default: loopback)')
    parser.add_argument('--eip-writes',action='store_true',help='Allow explicit atomic tag writes to the software model')
    parser.add_argument('--eip-profile',choices=('research','logix-v35-l85e'),default='research')
    parser.add_argument('--eip-native-read-only',action='store_true',help='Experimental anonymous Studio compatibility; requires L85E profile and disabled tag writes')
    parser.add_argument('--device-writes',action='store_true',help='Allow queued device-simulator input writes between scans')
    parser.add_argument("--report", help="Generate a JSON coverage report for an L5X, without starting the app")
    args = parser.parse_args()
    if args.report:
        print(json.dumps(Engine(Project(args.report)).report(), indent=2))
    else:
        if args.eip_port is not None and not args.sample:parser.error('--eip-port requires --sample')
        if args.eip_writes and args.eip_port is None:parser.error('--eip-writes requires --eip-port')
        if args.eip_bind!='127.0.0.1' and args.eip_port is None:parser.error('--eip-bind requires --eip-port')
        if args.eip_profile!='research' and args.eip_port is None:parser.error('--eip-profile requires --eip-port')
        if args.eip_native_read_only and args.eip_port is None:parser.error('--eip-native-read-only requires --eip-port')
        serve(args.port, not args.no_browser, args.data_dir,args.eip_port,args.eip_writes,args.sample,args.eip_profile,not args.no_tray,args.eip_bind,args.eip_native_read_only,args.device_writes)


if __name__ == "__main__": main()
