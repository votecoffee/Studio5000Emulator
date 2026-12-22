from __future__ import annotations

import copy
import operator
from collections import Counter, deque
from contextlib import contextmanager
from time import perf_counter_ns
from .arithmetic import binary
from .alarm_instructions import MODELS as ALARM_MODELS
from . import alarm_set
from .tag_alarms import TagAlarms
from . import alarm_operands
from .bitwise import BITWISE_BINARY
from .relations import INSTRUCTION_RELATIONS, within_limits
from .fault_log import ARITHMETIC_OVERFLOW, MinorFaultLog, MinorFaultRecord
from .identity import controller_status_word
from .program_timing import ProgramTiming
from . import gsv_configuration, immediate_output, ladder_message, program_control
from .program_parameters import ProgramConnections
from .gsv_timing import TimingAdvance
from . import task_runtime
from .task_scheduler import TaskScheduler
from .timer_interval import advance_interval
from .wall_clock import CoordinatedClock, ClockAdjustment, adjusted_microseconds, current_value_microseconds, MAX_SET_MICROSECONDS, SET_INTERVAL_MICROSECONDS
from .runtime_references import RuntimeReferences
from .change_detection import ChangeDetection
from . import event_status, system_values, integer_math, scalar_math, numeric_storage, bit_logic, bit_transfer, numeric_fill, size_truncate, comparisons, string_operations, control_operations, sequencer_operations, numeric_conversions, real_math, array_statistics, array_sort, file_search, file_arithmetic, string_conversions, event_tasks, file_incremental, wide_st, st_cases, task_inhibit, mcr, data_transition, file_bit_compare, st_timers, st_counter, st_oneshot, st_scale, st_signal, st_rate, st_moving, st_capture, st_filter, st_digital, st_accumulate, st_discrete, st_select, st_derivative, st_curves, st_pi, st_split_range, st_position_proportional, st_ramp_soak, st_process_alarm, st_pide, st_imc, st_cc, st_mmc, st_bit_moves, numeric_copy, aggregate_copy, ladder_pid, ladder_alarm, ladder_analog_alarm, lreal_expressions, time_values
from .model import (
    ARITIES, PRIMITIVE_ARRAY_TYPES, ArrayBoundsError, Branch, Memory, ModelError, NullInOutReferenceError, Op,
    SubscriptOverflowBoundsError, UnknownArrayIndexError, UnknownBitIndexError, UnknownValueError,
    operations, unknown_shape,
)
from .extended import Extensions
from .function_blocks import FunctionBlocks,description as fbd_description
from .addons import AddOns, OmittedPrescanAddress
from .calls import CallOperandBoundsError, Calls, BreakLoop, MAX_NESTING
from .structured import Structured
from .sequential_charts import SequentialCharts, description as sfc_description
from . import __version__
from . import hmi_button


FAULT_HANDLER_OPS = frozenset(('XIC','XIO','OTE','OTL','OTU','AFI','NOP','EQU','NEQ','LES','LEQ','GRT',
                               'GEQ','LIM','MEQ','MOV','CLR','ADD','SUB','MUL','DIV','GSV','SSV',
                               'JSR','SBR','RET'))
PROGRAM_FAULT_OPS = FAULT_HANDLER_OPS - {'JSR', 'SBR', 'RET'}
# These instructions leave no partial writes on an array bounds error.
ARRAY_FAULT_RECOVERY_OPS = (
    frozenset(('COP', 'CPS', 'CPT', 'FLL', 'CMP', 'TON', 'TOF', 'RTO',
               'CTU', 'CTD', 'RES', 'DTR', 'SIZE', 'TRN',
               'CONCAT', 'MID', 'DTOS', 'STOD', 'GSV', 'SSV', 'ALMD', 'ALMA'))
    | numeric_storage.INSTRUCTIONS | scalar_math.INSTRUCTIONS | bit_transfer.INSTRUCTIONS
    | comparisons.INSTRUCTIONS | bit_logic.INSTRUCTIONS | control_operations.INSTRUCTIONS
    | sequencer_operations.INSTRUCTIONS | file_arithmetic.INSTRUCTIONS | file_search.INSTRUCTIONS
    | file_bit_compare.INSTRUCTIONS | array_sort.INSTRUCTIONS | array_statistics.INSTRUCTIONS
    | numeric_conversions.INSTRUCTIONS | real_math.INSTRUCTIONS
    | string_operations.INSTRUCTIONS | string_conversions.INSTRUCTIONS | ladder_pid.INSTRUCTIONS
)
# These ladder AOI instructions preserve their modeled state on an array bounds error.
AOI_ARRAY_FAULT_RECOVERY_OPS = (
    frozenset(('MOV', 'CLR', 'COP', 'CPS', 'FLL', 'CPT', 'CMP',
               'TON', 'TOF', 'RTO', 'CTU', 'CTD', 'RES', 'DTR', 'SIZE', 'TRN',
               'CONCAT', 'MID', 'DTOS', 'STOD', 'GSV', 'SSV', 'ALMD', 'ALMA'))
    | scalar_math.INSTRUCTIONS | bit_logic.INSTRUCTIONS | bit_transfer.INSTRUCTIONS
    | comparisons.INSTRUCTIONS | numeric_conversions.INSTRUCTIONS | real_math.INSTRUCTIONS
    | string_operations.INSTRUCTIONS | string_conversions.INSTRUCTIONS
    | array_statistics.INSTRUCTIONS | array_sort.INSTRUCTIONS
    | file_arithmetic.INSTRUCTIONS | file_search.INSTRUCTIONS
    | control_operations.INSTRUCTIONS | sequencer_operations.INSTRUCTIONS
    | file_bit_compare.INSTRUCTIONS | ladder_pid.INSTRUCTIONS
)
# These instructions resolve operands before writing or journal partial writes.
# In particular, OSR and OSF restore storage when their pulse address faults.
AOI_NULL_FAULT_RECOVERY_OPS = (
    numeric_storage.INSTRUCTIONS | bit_logic.INSTRUCTIONS | comparisons.INSTRUCTIONS
    | scalar_math.INSTRUCTIONS | real_math.INSTRUCTIONS | control_operations.INSTRUCTIONS
    | sequencer_operations.INSTRUCTIONS | bit_transfer.INSTRUCTIONS | numeric_conversions.INSTRUCTIONS
    | string_operations.INSTRUCTIONS | string_conversions.INSTRUCTIONS
    | array_statistics.INSTRUCTIONS | array_sort.INSTRUCTIONS
    | file_arithmetic.INSTRUCTIONS | file_search.INSTRUCTIONS | file_bit_compare.INSTRUCTIONS
    | ladder_pid.INSTRUCTIONS
    | {'CMP', 'CPT', 'COP', 'CPS', 'FLL', 'SIZE', 'TRN', 'TON', 'TOF', 'RTO', 'CTU', 'CTD', 'RES',
       'CONCAT', 'MID', 'DTOS', 'STOD', 'GSV', 'SSV', 'DTR', 'ALMD', 'ALMA', 'MSG'}
)
# These instructions leave no partial writes when an omitted index prevents selection.
_AOI_PRESCAN_OMITTED_INDEX_OPS = (
    frozenset(('MOV', 'CLR', 'COP', 'CPS', 'FLL', 'CMP', 'CPT',
               'DTR', 'GSV', 'SSV', 'SIZE', 'TRN', 'CONCAT', 'MID', 'DTOS', 'STOD',
               'TON', 'TOF', 'RTO', 'CTU', 'CTD', 'RES', 'ALMD', 'ALMA'))
    | comparisons.INSTRUCTIONS
    | bit_transfer.INSTRUCTIONS | bit_logic.INSTRUCTIONS | scalar_math.INSTRUCTIONS | real_math.INSTRUCTIONS
    | numeric_conversions.INSTRUCTIONS | string_operations.INSTRUCTIONS | string_conversions.INSTRUCTIONS
    | control_operations.INSTRUCTIONS | sequencer_operations.INSTRUCTIONS
    | array_statistics.INSTRUCTIONS | array_sort.INSTRUCTIONS
    | file_arithmetic.INSTRUCTIONS | file_search.INSTRUCTIONS | file_bit_compare.INSTRUCTIONS
    | ladder_pid.INSTRUCTIONS
)
_CONTROL_PRESCAN = {
    instruction: family.prescan
    for family in (control_operations, sequencer_operations, array_statistics, file_bit_compare)
    for instruction in family.INSTRUCTIONS
}
FAULT_HANDLER_GSV = frozenset((('program','majorfaultrecord'), ('module','entrystatus'),
                               ('module','faultcode'), ('module','faultinfo')))


class NegativeTimerValueError(ModelError):
    """A timing path encountered a negative TIMER.PRE or ACC."""


class AddOnBodyFault(ModelError):
    """A recoverable fault reached in a ladder AOI routine."""

    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code


def _ladder_value_fault_code(opcode, error):
    if isinstance(error, control_operations.NegativeFileCursorError) and opcode in ('FAL', 'FSC', 'SRT', 'STD'):
        return 21
    if isinstance(error, NegativeTimerValueError) and opcode in ('TON', 'TOF', 'RTO'):
        return 34
    if isinstance(error, NullInOutReferenceError) and opcode in AOI_NULL_FAULT_RECOVERY_OPS:
        return error.code
    return None


class ReturnRoutine(Exception):
    pass


class JumpRoutine(Exception):
    def __init__(self,label):self.label=label.lower()


_NO_INSTRUCTION_STATE = object()


class Engine:
    """Deterministic model; a failed scan rolls back all simulator state."""
    def __init__(self, project, mode="project", routine="", *, defer_prescan=False, coordinated_clock=None,
                 application_instance_id=None, network_binding=None, include_routines=(), starting_values=None):
        self.project = project
        self.application_instance_id = application_instance_id
        self.network_binding = network_binding
        self.coordinated_clock = coordinated_clock if coordinated_clock is not None else CoordinatedClock.start()
        self._wall_clock_pending = None
        self.change_detection=ChangeDetection(project.sha256,project.controller_configuration.changes_to_detect)
        self.runtime_references = RuntimeReferences(project)
        self.mode = mode
        self.selected = routine.lower()
        self.memory = Memory(project, starting_values=starting_values)
        self.memory.on_minor_overflow = self._record_minor_overflow
        self.extensions = Extensions(self)
        self.labels = {}
        self._mcr_plans = {}
        self.instruction_limit = 100000
        self.budget = self.instruction_limit
        self.scan_count = 0
        self.time_ms = 0
        self.last_timer = {}
        self._instruction_history_before = None
        self._file_incremental = set()
        self._file_arithmetic_retry = set()
        self._st_counter_edges = {}
        self._st_oneshot_edges = {}
        self.trace = []
        self.changes = []
        self._native_fault_history_uncertain = False
        self.fault = ""
        self.module_major_fault = None
        self.last_cleared_module_fault = None
        self._handler_clear_requested = False
        self._program_fault = None
        self.last_cleared_program_fault = None
        self.prescan_count = 0
        self._initial_prescan_pending = defer_prescan
        self.entries = []
        self._empty_programs = set()
        self._no_main_programs = set()
        self.active = set(include_routines)
        self.blockers = []
        self.addons = AddOns(self)
        self.calls = Calls(self)
        self.structured = Structured(self)
        self.function_blocks = FunctionBlocks(self)
        self.sequential_charts = SequentialCharts(self)
        self.tag_alarms = TagAlarms(self)
        self._program_timings = {}
        self._timing_advance = None
        self._task_measurements = None
        self._task_scan_timings = {}
        self._task_event_status = {}
        self._module_event_inputs = {}
        self._consumed_event_inputs = {}
        self._pending_input_events = set()
        self.produced_tags = tuple(tag for tag in project.tags.values() if tag.produced_event is not None)
        self.consumed_tags = tuple(tag for tag in project.tags.values() if tag.consumed_from is not None)
        self._measured_task = None
        self._task_scheduler = None
        self._module_modes = {}
        self._module_connections = {}
        self.immediate_outputs = {}
        self.task_outputs = {}
        self._immediate_output_advance = None
        self._messages = {}
        self._message_advance = None
        self._program_scanned = set()
        self._disabled_programs = set()
        self._program_activation = {}
        self._activation_prescan_pending = set()
        self._program_advance = None
        self.program_connections = ProgramConnections(self.memory, enabled=mode == 'project')
        self._minor_fault_records = {}
        self._minor_fault_log = MinorFaultLog()
        self._executing_program = None
        self._executing_task = None
        self._executing_routine = None
        self._scan_controller_status = None
        self._event_dispatch = None
        self._plan()
        if mode == 'project':
            self.program_connections.register_direct_outputs(self.memory)
        # Explicit AOI Prescan routines can read the initial timing snapshot.
        if self.mode=='project' and not self.blockers:
            for name in self._no_main_programs:self._program_timings[name]=ProgramTiming()
            for entry in self.entries:
                name=self.project.routines[entry].program
                if self.project.program_configuration.type_attributes(name,source_sha256=project.sha256):
                    self._program_timings[name.casefold()]=ProgramTiming()
            task=project.tasks[0]['name']
            if len(project.tasks)==1 and project.task_configuration.measurement_supported(task,source_sha256=project.sha256):
                self._measured_task=task.casefold()
                self._task_measurements=task_runtime.TaskMeasurements()
            else:
                self._task_scan_timings={t['name'].casefold():task_runtime.TaskMeasurements() for t in project.tasks
                                         if self.task_scan_timing_eligible(t['name'])}
            self._task_event_status = event_status.initial(self)
        if not self.blockers:
            try:
                self._apply_prescan(preview=defer_prescan, report_fault=False)
            except ModelError as e:
                self.blockers.append(f"Prescan: {e}")
                self._program_timings.clear()
                self._task_scan_timings.clear()
                self._task_measurements = None
                self._measured_task = None
                self._task_event_status.clear()
            self.trace=[]
        self._output_defaults, self._output_targets = immediate_output.task_plan(self)

    def _task_runtime_available(self,task,source_sha256):
        if (source_sha256!=self.project.sha256 or self.mode!='project' or self.blockers
                or not isinstance(task,str) or task.casefold()!=self._measured_task
                or self._task_measurements is None or len(self.project.tasks)!=1
                or self.project.tasks[0]['name'].casefold()!=self._measured_task
                or self.project.tasks[0]['inhibited']
                or not self.project.task_configuration.measurement_supported(task,source_sha256=source_sha256)
                or self.runtime_references.task_slot(self.project,task) is None):
            return False
        return True

    def task_measurement_attributes(self,task,*,source_sha256):
        return self._task_measurements.attributes() if self._task_runtime_available(task,source_sha256) else {}

    def task_scan_timing_eligible(self,task):
        project=self.project;scheduler=self._task_scheduler
        row=next((t for t in project.tasks if isinstance(task,str) and t['name'].casefold()==task.casefold()),None)
        if not (project.version=='35' and project.processor.upper() in integer_math.CONTROLLERS
                and self.mode=='project' and scheduler is not None and scheduler.source==scheduler.configuration
                and row and row['class']=='Standard'):return False
        if row['type']=='Event':
            return (row.get('event',{}).get('trigger')=='EVENT Instruction Only'
                    and project.task_configuration.scheduled_settings_available(row['name'],source_sha256=project.sha256))
        return (row['type'] in ('Continuous','Periodic')
                and project.task_configuration.measurement_supported(row['name'],source_sha256=project.sha256))

    def task_scan_timing_attributes(self,task,*,source_sha256):
        # Preserve the established single-Task native measurement contract.
        if len(self.project.tasks)==1 and self._task_measurements is not None:
            return self.task_measurement_attributes(task,source_sha256=source_sha256)
        if source_sha256!=self.project.sha256 or self.blockers or not self.task_scan_timing_eligible(task):return {}
        timing=self._task_scan_timings.get(task.casefold())
        if timing is None:return {}
        return timing.attributes()

    def component_tracking_attributes(self,*,idle):
        if (self.mode!='project' or self.blockers or self.fault or self._native_fault_history_uncertain
                or self.calls.stack or self.memory.frames):return {}
        return self.project.component_tracking.attributes(self.project.sha256,idle=idle)

    def task_status_attributes(self,task,*,source_sha256):
        # This native-status profile is limited to one non-Event Task. It has
        # no timeout trigger or second overlapping execution.
        # Do not classify a simulator failure as a native Task fault/status.
        if (not self._task_runtime_available(task,source_sha256) or self.fault
                or self._native_fault_history_uncertain):return {}
        return {3:bytes(4),9:bytes(4)}

    def task_status_description(self):
        available=bool(self.task_status_attributes(self._measured_task,source_sha256=self.project.sha256))
        return {'attributes':[3,9],'known_clean_tasks':int(available),
                'execution':'One complete Task at a time; no queued overlapping dispatch',
                'event_triggered':False,'timeout_triggered':False,
                'unclassified_fault_seen_since_reset':self._native_fault_history_uncertain,
                'unknown_status_withheld_until_reset':True,'native_fault_classification':False,
                'periodic_deadline_overlaps_modeled':False,'native_watchdog_enforcement':False,
                'physical_history_imported':False,'native_writes':False}

    def task_stack_attributes(self,task,*,source_sha256):
        # No AOI declarations means no AOI frames or pending allocation in this
        # interpreter. Do not apply that policy to parsed/hidden AOI projects.
        if (not self._task_runtime_available(task,source_sha256) or self.fault
                or self._native_fault_history_uncertain or not self.project.aoi_catalog.empty
                or self.project.aois or self.addons.active or self.addons.instances):return {}
        return {22:bytes(4),23:bytes(4)}

    def task_stack_description(self):
        available=bool(self.task_stack_attributes(self._measured_task,source_sha256=self.project.sha256))
        return {'attributes':[22,23],'tasks_available':int(available),
                'policy':'No AOI declarations: zero pending and active AOI stack allocation',
                'pending_allocation_bytes':0 if available else None,
                'active_allocation_bytes':0 if available else None,
                'nonempty_aoi_stack_modeled':False,'physical_stack_imported':False,'native_writes':False}

    def task_measurement_description(self):
        available=bool(self.task_measurement_attributes(self._measured_task,source_sha256=self.project.sha256))
        return {'attributes':[7,8,13,14,15],'tasks_available':int(available),
                'successful_task_executions':self._task_measurements.executions if self._task_measurements else 0,
                'measurement':'Host monotonic perf_counter_ns; complete scheduled interpreter Task',
                'scan_time_bits':32,'interval_bits':64,'units':'Whole microseconds',
                'interval_scope':'Between successful Task starts; zero until two executions',
                'start_time_available':bool(available and 13 in self._task_measurements.attributes()),
                'start_time_measured':bool(available and self._task_measurements.start_time_us is not None),
                'start_time_source':'Simulator WALLCLOCKTIME; UTC microseconds since 1970-01-01',
                'start_time_before_first_success':'Initialized zero; not a measured execution timestamp',
                'wall_clock_adjustments_visible':True,
                'prescan_included':False,'failed_scans_update_counters':False,
                'watchdog_enforced':False,'controller_performance_prediction':False}

    @property
    def fault(self):return self._fault

    @fault.setter
    def fault(self,value):
        self._fault=value
        # No native type/code/info mapping exists for simulator failures.
        # A later successful scan cannot turn that unknown history into clean.
        if value:
            self._native_fault_history_uncertain=True
            self.change_detection.invalidate()

    def program_fault_attributes(self,program,*,source_sha256):
        if (source_sha256!=self.project.sha256 or self.mode!='project' or self.blockers or self.fault or
                self._native_fault_history_uncertain or self.last_cleared_program_fault is not None or not isinstance(program,str) or
                program.casefold() not in self._program_timings):return {}
        if program.casefold() in self._minor_fault_records:
            return {20:bytes(44)}
        return {20:bytes(44),21:bytes(44)}

    def program_fault_description(self):
        available=(self.mode=='project' and not self.blockers and not self.fault and not self._native_fault_history_uncertain
                   and self.last_cleared_program_fault is None)
        minor_faults = sum(program in self._program_timings for program in self._minor_fault_records)
        clean = len(self._program_timings) - minor_faults if available else 0
        return {'attributes':[20,21],'known_clean_programs':clean,
                'program_minor_fault_records':len(self._minor_fault_records),
                'program_minor_overflow_records':sum(record.code == ARITHMETIC_OVERFLOW
                                                     for record in self._minor_fault_records.values()),
                'unclassified_fault_seen_since_reset':self._native_fault_history_uncertain,
                'simulated_recovery_seen_since_reset':self.last_cleared_program_fault is not None,
                'record_bytes':44,'native_fault_classification':False,'physical_fault_history_imported':False,
                'unknown_records_withheld_until_reset':True}

    def program_status_attributes(self,program,*,source_sha256,task_owner,idle):
        # Only the reference's normal zero state is modeled. Neither the
        # unscheduled 0x0110 word nor unclassified fault/edit bits are inferred.
        if (type(task_owner) is not int or not 1<=task_owner<=0xFFFF or
                len(self.program_fault_attributes(program,source_sha256=source_sha256)) != 2 or
                not self.project.program_diagnostics.edit_attributes(program,source_sha256=source_sha256,idle=idle)):
            return {}
        return {1:bytes(2)}

    def program_timing_attributes(self, program, *, source_sha256):
        if (source_sha256!=self.project.sha256 or self.mode!='project' or self.blockers
                or not isinstance(program,str)):return {}
        timing=self._program_timings.get(program.casefold())
        return timing.attributes() if timing is not None else {}

    def program_timing_description(self):
        return {'attributes':[2,3],'programs_available':len(self._program_timings),
                'empty_programs_available':len(self._empty_programs) if not self.blockers else 0,
                'unassigned_main_programs_available':len(self._no_main_programs) if not self.blockers else 0,
                'successful_program_executions':sum(t.executions for t in self._program_timings.values()),
                'measurement':'Host monotonic perf_counter_ns; completed main routine including nested calls; Programs without an assigned main retain zero',
                'units':'Whole microseconds; initial counters are zero until a successful scan',
                'failed_scans_update_counters':False,'prescan_included':False,'controller_performance_prediction':False}

    def _apply_prescan(self, *, preview=False, report_fault=True):
        # Prescan replaces these histories and the trace before it can write to them.
        before = (copy.deepcopy(self.calls.stack), self.last_timer, self.memory.first_scan,
                  self.trace, self.budget, self._st_counter_edges, self._st_oneshot_edges,
                  self.memory.message_cache.copy())

        def restore():
            (self.calls.stack, self.last_timer, self.memory.first_scan, self.trace, self.budget,
             self._st_counter_edges, self._st_oneshot_edges, self.memory.message_cache) = before

        self.budget=self.instruction_limit
        # Tag-based conditions run on the controller clock outside routine prescan.
        self.last_timer=self.tag_alarms.preserve_on_prescan(self.last_timer)
        self._st_counter_edges={}
        self._st_oneshot_edges={}
        self.memory.first_scan=True
        self.trace=[]
        # Discard old requests on successful Run entry and retain any authored during prescan.
        prescan_messages = {}
        previous_message_advance = self._message_advance
        self._message_advance = prescan_messages
        self.memory.message_cache.clear()
        try:
            with (self._track_wall_clock(rollback=preview),
                  self.memory.track_values(rollback=preview, track_resolutions=True),
                  self.addons.track_bindings(rollback=preview),
                  self._track_instruction_history(rollback=preview)):
                self._prescan()
        except Exception as error:
            restore()
            message=f'Prescan rolled back: {str(error) or type(error).__name__}'
            if report_fault:self.fault=message
            raise ModelError(message) from error
        finally:
            self._message_advance = previous_message_advance
        if preview:restore()
        else:
            self._messages = prescan_messages
            self.prescan_count+=1
            self._initial_prescan_pending=False
            self._program_scanned=set()
            self._activation_prescan_pending=self._program_activation.keys() & self._disabled_programs
            if self._task_scheduler is not None:self._task_scheduler.reset(self.time_ms)
            self.trace=[]

    def controller_mode(self, *, running=False):
        if self.fault:
            return 'Faulted'
        return 'Run' if running else 'Program'

    def enter_run(self):
        """Initialize a Program-to-Run transition without a normal scan."""
        if self.blockers:raise ModelError('Execution blocked; inspect the coverage report')
        if self.module_major_fault:
            raise ModelError('Clear the I/O major fault or reset the project before running')
        if self.fault:raise ModelError('Reset the faulted project before running')
        self._apply_prescan()

    def _plan(self):
        self.blockers.extend(self.project.program_inout_issues)
        if self.mode == "routine":
            self.blockers.extend(self.project.issues)
            if self.selected not in self.project.routines:
                self.blockers.append("Select a routine for the isolated harness")
                return
            if self.selected in self.project.fault_handler_routines:
                self.blockers.append("Controller fault handler requires a simulated I/O major fault")
                return
            if self.selected == self.project.program_fault_routines.get(self.project.routines[self.selected].program):
                self.blockers.append("Program fault routine requires a scheduled ladder fault")
                return
            self.entries = [self.selected]
        elif self.mode == "project":
            self.blockers.extend(self.project.issues)
            self.blockers.extend(self.program_connections.problems)
            task_entries={}
            self._program_activation=program_control.activation_routines(self.project)
            self._disabled_programs.update(self._program_activation)
            self._activation_prescan_pending.update(self._program_activation)
            if any(t["type"]=="Event" for t in self.project.tasks):
                try:event_tasks.profile(self.project)
                except ModelError as error:self.blockers.append(str(error))
            for task in self.project.tasks:
                local_entries=[];task_entries[str(task['name']).casefold()]=local_entries
                if task["type"] not in ("Continuous", "Periodic", "Event") or task["class"] != "Standard":
                    self.blockers.append(f"Task {task['name']}: {task['class']} {task['type']} task is unsupported")
                for name in task["programs"]:
                    program = self.project.programs.get(name)
                    if program is None:
                        self.blockers.append(f"Scheduled program {name} is missing")
                    elif program['use_as_folder']:
                        self.blockers.append(f"Program {name} is a folder and cannot be scheduled")
                    elif not program["disabled"] or name.casefold() in self._program_activation:
                        if (not program['main'] and self.project.program_diagnostics.has_no_main(
                                name,source_sha256=self.project.sha256)):
                            self._no_main_programs.add(name.casefold())
                            if self.project.program_diagnostics.is_empty(name,source_sha256=self.project.sha256):
                                self._empty_programs.add(name.casefold())
                        else:
                            entry=f"{name}/{program['main']}".lower()
                            self.entries.append(entry);local_entries.append(entry)
                        # Program prescan includes all its routines, including routines not called.
                        self.active.update(k for k, r in self.project.routines.items() if r.program == name)
            if self.project.fault_handler_routine:
                self.active.add(self.project.fault_handler_routine)
            try:
                self._task_scheduler=TaskScheduler(self.project.tasks,task_entries)
                self._module_event_inputs = event_tasks.module_inputs(self.project, self._task_scheduler)
                self._consumed_event_inputs = event_tasks.consumed_inputs(self._task_scheduler)
            except ModelError as error:self.blockers.append(str(error))
            for tag in self.project.tags.values():
                if tag.problem: self.blockers.append(f"Tag {tag.key}: {tag.problem}")
            if not self.entries and not self._no_main_programs and any(not task['inhibited'] for task in self.project.tasks):
                self.blockers.append("No scheduled main routine")
        else:
            self.blockers.append("Unknown execution mode")
            return
        visiting = set()
        visited = set()
        def visit(key):
            if key in visiting:
                self.blockers.append(f"Recursive JSR/FOR cycle at {key}")
                return
            in_handler = key in self.project.fault_handler_routines
            if in_handler and len(visiting) > MAX_NESTING:
                self.blockers.append(f"Controller fault handler JSR nesting limit of {MAX_NESTING} exceeded at {key}")
                return
            if key in visited: return
            visited.add(key)
            r = self.project.routines.get(key)
            if r is None:
                self.blockers.append(f"Routine {key} is missing")
                return
            visiting.add(key)
            self.active.add(key)
            if self.project.programs[r.program]["class"] != "Standard":
                self.blockers.append(f"{r.key}: safety program execution is unsupported")
            if self.project.programs[r.program]['use_as_folder']:
                self.blockers.append(f"{r.key}: folder program execution is unsupported")
            for p in r.problems: self.blockers.append(f"{r.key}: {p}")
            program_fault = key == self.project.program_fault_routines.get(r.program)
            try:self.calls.validate_routine(r,entry=key in self.entries or program_fault or key == self.project.fault_handler_routine)
            except ModelError as e:self.blockers.append(str(e))
            if r.kind=='FBD' and r.diagram:
                try:callees=self.function_blocks.validate(r,r.program)
                except ModelError as e:self.blockers.append(r.key+': '+str(e))
                else:
                    for callee in callees:visit(callee)
            if r.kind=='SFC' and r.diagram:
                try:callees=self.sequential_charts.validate(r,r.program)
                except ModelError as e:self.blockers.append(r.key+': '+str(e))
                else:
                    for callee in callees:visit(callee)
            if r.kind=='ST':
                try:self.structured.validate(r,r.program)
                except ModelError as e:self.blockers.append(r.key+': '+str(e))
            try:self._build_labels(r)
            except ModelError as e:self.blockers.append(str(e))
            labels=self.labels.get(key,{})
            for rung in r.rungs:
                for op in operations(rung["nodes"]):
                    previous=(self.memory.structural,self.memory.validating)
                    if r.kind=='ST':self.memory.structural=True;self.memory.validating=True
                    try:
                        if (op.name in ('GSV','SSV') and gsv_configuration.matches_major_fault_record(op)
                                and not (in_handler or program_fault)):
                            raise ModelError('MajorFaultRecord requires an assigned fault routine')
                        if program_fault or in_handler:
                            allowed = PROGRAM_FAULT_OPS if program_fault else FAULT_HANDLER_OPS
                            profile = 'Program fault routine' if program_fault else 'Controller fault handler'
                            if op.name not in allowed or op.name in self.project.aois:
                                raise ModelError(f'Instruction is outside the {profile.lower()} profile')
                            if op.name == 'GSV' and (len(op.args)!=4 or
                                    (op.args[0].casefold(), op.args[2].casefold()) not in FAULT_HANDLER_GSV):
                                raise ModelError(f'{profile} GSV supports MajorFaultRecord and named Module diagnostics')
                            if op.name == 'SSV' and not gsv_configuration.matches_major_fault_record(op):
                                raise ModelError(f'{profile} SSV supports MajorFaultRecord clearing only')
                        if not(r.kind=='ST' and op.name=='MID'):self._validate(op, r.program, kind=r.kind)
                        if op.name=='JMP' and op.args and op.args[0].lower() not in labels:
                            raise ModelError(f'Missing label {op.args[0]}')
                        if op.name in ('JSR','FOR') and op.args:
                            if op.name=='JSR':self.calls.call_spec(op,r.program)
                            else:self.calls.loop_spec(op,r.program)
                            visit(f"{r.program}/{op.args[0]}".lower())
                    except (ModelError, ValueError, TypeError) as e:
                        self.blockers.append(f"{r.key}, rung {rung['number']}: {op.name}: {e}")
                    finally:self.memory.structural,self.memory.validating=previous
            visiting.remove(key)
        for key in list(self.active) + self.entries: visit(key)
        self.blockers = list(dict.fromkeys(self.blockers))

    def _build_labels(self,routine):
        labels={};self.labels[routine.key.lower()]=labels
        for index,rung in enumerate(routine.rungs):
            for op in operations(rung['nodes']):
                if op.name=='LBL' and len(op.args)==1:
                    if not rung['nodes'] or rung['nodes'][0] is not op:
                        raise ModelError(f'{routine.key}: LBL must be the first unbranched instruction in its rung')
                    label=op.args[0].lower()
                    if label in labels:raise ModelError(f'{routine.key}: duplicate label {label}')
                    labels[label]=index

        self._mcr_plans[routine.key.lower()]=mcr.plan(self.project,routine,labels)

    def _validate(self, op, scope, *, kind="RLL"):
        n, a = op.name, op.args
        if n in self.project.aois:
            self.addons.validate(op,scope);return
        if n in ('FOR','BRK'):self.calls.loop_spec(op,scope);return
        if n in ('JSR','SBR','RET'):
            self.calls.validate_operands(op,scope,kind=kind);return
        if n == 'EOT':self.calls.eot_operand(op,scope,structural=True);return
        if n in st_timers.INSTRUCTIONS:st_timers.validate(self,op,scope);return
        if n in st_counter.INSTRUCTIONS:st_counter.validate(self,op,scope);return
        if n in st_oneshot.INSTRUCTIONS:st_oneshot.validate(self,op,scope);return
        if n in st_scale.INSTRUCTIONS:st_scale.validate(self,op,scope);return
        if n in st_signal.INSTRUCTIONS:st_signal.validate(self,op,scope);return
        if n in st_rate.INSTRUCTIONS:st_rate.validate(self,op,scope);return
        if n in st_moving.INSTRUCTIONS:st_moving.validate(self,op,scope);return
        if n in st_capture.INSTRUCTIONS:st_capture.validate(self,op,scope);return
        if n in st_filter.INSTRUCTIONS:st_filter.validate(self,op,scope);return
        if n in st_digital.INSTRUCTIONS:st_digital.validate(self,op,scope);return
        if n in st_accumulate.INSTRUCTIONS:st_accumulate.validate(self,op,scope);return
        if n in st_discrete.INSTRUCTIONS:st_discrete.validate(self,op,scope);return
        if n in st_select.INSTRUCTIONS:st_select.validate(self,op,scope);return
        if n in st_derivative.INSTRUCTIONS:st_derivative.validate(self,op,scope);return
        if n in st_curves.INSTRUCTIONS:st_curves.validate(self,op,scope);return
        if n in ladder_pid.INSTRUCTIONS:ladder_pid.validate(self,op,scope);return
        if n in ALARM_MODELS:ALARM_MODELS[n].validate(self,op,scope,kind=kind);return
        if n == 'ASO':alarm_set.validate(self,op,scope);return
        if n=='HMIBC':hmi_button.validate(self,op,scope);return
        if n in st_pi.INSTRUCTIONS:st_pi.validate(self,op,scope);return
        if n in st_split_range.INSTRUCTIONS:st_split_range.validate(self,op,scope);return
        if n in st_position_proportional.INSTRUCTIONS:st_position_proportional.validate(self,op,scope);return
        if n in st_ramp_soak.INSTRUCTIONS:st_ramp_soak.validate(self,op,scope);return
        if n in st_process_alarm.INSTRUCTIONS:st_process_alarm.validate(self,op,scope);return
        if n in st_pide.INSTRUCTIONS:st_pide.validate(self,op,scope);return
        if n in st_imc.INSTRUCTIONS:st_imc.validate(self,op,scope);return
        if n in st_cc.INSTRUCTIONS:st_cc.validate(self,op,scope);return
        if n in st_mmc.INSTRUCTIONS:st_mmc.validate(self,op,scope);return
        if n in st_bit_moves.INSTRUCTIONS:st_bit_moves.validate(self,op,scope);return
        if n not in ARITIES or len(a) != ARITIES[n]: return
        if n in bit_logic.STATUS_COILS and alarm_operands.is_operand(a[0]):
            alarm_operands.validate_coil(self, a[0], scope)
            return
        if n == 'MOV' and alarm_operands.is_operand(a[1]):
            if alarm_operands.destination(self, a[1], scope)[3] not in numeric_storage.TYPES:
                raise ModelError('MOV alarm destination requires a numeric attribute')
            if alarm_operands.is_operand(a[0]):
                dtype, _ = alarm_operands.read(self, a[0], scope, type_only=True)
                if dtype not in numeric_storage.TYPES:
                    raise ModelError('MOV alarm source requires a numeric attribute')
            else:
                previous = self.memory.structural
                self.memory.structural = True
                try:
                    numeric_storage.source_type(self.memory, a[0], scope)
                finally:
                    self.memory.structural = previous
            return
        if n in ('XIC', 'XIO', 'MOV') and alarm_operands.is_operand(a[0]):
            dtype, _ = alarm_operands.read(self, a[0], scope, type_only=True)
            if n == 'MOV':
                string_source = dtype == 'STRING'
                if not string_source and dtype not in numeric_storage.TYPES:
                    raise ModelError('MOV alarm source requires a numeric or STRING attribute')
                previous = self.memory.structural
                self.memory.structural = True
                try:
                    if string_source:
                        string_operations.string_operand(self.memory, a[1], scope, destination=True)
                    else:
                        numeric_storage.destination(self.memory, a[1], scope)
                finally:
                    self.memory.structural = previous
            elif dtype != 'BOOL':
                raise ModelError('An alarm contact requires a BOOL attribute')
            return
        if n in ('XRP', 'XRN'):
            if kind != 'RLL':
                raise ModelError(f'{n} is supported only in ladder AOI logic')
            self.addons.reference_present(scope, a[0])
            return
        if n in ('JMP','LBL'):
            if not __import__('re').fullmatch(r'[A-Za-z_][\w]*',a[0]):raise ModelError('Invalid label name')
            return
        if n=='MCR':mcr.profile(self.project);return
        if n=='DTR':data_transition.preflight(self.memory,op,scope);return
        if n in file_bit_compare.INSTRUCTIONS:
            file_bit_compare.validate(self.memory, op, scope, preflight=True)
            return
        if n=='SSV':system_values.validate_set(self,op,scope,kind=kind);return
        if n=='IOT':immediate_output.validate(self,op,scope);return
        if n=='MSG':ladder_message.validate(self,op,scope,kind);return
        if n=='EVENT':event_tasks.target(self,op,scope);return
        if n=='SFP':self.sequential_charts.pause_spec(op,scope);return
        if n=='SFR':self.sequential_charts.reset_spec(op,scope);return
        if n in ('UID','UIE'):event_tasks.interrupt_target(self,op,scope);return
        if n=='GSV':system_values.validate(self,op,scope,kind=kind);return
        if n in control_operations.INSTRUCTIONS:control_operations.validate(self.memory,op,scope);return
        if n in sequencer_operations.INSTRUCTIONS:sequencer_operations.validate(self.memory,op,scope);return
        if n in numeric_conversions.INSTRUCTIONS:numeric_conversions.preflight(self.memory,op,scope);return
        if n in real_math.INSTRUCTIONS:real_math.preflight(self.memory,op,scope);return
        if n in array_statistics.INSTRUCTIONS:array_statistics.validate(self.memory,op,scope);return
        if n in array_sort.INSTRUCTIONS:array_sort.validate(self.memory,op,scope);return
        if n in file_search.INSTRUCTIONS:file_search.validate(self,op,scope);return
        if n in file_arithmetic.INSTRUCTIONS:file_arithmetic.validate(self,op,scope);return
        if self._timer_preflight(op,scope):return
        if self._counter_preflight(op,scope):return
        if control_operations.reset_preflight(self.memory,op,scope):return
        if n=='RES' and self.memory.resolve(a[0],scope)[2]=='CONTROL':
            control_operations.control(self.memory, a[0], scope, mutable=False)
            return
        if n in bit_transfer.INSTRUCTIONS:bit_transfer.preflight(self.memory,op,scope);return
        if scalar_math.validate(self,op,scope):return
        if numeric_storage.validate(self,op,scope):return
        if bit_logic.validate(self,op,scope,kind=kind):return
        if self.extensions.validate(op,scope,kind=kind):return
        if n in ("TND", "AFI", "NOP"): return
        if n in ("TON", "TOF", "RTO", "CTU", "CTD", "RES"):
            key, _, dtype = self.memory.resolve(a[0], scope)
            if self.project.tags[key].constant: raise ModelError("Constant timer/counter cannot be modified")
            expected = "COUNTER" if n in ("CTU", "CTD") else "TIMER"
            if n == "RES":
                if dtype not in ("TIMER", "COUNTER"): raise ModelError("RES requires TIMER or COUNTER")
            elif dtype != expected: raise ModelError(f"Requires {expected}")
            if n != "RES" and a[1:] != ["?", "?"]:
                raise ModelError("Use neutral-text ?,? operands; PRE/ACC are taken from tag data")
            for member in ("PRE", "ACC"): self.memory.resolve(a[0] + "." + member, scope)
            return
        writes = {"OTE": [0], "OTL": [0], "OTU": [0], "ONS": [0], "OSR": [0, 1], "OSF": [0, 1],
                  "MOV": [1], "CLR": [0], "NEG": [1], "ABS": [1], "NOT": [1],
                  "ADD": [2], "SUB": [2], "MUL": [2], "DIV": [2], "MOD": [2],
                  "AND": [2], "OR": [2], "XOR": [2]}.get(n, [])
        for i, arg in enumerate(a):
            value = self.memory.read(arg, scope)
            if isinstance(value, (list, dict)): raise ModelError("Scalar operand required")
            if n not in ("XIC", "XIO", "OTE", "OTL", "OTU", "ONS", "OSR", "OSF") and isinstance(value, bool):
                raise ModelError("This numeric instruction does not support BOOL operands")
            if i in writes:
                self.memory.check_writable(arg,scope)
        if n in ("XIC", "XIO", "OTE", "OTL", "OTU", "ONS", "OSR", "OSF"):
            for arg in a:
                if self.memory.resolve(arg, scope)[2] != "BOOL": raise ModelError("Bit instruction requires BOOL or an integer bit")
        if n in ("AND", "OR", "XOR", "NOT"):
            for arg in a:
                if isinstance(self.memory.read(arg, scope), (bool, float)): raise ModelError("Bitwise operands require integers")
        integer_math.profile(self,op,scope)

    def _timer_preflight(self,op,scope):
        if op.name not in ('TON','TOF','RTO') or not bit_logic.available(self.project):return False
        previous=self.memory.structural;self.memory.structural=True
        try:
            key,_,_=self.memory.resolve(op.args[0],scope)
            if key is not None and self.project.tags[key].constant:raise ModelError('Constant timer/counter cannot be modified')
            self._counter_record(op.args[0],scope,'TIMER')
            if op.args[1:]!=['?','?']:
                raise ModelError('Use neutral-text ?,? operands; PRE/ACC are taken from tag data')
        finally:self.memory.structural=previous
        return True

    def _timer_execute(self,op,power,scope):
        if op.name not in ('TON','TOF','RTO') or not bit_logic.available(self.project):return None
        key, parts, obj = self._counter_record(op.args[0], scope, 'TIMER')
        timer = obj.copy()
        timing = not power if op.name == 'TOF' else power
        accumulator_limit = 2147483647
        if timing:
            for member in ('PRE', 'ACC'):
                value = timer[member]
                if type(value) is not int or not -2147483648 <= value <= accumulator_limit:
                    raise ModelError(f'{op.name}: TIMER.{member} is unknown or outside nonnegative DINT')
                if value < 0:
                    raise NegativeTimerValueError(f'{op.name}: TIMER.{member} is negative (Type 4 Code 34)')

        def flag(member):
            if type(timer[member]) is not bool:raise ModelError('TIMER.'+member+' is unknown or not BOOL')
            return timer[member]
        identity = (key, tuple(parts))
        elapsed=self.time_ms-self.last_timer.get(identity,self.time_ms)
        # A timing edge starts the clock. Only a subsequent timing call compares ACC to PRE.
        if op.name == 'TOF':
            if power:
                timer.update(EN=True, TT=False, DN=True, ACC=0)
            else:
                if flag('DN') and not flag('EN'):
                    timer['ACC'], complete = advance_interval(
                        timer['ACC'], elapsed, timer['PRE'], limit=accumulator_limit)
                    timer['DN'] = not complete
                timer.update(EN=False, TT=timer['DN'])
        elif not power:
            timer.update(EN=False, TT=False)
            if op.name == 'TON':
                timer.update(ACC=0, DN=False)
        else:
            if not flag('DN') and flag('EN'):
                timer['ACC'], timer['DN'] = advance_interval(
                    timer['ACC'], elapsed, timer['PRE'], limit=accumulator_limit)
            timer.update(EN=True, TT=not timer['DN'])
        self._store_record_fields(key, parts, obj, timer)
        self.set_instruction_state(identity, self.time_ms)
        return power

    def _counter_record(self,ref,scope,expected=None):
        key,parts,dtype=self.memory.check_writable(ref,scope)
        if dtype not in ('COUNTER','TIMER') or expected is not None and dtype!=expected:
            raise ModelError('A scalar writable '+(expected or 'TIMER or COUNTER')+' record is required')
        obj=self.memory.at(key,parts,mutable=False)
        if not isinstance(obj,dict) or set(obj)!=set(self.project.default(dtype)):
            raise ModelError('Timer/counter operand must select one complete record')
        return key, parts, obj

    def _store_record_fields(self, key, parts, record, updates):
        for field, value in updates.items():
            if value is not record[field]:
                self.memory.store(key, parts + [field], value)

    def _counter_preflight(self,op,scope):
        if op.name not in ('CTU','CTD','RES') or not bit_logic.available(self.project):return False
        previous=self.memory.structural;self.memory.structural=True
        try:
            if op.name=='RES' and self.memory.resolve(op.args[0],scope)[2]=='CONTROL':return False
            self._counter_record(op.args[0],scope,'COUNTER' if op.name!='RES' else None)
            if op.name!='RES' and op.args[1:]!=['?','?']:
                raise ModelError('Use neutral-text ?,? operands; PRE/ACC are taken from tag data')
        finally:self.memory.structural=previous
        return True

    def _counter_execute(self,op,power,scope):
        if op.name not in ('CTU','CTD','RES') or not bit_logic.available(self.project):return None
        if op.name=='RES':
            previous=self.memory.structural;self.memory.structural=True
            try:dtype=self.memory.resolve(op.args[0],scope)[2]
            finally:self.memory.structural=previous
            if dtype=='CONTROL':return None
            key, parts, obj = self._counter_record(op.args[0], scope)
            updates = {name: 0 if name == 'ACC' else False for name in obj if name != 'PRE'}
            self._store_record_fields(key, parts, obj, updates)
            return True
        key, parts, obj = self._counter_record(op.args[0], scope, 'COUNTER')

        def dint(member):
            value = obj[member]
            if type(value) is not int or not -2147483648 <= value <= 2147483647:
                raise ModelError(f'COUNTER.{member} is unknown or outside DINT')
            return value

        edge = 'CU' if op.name == 'CTU' else 'CD'
        if power and type(obj[edge]) is not bool:
            raise ModelError(f'COUNTER.{edge} is unknown or not BOOL')
        updates = {edge: power}
        value = None
        if power and not obj[edge]:
            delta = 1 if op.name == 'CTU' else -1
            value, wrapped = integer_math.step_dint_counter(dint('ACC'), delta)
            if wrapped:
                latch, opposite = ('OV', 'UN') if delta > 0 else ('UN', 'OV')
                if obj[opposite] is True:
                    updates.update(OV=False, UN=False)
                else:
                    updates[latch] = True
            updates['ACC'] = value
        if all(updates.get(flag, obj[flag]) is not True for flag in ('OV', 'UN')):
            preset = dint('PRE')
            updates['DN'] = (dint('ACC') if value is None else value) >= preset
        self._store_record_fields(key, parts, obj, updates)
        return power

    def _reset_ladder_timer(self, name, ref, scope):
        key, parts, record = self._counter_record(ref, scope, 'TIMER')
        updates = dict(EN=False, TT=False)
        if name != 'RTO':
            updates.update(DN=False, ACC=record['PRE'] if name == 'TOF' else 0)
        self._store_record_fields(key, parts, record, updates)

    def _prescan_timer_counter(self, name, ref, scope):
        try:
            if name in ('TON', 'TOF', 'RTO'):
                self._reset_ladder_timer(name, ref, scope)
            else:
                key, parts, record = self._counter_record(ref, scope, 'COUNTER')
                self._store_record_fields(key, parts, record, {'CU' if name == 'CTU' else 'CD': True})
        except (ArrayBoundsError, UnknownValueError):
            # An unavailable record address prevents prescan member writes.
            return

    def _prescan(self):
        dormant = self._program_activation.keys() & self._disabled_programs
        self._prescan_routines(key for key in sorted(self.active)
                              if key not in self.project.fault_handler_routines
                              and self.project.routines[key].program.casefold() not in dormant)

    def _prescan_routines(self, keys):
        for key in keys:
            routine = self.project.routines[key]
            if key != self.project.program_fault_routines.get(routine.program):
                self._prescan_routine(routine,routine.program,0)

    def _prescan_routine(self,routine,scope,depth):
        if scope not in self.memory.frames:
            with self.memory.program_write_context(scope):
                return self._prescan_body(routine, scope, depth)
        return self._prescan_body(routine, scope, depth)

    def _prescan_body(self, routine, scope, depth):
        if routine.kind=='FBD':self.function_blocks.prescan(routine,scope,depth);return
        if routine.kind=='SFC':self.sequential_charts.prescan(routine,scope);return
        if routine.kind=='ST':self.structured.prescan(routine,scope,depth);return
        for rung in routine.rungs:
            for op in operations(rung['nodes']):
                self.budget-=1
                if self.budget<0:raise ModelError('Prescan instruction budget exceeded')
                n,a=op.name,op.args
                def w(member,value):self.memory.write(a[0]+member,value,scope)
                if n in self.project.aois:
                    recover_prescan = self.mode == 'project'
                    try:
                        self.addons.call(op, False, scope, depth+1, prescan=True,
                                         recover_prescan=recover_prescan)
                    except (CallOperandBoundsError, AddOnBodyFault, OmittedPrescanAddress):
                        # Unwind to the outermost AOI and skip it without a user fault handler.
                        if not recover_prescan or scope in self.memory.frames:
                            raise
                elif n in ladder_pid.INSTRUCTIONS:ladder_pid.prescan(self,op,scope)
                elif n in ALARM_MODELS:ALARM_MODELS[n].prescan(self,op,scope)
                elif n == 'ASO':alarm_set.prescan(self,op,scope)
                elif n=='HMIBC':hmi_button.prescan(self,op,scope)
                elif n=='MSG':ladder_message.prescan(self,op,scope)
                elif n in _CONTROL_PRESCAN:
                    # These handlers resolve all CONTROL addresses before changing any fields.
                    try:
                        _CONTROL_PRESCAN[n](self.memory, op, scope)
                    except ArrayBoundsError:
                        if not bit_logic.available(self.project):
                            raise
                elif n=='DTR':data_transition.prescan(self.memory,op,scope)
                elif n == 'OTE' and alarm_operands.is_operand(a[0]):
                    alarm_operands.write(self, a[0], scope, False)
                elif n in bit_logic.PRESCAN_WRITES and bit_logic.available(self.project):
                    bit_logic.prescan(self.memory, op, scope)
                elif n=='OTE':w('',False)
                elif n in ('ONS','OSR','OSF'):
                    w('',n!='OSF')
                    if n!='ONS':self.memory.write(a[1],False,scope)
                elif n in ('TON','TOF','RTO','CTU','CTD') and bit_logic.available(self.project):
                    self._prescan_timer_counter(n, a[0], scope)
                elif n in ('TON','TOF','RTO'):
                    w('.EN',False);w('.TT',False)
                    if n!='RTO':w('.DN',False);w('.ACC',0)
                elif n in ('CTU','CTD'):w('.CU' if n=='CTU' else '.CD',True)

    def fixed_scan_interval(self):
        scheduler=self._task_scheduler
        if scheduler is not None and len(scheduler.tasks)==1 and not scheduler.tasks[0].inhibited:
            return scheduler.periods.get(0)
        return None

    def validate_interval(self, dt):
        if self.blockers: raise ModelError("Execution blocked; inspect the coverage report")
        if not isinstance(dt, int) or not 1 <= dt <= 60000: raise ModelError("Scan interval must be 1..60000 ms")
        if self.mode == "project":
            rate = self.fixed_scan_interval()
            if rate is not None and dt != rate:
                raise ModelError(f"Periodic task requires a {rate} ms scan interval")
            if self._task_scheduler.clock!=self.time_ms:raise ModelError('Task scheduler clock changed; reload the project')
            self._task_scheduler.validate_advance(self.time_ms+dt)

    def prepare_step(self, dt=10):
        if self.module_major_fault:
            raise ModelError('Clear the I/O major fault or reset the project before stepping')
        self.validate_interval(dt)
        if self._initial_prescan_pending:self.enter_run()

    @property
    def wall_clock_state(self):
        return self._wall_clock_pending if self._wall_clock_pending is not None else self.coordinated_clock.utc.state

    def wall_time(self, sample=None):
        return adjusted_microseconds((sample or current_value_microseconds)(), self.wall_clock_state)

    def set_wall_clock(self, requested, *, relative_to_cst=False):
        if self._wall_clock_pending is None:
            raise ModelError('Clock setting requires an active simulation advance')
        if relative_to_cst and (type(requested) is not int or requested < 0):
            raise ModelError('WallClockTime CSTOffset setting requires a nonnegative offset in microseconds')
        elapsed = self.coordinated_clock.microseconds()
        if relative_to_cst and elapsed is not None:
            requested += elapsed
        if type(requested) is not int or not 0 <= requested <= MAX_SET_MICROSECONDS:
            raise ModelError('WallClockTime setting requires resulting UTC microseconds in 1970..2068-12-29')
        raw = current_value_microseconds()
        if elapsed is None or type(raw) is not int or raw < 0:
            raise ModelError('Clock setting requires available host UTC and software coordinated clocks')
        previous = self.wall_clock_state.last_set_cst_us
        if previous is not None and elapsed-previous < SET_INTERVAL_MICROSECONDS:
            raise ModelError('WallClockTime setting requires 15 seconds between accepted updates')
        self._wall_clock_pending = ClockAdjustment(requested-raw, elapsed)

    @contextmanager
    def _track_wall_clock(self, *, rollback=False):
        """Stage UTC changes and retain the surrounding advance's state, if any."""
        previous = self._wall_clock_pending
        if previous is None:
            self._wall_clock_pending = self.coordinated_clock.utc.state
        try:
            yield
        except BaseException:
            rollback = True
            raise
        finally:
            if previous is None and not rollback:
                self.coordinated_clock.utc.state = self._wall_clock_pending
            if previous is None or rollback:
                self._wall_clock_pending = previous

    def step(self, dt=10, *, running=False):
        if self._wall_clock_pending is not None:
            raise ModelError('Nested simulation advances cannot set controller time')
        with self._track_wall_clock():
            return self._step(dt, running=running)

    def queue_module_input_events(self, changed_images):
        io_map = self.project.io_map
        for image in changed_images:
            for index, module in self._module_event_inputs[image]:
                state, _, _ = gsv_configuration._module_connection_state(self, module, io_map.named_module)
                if state == gsv_configuration.MODULE_RUNNING:
                    self._pending_input_events.add(index)

    def receive_consumed_delivery(self, payload):
        if self.mode != 'project' or self.blockers:
            raise ModelError('Consumed delivery requires a runnable whole project')
        key = payload['tag'].casefold()
        self.memory.receive_consumed_tag(key, payload)
        if payload['event_trigger']:
            self._pending_input_events.update(self._consumed_event_inputs.get(key, ()))

    def _step(self, dt=10, *, running=False):
        self.prepare_step(dt)
        alarm_events = deque(maxlen=self.tag_alarms.history.maxlen)
        with (self.memory.track_values() as (before, cells), self.addons.track_bindings(),
              self._track_instruction_history()):
            self._advance(dt, running=running, alarm_events=alarm_events)
        self.tag_alarms.history.extend(alarm_events)
        return self._record_tag_changes(before, cells)

    @contextmanager
    def _track_instruction_history(self, *, rollback=False):
        if self._instruction_history_before is not None:
            raise ModelError('Instruction history tracking is already active')
        self._instruction_history_before = {}
        try:
            yield
        except Exception:
            rollback = True
            raise
        finally:
            before = self._instruction_history_before
            self._instruction_history_before = None
            if rollback:
                self._restore_instruction_history(before)

    def _remember_instruction_state(self, collection, identity):
        before = self._instruction_history_before
        if before is None:
            return
        key = id(collection), identity
        if key not in before:
            # Records are replaced on write, so retaining the original value is sufficient.
            state = (identity in collection if isinstance(collection, set)
                     else collection.get(identity, _NO_INSTRUCTION_STATE))
            before[key] = collection, state

    def set_instruction_record(self, records, identity, state):
        self._remember_instruction_state(records, identity)
        records[identity] = state

    def set_instruction_state(self, identity, state):
        self.set_instruction_record(self.last_timer, identity, state)

    def discard_instruction_state(self, identity):
        self._remember_instruction_state(self.last_timer, identity)
        self.last_timer.pop(identity, None)

    def set_instruction_flag(self, flags, identity, enabled):
        if (identity in flags) == enabled:
            return
        self._remember_instruction_state(flags, identity)
        if enabled:
            flags.add(identity)
        else:
            flags.discard(identity)

    def _restore_instruction_history(self, before):
        for (_, identity), (collection, state) in before.items():
            if isinstance(collection, set):
                if state:
                    collection.add(identity)
                else:
                    collection.discard(identity)
            elif state is _NO_INSTRUCTION_STATE:
                collection.pop(identity, None)
            else:
                collection[identity] = state

    def _advance(self, dt, *, running, alarm_events):
        message_cache = self.memory.message_cache.copy()
        module_modes = self._module_modes.copy()
        previous = self.time_ms, self.memory.first_scan, self.trace
        previous_program_clear = self.last_cleared_program_fault
        end_ms=self.time_ms+dt
        batch=self._task_scheduler.prepare(end_ms) if self._task_scheduler is not None else None
        runs=[(due,self._task_scheduler.tasks[i].name,self._task_scheduler.tasks[i].entries) for due,i in batch.releases] if batch else [(end_ms,None,self.entries)]
        self.trace = []
        self.budget = self.instruction_limit
        timings=dict(self._program_timings)
        task_timings=dict(self._task_scan_timings)
        inhibitions=dict(self._task_scheduler.inhibitions) if batch else None
        watchdog_overrides=dict(self._task_scheduler.watchdog_overrides) if batch else None
        output_update_overrides=dict(self._task_scheduler.output_update_overrides) if batch else None
        completed=[]
        single_timing = self._task_measurements is not None
        if single_timing:task_timings[self._measured_task]=self._task_measurements
        self._timing_advance=TimingAdvance(timings,task_timings)
        self._program_advance=program_control.Advance(set(self._disabled_programs),set(self._program_scanned),
                                                       set(self._activation_prescan_pending),
                                                       self._minor_fault_records.copy(),
                                                       copy.copy(self._minor_fault_log))
        self._immediate_output_advance = {}
        task_outputs = {}
        self._message_advance = self._messages.copy()
        try:
            self._scan_controller_status = controller_status_word(self.controller_mode(running=running))
            # Service at the committed boundary, before any task release in this advance.
            ladder_message.service(self, self._scan_controller_status)
            task_wall_time=self.wall_time() if single_timing else None
            task_start=task_runtime.perf_counter_ns() if single_timing else None
            programs=self._program_advance
            active_outputs = {}
            def run_task(due,task,entries):
                previous_task,previous_first=self._executing_task,self.memory.first_scan
                previous_minor = self.memory.minor_fault
                previous_program = self._executing_program
                self._executing_program = None
                self.time_ms=due;self._executing_task=task
                previous_calls=self.calls.stack;self.calls.stack=[]
                measured_task=task.casefold() if isinstance(task,str) else None
                measure_invocation = not single_timing and measured_task in task_timings
                task_scan_wall=self.wall_time() if measure_invocation else None
                task_scan_start=task_runtime.perf_counter_ns() if measure_invocation else None
                self.memory.minor_fault = False
                try:
                    for entry in entries:
                        name=self.project.routines[entry].program.casefold()
                        if name in programs.disabled:
                            continue
                        if self.mode=='project':self.memory.first_scan=name not in programs.scanned
                        if name in programs.pending_prescan:
                            self._executing_program = None
                            self._prescan_routines(self._program_activation[name])
                            programs.pending_prescan.remove(name)
                        programs.scanned.add(name)
                        if self.mode == 'project':
                            self._executing_program = name
                        with self.memory.program_write_context(name):
                            self.program_connections.begin(name, self, active_outputs)
                            if name in timings:
                                start=perf_counter_ns()
                                self._routine(entry, 0)
                                timings[name]=timings[name].record(perf_counter_ns()-start)
                            else:self._routine(entry, 0)
                            self.program_connections.complete(name, self, active_outputs)
                    if self._event_dispatch is not None:self._event_dispatch.complete_task(task)
                    if (task in self._output_defaults and self._module_connections
                            and not self._task_scheduler.output_update_overrides.get(task, self._output_defaults[task])):
                        for target in self._output_targets:
                            immediate_output.capture(self, target, task_outputs, self.task_outputs, task=task)
                    if task_scan_start is not None:
                        task_timings[measured_task]=task_timings[measured_task].record(task_scan_start,task_runtime.perf_counter_ns(),start_time_us=task_scan_wall)
                finally:
                    self.calls.stack=previous_calls
                    self._executing_task,self.memory.first_scan=previous_task,previous_first
                    self.memory.minor_fault = previous_minor
                    self._executing_program = previous_program
            self._event_dispatch=event_tasks.Dispatch(self,batch,run_task) if batch else None
            alarm_cursor = self.time_ms
            if batch and self._pending_input_events:
                input_due = batch.start + 1
                self._event_dispatch.queue_external_inputs(self._pending_input_events, input_due)
                if not runs or runs[0][0] > input_due:
                    self._event_dispatch.drain(timeout_at=input_due)
            if batch and self.tag_alarms.active_conditions:
                def service_alarms(through):
                    nonlocal alarm_cursor
                    self.tag_alarms.advance_through(alarm_cursor, through,
                                                   self._event_dispatch.drain_timeouts_through, alarm_events)
                    alarm_cursor = through
            else:
                service_alarms = None
            for position,(due,task,entries) in enumerate(runs):
                index=batch.releases[position][1] if batch else None
                if batch:
                    if service_alarms is not None and due-1 > alarm_cursor:service_alarms(due-1)
                    self._event_dispatch.drain_timeouts_through(due-1)
                    self._event_dispatch.drain(batch.priorities[index],timeout_at=due)
                if not batch or not self._task_scheduler.inhibitions[index]:
                    run_task(due,task,entries)
                    if batch:completed.append((due,index))
                if batch:
                    following=batch.releases[position+1] if position+1<len(batch.releases) else None
                    if following is None or following[0]!=due:
                        self._event_dispatch.drain(timeout_at=due)
            if service_alarms is not None:service_alarms(end_ms)
            if batch:self._event_dispatch.drain_timeouts_through(end_ms)
            self.time_ms=end_ms;self._executing_task=None
            measured=(task_timings.pop(self._measured_task).record(task_start,task_runtime.perf_counter_ns(),start_time_us=task_wall_time)
                      if single_timing else None)
            if batch:self._task_scheduler.commit(batch,executed=completed,events=self._event_dispatch.releases,overlaps=self._event_dispatch.overlaps,coalesced=self._event_dispatch.coalesced,event_overlap_counts=self._event_dispatch.overlap_counts,timeout_due=self._event_dispatch.timeout_due,event_timeouts=self._event_dispatch.event_timeouts)
            self._pending_input_events.clear()
            self._program_scanned=programs.scanned
            self._disabled_programs=programs.disabled
            self._activation_prescan_pending=programs.pending_prescan
            self._minor_fault_records=programs.minor_faults
            self._minor_fault_log=programs.fault_log
            self.scan_count += 1
            self.memory.first_scan = False
            self.fault = ""
            self._program_timings=timings
            self._task_measurements=measured
            self._task_scan_timings=task_timings
            if self._event_dispatch is not None:self._task_event_status=self._event_dispatch.status
            self._messages = self._message_advance
            if self._immediate_output_advance:
                self.immediate_outputs = self.immediate_outputs | self._immediate_output_advance
            if task_outputs:
                self.task_outputs = self.task_outputs | task_outputs
        except (ModelError, ArithmeticError, ValueError, TypeError, KeyError, IndexError, OverflowError) as e:
            self.memory.message_cache = message_cache
            self._module_modes = module_modes
            if batch:
                self._task_scheduler.inhibitions=inhibitions
                self._task_scheduler.periods=batch.periods
                self._task_scheduler.priorities=list(batch.priorities)
                self._task_scheduler.watchdog_overrides=watchdog_overrides
                self._task_scheduler.output_update_overrides=output_update_overrides
            self.time_ms, self.memory.first_scan, self.trace = previous
            self._executing_task=None
            self.last_cleared_program_fault = previous_program_clear
            self.fault = str(e) or type(e).__name__
            raise ModelError(f"Scan rolled back: {e}") from e
        finally:
            self.memory.active_direct_outputs.clear()
            self._event_dispatch=None
            self._timing_advance=None
            self._program_advance=None
            self._scan_controller_status=None
            self._immediate_output_advance=None
            self._message_advance=None

    def _record_minor_overflow(self):
        self._record_instruction_minor_fault(ARITHMETIC_OVERFLOW)

    def _record_instruction_minor_fault(self, code):
        if (self._program_advance is not None and self._executing_program is not None
                and self._program_fault is None and not self.addons.prescanning):
            self.memory.minor_fault = True
            self._program_advance.minor_faults[self._executing_program] = MinorFaultRecord(self.wall_time(), code)
            self._program_advance.fault_log.record_instruction_fault()
            return True
        return False

    def _recover_ladder_fault(self, op, scope, error):
        if (scope in self.memory.frames or self.mode != 'project'
                or self._program_advance is None or self._program_fault is not None):
            return None
        program_handler = self.project.program_fault_routines.get(scope)
        controller_handler = self.project.fault_handler_routine
        code = 20
        if op.name in self.project.aois:
            if isinstance(error, AddOnBodyFault):
                code = error.code
            elif not (isinstance(error, CallOperandBoundsError) and error.call is op):
                return None
        elif isinstance(error, (control_operations.NegativeFileCursorError, NegativeTimerValueError)):
            code = _ladder_value_fault_code(op.name, error)
            if code is None:
                return None
        elif isinstance(error, CallOperandBoundsError):
            if op.name not in ('JSR', 'FOR') or error.call is not op:
                return None
        elif op.name not in ARRAY_FAULT_RECOVERY_OPS:
            return None
        if not program_handler and (not controller_handler or not self.project.program_hierarchy.has_no_fault_routine(
                scope, source_sha256=self.project.sha256)):
            return None
        if code == 20 and self.project.controller_configuration.report_minor_overflow is True:
            cause = error
            while cause is not None:
                if isinstance(cause, SubscriptOverflowBoundsError):
                    self.memory.report_minor_overflow()
                    break
                cause = cause.__cause__
        routine = self._executing_routine.key
        fault = {'type':4, 'code':code, 'program':scope, 'routine':routine,
                 'instruction':op.name, 'detail':str(error), 'timestamp_us':self.wall_time()}
        self._program_fault = fault
        handler = program_handler
        profile = 'Program fault routine'
        try:
            if program_handler:
                self._routine(program_handler, 0)
            if not self._handler_clear_requested and controller_handler:
                handler = controller_handler
                profile = 'Controller Fault Handler'
                # The unscheduled handler has its own call stack and no first-scan bit.
                # Both handlers still share the faulting scan's budget and transaction.
                stack, first_scan = self.calls.stack, self.memory.first_scan
                self.calls.stack, self.memory.first_scan = [], False
                try:
                    self._routine(controller_handler, 0)
                finally:
                    self.calls.stack, self.memory.first_scan = stack, first_scan
            cleared = self._handler_clear_requested
        except ModelError as failure:
            raise ModelError(f"Program fault 4/{code} in {routine}: {error}. {profile}: {failure}") from failure
        finally:
            self._program_fault = None
            self._handler_clear_requested = False
        if not cleared:
            raise ModelError(f"Program fault 4/{code} in {routine}: {error}. {profile} completed without clearing the fault")
        fault['handler'] = {'routine':self.project.routines[handler].key, 'status':'cleared'}
        self.last_cleared_program_fault = fault
        return code

    def run_module_fault_handler(self):
        key = self.project.fault_handler_routine
        if not key:
            return
        fault = self.module_major_fault
        result = {'routine': self.project.routines[key].key, 'status': 'completed'}
        fault['timestamp_us'] = self.wall_time()
        fault['handler'] = result
        message_cache = self.memory.message_cache.copy()
        previous_budget, previous_first, previous_trace = self.budget, self.memory.first_scan, self.trace
        previous_minor = self.memory.minor_fault
        self.memory.minor_fault = False
        self.budget = self.instruction_limit
        self.memory.first_scan = False
        self.trace = []
        try:
            with self.memory.track_values() as (before, cells):
                self._routine(key, 0)
                self.trace = (previous_trace + self.trace)[-5000:]
                self._record_tag_changes(before, cells)
        except Exception as error:
            self.memory.message_cache = message_cache
            self.trace = previous_trace
            result.update(status='rolled_back', error=str(error) or type(error).__name__)
        else:
            if self._handler_clear_requested:
                result['status'] = 'cleared'
                self.last_cleared_module_fault = fault
                self.module_major_fault = None
                self.fault = ''
        finally:
            self._handler_clear_requested = False
            self.budget, self.memory.first_scan = previous_budget, previous_first
            self.memory.minor_fault = previous_minor

    def _record_tag_changes(self, before, cells):
        changes = []
        scan, ms = self.scan_count, self.time_ms
        def index_path(path, index):
            return (path[:-1]+f',{index}]') if path.endswith(']') else f'{path}[{index}]'

        def compare(path, old, new):
            if old is None and isinstance(new,(dict,list)):old=unknown_shape(new)
            if isinstance(new, dict):
                for name, value in new.items():
                    previous = old[name]
                    if previous is not value:
                        compare(f"{path}.{name}", previous, value)
            elif isinstance(new, list):
                for i, value in enumerate(new):
                    previous = old[i]
                    if previous is not value:
                        compare(index_path(path, i), previous, value)
            elif old is not new and old != new:
                changes.append({"scan": scan, "ms": ms, "tag": path, "before": old, "after": new})
        def located_cell(name, value, parts):
            order = []
            for part in parts:
                if isinstance(part, int):
                    order.append(part)
                    name = index_path(name, part)
                else:
                    order.append(tuple(value).index(part))
                    name = f'{name}.{part}'
                value = value[part]
            return order, name, value

        for key in sorted(before.keys() | cells.keys(), key=self.memory.value_order.__getitem__):
            tag = self.project.tags[key]
            name, value = tag.key, self.memory.values[key]
            if key in before:
                previous = before[key]
                if (tag.dtype.upper() in PRIMITIVE_ARRAY_TYPES
                        and type(value) is list and type(previous) is list
                        and len(value) == len(previous) and (not value or not isinstance(value[0], list))):
                    changes.extend([
                        {"scan": scan, "ms": ms, "tag": f"{name}[{index}]", "before": old, "after": new}
                        for index, (old, new) in enumerate(zip(previous, value))
                        if old is not new and old != new
                    ])
                else:
                    compare(name, previous, value)
                continue
            entries = [(located_cell(name, value, path), old) for path, old in cells[key].items()]
            for (_, path, new), old in sorted(entries, key=lambda entry: entry[0][0]):
                compare(path, old, new)
        history = changes[:2000]
        history.extend(self.changes[:2000 - len(history)])
        self.changes = history
        return changes

    def _routine(self, key, depth):
        if depth > 32: raise ModelError("JSR nesting limit exceeded")
        routine = self.project.routines[key]
        with self.memory.program_write_context(routine.program):
            self._execute_routine(routine,routine.program,depth)

    def _execute_routine(self,routine,scope,depth,context='',*,check_destination=None):
        if depth>32:raise ModelError('Routine/AOI nesting limit exceeded')
        previous = self._executing_routine
        memory = self.memory
        previous_flags = (memory.rung_carry, memory.rung_negative, memory.rung_zero, memory.rung_overflow)
        self._executing_routine = routine
        memory.rung_carry = None
        memory.rung_negative = memory.rung_zero = memory.rung_overflow = False
        try:
            if routine.kind=='FBD':self.function_blocks.execute(routine,scope,depth,context);return
            if routine.kind=='SFC':self.sequential_charts.execute(routine,scope,depth,context);return
            if routine.kind == 'ST':
                self.structured.execute(routine, scope, depth, context, check_caller=check_destination)
                return
            pc=0;enabled=True;plan=self._mcr_plans.get(routine.key.lower(),{})
            model_math_flags = bit_logic.available(self.project)
            while pc<len(routine.rungs):
                rung_index=pc
                rung=routine.rungs[pc];events=[];power=False;control='';breaking=False
                role=plan.get(pc);forced=role is not None and not enabled
                memory.rung_carry = False if model_math_flags else None
                memory.rung_negative = memory.rung_zero = memory.rung_overflow = False
                try:
                    power = self._sequence(rung["nodes"], True, scope, depth, events,force_false=forced)
                    if role in ('open', 'toggle', 'close') and not power:
                        enabled = not enabled
                    pc+=1
                except JumpRoutine as jump:
                    pc=self.labels[routine.key.lower()][jump.label];control='jump '+jump.label
                except ReturnRoutine:
                    control='return';pc=len(routine.rungs)
                except BreakLoop:
                    control='break';breaking=True
                visit = {"routine":routine.key,"context":context,"number":rung['number'],"rung_index":rung_index,
                         "power":power,"events":events,'control':control,'task':self._executing_task,'release_ms':self.time_ms}
                if plan:visit['mcr_forced_false'] = forced
                if any('recovered_fault' in event for event in events):
                    visit['recovery_source'] = rung['text']
                if any('operand_samples' in event for event in events):
                    visit['operand_source'] = rung['text']
                self.trace.append(visit)
                if len(self.trace)>5000:self.trace=self.trace[-5000:]
                if breaking:raise BreakLoop()
        finally:
            memory.rung_carry, memory.rung_negative, memory.rung_zero, memory.rung_overflow = previous_flags
            self._executing_routine = previous


    def _sequence(self, nodes, power, scope, depth, events, *, force_false=False):
        if force_false:power=False
        for node in nodes:
            if isinstance(node, Branch):
                # All branch paths execute, including de-energized output instructions.
                results = [self._sequence(path, power, scope, depth, events,force_false=force_false) for path in node.paths]
                power = any(results)
            else:
                self.budget -= 1
                if self.budget < 0: raise ModelError("Instruction budget exceeded")
                incoming = False if force_false else power
                event = {'instruction':node.name, 'args':node.args, 'in':incoming}
                try:
                    result=self._op(node,incoming,scope,depth,event=event)
                    power=False if force_false else result
                except (ArrayBoundsError, control_operations.NegativeFileCursorError,
                        NegativeTimerValueError, NullInOutReferenceError, AddOnBodyFault) as error:
                    routine = self._executing_routine
                    operand_fault = (isinstance(error, CallOperandBoundsError) and error.call is node
                                     and node.name in self.project.aois)
                    name = routine.name.casefold()
                    aoi_body = name in ('logic', 'enableinfalse')
                    if self.addons.prescanning:
                        aoi_body = self.addons.prescan_recovery and (aoi_body or name == 'prescan')
                    if scope in self.memory.frames and aoi_body:
                        if isinstance(error, ArrayBoundsError) and (node.name in AOI_ARRAY_FAULT_RECOVERY_OPS or operand_fault):
                            raise AddOnBodyFault(20, f'{routine.key}, {node.name}: {error}') from error
                        if not self.addons.prescanning:
                            value_code = _ladder_value_fault_code(node.name, error)
                            if value_code is not None:
                                detail = f'{node.name}: {error}' if isinstance(error, NullInOutReferenceError) else str(error)
                                raise AddOnBodyFault(value_code, f'{routine.key}, {detail}') from error
                    code = self._recover_ladder_fault(node, scope, error)
                    if code is None:
                        raise
                    power = incoming
                    event['recovered_fault'] = {'type':4,'code':code}
                except ModelError as error:
                    if (isinstance(error, (UnknownArrayIndexError, UnknownBitIndexError))
                            and self.addons.prescan_recovery and scope in self.memory.frames
                            and node.name in _AOI_PRESCAN_OMITTED_INDEX_OPS):
                        raise OmittedPrescanAddress(f'{self._executing_routine.key}, {node.name}: {error}') from error
                    code = string_operations.fault_code(node.name, error)
                    if (string_operations.continues_after_fault(node.name, code)
                            and string_operations.scheduled_ladder_context(self)
                            and self._record_instruction_minor_fault(code)):
                        # These instructions detect the fault before writing the result.
                        power = incoming
                    elif code is not None and comparisons.available(self.project):
                        raise ModelError(f'{node.name}: Type 4 Code {code}: {error}') from error
                    else:
                        raise
                except (JumpRoutine,ReturnRoutine,BreakLoop):
                    event.update(out=incoming,transfer=True)
                    events.append(event)
                    raise
                event['out'] = power
                events.append(event)
        return power

    def _op(self, op, p, scope, depth, *, event=None):
        n, a = op.name, op.args
        if n in self.project.aois:
            routine = self._executing_routine
            recover_prescan = self.addons.prescan_recovery and routine is not None and routine.kind == 'RLL'
            return self.addons.call(op, p, scope, depth+1, recover_prescan=recover_prescan)
        if n in bit_logic.STATUS_COILS and alarm_operands.is_operand(a[0]):
            return alarm_operands.execute_coil(self, n, a[0], scope, p)
        if n == 'MOV' and alarm_operands.is_operand(a[1]):
            if not p:
                return False
            if alarm_operands.is_operand(a[0]):
                dtype, value = alarm_operands.read(self, a[0], scope)
            else:
                dtype = numeric_storage.source_type(self.memory, a[0], scope)
                immediate = numeric_storage.typed_literal(a[0])
                value = immediate[1] if immediate is not None else self.memory.read(a[0], scope)
            value = alarm_operands.write(self, a[1], scope, value, source_type=dtype)
            self.memory.record_math_result(value)
            return True
        if n in ('XIC', 'XIO', 'MOV') and alarm_operands.is_operand(a[0]):
            if not p:
                return False
            source, value = alarm_operands.read(self, a[0], scope)
            if n != 'MOV':
                return value == (n == 'XIC')
            if source == 'STRING':
                capacity = string_operations.string_operand(self.memory, a[1], scope, destination=True)
                numeric_storage.move_string(self.memory, a[1], scope, capacity, text=value)
                return True
            key, parts, dtype = numeric_storage.destination(self.memory, a[1], scope)
            numeric_storage.store_move_result(self.memory, key, parts, dtype, source, value)
            return True
        if n=='MCR':return p
        if n in ladder_pid.INSTRUCTIONS:return ladder_pid.execute(self,op,p,scope)
        if n in ALARM_MODELS:return ALARM_MODELS[n].execute(self,op,p,scope)
        if n == 'ASO':return alarm_set.execute(self,op,scope,power=p)
        if n=='HMIBC':return hmi_button.execute(self,op,scope,enabled=p)
        if n=='DTR':return data_transition.execute(self.memory,op,p,scope)
        if n in file_bit_compare.INSTRUCTIONS:return file_bit_compare.execute(self,op,p,scope)
        if n=='SSV':return system_values.execute_set(self,op,p,scope)
        if n=='MSG':return ladder_message.execute(self,op,p,scope)
        if n=='IOT':
            if p:immediate_output.execute(self,op,scope)
            return p
        if n=='EVENT':return event_tasks.execute(self,op,p,scope)
        if n=='SFP':
            if p:self.sequential_charts.set_pause(op,scope)
            return p
        if n=='SFR':
            if p:self.sequential_charts.request_reset(op,scope)
            return p
        if n in ('UID','UIE'):return event_tasks.execute_interrupt(self,op,p,scope)
        if n=='GSV':
            if p:system_values.execute(self,op,scope)
            return p
        r = lambda i: self.memory.read(a[i], scope)
        w = lambda i, value: self.memory.write(a[i], value, scope)
        if n in bit_transfer.INSTRUCTIONS:return bit_transfer.execute(self.memory,op,p,scope)
        if n in control_operations.INSTRUCTIONS:return control_operations.execute(self.memory,op,p,scope)
        if n in sequencer_operations.INSTRUCTIONS:return sequencer_operations.execute(self.memory,op,p,scope)
        if n in numeric_conversions.INSTRUCTIONS:return numeric_conversions.execute(self.memory,op,p,scope)
        if n in real_math.INSTRUCTIONS:return real_math.execute(self.memory,op,p,scope)
        if n in array_statistics.INSTRUCTIONS:return array_statistics.execute(self.memory,op,p,scope)
        if n in array_sort.INSTRUCTIONS:return array_sort.execute(self.memory,op,p,scope)
        if n in file_search.INSTRUCTIONS:return file_search.execute(self,op,p,scope)
        if n in file_arithmetic.INSTRUCTIONS:return file_arithmetic.execute(self,op,p,scope)
        if n=='RES' and not p:return False
        timer=self._timer_execute(op,p,scope)
        if timer is not None:return timer
        counter=self._counter_execute(op,p,scope)
        if counter is not None:return counter
        if n=='RES' and (control_operations.reset_preflight(self.memory,op,scope) or self.memory.resolve(a[0],scope)[2]=='CONTROL'):
            identity = control_operations.reset(self.memory,a[0],scope)
            self.set_instruction_flag(self._file_incremental, identity, False)
            self.set_instruction_flag(self._file_arithmetic_retry, identity, False)
            return True
        if n in numeric_storage.INSTRUCTIONS and numeric_storage.available(self.project):return numeric_storage.execute(self,op,p,scope)
        if n in bit_logic.INSTRUCTIONS and bit_logic.available(self.project):return bit_logic.execute(self.memory,op,p,scope)
        if n in scalar_math.BITWISE and scalar_math.available(self.project):
            if not p:return False
            return scalar_math.execute_bitwise(self,op,scope)
        extra=self.extensions.execute(op,p,scope)
        if extra is not None:return extra
        if p and n in integer_math.INSTRUCTIONS:
            scalar = n in scalar_math.ARITHMETIC and scalar_math.available(self.project)
            if scalar and scalar_math.time_arithmetic(self, op, scope, execute=True):
                return True
            floating=numeric_storage.floating_math_profile(self.memory,op,scope,radix=True) if scalar else None
            if floating is not None:return scalar_math.execute_floating(self,op,scope,floating)
            narrowing=scalar_math.narrowing_profile(self,op,scope) if scalar else None
            if narrowing is not None:return scalar_math.execute_narrowing(self,op,scope,narrowing)
            radix = integer_math.radix_profile(self,op,scope,arithmetic=True) if scalar else None
            dtype = radix or (scalar_math.arithmetic_profile(self,op,scope) if scalar else integer_math.profile(self,op,scope))
            if dtype in ('REAL', 'LREAL'):return scalar_math.execute_floating(self,op,scope,dtype)
            if dtype is not None:return integer_math.execute(self,op,scope,dtype,radix=bool(radix))
        if n=='LBL':return p
        if n=='JMP':
            if p:raise JumpRoutine(a[0])
            return p
        if n == "XIC": return p and bool(r(0))
        if n == "XIO": return p and not bool(r(0))
        if n in ('XRP', 'XRN'):
            return p and self.addons.reference_present(scope, a[0]) == (n == 'XRP')
        if n == "AFI": return False
        if n == "NOP": return p
        if n == "OTE": w(0, p)
        elif n == "OTL":
            if p: w(0, True)
        elif n == "OTU":
            if p: w(0, False)
        elif n in ("ONS", "OSR", "OSF"):
            old = bool(r(0))
            pulse = bit_logic.edge_pulse(old, p, rising=n != "OSF")
            if n == "ONS":
                w(0, p)
                return pulse
            bit_logic.write_pulse(self.memory, a, p, pulse, scope)
        elif n in INSTRUCTION_RELATIONS:
            return p and INSTRUCTION_RELATIONS[n](r(0), r(1))
        elif n == "LIM":
            lo, test, hi = r(0), r(1), r(2)
            return p and within_limits(lo, test, hi)
        elif n == "MOV":
            if p: w(1, r(0))
        elif n == "CLR":
            if p: w(0, 0)
        elif n in ("NEG", "ABS", "NOT"):
            if p:
                source = r(0)
                value = {"NEG": operator.neg, "ABS": abs, "NOT": operator.invert}[n](source)
                if (self.memory.rung_carry is not None and n in integer_math.SIGNED_UNARY_INSTRUCTIONS
                        and type(source) is int):
                    dtype = self.memory.resolve(a[1], scope)[2]
                    integer_math.write_integer_result(self.memory, op, scope, dtype, (source,), value)
                else:
                    self.memory.write(a[1], value, scope, math_result=True)
        elif n in ("ADD", "SUB", "MUL", "DIV", "MOD", "AND", "OR", "XOR"):
            if p:
                if n in integer_math.OMITTED_SOURCE_INSTRUCTIONS and scalar_math.available(self.project):
                    x, y = integer_math.integer_binary_sources(self.memory, n, a[:2], scope)
                else:
                    x, y = r(0), r(1)
                if n in ("DIV", "MOD") and y == 0:
                    if (scalar_math.available(self.project) and type(x) is int and type(y) is int
                            and not any(time_values.operand_type(self.memory, ref, scope) for ref in a[:2])):
                        from .model import INT_BITS
                        if self.memory.resolve(a[2], scope)[2] in INT_BITS:
                            return integer_math.execute_zero_divisor(self, op, scope, x if n == 'DIV' else 0)
                    raise ModelError(f"{n} divide by zero")
                if n == "MOD":
                    if scalar_math.available(self.project) and (isinstance(x, float) or isinstance(y, float)):
                        value = scalar_math.real_remainder(x, y)
                    else:
                        if not isinstance(x, int) or not isinstance(y, int): raise ModelError("MOD supports integers only")
                        value = binary(n, x, y, integer=True)
                elif n in BITWISE_BINARY:
                    value = BITWISE_BINARY[n](x, y)
                    dtype = self.memory.resolve(a[2], scope)[2]
                    bits = {"SINT": 8, "INT": 16, "DINT": 32}.get(dtype)
                    if bits:
                        value &= (1 << bits) - 1
                        if value >= 1 << (bits - 1): value -= 1 << bits
                else:
                    integer_division = False
                    if n == 'DIV' and type(x) is int and type(y) is int:
                        from .model import INT_BITS
                        integer_division = self.memory.resolve(a[2], scope)[2] in INT_BITS
                    value = binary(n, x, y, integer=integer_division)
                integer_dtype = None
                if (self.memory.rung_carry is not None and n in integer_math.WRAPPING_BINARY_INSTRUCTIONS
                        and type(x) is int and type(y) is int):
                    integer_dtype = self.memory.resolve(a[2], scope)[2]
                if integer_dtype is not None:
                    integer_math.write_integer_result(self.memory, op, scope, integer_dtype, (x, y), value)
                else:
                    self.memory.write(a[2], value, scope, math_result=True)
        elif n in ("TON", "TOF", "RTO"):
            timer = r(0)
            if timer["PRE"] < 0 or timer["ACC"] < 0: raise ModelError(f"{n}: negative PRE/ACC")
            key, parts, _ = self.memory.resolve(a[0], scope)
            identity = (key, tuple(parts))
            elapsed = self.time_ms - self.last_timer.get(identity, self.time_ms)
            self.set_instruction_state(identity, self.time_ms)
            if n == "TOF":
                if p: timer.update(EN=True, TT=False, DN=True, ACC=0)
                else:
                    if timer["EN"]: elapsed = 0
                    timer["EN"] = False
                    if timer["DN"]:
                        timer["ACC"] += elapsed
                        timer["DN"] = timer["ACC"] < timer["PRE"]
                    timer["TT"] = timer["DN"]
            elif not p:
                timer.update(EN=False, TT=False)
                if n == "TON": timer.update(ACC=0, DN=False)
            else:
                if not timer["EN"]: elapsed = 0
                timer["EN"] = True
                if not timer["DN"]:
                    timer["ACC"] += elapsed
                    timer["DN"] = timer["ACC"] >= timer["PRE"]
                timer["TT"] = not timer["DN"]
            if timer["ACC"] > 2147483647: raise ModelError("Timer accumulator overflow")
        elif n in ("CTU", "CTD"):
            counter = r(0)
            edge = "CU" if n == "CTU" else "CD"
            if p and not counter[edge]:
                value = counter["ACC"] + (1 if n == "CTU" else -1)
                if value > 2147483647: counter.update(OV=True); value = -2147483648
                if value < -2147483648: counter.update(UN=True); value = 2147483647
                counter["ACC"] = value
            counter[edge] = p
            counter["DN"] = counter["ACC"] >= counter["PRE"]
        elif n == "RES":
            if p:
                obj = r(0)
                for k in obj:
                    if k != "PRE": obj[k] = 0 if k == "ACC" else False
        elif n=='FOR':
            if p:self.calls.loop(op,scope,depth,event)
        elif n=='BRK':
            if p:self.calls.break_loop()
        elif n == "JSR":
            if p:self.calls.call(op,scope,depth,event)
        elif n=='SBR':
            if p:self.calls.receive(op,scope,event)
        elif n=='RET':
            if p:
                self.calls.returned(op,scope,event)
                raise ReturnRoutine()
        elif n == "TND":
            if p: raise ReturnRoutine()
        elif n == 'EOT':
            if p and self.calls.finish_transition(op,scope,event):
                raise ReturnRoutine()
        else: raise ModelError(f"Unsupported instruction {n}")
        return p

    @property
    def first_scan_pending(self):
        if self._initial_prescan_pending:return True
        if self.blockers:return self.memory.first_scan
        if self.mode=='routine':return self.memory.first_scan
        accounted_for = self._program_scanned | (self._program_activation.keys() & self._disabled_programs)
        return any(self.project.routines[key].program.casefold() not in accounted_for for key in self.entries)

    def program_disable_attributes(self,name,*,source_sha256):
        return program_control.attributes(self,name,source_sha256=source_sha256)

    def task_inhibition_attributes(self,name,*,source_sha256):
        return task_inhibit.attributes(self,name,source_sha256=source_sha256)

    def scheduler_description(self):
        return self._task_scheduler.description() if self._task_scheduler is not None else dict(policy='Isolated routine; task scheduling bypassed' if self.mode=='routine' else 'No executable task schedule; inspect blockers',tasks=[],preemptive=False)

    def report(self):
        return {"application": "LogixLab "+__version__, "controller": self.project.name,
                "revision": self.project.version, "processor": self.project.processor,
                "source_l5x_sha256": self.project.sha256,
                "mode": self.mode, "selected_routine": self.selected,
                "executable": not self.blockers, "blockers": self.blockers,
                "active_routines": sorted(self.active),
                'entry_routines':self.entries,
                'task_schedule':self.scheduler_description(),
                'tag_based_alarms':self.tag_alarms.description(),
                'program_control':program_control.description(self),
                'program_connections':self.program_connections.description(),
                'ladder_loops':self.calls.loop_description(),
                "instructions": dict(sorted(self.project.instruction_counts.items())),
                'structured_text':{'case':st_cases.description(),'constructs':dict(self.project.st_counts),'supported':['assign', '[:=]', 'IF/ELSIF/ELSE','CASE (integer/REAL)','FOR','WHILE','REPEAT','EXIT','supported calls'],
                                   'policy':'Typed structural preflight; integer assignments check the destination range after evaluation. Actual unknown reads, bounds and arithmetic faults roll back the advance.'},
                'integer_execution':integer_math.description(self.project),
                'integer_expression_execution':integer_math.expression_description(),
                'lreal_expression_execution':lreal_expressions.description(self.project),
                'real_expression_execution':lreal_expressions.real_description(self.project),
                'wide_st_execution':wide_st.description(self.project),
                'wide_ladder_expressions':wide_st.ladder_description(self.project),
                'temporal_expressions':time_values.expression_description(self.project),
                'bit_transfer':bit_transfer.description(),
                'bit_logic':bit_logic.description(self.project),
                'numeric_storage':numeric_storage.description(self.project),
                'scalar_math':scalar_math.description(self.project),
                'numeric_copy':numeric_copy.description(self.project),
                'ladder_timers':dict(available=bit_logic.available(self.project),language='RLL',instructions=['TON','TOF','RTO'],
                    operands='Scalar writable TIMER; structural shape/type/permission preflight',
                    selection='True TON/RTO and false TOF check nonnegative DINT PRE/ACC and known DN; EN is consumed only on an active timing interval. Other paths establish or retain fields without reading PRE/ACC.',
                    clock='Deterministic millisecond elapsed-time recurrence and canonical record identity; the first timing call starts the clock without comparing ACC to PRE',
                    overflow='Elapsed accumulation saturates ACC at the positive DINT limit and completes the timing interval',
                    lifecycle='Prescan skips omitted or out-of-bounds indices; TON clears ACC/DN, TOF copies PRE to ACC and clears DN, RTO retains ACC/DN',
                    array_recovery='A cleared Type 4 Code 20 skips a whole-project timer call and preserves its last execution time',
                    value_recovery='A cleared Type 4 Code 34 skips true TON/RTO or false TOF with a negative PRE/ACC and preserves its last execution time',
                    faults='Unknown fields, unrecovered faults, out-of-range values and later faults roll back values and timer history',
                    native_runtime_parity=False),
                'ladder_counters':dict(available=bit_logic.available(self.project),language='RLL',instructions=['CTU','CTD','RES'],
                    counting='A count edge requires DINT ACC; updating DN requires DINT PRE and ACC; retain DN during OV/UN and clear both on opposite wrap',
                    unknowns='False CTU/CTD establish their edge flag without old history; omitted OV/UN are retained and only a known true flag inhibits DN',
                    reset='TIMER/COUNTER RES preserves PRE, establishes zero ACC and false status bits without old field values',
                    selection='Structural preflight; false RES skips live indices; CTU/CTD prescan skips omitted or out-of-bounds indices; normal execution resolves live addresses',
                    array_recovery='A cleared Type 4 Code 20 skips a whole-project count or reset and preserves the addressed records',
                    boundaries='Completed prescan separate from runtime rollback; existing timer recurrence and reset rules apply',
                    native_runtime_parity=False),
                'numeric_fill':numeric_fill.description(self.project),
                'aggregate_fill':numeric_fill.aggregate_description(self.project),
                'aggregate_copy':aggregate_copy.description(self.project),
                'size_truncate':size_truncate.description(self.project),
                'numeric_comparisons':comparisons.description(self.project),
                'function_blocks':fbd_description(),
                'sequential_function_charts':sfc_description(),
                'data_transition':data_transition.description(),
                'file_bit_compare':file_bit_compare.description(),
                'st_timers':st_timers.description(),
                'st_counter':st_counter.description(),
                'st_oneshot':st_oneshot.description(),
                'hmi_button':hmi_button.description(),
                'st_scale':st_scale.description(),
                'st_signal':st_signal.description(),
                'st_rate':st_rate.description(),
                'st_moving':st_moving.description(),
                'st_capture':st_capture.description(),
                'st_filter':st_filter.description(),
                'st_high_pass_filter':st_filter.description('HPF'),
                'st_notch_filter':st_filter.description('NTCH'),
                'st_lead_lag_filter':st_filter.description('LDL2'),
                'st_timed_lead_lag_filter':st_filter.description('LDLG'),
                'st_digital':st_digital.description(),
                'st_accumulate':st_accumulate.description(),
                'st_discrete':st_discrete.description(),
                'st_select':st_select.description(),
                'st_derivative':st_derivative.description(),
                'st_curves':st_curves.description(),
                'ladder_pid':ladder_pid.description(),
                'ladder_alarms':ladder_alarm.description(self.project),
                'ladder_analog_alarms':ladder_analog_alarm.description(self.project),
                'st_pi':st_pi.description(),
                'st_soc':st_pi.second_order_description(),
                'st_split_range':st_split_range.description(),
                'st_position_proportional':st_position_proportional.description(),
                'st_ramp_soak':st_ramp_soak.description(),
                'st_process_alarm':st_process_alarm.description(),
                'st_pide':st_pide.description(),
                'st_imc':st_imc.description(),
                'st_cc':st_cc.description(),
                'st_mmc':st_mmc.description(),
                'st_bit_moves':st_bit_moves.description(),
                'string_operations':string_operations.description(),
                'string_conversions':string_conversions.description(),
                'system_values':system_values.description(),
                'immediate_output':immediate_output.description(),
                'task_scan_timing':dict(tasks_available=len(self._task_scan_timings),
                    tasks={name:dict(last_us=t.last_ns//1000,maximum_us=t.maximum_ns//1000,executions=t.executions,
                                    minimum_interval_us=t.minimum_interval_ns//1000,maximum_interval_us=t.maximum_interval_ns//1000,
                                    start_time_us=t.start_time_us)
                           for name,t in self._task_scan_timings.items()},
                    visibility='Previous successful advance; independent Task invocation measurements',
                    native_protocol_expanded=False,native_runtime_parity=False),
                'event_execution':event_tasks.description(),
                'event_task_status':dict(values=dict(event_status.values(self)),overlap_counts=event_status.overlap_counts(self),**event_status.description()),
                'user_interrupts':event_tasks.interrupt_description(),
                'mcr_execution':mcr.description()|dict(planned_zones=sum(list(plan.values()).count('open') for plan in self._mcr_plans.values())),
                'control_operations':control_operations.description(),
                'sequencer_operations':sequencer_operations.description(),
                'numeric_conversions':numeric_conversions.description(),
                'real_math':real_math.description(),
                'array_statistics':array_statistics.description(),
                'array_sort':array_sort.description(),
                'file_search':file_search.description(),
                'file_arithmetic':file_arithmetic.description(),
                "supported_instructions": sorted(ARITIES),
                'known_add_on_instructions':sorted(self.project.aois),
                'data_only_types':sorted(self.project.data_only_types),
                'add_on_instructions':self.addons.report(),
                'routine_parameters':self.calls.report(),
                'instruction_limit_per_scan':self.instruction_limit,
                "project_routine_issues": {r.key: r.problems for r in self.project.routines.values() if r.problems},
                "limits": ["Custom deterministic software model; native/controller equivalence is unverified",
                           "Standard task releases are deterministic; unmasked qualified EVENT calls dispatch at higher priority, outer UIE releases masked higher-priority work, and deferred work waits for task returns. Simulated module inputs, Consumed tag notifications and Event timeouts share the same scheduler. General CPU timing, Safety and watchdog enforcement remain unmodeled.",
                           "v35 5580 homogeneous integer math uses bounded DINT literals in RLL; ST also accepts matching decimal L/U/UL literals; CPT/CMP retain homogeneous wide operands; MEQ and standalone bitwise operations use separate mixed-integer profiles; arithmetic promotion and native math status remain incomplete",
                           "Routine harness ignores task scheduling and unrelated program prescan",
                           "v35 5580 RLL shifts/FIFO/LIFO accept alias and indirect starts; false/latched calls structurally check starts without consuming indices; selected one-dimensional RLL AOI InOut/local arrays are supported; broader AOI shapes and separate file/sequencer reference expansions remain unqualified",
                           "JSR/SBR/RET use exact counts/types/dimensions and by-value copies; v35 5580 caller elements may be indirect with call-entry address capture; ladder formals/RET select live elements; typed numeric constants retain declared types; overlap is checked at the selected addresses",
                           "JSR/FOR share a 25-level call limit; JSR permits 40 parameters each direction; prescan does not transfer routine parameters; RET in a main routine is blocked",
                           "RLL/ST AOIs support required scalar Input/Output and exact-type InOut bindings; optional parameters use instance members",
                           "Hidden saved AOI locals stay unknown until written; definition defaults are never substituted for saved values",
                           "RLL FAL supports matching exact wide integers and bounded binary64 expressions; FSC shares the bounded wide/mixed integer and binary64 CMP profiles. ALL/numeric/idle-source INC retain modeled progress and rollback",
                           "AOI alias/constant/nullable parameters, JSR/FOR/BRK inside AOIs, general FBD, full postscan, motion, CIP/network, module I/O and safety execution are unsupported",
                           "ST supports a bounded typed subset and reached-statement calls; FOR bounds/step must remain unchanged by its body; dynamic counter references are blocked",
                           "ST [:=] clears during prescan; ordinary assignments retain imported values until executed; native runtime equivalence is unverified",
                           "COP/CPS byte regions use the v35 5580 model. Ladder includes whole numeric UDTs and STRING operands; logical record copies require matching types",
                           "FLL has a v35 5580 numeric profile with integer bit truncation and representable REAL conversion; aggregate zero fills retain their separate contract",
                           "CPT uses a bounded expression grammar and float32 REAL operations; native arithmetic equivalence is unverified",
                           "CMP supports typed numeric/BOOL/string comparisons and eager logical evaluation; unknowns/faults cannot hide behind logical operands",
                           "MEQ mixes declared integer patterns with bounded plain or typed immediates for v35 5580; homogeneous LINT compatibility is retained; native parity is unqualified",
                           "GSV supports Controller audit values, v35 5580 Task/Controller settings, Program/Routine names and ControllerDevice identity with typed destinations; SSV supports Module Mode, qualified Task InhibitTask, DisableUpdateOutputs, Watchdog settings, Periodic/Event Rate, Priority, Status and OverlapCount, Event EnableTimeOut, Program/Task LastScanTime/MaxScanTime and Task StartTime/interval resets, and Program DisableFlag; broader system attributes remain unqualified",
                           "Strings preserve LEN and backing SINT DATA; selected ladder faults report Type 4 Code 51, 52, 53 or 56 and roll back the advance",
                           "Arithmetic overflow/divide faults stop and roll back; controller fault/status semantics differ",
                           "No online connection or download; source files are never saved by the engine"]}
