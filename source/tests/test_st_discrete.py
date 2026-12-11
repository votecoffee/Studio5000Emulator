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


if __name__ == '__main__':
    unittest.main()
