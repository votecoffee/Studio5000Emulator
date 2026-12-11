# Discrete device

D2SD executes in Structured Text and Function Block Diagram using a logical
DISCRETE_2STATE record. Both languages share the same command selection,
feedback timing and diagnostic outputs. This is a v35 ControlLogix 5580
software model. [Rockwell D2SD reference](https://www.rockwellautomation.com/en-us/docs/studio-5000-logix-designer/39-00/contents-ditamap/instruction-set/process-control-instructions/d2sd.html)

Program control follows ProgCommand. Operator control consumes the two
state requests. State0Perm and State1Perm gate entry into the respective
state. Hand takes precedence over Override, and both bypass the entry
permissives. OutReverse inverts Out while leaving CommandStatus as the
requested state. Program mode requests can auto-clear through ProgValueReset.

Device0State or Device1State confirms the commanded state when both feedback
bits match its configured pattern. When the command changes, FaultTime
gives the feedback time to arrive. Loss of an already confirmed state can
set FaultAlarm immediately. FaultAlarmLatch and FaultAlmUnLatch control
retention and acknowledgment. FaultTime zero suppresses new feedback alarms.
FaultTimeInv and OperReqInv are BOOL status aliases for a negative timeout
and conflicting Operator state requests.

Open **Discrete device lab** in Examples. Step once to confirm the off
state. Set RequestOn true with PermitOn true and step again. STOutput and
GraphOutput turn on. Use 125 ms steps. With unchanged feedback the alarm
appears on the second following step. Set OffFeedback false and OnFeedback
true to confirm the new state and clear the unlatched alarm. GraphEnable
gates the FBD instance independently of the ST call.

The model uses whole simulated milliseconds for timing. Disabled FBD calls
hold state and outputs, and scan rollback restores device history. Native
startup and mode-transition precedence, timing precision, nonfinite behavior,
packed layout and D3SD remain open.
