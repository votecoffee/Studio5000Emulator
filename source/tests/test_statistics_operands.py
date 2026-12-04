"""AVE/STD indirect result selection, unknown full writes and rollback."""
import copy
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as E

import test_array_statistics as fixtures
import test_aoi_statistics as aoi
from test_control_operations import control_data
from logixlab.model import ModelError


class StatisticsOperandTests(unittest.TestCase):
    setUp = fixtures.ArrayStatisticsTests.setUp

    def engine(self, rungs, *, mutate=None, **kwargs):
        def fields(root):
            tags = root.find('./Controller/Tags')
            for name in ('SourceIndex', 'ResultIndex', 'ControlIndex'):
                tag = E.SubElement(tags, 'Tag', Name=name, DataType='DINT', TagType='Base')
                E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'DataValue', DataType='DINT', Value='99')
            for name, kind in [('Results', 'REAL'), ('IntegerResults', 'DINT'), ('Controls', 'CONTROL')]:
                tag = E.SubElement(tags, 'Tag', Name=name, DataType=kind, TagType='Base', Dimensions='3')
                E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Array', DataType=kind, Dimensions='3')
            if mutate:mutate(root)
        return fixtures.ArrayStatisticsTests.engine(self, rungs, mutate=fields, **kwargs)

    def checked(self, *args, **kwargs):
        e = self.engine(*args, **kwargs); self.assertEqual(e.blockers, []); self.assertFalse(e.memory.structural); return e

    @staticmethod
    def snapshot(e):
        return copy.deepcopy((e.memory.values, e.memory.frames, e.memory._resolved if e.project.aois else None,
                              e.addons.instances, e.scan_count, e.time_ms, e.scheduler_description(), e.trace, e.last_timer))

    def test_false_and_prescan_skip_unknown_or_invalid_result_indices(self):
        for op in ('AVE', 'STD'):
            e = self.checked([f'XIC(StartPB){op}(Queue[SourceIndex],0,Results[ResultIndex],Ctl,?,?);'])
            e.step(); self.assertEqual(e.memory.read('ResultIndex'), 99); self.assertIsNone(e.memory.read('Results')[0])
            e.memory.values['sourceindex'] = None; e.memory.values['resultindex'] = None; e.step()
            self.assertIsNone(e.memory.values['resultindex']); self.assertIsNone(e.memory.read('Results')[1])

    def test_statistics_and_sort_journal_selected_control_through_rollback_and_retry(self):
        def saved_control(root):
            tags = root.find('./Controller/Tags')
            tags.find('Tag[@Name="ControlIndex"]/Data/DataValue').set('Value', '1')
            array = tags.find('Tag[@Name="Controls"]/Data/Array')
            control_data(E.SubElement(array, 'Element', Index='[1]'), 3, EN=True, DN=True)

        for instruction, result, position in (
            ('AVE(Queue[SourceIndex],0,Results[ResultIndex],Controls[ControlIndex],?,?)', 4.0, 3),
            ('STD(Queue[SourceIndex],0,Results[ResultIndex],Controls[ControlIndex],?,?)', 2.0, 3),
            ('SRT(Queue[SourceIndex],0,Controls[ControlIndex],?,?)', None, 0),
        ):
            with self.subTest(instruction=instruction):
                e = self.checked([
                    f'XIC(StartPB){instruction};',
                    'CPT(SpeedCommand,11/SpeedSetpoint);',
                ], queue=(6, 2, 4, 8, 999), mutate=saved_control)
                e.memory.write('Controls[2].POS', 47)
                e.memory.write('SpeedSetpoint', 1)
                with patch.object(e.memory, '_remember', wraps=e.memory._remember) as snapshot_tag:
                    e.step()
                    self.assertFalse(e.memory.read('Controls[1].DN'))
                    for ref, value in (
                        ('StartPB', True), ('SourceIndex', 0), ('ResultIndex', 1), ('SpeedSetpoint', 0),
                    ):
                        e.memory.write(ref, value)
                    before = self.snapshot(e)
                    with self.assertRaisesRegex(ModelError, 'zero'):
                        e.step()
                    self.assertEqual(self.snapshot(e), before)
                    e.memory.write('SpeedSetpoint', 1)
                    e.step()
                    e.memory.write('SourceIndex', 99)
                    e.memory.write('ResultIndex', 99)
                    e.step()
                self.assertNotIn('controls', [call.args[0] for call in snapshot_tag.call_args_list])
                self.assertEqual(e.memory.read('Controls[1].POS'), position)
                self.assertTrue(e.memory.read('Controls[1].DN'))
                self.assertEqual(e.memory.read('Controls[2].POS'), 47)
                self.assertEqual(e.memory.read('Results', mutable=False), [None, result, None])
                expected_queue = [2, 4, 6, 8, 999] if result is None else [6, 2, 4, 8, 999]
                self.assertEqual(e.memory.read('Queue', mutable=False), expected_queue)

    def test_fresh_calculation_requires_source_then_result_addresses_and_recovers(self):
        for op, expected in [('AVE', 4), ('STD', 2)]:
            e = self.checked([f'XIC(StartPB){op}(Queue[SourceIndex],0,Results[ResultIndex],Ctl,?,?);'], length=3)
            e.step(); e.memory.write('StartPB', True)
            for writes in ([], [('SourceIndex', 0)]):
                for ref, value in writes:e.memory.write(ref, value)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
                self.assertEqual(self.snapshot(e), before)
            e.memory.write('ResultIndex', 1); e.step(); self.assertEqual(e.memory.read('Results')[1], expected)
            self.assertIs(type(e.memory.read('Results')[1]), float); self.assertIsNone(e.memory.read('Results')[0])

    def test_enable_done_and_error_inhibit_without_consuming_result_indices(self):
        for op in ('AVE', 'STD'):
            for flag in ('EN', 'DN', 'ER'):
                e = self.checked([f'{op}(Queue[SourceIndex],0,Results[ResultIndex],Ctl,?,?);'])
                e.memory.write('Ctl.' + flag, True); e.memory.values['sourceindex'] = None; e.memory.values['resultindex'] = None
                e.step(); self.assertIsNone(e.memory.read('Results')[0]); self.assertTrue(e.memory.read('Ctl.' + flag))

    def test_held_results_skip_changed_indices_and_false_rearms_for_next_window(self):
        for op, first, second in [('AVE', 4, 6), ('STD', 2, 2)]:
            e = self.checked([f'XIC(StartPB){op}(Queue[SourceIndex],0,Results[ResultIndex],Ctl,?,?);'], length=3)
            for ref, value in [('SourceIndex', 0), ('ResultIndex', 1), ('StartPB', True)]:e.memory.write(ref, value)
            e.step(); e.memory.write('SourceIndex', 99); e.memory.write('ResultIndex', 99); e.step()
            self.assertEqual(e.memory.read('Results')[1], first); e.memory.write('StartPB', False); e.step()
            e.memory.write('StartPB', True); before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
            self.assertEqual(self.snapshot(e), before); e.memory.write('SourceIndex', 1); e.memory.write('ResultIndex', 2); e.step()
            self.assertEqual(e.memory.read('Results')[1:], [first, second])

    def test_required_unknown_samples_still_fault_and_full_writes_establish_unknown_results(self):
        for op, expected in [('AVE', 4), ('STD', 2)]:
            e = self.checked([f'{op}(Queue[0],0,Results[ResultIndex],Ctl,?,?);'], length=3)
            e.memory.write('ResultIndex', 1); e.memory.values['queue'][0] = None; before = self.snapshot(e)
            with self.assertRaisesRegex(ModelError, 'Unknown'):e.step()
            self.assertEqual(self.snapshot(e), before); e.memory.write('Queue[0]', 2); e.step()
            self.assertEqual(e.memory.read('Results')[1], expected); self.assertIsNone(e.memory.read('Results')[2])

    def test_indexed_integer_averages_keep_rounding_and_narrowing(self):
        for kind in ('SINT', 'INT', 'DINT'):
            def typed(root):
                tag = root.find('./Controller/Tags/Tag[@Name="IntegerResults"]'); tag.set('DataType', kind); tag.find('./Data/Array').set('DataType', kind)
            e = self.checked(['AVE(Queue[0],0,IntegerResults[ResultIndex],Ctl,?,?);'], queue=(1, 2, 3, 4, 999), mutate=typed)
            e.memory.write('ResultIndex', 1); e.step(); self.assertEqual(e.memory.read('IntegerResults')[1], 2)
            self.assertIs(type(e.memory.read('IntegerResults')[1]), int); self.assertIsNone(e.memory.read('IntegerResults')[0])
        def byte(root):
            tag = root.find('./Controller/Tags/Tag[@Name="IntegerResults"]'); tag.set('DataType', 'SINT'); tag.find('./Data/Array').set('DataType', 'SINT')
        e = self.checked(['AVE(Queue[0],0,IntegerResults[ResultIndex],Ctl,?,?)XIC(S:V)OTE(RunLatch);'],
                         length=2, queue=(127, 128, 999), mutate=byte)
        e.memory.write('ResultIndex', 1)
        e.step()
        self.assertEqual(e.memory.read('IntegerResults'), [None, -128, None])
        self.assertTrue(e.memory.read('RunLatch'))

    def test_integer_average_resolves_an_omitted_sample_at_the_rounding_boundary(self):
        def omit_sample(root):
            array = root.find("./Controller/Tags/Tag[@Name='Queue']/Data/Array")
            array.remove(array.find("Element[@Index='[137]']"))

        e = self.checked([
            'XIC(StartPB)AVE(Queue[1],0,IntegerResults[ResultIndex],Ctl,?,?);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], dtype='SINT', length=255, queue=(31,) + (0,) * 256 + (99,), mutate=omit_sample)
        m = e.memory
        m.write('SpeedSetpoint', 4)
        e.step()
        self.assertEqual(m.read('IntegerResults'), [None] * 3)
        m.write('StartPB', True)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        m.write('ResultIndex', 1)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, r'Unknown.*Queue\[137\]'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        m.write('Ctl.LEN', 256)
        m.write('SpeedSetpoint', 0)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'zero'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        m.write('SpeedSetpoint', 4)
        e.step()
        self.assertEqual(m.read('IntegerResults'), [None, 0, None])
        self.assertEqual([m.read('Ctl.' + field) for field in ('EN', 'DN', 'ER', 'POS')],
                         [True, True, False, 256])
        self.assertEqual(m.read('Queue'), [31] + [0] * 136 + [None] + [0] * 119 + [99])

    def test_integer_average_checks_independent_omissions_and_requires_integer_source(self):
        def omit_samples(root):
            array = root.find("./Controller/Tags/Tag[@Name='Queue']/Data/Array")
            for index in (17, 301):
                array.remove(array.find(f"Element[@Index='[{index}]']"))

        call = 'AVE(Queue[0],0,IntegerResults[1],Ctl,?,?);'
        for dtype in ('SINT', 'REAL'):
            with self.subTest(dtype=dtype):
                e = self.checked([call], dtype=dtype, length=1024, queue=(1,) * 1024, mutate=omit_samples)
                if dtype == 'REAL':
                    before = self.snapshot(e)
                    with self.assertRaisesRegex(ModelError, r'Unknown.*Queue\[17\]'):
                        e.step()
                    self.assertEqual(self.snapshot(e), before)
                else:
                    e.step()
                    self.assertEqual(e.memory.read('IntegerResults'), [None, 1, None])
                    self.assertIsNone(e.memory.read('Queue')[17])
                    self.assertIsNone(e.memory.read('Queue')[301])

    def test_alias_results_and_constant_sources_keep_canonical_storage(self):
        def aliases(root):
            tags = root.find('./Controller/Tags'); tags.find('Tag[@Name="Queue"]').set('Constant', 'true')
            E.SubElement(tags, 'Tag', Name='InputView', TagType='Alias', AliasFor='Queue[SourceIndex]')
            E.SubElement(root.find('./Controller/Programs/Program/Tags'), 'Tag', Name='ResultView', TagType='Alias', AliasFor='Results[ResultIndex]')
        e = self.checked(['XIC(StartPB)AVE(InputView,0,ResultView,Ctl,?,?);'], length=3, mutate=aliases)
        e.step(); e.memory.write('SourceIndex', 0); e.memory.write('ResultIndex', 1); e.memory.write('StartPB', True); e.step()
        self.assertEqual(e.memory.read('Results')[1], 4); self.assertEqual(e.memory.read('Queue'), [2, 4, 6, 8, 999])

    def test_late_fault_restores_results_control_flags_time_and_scheduler(self):
        e = self.checked(['XIC(StartPB)AVE(Queue[0],0,Results[ResultIndex],Ctl,?,?);', 'XIC(StartPB)CPT(SpeedCommand,1/SpeedSetpoint);'], length=3)
        e.step(); e.memory.write('ResultIndex', 1); e.memory.write('StartPB', True); e.memory.write('SpeedSetpoint', 0); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'zero'):e.step()
        self.assertEqual(self.snapshot(e), before); e.memory.write('SpeedSetpoint', 1); e.step()
        self.assertEqual(e.memory.read('Results')[1], 4); self.assertTrue(e.memory.read('Ctl.DN'))

    def test_prescan_skips_out_of_bounds_controls_but_requires_ave_error_history(self):
        for op in ('AVE', 'STD'):
            engine = self.checked([f'AFI(){op}(Queue[0],0,Results[ResultIndex],Controls[ControlIndex],?,?);'])
            before = self.snapshot(engine)
            with self.assertRaisesRegex(ModelError, 'outside bounds'):
                engine.step()
            self.assertEqual(self.snapshot(engine), before)
        self.assertTrue(any('CONTROL.ER' in b for b in self.engine(['AFI()AVE(Queue[0],0,Results[ResultIndex],Controls[0],?,?);']).blockers))

    def test_indirect_control_and_result_require_distinct_records(self):
        def saved_controls(root):
            tags = root.find('./Controller/Tags')
            tags.find('Tag[@Name="ControlIndex"]/Data/DataValue').set('Value', '0')
            array = tags.find('Tag[@Name="Controls"]/Data/Array')
            for index in range(2):
                control_data(E.SubElement(array, 'Element', Index=f'[{index}]'), 3)

        rungs = ['XIC(StartPB)AVE(Queue[0],0,Controls[ResultIndex].LEN,Controls[ControlIndex],?,?);']
        e = self.checked(rungs, mutate=saved_controls)
        e.step()
        e.memory.write('ResultIndex', 0)
        e.memory.write('StartPB', True)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'overlap its CONTROL record'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

        e.memory.write('ResultIndex', 1)
        e.step()
        self.assertTrue(e.memory.read('Controls[0].DN'))
        self.assertEqual(e.memory.read('Controls[0].LEN'), 3)
        self.assertEqual(e.memory.read('Controls[1].LEN'), 4)
        self.assertFalse(e.memory.read('Controls[1].DN'))

    def test_literal_bounds_permissions_shapes_and_overlap_guards_remain(self):
        for text in ('AVE(Queue[0],0,Results[99],Ctl,?,?);', 'STD(Queue[0],0,IntegerResults[ResultIndex],Ctl,?,?);', 'AVE(Queue[0],0,Results,Ctl,?,?);', 'AVE(Queue[0],0,Queue[1],Ctl,?,?);', 'AVE(Queue[0],0,Ctl.LEN,Ctl,?,?);'):
            self.assertTrue(self.engine(['AFI()' + text]).blockers, text)
        def constant(root):root.find('./Controller/Tags/Tag[@Name="Results"]').set('Constant', 'true')
        self.assertTrue(self.engine(['AFI()AVE(Queue[0],0,Results[ResultIndex],Ctl,?,?);'], mutate=constant).blockers)
        def older(root):root.find('Controller').set('ProcessorType', '1756-L75')
        self.assertTrue(self.engine(['AFI()AVE(Queue[0],0,Results[ResultIndex],Ctl,?,?);'], mutate=older).blockers)

    @staticmethod
    def aoi_results(root):
        d = root.find('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition')
        for name, kind, size in [('ResultIndex', 'DINT', 0), ('Computed', 'REAL', 3), ('Deviations', 'REAL', 3)]:
            tag = E.SubElement(d.find('LocalTags'), 'LocalTag', Name=name, DataType=kind)
            if size:tag.set('Dimensions', str(size))
        for record in root.findall('./Controller/Tags/Tag[@DataType="LabStatsDriver"]/Data/Structure'):
            E.SubElement(record, 'DataValueMember', Name='ResultIndex', DataType='DINT', Value='99')
            for name in ('Computed', 'Deviations'):E.SubElement(record, 'ArrayMember', Name=name, DataType='REAL', Dimensions='3')
        texts = d.findall('./Routines/Routine[@Name="Logic"]/RLLContent/Rung/Text')
        texts[0].text = texts[0].text.replace(',Mean,', ',Computed[ResultIndex],')
        texts[1].text = texts[1].text.replace(',Deviation,', ',Deviations[ResultIndex],')

    def test_aoi_local_result_indices_are_independent_and_restore_bindings(self):
        fixture = aoi.AOIStatisticsTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        e = fixture.checked(self.aoi_results); e.step(); e.memory.write('DriverA.ResultIndex', 1); e.memory.write('Calculate', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before); e.memory.write('DriverB.ResultIndex', 2); e.step()
        self.assertEqual((e.memory.read('DriverA.Computed')[1], e.memory.read('DriverB.Computed')[2]), (4, 20))
        self.assertEqual((e.memory.read('DriverA.Deviations')[1], e.memory.read('DriverB.Deviations')[2]), (2, 10))
        e.memory.write('DriverA.ResultIndex', 99); e.memory.write('DriverB.ResultIndex', 99); e.memory.write('IndexA', 999); e.step()
        self.assertEqual(e.memory.read('DriverA.Computed')[1], 4); e.memory.write('Calculate', False); e.step(); e.memory.write('Calculate', True); before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e), before)


if __name__ == '__main__':unittest.main()
