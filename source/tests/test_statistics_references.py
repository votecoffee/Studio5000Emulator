"""AVE/STD aliases and live source indices respect latches and dimensions."""
import copy
import unittest
from xml.etree import ElementTree as E
import test_array_statistics as fixtures
from logixlab.model import ModelError


class StatisticsReferenceTests(unittest.TestCase):
    setUp=fixtures.ArrayStatisticsTests.setUp
    engine=fixtures.ArrayStatisticsTests.engine
    checked=fixtures.ArrayStatisticsTests.checked
    multidimensional=staticmethod(fixtures.ArrayStatisticsTests.multidimensional)

    @staticmethod
    def tags(root):
        tags=root.find('./Controller/Tags');tag=E.SubElement(tags,'Tag',Name='Index',DataType='DINT',TagType='Base')
        E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value='1')
        for name,target in (('View','Queue[1]'),('AliasChain','View'),('WholeView','Queue'),('Cursor','Ctl.POS')):
            E.SubElement(tags,'Tag',Name=name,TagType='Alias',DataType='DINT',AliasFor=target)

    def snapshot(self,e):return copy.deepcopy((e.memory.values,e.scan_count,e.time_ms,e.trace,e.scheduler_description()))

    def test_selected_alias_chain_average_and_sample_deviation(self):
        for instruction,expected in (('AVE',4),('STD',2)):
            e=self.checked([f'{instruction}(AliasChain,0,Result,Ctl,?,?);'],length=3,queue=(101,2,4,6,999),mutate=self.tags)
            e.step();self.assertEqual(e.memory.read('Result'),expected);self.assertEqual(e.memory.read('Queue[4]'),999)

    def test_indirect_source_samples_current_start_only_when_rearmed(self):
        e=self.checked(['XIC(StartPB)AVE(WholeView[Index],0,Result,Ctl,?,?);'],length=3,queue=(101,2,4,6,8,999),mutate=self.tags)
        e.memory.write('StartPB',True);e.step();self.assertEqual(e.memory.read('Result'),4)
        e.memory.write('Index',2);e.step();self.assertEqual(e.memory.read('Result'),4)
        e.memory.write('StartPB',False);e.step();e.memory.write('StartPB',True);e.step();self.assertEqual(e.memory.read('Result'),6)

    def test_false_calls_do_not_consume_unknown_or_bad_source_index(self):
        for instruction in ('AVE','STD'):
            for bad in (None,-1,999):
                e=self.checked([f'XIC(StartPB){instruction}(WholeView[Index],0,Result,Ctl,?,?);'],length=3,mutate=self.tags)
                e.memory.values['index']=bad;e.step();self.assertEqual(e.memory.read('Result'),7)

    def test_done_enable_and_error_latches_skip_live_source_index(self):
        for flag in ('DN','EN','ER'):
            e=self.checked(['AVE(WholeView[Index],0,Result,Ctl,?,?);'],length=3,mutate=self.tags)
            e.memory.write('Ctl.'+flag,True);e.memory.values['index']=None;e.step();self.assertEqual(e.memory.read('Result'),7)

    def test_reached_unknown_and_bad_index_fail_atomically(self):
        for bad in (None,-1,999):
            e=self.checked(['STD(WholeView[Index],0,Result,Ctl,?,?);'],length=3,mutate=self.tags);e.memory.values['index']=bad;before=self.snapshot(e)
            with self.assertRaises(ModelError):e.step()
            self.assertEqual(self.snapshot(e),before)

    def test_initial_unknown_index_can_wait_for_a_known_value(self):
        def missing(root):
            self.tags(root);c=root.find('Controller');dt=E.SubElement(c.find('DataTypes'),'DataType',Name='Offsets',Family='NoFamily',Class='User')
            E.SubElement(E.SubElement(dt,'Members'),'Member',Name='Index',DataType='DINT',Dimension='0')
            record=E.SubElement(c.find('Tags'),'Tag',Name='Offsets1',TagType='Base',DataType='Offsets');E.SubElement(E.SubElement(record,'Data',Format='Decorated'),'Structure',DataType='Offsets')
            tag=c.find('Tags/Tag[@Name="Index"]');tag.remove(tag.find('Data'));tag.attrib.update(TagType='Alias',AliasFor='Offsets1.Index')
        e=self.checked(['XIC(StartPB)AVE(WholeView[Index],0,Result,Ctl,?,?);'],length=3,mutate=missing)
        e.step();e.memory.write('Index',0);e.memory.write('StartPB',True);e.step();self.assertEqual(e.memory.read('Result'),4)

    def test_valid_start_short_dimension_cannot_spill_to_next_row(self):
        def matrix(root):self.tags(root);self.multidimensional((2,3),range(6))(root)
        e=self.checked(['AVE(WholeView[0,Index],1,Result,Ctl,?,?);'],length=3,mutate=matrix)
        e.step()
        self.assertEqual(e.memory.read('Result'), 7)
        self.assertEqual([e.memory.read('Ctl.' + field) for field in ('EN', 'DN', 'ER', 'POS')],
                         [True, False, True, 2])
        self.assertEqual(e.memory.read('Queue'), [[0, 1, 2], [3, 4, 5]])

    def test_two_dimensional_alias_column_uses_selected_axis(self):
        def matrix(root):self.tags(root);self.multidimensional((2,3),(2,4,6,8,10,12))(root)
        e=self.checked(['AVE(WholeView[0,Index],0,Result,Ctl,?,?);'],length=2,mutate=matrix);e.step();self.assertEqual(e.memory.read('Result'),7)

    def test_three_dimensional_indirect_plane_uses_selected_axis(self):
        def cube(root):self.tags(root);self.multidimensional((2,2,3),range(12))(root)
        e=self.checked(['AVE(WholeView[0,Index,2],0,Result,Ctl,?,?);'],length=2,mutate=cube);e.step();self.assertEqual(e.memory.read('Result'),8)

    def test_controller_alias_suffix_index_uses_program_namespace(self):
        def scoped(root):
            self.tags(root);tag=E.SubElement(root.find('./Controller/Programs/Program/Tags'),'Tag',Name='Index',DataType='DINT',TagType='Base')
            E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value='2')
        e=self.checked(['AVE(WholeView[Index],0,Result,Ctl,?,?);'],length=3,queue=(101,2,4,6,8,999),mutate=scoped);e.step();self.assertEqual(e.memory.read('Result'),6)

    def test_aliasfor_own_index_uses_its_declaration_scope(self):
        def scoped(root):
            self.tags(root);root.find('./Controller/Tags/Tag[@Name="View"]').set('AliasFor','Queue[Index]')
            tag=E.SubElement(root.find('./Controller/Programs/Program/Tags'),'Tag',Name='Index',DataType='DINT',TagType='Base');E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value='2')
        e=self.checked(['AVE(View,0,Result,Ctl,?,?);'],length=3,queue=(101,2,4,6,8,999),mutate=scoped);e.step();self.assertEqual(e.memory.read('Result'),4)

    def test_control_pos_dependencies_direct_alias_and_hidden_start_are_blocked(self):
        for ref in ('Queue[Ctl.POS]','WholeView[Cursor]','View'):
            def cursor(root):
                self.tags(root)
                if ref=='View':root.find('./Controller/Tags/Tag[@Name="View"]').set('AliasFor','Queue[Ctl.POS]')
            self.assertTrue(any('CONTROL.POS' in b for b in self.engine([f'AVE({ref},0,Result,Ctl,?,?);'],mutate=cursor).blockers))

    def test_source_alias_constant_is_supported(self):
        def constant(root):self.tags(root);root.find('./Controller/Tags/Tag[@Name="Queue"]').set('Constant','true')
        e=self.checked(['AVE(View,0,Result,Ctl,?,?);'],length=3,queue=(101,2,4,6,999),mutate=constant);e.step();self.assertEqual(e.memory.read('Result'),4)

    def test_whole_arrays_scalars_and_bits_stay_blocked(self):
        for source in ('WholeView','Index','Index.0'):
            self.assertTrue(self.engine([f'AVE({source},0,Result,Ctl,?,?);'],mutate=self.tags).blockers)

    def test_resource_limit_and_bad_lengths_precede_live_index_consumption(self):
        for length,message in ((4097,'software limit'),(0,'at least one'),(-1,'at least one')):
            e=self.checked(['AVE(WholeView[Index],0,Result,Ctl,?,?);'],length=length,mutate=self.tags);e.memory.values['index']=None
            with self.assertRaisesRegex(ModelError,message):e.step()

    def test_later_fault_restores_alias_result_control_and_clock(self):
        e=self.checked(['AVE(WholeView[Index],0,Result,Ctl,?,?);','CPT(Outgoing,1/0);'],length=3,mutate=self.tags);before=self.snapshot(e)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(self.snapshot(e),before)

    def test_missing_guard_value_is_not_read(self):
        e=self.checked(['AVE(View,0,Result,Ctl,?,?);'],length=3,queue=(101,2,4,6,999),mutate=self.tags)
        e.memory.values['queue'][4]=None;e.step();self.assertEqual(e.memory.read('Result'),4)

    @staticmethod
    def records(root):
        StatisticsReferenceTests.tags(root)
        controller = root.find('Controller')
        dtype = E.SubElement(controller.find('DataTypes'), 'DataType', Name='Packet',
                             Family='NoFamily', Class='User')
        E.SubElement(E.SubElement(dtype, 'Members'), 'Member', Name='Samples',
                     DataType='REAL', Dimension='3')
        tags = controller.find('Tags')
        tag = E.SubElement(tags, 'Tag', Name='Packets', DataType='Packet', TagType='Base', Dimensions='2')
        array = E.SubElement(E.SubElement(tag, 'Data', Format='Decorated'), 'Array',
                             DataType='Packet', Dimensions='2')
        for index, values in enumerate(((2, 6, 999), (10, 14, 888))):
            record = E.SubElement(E.SubElement(array, 'Element', Index=f'[{index}]'),
                                  'Structure', DataType='Packet')
            samples = E.SubElement(record, 'ArrayMember', Name='Samples', DataType='REAL', Dimensions='3')
            for slot, value in enumerate(values):
                E.SubElement(samples, 'Element', Index=f'[{slot}]', Value=str(value))
        E.SubElement(tags, 'Tag', Name='SampleStart', TagType='Alias',
                     AliasFor='Packets[Incoming].Samples[0]')
        E.SubElement(tags, 'Tag', Name='ResultSlot', TagType='Alias',
                     AliasFor='Packets[Index].Samples[2]')

    def test_dynamic_parent_overlap_is_checked_at_execution(self):
        e = self.checked(['AVE(Packets[Incoming].Samples[0],0,Packets[1].Samples[0],Ctl,?,?);'],
                         length=2, mutate=self.records)
        e.memory.write('Incoming', 1)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'overlap'):
            e.step()
        self.assertEqual(self.snapshot(e), before)

    def test_indirect_source_and_result_can_select_distinct_parent_records(self):
        for instruction, expected in (('AVE', 4), ('STD', 8 ** 0.5)):
            with self.subTest(instruction=instruction):
                e = self.checked([f'XIC(StartPB){instruction}(SampleStart,0,ResultSlot,Ctl,?,?);'],
                                 length=2, mutate=self.records)
                e.step()
                e.memory.write('Incoming', 0)
                e.memory.write('Index', 0)
                e.memory.write('StartPB', True)
                before = self.snapshot(e)
                with self.assertRaisesRegex(ModelError, 'overlap the source array'):
                    e.step()
                self.assertEqual(self.snapshot(e), before)

                e.memory.write('Index', 1)
                e.step()
                self.assertAlmostEqual(e.memory.read('Packets[1].Samples[2]'), expected, places=6)
                self.assertEqual(e.memory.read('Packets[0].Samples'), [2, 6, 999])
                self.assertTrue(e.memory.read('Ctl.DN'))

                e.memory.write('Index', 0)
                e.step()
                self.assertEqual(e.memory.read('Packets[0].Samples'), [2, 6, 999])

    def test_literal_parent_overlap_still_blocks_the_project(self):
        for instruction in ('AVE', 'STD'):
            e = self.engine([f'AFI(){instruction}(Packets[0].Samples[0],0,Packets[0].Samples[2],Ctl,?,?);'],
                            length=2, mutate=self.records)
            self.assertTrue(any('overlap the source array' in entry for entry in e.blockers))

    def test_srt_explicitly_qualifies_shared_geometry_reference_profile(self):
        for source in ('WholeView[0]','Queue[Index]','AliasChain'):
            e=self.checked([f'SRT({source},0,Ctl,?,?);'],length=3,queue=(101,6,2,4,8,999),mutate=self.tags);e.step()
            self.assertEqual(e.memory.read('Ctl.POS'),0);self.assertEqual(e.memory.read('Queue[5]'),999)


if __name__=='__main__':unittest.main()
