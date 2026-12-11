"""Discrete device commands, feedback diagnostics and transaction behavior."""
import copy
from pathlib import Path
import unittest

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'DiscreteDeviceLab.L5X'


class DiscreteDeviceTests(unittest.TestCase):
    def lab(self):
        engine = Engine(Project(SAMPLE))
        self.assertEqual(engine.blockers, [])
        return engine

    def test_permissive_transition_and_feedback_timeout_match_both_languages(self):
        e = self.lab()
        e.step(125)
        e.memory.write('RequestOn', True)
        e.memory.write('PermitOn', False)
        e.step(125)
        self.assertIs(e.memory.read('GraphOutput'), False)
        e.memory.write('PermitOn', True)
        for expected_alarm in (False, False, True):
            e.step(125)
            self.assertIs(e.memory.read('STOutput'), True)
            self.assertIs(e.memory.read('GraphOutput'), True)
            self.assertIs(e.memory.read('STAlarm'), expected_alarm)
            self.assertIs(e.memory.read('GraphAlarm'), expected_alarm)
        e.memory.write('OffFeedback', False)
        e.memory.write('OnFeedback', True)
        e.memory.write('PermitOn', False)
        e.step(125)
        self.assertIs(e.memory.read('GraphConfirmed'), True)
        self.assertIs(e.memory.read('GraphOutput'), True)
        self.assertIs(e.memory.read('GraphAlarm'), False)
        e.memory.write('OnFeedback', False)
        e.step(125)
        self.assertIs(e.memory.read('GraphAlarm'), True)

    def test_hand_priority_operator_conflict_and_fault_time_diagnostics(self):
        e = self.lab()
        e.step(125)
        e.memory.write('UseProgramControl', False)
        for name in ('DeviceState', 'GraphState'):
            e.memory.write(name+'.ProgOperReq', True)
            e.memory.write(name+'.Oper0Req', True)
            e.memory.write(name+'.Oper1Req', True)
            e.memory.write(name+'.FaultTime', -1)
        e.step(125)
        self.assertEqual(e.memory.read('GraphState.Status'), 7)
        self.assertEqual(e.memory.read('GraphState.FaultTime'), 0)
        self.assertIs(e.memory.read('GraphState.Oper1Req'), False)
        self.assertIs(e.memory.read('GraphState.OperReqInv'), True)
        self.assertEqual(e.memory.resolve('GraphState.FaultTimeInv')[2], 'BOOL')
        for name in ('DeviceState', 'GraphState'):
            e.memory.write(name+'.ProgHandReq', True)
            e.memory.write(name+'.ProgOverrideReq', True)
            e.memory.write(name+'.HandFB', True)
            e.memory.write(name+'.OutReverse', True)
        e.memory.write('PermitOn', False)
        e.step(125)
        self.assertIs(e.memory.read('GraphState.Hand'), True)
        self.assertIs(e.memory.read('GraphState.Override'), False)
        self.assertIs(e.memory.read('GraphState.CommandStatus'), True)
        self.assertIs(e.memory.read('GraphOutput'), False)

    def test_latch_and_unlatch_require_matching_feedback(self):
        e = self.lab()
        e.step(125)
        e.memory.write('RequestOn', True)
        e.memory.write('GraphState.FaultAlarmLatch', True)
        for _ in range(3):
            e.step(125)
        e.memory.write('GraphState.FaultAlmUnLatch', True)
        e.step(125)
        self.assertIs(e.memory.read('GraphAlarm'), True)
        self.assertIs(e.memory.read('GraphState.FaultAlmUnLatch'), False)
        e.memory.write('OffFeedback', False)
        e.memory.write('OnFeedback', True)
        e.step(125)
        self.assertIs(e.memory.read('GraphAlarm'), True)
        e.memory.write('GraphState.FaultAlmUnLatch', True)
        e.step(125)
        self.assertIs(e.memory.read('GraphAlarm'), False)

    def test_disable_and_later_fault_restore_device_history(self):
        e = self.lab()
        e.step(125)
        e.memory.write('RequestOn', True)
        e.memory.write('GraphEnable', False)
        e.step(125)
        self.assertIs(e.memory.read('STOutput'), True)
        self.assertIs(e.memory.read('GraphOutput'), False)
        self.assertIs(e.memory.read('GraphEnabled'), False)
        e.memory.write('GraphEnable', True)
        e.memory.write('FaultDivisor', 0)
        before = copy.deepcopy((e.memory.values, e.last_timer, e.time_ms))
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step(125)
        self.assertEqual((e.memory.values, e.last_timer, e.time_ms), before)
        e.memory.write('FaultDivisor', 1)
        e.step(125)
        self.assertIs(e.memory.read('GraphOutput'), True)
        self.assertIs(e.memory.read('GraphAlarm'), False)


class ThreeStateDeviceTests(unittest.TestCase):
    def lab(self):
        engine = Engine(Project(SAMPLE.with_name('ThreeStateDeviceLab.L5X')))
        self.assertEqual(engine.blockers, [])
        return engine

    def outputs(self, engine, expected):
        for prefix in ('STOutput', 'GraphOutput'):
            self.assertEqual(tuple(engine.memory.read(f'{prefix}{i}') for i in range(3)), expected)

    def test_program_commands_permissive_and_output_matrix_match_st_and_fbd(self):
        e = self.lab()
        e.step(125)
        self.outputs(e, (True, False, False))
        e.memory.write('Request1', True)
        e.step(125)
        self.outputs(e, (False, True, False))
        e.memory.write('Request1', False)
        e.memory.write('Request2', True)
        e.memory.write('Permit2', False)
        e.step(125)
        self.outputs(e, (False, True, False))
        e.memory.write('Permit2', True)
        e.step(125)
        self.outputs(e, (True, False, True))
        self.assertEqual(tuple(e.memory.read(f'GraphState.Command{i}Status') for i in range(3)),
                         (False, False, True))
        e.memory.write('Request2', False)
        e.step(125)
        self.outputs(e, (True, False, True))

    def test_feedback_uses_four_inputs_and_feedback_loss_alarms(self):
        e = self.lab()
        e.step(125)
        e.memory.write('Request2', True)
        e.memory.write('Feedback0', False)
        e.memory.write('Feedback2', True)
        for alarm in (False, False, True):
            e.step(125)
            self.assertIs(e.memory.read('GraphConfirmed2'), False)
            self.assertIs(e.memory.read('GraphAlarm'), alarm)
        e.memory.write('Feedback3', True)
        e.step(125)
        self.assertIs(e.memory.read('GraphConfirmed2'), True)
        self.assertIs(e.memory.read('STConfirmed2'), True)
        self.assertIs(e.memory.read('GraphAlarm'), False)
        e.memory.write('Feedback3', False)
        e.step(125)
        self.assertIs(e.memory.read('GraphAlarm'), True)

    def test_conflicting_requests_and_invalid_override_hold_state(self):
        e = self.lab()
        e.step(125)
        e.memory.write('Request1', True)
        e.memory.write('Request2', True)
        e.step(125)
        self.outputs(e, (True, False, False))
        self.assertEqual(e.memory.read('GraphState.Status'), 9)
        e.memory.write('Request1', False)
        e.memory.write('Request2', False)
        e.memory.write('UseProgramControl', False)
        for name in ('DeviceState', 'GraphState'):
            e.memory.write(name+'.ProgOperReq', True)
            e.memory.write(name+'.Oper1Req', True)
            e.memory.write(name+'.Oper2Req', True)
            e.memory.write(name+'.OverrideState', 3)
        e.step(125)
        self.assertIs(e.memory.read('GraphState.OperReqInv'), True)
        self.assertIs(e.memory.read('GraphState.OverrideStateInv'), True)
        self.assertIs(e.memory.read('GraphState.Oper2Req'), False)
        self.assertEqual(e.memory.resolve('GraphState.OverrideState')[2], 'DINT')
        for name in ('DeviceState', 'GraphState'):
            e.memory.write(name+'.ProgOverrideReq', True)
            e.memory.write(name+'.ProgHandReq', True)
            e.memory.write(name+'.HandFB1', True)
            e.memory.write(name+'.HandFB2', True)
        e.step(125)
        self.outputs(e, (True, False, False))
        self.assertIs(e.memory.read('GraphState.HandCommandInv'), True)
        self.assertIs(e.memory.read('GraphState.Override'), False)
        for name in ('DeviceState', 'GraphState'):
            e.memory.write(name+'.HandFB1', False)
        e.memory.write('Permit2', False)
        e.step(125)
        self.outputs(e, (True, False, True))
        for name in ('DeviceState', 'GraphState'):
            e.memory.write(name+'.ProgHandReq', False)
            e.memory.write(name+'.OverrideState', 3)
        e.step(125)
        self.outputs(e, (True, False, True))
        self.assertIs(e.memory.read('GraphState.Override'), False)

    def test_late_fault_and_graph_disable_preserve_command_and_timer(self):
        e = self.lab()
        e.step(125)
        e.memory.write('Request2', True)
        e.memory.write('GraphEnable', False)
        e.step(125)
        self.assertIs(e.memory.read('STOutput2'), True)
        self.assertIs(e.memory.read('GraphOutput2'), False)
        e.memory.write('GraphEnable', True)
        e.memory.write('FaultDivisor', 0)
        before = copy.deepcopy((e.memory.values, e.last_timer, e.time_ms))
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step(125)
        self.assertEqual((e.memory.values, e.last_timer, e.time_ms), before)
        e.memory.write('FaultDivisor', 1)
        e.step(125)
        self.outputs(e, (True, False, True))
        self.assertIs(e.memory.read('GraphAlarm'), False)


if __name__ == '__main__':
    unittest.main()
