# Emulation coverage and remaining work

Core execution includes bounded RLL and Structured Text, multi-sheet FBD
signals and SFC charts with stored actions.
Development prioritizes **runnable core coverage across ladder, ST, FBD and SFC**.
Language breadth and mixed-language execution come before detailed edge cases.
Studio 5000 compatibility expansion follows the emulation foundations.

This inventory separates parsing/storage, execution, protocol access and native
engineering acceptance. A visible tag, exported structure, empty discovery
catalog or successful SDK transfer does not establish instruction execution.
An implemented mnemonic does not establish every operand form or scan mode.

The initial compatibility target remains Standard Logix v35, currently with an
L85E identity profile. Instruction and type availability must be qualified by
controller family, firmware and language. Specialized process, Safety and newer
firmware features are separate profiles, not implicit L85E capabilities.

## Current status

| Area | Current implementation | Remaining |
| --- | --- | --- |
| FBD bitwise records | [AND/OR/XOR/NOT/MEQ/MVMT](fbd-bitwise.md), signed DINT patterns, masked BOOL comparison and explicit-target merging | Other record operations/forms/types and native flags/lifecycle/layout/transfer qualification; existing ST MVMT calls are listed separately below |
| FBD comparison records | [EQU/NEQ/GRT/GEQ/LES/LEQ/LIM](fbd-comparisons.md), REAL comparisons including NaN and signed infinity, inclusive/reversed limits, BOOL outputs and retained prescan values | Other types/forms, packed layouts and native lifecycle/transfer parity |
| ST/FBD target bit moves | [BTDT/MVMT](target-bit-moves.md), DINT fields/masks, dynamic positions, explicit Target, enable/prescan and transactional calls | Other types/forms, native source-excess/flags/fault/lifecycle/postscan/layout/transfer qualification |
| FBD conversion records | [TRN/TOD/FRD](fbd-conversions.md), REAL-to-DINT truncation, DINT BCD roundtrips and shared ladder calculations | Other record types/forms and native saturation/overflow/flags/fault/lifecycle/layout/transfer qualification |
| FBD math records | [Basic arithmetic](fbd-arithmetic.md) plus [SQR/LN/LOG/XPY/DEG/RAD/trig](fbd-advanced-math.md), 19 finite REAL Block forms over two records, prescan retention and transactional failures | Other math/forms/types, native precision/flags, minor-fault/domain/nonfinite/overflow/layout/lifecycle parity |
| FBD Boolean records | [BAND/BOR/BNOT/BXOR](fbd-boolean.md), strict BOOL inputs, known-value requirements and four logical types, with [tagless equivalents](function-blocks.md#tagless-logic-function-lab) | Native initialization/layout/lifecycle/fault parity |
| Function blocks | [Multi-sheet signal graphs](function-blocks.md), 90 blocks, typed wires, named connectors, feedback into blocks and functions, enables and rollback | Other blocks/functions, additional feedback endpoints, AOIs, native ordering/layout/lifecycle/status/fault and transfer/edit parity |
| Ladder (RLL) | 118 built-in dispatch entries, branches, bounded calls, [FOR/BRK loops](ladder-loops.md), [paired MCR zones](master-control.md), traces and prescan | Additional instructions, operand forms, full scan/status/fault semantics |
| Ladder fault handling | [Program and Controller handlers](controller-handlers.md) for modeled Code 20 array faults, Code 21 file cursors, Code 34 timer values and Code 95 null InOut accesses by MOV/CLR, bit instructions, comparisons, scalar calculations, COP/CPS, FLL, SIZE, timers, counters, resets, shifts, queues, sequencers, masked moves, numeric conversions, string operations, GSV/SSV, AVE/STD, SRT, FAL/FSC, FBC/DDT/DTR, PID, ALMD/ALMA and MSG, including nested ladder AOIs; bounded AOI parameter, EnableInFalse and prescan recovery; [Codes 51, 52, 53 and 56 for qualified string instructions in scheduled ladder, including AOIs](string-operations.md#ladder-capacity-diagnostics); [S:MINOR for reported subscript arithmetic overflow](controller-handlers.md#recover-an-array-subscript-overflow) [named or THIS ladder GSV and zero Type/Code SSV for MinorFaultRecord, including Codes 6 and 7 for short runtime sources and destinations](controller-handlers.md#read-modeled-program-minor-faults) and [controller FaultLog minor bits and count](controller-handlers.md#read-and-reset-the-controller-minor-fault-summary) | Other fault codes and operand states, general Program record writes, native timing and fault effects, and broader language coverage |
| User interrupt control | [UID/UIE](interrupt-control.md), balanced task-local nesting in RLL/ST, queued EVENT requests, outer-UIE priority drain, called routines and transactional guards | Native unmatched/persistent-state behavior, CPU/Periodic preemption, latency, watchdog/fault/Safety/AOI/harness and other profiles remain separate |
| Event tasks | [Ladder/ST EVENT dispatch](event-tasks.md), [simulated module input changes](event-tasks.md#simulated-module-input-changes), [Consumed Tag notifications](event-tasks.md#consumed-tag-notifications), [configured and runtime timeouts](event-tasks.md#runtime-timeout-settings), priority ordering, first scans, active/pending diagnostics, [ST FOR calls and subroutines](event-tasks.md#structured-text-for-loops) and transactional rollback | Native time slicing and pending-duplicate semantics, hardware triggers, CPU/status/fault parity |
| Program DisableFlag | [Runtime Program control](program-disable.md) in ladder/ST, named/THIS, SINT write, SINT/DINT readback including [caller AOIs](program-disable.md#readback-inside-aois), independent first scans, activation of imported disabled targets, enabled default for ordinary omissions, and rollback | Other Program kinds and native write/lifecycle parity |
| Event task inhibition | [Named/THIS InhibitTask](event-task-inhibition.md), live new/pending request checks, active-body completion, explicit Event configuration and atomic rollback | Other Event sources/Safety/AOI/harness control, native abort/resume/cancellation/status/lifecycle parity |
| Event overlap count | [Live GSV/SSV counter](event-overlap-count.md), named/THIS exact DINT reads and zero resets, independent Status, current instruction order, [AOI reads](current-instance-gsv.md#aoi-task-diagnostics) and rollback | Safety/other Event/harness profiles, AOI setters, native overflow/protocol/status/lifecycle parity |
| Event task status | [GSV/SSV Status](event-task-status.md), live accepted-request, configured timeout and active-overlap bits, named and Event THIS contexts, [AOI reads](current-instance-gsv.md#aoi-task-diagnostics), exact DINT replacements, lazy operands and rollback | Other status bits, external events, Continuous/Safety status setters, AOI setters, harness contexts, native protocol/status/fault/lifecycle parity |
| Periodic task diagnostics | [Named/THIS Status and OverlapCount](task-scheduling.md#periodic-task-diagnostics), exact DINT reads and zero resets in ladder and ST for serial releases | Execution duration, preemption, real overlap detection and native status behavior |
| Task start/interval GSV and SSV | [StartTime/MinimumInterval/MaximumInterval](task-start-gsv.md), named/THIS ladder/ST, prior committed host UTC starts/monotonic intervals, complete DINT pairs, StartTime DT/LINT and scalar TIME or paired TIME32 intervals, [caller AOI reads](current-instance-gsv.md#aoi-timing-reads), independent zero resets of StartTime and both interval extrema with rollback | Nonzero StartTime/interval setters, Safety/other Event/AOI/harness profiles, simulated-rate and native clock/visibility/lifecycle parity |
| Scan-time GSV and SSV | [Program/Task LastScanTime/MaxScanTime](scan-time-gsv.md), interpreter microseconds, DINT/TIME32 reads and independent known-zero LastScanTime/MaxScanTime resets, lazy full writes, typed AOI reads and ST FOR effects | [THIS](current-instance-gsv.md) supports ordinary scheduled contexts and caller AOI reads; whole-Task last/max metrics support eligible Continuous/Periodic and instruction-only Event tasks independently; AOI setters, harnesses, other fields and profiles, and native timing/visibility/status/lifecycle parity remain separate |
| Controller UTC setting | [SSV current value and calendars](wall-clock-set.md) and [CSTOffset](wall-clock-set.md#coordinated-system-time-offset), typed scalar and word-pair sources or seven DINT array/user-record calendar fields, transactional UTC adjustment, monotonic update interval, coherent GSV/CIP/MSG/alarm timestamps, application-lifetime state and explicit host-UTC reset | Other setters, non-UTC LocalDateTime, timezone/DST, built-in DATETIMESTRUCT layout, persistent hardware time, PTP and native fault/lifecycle parity |
| TimeSynchronize GSV | [Software UTC microsecond/nanosecond counters](wall-clock-gsv.md#timesynchronize-clock-reads), DT/LINT/two-DINT microseconds, LDT/LINT nanoseconds, pending clock adjustment, lazy selection, AOIs/ST and rollback; [configured enable/priorities and software synchronization/port status](gsv-configuration.md#timesynchronize-status-and-settings) | Other TimeSynchronize attributes/setters, PTP, native clock/precision/fault/lifecycle parity |
| Wall-clock GSV | [CurrentValue/DateTime/qualified LocalDateTime](wall-clock-gsv.md), host UTC microseconds, DT/LINT/two-DINT counters, seven-DINT calendars in arrays or [declared records](wall-clock-gsv.md#calendar-records), lazy full writes, AOIs, complete ST FOR effects and [software CST/UTC offset](wall-clock-gsv.md#coordinated-system-time), plus [ApplyDST and DSTAdjustment](wall-clock-gsv.md#daylight-saving-policy-reads) | Other clock setters, built-in DATETIMESTRUCT layout, non-UTC/DST, CST status and chassis synchronization, native sampling/interruption/status/layout/lifecycle parity remain separate |
| System values | [Task/Controller GSV settings](gsv-configuration.md), [Controller source flags](gsv-configuration.md#controller-source-flags), [controller-only Module status](gsv-configuration.md#controller-only-module-status), [aggregate Module LEDStatus](gsv-configuration.md#simulated-module-ledstatus), [named Module Mode GSV/SSV and EntryStatus](gsv-configuration.md#named-module-status), [simulated module diagnostics](gsv-configuration.md#simulated-module-connection), [backplane Module Path](gsv-configuration.md#module-backplane-path), [IPv4 Module Path](gsv-configuration.md#module-ethernet-path), [remote chassis Module Path](gsv-configuration.md#remote-controllogix-backplane-path), [Program/Routine Name and Task Instance](gsv-configuration.md#object-identity-reads) including AOI Routine and caller Program/Task names, [named/THIS AOI definition metadata and exported signature reads](gsv-configuration.md#aoi-definition-reads), [ControllerDevice identity and mode status](gsv-configuration.md#controller-device-identity), [Task THIS in Programs and AOIs](current-instance-gsv.md), structural/lazy scalar/string destinations, [byte-array Code 7 faults for DeviceName and Module Path](gsv-configuration.md#short-array-destinations), and complete conservative ST FOR effects, existing Controller audit values, [SSV task inhibition](task-inhibition.md), [Periodic Rate](gsv-configuration.md#changing-a-periodic-task-rate), [Event Rate/EnableTimeOut](event-tasks.md#runtime-timeout-settings), [Periodic/Event Priority](gsv-configuration.md#changing-a-task-priority) and [Watchdog settings](gsv-configuration.md#changing-a-task-watchdog) | Watchdog expiration, sub-millisecond periods, broader system attributes and native execution parity |
| String operand selection | [Structural/lazy string preflight](string-operations.md#operand-selection) for 11 calls, six string relations and string-bearing CMP, plus [grouped DINT Start and Quantity immediates](string-operations.md#grouped-radix-positions-and-quantities) and [literals, early comparison results and oversized LEN diagnostics in the six standalone relations](string-operations.md#ladder-string-comparison-literals); unknown full writes, [DELETE retained-window reads](string-operations.md#delete-retained-windows), [FIND results from partially exported source or search strings](string-operations.md#find-search-suffixes), preserved unused bytes, aliases/UDTs/AOIs, [ladder CONCAT clipping and fault codes 51, 52, 53 and 56](string-operations.md#ladder-capacity-diagnostics) and whole-advance rollback | New algorithms, broader types/encoding, other profiles and native status/fault/lifecycle parity |
| S-curve | [ST/FBD SCRV](s-curve.md), sampled jerk and linear ramps, signed and magnitude direction, holds and diagnostics | Native numerical, timing and lifecycle parity |
| Pulse multiplier | [ST/FBD PMUL](pulse-multiplier.md), signed rollover, fixed-point scaling, carry and diagnostics | Native overflow, mode transitions and packing parity |
| Discrete device | [ST/FBD D2SD and D3SD](discrete-device.md), commands, entry permissives, feedback timing, alarm latch, Hand and Override, and three-state output mapping | Native lifecycle, timing and packing parity |
| Digital alarms | [ALMD in ladder, ST and FBD](ladder-alarm.md#structured-text-and-function-block-diagram), scalar Alarm-format records, minimum duration, both polarities, latch/reset, acknowledgment, enable/disable, suppression, timed shelving, UTC or program timestamps, severity and input-quality diagnostics, ladder AOI InOut | Native layouts and alarm services |
| Analog alarms | [ALMA in ladder, ST and FBD](ladder-alarm.md#structured-text-and-function-block-diagram), scalar Alarm-format records, four level thresholds, directional duration with false-rung restart, deadband, positive and negative rate of change, acknowledgment, suppression, per-condition timed shelving, UTC timestamps, enable/disable, diagnostics and ladder AOI InOut | Native alarm services |
| Tag-based alarms | [Discrete, level, deviation, and rate-of-change conditions from L5X](tag-based-alarms.md), [inherited alarms on UDT and AOI tags, arrays and nested records](tag-based-alarms.md#inherited-definitions), periodic sampling, latching, [timed shelving](tag-based-alarms.md#timed-shelving), [ASO and individual program commands](tag-based-alarms.md#command-an-individual-alarm), [simple ST/SFC expressions](tag-based-alarms.md#use-alarms-in-expressions), [FBD input and output references](tag-based-alarms.md#wire-alarms-in-function-block-diagram), [LINT timestamps](tag-based-alarms.md#read-alarm-timestamps), and [live limit, deadband and delay settings](tag-based-alarms.md#tune-an-alarm-from-logic) | Additional writable attributes, more operand consumers, native event delivery |
| String conversions | [LOWER/UPPER and STOR/RTOS](string-conversions.md) in RLL/ST, ASCII byte handling, first-group decimal/float32 exchange and [same-rung status for successful STOD/STOR](string-conversions.md#ladder-math-status) | Native RTOS formatting, STOR delimiter/no-digit edge parity, wider types, expression operands and native status lifetime/fault behavior |
| Wide integer files | [Exact FAL/FSC](integer-files.md), matching LINT/unsigned FAL expressions and existing wide/mixed CMP searches across ALL/numeric/INC from idle or completed sources; qualified AOI bindings and rollback, and binary64 [FAL](file-arithmetic.md#binary64-expressions) and [FSC](file-search.md#binary64-searches) | Other promotions/functions and native precision/status/cursor/fault/lifecycle/layout parity remain separate |
| File arithmetic | [FAL ALL/numeric modes](file-arithmetic.md) and [INC with saved-state resume](file-incremental.md), indexed transforms, scalar accumulation, sequential writes, [REAL calculation/result-store overflow and retry](file-arithmetic.md#real-overflow-and-retry) and [RLL AOI forms](aoi-file-operations.md) | Other saved partial INC states, mixed CONTROL consumers, broader AOI lifecycle/schema and expressions/types and native cursor/overflow/status/partial-fault parity |
| File search | [FSC ALL/numeric modes](file-search.md), [integer searches with omitted operands](file-search.md#integer-searches-with-omitted-operands), [floating searches with omitted integers](file-search.md#floating-searches-with-omitted-integers) and [INC with saved-state resume](file-incremental.md), comparisons, match/inhibit/resume, false-rung numeric continuation and [RLL AOI forms](aoi-file-operations.md) | Other saved partial INC states, mixed CONTROL consumers, broader AOI lifecycle/schema and expressions/types and native cursor/status/fault parity |
| File sorting | [SRT in ladder/ST](array-sort.md), exact numeric ordering in one selected dimension, singleton sorts with an omitted element, ST call transitions and [alias/indirect/AOI references](sort-references.md) | Native internal POS cursor, partial states/faults, wider types, broader lifecycle and conservative FOR effects |
| Array statistics | [AVE and sample STD](array-statistics.md), one selected dimension in 1D/2D/3D numeric arrays, REAL sample deviation with modeled [arithmetic](array-statistics.md#std-arithmetic-overflow) and [selected-dimension range](array-statistics.md#std-range-overruns) error latches and narrow numeric averages with [AVE error latches](array-statistics.md#ave-error-latches), CONTROL transitions and [alias/indirect/AOI references](statistics-references.md) | Partial POS/resume, broader types/lifecycle and native precision/fault/status behavior |
| Common ladder math | [Twelve math forms](math-operations.md), structural dynamic-index preflight, false/prescan operand skips, full unknown-result writes, SINT/INT/DINT/REAL results and [REAL math with LINT/unsigned results](real-destination-math.md#wide-and-unsigned-integer-results), nearest-even conversion, range rollback, [inverse-trig domains and exceptional values](math-operations.md#inverse-trigonometry-at-the-domain-limits), absolute-value square roots in ladder/CPT/ST, [binary64 calculation with REAL/integer results](lreal-math-literals.md#real-and-integer-results), [exact wide integer SQR/XPY](math-operations.md#wide-integer-roots-and-powers) and [integer XPY with an omitted operand](math-operations.md#integer-xpy-with-an-omitted-operand) | Other mixed numeric forms, native precision/math-status/nonfinite/overflow behavior and broader controller profiles |
| BCD/byte-order conversions | [8/16/32/64-bit signed/unsigned packed BCD, all-eight-integer FRD/TOD pairs and INT/DINT SWPB](numeric-conversions.md), decimal and [radix L/U/UL conversion sources](numeric-conversions.md#typed-radix-bcd-sources), structural dynamic-index preflight, false/prescan skips, full unknown-result writes, [documented ladder TOD saturation, DINT-range FRD narrowing and ladder BCD status](numeric-conversions.md#ladder-saturation-and-status), and ST SWPB calls | Intermediate byte/word TOD and remaining FRD overflow effects, other BCD expression consumers/types, broader FBD forms and native fault/flag qualification |
| Bit diagnostics | [DINT RLL FBC/DDT](file-bit-compare.md), all/one-mismatch modes, bit-offset results, wrapped result lists, selective reference updates and [alias/indirect/AOI references](bit-diagnostic-references.md) | Broader AOI shapes/profiles and native sampling/cursor/status/fault parity |
| Data transition | [DINT RLL DTR](data-transition.md), grouped DINT radix sources/masks, masked comparison, true/false reference updates, full-mask omitted source handling, lexical prescan and existing AOI bindings | Other controller profiles and native operand/status/fault parity |
| Scalar arithmetic/bitwise selection | [Eleven common operations](scalar-math.md), structural preflight, false/prescan skips, full unknown destination writes, all-eight-integer bitwise tag combinations with zero extension/result widths, widening integer-tag/constant arithmetic, [integer MUL with an omitted factor](scalar-math.md#integer-mul-with-an-omitted-factor), [integer SUB and MOD with omitted values](scalar-math.md#integer-sub-and-mod-with-omitted-values), [NaN and infinity propagation](scalar-math.md#arithmetic-on-nan-and-infinity), [exceptional MOD operands](scalar-math.md#nan-and-infinity-in-mod), REAL calculation with LINT/unsigned results and existing AOI/wide rules | Remaining integer-only arithmetic promotion, mixed-wide/typed bitwise immediates, floating-point bitwise, native precision/status/fault/lifecycle/layout and broader profiles |
| Signed DINT radix operands | [Full unsuffixed binary/octal/hexadecimal words](typed-integer-operands.md#unsuffixed-dint-radix-words) in ladder arithmetic and direct ordering/LIM, exact signed values, aliases/AOIs, scoped viewer values and rollback | Other consumer/floating profiles and native numerical/status/fault/lifecycle parity |
| MOV/CLR | [Scalar storage](numeric-storage.md), all ten numeric types, [NaN and infinity moves](numeric-storage.md#nan-and-infinity) to floating and signed integer destinations, [time/date](time-date-storage.md), [omitted time/date moves](time-date-storage.md#ladder-mov-with-an-omitted-source) and [ladder string MOV](string-operations.md#ladder-string-mov) with tag/literal sources and capacity clipping | String CLR, non-string aggregate moves, broader conversions and native overflow/status/fault/lifecycle qualification |
| Contacts/coils/one-shots | [XIC/XIO/OTE/OTL/OTU/ONS/OSR/OSF](bit-logic.md), structural preflight, full BOOL establishment, lazy contacts/latches, state-dependent one-shot reads, rung-local [S:C](scalar-math.md#carry-after-integer-add-and-sub), [S:N/S:Z](scalar-math.md#zero-and-negative-results) and [S:V](scalar-math.md#overflow-status), prescan and AOI rollback | Packed writes require known backing integers. Native BOOL layout, fault records, postscan, lifecycle and broader profiles remain open. |
| Indirect FOR operands | [Runtime-selected loop elements](ladder-loops.md#runtime-selected-operands), structural/lazy preflight, retained index cell, live bound selection, aliases and advance rollback | Native sampling, overflow/status/lifecycle parity, wider types, AOI/ST FOR instruction forms and other profiles remain separate |
| Indirect routine arguments | [JSR caller elements](indirect-routine-calls.md), structural/lazy caller indices, call-entry input/return address capture, copied primitive/record values, [decimal/radix typed numeric constants](indirect-routine-calls.md#typed-numeric-constants), aliases, [packed BOOL parameters](indirect-routine-calls.md#packed-bool-parameters), [time/date tags and literals](indirect-routine-calls.md#time-and-date-tags) and advance rollback, with [indexed ST SBR and RET](indirect-routine-calls.md#indexed-structured-text-sbr-and-ret) | dynamic subarray arguments, conservative overlap forms, AOI calls and native sampling/fault/lifecycle/layout parity remain separate |
| Statistics operand selection | [AVE/STD result references](statistics-operands.md), structural/lazy indices, unknown full REAL/integer outputs, latched retention/rearm, aliases and AOI/runtime rollback | Actual CONTROL/prescan and existing flag/LEN/POS reads remain required; calculations, partial POS, broader forms/types and native precision/status/fault/lifecycle/layout parity remain separate |
| Sequencer operand selection | [SQI/SQO/SQL structural preflight](sequencer-operands.md), [grouped DINT radix masks and sources](sequencer-operations.md), dormant masks/payloads, zero-mask skips after table checks, held live-data updates, omitted SQL payloads and full-mask SQO outputs, [determinate SQI results with omitted data](sequencer-sources.md#partially-exported-sqi-inputs), and AOI/runtime rollback | Actual CONTROL addresses and SQO/SQL prescan remain required; broader forms/types, native invalid-state/flags/fault/lifecycle/layout parity remain separate |
| Numeric queue conversions | [FFL/FFU/LFL/LFU](queue-conversions.md), all SINT/INT/DINT/REAL payload/array pairings, grouped DINT load sources, low-bit narrowing, sign extension, float32 rounding, lazy edges and AOI/advance rollback | Wide/unsigned/LREAL types, native overflow/status/fault/layout/lifecycle parity and other profiles remain separate |
| CONTROL operand selection | [Shift/queue payloads and CONTROL RES](control-operands.md), structural preflight, path-dependent live indices, [omitted integer queue payloads](queue-conversions.md#selection-and-failures), unknown full resets, canonical incremental-progress clearing and AOI/runtime rollback | Actual shift/queue prescan/control-state reads remain required; algorithms, broader consumers/profiles and native layout/lifecycle/status/fault parity remain separate |
| Matching aggregate copies | [COP/CPS basic records/strings/UDTs with LREAL/time fields](aggregate-copies.md) and [PID records](aggregate-copies.md#pid-records), structural/lazy references, complete unknown copies, [clipped logical windows](clipped-aggregates.md), [nested ladder byte spans](aggregate-copies.md#ladder-copies-starting-at-nested-records) with byte propagation through overlapping fields, padding and distinct AOI bindings, independent storage and bounded work; existing ST calls protect complete FOR effects | Other operational/AOI aggregate schemas and packed layouts, private histories and native synchronization/fault/lifecycle parity |
| Aggregate fills | [Declared-schema FLL](aggregate-fill.md) for basic timer/counter/control/string, [PID](aggregate-fill.md#pid-zero-fills) and nested UDT records; [whole aligned UDT patterns](aggregate-fill.md#aligned-numeric-record-patterns) including [time and date fields](aggregate-fill.md#whole-udts-with-time-and-date-fields), [nested starts within the base tag](aggregate-fill.md#starting-at-a-nested-record), omitted values, lazy operands, [clipped logical windows](clipped-aggregates.md), ST FOR effects and AOI/advance rollback | Other record layouts and wider source patterns, nonzero PID and other operational/AOI aggregates, packed layouts, private histories and native fault/lifecycle parity |
| Numeric copy selection | [COP/CPS structural preflight](numeric-copies.md#operand-selection), dormant lengths/indices, grouped DINT lengths, existing byte transfers, unknown full writes and AOI/advance rollback | Aggregate/BOOL/string layouts, broader lengths/profiles, native synchronization/status/fault/partial effects |
| Numeric calculation selection | [CPT/CMP structural preflight](integer-expressions.md#operand-selection), lazy numeric values/indices, full unknown CPT writes, [fixed integer CPT/CMP/FAL/FSC arithmetic and bitwise results with omitted operands](integer-expressions.md#integer-arithmetic-with-omitted-operands), eager CMP operands, [bounded mixed integer arithmetic](ladder-wide-expressions.md#mixed-integer-arithmetic), [mixed integer FAL](integer-files.md#mixed-integer-fal), [matching typed constants](ladder-wide-expressions.md#matching-typed-constants) and [typed radix forms](ladder-wide-expressions.md#typed-radix-expressions) and transaction/AOI recovery | Other arithmetic intermediates, broader syntax/promotion, string/file/index consumers and native status/fault/lifecycle parity |
| Numeric ladder comparisons | [EQU/NEQ/LES/LEQ/GRT/GEQ/LIM/MEQ](numeric-comparisons.md), [NaN/infinity in direct comparisons and CMP relations, with ISNAN/ISINF](numeric-comparisons.md#nan-and-infinity), direct relations and LIM with known NaN or a [promoted omitted integer range](numeric-comparisons.md#mixed-floating-comparisons-with-omitted-integers), [REAL promotion](mixed-real-comparisons.md), structural preflight, false/prescan operand skips, mixed integer MEQ with read-only tags and bounded plain or typed immediates, [floating CMP with omitted operands](lreal-expressions.md#floating-cmp-with-omitted-operands), [mixed integer CMP with Boolean composition](ladder-wide-expressions.md#mixed-integer-cmp) and AOI rollback | Mixed CMP arithmetic, complete numeric promotion matrix, broader profiles and native status/fault/lifecycle qualification |
| SIZE/TRN | [Array size and truncation](size-truncate.md), selected arrays/string DATA and direct scalar string capacity, metadata-only size reads, lazy references, REAL SIZE results and [REAL/LREAL TRN](lreal-truncate.md) with signed zero, NaN/infinity, floating L/l constants and integer/REAL/LREAL destinations | Native verification of direct string SIZE, wider SIZE results, native numerical/status/fault/lifecycle and broader profiles; dynamic dimension tags remain a software extension |
| Clipped numeric fills | [FLL logical windows](clipped-fills.md) and [ladder base-tag spans](clipped-fills.md#packed-fields-in-ladder-member-fills) through numeric members, packed flags, strings, basic instruction records and [time and date fields](clipped-fills.md#time-and-date-fields-in-ladder-member-fills), captured inputs, lazy references, AOI rollback and conservative ST FOR effects | Other layouts, wide operands, overflow/status/partial-effect/lifecycle parity and native ST availability remain separate |
| Typed bitwise operands | [AND/OR/XOR/NOT/MEQ](typed-bitwise-operands.md), decimal and [radix L/U/UL masks](typed-bitwise-operands.md#typed-radix-masks), declared-width zero extension, mixed integer tags/legacy patterns and complete result writes | BOOL, MEQ floating operands, unsigned inputs to floating results, MVM/BTD/other consumers and native status/fault/lifecycle parity remain separate |
| Typed integer operands | [Seven arithmetic forms and seven comparisons](typed-integer-operands.md), decimal and [typed radix L/U/UL constants](typed-integer-operands.md#typed-radix-integer-operands), range-preserving result/common types, exact division/remainder/order and atomic recovery | Narrowing, invented common types, floating typed-radix mixes/remaining consumers and native status/fault/lifecycle parity remain separate |
| Typed integers in REAL operations | [Nineteen math forms and seven comparisons](real-integer-literals.md), decimal L/U/UL constants, declared source ranges, float32 promotion, LREAL comparison priority and atomic recovery | Other consumer/controller profiles, typed radix and native numerical/status/fault/lifecycle parity remain separate |
| LREAL comparison constants | [Six relations and LIM](lreal-comparison-literals.md), LREAL tag/floating L/l selection, typed integer/REAL/LREAL thresholds, source precision and inclusive/reversed limits | Typed integer-only forms, typed radix, other consumers/controllers and native numerical/status/fault/lifecycle parity remain separate |
| LREAL standalone math constants | [Nineteen LREAL-result ladder forms](lreal-math-literals.md), bounded DINT/finite REAL and decimal L/U/UL integer or floating L/l constants, source precision, lazy operands and AOI recovery | Other result/consumer profiles, typed radix and native numerical/status/fault/lifecycle parity remain separate |
| Radix MOV constants | [Binary/octal/hexadecimal sources](radix-mov-literals.md), unsuffixed DINT and [attached L/U/UL patterns](radix-mov-literals.md#typed-radix-mov-sources), declared-width zero fill, ten numeric destination conversions and scoped ladder monitoring | Other consumers, explicit signed-radix extensions and native numerical/status/lifecycle parity remain separate |
| Numeric FLL | [Narrow numeric fills](numeric-fill.md), grouped DINT sources and lengths, integer truncation/sign extension, representable REAL conversion, omitted integer fills of whole elements, structural preflight, lazy reads, AOI bindings and [ladder aligned numeric record fields and nested arrays](clipped-fills.md#aligned-numeric-udt-base-tags) | Other cross-member layouts, REAL overflow bits/status, wider types and other controller profiles. Aggregate zero fills use a separate profile. |
| Numeric COP/CPS | [Little-endian byte copies](numeric-copies.md) across ten numeric types, including [REAL/LREAL NaN payloads and infinities](numeric-copies.md#floating-point-bit-patterns-and-rollback), clipped lengths, preserved partial elements, row-major/member arrays, [32-bit](numeric-copies.md#ladder-32-bit-udt-members), [64-bit](numeric-copies.md#ladder-64-bit-udt-members) and [aligned mixed-width ladder UDT spans](numeric-copies.md#ladder-mixed-width-udt-members), [independently qualified nested records and numeric member starts](numeric-copies.md#nested-records-inside-an-unqualified-parent), [packed scalar BOOL fields](numeric-copies.md#packed-scalar-bool-fields-in-ladder), [member arrays](numeric-copies.md#packed-bool-member-arrays-in-ladder) and [explicit BIT hosts](numeric-copies.md#explicit-bit-hosts-in-ladder), budget/rollback and ST loop write effects | Other packed and aggregate layouts, native synchronization and fault/partial-effect parity |
| Masked/bit-field moves | [MVM/BTD ladder forms](bit-transfer.md) for SINT/INT/DINT, grouped DINT radix operands, structural dynamic-index preflight, false/prescan skips, full unknown writes, partial-bit preservation, mixed widths and bounded fields | Further scan and operand-fault qualification. The v35 MVM and BTD operand tables list SINT, INT and DINT. |
| Structured Text | Assignments including [exact time/date copies and precision changes](time-date-storage.md#structured-text-time-and-date-assignments) and [single-operator arithmetic](time-date-conditions.md#structured-text-time-and-date-arithmetic), conditionals with [exact time/date comparisons](time-date-conditions.md#structured-text-time-and-date-comparisons), [TND routine exit](ladder-loops.md#temporary-end-in-ladder-and-structured-text), [exact integer and finite floating CASE](st-case-selection.md), bounded loops with [tag-based FOR limits and subroutine calls](execution-model.md#subroutine-calls-in-structured-text-for-loops), [indirect FOR counters, limits and increments](execution-model.md#indirect-structured-text-for-operands), [homogeneous wide expressions](wide-st.md), [typed and signed DINT radix constants](st-integer-literals.md), supported calls and RLL/ST calls | Complete language/functions, wide FOR/index forms, remaining mixed-integer CASE forms, full numeric promotion, nested temporal expressions and aggregates |
| Function Block Diagram (FBD) | [Bounded multi-sheet signal graphs](function-blocks.md), 90 built-in blocks, [37 tagless functions](function-blocks.md#tagless-function-lab) including [advanced math and LINT truncation](function-blocks.md#tagless-advanced-function-lab), [Standard AOI blocks](function-blocks.md#add-on-instruction-lab), typed references, named connectors, feedback and monitoring | Additional function operand types and AOI wire types, native ordering/lifecycle/status/transfer parity |
| Sequential Function Chart (SFC) | [Sequences, selection and nested simultaneous paths](sequential-function-charts.md) with loops and choices within lanes, [repeat and alternate entries into a simultaneous split](sequential-function-charts.md#repeat-a-simultaneous-group), [chained nested groups within one lane](sequential-function-charts.md#sfc-chained-groups-lab), [convergence followed by selection](sequential-function-charts.md#sfc-join-choice-lab) in top-level and nested groups, independently stopping parallel paths including nested splits and [Stop routes that bypass a shared convergence](sequential-function-charts.md#simultaneous-paths-and-monitor), CurrentActive and UntilFalse execution, Boolean ST transitions with reusable result tags, [opt-in saved transition forces](sequential-function-charts.md#saved-transition-forces), [saved simultaneous path forces](sequential-function-charts.md#saved-simultaneous-path-forces), [one-shot Step Through](sequential-function-charts.md#step-through), [session-local force editing](sequential-function-charts.md#edit-forces-in-the-simulator), [ladder/ST transition calls with EOT](sequential-function-charts.md#subroutine-calls-from-transitions), all 11 action qualifiers, shared non-stored Boolean actions, [direct ST calls and JSR from actions](sequential-function-charts.md#direct-instructions-in-actions), tag and expression presets, step high and low time alarms, [Programmatic Reset on departure and whole-chart SFR](sequential-function-charts.md#programmatic-last-scan), [Automatic Reset across qualified ST, ladder and FBD calls](sequential-function-charts.md#automatic-reset) including ladder moves, scalar and advanced math, comparisons, bitwise operations, bit transfers and one-shots, REAL FBD math and comparison blocks, ladder/ST/FBD conversions, ladder/ST array and string operations, system-value access and SFC control, and ladder shifts, queues, stacks, sequencers and file operations, Boolean and bitwise blocks, selector blocks, ST/FBD signal conditioning, rate-limited ramps, S-curves, derivative and filter blocks, moving statistics, extrema captures, sampled delay, Boolean memory, accumulation, discrete devices, pulse controls, process controllers (PI, SOC, PIDE, IMC, CC, MMC), ramp/soak profiles, v35 FGEN interpolation during postscan, ladder PID disable, ladder and ST event and interrupt controls, ladder MSG and IOT, ALMD and ALMA in ladder, ST and FBD, ST/FBD process alarms, ST file fill, ladder loop target cleanup and DTR reference retention, and target bit moves, [AOIs with authored Postscan routines and nullable InOut guards](sequential-function-charts.md#add-on-instruction-postscan) and [called chart resets to the initial step with either restart policy](sequential-function-charts.md#automatic-reset-of-a-called-chart), Don't Scan, [SFP pause/resume with optional step and action PauseTimer](sequential-function-charts.md#pause-and-resume-from-logic), Routine GSV pause and resume status, SFR named step and Stop resets with optional Reset status, Step, Stop and Action activation counts, Step maximum elapsed time, continuing-scan SA and last-scan LS flags, and [live action indicator tags](sequential-function-charts.md#stored-sfc-action-lab) | General postscan for other instructions and called routine types, reset targets within simultaneous paths, native force editing and parity |
| BOOL/SINT/INT/DINT/REAL | Saved values, scalar/member/array access and supported operations | Complete conversions, math flags, overflow and native edge cases |
| LINT and unsigned integers | Storage/transfers, homogeneous RLL/[ST](wide-st.md), [range-preserving ordering/LIM](numeric-comparisons.md#mixed-integer-ordering-and-limits), [widening RLL arithmetic](scalar-math.md#widening-integer-tag-arithmetic), [exact typed operands](typed-integer-operands.md), integer-tag bitwise operations and [ladder CPT/CMP/MEQ](ladder-wide-expressions.md) in the v35 5580 profile | Arithmetic narrowing/non-covering signedness mixes, typed radix, remaining operand/instruction/ST forms, native math/status/fault/lifecycle and other targets |
| LREAL | [Finite binary64 storage/MOV/CLR](lreal-storage.md), [standalone math constants](lreal-math-literals.md), [comparison constants](lreal-comparison-literals.md), [CPT/CMP expressions](lreal-expressions.md), qualified AOIs and atomic tag access | ST, native aggregate wire layouts, broader operational/AOI/controller profiles and native numerical/status/fault/lifecycle parity |
| DT/LDT/TIME32/TIME/LTIME | [Exact scalar storage, typed literals, same-family MOV and relations, CLR, raw LINT/DT and LINT/LDT bridges and exact ADD/SUB](time-date-storage.md), plus [direct comparisons with omitted operands](time-date-storage.md#direct-comparisons-with-omitted-values) | [Typed clock and timing GSV](time-date-storage.md#reading-timestamps-and-durations-with-gsv) covers DT/TIME32/TIME; lossy conversions, broader clock attributes, compound ST temporal expressions, native layouts and firmware qualification remain open |
| PID ladder software profile | [P/PI/PID regulator](ladder-pid.md), gains, scaling, limits, [integer operands and tieback manual](pid-operands.md), CTL aliases, alarms, [derivative/deadband](pid-dynamics.md) and [PVT/inhold inputs](pid-restart.md), [one-way cascade](pid-cascade.md) and [ladder AOIs](aoi-pid.md) and [matching PID record copies](aggregate-copies.md#pid-records) and [PID zero fills](aggregate-fill.md#pid-zero-fills) | Native smoothing coefficients/cascade feedback/module restart, remaining operands/languages and native solver/status/fault/layout parity |
| SEC_ORDER_CONTROLLER | [ST/FBD SOC](second-order-controller.md), software lead, lag and integration with holds, limit diagnostics and rollback | Native integrator normalization, discrete recurrence, RTS and packed layouts |
| SPLIT_RANGE | [ST/FBD SRTP](split-range.md), independent heat and cool duty, output pulses and diagnostics | Native scan edges, phase and packed layout |
| POSITION_PROP | [ST/FBD POSP](position-proportional.md), sampled open/close commands, feedback stops, engineering-unit scaling and diagnostics | Native startup, scan timing and packed layout |
| RAMP_SOAK | [ST/FBD RMPS](ramp-soak.md), time- and rate-based ramps, soak timing, feedback and Program/Operator modes | Native transition ordering, overflow and packed layout |
| ALARM | [ST/FBD ALM](process-alarm.md), independent levels, deadband, sampled rate of change and diagnostic bits | Native timing, overflow and packed layout |
| PROP_INT and ST/FBD PI software profile | [PI regulation](st-pi-regulation.md), linear/shaped gains, holds, output/integral limits, initialization, timing and transactional history | Native coefficients/thresholds/rounding/ordering, RTS, packed layouts, other profiles and remaining [ladder PID](ladder-pid.md) features |
| PID_ENHANCED and ST/FBD PIDE software profile | [Enhanced PID](enhanced-pid.md), velocity regulation, scaling, transfer modes, feedforward, and status | RTS, derivative smoothing, autotune and native layout/precision/lifecycle |
| IMC | [ST/FBD internal model control](internal-model-control.md), nonintegrating first-order prediction, response filtering, deadtime and directional limits | Integrating model, tuning, hardware RTS and native layout/sampling |
| CC | [ST/FBD coordinated control](coordinated-control.md), three first-order models, independent output modes, action and target priority | Native allocator/status layout, integrating models, tuning and hardware RTS |
| MMC | [ST/FBD multivariable control](multivariable-control.md), two coupled nonintegrating process variables, six model paths and bounded output allocation | Native allocator, layout, tuning, integrating models and hardware RTS |
| FUNCTION_GENERATOR/DEADTIME | [ST/FBD FGEN and DEDT](st-curves-delay.md), piecewise curves, selected tables, sampled transport delay, resizing, health recovery and transactional arrays | Native startup/conditional diagnostics/precision/resize/recovery, RTS, packed layouts and other profiles |
| SELECT_ENHANCED/DERIVATIVE | [ST/FBD ESEL/DERV](fbd-process-signals.md), healthy high/low/median/mean/manual selection, control requests, timed rate of change, bypass and rollback | Native startup/request/health/timing/rounding qualification, RTS, general FBD forms, packed layouts and other profiles |
| UP_DOWN_ACCUM/INTEGRATOR/TOTALIZER | [ST/FBD UPDN, INTG and TOT](st-accumulation.md), per-call totals, timed integration, initialization, directional holds, limits, alarms, totalizer requests/cutoff/targets and transactional history | Native startup/rounding/precedence, RTS, general FBD forms, packed layouts and other controller profiles |
| FLIP_FLOP_D/FLIP_FLOP_JK/DOMINANT_RESET/DOMINANT_SET | [ST/FBD Boolean memory](fbd-boolean.md), clocked data/toggle state, Clear priority, dominance, complements and transactional history | General FBD forms, packed layouts, other profiles and native startup/Run/skip/postscan/output-write/status/fault parity |
| FILTER_LOW_PASS, FILTER_HIGH_PASS, FILTER_NOTCH, LEAD_LAG_SEC_ORDER and LEAD_LAG models | [ST/FBD LPF, HPF, NTCH, LDL2 and LDLG](st-low-pass-filter.md), explicit bilinear orders 1/2/3 for LPF/HPF, orders 2/4 for NTCH and orders 1/2 for LDL2, first-order response with gain/bias for LDLG, Periodic/elapsed/oversample timing, bounds/status and section rollback | Native discrete recurrence/coefficients/precision/transitions, RTS, packed layouts, other profiles and full lifecycle/status/fault parity |
| MAXIMUM_CAPTURE/MINIMUM_CAPTURE | [ST/FBD MAXC/MINC](fbd-rate-capture.md), finite REAL extrema, held reset baselines, per-record history, skip/Run/rollback behavior | General FBD forms, packed layouts, other profiles and native initialization/reset/skip/postscan/precision/status/fault parity |
| MOVING_AVERAGE/MOVING_STD_DEV | [ST/FBD MAVE/MSTD](st-moving-statistics.md), uniform/direct-weighted averages, population deviation, REAL queues, sampling/initialization, resize/status and transactional count | Packed layouts, native queue/resize/hold/lifecycle/precision/status/fault parity |
| RATE_LIMITER and ST/FBD RLIM | [Rate limiting](st-rate-limiter.md), separate rates, bypass, Periodic/elapsed and explicit oversample timing, status aliases and rollback | Module timestamp mode/RTS diagnostics, general FBD forms and native timing/precision/status/layout/fault parity |
| ST/FBD signal conditioning | [HLL/SNEG/SSUM](st-signals.md), logical HL_LIMIT/SELECTABLE_NEGATE/SELECTED_SUMMER, inclusive limit alarms, selector diagnostics and weighted sums | General FBD and native precision/overflow/status/layout/fault parity |
| SCALE and ST/FBD SCL | [Analog scaling](st-scaling.md), finite REAL interpolation/extrapolation, limiting, raw alarms and status aliases | General FBD and native precision/overflow/status/layout/fault parity |
| FBD_ONESHOT and ST/FBD edges | [OSRI/OSFI](st-oneshot.md), rising/falling pulses, startup suppression, skipped calls and transactional history | General FBD graph forms, shared-kind records and native layout/lifecycle/fault parity |
| FBD_COUNTER and ST/FBD CTUD | [Up/down counting](st-counter.md), sampled edges, reset, signed wrap, first-call/Run priming and rollback | General FBD graph forms and native lifecycle/reset/flags/layout/fault parity |
| FBD_TIMER and ST/FBD timers | [TONR/TOFR/RTOR](st-timers.md), logical fields/status aliases, deterministic milliseconds, reset/retention, skipped calls and rollback | General FBD graph forms, native clocks/layout/status/fault parity and other controller profiles |
| TIMER/COUNTER | [TON/TOF/RTO](ladder-timers.md) with timing-state PRE/ACC checks, lazy EN/DN selection, a separate first timing scan and canonical clock rollback; [CTU/CTD/RES](ladder-counters.md), known consumed counter values/history, signed wrap, unknown full resets, scoped records, runtime/AOI rollback and [literal import initialization](ladder-timers.md#literal-presets-on-import) | Other timer/counter families, all status transitions, clock/resolution/fault/overflow parity |
| CONTROL | [Logical members, shifts, FIFO/LIFO and RES](control-operations.md); [alias/indirect shift/queue starts](queue-references.md); [one-dimensional AOI queues/shifts](aoi-queues.md); [matching strings/UDTs with LREAL and time/date fields](record-queues.md) and [basic record payloads](basic-record-queues.md), plus [PID snapshots](record-queues.md#pid-payloads); [DINT sequencers](sequencer-operations.md) with [alias/indirect and AOI tables](sequencer-references.md); [literal import initialization](control-operations.md#literal-len-and-pos-on-import); scalar member access | Native packed layouts/transfers, remaining consumers/forms and full scan/status/fault parity |
| LREAL execution | [Finite storage/MOV/CLR](lreal-storage.md) plus [tagged ladder arithmetic/comparisons](lreal-math.md) and [advanced math](lreal-advanced.md), [mixed binary64 ST expressions and checked numeric destinations](lreal-expressions.md#structured-text), [TRN](lreal-truncate.md), [numeric byte copies](lreal-copy.md), [mixed-tag arithmetic](mixed-lreal-math.md), [mixed comparisons/LIM](mixed-lreal-comparisons.md), [integer constants](lreal-constants.md), [mixed powers](mixed-lreal-power.md), [numeric unary sources](lreal-unary-sources.md), [result-selected math](lreal-destination-math.md), scalar/array/UDT values, atomic tag access and rollback | Other mixed arithmetic/immediates and CPT/CMP forms, aggregate wire layouts, broader AOI forms and native rounding/status/lifecycle parity |
| MESSAGE | [Ladder and ST MSG](ladder-message.md) model connected and unconnected Data Table transfers of matching numeric values, strings and explicit UDTs, bounded Generic Identity, Wall Clock Time, Time Sync, Port Object, TCP/IP Interface and Ethernet Link reads, and writable self routes. Ladder and [Structured Text GSV/SSV](ladder-message.md#structured-text-attributes) access path and timing settings, including through AOI MESSAGE InOut and short-window minor faults. | External routing, other commands, wire layout and native status/timing parity |
| Other predefined types | Some exported decorated fields may be retained as data-only structures | Dedicated schemas and their stateful instructions |
| UDTs | Explicit nested structures, arrays, members, selected packed bits and bounded wire layouts | Complete native layout/type rules, aggregate assignments/copies and uncommon/hidden/overlaid forms |
| STRING and user strings | Built-in STRING, STRING_16 and STRING_32 and explicit DINT LEN/one-dimensional SINT DATA types; CONCAT/MID, [FIND/INSERT/DELETE](string-operations.md), [length-based MID/DELETE/LOWER/UPPER output diagnostics](string-operations.md#ladder-capacity-diagnostics), [ASCII case and REAL conversions](string-conversions.md), [ladder and AOI STOD/STOR on partial exports](string-conversions.md#partially-exported-strings-in-ladder), and [whole-string ladder COP/CPS](numeric-copies.md#whole-string-operands-in-ladder) for standalone and nested UDT strings | Remaining edge/type/conversion/status/encoding behavior and built-in STRING wire profile |
| AOIs | Bounded ladder, ST and [FBD definitions and calls](function-blocks.md#add-on-instruction-lab), nested instances, scalar Input/Output including [exact time and date parameters](aoi-constants.md#time-and-date-parameters), [numeric output conversions](aoi-constants.md#numeric-output-conversions), [packed BOOL output destinations](aoi-constants.md#packed-bool-output-destinations), [decimal/radix typed numeric input constants](aoi-constants.md), exact-type InOut, [larger one-dimensional InOut arrays](aoi-constants.md#one-dimensional-inout-arrays), [constant InOut](aoi-constants.md#constant-inout-parameters), [aliases to local scalars, UDT members, array elements, TIMER/COUNTER/CONTROL fields, fixed integer bits and hidden-host UDT bits](aoi-constants.md#aliases-to-scalar-local-tags), Prescan and [false-rung parameter transfers](aoi-constants.md#false-ladder-calls) | Remaining parameter forms, Postscan/SFC, full instance lifecycle and protected definitions |
| Tasks/controller | Mixed Standard Continuous/Periodic tasks, deterministic serial releases with coincident priority order, Program/Run and per-Program first scans | General CPU preemption/time slicing, other event triggers, watchdogs, full fault handlers, restart/retention |
| Motion | Empty source-checked motion discovery only | Axis/group/coordinate models and every motion instruction family |
| I/O modules | Local-controller metadata, named local and qualified routed Mode reads and writes, Inhibited/Waiting EntryStatus, simulated Running/Faulted and fault diagnostics, aggregate LEDStatus, configured backplane and Ethernet routes, externally driven ordinary tags | Module backplane/adapters, cyclic I/O, channel behavior, diagnostics, forces and failures |
| Simulated output delivery | [Ladder and ST IOT](device-io.md#immediate-output-captures) capture whole outputs for local slots, named IPv4 modules and remote rack slots. [Task-end snapshots](device-io.md#task-end-output-snapshots) publish separately to Device I/O, with live [DisableUpdateOutputs](device-io.md#changing-task-output-processing) control in ladder and ST. Both publish at commit. | Cyclic/RPI traffic, produced-tag triggers, broader device profiles and output image layouts |
| POINT I/O | No POINT I/O device model | Adapter, rack/slot/channel configuration, digital/analog/specialty modules and connection lifecycle |
| FANUC robots | HTTP/optional MQTT can connect an external tag simulator | FANUC device assemblies, handshakes, robot state/faults and optional robot-simulator integration |
| EDS/AOP | No EDS parser or device-model generator | EDS import/validation, assemblies/parameters/connections and separately authored behavioral models |
| Produced/consumed tags | [Produced-tag IOT captures](device-io.md#produced-tag-event-captures) publish modeled DINT/REAL sends at scan commit. [A local relay](device-io.md#relay-between-two-logixlab-sessions) delivers IOT notifications and [cyclic data-only updates](device-io.md#cyclic-produced-tag-updates) to a second session. | Native connections and cyclic traffic, connection timeouts, status and peer discovery |
| Messaging | [Virtual MSG reads and writes](ladder-message.md) with bounded queuing, cancellation, simulated timeouts and CIP Generic Identity, Wall Clock Time, Time Sync, Port Object, TCP/IP Interface and Ethernet Link reads | Network paths, additional services, device replies, and connections |
| Safety/redundancy | No Safety or redundancy execution | Separate logical profiles and validation; no functional-safety certification claim |
| Studio 5000 | Bounded SDK Online/transfers/routine replacement accepted for tested fixtures | General GUI behavior, direct uploaded-project saving, replacement and complete edit lifecycle; deferred |

The [instruction inventory](emulation-instructions.md) names the implemented and
remaining instruction families. The [execution model](execution-model.md)
describes current semantics. The [roadmap](roadmap.md) sets implementation order.

## Execution and controller foundation

- [ ] **E01 — Multiple tasks:** [Continuous/Periodic serial scheduling](task-scheduling.md)
  now honors modeled releases, coincident priorities, inhibition and Program order.
  Extend [Event tasks](event-tasks.md) to remaining triggers/queues, CPU preemption/time slicing and
  deadline behavior. Full native scheduler parity remains unfinished.
- [ ] **E02 — Simulation time:** one deterministic clock shared by instructions,
  tasks, motion, device adapters and external simulation. Support pause, step,
  accelerated execution and reproducible event ordering without wall-clock drift.
- [ ] **E03 — Task timing/faults:** watchdogs, overlaps, missed events, queueing,
  time slices and task/Program scan counters. Host performance measurements must
  remain separate from modeled controller timing.
- [ ] **E04 — Lifecycle:** power-up, warm/cold restart, retentive memory,
  initialization, task start/stop, Program/Run transitions and first/last scans.
- [ ] **E05 — Faults/status:** extend [ladder handler recovery](controller-handlers.md)
  beyond the modeled array, timer and file cursor cases. Qualify minor-fault
  records and continuation, additional math status flags, and behavior across
  languages and scan modes. Verify which native effects survive faults.
- [ ] **E06 — System objects:** extend the [Task/Controller GSV profile](gsv-configuration.md)
  to remaining attributes; extend [bounded SSV task inhibition](task-inhibition.md) to further supported forms and Program/module/clock/axis
  objects, state changes and access rules. Implement actual event/interrupt
  behavior before enabling the remaining event forms and UID/UIE.
- [ ] **E07 — Memory semantics:** aliases, scopes, constants, bit overlays,
  indirect indexing, parameter binding and asynchronous I/O updates across all
  supported types; distinguish ordinary COP from synchronous CPS behavior.
  [Program connections](task-scheduling.md#program-parameter-connections)
  share buffered scalar, array, string and UDT transfers across the four routine languages.
  Fixed members, array elements and packed bits can connect separately.
  [Program parameter aliases](task-scheduling.md#program-parameter-aliases) support
  buffered copies and live InOut bindings through fixed backing storage.
  [Direct access](task-scheduling.md#direct-program-parameter-access) allows all four
  routine languages to share live Inputs and Public parameters and read completed Outputs.
  [Program InOuts](task-scheduling.md#program-inout-bindings) can access live
  controller tags, Inputs and Public parameters with writable or read-only bindings.
  Read-only InOuts can also use the producer's last completed Output.
  Additional binding types and native concurrent copies remain open.
- [ ] **E08 — Source coverage:** retain complete executable L5X context, reject
  missing/protected logic clearly and preserve saved/unknown values. Continue
  optional ACD conversion on private copies. Direct native ACD interpretation
  without the converter remains a separate importer project.

## Data types and memory

The [222-entry predefined type inventory](predefined-data-types.md) records every
supplied name, current dedicated model status, controller annotation and v35
index comparison. Its [JSON catalog](predefined-data-types.json) is a maintained
backlog, not a source of invented schemas or automatically enabled behavior.

- [ ] **D01 — Full numeric operations:** extend the implemented homogeneous
  [LINT/unsigned RLL profile](integer-execution.md) to mixed types, expressions,
  conversions and all qualified targets. Complete the bounded LREAL model and
  complete signed/unsigned boundaries and promotion. [Homogeneous wide ST](wide-st.md)
  covers bounded assignments/conditions; [ladder wide CPT/CMP/MEQ](ladder-wide-expressions.md)
  are also bounded; remaining ST forms and mixed conversions
  and native status semantics remain unfinished.
- [ ] **D02 — Numeric edge behavior:** overflow/truncation, carry and math flags,
  divide-by-zero, rounding, REAL/LREAL NaN/infinity/subnormal handling and
  conversions. Qualified ladder [integer DIV](scalar-math.md#integer-div-with-a-zero-divisor)
  and [MOD](scalar-math.md#integer-mod-with-a-zero-divisor) continue with a zero
  divisor. [Floating DIV](scalar-math.md#floating-div-with-a-zero-divisor)
  can produce NaN or signed infinity in REAL/LREAL and convert those results
  to zero or the destination limit in signed integers. General propagation
  and unsigned conversion of nonfinite values remain open.
- [ ] **D03 — Time types:** extend [DT, LDT, TIME32, TIME and LTIME storage](time-date-storage.md);
  typed literals, display radix, units, epoch/zone rules, comparisons, arithmetic,
  conversions and transfer encoding. The installed help lists these names, but
  runtime availability still needs verification against each controller/firmware
  profile. Do not treat them as untyped LINT aliases.
- [ ] **D04 — Predefined structures:** complete the named
  [predefined-type inventory](predefined-data-types.md), including dedicated
  complete CONTROL beyond its [logical shift/FIFO/LIFO profile](control-operations.md),
  and extend [MESSAGE](ladder-message.md), remaining [PID](ladder-pid.md)/PID_ENHANCED behavior, alarm/filter/drive/phase/sequence records, motion
  control/axis/group/coordinate/cam records and module-defined I/O types.
  Decorated-data retention alone does not supply control behavior.
- [ ] **D05 — Timers/counters:** alternate instruction structures and reset
  variants, every enable/done/overflow/underflow transition, shared instances,
  skipped execution and timing resolution. Qualify newer forms such as TIMER_T
  separately rather than assuming v35 support.
- [ ] **D06 — UDTs:** exact member/dimension/access rules, nested structures,
  arrays of structures, packed BOOLs, hidden hosts/overlays, alignment/padding,
  import/export fidelity and layout-dependent copying. Current wire templates
  are bounded software layouts, not universal compiled controller layouts.
- [ ] **D07 — Strings:** complete STRING and custom string operations, LEN/DATA
  validity, maximum-capacity strings, arrays/nesting, ASCII conversions/search/
  editing and raw backing-byte preservation. STRING_16 and STRING_32 have
  fixed LEN/DATA models in the v35 5580 profile. Qualify other firmware,
  encodings and native transfers.
- [ ] **D08 — Arrays/aggregates:** all supported element types and dimensions,
  whole-value assignment, type-compatible and byte-reinterpreting copies,
  overlapping regions, bounds, packed BOOL arrays and partial writes. Keep
  declared logical size separate from transport padding and byte offsets.
- [ ] **D09 — Scale limits:** qualify project/tag/array/UDT sizes and report
  deliberate simulator limits. Current examples include up to three dimensions
  and 100,000 imported array elements, with narrower 32,768-byte wire layouts.
  These are implementation limits, not claimed controller capacities.

[LREAL CPT/CMP expressions](lreal-expressions.md) now support finite binary64
calculations with mixed numeric tags and copied scalar AOI LREAL parameters.
Other consumers, narrowing/literal forms and native equivalence remain open.

[Integer SQR expressions](ladder-integer-roots.md) now round individual roots
before further narrow integer CPT/CMP/FAL/FSC arithmetic. Complete promotion and
native numerical/status/fault/lifecycle parity remain open.

[Integer expression powers](ladder-integer-power.md) now cover bounded narrow
CPT/CMP and FAL/FSC forms. Negative/larger exponents, wide arithmetic and native
numerical/status/fault/lifecycle parity remain open.

## Languages, calls and AOIs

- [ ] **L01 — RLL:** implement the remaining mnemonics and remaining forms of
  existing ones. Verify rung-in/out, false scan, prescan, duplicate/shared
  operands, branches, jumps, skipped calls and status side effects per family.
- [ ] **L02 — ST:** complete target-version statements/operators/functions,
  the complete division/promotion matrix, remaining wide/time expressions, aggregate operations and
  instruction availability. Preserve language-specific operand ordering and
  evaluation rules; current expressions evaluate operands eagerly.
  [Mixed integer expressions](wide-st.md#mixed-integer-expressions) use an actual
  source type that preserves the full range of every integer operand.
  [Integer assignments](wide-st.md#integer-assignments) convert the result
  after evaluating it at the expression width.
  [Mixed bitwise expressions](wide-st.md#mixed-width-bitwise-expressions)
  support range-preserving common types and zero extension for AND, OR and XOR,
  including in [CASE selectors](st-case-selection.md#selectors-with-mixed-integer-widths).
  [SINT and INT bitwise operands](wide-st.md#narrow-signed-bitwise-operands)
  use DINT-width evaluation in the standard ST profile, including SFC transitions.
  [String relations](string-operations.md#structured-text-comparisons-with-partial-strings)
  can resolve partially exported strings from known lengths and decisive bytes.
  The same condition can include mixed-width integer or floating-point relations.
  [Direct REAL and LREAL comparisons](numeric-comparisons.md#structured-text-and-sfc-comparisons)
  accept NaN and signed infinity in ST and SFC.
  [Time and date comparisons](time-date-conditions.md#structured-text-time-and-date-comparisons)
  support BOOL, string and independently typed numeric comparisons in ST and SFC.
  Ladder CMP and FSC likewise compose independently typed numeric and string comparisons with time/date conditions.
  [ISNAN and ISINF](numeric-comparisons.md#isnan-and-isinf-in-cmp-and-fsc-expressions)
  also run inside those Ladder expressions.
  [Cross-type string assignments](string-operations.md#structured-text-assignments-between-string-types)
  share Ladder MOV's bounded text copy.
  [Independent numeric comparisons](execution-model.md#mixed-numeric-comparisons-in-boolean-conditions)
  preserve integer masks and exact LINT values alongside floating comparisons in ST and SFC.
  [Direct floating CASE selectors](st-case-selection.md#execution-and-faults)
  can route stored NaN and infinity to ELSE.
  [Floating math functions](wide-st.md#floating-math-functions-with-integer-inputs)
  select REAL for wide integer inputs in ST and SFC.
  [TRUNC on wide integers](wide-st.md#integer-truncation) preserves full precision
  in ST assignments, CASE selectors and SFC transitions.
- [ ] **L03 — FBD execution:** [Multi-sheet signal graphs](function-blocks.md)
  execute 90 blocks and 37 tagless functions over typed wires and named connectors with block-input feedback, enables, status and rollback.
  [Numeric arithmetic and comparison functions](function-blocks.md#wide-numeric-arithmetic-and-comparisons)
  support promotion from SINT through LREAL and exact 64-bit integer operations.
  [Advanced math functions](function-blocks.md#tagless-advanced-function-lab)
  share this promotion, including exact integer square root and powers.
  [Bitwise functions](function-blocks.md#tagless-logic-function-lab) support signed
  and unsigned integer widths, conversion from REAL and LREAL, zero extension,
  and integer masked comparison with a BOOL result.
  [Numeric wire conversions](function-blocks.md#numeric-wire-conversions) support integers, REAL,
  and LREAL at built-in block inputs, AOI inputs and output references, including
  conversion of latched AOI feedback and zero extension at bitwise block inputs.
  [IRefs and ORefs can share a scalar tag](function-blocks.md#read-and-write-a-tag-in-one-invocation)
  with routine-entry reads and late publication across sheets. IRefs can also
  latch a scalar backing-tag member or a fixed alias to that member.
  [Indexed IRefs](function-blocks.md#indexed-input-references) latch the selected
  scalar array element using the live integer index at routine entry.
  [Indexed ORefs](function-blocks.md#indexed-output-references) resolve
  destinations after block execution and check overlaps before publishing.
  Both reference types can address an [AOI-local array](function-blocks.md#add-on-instruction-lab)
  with a subscript evaluated in the current instance.
  Program and nested FBD calls can [bind an InOut to an indexed scalar element](function-blocks.md#indexed-inout-arguments).
  Fixed and indexed writable AOI InOuts and ORefs can share an array with
  distinct resolved destinations.
  An IRef can latch a scalar value before an AOI writes to the same address through InOut.
  [Feedback wires](function-blocks.md#feedback-lab) can feed a backed block's
  previous output to a tagless function, including through named connectors.
  The coverage report identifies multi-block cycles made entirely of feedback wires.
  Free-standing and attached FBD text boxes are retained as comments in the diagram.
  [Time/date wires](function-blocks.md#time-and-date-wires) support exact reference moves
  and matching scalar types on wired JSR, SBR and RET parameters.
  JSR supports typed transfers among ladder, ST and FBD, including [wired FBD JSR/SBR/RET parameters](function-blocks.md#wired-subroutine-parameters).
  Calls into SFC support typed copies through [SbrRet](sequential-function-charts.md#parameters-on-a-called-chart).
  Complete remaining feedback endpoints, native execution order, retained state, sample
  periods, additional wired parameter types and instruction/function/AOI forms, and native transfer/edit support.
- [ ] **L04 — SFC execution:** [Sequential, selection and nested simultaneous charts](sequential-function-charts.md)
  execute steps, Boolean and routine-backed transitions, all 11 action qualifiers, [direct ST calls and JSR from actions](sequential-function-charts.md#direct-instructions-in-actions), tag and expression presets, step time-limit alarms, CurrentActive and UntilFalse, Programmatic Reset, bounded Automatic Reset and Don't Scan, SFP pause/resume with optional timer holds, SFR reset, and independent Stops in nested and converging simultaneous paths. Complete
  other calls from actions, reset targets within simultaneous paths,
  additional scan modes, forces and general cross-language calls.
  [Saved chart comments](sequential-function-charts.md#chart-comments) retain free-standing and attached text boxes in the Logic Monitor.
  [Computed chart expressions](sequential-function-charts.md#computed-timer-presets)
  reuse the ST comment parser in transitions, presets and alarm limits.
  Decorated [Step, Action and Stop status words](sequential-function-charts.md#packed-status-words)
  share storage with their named flags across languages and in the tag monitor.
- [ ] **A01 — AOI parameters:** additional compatible Input/Output aggregates,
  arrays/strings, visible-host bit overlays, other built-in record aliases, null
  InOut arguments, additional optional parameters and cross-call aliasing rules.
  [Nullable InOuts](aoi-constants.md#tag-backed-can-be-null-parameters) accept
  matching tags or literal `0` with ladder `XRP`/`XRN` guards and bare forwarding
  to a nested nullable InOut.
- [ ] **A02 — AOI lifecycle:** complete enable/disable transitions, Prescan,
  EnableInFalse and Postscan, nested instances and per-instance retained locals
  in every supported language. Hidden saved locals currently stay unknown until
  established by execution; definition defaults are not substituted.
- [ ] **A03 — AOI integration:** Remaining legal routine-call forms,
  revisions/signatures/source protection, online definition/instance changes and
  native layout validation. A signature is not evidence that hidden code can
  execute; protected source needs an explicitly supported execution source.
- [ ] **L05 — Phase/sequence/process:** equipment phase and sequence state
  machines, ownership/request rules, PID/PIDE loops, filters, statistics,
  alarms/events and process-controller instruction profiles.

## Motion and drive emulation

- [ ] **M01 — Virtual axes:** axis state machine, servo on/off, shutdown/reset,
  faults, actual/commanded position and velocity, units, scaling, feedback,
  limits, homing and deterministic update periods.
- [ ] **M02 — Single-axis profiles:** MAM/MAJ/MAS/MAH, acceleration/deceleration/
  jerk, blending/merge, command acceptance/completion, aborts and instruction
  control status/errors. Add numeric trajectory reference cases.
- [ ] **M03 — Coupling/events:** gearing, electronic cams, position redefinition,
  registration, watches, output cams and event timing.
- [ ] **M04 — Groups/coordinated motion:** group state, coordinate systems,
  linear/circular/path moves, transformations, kinematics and coordinated stops.
- [ ] **M05 — Drive models:** generic drive speed/torque/state behavior, faults
  and realistic scan/cyclic-I/O handshakes; specialized drive instructions.
- [ ] **M06 — Device integration:** virtual axis/drive behavior first; external
  physics/servo/robot engines through a stable timestamped interface. Emulating
  an instruction is distinct from reproducing a particular drive's physics.
- [ ] **M07 — Specialized/Safety motion:** metal-forming and drive Safety
  instructions require separate profiles and validation. No current motion
  discovery response implies any of these behaviors.

## Modules, EDS and robot interfaces

- [ ] **I01 — Device architecture:** reusable adapter/module/device models,
  identity/keying, rack/slot topology, configuration and input/output assemblies,
  ownership, data validity and synchronized simulation updates.
- [ ] **I02 — Cyclic EtherNet/IP I/O:** actual Class 1 producer/consumer
  connections, RPI, sequence/run-idle headers, unicast/multicast, watchdogs,
  reconnects, exclusive/listen-only ownership and invalid/stale input policies.
  Current Class 3 explicit messaging is a separate implementation.
- [ ] **I03 — Generic I/O:** digital input/output, analog ranges/scaling,
  filtering, hold-last/fault/Program modes, channel quality, open-wire/overrange
  diagnostics, force tables and connection/module faults.
- [ ] **I04 — POINT I/O:** 1734 adapter/rack/slot behavior, configurable module
  profiles, digital/analog channels, specialty/high-speed modules, keying,
  configuration assemblies and module/channel fault propagation.
- [ ] **I05 — FANUC:** configurable Ethernet/IP assembly sizes and byte/bit
  mapping, UOP and ordinary I/O/group signals, start/ready/busy/complete/reset
  handshakes, acknowledgement/timeout/fault cases and optional robot simulator
  coupling. A FANUC communication profile does not execute KAREL/TP programs or
  model robot mechanics by itself; those need a separate backend if required.
- [ ] **I06 — EDS parser:** versioned device identity, parameters, data types,
  assemblies, connections, defaults, units and validation. Generate reviewable
  candidate mappings and report unsupported/vendor-specific sections.
- [ ] **I07 — Behavior beyond EDS:** attach explicit device behavior to those
  mappings; validate any AOP/module-generated types separately. An EDS describes
  interfaces and configuration, not the device's complete operating algorithm.
  EDS import must not claim automatic full device emulation.
- [ ] **I08 — MSG:** extend [unconnected THIS transfers](ladder-message.md)
  to networked CIP generic/read/write services and supported legacy mappings,
  connection reuse, routing, replies, retries, timeouts and bounded external communications.
- [ ] **I09 — Produced/consumed tags:** type/connection compatibility, rates,
  local peer simulation, connection status, timeout and restart behavior.
- [ ] **I10 — External adapters:** retain current HTTP/MQTT snapshots and queued
  writes; add device ownership/mapping, synchronized stepping and optional
  OPC UA/DDS/historian adapters without blocking the PLC scan.

## Other controller features and acceptance

- [ ] **C01 — Forcing and diagnostics:** modeled I/O/tag/SFC forces, controller
  and module indicators, fault/status records and readable provenance for values
  from logic, devices, forces or external clients.
- [ ] **C02 — Time/network services:** WALLCLOCKTIME/CST, synchronization states,
  time-zone/clock changes and PTP/CIP Sync behavior as separate validated models;
  current unsynchronized metadata does not implement PTP networking.
- [ ] **C03 — Persistence:** save/reopen full simulator state, deterministic
  restart, project replacement, migration and crash recovery while preserving
  source values and separating runtime snapshots from engineering files.
- [ ] **C04 — Specialty profiles:** Safety task/instruction logic, CIP Safety,
  redundancy, alarms/events, equipment sequencing, energy and license-related
  behavior. Controller/product-specific availability needs explicit qualification.
  Any Safety simulation remains a software test model, not a certified system.
- [ ] **C05 — Engineering/runtime protection:** source-protected code handling,
  permissions, access enforcement and diagnostic clarity for unsupported
  operations. Native security/certificate parity remains a separate project.
- [ ] **V01 — Reference validation:** sanitized fixtures for each instruction,
  type, scan mode and language; numeric/state/timing boundary tests; comparison
  to trusted native results where available. Model tests alone do not establish
  native parity, and unavailable reference evidence remains identified.
- [ ] **V02 — Practical projects:** mixed-language multi-task projects containing
  nested AOIs/UDTs, strings, messages, virtual I/O/robots and motion; long runs,
  repeatable replay, cancellation and bounded memory/resource checks.
- [ ] **V03 — User visibility:** current capability matrix and per-project
  blockers, complete traces, watch/force/device/axis views, import diagnostics
  and version consistency across source/UI/executable/appliance deliveries.

## Studio compatibility work retained for later

Existing accepted profiles and their evidence remain preserved. Further work is
deferred, rather than being counted toward full execution coverage:

- General Studio GUI path selection/Online monitoring and rung/tag displays.
- Direct save/reopen of fully reconstructed uploaded ACDs without SDK faults.
- Upload of a live-edited project, including the still-unknown Change Log record
  format; retain existing rejections and unknown outcomes until resolved.
- Arbitrary other-project download/replacement, module/motion/AOI/other-language
  transfers and persistent correlation through resets/restarts.
- Complete native online edit lifecycle: pending/accept/test/untest/assemble/
  cancel, multiple edits/clients and tag/type/AOI changes beyond the bounded
  Program-mode Standard RLL replacement profile.
- General native aggregate/member monitoring/writes and large-value transport.
  A 640/644-byte array snapshot upload passes, but the SDK's whole-array Online
  read over its observed 500-byte connection still fails normally.
- Authentication/security, virtual chassis/backplane integration and broader
  controller identity profiles. Read-only metadata is not complete device parity.

## Audit basis and maintenance

Implementation evidence: [RLL/model](../source/logixlab/model.py),
[runtime](../source/logixlab/runtime.py), [integer execution](../source/logixlab/integer_math.py), [extended instructions](../source/logixlab/extended.py),
[ST](../source/logixlab/structured.py), [ST expressions](../source/logixlab/st_expression.py),
[AOIs](../source/logixlab/addons.py), [wire templates](../source/logixlab/templates.py),
[motion catalogs](../source/logixlab/motion_catalog.py),
[message catalogs](../source/logixlab/message_catalog.py) and
[device interface](../source/logixlab/device_io.py). The existing runtime,
Structured Text, AOI, call, numeric-layout, string, task and protocol tests provide
separate model-level checks.

Instruction names were checked against the installed Studio v35 instruction-set
and A–Z indexes; vendor help files and private projects are not redistributed.
The reference list includes language aliases, SFC elements and product-specific
families; it is not a denominator for a percentage-complete claim. Instructions
added by project AOIs are counted separately from the 118 built-in RLL entries.
Update both this matrix and the instruction inventory when capabilities change.

[REAL-result math](real-destination-math.md) additionally selects float32
inputs and result for arithmetic, XPY and eleven unary forms, across all nine
integer/REAL source types and bounded integer/finite floating constants.
LREAL result rules and other destination/consumer profiles remain separate.

[Array-index expressions](array-index-expressions.md) add division and integer
bitwise operators with DINT intermediates, plus exact single-tag indices for
all eight integer types. Existing consumer-specific reference rules remain.

[Array-index functions](array-index-functions.md) additionally qualify FRD, TOD
and SQR within existing references using checked DINT arguments/results. Viewer
snapshots share the forms; generic BCD expressions and native parity remain separate.

[Sequencer source types](sequencer-sources.md) qualify narrow SQL/SQI payloads,
complete source patterns and dedicated guards; SQO output remains DINT.

[BCD CPT expressions](cpt-bcd.md) qualify FRD/TOD with narrow integer
arguments/results, composition, lazy selection and AOI rollback. Other consumers,
REAL/wide mixtures and native numerical/status/fault/lifecycle parity remain separate.

[BCD CMP expressions](cmp-bcd.md) qualify FRD/TOD in narrow integer
comparisons and eager Boolean composition, with lazy rung selection and AOI
rollback. Wider/REAL/string mixtures, other consumers and native parity remain separate.

[BCD FAL/FSC expressions](file-bcd.md) add narrow FRD/TOD conversions to
existing ALL/numeric/INC transforms and searches, including lazy progress paths,
AOI arrays and rollback. Wider/REAL mixtures, ST and native parity remain separate.

[LREAL CPT results](lreal-results.md) now convert the final binary64 value to
all eight integer types or finite REAL/LREAL with checked ranges. Other forms
and native equivalence retain separate limits.

[LREAL floating constants](lreal-literals.md) now support unsuffixed REAL and
explicit floating L/l suffixes in direct ladder CPT/CMP. Other consumers and
native precision/status/fault/lifecycle qualification remain separate.

Direct ladder CPT/CMP now accept matching decimal L/U/UL constants through the
full LINT/UDINT/ULINT ranges, including exact arithmetic, comparisons and bitwise
forms. See [integer constants](ladder-integer-literals.md). Mixed typed forms,
other consumers and native precision/status/fault/lifecycle parity remain open.

[Typed integer constants in LREAL CPT/CMP](lreal-integer-literals.md) now accept
decimal L/U/UL forms, checking declared integer range before conversion to
binary64. An LREAL tag/literal or destination must select this profile; integer
constants alone retain exact integer rules. Other consumers, typed radix forms
and native numerical/status/fault/lifecycle parity remain separate.

[Decimal L/U/UL constants in FAL/FSC](file-integer-literals.md) now cover
matching LINT/UDINT/ULINT expressions, with exact arithmetic/comparisons and
existing ALL/numeric/INC progress, lazy selection and whole-advance rollback.
Mixed typed forms, floating/radix/file-argument expansion and native parity
remain separate.

[Typed MOV constants](typed-mov-literals.md) now use decimal L/U/UL integer
sources or finite LREAL floating constants, checked before existing numeric
conversion. The viewer retains integer digits and declared literal types.
Other arguments/consumers, typed radix forms and native parity remain separate.

Ladder CPT/CMP/FAL/FSC also support [signed DINT radix words in integer expressions](ladder-wide-expressions.md#unsuffixed-dint-radix-expressions),
with existing integer ranges, file progress and transactional rollback. Default,
ST and index parsing are unchanged; native arithmetic/status parity is unverified.

[Homogeneous wide BCD expressions](cpt-bcd.md#wide-integer-expressions) separately
qualify FRD/TOD in CPT/CMP/FAL/FSC for USINT, UINT, UDINT, LINT and ULINT, using
their selected 8/16/32/64-bit software conversion widths. Mixed numeric tag
widths, REAL/LREAL, ST/index expansion and native parity remain excluded.

[Homogeneous wide expression roots and powers](ladder-wide-expressions.md#integer-roots-and-powers)
separately qualify integer SQR and nonnegative bounded `**` in CPT/CMP/FAL/FSC.
USINT/UINT/UDINT/LINT/ULINT use exact integer calculations; mixed numeric tags,
ST/index expansion and native arithmetic/status parity remain excluded.

[Mixed integer roots and powers](ladder-wide-expressions.md#mixed-integer-roots-and-powers)
qualify compatible common-range tags in CPT/CMP/FAL/FSC, including LINT bases
with DINT exponents. Full source ranges, common-type arithmetic subtrees and
checked exponent/result bounds remain required; native parity is unverified.

[LREAL radix constants](lreal-integer-literals.md#radix-constants) qualify existing
binary/octal/hex DINT and typed L/U/UL words in CPT/CMP/FAL/FSC. Declared ranges
precede binary64 conversion; default/ST/index parsing and native parity remain separate.

[Standalone LREAL radix sources](lreal-math-literals.md#radix-sources) qualify
binary/octal/hex DINT and typed L/U/UL words in nineteen math forms. An explicit
binary64 selector is required; REAL/integer-only and other consumers retain
their contracts. Declared ranges precede conversion; native parity is unverified.

Explicit LREAL ladder relations and LIM also accept declared-width binary/octal/
hexadecimal integer thresholds. Integer-only and REAL-only profiles stay separate;
see [radix comparison constants](lreal-comparison-literals.md#radix-integer-thresholds).

[REAL radix sources](real-radix-math.md) extend nineteen standalone ladder math
forms and REAL-tag relations/LIM with declared-width decoding before float32
conversion. Integer-only, expressions/ST and native qualification remain separate.

[Selected SINT/INT/DINT results](real-narrow-results.md) extend the common REAL
calculation profile across nineteen ladder math forms. Source precision precedes
calculation; destination rounding/ranges and existing lazy/atomic checks remain.

[Unsuffixed floating comparison constants](real-comparison-literals.md) select
REAL relations/LIM without a REAL tag, including constant-only calls and mixed
integer inputs. LREAL priority and exact integer-only comparisons remain separate.

[Selected REAL expressions](real-expressions.md) add wide integer tags and typed
decimal/radix constants to CPT/CMP/FAL/FSC with float32 intermediates. Eleven
math functions also select REAL without a floating operand; ABS/SQR retain their
existing exact integer paths. LREAL priority, exact integer consumers and existing FAL overflow/retry remain separate.

[Mixed floating/string conditions](real-expressions.md#string-conditions-alongside-numeric-math)
add built-in STRING and declared user-string lexical relations to selected REAL
and LREAL CMP/FSC, retaining eager required operands and existing file progress.
String math/literals and native numerical/status/fault/layout parity remain separate.

[Exact integer/string conditions](ladder-wide-expressions.md#string-conditions-with-exact-integer-math)
now combine integer arithmetic and STRING/user-string lexical relations in
CMP/FSC, preserving source-selected widths, values above 2^53, eager required
operands, existing ALL/numeric/INC state and whole-advance rollback. ST/string
math/literals and native numerical/status/fault/layout parity remain separate.

[Time/date CMP/FSC conditions](time-date-conditions.md) now compare temporal
tags within duration or timestamp families using exact nanoseconds, with BOOL and
STRING/user-string composition. Existing lazy references, eager required sides,
ALL/numeric/INC progress and whole-advance rollback remain. Temporal literals,
arithmetic in expressions, numeric mixtures and native parity remain separate.

[Typed temporal CMP/FSC thresholds](time-date-conditions.md#typed-thresholds-and-dates)
now accept bounded T32/T/LT/DT/LDT literals, including negative durations,
fractional dates, UTC offsets and constant-only conditions. Exact nanosecond
comparisons, eager operands, existing file progress and rollback remain; generic,
ST/index/CPT/FAL temporal expressions and native parity stay separate.

[Temporal expression arithmetic](time-date-conditions.md#temporal-arithmetic-and-results)
adds bounded exact duration/date addition and subtraction across CPT/CMP/FAL/FSC.
CPT/FAL time/date results require the matching family, exact destination ticks
and declared range; temporal failures roll back the advance. ST/FBD/SFC,
unsupported operators and native parity remain separate.

[Checked integer input conversions](scalar-math.md#checked-integer-input-conversions)
extend seven standalone ladder arithmetic forms to narrower/non-covering integer
results when every required input and result fits. Declared-type preflight stays
structural; live range checks and whole-advance rollback preserve exact values.
Other consumers and native overflow/status/fault behavior remain separate.
