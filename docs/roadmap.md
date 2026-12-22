# Roadmap

Prioritize core execution across **ladder, Structured Text, FBD and SFC**.
Fill missing execution paths and validate mixed-language projects before
expanding detailed operands, edge cases and native conformance.

Version `26.1222.145952` resolves fixed SFC action indicator aliases for live monitoring.

Version `26.1222.145308` shows live SFC status for aliased and typed-index backing tags.

Version `26.1222.144856` matches stored SFC actions and their Reset actions by fixed backing address.

Version `26.1222.144548` resolves SFR targets by fixed backing address so aliases and equivalent literal subscripts select the same chart position.

Version `26.1222.144241` accepts fixed typed SFC backing subscripts and blocks aliases that can change the chart state address.

Version `26.1222.143754` identifies TRN or TRUNC and both declared types when an ST integer assignment truncates a nonfinite tag.

Version `26.1222.143440` identifies the FBD truncation instruction and types when TRN or TRN_F encounters a nonfinite source.

Version `26.1222.143116` reports both declared types when a direct ST assignment sends a nonfinite value to an integer.

Version `26.1222.142720` identifies the FBD wire and destination type when a nonfinite value cannot be converted to an integer.

Version `26.1222.142350` reports invalid nonfinite AOI-to-integer transfers as parameter errors and updates STOR rollback fixtures to use malformed decimals.

Version `26.1222.141938` defers the numeric COP/CPS transfer limit in ST loops until indirect selections are resolved.

Version `26.1222.141613` uses the fixed destination range for COP/CPS in ST loops when both the source index and count can change.

Version `26.1222.141102` checks ST loop bounds against the maximum fixed SRT window along the selected dimension.

Version `26.1222.140755` checks the remaining destination elements for a variable-length numeric or record FLL with a fixed start in an ST loop.

Version `26.1222.140511` checks variable-length record COP/CPS against the shorter fixed region in ST loops.

Version `26.1222.140144` limits variable-length numeric COP/CPS writes to the shorter fixed region in ST loops and recognizes literal zero as an empty write.

Version `26.1222.135828` checks the maximum fixed COP/CPS destination range when the source index changes.

Version `26.1222.135429` checks enclosing parent arrays for numeric COP/CPS with an indirect destination in an ST loop.

Version `26.1222.135043` recognizes fixed module-style tag addresses when checking instruction writes against ST loop bounds.

Version `26.1222.134755` recognizes case-insensitive `Program:` qualifiers when validating fixed alias addresses.

Version `26.1222.134442` follows fixed aliases when checking clipped COP/CPS record writes against ST loop bounds and steps.

Version `26.1222.134136` uses the clipped FLL range through fixed alias chains when checking ST loop bounds and steps.

Version `26.1222.133824` allows ST loop bounds to read sibling records when SRT has a fixed array-member address.

Version `26.1222.133439` uses the shared fixed-address check to determine which numeric COP/CPS destination cells can overlap Structured Text loop bounds.

Version `26.1222.133043` treats standalone typed decimal and radix array subscripts as fixed addresses when validating FBD outputs and ST loop counters.

Version `26.1222.132600` routes DINT power overflow in ladder array subscripts through the existing Type 4 Code 20 recovery path.

Version `26.1222.132249` accepts TRN and TRUNC in ladder and Structured Text integer array subscripts.

Version `26.1222.132022` accepts SQRT alongside SQR in ladder and Structured Text array subscripts.

Version `26.1222.131753` supports checked integer powers in ladder and ST array subscripts.

Version `26.1222.131513` supports typed radix literals in ladder and ST subscripts.

Version `26.1222.131147` samples wide integer subscript references once per evaluation before arithmetic.

Version `26.1222.130933` supports checked integer ABS in ladder and ST array subscripts.

Version `26.1222.130628` evaluates checked integer MOD in ladder and ST array subscripts.

Version `26.1222.105951` runs exact integer SQR and homogeneous-width FRD/TOD in wide ladder and ST array subscripts.

Version `26.1222.105615` applies shared zero-extension rules to compatible mixed-width integer masks in ladder and ST subscripts.

Version `26.1222.104754` evaluates checked wide integer subscript arithmetic on the shared ladder and ST address path.

Version `26.1222.104137` supports signed and unsigned wide integer counters and bounds in Structured Text FOR loops.

Version `26.1222.103609` forwards stored NaN and signed infinity through direct Structured Text assignments between floating-point tags.

Version `26.1222.103251` supports exact precision changes and raw date ticks on copied ladder and ST AOI parameters.

Version `26.1222.102930` extends copied ladder and ST AOI Input tags to signed and unsigned integer and floating-point conversions.

Version `26.1222.102630` extends copied ladder and ST AOI Outputs to signed and unsigned integer and floating-point conversions.

Version `26.1222.102319` preserves floating exceptions across copied ladder and ST AOI parameters and supports REAL/LREAL output conversions.

Version `26.1222.101950` forwards stored NaN and signed infinity through nested FBD AOI floating-point pins.

Version `26.1222.101654` forwards stored NaN and signed infinity across FBD subroutine wires between floating-point tags.

Version `26.1222.101311` publishes FBD SBR and JSR output pins through exact time/date conversions.

Version `26.1222.101041` applies exact time/date wire conversions before FBD JSR and RET parameter writes.

Version `26.1222.100805` applies shared numeric wire conversions before FBD JSR and RET parameter writes.

Version `26.1222.100454` lets writable FBD AOI InOuts and wired JSR/RET parameters share an array and checks their live write destinations.

Version `26.1222.100124` passes fixed and indexed time/date cells by reference through nested FBD AOIs.

Version `26.1222.095808` adds fixed signed-integer bit references and exact wide integer literals inside FBD AOIs.

Version `26.1222.095142` converts time and date wire values through nested FBD AOIs.

Version `26.1222.094611` protects active Structured Text FOR counters during AOI input copy and Structured Text body writes.

Version `26.1222.094043` checks reached Structured Text writes in nested callees against active caller FOR counters.

Version `26.1222.093637` checks SBR and RET destination writes in nested calls from Structured Text FOR loops.

Version `26.1222.093343` protects active Structured Text FOR counters from same-value RET writes to captured destinations.

Version `26.1222.093034` protects active Structured Text FOR counters from ALM status writes.

Version `26.1222.092747` protects active Structured Text FOR counters against both PIDE status words.

Version `26.1222.092508` protects active Structured Text FOR counters against modeled IMC, CC, and MMC status writes.

Version `26.1222.092200` protects active Structured Text FOR counters against POSP status and RMPS status and segment writes.

Version `26.1222.091811` protects active Structured Text FOR counters against PI and SOC status writes.

Version `26.1222.091533` protects active Structured Text FOR counters from D2SD and D3SD status writes.

Version `26.1222.091228` checks active Structured Text FOR counters against reached ESEL and SRTP writes.

Version `26.1222.090917` protects active Structured Text FOR counters from FGEN and DEDT status writes.

Version `26.1222.090624` protects active Structured Text FOR counters from INTG, TOT, and DERV status writes.

Version `26.1222.090322` protects active Structured Text FOR counters from rate and filter status writes.

Version `26.1222.090007` protects active Structured Text FOR counters from SCL, HLL, and PMUL status writes.

Version `26.1222.085229` protects active Structured Text FOR counters from BTDT, MVMT, MAVE, and MSTD outputs.

Version `26.1222.084930` checks only written bytes for Structured Text literal and cross-type string assignments in FOR loops.

Version `26.1222.084617` guards active Structured Text FOR counters from string result writes and preserves unused DATA bytes.

Version `26.1222.084221` protects active Structured Text FOR counters from timer and CTUD writes.

Version `26.1222.083911` extends Structured Text FOR counter protection to GSV configuration, status, and message attributes.

Version `26.1222.083501` protects active Structured Text FOR counters from GSV audit, clock, and timing writes.

Version `26.1222.083020` checks live SRT windows against active Structured Text FOR counters.

Version `26.1222.082634` checks live COP and CPS destination ranges against active Structured Text FOR counters.

Version `26.1222.082027` checks live FLL destination ranges against active Structured Text FOR counters.

Version `26.1222.081623` checks writable indexed AOI InOut bindings against active Structured Text FOR counters.

Version `26.1222.081031` guards indexed AOI Output copies in Structured Text FOR loops.

Version `26.1222.075914` supports read-only and unbound AOI arguments in Structured Text FOR bodies.

Version `26.1222.074702` preserves omitted string data in same-type Structured Text assignments.

Version `26.1222.074046` checks indexed scalar instruction destinations against active Structured Text FOR counters.

Version `26.1221.135811` preserves [SFC text boxes and attachments](sequential-function-charts.md#chart-comments) in the Logic Monitor.

Version `26.1221.131021` protects [Structured Text FOR counters](execution-model.md#indirect-structured-text-for-operands)
from body assignments and nested loops that select the same counter, including packed-bit writes.

Version `26.1221.124805` checks the [active Structured Text FOR counter across each JSR](execution-model.md#subroutine-calls-in-structured-text-for-loops),
including indexed counters reached through nested calls and aliases.

Version `26.1221.121704` extends [FBD feedback](function-blocks.md#feedback-lab) to JSR
enable and parameter inputs and wired RET sources.

Version `26.1221.120328` lets [FBD input references latch tags that JSR and RET wires update](function-blocks.md#wired-subroutine-parameters),
including when the transfer changes the array index.

Version `26.1221.115843` allows [FBD wired parameters and output references](function-blocks.md#wired-subroutine-parameters)
to write distinct cells in the same array and rolls back an advance if selected cells overlap.

Version `26.1221.114853` supports [indexed SFC subroutine parameters](sequential-function-charts.md#parameters-on-a-called-chart).
Called charts can receive into selected cells and return from cells selected after the chart runs.

Version `26.1221.114325` supports [wire-driven indexed JSR inputs and RET sources](function-blocks.md#wired-subroutine-parameters).
The diagram and routine call use the same cells even when a wire changes an index.

Version `26.1221.113427` supports [indexed JSR and SBR output wires](function-blocks.md#wired-subroutine-parameters).
They read the cells selected by the shared routine transfer even if the index changes.

Version `26.1221.112542` preserves [NaN and signed infinity through FBD output references](function-blocks.md#numeric-wire-conversions),
including REAL/LREAL conversions and indexed output tags.

Version `26.1221.111430` handles [NaN and signed infinity in FBD LIM and LIM_F](fbd-comparisons.md).
NaN yields false in both forms and clears the LIM block's EnableOut.

Version `26.1221.110753` preserves [independent integer and floating comparisons](numeric-comparisons.md#mixed-numeric-conditions)
inside Ladder CMP and FSC using the same grouping as Structured Text.

Version `26.1221.105057` preserves [wide integer TRUNC results](wide-st.md#integer-truncation)
in ST assignments, CASE selectors and SFC transitions.

Version `26.1221.104035` runs [floating math functions with wide integer inputs](wide-st.md#floating-math-functions-with-integer-inputs)
in Structured Text and SFC transitions using the shared REAL evaluator.

Version `26.1221.102635` implements the [FBD DIV zero-divisor result](fbd-arithmetic.md).
DIV and DIV_F return the typed dividend and record a minor fault in a scheduled program.

Version `26.1221.101412` implements the [FBD MOD zero-divisor result](fbd-conversions.md).
MOD and MOD_F publish zero and record a minor fault in a scheduled program.

Version `26.1221.100524` supports [NaN and signed infinity in binary FBD comparisons](fbd-comparisons.md).
Both record-backed blocks and tagless functions produce Boolean results.

Version `26.1221.095700` supports [REAL and LREAL inputs to tagless FBD bitwise functions](function-blocks.md#tagless-logic-function-lab)
using the same integer conversion as ladder.

Version `26.1221.094852` uses [the first decimal group for STOR](string-conversions.md#decimal-and-real-policy)
when followed by E/e, including in a partially exported ladder string.

Version `26.1221.094324` supports [jumps out of an enabled MCR zone and to a labeled opener](master-control.md#jumps-and-labels).
The opening rung still evaluates its gate when reached by a jump.

Version `26.1221.093858` runs [RET, TND and BRK inside ladder MCR zones](master-control.md#return-temporary-end-and-loop-break).
Forced-false input suppresses the transfer.

Version `26.1221.093409` supports [conditional and routine-end MCR zones](master-control.md).
MCR toggles false scanning on false input, and the override clears on routine return.

Version `26.1221.092453` supports [incremental FAL and FSC saved between rung edges](file-incremental.md#resume-an-enabled-saved-control).
A rearmed control resumes at the next element on the first true scan.

Version `26.1221.092034` restores [incomplete saved FSC matches in INC mode](file-incremental.md#resume-a-saved-fsc-match).
The search waits for inhibit clear and a new rung edge before reading the next element.

Version `26.1221.091614` lets [incremental FAL and FSC resume clean enabled saves](file-incremental.md#resume-an-enabled-saved-control).
The next element waits for an observed false scan followed by a true scan.

Version `26.1221.090747` lets [Structured Text CASE select ELSE for stored NaN and infinity](st-case-selection.md#execution-and-faults).
The direct selector uses the same ordering as floating comparisons.

Version `26.1221.090252` preserves [the type of each comparison in a Structured Text condition](execution-model.md#mixed-numeric-comparisons-in-boolean-conditions).
Integer masks and exact LINT comparisons can run alongside REAL and LREAL checks.

Version `26.1221.085218` adds [Structured Text assignments between string types](string-operations.md#structured-text-assignments-between-string-types).
They reuse the bounded text copy from Ladder MOV.

Version `26.1221.084456` adds [ISNAN and ISINF to Ladder CMP and FSC expressions](numeric-comparisons.md#isnan-and-isinf-in-cmp-and-fsc-expressions).
The expressions reuse the standalone tests for stored REAL and LREAL values.

Version `26.1221.083949` lets [Ladder CMP and FSC combine time/date and numeric comparisons](time-date-conditions.md).
They share the expression handling used in Structured Text and keep each comparison's precision.

Version `26.1221.083136` lets [time/date and numeric comparisons share an ST condition or SFC transition](time-date-conditions.md#structured-text-time-and-date-comparisons).
Each comparison keeps its operand type and precision.

Version `26.1221.081729` adds [NaN and infinity comparisons in Structured Text and SFC](numeric-comparisons.md#structured-text-and-sfc-comparisons).
Mixed-language projects can compare exceptional REAL or LREAL values produced by ladder math.

Version `26.1217.125051` adds [cyclic updates to the local peer relay](device-io.md#cyclic-produced-tag-updates).
The receiving tag's RPI sets the cadence for data-only delivery on the producer's simulated clock.

Version `26.1217.124512` adds a [local peer relay](device-io.md#relay-between-two-logixlab-sessions).
It forwards committed IOT snapshots into a second LogixLab session and reports the consumer receipt.

Version `26.1217.123756` accepts [simulated Consumed tag deliveries](device-io.md#deliver-a-consumed-tag).
Explicit notifications can release the associated Event task, including repeated sends of identical values.

Version `26.1217.123023` publishes [produced-tag IOT captures](device-io.md#produced-tag-event-captures)
in the Device I/O feed after successful ladder and Structured Text scans.

Version `26.1217.122308` releases [module input Event tasks](event-tasks.md#simulated-module-input-changes)
from committed Device I/O changes using the shared priority, timeout and rollback rules.

Version `26.1217.121323` admits [already-modeled module tags in Program connections](task-scheduling.md#module-tags-in-program-connections).
Input image fields can feed logic and Output publications reach simulated task-end output samples.

Version `26.1217.120409` distinguishes [Public and Output sources sharing storage](task-scheduling.md#program-parameter-connections).
A preempting Event can sample a live Public alias and a completed Output alias to the same tag.

Version `26.1217.115908` preserves [scan-entry Input values when refreshes overlap a source](task-scheduling.md#program-parameter-connections).
Input connections with shared backing storage produce the same values in either connection order.

Version `26.1217.115432` preserves [completed Output values across overlapping publication sources](task-scheduling.md#program-parameter-connections).
Controller and Public destinations and constant InOuts receive the same sampled value regardless of connection order.

Version `26.1217.114852` follows [controller alias chains through Public parameters](task-scheduling.md#program-parameter-aliases).
Buffered and live connections use the same canonical controller address.

Version `26.1217.114424` resolves [fixed controller aliases in Program connections](task-scheduling.md#program-parameter-aliases).
Buffered Inputs, Output publications, and live InOuts use the resolved controller storage.

Version `26.1217.113541` supports [nested timer, counter and one-shot records through Program InOuts](task-scheduling.md#program-inout-bindings).
Programs can share the entire user-defined type and bind individual fixed members.

Version `26.1217.113058` runs [timer, counter and one-shot records through Program InOuts](task-scheduling.md#program-inout-bindings).
Structured Text and FBD update the bound record and roll back its execution state after a fault.

Version `26.1217.112504` resolves [MSG payloads through Program InOut bindings](ladder-message.md).
Same-named Program-local tags are kept separate from the bound controller buffers.

Version `26.1217.111838` binds [configured MESSAGE controls to Program InOuts](ladder-message.md#program-inout-connections).
Ladder, Structured Text and called ladder AOIs share the same message queue and status.

Version `26.1217.110823` validates [same-usage Program aliases](task-scheduling.md#program-parameter-aliases).
Project mode catches overlapping Local storage even when aliases have no connections.

Version `26.1217.110127` adds [wide integer and time/date parameter aliases](task-scheduling.md#program-parameter-aliases).
Buffered and direct aliases preserve exact values, including LDT nanoseconds and full-width ULINTs.

Version `26.1217.093008` adds [direct reads of scalar Output aliases](task-scheduling.md#program-parameter-aliases).
A direct Output read sees the last completion while a Public alias to the same backing tag sees the live value.

Version `26.1217.092455` adds [buffered scalar Output aliases](task-scheduling.md#program-parameter-aliases).
Preempting consumers see completed values while producers write their backing tags.

Version `26.1217.092028` adds [scalar Input aliases](task-scheduling.md#program-parameter-aliases).
Connections refresh local backing fields, and the write guard follows the resolved address.

Version `26.1217.091547` supports [Public parameter aliases](task-scheduling.md#program-parameter-aliases) in connections.
Buffered copies and InOut bindings resolve fixed aliases to their backing storage.

Version `26.1217.090855` supports [direct Program Output reads](task-scheduling.md#direct-program-parameter-access).
A preempting Event samples the last completed Output, including array elements and packed bits.

Version `26.1217.085955` adds [direct Program parameter access](task-scheduling.md#direct-program-parameter-access).
Ladder, ST, FBD and SFC can use the same live Input and Public parameters without connection rows.

Version `26.1217.085018` validates [Program Output destinations](task-scheduling.md#program-parameter-connections).
A Program can publish to disjoint fields or bits. Different Programs can publish to shared storage in completion order.

Version `26.1217.084425` binds [Program InOuts to Input parameters](task-scheduling.md#program-inout-bindings).
An InOut can read the refreshed Input and write unconnected fields. Buffer connections own their destination fields.

Version `26.1217.083501` publishes [completed Program Outputs to constant InOuts](task-scheduling.md#program-inout-bindings).
A preempting consumer reads the prior Output until the producer finishes.

Version `26.1217.082456` adds [read-only Program InOut bindings](task-scheduling.md#program-inout-bindings).
They read live controller and Public values and reject writes through aliases.

Version `26.1217.081859` binds [writable Program InOuts](task-scheduling.md#program-inout-bindings)
to live controller and Public values, including matching arrays and fixed members.

Version `26.1217.081057` connects [fixed Program fields, array elements and bits](task-scheduling.md#program-parameter-connections).
Independent fields can take separate sources, with preflight checking for overlapping Inputs.

Version `26.1217.080348` adds [whole-array, string and UDT Program transfers](task-scheduling.md#program-parameter-connections).
A preempting Event task reads the previous record even when the producer already changed a member.

Version `26.1217.075500` runs [scalar Program parameter connections](task-scheduling.md#program-parameter-connections).
A mixed project passes a ladder coil through Structured Text and FBD into an SFC transition.

Version `26.1217.074318` follows [aliased ST FOR limits and increments](execution-model.md#indirect-structured-text-for-operands).
The loop protects selectors in their declaring scope and checks the live counter address after reselection.

Version `26.1217.073702` resolves [indexed routine aliases](indirect-routine-calls.md#indexed-ladder-sbr-and-ret)
before checking live JSR, SBR and RET operand overlap in ladder and Structured Text.

Version `26.1217.072336` adds [`ATAN2`](math-operations.md#two-argument-arctangent)
to ladder, Structured Text and tagless Function Block Diagram expressions.

Version `26.1216.085008` distinguishes [independent record members in ST FOR loops](execution-model.md#indirect-structured-text-for-operands).
Preflight allows result writes and protects limit members across candidate array positions.

Version `26.1216.081854` runs [indexed ST FOR operands inside nested AOIs](execution-model.md#indirect-structured-text-for-operands).
A Periodic ladder call passes a UDT array through nested InOut bindings.

Version `26.1216.080905` [renders alarm message variables](tag-based-alarms.md#review-recent-alarm-events)
from recorded event values and preserves the original templates in exports.

Version `26.1216.080341` imports [localized alarm messages, classes, and groups](tag-based-alarms.md#review-recent-alarm-events)
for direct and inherited tag-based alarms.

Version `26.1216.075206` captures [associated tag values with alarm events](tag-based-alarms.md#review-recent-alarm-events)
from direct definitions and inherited AOI and UDT alarms.

Version `26.1216.074022` records [alarm fault and recovery events](tag-based-alarms.md#review-recent-alarm-events)
with the status word before and after each change.

Version `26.1215.143816` captures [sampled inputs and severity with alarm events](tag-based-alarms.md#review-recent-alarm-events),
including applicable trip values, limits, deviation targets, and rates in the export.

Version `26.1215.143352` [exports alarm history](tag-based-alarms.md#review-recent-alarm-events)
from Coverage and includes alarm state and events in simulation snapshots.

Version `26.1215.143041` shows [recent alarm events](tag-based-alarms.md#review-recent-alarm-events)
in Coverage at the simulated times when changes committed.

Version `26.1215.142611` adds [individual alarm operator controls](tag-based-alarms.md#operate-an-individual-alarm-from-coverage)
in Coverage, with pending command reads available to PLC logic.

Version `26.1215.142028` lets PLC logic [change a digital alarm's trip value](tag-based-alarms.md#change-the-digital-trip-value)
using the shared tag-based alarm evaluator.

Version `26.1215.141744` lets PLC logic set the [requested and maximum shelf durations](tag-based-alarms.md#change-how-long-an-alarm-is-shelved)
used by Coverage for shelving and reshelving.

Version `26.1215.141415` writes [alarm acknowledgment and latching settings](tag-based-alarms.md#change-acknowledgment-and-latching)
from ladder, Structured Text, and FBD through the shared alarm evaluator.

Version `26.1215.135943` reads the [highest-severity alarm's name and type](tag-based-alarms.md#read-the-highest-severity-alarm)
from the same alarm sets in ladder and Structured Text.

Version `26.1215.135205` exposes [tag-based alarm diagnostics](tag-based-alarms.md#diagnose-alarm-inputs-and-settings)
in PLC logic and Coverage, with writable input quality and severity.

Version `26.1215.134809` exposes [tag-based alarm timestamps](tag-based-alarms.md#read-alarm-timestamps)
as LINT UTC microseconds. Delayed activation retains its first detection timestamp.

Version `26.1215.133732` wires [alarm inputs and outputs in Function Block Diagram](tag-based-alarms.md#wire-alarms-in-function-block-diagram)
through the same attribute model used by ladder and Structured Text.

Version `26.1215.133243` evaluates [simple alarm expressions](tag-based-alarms.md#use-alarms-in-expressions)
in Structured Text and SFC transitions with the same typed alarm readers.

Version `26.1215.132813` runs [individual alarm program commands](tag-based-alarms.md#command-an-individual-alarm)
from ladder coils and Structured Text assignments. Acknowledgment and reset consume a rising edge.

Version `26.1215.132408` [tunes tag-based alarm settings from logic](tag-based-alarms.md#tune-an-alarm-from-logic)
with ladder MOV and Structured Text assignments. A failed advance restores the prior settings.

Version `26.1215.131755` reads [tag-based alarm status and set counts](tag-based-alarms.md#read-alarm-state-from-logic)
from ladder contacts and MOV, and direct Structured Text operands including AOI-local reads.

Version `26.1215.131022` runs [ASO inside Add-On Instructions](tag-based-alarms.md#aso-inside-add-on-instructions)
in ladder and Structured Text. The instruction can target the current instance or a nested alarm set.

Version `26.1215.130343` runs [inherited alarms on nested UDT and AOI records](tag-based-alarms.md#alarms-on-nested-records).
Saved settings and ASO use the nested instance path.

Version `26.1215.125816` runs [inherited alarms on structured arrays](tag-based-alarms.md#alarms-on-array-elements).
Each element has independent settings and state. ASO can target an element or the entire array.

Version `26.1215.125229` runs [inherited tag-based alarms](tag-based-alarms.md#inherited-definitions)
on scalar UDT and AOI tags with independent instance settings and state.

Version `26.1215.123919` adds [timed shelving for tag-based alarms](tag-based-alarms.md#timed-shelving)
with an operator control in Coverage and ASO operation 4 for unshelving.

Version `26.1215.123331` evaluates [tag-based rate-of-change alarms](tag-based-alarms.md#rate-of-change-conditions)
from successive 500 ms samples and reports the signed rate.

Version `26.1215.122848` evaluates [tag-based deviation alarms](tag-based-alarms.md#deviation-conditions)
against a live target on the shared alarm schedule.

Version `26.1215.122458` evaluates [analog level conditions from L5X](tag-based-alarms.md#analog-level-conditions)
on the existing tag-based alarm schedule, including deadband and ASO.

Version `26.1215.121700` adds [Alarm Set Operation in ladder and ST](tag-based-alarms.md#alarm-set-operation)
for modeled discrete conditions. The next alarm evaluation consumes queued requests.

Version `26.1215.120850` imports [discrete tag-based alarms](tag-based-alarms.md)
from L5X and evaluates them every 500 ms in project simulation.

Version `26.1215.115854` runs [digital and analog alarms in ST and FBD](ladder-alarm.md#structured-text-and-function-block-diagram),
using the ladder alarm evaluators and exposing the documented inputs for each language.

Version `26.1215.114549` loads [HMI Button Control](hmi-button.md) tags from
L5X and shares simulated button execution across ladder, Structured Text and FBD.

Version `26.1215.113951` uses [partial string comparisons in ladder time/date conditions](time-date-conditions.md)
for scheduled CMP and FSC.

Version `26.1215.113408` combines [exact time/date comparisons](time-date-conditions.md#structured-text-time-and-date-comparisons)
with BOOL and string relations in Structured Text and SFC transitions.

Version `26.1215.113032` combines [string and numeric relations](string-operations.md#structured-text-comparisons-with-partial-strings)
in ST and SFC conditions that use wide integers, REAL or LREAL.

Version `26.1215.112649` shares [partial string comparisons](string-operations.md#structured-text-comparisons-with-partial-strings)
across ladder, Structured Text and SFC transitions.

Version `26.1215.111927` supports [SINT and INT bitwise operands](wide-st.md#narrow-signed-bitwise-operands)
in DINT-width Structured Text expressions, including CASE and SFC transitions.

Version `26.1211.232724` runs [mixed-width bitwise CASE selectors](st-case-selection.md#selectors-with-mixed-integer-widths)
through the same evaluator as other Structured Text expressions.

Version `26.1211.232224` supports [mixed-width AND, OR and XOR in Structured Text](wide-st.md#mixed-width-bitwise-expressions)
with range-preserving promotion and zero extension of narrower tag patterns.

Version `26.1211.231748` supports [checked integer assignments across types](wide-st.md#integer-assignments)
in Structured Text, preserving the expression's calculation width.

Version `26.1211.231225` supports [mixed-width integer expressions in Structured Text](wide-st.md#mixed-integer-expressions)
when the promoted source type preserves each operand's declared range.

Version `26.1211.230134` adds [MSG in Structured Text](ladder-message.md#structured-text-message-calls).
ST requests share the simulated ladder message queue and continue when the statement is skipped.
This version also restores ladder AOI prescan recovery when a parameter address
depends on an array index omitted from the project export.

Version `26.1211.225532` supports [IOT in Structured Text](device-io.md#immediate-output-captures)
through the shared immediate output snapshot model. A fault before commit discards the pending capture.

Version `26.1211.225012` handles [ST comments in SFC expressions](sequential-function-charts.md#computed-timer-presets)
for transitions, transition calls, timer presets and alarm limits.

Version `26.1211.224415` adds [numeric wire conversions for FBD AOIs](function-blocks.md#numeric-wire-conversions),
including feedback from a prior output to an input of a different numeric type.

Version `26.1211.224005` lets [fixed and indexed FBD InOut arguments](function-blocks.md#indexed-inout-arguments)
write distinct elements of the same array. A collision rolls back the scan.

Version `26.1211.223543` lets [indexed FBD outputs](function-blocks.md#indexed-output-references)
share arrays with fixed writable AOI InOut arguments and checks the resolved addresses at publication.

Version `26.1211.223219` lets [fixed FBD output references](function-blocks.md#indexed-output-references)
share arrays with indexed AOI InOut arguments and reports colliding writes.

Version `26.1211.222915` lets [FBD input references](function-blocks.md#indexed-inout-arguments)
latch a value before an AOI writes to the same scalar or indexed element.

Version `26.1211.222601` lets [indexed FBD outputs](function-blocks.md#indexed-output-references)
write distinct elements of an array used by an indexed writable AOI InOut.

Version `26.1211.222252` lets [writable indexed FBD InOut arguments](function-blocks.md#indexed-inout-arguments)
share a base array and checks their selected elements for collisions during execution.

Version `26.1211.221835` extends [indexed FBD InOut arguments](function-blocks.md#indexed-inout-arguments)
to nested calls that select an element of an AOI-local or passed-in array.

Version `26.1211.221452` adds [indexed FBD AOI arguments](function-blocks.md#indexed-inout-arguments).
Program calls bind scalar InOut parameters to the active array element.

Version `26.1211.220951` supports [indexed local arrays in FBD AOIs](function-blocks.md#add-on-instruction-lab).
Subscripts use the active instance. Reads latch at entry and writes publish after the blocks.

Version `26.1211.220553` adds [indexed FBD outputs](function-blocks.md#indexed-output-references).
The routine checks resolved destinations for collisions before publishing its outputs.

Version `26.1211.220155` adds [indexed FBD inputs](function-blocks.md#indexed-input-references).
Program routines latch the selected scalar using the current integer subscript.

Version `26.1211.215620` runs [FBD sheets with text boxes and attachments](function-blocks.md#supported-graph).
The viewer retains notes and their links to drawing elements.

Version `26.1211.215026` lets [FBD input references latch backing-tag members](function-blocks.md#feedback-lab).
Each routine call samples the entry value, including reads through a fixed alias.

Version `26.1211.214648` reports [unresolvable FBD feedback loops](function-blocks.md#feedback-lab)
whose wires all carry previous values, including cross-sheet loops.

Version `26.1211.214254` lets [tagless FBD functions receive feedback](function-blocks.md#feedback-lab).
They can read a backed block's previous output through a named connector or
participate in a loop that uses that delayed signal.

Version `26.1211.213816` extends [FBD numeric wires](function-blocks.md#numeric-wire-conversions)
to integer-only connections. Ordinary sinks preserve the numeric value, and
bitwise blocks accept zero-extended narrower input patterns.

Version `26.1211.212256` adds [numeric FBD wire conversions](function-blocks.md#numeric-wire-conversions).
Built-in block inputs and output references accept mixed numeric wires
involving REAL or LREAL. Destination conversions happen during the scan.

Version `26.1211.211845` adds [wide FBD bitwise functions](function-blocks.md#tagless-logic-function-lab).
The functions zero-extend each integer from its declared width and preserve
64-bit patterns through logic, masking, and pin monitoring.

Version `26.1211.211511` adds [ranked numeric inputs for advanced FBD math](function-blocks.md#tagless-advanced-function-lab).
Square root and power preserve promoted integer widths. Log, angle
conversion, and trig functions accept integer inputs through ULINT.

Version `26.1211.211044` adds [wide numeric FBD arithmetic](function-blocks.md#wide-numeric-arithmetic-and-comparisons).
Basic arithmetic shares numeric promotion with comparisons. The function lab
increments a ULINT count beyond the exact integer range of LREAL.

Version `26.1211.210653` adds [wide numeric FBD comparisons](function-blocks.md#wide-numeric-arithmetic-and-comparisons).
The six comparisons and LIM use Logix numeric promotion, including exact
LINT and ULINT comparisons and LREAL inputs.

Version `26.1211.210210` adds [time and date wires in FBD](function-blocks.md#time-and-date-wires).
Reference moves use the same exact tick conversions as ladder. Wired
subroutines can pass and trace matching time/date types.

Version `26.1211.205649` supports [FBD reads and writes to the same tag](function-blocks.md#read-and-write-a-tag-in-one-invocation).
IRefs on every sheet use the value from routine entry. The ORef writes
the new value at the end of the invocation.

Version `26.1211.205141` adds [packed SFC status words](sequential-function-charts.md#packed-status-words).
Ladder, ST and the tag monitor can read the same Step, Action and Stop
flags that the chart writes.

Version `26.1211.203618` adds [selection after a nested convergence](sequential-function-charts.md#sfc-chained-groups-lab).
Each exit can continue to a step or another split in the same parent lane.

Version `26.1211.165317` supports [selection immediately after a simultaneous convergence](sequential-function-charts.md#sfc-join-choice-lab).
The chart evaluates the shared choices in priority order after every final step has run.

Version `26.1211.164739` supports [consecutive nested SFC groups](sequential-function-charts.md#sfc-chained-groups-lab).
An inner convergence can start a second simultaneous group in the same parent lane.

Version `26.1211.164353` supports [SFC jumps back to a simultaneous split](sequential-function-charts.md#repeat-a-simultaneous-group).
Each entry starts the destination lanes again and applies their current forces.

Version `26.1211.163738` adds [live simulation force editing](sequential-function-charts.md#edit-forces-in-the-simulator)
for SFC transitions and simultaneous paths.

Version `26.1211.163341` adds [SFC Step Through](sequential-function-charts.md#step-through).
A one-time request can advance a reached transition or release a held path.

Version `26.1211.162833` adds [saved forces on simultaneous SFC paths](sequential-function-charts.md#saved-simultaneous-path-forces).
Held paths can start after the force is disabled, even if every path was held.

Version `26.1211.162308` adds [opt-in simulation of saved SFC transition forces](sequential-function-charts.md#saved-transition-forces).
TRUE and FALSE overrides respect transition priority and simultaneous
convergence readiness.

Version `26.1211.161815` supports [Stop routes inside a lane with a shared convergence](sequential-function-charts.md#simultaneous-paths-and-monitor).
The lane can stop while siblings continue scanning. A chart reset allows
the lanes to rejoin on a subsequent run.

Version `26.1211.161439` supports [SFC timers that hold during a pause](sequential-function-charts.md#pause-and-resume-from-logic).
Step timers and delayed, limited and stored action timers use their own
`PauseTimer` flags.

Version `26.1211.160541` adds [Programmatic Reset cleanup on SFR](sequential-function-charts.md#programmatic-last-scan).
Active and stored actions finish through the same ST action executor used on
ordinary transitions. The last-scan lab resets directly to a Stop.

[Wired FBD subroutine parameters](function-blocks.md#wired-subroutine-parameters)
connect JSR, SBR, and RET to typed graph signals while reusing the JSR copy engine.

[Parameterized SFC subroutines](sequential-function-charts.md#parameters-on-a-called-chart)
share the JSR value-transfer contract with ladder, ST and FBD. Inputs are copied
before chart execution and return values after it, with last-scan monitoring.

[Tagless FBD functions](function-blocks.md#tagless-function-lab) add arithmetic
and comparisons with DINT/REAL promotion, typed graph connections and live pin
traces. They share numeric and comparison operations with ladder and ST.
[Tagless FBD logic](function-blocks.md#tagless-logic-function-lab) connects BOOL
gates, signed DINT bitwise functions, masked equality and numeric limits.
[Tagless advanced FBD math](function-blocks.md#tagless-advanced-function-lab)
adds roots, powers, logs, trigonometry, angle conversions and LINT truncation.
All 36 function names in the March 2022 FBD manual have bounded execution profiles.

[FBD Add-On Instructions](function-blocks.md#add-on-instruction-lab) use
typed pins and named InOut bindings with the shared AOI runtime. Ladder, ST
and FBD can call a Standard AOI with an FBD body. The lab nests an ST AOI in
an FBD AOI and exercises Prescan and EnableInFalse.

[FBD LPF](st-low-pass-filter.md) and [FBD PI](st-pi-regulation.md) run the
existing ST solvers through typed block pins. Filter lab and Regulator
lab compare their FBD and ST routines on the same inputs.
[HPF](st-low-pass-filter.md#high-pass-filter), [NTCH](st-low-pass-filter.md#notch-filter)
and [LDL2](st-low-pass-filter.md#lead-lag-filter) share the same timing and
bilinear solver in ST and FBD. LDL2 adds independent pole and zero frequency
and damping inputs. [LDLG](st-low-pass-filter.md#timed-lead-lag) uses the
same first-order solver with time constants, gain and bias.

[TOT](st-accumulation.md#time-scaled-totalizer) reuses INTG integration and
clock code in ST and FBD and adds time bases, cutoff, requests and target flags.
[D2SD](discrete-device.md) uses the same two-state command, permissive and
feedback model in both languages. [D3SD](discrete-device.md#three-state-device)
reuses the same feedback timing and alarms and adds a configurable output map.
[PMUL](pulse-multiplier.md) shares fixed-point position scaling across ST and FBD.
[SCRV](s-curve.md) uses the same clock and linear ramp code as RLIM and adds sampled jerk and holds.
[SOC](second-order-controller.md) shares a lag calculation and trapezoidal integration across ST and FBD.
[SRTP](split-range.md) shares the simulated clock and calculates independent heating and cooling pulses in ST and FBD.
[POSP](position-proportional.md) reuses the cycle timer and pulse limits for
position-based open and close commands in both languages.
[RMPS](ramp-soak.md) shares array-backed ramp/soak segments, elapsed timing,
and Program/Operator control across ST and FBD.
[ALM](process-alarm.md) uses one ST/FBD solver and shares analog threshold
and rate sampling calculations with ladder ALMA.
[PIDE](enhanced-pid.md) shares velocity-form regulation, timing and diagnostic
calculation across ST and FBD.
[IMC](internal-model-control.md) shares controller modes with PIDE and the
first-order filter calculation with the existing signal blocks.
[CC](coordinated-control.md) reuses the IMC prediction and response models to
coordinate three CVs on one process variable.
[MMC](multivariable-control.md) reuses the first-order model paths and CV
modes for two coupled process variables and up to three outputs.
[SFC transitions](sequential-function-charts.md#subroutine-calls-from-transitions)
can call existing ladder or ST routines with JSR and obtain their BOOL result
through EOT. Multiple transitions in one chart can
[share a BOOL result tag](sequential-function-charts.md#sfc-priority-lab).
[ST actions](sequential-function-charts.md#direct-instructions-in-actions)
reuse the ST instruction runtime. [Automatic Reset](sequential-function-charts.md#automatic-reset)
traverses qualified ST, ladder and FBD subroutines on action exit, clearing
non-retentive ladder timers and ST/FBD timer, counter and one-shot enable bits.
Called ladder routines may include MOV, CLR, scalar arithmetic,
standalone math such as SQR, LOG and XPY, CPT, RES, and comparisons. Called FBD routines can use the existing REAL math and
comparison blocks and retain their last values during postscan. Boolean gates
and ST/FBD target bit moves clear their enable bits. Bitwise logic blocks
retain their records. FBD SEL retains its record, while MUX and ST/FBD ESEL
clear their enable bits and retain their results. SCL, HLL, SNEG, SSUM and
PMUL share that cleanup in ST and FBD. RLIM and SCRV also clear their enable
bits and retain their ramp history when the action ends. DERV and the filter
blocks LPF, HPF, NTCH, LDL2 and LDLG use the same ST and FBD cleanup.
MAVE, MSTD, MAXC, MINC and DEDT also clear their enable bits and retain
their results, samples and history. DFF, JKFF, RESD, SETD, UPDN, INTG
and TOT use the same cleanup and retain their Boolean or accumulated state.
FRD, TOD and TRN in ladder and FBD, and SWPB in ladder and ST, run during
the action and preserve their results during postscan. Ladder bitwise
instructions, bit transfers and one-shots also retain their destinations
or storage during cleanup. Ladder and ST COP, CPS and SIZE, and ladder
FLL, run only during the normal action scan. Ladder and ST string edits,
searches, case changes and numeric conversions also keep their results
when the action ends. Ladder shift, FIFO, LIFO and sequencer instructions
preserve their data and CONTROL records during cleanup. Ladder AVE, STD, FAL,
FSC, FBC and DDT, and ladder and ST SRT, also hold their results and progress.
Ladder and ST GSV, SSV, SFP and SFR run only during the normal action scan.
A separate chart call can continue when the controlling action ends.
D2SD, D3SD, SRTP, POSP, PI, SOC, PIDE, IMC, CC, MMC and RMPS share ST and FBD
postscan cleanup that clears the enable bits and retains outputs and
internal state.
The v35 FGEN postscan runs the shared ST and FBD interpolation using the
record and live table, with FBD wires skipped.
Ladder PID clears only its record enable on exit. Ladder and ST event
triggers and interrupt controls execute during normal action scans.
Ladder MSG and IOT run during normal action scans. Pending simulated
messages continue through the existing scan-boundary service after exit.
Ladder ALMD and ALMA clear the model's rung enable flags and retain
their alarm state, operator requests and history, including in ladder AOIs.
ST and FBD ALM share enable cleanup and preserve sampled alarm state.
The emulator's ST FLL extension retains the filled data on exit.
Ladder FOR postscans its target once. BRK, JMP, LBL and MCR leave the
postscan traversal in lexical order, and DTR preserves its reference.
[AOI Postscan](sequential-function-charts.md#add-on-instruction-postscan)
uses the shared AOI frame to clean up Logic and then run an authored routine.
Ladder reference guards can handle nullable InOuts, including references
forwarded through nested ladder AOIs.
[Called chart reset](sequential-function-charts.md#automatic-reset-of-a-called-chart)
lets a parent action postscan its child chart and return it to the initial step
under either Run-entry restart policy.
[Nested SFC Stops](sequential-function-charts.md#simultaneous-paths-and-monitor)
let inner and outer simultaneous paths stop independently and restart together with SFR.
[Shared non-stored Boolean actions](sequential-function-charts.md#simultaneous-paths-and-monitor)
keep one action tag active across overlapping steps within a chart.
[SFC Step and Stop diagnostics](sequential-function-charts.md#simultaneous-paths-and-monitor)
count activations and record the longest completed Step time in exported backing tags.
[SFC Action counts](sequential-function-charts.md#stored-timed-sfc-lab)
follow activation and pulse boundaries for non-stored, stored and timed actions.
[SFC pause and resume status](sequential-function-charts.md#pause-and-resume-from-logic)
is available to ladder and Structured Text through the Routine object's GSV attributes.
[SFC Step flags](sequential-function-charts.md#programmatic-last-scan) expose continuing scans
through SA and last scans through LS on Programmatic Reset and Don't Scan departures.
[SFC action indicators](sequential-function-charts.md#stored-sfc-action-lab)
show configured program or controller tags in Logic Monitor.
[Named SFC resets](sequential-function-charts.md#reset-to-a-step-or-stop)
select a step or Stop and expose the pending target through decorated Reset members.

[Moving statistics](st-moving-statistics.md#function-block-diagram) uses
the same MAVE and MSTD calculations in ST and FBD. FBD now resolves named
storage and weight arrays from the L5X Block. [FBD DEDT](st-curves-delay.md#fbd-deadtime)
binds a writable buffer and shares the ST delay model. [FBD FGEN](st-curves-delay.md#fbd-function-generator)
uses named read-only table bindings and the same interpolation code as ST.

[Ladder MSG data-table endpoints](ladder-message.md#supported-configuration-and-timing)
can transfer matching unsigned integers, finite LREAL values, and time or
date values at their stored precision. Complete UDT transfers also support
nested standard and custom strings, packed BOOL fields and arrays,
and TIMER, COUNTER, and CONTROL records. Matching STRING or record members work through
direct addresses, aliases, and member paths on record aliases.
Array spans stay inside the selected member, and remote access checks
include the aliases and ancestors.

[Omitted shift and queue CONTROL indices](controller-handlers.md#omitted-shift-and-queue-control-indices)
defer prescan selection so earlier ladder logic can initialize the index.
[Omitted sequencer and statistics CONTROL indices](controller-handlers.md#omitted-sequencer-and-statistics-control-indices)
follow the same rule for SQO, SQL, AVE and STD. FBC and DDT keep both saved
records when [either CONTROL index is omitted](controller-handlers.md#omitted-fbc-and-ddt-control-indices).

[Ladder AOI parameter binding and copies](controller-handlers.md#recover-a-nested-ladder-aoi-array-fault)
can defer an omitted index during load and skip the affected invocation in
prescan. If an earlier copy exposes the omitted index, prescan restores the
interrupted transfer's writes. This also covers calls made in an authored
ladder Prescan routine. Moves, copies, fills, bit transfers, comparisons
including ISNAN and ISINF,
contacts, coils, one-shots, scalar arithmetic, bitwise operations, CPT and
standalone math preserve earlier initialization and skip the AOI tail if
an omitted array or packed-bit index prevents selection. Numeric conversions,
SIZE, TRN, supported ASCII string instructions, timers, counters, RES,
shifts, queues, sequencers, AVE, STD, SRT, FAL and FSC follow the same rule. A skipped
unload undoes any queue movement that exposed an omitted destination index.
A skipped sequencer restores the CONTROL state, including POS.
FAL and FSC restore the interrupted call while retaining work and INC
progress from earlier calls. FBC and DDT restore both CONTROL records
if an omitted index interrupts the call. They check indirect CONTROL
overlap at the AOI call, after the AOI receives its Inputs. DTR preserves
its reference when a source, mask or reference index is omitted on either
rung state. GSV and SSV leave the destination or setting intact on an omitted
index. WallClockTime settings from authored ladder prescan commit with the
prescan transaction. PID leaves the record, output and solver history intact
when a reached operand index is omitted. ALMD and ALMA retain pending operator
commands and earlier alarm samples when an omitted index interrupts the call.
OSR and OSF also restore storage if the initial write exposes an omitted
pulse index.

[Indexed bit-shift sources](control-operations.md#source-bits-in-indexed-control-records)
support disjoint CONTROL selections in BSL and BSR and check live source overlap.

[Queue and CONTROL in the same UDT](record-queues.md#queue-and-control-in-the-same-udt)
supports disjoint members for aggregate FIFO/LIFO while protecting the active CONTROL.

[FFU and LFU destinations in shared records](queue-references.md#unload-destinations-in-shared-records)
can use a disjoint member of the same tag and check for overlap after movement.

[Indirect file CONTROL indices](file-incremental.md#indirect-control-selection)
can be initialized after loading FAL and FSC, including INC calls.

[FAL indirect CONTROL selection](file-arithmetic.md#indirect-control-and-result-addresses)
keeps the active record protected as live destinations change across iterations.

[Indexed statistics overlap checks](statistics-operands.md#overlap-with-indexed-records)
use live parent records for AVE and STD without treating preflight indices as addresses.

[SQO destinations in shared records](sequencer-references.md#sqo-destinations-in-shared-records)
can write a disjoint member of the UDT holding the table, with live overlap checks.

[Narrow SIZE destinations](size-truncate.md#narrow-size-destinations)
store DINT count bits in SINT or INT and preserve math status in ladder and ST.

[Disjoint FBC/DDT windows](bit-diagnostic-references.md#storage-roles)
allow source, reference and result roles to share a DINT array with live overlap checks.

[AVE with narrow integer destinations](array-statistics.md#narrow-integer-destinations)
stores the low bits of a rounded DINT-range mean and reports conversion overflow.

[SRT with omitted integers and signed REAL infinities](array-sort.md#supported-operation)
orders omitted integers between known type extrema and places infinities at the ends of a REAL sort.
Zero-length sorts complete after validating the selected start.

[Direct integer FAL copies](file-arithmetic.md#direct-integer-copies)
carry omitted values into destinations that cover the source type's entire range.

[Matching REAL and LREAL FAL copies](file-arithmetic.md#matching-real-and-lreal-copies)
preserve stored floating-point bits and omitted values across file modes.

[Direct floating FSC comparisons](file-search.md#nan-and-infinity-in-direct-comparisons)
evaluate NaN and signed infinity while preserving first-match order.

[Narrow integer FAL expressions](integer-files.md#integer-result-conversion)
retain DINT intermediates when storing results in LINT or unsigned destinations.
Qualified wide expressions also support checked integer result conversion.

[Matching REAL FIFO and LIFO](queue-conversions.md#matching-real-values)
preserve exceptional bit patterns and carry omitted values through loads, shifts and unloads.

[FLL with matching REAL operands](numeric-fill.md#matching-real-source-and-destination)
preserves exceptional bit patterns and fills complete elements from an omitted source.

[Integer AVE with omitted samples](array-statistics.md#integer-ave-with-omitted-samples)
writes a mean when both ends of the omitted sample range round to the same valid result.

[Grouped DINT words in ladder FRD and TOD](numeric-conversions.md#grouped-dint-source-words)
preserve the full pattern in FRD, use the signed numeric value in TOD and display the authored groups in the monitor.

[DTR with a zero source and omitted mask](data-transition.md#values-faults-and-qualification)
refreshes its reference during prescan and false scans and compares it normally on true rungs.

[SQI and SQO with an omitted mask](sequencer-sources.md#sqi-and-sqo-with-an-omitted-mask)
match or retain outputs when all selectable bits agree, with normal CONTROL updates and rollback.

[MVM and BTD moves that preserve the destination](bit-transfer.md#moves-that-preserve-the-destination)
continue with omitted values when the transfer cannot change the selected bits.

[Integer DIV with an omitted dividend](scalar-math.md#integer-div-with-an-omitted-dividend)
uses the declared dividend range to identify a zero quotient in DIV, CPT, CMP, FAL and FSC.

[Shared omitted values in floating-point comparisons](lreal-expressions.md#floating-cmp-with-omitted-operands)
resolve promoted integers in CMP and FSC and strict REAL/LREAL ordering in LES, GRT and CMP.

[BOOL equality with omitted values](numeric-comparisons.md#bool-equality-with-omitted-values)
compares aliases, selected array cells and packed bits by resolved address in ladder CMP and FSC.

[Integer bitwise expressions with omitted operands](integer-expressions.md#integer-arithmetic-with-omitted-operands)
resolve zero AND, all-ones OR and shared-cell XOR in ladder CPT, CMP, FAL and FSC.

[Integer CMP and FSC arithmetic with omitted operands](integer-expressions.md#integer-arithmetic-with-omitted-operands)
resolves fixed arithmetic results in conditions with eager sibling checks and transactional search progress.

[Integer CPT and FAL with omitted operands](integer-expressions.md#integer-arithmetic-with-omitted-operands)
resolve fixed arithmetic results and retain nested operand, cursor and rollback checks.

[Integer XPY with an omitted operand](math-operations.md#integer-xpy-with-an-omitted-operand)
resolves a zero exponent or a base of one in narrow and wide ladder calls.

[Integer MUL with an omitted factor](scalar-math.md#integer-mul-with-an-omitted-factor)
resolves a zero product in either operand order and updates the modeled rung flags.

[Integer SUB and MOD with omitted values](scalar-math.md#integer-sub-and-mod-with-omitted-values)
produce zero for a shared subtraction cell or a unit divisor and update the modeled rung flags.

[Integer CMP and FSC with omitted operands](numeric-comparisons.md#integer-cmp-and-fsc-with-omitted-operands)
use exact declared ranges and shared cell identities in direct ladder relations.

[Floating FSC with omitted integers](file-search.md#floating-searches-with-omitted-integers)
decides each reached row from its integer range and retains first-match order and transactional progress.

[Floating CMP with omitted operands](lreal-expressions.md#floating-cmp-with-omitted-operands)
resolves direct relations from a known NaN or an omitted integer range and evaluates sibling expressions eagerly.

[Floating LIM with a shared omitted integer](numeric-comparisons.md#floating-lim-with-a-shared-omitted-integer)
recognizes inclusive endpoints and checks equality after promotion when both limits share a cell.

[Floating LIM with one omitted integer](numeric-comparisons.md#floating-lim-with-an-omitted-integer)
tests promoted values at both known boundaries for normal and reversed limits.

[Mixed floating comparisons with omitted integers](numeric-comparisons.md#mixed-floating-comparisons-with-omitted-integers)
use the promoted integer range to decide the six direct ladder relations.

[Floating ladder comparisons with NaN](numeric-comparisons.md#nan-and-infinity)
resolve the six direct relations and LIM with omitted values after validating the operand addresses.

[Integer LIM with omitted limits](numeric-comparisons.md#lim-with-omitted-limits)
resolves normal and reversed comparisons when every permitted operand value gives the same result.

[Structured Text CASE with an omitted integer selector](st-case-selection.md#omitted-integer-selectors)
can decide the branch from the declared selector range while respecting first-match order.

[Unary duration signs in Structured Text](time-date-conditions.md#unary-duration-signs-in-structured-text)
preserve exact units, checked narrowing and safe omitted results.

[Legacy LINT timestamps in Structured Text](time-date-conditions.md#legacy-lint-timestamps-in-structured-text)
support exact copies, one-operation assignments and direct temporal comparisons.

[Legacy LINT timestamps in CMP and FSC](time-date-conditions.md#comparing-legacy-lint-timestamps)
use checked UTC nanoseconds when a time/date operand selects the temporal profile.

[Legacy LINT timestamp destinations in CPT and FAL](time-date-conditions.md#legacy-lint-timestamp-destinations)
write checked UTC nanoseconds when a time or date operand selects the temporal profile.

[Legacy LINT timestamp sources in CPT and FAL](time-date-conditions.md#legacy-lint-timestamp-sources)
write exact date and duration results from validated UTC nanoseconds.

[CMP and FSC comparisons of omitted time expressions](time-date-conditions.md#comparing-arithmetic-expressions-with-omitted-operands)
use intermediate ranges, tick alignment and shared source cells to resolve determinate conditions.

[Nested temporal arithmetic with omissions](time-date-conditions.md#nested-arithmetic-with-omitted-operands)
recognizes repeated references to the same cell and checks every intermediate
range and final tick alignment in CPT and FAL.

[Temporal expressions with omitted operands](time-date-conditions.md#one-addition-or-subtraction-with-an-omitted-operand)
carry one or both omissions through a single exact addition or subtraction in CPT, FAL and ST.

[Temporal ladder arithmetic with an omitted source](time-date-storage.md#arithmetic-with-an-omitted-source)
carries the omission through ADD or SUB when every possible result fits.

[Legacy LINT results in ladder ADD and SUB](time-date-storage.md#legacy-lint-timestamp-destinations)
store checked UTC nanoseconds directly when combining a timestamp and a duration.

[Legacy LINT sources in ladder ADD and SUB](time-date-storage.md#legacy-lint-source-tags)
carry UTC nanoseconds into checked date and duration results.

[Legacy LINT timestamp comparisons](time-date-storage.md#comparing-legacy-lint-timestamps)
interpret LINT tags as UTC nanoseconds in six ladder relations with DT or LDT.

[Direct temporal copies in CPT, FAL and ST](time-date-conditions.md#temporal-arithmetic-and-results)
carry omitted tags through conversions whose entire source range fits exactly.

[Ladder temporal MOV](time-date-storage.md#ladder-mov-with-an-omitted-source)
propagates omitted sources through exact same-type and widening moves,
including raw date-to-LINT copies.

[Direct time/date operands in CMP, FSC and ST](time-date-conditions.md)
use address, range and precision to resolve determinate relations with omitted
values.

[Temporal subtraction](time-date-storage.md#exact-time-arithmetic) yields zero
from two references to the same omitted duration or timestamp in ladder SUB
and supported temporal expressions.

[Direct ladder time/date comparisons](time-date-storage.md#direct-comparisons-with-omitted-values)
resolve some omitted operands by address, declared range and tick precision.

[SRT](array-sort.md#supported-operation) completes one-element sorts with
omitted data in ladder and ST after validating the selected address.

[Integer FIFO and LIFO](queue-conversions.md#selection-and-failures) load,
shift and unload omitted integer payloads as unknown.

[Numeric FLL](numeric-fill.md#selection-and-lifecycle) propagates omitted
integer sources into complete destination elements in ladder and ST.

[Ladder SQI](sequencer-sources.md#partially-exported-sqi-inputs) resolves matches
against the same omitted DINT and rules out impossible matches against omitted
SINT or INT inputs.

[Full-mask DTR](data-transition.md#values-faults-and-qualification) carries omitted
data through false scans and prescan, and resolves true comparisons when both
operands select the same omitted DINT.

[Ladder SQL and full-mask SQO](sequencer-operations.md#operand-selection) carry
omitted source values through sequencer table loads and output writes.

[SWPB in ladder and ST](numeric-conversions.md#byte-orders) propagates omitted
source values through byte swaps and INT-to-DINT sign extension.

[Ladder MVM and BTD](bit-transfer.md#unknown-values-and-faults) can propagate an
omitted source when it supplies every destination bit.

[Mixed-width COP/CPS](numeric-copies.md#operand-selection) propagate omitted bytes
when they fill an entire destination element. Partial unknown writes roll back.

[Controller change-detection GSV](controller-gsv.md#destinations-and-execution)
can populate omitted LINT and DINT destinations, and checks live indices only
when the call executes.

[Ladder MOV](numeric-storage.md), [REAL-profile arithmetic](real-destination-math.md)
and [REAL-profile comparisons](mixed-real-comparisons.md) round LINT and ULINT
tags and typed immediates directly to REAL, including near binary32 midpoints.

[STOR](string-conversions.md#decimal-and-real-policy) rounds decimal text
directly to REAL, including values near midpoints and the finite limit.

[Ladder TOD](numeric-conversions.md#ladder-saturation-and-status) stores zero
for negative inputs and packed nines above 99,999,999 for byte and word
destinations. Both cases set the overflow flag.

[Ladder FAL and FSC](file-incremental.md#mode-comparison) accept grouped
binary, octal and hexadecimal DINT immediates as numeric batch counts.

[Ladder SRT member overruns](controller-handlers.md#recover-sort-and-statistics-array-faults)
set CONTROL.ER for Type 4 Code 20 recovery. Sorting can retry after logic
repairs the range and clears the latch.

[Ladder AVE and STD](array-statistics.md#std-range-overruns) latch range errors
for any supported array dimension. CONTROL.POS records the first unavailable
offset and the destination retains its value.

[Ladder SQL member row overruns](controller-handlers.md#recover-sequencer-array-faults)
set CONTROL.ER for Type 4 Code 20 recovery. The handler can repair the table
start and retry without advancing the cursor again.

[Ladder FBC and DDT result-member overruns](file-bit-compare.md#supported-storage-and-failure-policy)
set compare ER for Type 4 Code 20 recovery after both CONTROL records and any
partial result or reference writes are restored.

[Ladder FFL and LFL member slot overruns](controller-handlers.md#recover-shift-and-queue-array-faults)
set CONTROL.ER before Type 4 Code 20 recovery in the v35 5580 profile.
The handler can repair the slot before the load retries.

[Ladder BSR and FFU member overruns](controller-handlers.md#recover-shift-and-queue-array-faults)
set CONTROL.ER and can recover through Type 4 Code 20 in the v35 5580 profile.
The selected array member bounds both instructions.

[Empty ladder FFU](control-operations.md) checks LEN without building
one-dimensional slot addresses in `26.1124.113022`. [Record queue transfers](record-queues.md#copying-and-clearing)
detach payloads at the destination store.

[Ladder LFU](control-operations.md#lifo-pair) checks the configured length and
resolves only the popped slot in a one-dimensional stack in `26.1124.112345`.

[Ladder FFL and LFL](control-operations.md) resolve just the reached one-dimensional
slot in `26.1124.111733`. Dormant checks avoid copying an untouched queue for rollback.

[Ladder sequencers](sequencer-operations.md#rows-and-scan-behavior) resolve the
current row of a one-dimensional table directly in `26.1124.111109`. Held SQI and
SQO calls can read a large table without copying it for rollback.

[Ladder FBC and DDT](file-bit-compare.md) sample each reached DINT word once
per call in `26.1124.095320`. FBC matches references to the same word even when the
export omits its saved value. Mismatch order, per-bit budget and array fault
recovery remain.

[Integer ladder LIM](numeric-comparisons.md#lim-with-an-omitted-integer-test)
can decide an omitted Test value from its declared range and known inclusive
or reversed limits. A Test that shares an omitted integer cell with either
endpoint also matches.

[Direct ladder integer comparisons](numeric-comparisons.md#direct-comparisons-with-omitted-integer-values)
can compare the same omitted cell through an alias or live array index. They
can also decide results from an omitted operand's declared range. Invalid
addresses and results that depend on the missing value roll back.

[Integer XOR](scalar-math.md#xor-of-the-same-integer-address) and
[MEQ](numeric-comparisons.md#meq-of-the-same-integer-address) can evaluate
comparands at the same resolved address with omitted values in `26.1124.092832`.

[Integer ladder AND and OR](scalar-math.md#and-and-or-with-omitted-source-values)
accept omitted source values when the known source determines every stored
bit in `26.1124.092206`. Reached addresses and required values remain checked.

[Task output processing SSV](device-io.md#changing-task-output-processing)
can change the task-end snapshot setting in `26.1119.172950`. The effective flag
is visible to GSV and task completion in the same advance. Faults roll it back.

[Task-end output snapshots](device-io.md#task-end-output-snapshots) honor the
imported DisableUpdateOutputs setting in `26.1119.172357`. Device I/O shows
the latest committed output image and task separately from IOT captures.

[Remote rack IOT](device-io.md#immediate-output-captures) supports whole output
tags such as `RemoteRack:5:O` in `26.1119.171704`. The emulator resolves the
rack and slot to the actual module, then checks its simulated connection
and upstream path before publishing a capture.

[Ladder IOT](device-io.md#immediate-output-captures) accepts whole output tags
for named IPv4 modules in `26.1119.171037`. Simulated connections through the
controller or a qualified local bridge publish the instruction-time image
at commit. Faulted upstream routes retain the last published sample.

[Periodic task diagnostics](task-scheduling.md#periodic-task-diagnostics)
accept Status and OverlapCount GSV/SSV as of `26.1119.170432`. The serial
scheduler exposes zero for both and supports zero resets. Execution durations,
preemption and periodic overlap detection remain open.

[Direct string SIZE](size-truncate.md#direct-string-capacity) reads declared
capacity in `26.1119.165909`, including supported user-defined strings and
aliased UDT members. Existing array dimensions and lazy operand checks carry
over. Native verification of direct scalar operands remains open.

[ControllerDevice SerialNumber](gsv-configuration.md#controller-device-identity)
fills the serial read in `26.1119.165455`. GSV writes the advertised virtual
EtherNet/IP serial to a DINT in ladder and ST. System Lab demonstrates the
read alongside the other controller identity attributes.

[Matching typed constants](ladder-wide-expressions.md#matching-typed-constants)
extend mixed integer CPT/CMP/FAL/FSC as of `26.1112.224640`. L/U/UL constants must
match the common actual source tag type; no new promotion or subtree inference.
Exact ranges, all file modes, AOI bindings and rollback remain.

[Mixed integer FAL](integer-files.md#mixed-integer-fal) adds compatible source
tag arithmetic in ALL/numeric/INC as of `26.1112.223602`. The common actual source
type covers all ranges, matches the destination and appears in every arithmetic
subtree. Exact values, AOI bindings and rollback remain. Stats Lab adds WideFileDelta.

[PID queue snapshots](record-queues.md#pid-payloads) support matching
FFL/FFU/LFL/LFU and PID-containing UDTs as of `26.1112.222351`. Represented unknowns,
deep copies, typed clearing, lazy references and rollback follow the queue profile;
private solver history remains at each address. **Record lab** adds a Tuning member.

[PID zero fills](aggregate-fill.md#pid-zero-fills) initialize represented PID
records and nested UDTs as of `26.1112.221244`, with aliases, arrays and AOI bindings.
Private history follows the ordinary INI/Run lifecycle; scaling and UPD must be
configured before calculation. **PID lab** adds a clear-before-preset gate.

[PID record copies](aggregate-copies.md#pid-records) use structural/lazy matching
COP/CPS as of `26.1112.220217`, including nested UDTs, aliases and AOI bindings.
Represented fields copy independently; the destination retains its private solver
history until ordinary INI/Run reinitialization. **PID lab** adds preset/snapshot gates.

[DELETE retained windows](string-operations.md#delete-retained-windows) consume
only surviving text as of `26.1112.215103`. Partially exported strings can delete
unknown bytes or clear all active text. Ladder/ST/AOI calls retain range, capacity,
alias and rollback checks. **String lab** includes a gated example.

[Typed AOI input constants](aoi-constants.md) add exact LINT/unsigned and finite
LREAL scalar Inputs as of `26.1112.213355`. Required parameter types must match,
and existing copied-input lifecycle and rollback remain. A dedicated example
is available as **AOI constants lab** in the Examples menu.

[Typed routine constants](indirect-routine-calls.md#typed-numeric-constants)
add exact decimal LINT/unsigned and finite LREAL immediate JSR/RET values as of
`26.1112.211906`. Formal/result types must match; caller address capture, lazy
selection, range checks, transfer traces and transactional rollback remain.

[Precise record copies](aggregate-copies.md#precise-udt-fields) and
[typed zero fills](aggregate-fill.md#precise-udt-zero-fills) support LREAL and
TIME32/TIME/LTIME/DT/LDT fields as of `26.1112.210459`. Record lab exposes separate
COP, CPS and zero-fill gates. Native layouts/synchronization remain unqualified.

[Precise UDT queue payloads](record-queues.md#precise-positions-and-timestamps)
add LREAL positions and TIME32/TIME/LTIME/DT/LDT fields as of `26.1112.205241`.
FIFO/LIFO preserve exact values through matching records, nested arrays, typed
clearing and supported AOI bindings. Native layouts and scalar wide queues remain open.

[Ladder PID derivative smoothing](pid-dynamics.md#derivative-smoothing) adds a
bounded first-order software filter as of `26.1112.203745`. NDF selects smoothed
or unsmoothed D; compatible per-record history survives skipped calls and routine
replacement and rolls back with failed advances. Native coefficients remain open.

[FAL binary64-to-REAL result overflow](file-arithmetic.md#binary64-result-narrowing)
now preserves the failing output and earlier writes as of `26.1112.202711`. Corrected
inputs retry that position across ALL/numeric/INC, aliases and supported RLL AOIs.
Binary64 calculation errors and integer range errors retain whole-advance rollback.

[REAL FAL overflow/retry](file-arithmetic.md#real-overflow-and-retry) retains earlier
writes and latches ER at the attempted position as of `26.1112.195720`. ALL, numeric
and INC modes preserve retry through rollback and routine replacement; RES clears it.

[Completed INC source controls](file-incremental.md#initial-state-and-lifecycle)
can hold completed FAL/FSC results and rearm on false cleanup as of `26.1112.193956`.
Saved partial or unknown hidden progress remains excluded.

[All-ones record fills](aggregate-fill.md#all-ones-record-fills) support `FLL(-1,...)`
for integral/Boolean structures as of `26.1112.192411`. Nested records, exact unsigned
patterns, selected windows, AOI bindings and existing rollback are included.

[AVE error latches](array-statistics.md#ave-error-latches) retain results during
float32 accumulation overflow and one-dimensional range overruns as of
`26.1112.190744`. False rungs retain the error; CONTROL RES enables a fresh call.

[One-dimensional STD range overruns](array-statistics.md#std-one-dimensional-range-overruns)
latch ER/POS and retain the result as of `26.1112.174015`. Ladder and AOI
execution continue; corrected ranges can recalculate after a false rung/reset.

[STD arithmetic overflow](array-statistics.md#std-arithmetic-overflow) latches
ER with a sample offset and retains the result as of `26.1112.172716`. A false
rung or CONTROL reset rearms the calculation after the samples are corrected.

[SRT range recovery](controller-handlers.md#recover-sort-and-statistics-array-faults)
raises Type 4 Code 20 for LEN beyond the selected dimension or member as of
`26.1112.171200`. Fault handlers can repair the range and retry before any sorting
has changed the data.

[Regression and upload-export validation](development.md#run-and-test)
for `26.1112.165951` exercises 6,287 software tests and resolves the partial
export reader's missing parser dependencies. All 34 initially failed cases
pass in focused reruns. The coverage inventory and instruction-count checks
now agree on 108 ladder instructions and 63 FBD blocks.

[FBC and DDT result cursor bounds](file-bit-compare.md#modes-edges-and-result-lists)
allow a physically valid result POS at or beyond LEN as of `26.1107.215450`.
The write sets DN after advancing POS. A reached slot outside storage
raises Type 4 Code 20 and can be retried after a handler repairs the address.

[FBC and DDT invalid result status](file-bit-compare.md#supported-storage-and-failure-policy)
sets compare ER when a reached mismatch has a negative result POS or nonpositive
result LEN as of `26.1107.214804`. The emulator preserves data and cursors and
can retry on the next enable edge after repair.

[FBC and DDT input recovery](controller-handlers.md#recover-bit-diagnostic-and-data-transition-array-faults)
checks each reached source or reference bit as of `26.1107.214034`. A read
overrun raises Type 4 Code 20 and sets compare ER after the emulator
restores writes and cursors from the faulting call.

[FBC and DDT result-slot recovery](controller-handlers.md#recover-bit-diagnostic-and-data-transition-array-faults)
checks result POS when a mismatch needs a slot as of `26.1107.213208`.
Type 4 Code 20 restores earlier result writes and DDT learning from the
faulting call before the handler runs.

[Sequencer Input and Output row checks](sequencer-operations.md#errors-and-limits)
allow a reached row to be used even if LEN exceeds the table as of
`26.1107.212408`. SQI and SQO set ER on a row overrun before reading the
mask or accessing the payload.

[Sequencer Load row recovery](controller-handlers.md#recover-sequencer-array-faults)
checks the SQL row selected by POS as of `26.1107.211630`. A reached row
outside the selected array or member raises Type 4 Code 20 before the source
is read, even on a held rung.

[Member-array shift and unload recovery](controller-handlers.md#recover-shift-and-queue-array-faults)
routes BSL and LFU member length overruns to Type 4 Code 20 as of
`26.1107.210814`. The handler can shorten LEN and retry the same edge.

[Member-array queue load recovery](controller-handlers.md#recover-shift-and-queue-array-faults)
applies the FFL/LFL slot check to structure members as of `26.1107.210054`.
A reached slot past the member raises Type 4 Code 20 before any data moves.

[Queue load slot recovery](controller-handlers.md#recover-shift-and-queue-array-faults)
checks the reached standalone FFL/LFL slot as of `26.1107.205243`. A handler can
repair an out-of-bounds position and let the load retry.

[Queue unload recovery](controller-handlers.md#recover-shift-and-queue-array-faults)
routes a standalone FFU or LFU length overrun to Type 4 Code 20 as of
`26.1107.204029`. The handler can repair LEN before the next unload attempt.

[Bit-shift extent recovery](controller-handlers.md#recover-shift-and-queue-array-faults)
routes a standalone BSL/BSR array overrun to Type 4 Code 20 as of
`26.1107.135236`. The fault handler can observe ER and repair LEN.

[Ladder counter operand reads](ladder-counters.md#counting-and-unknown-values)
follow the count and DN comparison paths as of `26.1107.134254`. A latched
counter can retain DN without reading unused preset or accumulator values.

[Ladder counter rollover](ladder-counters.md#counting-and-unknown-values) retains
DN while OV or UN is set as of `26.1107.133343`. A wrap in the opposite
direction clears both flags and resumes the preset comparison.

[PID prescan](ladder-pid.md) skips the EN update when an omitted index prevents
record selection. It has skipped out-of-bounds record indices since
`26.1107.132214`. Normal false and true calls still require the live record address.

[DTR prescan](data-transition.md#prescan-and-false-execution) leaves the saved
reference intact for an omitted source, mask or reference index. It has also
skipped out-of-bounds indices since `26.1107.131428`. Normal scans still use the
runtime fault handler for out-of-bounds indices.

[FBC/DDT load and prescan](bit-diagnostic-references.md#when-addresses-are-sampled)
accepts a saved out-of-bounds indirect CONTROL index as of `26.1107.130839`. Live address and
overlap checks still apply when the records are selected.

Available in `26.1107.125224` [CONTROL prescan recovery](controller-handlers.md#skip-out-of-bounds-control-records-during-prescan)
skips out-of-bounds control records in ladder shifts, queues, sequencers,
statistics and bit diagnostics. Later instructions still initialize.

[Coil and one-shot prescan](controller-handlers.md#skip-coil-and-one-shot-array-faults-during-prescan)
skips OTE, ONS, OSR and OSF writes when a destination index is omitted.
It has skipped out-of-bounds selections since `26.1107.122729`. OSR and OSF
restore storage if either condition prevents the pulse write.

[Timer and counter prescan](controller-handlers.md#skip-timer-and-counter-array-faults-during-prescan)
leaves the saved record intact for an omitted index in TON, TOF, RTO, CTU or
CTD. It has skipped out-of-bounds selections since `26.1107.121903`.
Prescan continues initializing subsequent instructions.

Available in `26.1107.121030` [ladder TOF prescan](ladder-timers.md#consumed-values)
copies the current PRE to ACC while clearing EN, TT and DN. Program-mode
preview preserves the loaded accumulator until prescan commits.

Available in `26.1107.120203` [ladder timer saturation](ladder-timers.md#existing-clock-policy)
clamps TON, TOF and RTO accumulators at the DINT maximum on elapsed overflow
and completes the timing interval with the instruction's normal status bits.

Available in `26.1107.115351` [timer value recovery](controller-handlers.md#recover-negative-timing-values)
routes negative PRE/ACC through Type 4 Code 34 on true TON/RTO and false TOF.
A handler clear skips the call while preserving the timer's last execution time.

Available in `26.1107.114236` [SRT/STD cursor recovery](controller-handlers.md#recover-negative-sort-and-deviation-cursors)
raises modeled Type 4 Code 21 for a reached negative LEN or POS in ladder.
SRT latches ER before the handler runs and waits for the bit to be cleared.

Available in `26.1107.113220` [FAL/FSC cursor recovery](controller-handlers.md#recover-a-negative-file-cursor)
routes reached negative LEN or POS to the modeled Type 4 Code 21 handler.
A clear skips the file operation and preserves incoming rung power.

Available in `26.1107.112339` [Program-mode routine replacement](supported-routine-edits.md#transaction-and-activation)
carries forward existing preset instructions when the surrounding ladder changes.
The replacement preserves live TIMER, COUNTER and CONTROL values.

Available in `26.1107.111512` [Program-mode routine replacement](supported-routine-edits.md#transaction-and-activation)
retains unchanged import-time preset rungs while editing other logic.
The replacement uses the existing live TIMER, COUNTER and CONTROL values.

Available in `26.1107.110611` [radix literals for ladder pseudo-operands](ladder-timers.md#literal-presets-on-import)
accept binary, octal, and hexadecimal DINT patterns in imported TIMER,
COUNTER and CONTROL initializers. Timer Lab demonstrates all three bases.

Available in `26.1107.105750` [aliased ladder pseudo-operand initialization](ladder-timers.md#literal-presets-on-import)
seeds TIMER, COUNTER and CONTROL fields through static aliases on import.
The initializer detects conflicting values against the shared backing record.

Available in `26.1107.104900` [ladder Ethernet self-addressing](ladder-message.md#supported-configuration-and-timing)
accepts a port 2 IPv4 route to the active emulator endpoint. MSG executes
in-process and checks the address before each new admission.

Available in `26.1107.104203` [ladder CIP Generic indexed buffers](ladder-message.md#cip-generic-identity-read)
use LocalIndex for `[*]` starts and capture it at request admission. Message
Lab shows the same reply written at two different offsets.

Available in `26.1107.103435` [ladder Controller change-detection reads](ladder-message.md#cip-generic-controller-change-detection)
expose the simulator Audit Value and source Changes to Detect mask through
CIP Generic MSG. Message Lab demonstrates DINT and LINT destinations.

Available in `26.1107.102748` [ladder CIP Generic buffers](ladder-message.md#cip-generic-identity-read)
can use static aliases, numeric UDT members and fixed multidimensional starts.
Message Lab uses aliases for the Identity attribute-list request and reply.

Available in `26.1107.101811` [ladder CIP Generic Ethernet Link reads](ladder-message.md#cip-generic-ethernet-link-object)
expose the active adapter's MAC address and available link fields from the
startup snapshot. Message Lab demonstrates reading the six MAC octets.

Available in `26.1107.100832` [ladder CIP Generic TCP/IP Interface reads](ladder-message.md#cip-generic-tcpip-interface-object)
expose the active adapter's captured IPv4 configuration to ladder. Message Lab
demonstrates reading the same configuration payload as an EtherNet/IP client.

Available in `26.1107.095630` [ladder CIP Generic Port Object](ladder-message.md#cip-generic-port-object)
adds class, backplane and Ethernet metadata reads. Message Lab shows the
captured backplane target and the endpoint's bound IPv4 address.

Available in `26.1107.094535` [ladder CIP Generic Time Sync](ladder-message.md#cip-generic-time-sync)
adds single and list reads of the existing software clock and source PTP
settings. Ladder and EtherNet/IP share the same application clock identity.

Available in `26.1107.093613` [ladder CIP Generic Wall Clock Time](ladder-message.md#cip-generic-wall-clock-time)
supports single and list reads of the existing software clock model. A
list shares one completion-time sample. Message Lab shows the calendar
and the 64-bit UTC counter.

Available in `26.1107.092620` [ladder CIP Generic Identity](ladder-message.md#cip-generic-identity-read)
supports Get Attribute List with an admission-time request snapshot and
ordered values and per-attribute statuses. Message Lab demonstrates a
combined revision and serial read and an unsupported item.

Available in `26.1107.091730` [ladder CIP Generic Identity](ladder-message.md#cip-generic-identity-read)
can write replies to SINT, INT and DINT destinations. A short buffer or an
unknown partial word leaves the entire reply untouched. Message Lab reads
two revision bytes into a DINT while preserving its high bytes.

Available in `26.1107.090819` ladder [Message ConnectionPath](ladder-message.md#supported-configuration-and-timing)
reads and writes the live MSG route through a counted SINT buffer. Message Lab
shows immediate readback and route capture at request admission.

Available in `26.1106.202643` [ladder MSG](ladder-message.md#supported-configuration-and-timing)
supports a saved or ladder-written route to the declared local controller
slot. An admitted request keeps its path. A changed route needs a new setup,
and an unsupported slot returns a path error without transferring data.

Available in `26.1106.201737` [ladder MSG](ladder-message.md#supported-configuration-and-timing)
lets ladder logic write EN_CC on connected controls. Clearing the bit releases
the retained connection. An active request still completes, and a fault rolls
back the cache release and flag change together.

Available in `26.1106.200829` ladder [Message timing attributes](ladder-message.md#supported-configuration-and-timing)
let a program set and read back ConnectionRate and TimeoutMultiplier on
connected MSG controls. Message Lab shows the next request using the new
response deadline while an in-flight request keeps its captured settings.

Available in `26.1106.195821` [ladder MSG](ladder-message.md#supported-configuration-and-timing)
models connected THIS transfers, separate setup and response deadlines, and
per-control cache reuse. Message lab shows cold and repeated reads.

Available in `26.1106.194910` [ladder MSG](ladder-message.md#supported-configuration-and-timing)
resolves static numeric aliases and checks access on every alias and its
target. Message lab writes a nested REAL member through two alias endpoints.

Available in `26.1106.193831` [ladder MSG](ladder-message.md#supported-configuration-and-timing)
addresses selected numeric UDT members and member arrays. Message lab
exercises nested member writes, scoped array reads and runtime retargeting.

Available in `26.1106.192844` [ladder MSG](ladder-message.md#supported-configuration-and-timing)
copies standard STRING and matching explicit StringFamily tags. Message lab
loads scalar L5X String data and transfers complete LEN/DATA records.

Available in `26.1106.191811` [ladder MSG](ladder-message.md#supported-configuration-and-timing)
transfers matching explicit UDT records. Message lab copies nested data,
packed flags, member arrays and exact LINT values on the simulated THIS path.

Available in `26.1106.190646` [ladder MSG](ladder-message.md#supported-configuration-and-timing)
accepts program-local MESSAGE controls and local data in their owning
program. Message lab reads into a local array and writes from a local tag.

Available in `26.1106.185754` [ladder MSG](ladder-message.md#supported-configuration-and-timing)
models the 16-position admission throttle. An enabled request waits and
retries on later instruction scans when admission is full.

Available in `26.1106.184830` [ladder MSG status](ladder-message.md#supported-configuration-and-timing)
includes the packed INT FLAGS word. Message lab snapshots its queued,
started and completed values and cancels a request through FLAGS.8.

Available in `26.1106.183940` [ladder CIP Data Table transfers](ladder-message.md#supported-configuration-and-timing)
read and write fully indexed two- and three-dimensional numeric arrays.
Message lab demonstrates a read that crosses a row boundary.

Available in `26.1106.182945` [ladder CIP Generic Identity reads](ladder-message.md#cip-generic-identity-read)
expose writable Class, Instance and Attribute. The queued request captures
those fields, and Message lab shows a later read selecting Product Code.

Available in `26.1106.182238` [ladder CIP Generic Identity reads](ladder-message.md#cip-generic-identity-read)
add Get Attributes All and live Status. Message lab returns the full 26-byte
reply, with controller mode sampled at message completion.

Available in `26.1106.181345` ladder [CIP Generic Identity read](ladder-message.md#cip-generic-identity-read)
returns static v35 L85E identity bytes through MSG on THIS. Message lab shows
the firmware revision in a SINT array and preserves adjacent elements.

Available in `26.1106.175911` ladder [Message UnconnectedTimeout](ladder-message.md)
GSV and SSV read or set the live timeout using DINT or TIME32. Message lab
shows same-scan readback and preserves a queued request’s captured deadline.

Available in `26.1106.175022` [ladder MSG](ladder-message.md) enforces
UnconnectedTimeout against simulated time. Message lab demonstrates an expired
request retaining the destination and a fresh ladder-triggered retry.

Available in `26.1106.174243` [ladder MSG](ladder-message.md) accepts runtime
RemoteElement STRING changes for simulated reads and writes. The queue captures
the target symbol with its indices. Message lab shows an in-flight read keeping
the old target and the next read using the new one.

Available in `26.1106.173304` [ladder MSG](ladder-message.md) captures writable
LocalIndex and RemoteIndex values for [*] endpoints at queue time. Message lab
uses ladder MOV to retarget a REAL read while preserving an in-flight request.

Available in `26.1106.172551` [ladder MSG](ladder-message.md) adds matching
SINT, INT, LINT and REAL transfers alongside DINT. Program-scoped remote
addresses and [*] spans work on the simulated THIS path. Message lab shows
an indexed REAL read and an exact LINT write.

Available in `26.1106.171415` [ladder MSG](ladder-message.md) models
unconnected THIS DINT reads and writes with queued, started, done and error
states. Message lab exercises completion and cancellation without network I/O.

Available in `26.1106.165122` [ladder IOT](device-io.md#immediate-output-captures)
captures a running local module's output image at the instruction and publishes
it through Device I/O after scan commit. The Module status lab shows the
difference between the captured image and the later live tag value.

Available in `26.1106.164130` [FOR operand monitoring](logic-viewer.md#for-loop-operand-values)
shows the held index at exit, the last successful bound reads, the number
of routine visits, and the exit reason.

Available in `26.1106.163220` [captured call operand values](logic-viewer.md#call-operand-values)
show the addresses and scalar values used by ladder JSR, SBR and RET.
The ladder monitor keeps the authored operands visible.

Available in `26.1106.162211` [same-array JSR return destinations](indirect-routine-calls.md#return-two-values-to-one-array)
let a call write different elements of one array. JSR checks the resolved
destinations before entering the routine. Call Lab includes a working example.

Available in `26.1106.161334` [indexed ladder SBR and RET](indirect-routine-calls.md#indexed-ladder-sbr-and-ret)
let a callee select input destinations and return sources at transfer time.
JSR keeps its captured caller addresses. A failed callee transfer rolls back
the scan.

Available in `26.1106.160418` [FOR array recovery](controller-handlers.md#recover-for-array-faults)
lets a ladder handler exit the current invocation on a cleared Type 4 Code 20.
Entry faults preserve the original index. Later faults retain completed loop work.

Available in `26.1106.155324` [PID and alarm recovery](controller-handlers.md#recover-pid-and-alarm-array-faults)
lets a ladder handler clear Type 4 Code 20 while retaining PID and alarm
history. PID prescan and false rungs address only the record.

Available in `26.1106.154453` [GSV and SSV recovery](controller-handlers.md#recover-gsv-and-ssv-array-faults)
lets a ladder handler clear Type 4 Code 20 without changing the GSV destination
or the SSV setting. A short destination or an invalid setting uses scan rollback.

Available in `26.1106.153633` [string operation and conversion recovery](controller-handlers.md#recover-string-operation-and-conversion-array-faults)
lets a ladder handler clear Type 4 Code 20 before the string or numeric result
write. A skipped string result keeps its length and backing bytes.

Available in `26.1106.152047` [standalone math recovery](controller-handlers.md#recover-standalone-math-array-faults)
lets a ladder handler clear Type 4 Code 20 before a standalone math instruction
writes its result. Domain errors and overflow use scan rollback.

Available in `26.1106.151405` [BCD, size and truncation recovery](controller-handlers.md#recover-bcd-size-and-truncation-array-faults)
lets a ladder handler clear Type 4 Code 20 before FRD, TOD, SIZE or TRN writes
its result. Invalid conversion ranges and dimensions use scan rollback.

Available in `26.1106.150353` [sort and statistics recovery](controller-handlers.md#recover-sort-and-statistics-array-faults)
lets a ladder handler clear Type 4 Code 20 before SRT, AVE or STD writes data
or updates CONTROL. A later valid call uses the retained edge.

Available in `26.1106.145658` [bit diagnostic and data transition recovery](controller-handlers.md#recover-bit-diagnostic-and-data-transition-array-faults)
restores both FBC and DDT cursors and skips DTR reference writes when a reached
array subscript raises Type 4 Code 20.

Available in `26.1106.144906` [file arithmetic and search recovery](controller-handlers.md#recover-file-arithmetic-and-search-array-faults)
restores CONTROL and FAL destination values from before a call that faults on
an array subscript. INC retains its pending element, and numeric calls retain
the work completed in prior calls.

Available in `26.1106.143510` [sequencer array fault recovery](controller-handlers.md#recover-sequencer-array-faults)
preserves CONTROL state and data when a handler clears Type 4 Code 20 for SQI,
SQO or SQL. Valid short table windows retain the existing error behavior.

Available in `26.1106.142652` [shift and queue array fault recovery](controller-handlers.md#recover-shift-and-queue-array-faults)
preserves CONTROL flags and queue entries when a handler clears Type 4 Code 20.
A later valid shift, load or unload can use the retained edge state.

Available in `26.1106.141118` [timer, counter and reset array fault recovery](controller-handlers.md#recover-timer-counter-and-reset-array-faults)
retains record values, timer timestamps and edge bits after a handler
clears Type 4 Code 20. CONTROL RES clears file progress for the same record
it resets.

Available in `26.1106.140349` [OSR and OSF array fault recovery](controller-handlers.md#recover-osr-and-osf-array-faults)
preserves one-shot storage and pulse output when a ladder handler clears
Type 4 Code 20. A later valid scan can still emit the edge pulse.

Available in `26.1106.135526` [contact, coil, ONS and comparison array fault recovery](controller-handlers.md#recover-contact-coil-ons-and-comparison-array-faults)
preserves the incoming rung power and skips the instruction when a fault
handler clears Type 4 Code 20 during a whole-project scan.

Available in `26.1106.134331` [FLL, CLR and SWPB array fault recovery](controller-handlers.md#recover-fll-clr-and-swpb-array-faults)
lets a ladder fault handler clear Type 4 Code 20 and skip the write.
FLL recovery covers numeric fills and matching aggregate zero fills.

Available in `26.1106.133631` [ladder fault recovery markers](logic-viewer.md#fault-recovery-in-the-ladder-monitor)
label the skipped instruction with its cleared fault code and keep the
recorded power visible on the rung.

Available in `26.1106.132745` [ladder bitwise array fault recovery](controller-handlers.md#recover-a-ladder-bitwise-array-fault)
lets handlers clear Type 4 Code 20 on AND, OR, XOR, NOT, MVM and BTD.
The faulted instruction skips its destination write and the rung resumes.

Available in `26.1106.131908` [ladder arithmetic array fault recovery](controller-handlers.md#recover-a-ladder-arithmetic-array-fault)
lets handlers clear Type 4 Code 20 on ADD, SUB, MUL, DIV, MOD, NEG, ABS
and CPT. The faulted instruction skips its destination write and the
rung resumes.

Available in `26.1106.131127` [ladder JSR argument fault recovery](controller-handlers.md#recover-a-jsr-argument-fault)
skips a call after a handler clears Type 4 Code 20 raised during input or
return-destination selection. Callee faults keep their own instruction and
routine attribution.

Available in `26.1106.130358` [ladder COP and CPS fault recovery](controller-handlers.md#recover-cop-and-cps-array-faults)
skips out-of-bounds array copies after a Program or Controller Fault Handler
clears Type 4 Code 20. The destination keeps its prior values and the next
instruction runs.

Available in `26.1106.125652` [controller fallback for MOV faults](controller-handlers.md#escalate-an-uncleared-program-fault)
lets a ladder Controller Fault Handler recover Type 4 Code 20 and resume
the scan when a Program routine finishes without clearing or its assignment
is proven absent.

Available in `26.1106.124732` [ladder Program fault recovery](controller-handlers.md#recover-a-ladder-mov-array-fault)
handles out-of-bounds MOV as Type 4 Code 20. A configured routine can clear
the fault and resume at the next instruction. Unsuccessful recovery rolls
back the scan.

Available in `26.1106.123612` [ladder handler subroutines](controller-handlers.md#call-ladder-diagnostic-subroutines)
support same-program JSR/SBR/RET calls and keep diagnostic writes and fault
clearing in the same transaction across the call chain.

Available in `26.1106.122232` [structured fault records](controller-handlers.md#read-and-clear-a-structured-fault-record)
let ladder handlers read and clear the LINT and split-DINT timestamp layouts
through the first UDT member.

Available in `26.1106.120850` [ladder fault clearing](controller-handlers.md#clear-an-active-fault-in-ladder-logic)
lets a handler clear a simulated I/O major fault with a zero Type/Code
record. The clear commits only when the handler finishes successfully.

Available in `26.1106.115701` [ladder controller fault capture](controller-handlers.md#simulated-io-fault-capture)
runs a bounded handler once for simulated I/O major faults, including an
in-handler MajorFaultRecord read and rollback on handler failure.

Available in `26.1106.114118` [upstream faults at Run entry](gsv-configuration.md#required-module-fault-at-run-entry)
latch Type 3 Code 23 when an explicit upstream fault blocks a required route.
Inhibited routes stay out of the startup check.

Available in `26.1106.113325` [loss of required I/O through an upstream fault](gsv-configuration.md#required-module-loss-through-an-upstream-fault)
latches Type 3 Code 16 when a required Running module becomes Waiting.
Recovery requires both affected connections to be effectively Running.

Available in `26.1106.112448` [required module fault at Run entry](gsv-configuration.md#required-module-fault-at-run-entry)
latches Type 3 Code 23 before prescan for an explicitly faulted required
connection. The model checks the staged state immediately.

Available in `26.1106.111517` [clear a simulated I/O major fault](gsv-configuration.md#required-module-loss-during-run)
returns to Program after the required connection recovers. It preserves
the project state and leaves Run as a separate action.

Available in `26.1106.105957` [required module loss during Run](gsv-configuration.md#required-module-loss-during-run)
trips a latched I/O major fault on an explicit Running-to-Faulted connection
transition.

Available in `26.1106.104547` [browser module simulation controls](gsv-configuration.md#simulated-module-connection)
set Running, Faulted or Clear input from Device I/O. The panel displays
the effective state alongside the input.

Available in `26.1106.103111` [aggregate Module LEDStatus](gsv-configuration.md#simulated-module-ledstatus)
summarizes effective simulated connection states and withholds ambiguous
results. Module Status Lab shows the change from none to some Running.

Available in `26.1106.101924` [simulated module connection inputs](gsv-configuration.md#simulated-module-connection)
let ladder and ST read Running, Faulted, FaultCode and FaultInfo from an
explicit test input. Module Status Lab demonstrates fault and recovery.

Available in `26.1106.100909` [Module EntryStatus Waiting](gsv-configuration.md#named-module-status)
reports an inhibited routed dependency while preserving a module's own
Inhibited state. Module Status Lab demonstrates a parent Mode change.

Available in `26.1106.095832` [remote ControlLogix backplane Path reads](gsv-configuration.md#remote-controllogix-backplane-path)
extend qualified Ethernet routes with a remote rack slot in ladder and ST.
Module Status Lab displays the configured path to a remote input module.

Available in `26.1106.094856` [Module Ethernet Path reads](gsv-configuration.md#module-ethernet-path)
derive IPv4 routes through a 5580 embedded Ethernet port or a local EN2T/EN2TR.
Module Status Lab displays the counted route to a configured POINT I/O adapter.

Available in `26.1106.093850` [Module backplane Path reads](gsv-configuration.md#module-backplane-path)
derive a counted port-and-slot route from explicit local chassis settings.
Module Status Lab shows the written bytes and unchanged adjacent cells.

Available in `26.1106.092923` [Module Mode writes](gsv-configuration.md#named-module-status)
let ladder and ST change the inhibit and major-fault mode bits with immediate
readback and rollback. Connection and device models remain future work.

Available in `26.1106.092040` [named Module status](gsv-configuration.md#named-module-status)
reads explicit Mode bits and inhibited EntryStatus in ladder and ST. Module
Status Lab exercises both reads before connection and device models are added.

Available in `26.1106.090742` [CST and WallClockTime offset reads](wall-clock-gsv.md#coordinated-system-time)
use the application-lifetime monotonic counter, with exact word pairs and
range-checked duration destinations. System Lab demonstrates both reads.

Available in `26.1106.085056` [WallClockTime calendar records](wall-clock-gsv.md#calendar-records)
write seven declared DINT fields from the first member operand. System Lab
shows the named values and preserves the trailing field.

Available in `26.1106.073147` [ladder alarms in AOIs](ladder-alarm.md#ladder-alarms-in-add-on-instructions)
allow ALMD and ALMA to use scalar alarm records passed by reference. AOI Alarm
Lab demonstrates qualification, acknowledgment and an authored false routine.

Available in `26.1106.063931` [ladder ALMA delay interruption](ladder-alarm.md#analog-level-alarms)
restarts an unfinished level delay after a false rung and shows the delay
preset on the faceplate. An already-qualified excursion retains its delay state.

Available in `26.1105.204656` [ladder ALMA timestamps](ladder-alarm.md#analog-alarm-timestamps)
record per-condition detection and shared state changes as exact UTC
microseconds. Alarm Lab shows the timestamps in the instruction inspector.

Available in `26.1105.203755` [ladder ALMA shelving](ladder-alarm.md#analog-alarm-shelving)
gives each level and rate-of-change condition its own shelf timer. Alarm Lab
shows which conditions are shelved while their alarm detection continues.

Available in `26.1105.202538` [ladder ALMA rate of change](ladder-alarm.md#rate-of-change)
adds sampled positive and negative alarm conditions, counts, acknowledgment
and configuration diagnostics. Alarm Lab shows the live rate on the faceplate.

Available in `26.1105.200737` [ladder ALMA level alarms](ladder-alarm.md#analog-level-alarms)
add four alarm levels, directional delay, deadband, acknowledgment and
configuration diagnostics. Ladder ALMD also accepts the five-operand
neutral-text export form.

Available in `26.1105.195653` [ladder ALMD diagnostics](ladder-alarm.md#diagnostics)
keep alarm evaluation active when severity is out of range. Status reports
configuration and input quality separately, and Alarm Lab shows both.

Available in `26.1105.194612` [ladder ALMD timestamps](ladder-alarm.md#timestamps)
use WallClockTime or ProgTime, retain the first detection time through a
minimum-duration delay, and expose exact LINT values in Alarm Lab.

Available in `26.1105.193517` [ladder alarm shelving](ladder-alarm.md#shelving)
adds operator shelf and reshelf commands, manual unshelving, and expiration on
the simulated clock. Alarm Lab demonstrates acknowledgment after expiration.

Available in `26.1105.192642` [ladder alarm suppression](ladder-alarm.md#suppression)
adds program and operator commands. Alarm Lab shows that a suppressed alarm
still activates and counts, and an active alarm requests acknowledgment when
unsuppressed.

Available in `26.1105.190432` [ladder digital alarms](ladder-alarm.md) add scalar
Alarm-format ALARM_DIGITAL storage and ALMD execution. Alarm Lab demonstrates
minimum duration, latch and acknowledgment/reset, and an active-low alarm.

Available in `26.1105.185210` [MID copy windows](string-operations.md#mid-copy-windows)
enforce source DATA bounds and read only the requested bytes in ladder and ST.
String Lab demonstrates a copy from a partially populated source.

Available in `26.1105.183658` [STOD decimal parsing](string-conversions.md#stod-decimal-input)
uses the whole-number part of the first decimal in ladder and ST. String Lab
shows STOD and STOR processing the same ASCII input.

Available in `26.1105.182758` [DTOS accepts REAL tags](string-conversions.md#dtos-with-real-input)
in ladder and ST. String Lab shows how the same input produces rounded integer
text with DTOS and fractional text with RTOS.

Available in `26.1105.181607` [ladder string comparison literals](string-operations.md#ladder-string-comparison-literals)
add quoted operands to the six standalone relations. String Lab demonstrates
case, prefix ordering, and coil rollback after an invalid index.

Available in `26.1105.175855` [ladder string MOV](string-operations.md#ladder-string-mov)
adds STRING and user-string copies from tags or quoted literals. String Lab
demonstrates capacity clipping, literal punctuation and rollback.

Available in `26.1105.174720` [binary64 ladder FSC](file-search.md#binary64-searches)
adds LREAL comparisons in ALL, numeric and INC modes. Stats Lab shows the
first match, resume after IN clears, and cursor rollback after a fault.

Available in `26.1105.172023` [binary64 ladder FAL](file-arithmetic.md#binary64-expressions)
adds LREAL and mixed numeric expressions in ALL, numeric and INC modes.
Stats Lab demonstrates partial-file rollback, REAL results and integer rounding.

Available in `26.1105.170122` [plain immediates with wide tags](typed-bitwise-operands.md#plain-immediates-with-wide-tags)
add 32-bit radix masks and signed DINT constants to mixed ladder AND, OR, XOR,
NOT and MEQ. Bit Lab demonstrates low-bit selection and exact ULINT results.

Available in `26.1105.165147` [mixed floating and integer bitwise forms](scalar-math.md#mixed-floating-and-integer-bitwise-operands)
add wide/unsigned integer tags and typed integer constants alongside REAL
and LREAL. Bit Lab demonstrates exact unsigned results and scan rollback.

Available in `26.1105.163752` [LREAL ladder bitwise operands](scalar-math.md#lreal-operands-in-ladder-bitwise-instructions)
round LREAL to signed LINT before AND, OR, XOR and NOT. Bit Lab
demonstrates exact results above 2^53 and LREAL destination rounding.

Available in `26.1105.162705` [REAL ladder bitwise operands](scalar-math.md#real-operands-in-ladder-bitwise-instructions)
round REAL to DINT before AND, OR, XOR and NOT, with optional REAL results.
Bit Lab shows rounding and scan rollback when the conversion overflows.

Available in `26.1105.161302` [controller-only Module status](gsv-configuration.md#controller-only-module-status)
adds LEDStatus and ForceStatus to ladder and ST. Both support an INT or
the low word of a known DINT.

Available in `26.1105.160158` [Controller source flags](gsv-configuration.md#controller-source-flags)
read producer RPI, redundancy enablement, test-edit retention and
firmware-update inhibition from explicit project settings in ladder and ST.

Available in `26.1105.155020` [ControllerDevice Status](gsv-configuration.md#controller-device-status)
reads the emulator's Remote Program, Remote Run and fault-entry status in
ladder and ST. The Logix EtherNet/IP endpoint uses the same word encoding.

Available in `26.1105.154033` [ControllerDevice GSV](gsv-configuration.md#controller-device-identity)
reads the v35 5580 catalog name, product and firmware codes, device type and
vendor in ladder and ST. System Lab demonstrates the counted SINT name.

Available in `26.1105.152847` [object identity GSV](gsv-configuration.md#object-identity-reads)
reads Program and Routine names and emulator Task slots in ladder and ST.
Routine THIS follows nested calls. System Lab demonstrates both languages.

Available in `26.1105.151815` [Program DisableFlag](program-disable.md#scope-and-readback)
uses the existing enabled runtime default when an ordinary Program omits
Disabled. Protocol byte 19 still requires explicit source data.

Available in `26.1105.150822` [activation of imported disabled Programs](program-disable.md#enabling-an-imported-disabled-program)
supports explicitly referenced scheduled targets. Prescan waits for the first
enabled invocation and rolls back with it. System Lab includes StandbyProgram.

Available in `26.1105.145204` [Program DisableFlag](program-disable.md)
controls eligible scheduled Programs in ladder and ST. Live readback, first
scan after re-enable and rollback are covered independently of Task releases.

Available in `26.1105.144033` [LastScanTime](scan-time-gsv.md#resetting-lastscantime) and
[Task StartTime](task-start-gsv.md#resetting-task-starttime) accept known-zero
SSV sources. The resets preserve the scan maxima and interval baseline.

Available in `26.1105.142703` [Task interval resets](task-start-gsv.md#resetting-task-intervals)
clear either interval independently with a known-zero TIME or word pair.
System Lab demonstrates ladder and ST readback and transactional rollback.

Available in `26.1105.141552` [scan maximum resets](scan-time-gsv.md#resetting-maxscantime)
clear a Program or Task maximum through ladder/ST SSV from a known zero.
The reset preserves the other measurements and commits with the full advance.

Available in `26.1105.134905` [runtime Event timeout settings](event-tasks.md#runtime-timeout-settings)
add Rate and EnableTimeOut SSV, immediate GSV readback and transactional
deadline changes. Event Lab includes runtime controls for its fallback task.

Available in `26.1105.110205` [configured Event timeouts](event-tasks.md#configured-timeouts)
schedule instruction-only fallback releases on the simulated clock, rearm after
completion and latch Status bit 1. Event lab includes a 35 ms example.

Available in `26.1105.104728` [Task Watchdog settings](gsv-configuration.md#changing-a-task-watchdog)
support exact DINT microseconds, Continuous/Periodic zero-write defaults and
live GSV readback. Task watchdog expiration and fault handlers remain open.

Available in `26.1105.103707` [Periodic and Event Task Priority](gsv-configuration.md#changing-a-task-priority)
accepts SSV INT writes with immediate GSV readback. Committed priorities govern
the next advance's release and Event order. System Lab shows SlowTask promotion.

Available in `26.1105.102326` [Periodic Task Rate](gsv-configuration.md#changing-a-periodic-task-rate)
supports whole-millisecond runtime changes through SSV and live GSV readback.
Changed periods start a new phase at the successful advance boundary.

Available in `26.1105.100847` [typed clock and timing GSV](time-date-storage.md#reading-timestamps-and-durations-with-gsv)
writes DT clock and Task start timestamps, TIME intervals and TIME32 scan
durations. System Lab shows the live UTC clock alongside committed measurements.

Available in `26.1105.094954` [exact time ADD and SUB](time-date-storage.md#exact-time-arithmetic)
handle durations, timestamp offsets and signed elapsed time. Data Lab
demonstrates a one-nanosecond timestamp difference.

Available in `26.1105.093801` [exact temporal operands](time-date-storage.md#exact-mixed-operands)
add same-family moves and comparisons and a raw LINT/LDT bridge. The ladder
inspector shows exact parsed time literal ticks.

Available in `26.1105.091610` [time and date storage](time-date-storage.md)
adds DT, LDT, TIME32, TIME and LTIME for matching ladder MOV and relations,
plus CLR. Data Lab shows nanosecond timestamp ordering.

Available in `26.1105.085827` [literal CONTROL initialization](control-operations.md#literal-len-and-pos-on-import)
seeds LEN/POS for sixteen ladder forms, including both FBC/DDT backing records.
Control lab demonstrates BSL and a shared FFL/FFU record.

Available in `26.1105.084258` [literal timer and counter initialization](ladder-timers.md#literal-presets-on-import)
seeds PRE/ACC for directly addressed records on Standard ladder import. Timer
lab demonstrates a retained timer seed and a signed counter seed.

Available in `26.1105.082615`: [wide integer SQR and XPY](math-operations.md#wide-integer-roots-and-powers).
Integer-only calls with a LINT or unsigned operand preserve exact input
values, check the result range and reject oversized powers before evaluation.
Integer lab includes ExactRootPower.

Available in `26.1105.081222`: [REAL math with LINT and unsigned results](real-destination-math.md#wide-and-unsigned-integer-results)
for nineteen ladder math forms. The float32 result rounds to the nearest integer
with ties to even and checked bounds. Integer lab includes RealIntegerOutputs.

Available in `26.1105.075557`: [LREAL inputs with REAL and integer results](lreal-math-literals.md#real-and-integer-results)
for nineteen standalone ladder math forms. Binary64 calculation precedes the
final destination conversion. Wide expression lab includes Binary64SourceResults.

Available in `26.1105.073842`: [typed FRD/TOD sources](numeric-conversions.md#typed-source-immediates)
and [LREAL TRN constants](lreal-truncate.md). FRD decodes the declared pattern,
TOD packs the exact integer value and TRN truncates at the selected source
precision. Conversion lab includes the gated TypedImmediateConversions routine.

Available in `26.1104.182610`: [typed bitwise operands](typed-bitwise-operands.md).
AND/OR/XOR/NOT/MEQ accept decimal L/U/UL sources under declared-width pattern
rules, mixing integer tags and legacy 32-bit immediates. Zero extension, integer
result truncation/reinterpretation, lazy operands and AOI rollback are covered.
Wide expression lab adds BitwiseOperandConstants. Other types/consumers, typed
radix and native status/fault/lifecycle parity remain separate.

Available in `26.1104.180138`: [typed integer operands](typed-integer-operands.md).
Seven integer-result arithmetic forms and seven integer comparisons accept
decimal L/U/UL constants under existing range-preserving rules. Source ranges
are checked structurally, calculation stays exact and constant-only forms work.
Wide expression lab adds IntegerOperandConstants. Narrowing, invented common
types, bitwise/MEQ/other consumers and native parity remain separate.

Available in `26.1104.174245`: [typed integers in REAL operations](real-integer-literals.md).
Decimal L/U/UL constants now work across nineteen REAL-result ladder math forms
and seven actual-REAL-tag comparisons. Declared integer ranges precede float32
conversion. LREAL inputs select [binary64](lreal-math-literals.md#real-and-integer-results).
Wide expression lab adds RealIntegerConstants.
Other result/consumer profiles, typed radix and native parity remain separate.

Available in `26.1104.172031`: [LREAL comparison constants](lreal-comparison-literals.md).
Six relations and LIM accept bounded DINT/finite REAL and decimal typed integer
or floating L/l constants when a declared LREAL tag or floating L/l literal
selects binary64. Constant-only calls, both/all operand positions, source precision,
inclusive/reversed limits, lazy selection and AOI rollback are covered. Wide
expression lab adds ComparisonConstants. Other profiles and native parity remain open.

Available in `26.1104.165922`: [LREAL standalone math constants](lreal-math-literals.md).
Nineteen arithmetic, power and unary forms accept bounded DINT/finite REAL and
decimal L/U/UL integer or floating L/l constants with a scalar LREAL result.
Declared source precision precedes binary64 calculation; selection, unknown
writes and AOI rollback retain their rules. Wide expression lab adds MathConstants.
Other result/consumer profiles, typed radix and native parity remain separate.

Available in `26.1104.164359`: [DINT radix MOV constants](radix-mov-literals.md).
Binary, octal and hexadecimal unsuffixed sources zero-fill to 32 bits and
interpret bit 31 as the signed DINT top bit before numeric conversion. The
ladder face and inspector show that source value; Wide expression lab adds
RadixMoves. Typed radix, other consumers and native parity remain separate.

Available in `26.1104.143546`: [floating constants in LREAL expressions](lreal-literals.md).
Unsuffixed decimals/scientific constants use finite REAL precision before
promotion; L/l-suffixed floating constants retain binary64 and can select the
LREAL profile without tags. Scoped parsing/caches keep generic, file, ST and
subscript consumers separate. Wide expression lab adds FloatingConstants.
Other typed forms and native numerical/status/fault/lifecycle parity remain open.

Available in `26.1104.141122`: [LREAL CPT result conversions](lreal-results.md).
LREAL expressions can store representable results in all ten numeric types.
Arithmetic stays binary64 until the final nearest-even integer or finite REAL
conversion; lazy selection, unknown full writes and AOI rollback retain their
rules. Wide expression lab adds Binary64Results. Native numerical/status/fault
behavior, broader literals and other consumers remain separate.

Available in `26.1104.134906`: [LREAL CPT/CMP expressions](lreal-expressions.md).
LREAL sources or CPT destinations select finite binary64 arithmetic, mixed
numeric tags, thirteen functions, six relations and eager Boolean composition.
Copied scalar AOI LREAL inputs/outputs retain source precision and exact output
types. Wide expression lab adds Binary64. Narrowing destinations, floating/typed
literals, other consumers and native numerical/status/fault parity remain separate.

Available in `26.1104.132555`: [integer SQR expressions](ladder-integer-roots.md).
SQR no longer forces eligible narrow CPT/CMP/FAL/FSC expressions to REAL. Each
integer root uses finite float32 input/result and nearest-even DINT conversion
before the next operator. Existing REAL/ST/alias and file/AOI behavior retains
its rules. Control lab contrasts both results. Wider forms and native numerical/
status/fault/lifecycle parity remain separate.

Available in `26.1104.130831`: [integer expression powers](ladder-integer-power.md).
CPT/CMP and FAL/FSC support SINT/INT/DINT bases and exponents with checked
DINT intermediates and exponents 0..31. Arithmetic/BCD composition, lazy
selection, file distribution and AOI rollback retain existing rules. Control
lab adds IntegerPower. Negative/larger exponents, wide forms and native
numerical/status/fault/lifecycle parity remain separate.

Available in `26.1104.123302`: [BCD FAL/FSC expressions](file-bcd.md).
Narrow FRD/TOD expressions now share the CPT/CMP conversion rules in file
transforms/searches. ALL/numeric/INC distribution, held/done/inhibit paths,
canonical progress, copied AOI bindings and atomic recovery retain their
existing contracts. Control lab adds BcdFiles examples. Broader types/languages,
saved active INC and native conversion/cursor/fault/lifecycle parity remain separate.

Available in `26.1104.120940`: [BCD CMP expressions](cmp-bcd.md).
FRD/TOD compose with integer arithmetic, six relations and Boolean conditions.
Scoped parsing/caches keep file/ST consumers separate. Lazy operands, required
arguments and warm AOI conditional writes retain atomic recovery. Bit lab adds
match-coil and fault-recovery examples. Wider/REAL/string mixtures and native
conversion/status/fault/lifecycle parity remain separate.

Available in `26.1104.114926`: [BCD CPT expressions](cpt-bcd.md).
FRD/TOD use narrow signed inputs and checked DINT intermediates, complete
eight-nibble decoding and bounded packed results. Nesting, arithmetic/bitwise
composition, aliases/UDTs/indirect destinations, lazy operands and copied AOI
inputs/InOut/local state retain rollback. Bit lab adds a gated conversion routine.
Other consumers/types, math flags and native parity remain separate.

Available in `26.1104.112443`: [sequencer source types](sequencer-sources.md).
SQL/SQI use dedicated SINT/INT/DINT scalar validation and complete 32-bit source
patterns. SQL preserves signed narrow values; SQI retains the existing signed
source comparison and declared-width masks. SQO requires DINT output, and REAL/
other excluded payloads are blocked before execution. Sequence lab adds narrow
teaching/comparison and held output examples. State/lazy/AOI rollback contracts
remain; native conversion/status/fault/lifecycle parity remains separate.

Available in `26.1104.105855`: [array-index functions](array-index-functions.md).
FRD/TOD/SQR extend existing v35 5580 references with checked DINT arguments and
results, eight-nibble BCD, bounded signed packing and float32/nearest-even roots.
Nesting, arithmetic, source/destination refs, existing ST/AOI bindings, lazy
selection and rollback are covered. Viewer snapshots resolve the same forms;
Bit lab adds a gated example. Generic BCD expressions, other functions/types/
profiles and native precision/status/fault/lifecycle parity remain separate.

Available in `26.1104.102844`: [array-index expressions](array-index-expressions.md).
The v35 5580 model adds integer division and AND/OR/XOR/NOT in subscripts,
checked DINT intermediates and exact single-tag indices for all eight integer
types. Structural/lazy selection, aliases, UDT members, existing ST and warm AOI
bindings retain rollback. Bit lab demonstrates division, masks and wide indices.
Subscript functions, wide arithmetic, broader profiles and native parity remain
separate.

Available in `26.1104.100623`: [REAL-result math](real-destination-math.md).
A REAL destination selects finite float32 inputs and result for seven arithmetic
forms, XPY and eleven unary forms. All nine integer/REAL tag types and bounded
integer/finite floating constants qualify. Integer lab demonstrates corrected
DINT input rounding, wide inputs, unary/power results and independent domain/
zero/overflow/late-fault recovery. LREAL narrowing and native numerical/status/
fault/lifecycle parity remain separate.

Available in `26.1104.094330`: [REAL comparison promotion](mixed-real-comparisons.md).
Six direct relations and LIM convert all operands to finite float32 when a REAL
tag is present and no LREAL input selects binary64. All nine numeric source
types, bounded integer/finite floating constants, inclusive/reversed limits and
source preservation are covered. Integer lab demonstrates corrected DINT
rounding, collapsed bounds, wide values, literal conversion and precedence.
Integer-only ordering stays exact. Broader expressions/profiles and native
precision/status/fault/lifecycle parity remain separate.

Available in `26.1104.092011`: [LREAL arithmetic result selection](lreal-destination-math.md).
The result selects finite binary64 for seven basic math instructions and XPY
across all numeric tag types and bounded signed DINT constants. Constant-only
calls and sources without LREAL now execute. Fractional division, precision and
wide promotion rounding are explicit; comparison selection is unchanged. Integer
lab adds guarded examples and faults. Floating/typed/larger literals, other
result conversions, expressions and native parity remain separate.

Available in `26.1104.085804`: [numeric unary inputs with LREAL results](lreal-unary-sources.md).
Eleven roots/logs/angle/trig forms accept all ten numeric tag types and bounded
signed DINT constants when the destination is LREAL. Binary64 conversion, stored
REAL precision, unknown full writes, lazy operands and advance/AOI rollback are
covered. Math lab adds precision, unsigned roots and separate domain/overflow/
late-fault examples. Other result types, floating/typed/larger literals, broader
expressions and native numerical/status/fault/lifecycle parity remain separate.

Available in `26.1104.083644`: [mixed numeric LREAL powers](mixed-lreal-power.md).
XPY accepts all numeric tag pairs containing LREAL and bounded signed DINT
constants in either source position, with a LREAL result. Finite binary64 math,
precision/promotion, lazy references, full unknown writes and advance/AOI rollback
retain their rules. Math lab adds mixed/constant powers and domain/overflow/late
faults. Other advanced forms, floating/typed/larger literals, expressions and
native numerical/status/fault/lifecycle parity remain separate.

Available in `26.1104.081351`: [integer constants with LREAL](lreal-constants.md).
ADD/SUB/MUL/DIV/MOD, six direct relations and LIM accept signed DINT-range
integer constants promoted exactly to binary64. An actual LREAL source is still
required; arithmetic results stay LREAL. Lazy references, unknown full writes,
source ordering and whole-advance/AOI rollback remain covered. Integer lab adds
a gated constant section. Floating/typed/larger literals, advanced math and
expressions, other controller profiles and native parity remain separate.

Available in `26.1104.021141`: [mixed-tag LREAL comparisons](mixed-lreal-comparisons.md).
Six direct relations and LIM promote numeric tag inputs to finite binary64 when
at least one input is LREAL. Both source orders, all limit positions, inclusive/
reversed limits, read-only operands and existing lazy/rollback rules are covered.
Integer lab adds gated precision, stored-REAL, large-integer rounding and fault
examples. Immediates, CMP/ST expressions, MEQ, broader profiles and native
numerical/status/fault/lifecycle equivalence remain separate.

Available in `26.1104.020009`: [mixed-tag LREAL arithmetic](mixed-lreal-math.md).
ADD/SUB/MUL/DIV/MOD accept all ten numeric source tag types when at least one
input and the result are LREAL. Inputs promote to finite binary64 before math.
Integer lab demonstrates DINT precision, stored REAL precision, signed/unsigned
64-bit rounding and atomic fault recovery. Immediate operands, LREAL results
without a LREAL input, narrowing results, mixed comparisons/advanced math, ST/
CPT/CMP and native precision/status/fault/lifecycle parity remain separate.

Available in `26.1104.014542`: [LREAL numeric byte copies](lreal-copy.md).
COP/CPS add finite eight-byte little-endian images, mixed numeric regions and
partial-byte preservation to the existing logical clipping/budget/rollback rules.
Byte copy lab adds selected outputs, precision round trips and invalid-image/
late-fault controls. Aggregate ABI, base-tag traversal, nonfinite payloads and
native synchronization/fault/lifecycle parity remain separate.

Available in `26.1104.013306`: [LREAL ladder truncation](lreal-truncate.md).
TRN consumes REAL or LREAL tags and writes representable signed/unsigned integer
or REAL/LREAL results. Binary64 sources retain their precision before truncation;
REAL sources and untyped immediates retain float32 behavior. Math lab adds a
gated example with selected outputs and signed/unsigned boundary inputs. Existing
SIZE types, ST/FBD forms and native numerical/status/fault/lifecycle qualification
remain separate.

Available in `26.1104.011710`: [tagged LREAL advanced math](lreal-advanced.md).
SQR/XPY/LN/LOG/DEG/RAD and six trigonometric forms use finite binary64
inputs/results with matching LREAL tags. Structural/lazy selection, complete
unknown writes, alias/member/AOI arrays and advance rollback remain. Math lab
adds a gated twelve-form example with precision/domain/late-fault controls.
Mixed types/immediates, ST/CPT/CMP, newer mnemonic aliases and native numerical/
status/fault/lifecycle parity remain separate.

Available in `26.1104.005430`: [tagged LREAL ladder math](lreal-math.md).
ADD/SUB/MUL/DIV/MOD/NEG/ABS and six direct relations/LIM retain finite binary64
values through matching LREAL tags. Structural/lazy references, unknown complete
writes, selected AOI arrays and whole-advance rollback remain. Integer lab adds
gated math, comparison and zero-divisor/late-fault examples. Mixed types and
immediates, ST/CPT/CMP, advanced math and native precision/status/lifecycle parity
remain separate.

Available in `26.1104.003503`: [finite LREAL storage](lreal-storage.md).
Scalar/array/member values retain binary64 precision. Ladder MOV/CLR converts
across ten numeric types; atomic tag reads/writes use eight-byte LREAL values.
Existing permission, unknown-data, fragment and rollback checks remain. Integer
lab adds a gated precision/conversion example. LREAL arithmetic, ST expressions,
aggregate wire/copy forms and native precision/status/lifecycle parity remain
separate.

Available in `26.1105.140355`: [TIME32 Task interval word pairs](task-start-gsv.md).
Ladder and ST can read the committed minimum or maximum interval into two
contiguous TIME32 elements. Both words are checked before writing. System lab
includes ladder minimum and ST maximum examples alongside existing TIME and
DINT forms.

Available in `26.1104.001622`: [Task start/interval GSV](task-start-gsv.md).
Named/THIS ladder and ST read committed StartTime and minimum/maximum intervals
for eligible Continuous/Periodic/instruction-only Event tasks. Independent
actual host starts share prior-advance visibility, complete 64-bit output
windows and whole-advance rollback. System lab adds guarded ladder/ST examples.
These measurements do not predict simulated task rates or native performance;
SSV/time types/Safety/native visibility and lifecycle parity remain separate.

Available in `26.1103.235756`: [Event OverlapCount GSV/SSV](event-overlap-count.md).
Named and THIS ladder/ST calls read the live active-request count and reset it
from an exact known-zero DINT. Counter reset and Status clearing are independent;
resets between requests preserve later increments. Absolute commit validates
counts and retains whole-advance rollback and detached lifecycle. Event lab
adds guarded count/reset and late-fault examples. Periodic/Safety/other Event,
native overflow/protocol/status/lifecycle qualification remain separate.

Available in `26.1103.233755`: [Event task scan-time GSV](event-task-timing.md).
Qualified instruction-only Events retain independent successful last/maximum
invocation durations, with prior-advance named/THIS/ST visibility. Program THIS
also selects ordinary Event contexts. Ignored, overlapping, coalesced and
canceled requests add no timing records; initially inhibited Events can be
enabled and measured. Whole-advance rollback and detached lifecycle are retained.
Event lab adds comparison/guard/inhibition/fault examples. Native timing/status
protocols, precision, scheduling and controller equivalence remain separate.

Available in `26.1103.231834`: [runtime Event inhibition](event-task-inhibition.md).
Named and THIS SSV InhibitTask control qualified Event requests and pending
dispatch; the active body completes. Ignored work is not replayed, accepted
status stays latched, and an initially inhibited Event can be enabled then
self-inhibit. Live GSV flags and explicit Event settings support ordinary
contexts. Event lab demonstrates named controls, THIS settings and late rollback.
Other Event sources/Safety/AOI/harness and native cancellation/lifecycle parity
remain separate.

Available in `26.1103.230102`: [logical Event task Status](event-task-status.md).
GSV/SSV read and replace accepted-request/active-overlap bits in ladder/ST,
including THIS inside qualified Event tasks. Live words are latched until
cleared; pending duplicates retain coalescing. Status, values and scheduling
commit only with a successful advance. Event lab adds guarded read-clear,
THIS/named/ST and rollback examples. External events and other bits,
AOI/harness/Safety and native protocol/status/lifecycle parity remain separate.

Available in `26.1103.224555`: [multi-task scan-time GSV](scan-time-gsv.md).
Eligible Standard Continuous/Periodic Tasks retain independent last/maximum
interpreter invocation durations and execution counts. Named and ordinary THIS
reads use the previous successful advance; runtime inhibition retains counters.
Failed advances discard all uncommitted timings; routine replacement preserves
detached timing state. System lab demonstrates ladder/ST/THIS equality and
selected output guards. The existing single-Task protocol profile is unchanged;
Event/Safety timing and native timing/status/visibility parity remain separate.

Available in `26.1103.222552`: [current-instance GSV](current-instance-gsv.md).
THIS resolves to the ordinary scheduled Program or its unique Standard
Continuous/Periodic owner Task for existing settings/timing reads. Reached
calls verify active Task context; called ladder/ST routines retain their owner.
Configuration destinations now use structural/lazy preflight and complete
conservative ST FOR effects. System lab adds current-context examples. AOI,
harness, Event, empty/numeric instances, setters and native parity remain separate.

Available in `26.1103.220551`: [basic record queues](basic-record-queues.md).
Matching TIMER/COUNTER/CONTROL records and explicit UDTs containing them now
use ladder FFL/FFU/LFL/LFU. Full logical snapshots retain unknown fields; unloads
clear typed data without transferring private instruction histories. Existing
edges, bounds, aliases, exact AOI bindings and transactional rollback remain.
Record lab adds a called snapshot example. Native packed layouts, hidden state,
other operational/AOI schemas and broader language/profile parity remain separate.

Available in `26.1103.214730`: [byte/word packed BCD](numeric-conversions.md#byte-and-word-packed-bcd).
Ladder FRD/TOD accept all eight signed/unsigned integer source/destination types.
FRD weights the declared 2/4/8/16 nibbles; TOD packs within the destination
decimal capacity, retaining signed bit patterns. Lazy references, unknown full
writes, typed AOIs and transactional range/fault rollback remain. Conversion lab
adds a called byte/word example. Native saturation/status/fault equivalence,
BCD expressions, ST availability and broader FBD forms remain separate.

Available in `26.1103.213202`: [clipped aggregate operations](clipped-aggregates.md).
Matching COP/CPS and zero FLL stop at the selected logical array/member or
scalar; copies also stop at the remaining source. Complete records, unknowns,
sequential overlap, captured operands and transactional work limits remain.
Existing ST calls protect every written record in FOR analysis, with conservative
effects for changing selections. Data lab adds a called ladder example. Packed
base-tag traversal, native synchronization and lifecycle parity remain separate.

Available in `26.1103.210811`: [scan-time GSV](scan-time-gsv.md).
Program and Task LastScanTime/MaxScanTime read the preceding committed
interpreter timing snapshot in whole microseconds. Programs retain existing
scheduled-source eligibility; whole-Task last/max metrics now include independent
Standard Continuous/Periodic Tasks. Structural/lazy outputs, typed AOIs, complete conservative ST FOR
effects and timing/value rollback are modeled. System lab adds gated Program
examples. Native timing/visibility, broader fields/profiles and setters remain
separate.

Available in `26.1103.204552`: [wall-clock GSV](wall-clock-gsv.md).
Ladder and existing ST GSV calls read host UTC microseconds and seven-field
calendars, sharing the existing CIP clock. LocalDateTime requires the explicit
source UTC-local policy. Structural/lazy destinations, unknown full writes,
AOI windows and complete conservative ST FOR effects retain rollback. System
lab adds a called ladder routine and gated ST reads. Clock setters, non-UTC/DST,
Broader attributes and native parity remain separate.

Available in `26.1103.203024`: [numeric FIFO/LIFO conversions](queue-conversions.md).
FFL/LFL convert payloads to the selected queue element type; FFU/LFU convert
unloaded values to their destination type. Narrow integer sign extension,
low-bit narrowing and representable float32/nearest-even results share the
existing numeric storage model. Control lab adds a called example. Structural
selection, edges, logical boundaries, independent AOI types and transactional
rollback remain; wide types and native overflow/status/lifecycle parity remain
separate.

Available in `26.1103.201221`: [clipped numeric FLL](clipped-fills.md).
Oversized numeric requests stop at the selected logical array/member or scalar.
Source/length capture, conversions, lazy operands and rollback remain. Data lab
adds array/scalar examples. Existing emulator ST FLL calls share clipping with
complete conservative FOR write effects; native ST availability is separate.
Wide types, packed cross-member copying and native partial-effect parity remain
unqualified; aggregate zero fills now use the logical clipping documented above.

Available in `26.1103.195250`: [wide integer file operations](integer-files.md).
FAL adds exact matching LINT/unsigned transforms; FSC uses the existing wide/mixed
CMP profile. ALL, numeric and idle-source INC retain their current CONTROL and
iteration rules, including existing AOI forms. Stats lab adds exact signed and
unsigned examples. LREAL, wider literals, full FAL promotion and native status/
cursor/overflow/lifecycle parity remain separate.

Available in `26.1103.193217`: [UID/UIE interrupt control](interrupt-control.md).
Nested task-local masks defer higher-priority EVENT work until the outer UIE,
including called routines and existing ST calls. Event lab adds a gated nested
example. False/prescan and whole-advance rollback are covered. Unmatched pairs
are guarded software forms; native CPU/Periodic preemption, watchdog/fault and
persistent-state behavior remain separate.

Available in `26.1103.191933`: [indirect FOR operands](ladder-loops.md#runtime-selected-operands).
Ladder loops structurally validate runtime-selected scalar operands without
saved indices. True loops retain their selected index element for one invocation
and reselect terminal/step operands when read. Loop lab adds a gated example.
Existing types, inclusive ranges, BRK, budgets and rollback remain; native
sampling, overflow/status/lifecycle and hardware parity remain separate.

Available in `26.1103.190050`: [indirect routine arguments](indirect-routine-calls.md).
JSR callers select complete scalar/logical-record elements through runtime
indices. Structural preflight skips saved caller indices; true calls capture
input/return addresses before input copies. Existing ST calls share validation.
Call lab adds numeric and UDT examples. Exact type/dimension/count rules,
static SBR/RET, conservative overlap guards and native parity remain separate.

Available in `26.1103.184412`: [statistics operand selection](statistics-operands.md).
AVE/STD structurally validate result references without saved dynamic indices.
False and EN/DN/ER-inhibited calls skip result selection; fresh calculations
resolve actual results and full writes establish unknown elements. Stats lab
adds three called examples. Existing CONTROL/prescan, float32 calculations,
rounding, bounds, latches and native parity remain separate.

Available in `26.1103.182714`: [sequencer operand selection](sequencer-operands.md).
SQI/SQO/SQL structurally validate masks and payloads without saved dynamic
indices. False/invalid-state calls skip those operands; zero masks skip live
compared-source/output references after table checks. Held SQO/SQL still consume
live data without advancing again. Sequence lab adds a called routine. Existing
CONTROL/prescan, bounds/ER policies, algorithms and native parity remain separate.

Available in `26.1103.181119`: [CONTROL operand selection](control-operands.md).
Shift and FIFO/LIFO payloads use structural preflight and are consumed only on
paths that need data. CONTROL RES skips false/prescan live indices, establishes
unknown POS/flags, retains LEN and clears resolved modeled incremental progress.
Control lab adds a called indirect-operand routine. Existing prescan, edge/data
algorithms, runtime CONTROL reads and native parity remain separate.

Available in `26.1103.175514`: [matching aggregate COP/CPS](aggregate-copies.md).
Basic records, strings and explicit nested UDTs use structural/lazy operand
selection, captured complete windows, unknown propagation, independent storage
and scalar-member work limits. Data lab adds three gated copies. Existing ST
calls share validation; packed layouts, native clipping/private histories,
synchronization and parity remain separate.

Available in `26.1103.172122`: [declared-schema aggregate zero FLL](aggregate-fill.md).
Basic records, strings and explicit nested UDTs receive typed zero values even
when saved fields are unknown. Structural/lazy selection, captured windows and
source/length aliases, guarded records and AOI rollback are modeled. Data lab
adds four gated fills. Nonzero/REAL/wider source patterns, operational/AOI records,
packed layouts, native clipping/history resets and parity remain separate.

Available in `26.1103.165339`: [ladder timer state selection](ladder-timers.md).
TON/TOF/RTO require known nonnegative DINT PRE/ACC and only consume EN/DN when
that path needs their history. Unknown retained DN is preserved while false
and rejected when used. Existing millisecond recurrence, canonical clock
identities, prescan and rollback remain; Timer lab adds a called ladder routine.
Native clock/status/lifecycle parity and other profiles remain separate.

Available in `26.1103.163323`: [ladder counter/reset state selection](ladder-counters.md).
CTU/CTD require known DINT PRE/ACC and required BOOL history instead of treating
unknown edges as false. False counter rungs establish their own edge flag;
TIMER/COUNTER RES establishes ACC/status while preserving PRE and skips live
indices when false. Counter lab adds two ladder routines. Counter prescan still
needs actual indices; timer clocks, CONTROL RES and native parity remain separate.

Available in `26.1103.161651`: [numeric COP/CPS operand selection](numeric-copies.md#operand-selection).
Structural preflight checks types, shapes, permissions and literal bounds without
saved lengths, dynamic indices or numeric values. Reached copies retain byte
clipping, overlap, unknown/full/partial-write rules and runtime limits. Byte copy
lab adds a called ladder round trip. Existing ST calls share validation; aggregate
layouts, synchronization and native parity remain separate.

Available in `26.1103.155205`: [ladder string operand selection](string-operations.md#operand-selection).
String calls, direct string relations and string-bearing CMP validate types,
shapes and permissions without consuming saved data or dynamic indices. False
rungs and prescan skip live inputs; reached calls require source LEN/active DATA,
retain runtime range/capacity checks and can populate unknown destinations.
String lab adds six gated indexed rungs. AOI bindings and whole-advance rollback
are modeled; algorithms, encoding, broader types and native parity remain separate.

Available in `26.1103.151913`: [mixed CPT/CMP integer arithmetic](ladder-wide-expressions.md#mixed-integer-arithmetic).
Exact basic operations, unary signs and ABS use a common actual source type that
covers all source ranges. Every arithmetic subtree must contain that type; CPT's
destination matches it. Structural/lazy selection, required unknowns, full writes
and runtime/AOI rollback are modeled. The ladder expression lab adds nine gated
examples. Other intermediates, numeric bitwise mixtures, ST and native parity
remain separate.

Available in `26.1103.114348`: [numeric CPT/CMP operand selection](integer-expressions.md#operand-selection).
Structural preflight retains declared types, shapes, grammar and permissions while
allowing unknown saved operands and dynamic indices until reached. False/prescan
skip values, full CPT writes establish unknown results, true CMP remains eager,
and runtime/AOI rollback is modeled. Ladder wide expression lab adds four indexed
calculation examples. Calculations, promotion and native parity remain separate.

Available in `26.1103.113157`: [mixed integer CMP conditions](ladder-wide-expressions.md#mixed-integer-cmp).
Direct integer comparisons combine with eager Boolean logic when the highest-ranked
numeric tag type covers every tag range in the whole expression. Structural wide
CMP preflight, exact/read-only values, lazy rungs, required unknowns, AOI bindings
and runtime rollback are modeled. Integer lab adds eight gated examples. Mixed
arithmetic/bitwise/functions, broader promotion and native parity remain separate.

Available in `26.1103.111942`: [bounded constants in mixed limits](numeric-comparisons.md#bounded-constants-in-mixed-limits).
LIM accepts signed-DINT integer constants in Low, Test or High alongside mixed
integer tags, without relaxing complete tag ranges or unsigned representability.
Exact/read-only values, lazy selection, required unknowns, AOI bindings and
runtime rollback are modeled. Integer lab adds eight gated examples. Larger,
typed and REAL constants, broader promotion and native parity remain separate.

Available in `26.1103.110037`: [mixed integer ordering and limits](numeric-comparisons.md#mixed-integer-ordering-and-limits),
for standalone EQU/NEQ/LES/LEQ/GRT/GEQ/LIM. The highest-ranked declared tag type
must cover all complete operand ranges; numeric values and 64-bit precision
remain exact. Read-only/constant/alias/AOI sources, lazy selection and atomic
rollback are modeled. Integer lab adds nine gated examples. Lossy signed/unsigned
conversion, wide mixed literals, REAL/LREAL and native parity remain separate.

Available in `26.1103.103340`: [bounded arithmetic constants](scalar-math.md#bounded-arithmetic-constants),
for widening ladder ADD/SUB/MUL/DIV/MOD forms. Constants are signed-DINT integers
representable in the destination; source tags retain full-range type checks.
Both operand positions, exact integer results, lazy selection, unknown writes,
AOI bindings and rollback are modeled. Integer lab adds eight gated examples;
larger/typed/REAL literals and broader promotion remain separate.

Available in `26.1103.101035`: [widening integer tag arithmetic](scalar-math.md#widening-integer-tag-arithmetic),
for standalone ladder ADD/SUB/MUL/DIV/MOD/NEG/ABS. Mixed tag types are accepted
when the destination covers every complete source type range. Integer-exact
results, false/prescan selection, unknown writes, AOI binding and rollback remain.
Integer lab adds eight gated examples; mixed literals, narrowing, signed-to-
unsigned/REAL promotion and native status/fault parity remain separate.

Available in `26.1103.095341`: [scoped monitoring and label navigation](logic-viewer.md#instruction-presentation),
with program-local shadowing, AOI InOut aggregate resolution, exact snapshot-only
value lookup and JMP-to-LBL links through the inspector, double-click or Ctrl+Enter.
The viewer remains read-only; runtime execution coverage is unchanged.

Available in `26.1103.093714`: [AOI and instruction faceplates](logic-viewer.md#instruction-presentation),
with definition/instance headers, named and visible AOI parameters, Input/Output/
InOut markers, EN/ENO status, definition-logic navigation, built-in titles and
operands, saved TIMER/COUNTER/CONTROL members, and measured full-row layouts.
This changes read-only presentation; instruction execution coverage is unchanged.

Available in `26.1103.084226`: [Studio-style logic documents](logic-viewer.md),
ladder contact/coil symbols, rails and explicit branch wiring, read-only node
selection and operand details, exact values, zoom/fit, ST highlighting/call
navigation and FBD pins. The ladder graph separates nodes/ports/edges, source
mapping, layout and monitoring. The current [offline ladder editor](logic-viewer.md#offline-ladder-drafts)
uses the same graph.

Available in `26.1103.082411`: [32/64-bit BCD conversions](numeric-conversions.md#exact-64-bit-bcd),
DINT/UDINT/LINT/ULINT packed words, sixteen-digit wide capacity, exact signed/
unsigned patterns, representable results and existing aliases/AOI rollback.
Conversion Lab adds `WideConversions`. FRD/TOD 8/16-bit packed forms, saturation,
flags and native calculation/fault/lifecycle parity remain unfinished.

Available in `26.1103.081017`: [mixed integer-tag MEQ](numeric-comparisons.md#mixed-integer-tag-widths),
all eight signed/unsigned integer input types, zero-filled declared patterns,
read-only constants and exact 64-bit masks. Data Lab adds `MixedCompare`.
Wide immediate restrictions and arithmetic promotion remain separate; native
status/fault/lifecycle/layout parity remains unqualified.

Available in `26.1103.075330`: [mixed integer-tag bitwise forms](scalar-math.md#mixed-integer-tag-widths),
all eight signed/unsigned integer tag types for AND/OR/XOR/NOT, zero extension,
exact 64-bit values and typed destination bits. Bit Lab adds `MixedBitwise`.
Wide immediate forms retain homogeneous restrictions; arithmetic promotion,
floating-point bitwise and native status/fault/layout qualification remain open.

Available in `26.1103.073819`: [FRD/TOD/SWPB operand selection](numeric-conversions.md#operand-selection),
structural index preflight, false/prescan operand skips, actual true-call checks
and full writes to unknown results. Conversion Lab adds indexed round trips and
byte swapping. Type/calculation/range contracts and native status/fault/layout
boundaries remain unchanged.

Available in `26.1103.072635`: [MVM/BTD operand selection](bit-transfer.md#operand-selection),
v35 5580 structural preflight, false/prescan dynamic-index skips, full unknown
writes and existing partial-bit/address requirements. Bit Lab adds indexed
transfers. Runtime bit selection/clipping and older controller paths are unchanged;
remaining forms and native fault/status/layout qualification remain open.

Available in `26.1103.071432`: [standalone math operand selection](math-operations.md#operand-selection),
structural preflight for all twelve existing forms, false/prescan dynamic-index
skips, true reached-value checks and full unknown results. Math Lab adds indexed
root/power examples. Existing finite calculations, range rollback and native
precision/status/fault/lifecycle boundaries remain.

Available in `26.1103.070406`: [SINT/INT/DINT bitwise widths](scalar-math.md#sintintdint-bitwise-widths),
source zero extension for AND/OR/XOR/NOT, complement after promotion, signed
low-bit results, full unknown writes and Bit Lab examples. Mixed wide/unsigned/
REAL forms and native status/fault/lifecycle/layout qualification remain open.

Available in `26.1103.065425`: [finite ladder REAL MOD](scalar-math.md#finite-real-remainder),
SINT/INT/DINT/REAL source/result forms, float32 input/result conversion,
dividend-sign remainders, rounded integer results and transactional recovery.
Math Lab adds `RealModulo`; wide/unsigned/LREAL mixtures and native precision/
status/minor-fault behavior remain open.

Available in `26.1102.161542`: [scalar arithmetic/bitwise operand selection](scalar-math.md),
structural preflight, false/prescan skips and full unknown destination writes for
eleven existing operations. Math Lab adds a basic-operations section; complete
promotion/width/status/native fault qualification remains open.

Available in `26.1102.160128`: [numeric MOV/CLR](numeric-storage.md), all nine
signed/unsigned integer and REAL scalar combinations, typed zeros, structural
preflight and lazy/full unknown writes. Native status/REAL overflow and remaining
LREAL/time/date/string/aggregate forms remain open.

Available in `26.1102.154916`: [contacts/coils/one-shots](bit-logic.md), structural
BOOL preflight, complete unknown-value writes and state-dependent one-shot reads.
Bit Lab adds contact/latch/edge examples; packed backing preservation and native
layout/fault/postscan/lifecycle boundaries remain explicit.

Available in `26.1102.153859`: [lazy numeric comparisons](numeric-comparisons.md),
structural preflight for six relations plus MEQ/LIM, false/prescan index/value
skips, unknown-import recovery and existing exact wide/AOI forms. Native numeric
promotion, fault/status/lifecycle and broader profile qualification remain open.

Available in `26.1102.152534`: [SIZE/TRN forms](size-truncate.md), selected
array/string DATA dimensions without leaf reads, REAL SIZE results and signed/
unsigned TRN destinations. False/prescan reads remain lazy; unknown destinations
can be established. Direct string SIZE, LREAL and native overflow/status remain open.

Available in `26.1102.151103`: [numeric FLL](numeric-fill.md), integer low-bit
narrowing/sign extension, lazy source/length/index reads, full unknown-element
writes and typed AOI/local fills. Logical member bounds, representable REAL
conversion and aggregate/other-controller boundaries remain explicit.

Available in `26.1102.145714`: [BCD operand combinations](numeric-conversions.md),
SINT/INT TOD inputs, SINT/INT FRD results, exact integer round trips and range
rollback in Conversion Lab/AOIs. Packed values stay DINT; reverse width
combinations, wider types and native overflow/status behavior remain open.

Available in `26.1102.144504`: [integer AVE results](array-statistics.md),
SINT/INT/DINT rounding/range checks, canonical CONTROL-result exclusion and
Stats Lab examples. STD stays REAL-only. Existing dimension/reference/AOI/latch
contracts remain; native precision/status/fault/layout and partial POS stay open.

Available in `26.1102.143300`: [narrow integer ladder math results](math-operations.md),
covering all twelve existing math forms, float32-to-nearest-even conversion,
range rollback and Math Lab examples. Wider types, native precision/status/fault
behavior and full ladder/ST qualification remain open.

Available in `26.1102.114903`: [FBC/DDT references and AOIs](bit-diagnostic-references.md),
alias/indirect DINT windows, disjoint logical array/control members, lazy fixed
result windows and independent local/InOut learning with AOI Bit Lab. Native
address-sampling/status/fault/layout and broader AOI qualification remain open.

Available in `26.1102.113048`: [sorting references and AOIs](sort-references.md),
alias/indirect SRT windows, numeric InOut/saved local arrays, parent-array ST FOR
write protection and AOI Sort Lab. Native cursor/fault/layout and broader lifecycle
qualification remain open.

Available in `26.1102.112144`: [statistics references and AOIs](statistics-references.md),
alias/indirect AVE/STD windows, exact one/two/three-dimensional InOut and saved
local arrays, canonical binding rollback and AOI Statistics Lab. Partial POS,
integer AVE results and native lifecycle/precision/fault parity remain open.

Available in `26.1102.105414`: [sequencer references and AOIs](sequencer-references.md),
alias/indirect DINT tables, exact InOut/saved locals and disjoint instance outputs.
Caller alias suffixes now retain their program namespace. Native operand/fault
parity, broader AOI shapes and ST sequencer calls remain open.

Available in `26.1102.103932`: [one-way PID cascade](pid-cascade.md) and
[ladder AOI PID](aoi-pid.md), authored master/slave order, engineering SP scaling,
exact InOut/saved local records and independent instances with AOI PID lab.
Cascade feedback, native filtering and broader lifecycle/layout parity remain open.

Available in `26.1102.101552`: [PID manual PV tracking/inhold](pid-restart.md),
manual SP tracking, explicit readback initialization and automatic release.
Analog module handshakes/timing and exact native restart behavior remain open.

Available in `26.1102.095230`: [PID numeric operands/tieback](pid-operands.md),
SINT/INT/DINT/REAL PV/CV, explicit conversion/deadband behavior and MO hardware
manual. PID lab now has separate REAL/INT loops and Boolean mode aliases.

Available in `26.1102.093759`: [PID derivative/deadband](pid-dynamics.md),
unsmoothed PV/error rates, independent/dependent gains and output holds with or
without zero crossing. Native filtering, boundaries and lifecycle remain unqualified.

Available in `26.1102.092032`: [ladder PID P/PI](ladder-pid.md), explicit percent-error
regulation, independent/dependent gains, scaling, limits, software manual tracking
and alarms. Derivative/deadband/cascade and native solver/layout parity remain open.

Available in `26.1102.085455`: [AOI FAL/FSC](aoi-file-operations.md),
ALL/numeric/INC file transforms and searches, canonical progress, exact InOut
and represented local operands, with AOI File Lab. Native cursor/fault parity remains open.

Available in `26.1102.083150`: [ladder AOI queues and shifts](aoi-queues.md),
selected one-dimensional InOut/local arrays, scoped subscript resolution,
transactional binding rollback and AOI Queue Lab. Broader AOI/native parity remains open.

Available in `26.1102.081249`: [shift/FIFO/LIFO starting references](queue-references.md),
alias chains and bounded indirect starts with edge-sensitive index reads and
Queue Reference Lab. Separate file/sequencer and AOI starts remain unchanged.

Available in `26.1102.075653`: [ladder wide CPT/CMP/MEQ](ladder-wide-expressions.md),
homogeneous LINT/unsigned expressions, exact 64-bit comparisons and masks, with
Ladder Wide Expression Lab. Mixed conversions and native status/fault parity remain open.

Available in `26.1102.073226`: [ST/FBD BTDT/MVMT](target-bit-moves.md),
dynamic DINT bit fields and masks with explicit Target, shared records and Target
Bit Move Lab. Native flags/fault/source-excess/lifecycle/postscan parity unqualified.

Available in `26.1102.071333`: [FBD MOD/TRN/TOD/FRD](fbd-conversions.md),
finite REAL remainder, REAL-to-DINT truncation and shared DINT BCD conversion with
FBD Conversion Lab. Native saturation/minor-fault/overflow/flag parity unqualified.

Available in `26.1102.065922`: [FBD advanced math](fbd-advanced-math.md),
SQR/LN/LOG/XPY/DEG/RAD/SIN/COS/TAN/ASN/ACS/ATN over the existing REAL records, with
FBD Advanced Math Lab. Host functions/float32 boundaries; native precision/faults unqualified.

Available in `26.1031.094624`: [FBD bitwise/masked operations](fbd-bitwise.md),
AND/OR/XOR/NOT/MEQ/MVMT with signed DINT patterns, explicit-target merging and
FBD Bitwise Lab. Four logical records; native flags/lifecycle/layout unqualified.

Available in `26.1031.093331`: [FBD comparisons/limits](fbd-comparisons.md),
EQU/NEQ/GRT/GEQ/LES/LEQ/LIM with finite REAL inputs, BOOL results and FBD Comparison
Lab. Two logical records; native nonfinite/lifecycle/packed-layout parity unqualified.

Available in `26.1031.092055`: [FBD arithmetic](fbd-arithmetic.md), finite REAL
ADD/SUB/MUL/DIV/ABS/NEG, two logical math record models and FBD Arithmetic Lab.
Prescan retention; native flags/minor-fault/overflow handling remain unfinished.

Available in `26.1031.090828`: [FBD ESEL/DERV](fbd-process-signals.md), enhanced
healthy-input selection, Program/Operator requests and rate of change with FBD
Process Lab. Shared ST history and rollback; native transitions/parity unqualified.

Available in `26.1031.085701`: [FBD UPDN/INTG](fbd-accumulation.md), per-call
totals and timed integration with FBD Accumulation Lab. Shared ST history, enables,
holds, limits and diagnostic wires; native timing/lifecycle parity remains unqualified.

Available in `26.1031.084520`: [FBD RLIM/MAXC/MINC](fbd-rate-capture.md),
rate limiting and retained extrema with FBD Rate/Capture Lab. Shared ST algorithms,
enables/status wires and rollback; native timing/lifecycle parity remains unqualified.

Available in `26.1030.172212`: [Boolean FBD logic](fbd-boolean.md),
BAND/BOR/BNOT/BXOR plus DFF/JKFF/RESD/SETD, with FBD Boolean Lab. Logical records
and shared retained state; native layout/lifecycle parity remains unqualified.

Available in `26.1030.170127`: [stateful FBD blocks](fbd-stateful.md),
TONR/TOFR/RTOR, CTUD and OSRI/OSFI, with FBD Timer/Counter Lab. Shared clocks/edges,
connected enables and whole-advance rollback; native FBD timing remains unqualified.

Available in `26.1030.164452`: [FBD signal conditioning](function-blocks.md),
SCL/HLL/SNEG/SSUM, typed BOOL diagnostic wires and FBD Signal Lab. Existing ST
numerical models are shared; native FBD lifecycle/precision parity remains unqualified.

Available in `26.1030.162944`: [FBD selector graphs](function-blocks.md),
SEL/MUX logical records, typed acyclic wires and FBD Selector Lab. General FBD
execution and native ordering/lifecycle/status/fault parity remain unfinished.

Available in `26.1030.155819`: [numeric COP/CPS byte copies](numeric-copies.md),
mixed numeric images, clipped regions, partial elements and Byte Copy Lab. Native
aggregate layouts, cross-member copying and CPS synchronization remain unfinished.

Available in `26.1030.153352`: [ST PI software regulation](st-pi-regulation.md),
linear/shaped gains, holds, limits and Regulator Lab with a synthetic closed loop.
Native coefficients/thresholds/rounding/ordering remain unqualified.

Available in `26.1030.151533`: [ST curves and delay](st-curves-delay.md),
FGEN piecewise conversion and DEDT sampled delay with Curve and Delay Lab. Native
startup/precision/conditional diagnostics/resize/recovery remain unqualified.

Available in `26.1030.145913`: [ST process signals](st-process-signals.md),
ESEL selection/control requests and DERV rate of change with Process Lab. Native
startup/request/health/timing/rounding qualification remains unfinished.

Available in `26.1030.144653`: [ST accumulation](st-accumulation.md), UPDN and
INTG logical records, totals/integration/holds/diagnostics and Accumulator Lab.
Native startup, rounding and interacting-condition precedence remain unqualified.

Available in `26.1030.142312`: [ST Boolean memory](st-digital-memory.md),
DFF/JKFF/RESD/SETD logical records, edges/dominance/rollback and Digital Lab.

Available in `26.1030.140207`: [ST LPF software model](st-low-pass-filter.md),
bilinear orders 1/2/3, timed filtering/diagnostics and Filter Lab. Native discrete
recurrence and numerical parity remain open.

Available in `26.1030.134503`: [ST MAXC/MINC](st-capture.md), logical capture
records, retained extrema/reset baselines and Capture Lab.

Available in `26.1030.132924`: [ST MAVE/MSTD](st-moving-statistics.md), logical
moving-statistics records, REAL queues, sampling/resize/diagnostics and Moving Lab.

Available in `26.1030.105135`: [ladder FOR/BRK](ladder-loops.md), inclusive
indexed routine loops, nested early exits, Event isolation and Loop Lab.

Available in `26.1030.102258`: [ST RLIM](st-rate-limiter.md), logical RATE_LIMITER,
separate ramps, bypass, Periodic/elapsed and oversample timing, and Rate Lab.

Available in `26.1030.100100`: [ST HLL/SNEG/SSUM](st-signals.md), three logical
signal records, limits/diagnostics, selectable negation, weighted sums and Signal Lab.

Available in `26.1030.094109`: [ST SCL analog scaling](st-scaling.md), logical SCALE
records, finite REAL scaling, limiting/alarms/status recovery and Scale Lab.

Available in `26.1030.092825`: [ST OSRI/OSFI](st-oneshot.md), logical FBD_ONESHOT
records, rising/falling edge pulses, startup/skip/rollback behavior and Pulse Lab.

Available in `26.1030.090800`: [ST CTUD](st-counter.md), logical FBD_COUNTER
records, sampled-edge/reset/wrap behavior and Counter Lab.

Available in `26.1030.084708`: [ST TONR/TOFR/RTOR timers](st-timers.md), logical
FBD_TIMER records, elapsed-time/retention/reset/status behavior and Timer Lab.

Available in `26.1030.082637`: [FBC/DDT ladder bit diagnostics](file-bit-compare.md),
all/one-mismatch modes, result-list wrapping, reference learning and Bit Lab examples.

Available in `26.1030.081135`: [DINT ladder DTR](data-transition.md), including
prescan/false reference refresh, AOI bindings, MCR interaction and Bit Lab examples.

Available in `26.1030.074205`: [paired MCR zones](master-control.md), including
false scanning, local routine/AOI scope, validated jumps and Control Lab examples.

Available in `26.1030.070834`: [string and explicit UDT FIFO/LIFO](record-queues.md)
with whole-record copies, typed clearing, unknown-field preservation and Record Lab.

Available in `26.1030.001741`: [SSV runtime task inhibition](task-inhibition.md)
with live GSV feedback, release-boundary control, prescan correction and System Lab examples.

Available in `26.1030.000222`: [integer/REAL ST CASE](st-case-selection.md) with
finite float32 labels, lists/ranges, first-match execution and Text Lab examples.

## Current priority: emulation first

As of 2026-12-10, build the core execution model in all four PLC languages.
Prioritize missing language features and representative mixed-language scans.
Build the runtime toward complete, explicitly qualified Logix
emulation before expanding Studio 5000 connectivity. Keep accepted connection,
transfer and bounded edit profiles working. Do not use transfer acceptance as
a substitute for executable instruction or device behavior.

The [capability checklist](emulation-coverage.md) is the detailed remaining-work
inventory. The [instruction inventory](emulation-instructions.md) names current
RLL entries, expression-only forms and unimplemented instruction families.
All milestones below are planned capabilities, not current compatibility claims.

Track implementation in [full-emulation issue #1](https://github.com/votecoffee/Studio5000Emulator/issues/1).

## 1. Execution and data foundation

[Ladder AOI MSG calls](ladder-message.md#ladder-aois) use the configured
MESSAGE through InOut, including caller-local records. Authored prescan
requests commit with Run entry and are serviced on normal advances.

Prioritize basic, widely used features before specialized types or motion:
Continuous/Periodic execution, standard RLL/ST forms, bit/move/math operations,
timers/counters, strings, arrays, UDTs and ordinary AOIs. Next common gaps include
remaining shift/FIFO/LIFO/sequencer forms, string conversions, basic
math functions, practical fault/status behavior, then event tasks/MSG/virtual I/O.
LREAL/time expansion, advanced languages/process families, Safety and motion
follow these common execution paths.

Scope: E01–E08 and D01–D09 in the capability checklist. Use the
[222-entry predefined-type catalog](predefined-data-types.md) to track schemas,
behavior and version/controller qualification independently. Start with explicit
controller/firmware feature profiles and complete common execution semantics;
expand numeric forms and types without bypassing type checks.
Build deterministic multi-task/event scheduling and fault/status/lifecycle
semantics before relying on them in devices or motion. Expand common missing
data-manipulation, array/shift/sequencer, math and string instructions.

Available CONTROL increment: [BSL/BSR and numeric FIFO/LIFO](control-operations.md)
with logical CONTROL members, saved LEN/POS and reset.
[Matching string/UDT payloads](record-queues.md) extend the queue profile.
[DINT SQO/SQI/SQL](sequencer-operations.md) add cyclic output, comparison and
teaching. Sequencer aggregate transfers, mixed types, remaining file consumers and native
layout/status parity stay open.

Available string increment: [FIND/INSERT/DELETE in ladder and ST](string-operations.md)
with explicit user-string capacities, alias-safe source reads and rollback.
Remaining string edge cases, conversions and native status behavior stay open.

Available event increment: [instruction-only EVENT execution](event-tasks.md)
with immediate higher priorities, deferred lower/equal priorities, RLL/ST context,
separate active/pending diagnostics and rollback. Native time slicing and
pending-duplicate semantics, external triggers and CPU/status parity remain open.

Available system-value increment: [explicit Task/Controller GSV](gsv-configuration.md),
including microsecond rates/watchdogs, periodic priorities, flags, names and
controller settings. [InhibitTask](task-inhibition.md), [Periodic Rate](gsv-configuration.md#changing-a-periodic-task-rate) [Task Priority](gsv-configuration.md#changing-a-task-priority) and [Task Watchdog](gsv-configuration.md#changing-a-task-watchdog) provide bounded Standard task settings. Broader SSV and native status/fault/timing parity remain open.

Available conversion increment: [LOWER/UPPER and STOR/RTOS](string-conversions.md)
in ladder/ST with custom strings and AOI bindings. Native RTOS formatting, STOR
edge forms, wider types and math/status/fault behavior remain open.

Available arithmetic increment: [FAL ALL/numeric execution](file-arithmetic.md),
including indexed transforms, scalar accumulation and sequential writes.
[Idle-source INC](file-incremental.md) adds one iteration per enable edge.
Saved active INC, broader types/functions, AOIs and native cursor/status stay open.

Available search increment: [FSC ALL/numeric execution](file-search.md),
including match/inhibit/resume and numeric continuation on false rungs.
[Idle-source INC](file-incremental.md) adds one comparison per enable edge.
Saved active INC, broader expressions, AOIs and native cursor/status remain open.

Available sorting increment: [dimension-wise SRT in ladder/ST](array-sort.md),
including exact integer ordering and ST write effects. Native internal POS,
partial states/faults, remaining file consumers and broader references stay open.

Available statistics increment: [dimension-wise AVE/sample STD](array-statistics.md)
with logical CONTROL transitions. AVE accepts SINT, INT, DINT and REAL
destinations. STD uses REAL destinations. Partial resume, remaining file
consumers and native precision, fault and status behavior stay open.

Available common math increment: [finite REAL-result ladder math](math-operations.md),
including roots, power, logs, angle conversions and trigonometry. Integer
destinations, wide/unsigned/LREAL inputs, FBD and native math/status parity stay open.

Available conversion increment: [DINT FRD/TOD and INT/DINT SWPB](numeric-conversions.md),
including ST SWPB and byte-order/sign-extension examples. Other BCD types, mixed
conversions, expression/FBD variants and native overflow/status behavior remain open.

Available common move increment: [MVM/BTD ladder execution](bit-transfer.md)
for SINT/INT/DINT, with mixed widths, masks and bounded fields. Native status
parity and distinct language variants remain open.

Available scheduler increment: [mixed Continuous/Periodic execution](task-scheduling.md)
with deterministic serial releases, per-Program first scans and transactional
rollback. [Instruction-only EVENT tasks](event-tasks.md) add a separate bounded
profile. General CPU preemption, other event sources and watchdog enforcement remain open.

Available expression increment: [narrow ST/CPT/CMP division](integer-expressions.md)
with exact quotients/remainders, explicit REAL promotion and FAL/FSC integration.
The complete conversion matrix and native status/fault behavior remain open.

Available numeric increment: [homogeneous wide-integer RLL execution](integer-execution.md)
for v35 ControlLogix 5580, with exact division and explicit type/profile limits.
[Homogeneous wide ST](wide-st.md) adds exact arithmetic and comparisons in
assignments/conditions with matching AOI and routine bindings. Mixed types,
broader expressions/loop forms, native flags and other targets remain open.
[Decimal L/U/UL ST literals](st-integer-literals.md) now represent full-width
constants directly; other literal formats and conversions remain unfinished.

Acceptance: focused fixtures for every type/operation/scan-mode boundary;
mixed-task ordering and fault-handler tests; unchanged saved values and clear
unsupported-feature reports. Native comparisons are identified separately.

## 2. Languages and AOIs

Scope: L01–L05 and A01–A03. First complete ladder families, operand/type forms,
scan modes, faults/status and AOI parameters/lifecycle; then complete ST
expressions, constructs and calls on the same typed memory and clock. Each gate
requires a published form-by-form coverage matrix and positive, negative,
conditional-scan and fault checks. Keep native equivalence claims evidence-bound.
Develop FBD graph execution and SFC steps, transitions, actions and branches
alongside ladder and ST. Use the gates as completion criteria for each language.

Acceptance: mixed-language calls, nested instances, Prescan/EnableInFalse/
Postscan, feedback and parallel-chart behavior; deterministic traces and
explicit fault cases. A parser-only implementation does not complete a language.

## 3. Device, I/O and communications simulation

Scope: I01–I10. Define a stable device model and simulation-step contract;
implement generic digital/analog I/O, produced/consumed tags, executable MSG
and cyclic EtherNet/IP. Add EDS-derived mappings with separately authored
behavior, POINT I/O models and FANUC assembly/handshake profiles. Extend the
existing HTTP/MQTT interface without putting external work in the scan path.

Acceptance: I/O data ownership, RPI/timeouts, Run/Program/fault modes, reconnects,
channel diagnostics and simulated device round trips. EDS parsing alone does
not complete device simulation; a FANUC I/O model does not execute robot programs.

## 4. Virtual motion and specialized execution

Scope: M01–M07, L05 and C04. Begin with virtual axes and deterministic trajectory
state, then single-axis moves, gearing/cams/events and coordinated motion.
Add drive/process/phase/sequence and specialty families through explicit target
profiles. Safety logic/network simulation needs a separate boundary and cannot
be presented as a certified safety controller.

Acceptance: positions/velocities/status/errors over time, interrupted and
overlapping commands, limits/homing/fault recovery, device coupling and trusted
reference comparisons where available. No physical-drive equivalence is implied.

## 5. Mixed-project qualification and usability

Scope: C01–C05 and V01–V03. Exercise realistic sanitized projects combining
tasks, languages, AOIs, UDTs/strings, messages, devices and motion. Add repeatable
snapshot/restart/replay, resource limits and useful module/axis/chart monitors.

The [offline ladder editor](logic-viewer.md#offline-ladder-drafts) supports
instruction and branch editing, rung insertion, duplication, reordering and
deletion, copying across routines, rung comments,
undo/redo, draft files, change review, execution preflight and L5X working copies. Durable
project-wide identities and broader topology and operand validation remain
planned. Native transfers and online authoring require their own qualification.

Acceptance: a versioned controller/firmware capability matrix with traceable
passing/failing cases, repeatable long runs and preserved source/current values.
An overall percentage from mnemonic counts is not an acceptance criterion.

## 6. Return to Studio 5000 compatibility

After the runtime milestones, resume general uploads/downloads, direct uploaded
ACD saving, edited-project history, other-project replacement, broad GUI
monitoring and the complete pending/accept/test/untest/assemble/cancel lifecycle.
Existing bounded profiles and their known failures/unknowns stay preserved.

### Native Linx and Studio connection

The previous chronological roadmap is retained in
[native connectivity milestones](native-connectivity-milestones.md), with
[README checkpoints](native-compatibility-checkpoints.md) and
[connectivity history](connectivity-history.md). Those historical priority
statements do not override this emulation-first plan.

## VMware-independent host-only networking

Status: planned. Provide a managed private network and isolated execution backend
without requiring VMware Workstation. Prefer existing free, maintained components
before developing a network driver or TCP/IP stack.

Acceptance criteria:

- Each emulated PLC gets an independent IP and TCP/UDP port 44818 while host Linx
  continues running.
- Windows Studio/Linx can reach the PLC by IP; verify unicast discovery, then
  supported range/broadcast browsing and device location separately.
- Preserve the existing model, browser UI, Windows ACD conversion and tray
  lifecycle across networking backends.
- Support repeatable start, shutdown and cleanup without changing physical
  interface configuration or interrupting existing automation communications.
- Define and review any required administrator setup, routing or adapter changes.
- Record exact component versions, licenses and local configuration receipts;
  keep machine-specific addresses, keys and captures out of the public tree.

Candidate architectures include a Linux container backend under WSL2, a portable
QEMU appliance with a private virtual adapter, and Windows network-compartment
integration. A new adapter or VLAN alone does not supply an independent network
stack. Avoid recreating a general network-lab platform inside the emulator.

### Existing tools

Assessment date: 2026-10-17. Suitability judgments below are project design
assessments; no integration with these products has been implemented or tested.

| Tool | Cost/licensing evidence | Fit for this project |
| --- | --- | --- |
| GNS3 | Free download; open-source components use GPLv3 | Useful optional lab integration for multiple PLCs, clients and routed networks. More orchestration than a single PLC endpoint needs. |
| EVE-NG | Legacy Community Edition is free but listed as end-of-life; the current release is freemium for limited personal/non-commercial use, with paid full features | A possible external lab environment, but not the preferred dependency for a maintained, freely usable backend. |
| Containerlab | Free, open source under BSD-3-Clause | Preferred evaluation candidate among these three for repeatable container topologies and independent PLC instances. Windows uses a Linux backend, normally WSL2. |

Primary sources:

- [GNS3 downloads](https://gns3.com/) and [GNS3 GUI source/license](https://github.com/GNS3/gns3-gui).
- [GNS3 Windows/local-server guidance](https://docs.gns3.com/docs/getting-started/setup-wizard-local-server).
- [EVE-NG downloads and edition lifecycle](https://www.eve-ng.net/index.php/download/) and [published edition terms](https://www.eve-ng.net/index.php/documentation/eula/).
- [Containerlab source and BSD license](https://github.com/srl-labs/containerlab) and [Windows/WSL setup](https://containerlab.dev/windows/).

Start by evaluating a plain Linux container endpoint and host reachability.
Containerlab can add topology management when it provides useful capabilities;
it is not itself a Windows virtual-network driver. EVE-NG and GNS3 similarly do
not remove the need for an execution backend with its own network stack.

## External device simulation

Current committed snapshots and bounded queued writes provide HTTP and optional
separate-process MQTT integration. They are a foundation for device simulators,
not implemented POINT I/O, FANUC, servo or EDS behavior. See [Device I/O](device-io.md).
Device ownership, simulation-clock synchronization and optional OPC UA/DDS/
historian adapters belong to milestone 3.

## Execution coverage

Use the [complete remaining-work checklist](emulation-coverage.md) and
[instruction inventory](emulation-instructions.md) as the maintained baseline.
Add supported forms with focused tests, keep unknown/unsupported data explicit
and run broader integration checks at milestone gates.

The app `26.1204.125421` regression checkpoint covered 7,520 Python cases through
full discovery and a rerun of the corrected floating-point LIM test module.
7,518 passed on Windows, and two Linux-only listener cases were skipped.
All 109 web tests passed. The Windows executable matched source behavior
for DTR reference updates, pulses and rollback.

The app `26.1203.154228` regression checkpoint covered 7,455 Python cases on
Windows. 7,453 passed and two Linux-only listener cases were skipped. All
109 web tests passed. An independent CASE check evaluated 1,200 branch
layouts against all 256 SINT values.
An earlier 80-case SQL check covered member and standalone tables,
initial and held enables, and table-start, row and source faults.
The [ladder and Structured Text qualification gates](#2-languages-and-aois)
remain open.

[Ladder FLL](clipped-fills.md#aligned-numeric-udt-base-tags) accepts SINT,
INT, DINT and REAL member starts in aligned numeric records. It repeats the
converted byte pattern across padding and mixed-width fields and preserves unwritten bytes
when the fill ends inside a field.
[Whole-record ladder FLL](aggregate-fill.md#aligned-numeric-record-patterns)
repeats an unconverted SINT, INT, DINT or REAL pattern over selected aligned
numeric UDT records and clips to the selected record array or member boundary.
[Ladder COP/CPS](numeric-copies.md#ladder-32-bit-udt-members) can span explicit
DINT, UDINT and REAL fields in either operand. Mixed-type transfers read the
source bytes before writing and clip to the shorter remaining base-tag span.
[A separate 64-bit layout](numeric-copies.md#ladder-64-bit-udt-members) covers
LINT, ULINT and LREAL members. [Mixed-width records](numeric-copies.md#ladder-mixed-width-udt-members)
also qualify across alignment padding between 8-, 16-, 32- and 64-bit fields
and at member array boundaries. Transfers preserve partial destination bytes
and treat source padding as unknown.
[Whole numeric UDT operands in ladder](numeric-copies.md#whole-numeric-udt-operands-in-ladder)
support decoding raw buffers and reinterpreting different numeric UDT types
with a destination-record element count.
[Whole string operands](numeric-copies.md#whole-string-operands-in-ladder)
support raw-buffer transfers with built-in and custom string records,
including DATA backing bytes and aligned array strides. Whole-record copies
include both string layouts in nested UDTs and member arrays.
LEN, DATA and numeric members in those layouts also support ladder
base-tag byte spans.
[Packed scalar BOOL fields](numeric-copies.md#packed-scalar-bool-fields-in-ladder)
use declared bit order and preserve omitted flags in ladder COP/CPS.
[BOOL member arrays](numeric-copies.md#packed-bool-member-arrays-in-ladder)
use aligned 32-bit words, with partial-window writes and per-flag omissions.
Unused positions in the final allocated word read as zero.
[Explicit BIT hosts](numeric-copies.md#explicit-bit-hosts-in-ladder) map
visible flags to declared bit positions in preceding hidden signed and unsigned
integer members up to 64 bits. Ladder COP, CPS, and FLL use the host's aligned
storage width, and AOI BOOL aliases share the corresponding named flag.

[Ladder FIND](string-operations.md#find-search-suffixes) can resolve a
no-match result with partially exported search data when lengths or known
bytes rule out all candidates. Ambiguous searches still fault transactionally.
[Ladder DELETE](string-operations.md#ladder-capacity-diagnostics) reports
Type 4 Code 56 for a reached zero quantity.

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

The observed appliance guest-address query timeout now falls through existing
MAC-matched DHCP and pinned SSH discovery. The bounded wait, endpoint/version
checks and separate shutdown-intent rules are retained. See
[appliance startup](vmware-appliance.md). This maintenance change does not expand
PLC instruction or native Studio/controller qualification.
