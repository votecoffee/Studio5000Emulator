"""FBC/DDT canonical storage, indirect sampling and transactional bounds."""
import copy
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as E
import test_file_bit_compare as fixtures
from logixlab.model import ModelError


class BitDiagnosticReferenceTests(unittest.TestCase):
    setUp=fixtures.FileBitCompareTests.setUp
    instruction=fixtures.FileBitCompareTests.instruction
    checked=fixtures.FileBitCompareTests.checked

    @staticmethod
    def tags(root):
        tags=root.find('./Controller/Tags')
        for name in ('Index','ResultIndex'):
            tag=E.SubElement(tags,'Tag',Name=name,DataType='DINT',TagType='Base');E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value='0')
        for name,target,kind in [('SourceView','Source','DINT'),('ReferenceView','Reference','DINT'),('ResultView','Result','DINT'),('SourceChain','Source[0]','DINT'),('Cursor','Compare.POS','DINT'),('OutputCursor','ResultControl.POS','DINT'),('ControlView','Compare','CONTROL')]:E.SubElement(tags,'Tag',Name=name,DataType=kind,TagType='Alias',AliasFor=target)

    def engine(self,logic=None,*,mutate=None,**kwargs):
        def refs(root):
            self.tags(root)
            if mutate:mutate(root)
        return fixtures.FileBitCompareTests.engine(self,logic,mutate=refs,**kwargs)

    def snapshot(self,e):return copy.deepcopy((e.memory.values,e.time_ms,e.scan_count,e.trace,e.scheduler_description()))

    def indirect(self,name='FBC'):
        return self.instruction(name,source='SourceView[Index]',reference='ReferenceView[Index]',result='ResultView[ResultIndex]')

    def test_alias_chains_and_indirect_starts_retain_bit_offsets_and_wrap(self):
        e=self.checked([self.instruction(source='SourceChain',reference='ReferenceView[Index]',result='ResultView[ResultIndex]')+';']);e.step();self.assertEqual(e.memory.read('Result'),[32,39,31,999])

    def test_false_held_and_saved_done_calls_skip_live_indices(self):
        for state in ('false','held','done'):
            e=self.checked(['XIC(Enable)'+self.indirect()+';']);e.memory.values['index']=None;e.memory.values['resultindex']=None
            if state=='false':e.memory.write('Enable',False)
            elif state=='held':e.memory.write('Compare.EN',True)
            else:e.memory.write('Compare.DN',True)
            e.step();self.assertEqual(e.memory.read('Result'),[-1,-1,-1,999])

    def test_invalid_compare_state_skips_source_indices(self):
        for length,position in ((0,0),(-1,0),(40,-1)):
            e=self.checked([self.indirect('DDT')+';'],length=length,position=position);e.memory.values['index']=None;e.step();self.assertTrue(e.memory.read('Compare.ER'))

    def test_reached_source_and_reference_indices_fail_atomically(self):
        for operand in ('Source[Index]','Reference[Index]'):
            for bad in (None,999,-1):
                args=dict(source=operand) if operand.startswith('Source') else dict(reference=operand)
                e=self.checked([self.instruction('DDT',**args)+';']);e.memory.values['index']=bad;before=self.snapshot(e)
                with self.assertRaises(ModelError):e.step()
                self.assertEqual(self.snapshot(e),before)

    def test_no_mismatch_does_not_consume_result_index_or_state(self):
        for bad in (None,999):
            e=self.checked([self.indirect()+';'],reference=(-2147483615,129,888));e.memory.values['resultindex']=bad;e.memory.values['resultcontrol']['DN']=None;e.memory.write('ResultControl.LEN',0)
            e.step();self.assertTrue(e.memory.read('Compare.DN'));self.assertEqual(e.memory.read('Result'),[-1,-1,-1,999])

    def test_bad_result_index_faults_only_when_recording(self):
        e=self.checked([self.indirect('DDT')+';']);e.memory.write('ResultIndex',999);before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'outside bounds'):e.step()
        self.assertEqual(self.snapshot(e),before)

    def test_result_start_is_frozen_before_ddt_learning_changes_its_index(self):
        e=self.checked([self.instruction('DDT',result='Result[Reference[0]]')+';'],length=2,source=(3,0,999),reference=(0,0,888));e.step()
        self.assertEqual(e.memory.read('Result'),[0,1,-1,999]);self.assertEqual(e.memory.read('Reference[0]'),3)

    def test_result_start_is_frozen_before_result_writes_change_its_index(self):
        e=self.checked([self.instruction(result='Result[Result[0]]')+';'],source=(-2147483616,1,999),result=(0,-1,-1,-1,999));e.step()
        self.assertEqual(e.memory.read('Result'),[5,31,32,-1,999])

    def test_source_reference_windows_are_frozen_before_result_writes(self):
        e=self.checked([self.instruction(source='Source[Result[0]]',reference='Reference[Result[0]]')+';'],capacity=1,result=(0,-1,-1,999));e.step()
        self.assertEqual(e.memory.read('Result'),[39,-1,-1,999])

    def test_result_window_is_reselected_on_next_one_mismatch_edge(self):
        e=self.checked(['XIC(Enable)'+self.indirect('DDT')+';'],one=True,result=(-1,-1,-1,-1,999));e.step();e.memory.write('Enable',False);e.step();e.memory.write('ResultIndex',1);e.memory.write('Enable',True);e.step()
        self.assertEqual(e.memory.read('Result'),[0,-1,5,-1,999]);self.assertEqual(e.memory.read('Compare.POS'),6)

    @staticmethod
    def packet(root,array=False):
        c=root.find('Controller');dt=E.SubElement(c.find('DataTypes'),'DataType',Name='DiagnosticPacket',Family='NoFamily',Class='User');members=E.SubElement(dt,'Members')
        for name,kind,dim in [('Source','DINT','3'),('Reference','DINT','3'),('Result','DINT','4'),('Compare','CONTROL','0'),('Output','CONTROL','0')]:E.SubElement(members,'Member',Name=name,DataType=kind,Dimension=dim)
        tags=c.find('Tags');tag=E.SubElement(tags,'Tag',Name='Packets' if array else 'Packet1',DataType='DiagnosticPacket',TagType='Base',**({'Dimensions':'2'} if array else {}));data=E.SubElement(tag,'Data',Format='Decorated')
        parents=[E.SubElement(data,'Structure',DataType='DiagnosticPacket')]
        if array:
            data.clear();data.set('Format','Decorated');rows=E.SubElement(data,'Array',DataType='DiagnosticPacket',Dimensions='2');parents=[E.SubElement(E.SubElement(rows,'Element',Index=f'[{i}]'),'Structure',DataType='DiagnosticPacket') for i in range(2)]
        for obj in parents:
            for name,original,kind in [('Source','Source','Array'),('Reference','Reference','Array'),('Result','Result','Array'),('Compare','Compare','Structure'),('Output','ResultControl','Structure')]:
                member=copy.deepcopy(tags.find(f'Tag[@Name="{original}"]/Data/{kind}'));member.tag=kind+'Member';member.set('Name',name);obj.append(member)

    def test_disjoint_packet_members_and_control_records_share_one_base(self):
        for name in ('FBC','DDT'):
            e=self.checked([self.instruction(name,source='Packet1.Source[0]',reference='Packet1.Reference[0]',result='Packet1.Result[0]',compare='Packet1.Compare',output='Packet1.Output')+';'],mutate=self.packet);e.step()
            self.assertEqual(e.memory.read('Packet1.Result'),[32,39,31,999]);self.assertEqual(e.memory.read('Packet1.Reference[0]'),-2147483615 if name=='DDT' else 0)

    def test_ddt_journals_shared_packet_and_skips_cursor_stores_for_matching_bits(self):
        packet = 'Packets[Index]'
        instruction = self.instruction(
            'DDT', source=f'{packet}.Source[0]', reference=f'{packet}.Reference[0]',
            result=f'{packet}.Result[0]', compare=f'{packet}.Compare', output=f'{packet}.Output',
        )
        e = self.checked(
            [f'XIC(Enable){instruction};', 'CPT(GuardResult,1/FaultDivisor);'],
            source=(0, 129, 999), result_position=2, mutate=lambda root: self.packet(root, array=True),
        )
        e.memory.write('Index', 1)
        other = copy.deepcopy(e.memory.at('packets', [0], mutable=False))
        e.memory.write('FaultDivisor', 0)
        before = self.snapshot(e)
        with patch.object(e.memory, '_remember', wraps=e.memory._remember) as snapshot_tag:
            with self.assertRaisesRegex(ModelError, 'zero'):
                e.step()
            self.assertEqual(self.snapshot(e), before)
            e.memory.write('FaultDivisor', 1)
            with patch.object(e.memory, 'store', wraps=e.memory.store) as store:
                e.step()
            e.step()
        self.assertNotIn('packets', [call.args[0] for call in snapshot_tag.call_args_list])
        positions = [value for key, path, value in (call.args for call in store.call_args_list)
                     if key == 'packets' and path == [1, 'Compare', 'POS']]
        self.assertTrue(positions)
        self.assertLessEqual(len(positions), 4)
        self.assertEqual(positions[-1], 40)
        self.assertEqual(e.memory.read('Packets[1].Reference[1]'), 129)
        self.assertEqual(e.memory.read('Packets[1].Result', mutable=False), [39, -1, 32, 999])
        self.assertEqual(e.memory.read('Packets[1].Output.POS'), 1)
        self.assertEqual(e.memory.at('packets', [0], mutable=False), other)

    def omitted_control_indices(self, root, selectors=(0, 1)):
        self.packet(root, array=True)
        tags = root.find('./Controller/Tags')
        fixtures.array(tags, 'ControlIndices', [0, 0])
        array = tags.find('Tag[@Name="ControlIndices"]/Data/Array')
        for index in selectors:
            array.remove(array.find(f'Element[@Index="[{index}]"]'))
        for name, target in (
            ('CompareView', 'Packets[ControlIndices[0]].Compare'),
            ('OutputView', 'Packets[ControlIndices[1]].Output'),
        ):
            E.SubElement(tags, 'Tag', Name=name, DataType='CONTROL', TagType='Alias', AliasFor=target)

    def test_omitted_control_selectors_leave_both_controls_until_ladder_initializes_them(self):
        fixed = 'Packets[1]'
        for name in ('FBC', 'DDT'):
            for compare, output, selectors in (
                ('CompareView', fixed + '.Output', (0,)),
                (fixed + '.Compare', 'OutputView', (1,)),
                ('CompareView', 'OutputView', (0, 1)),
            ):
                with self.subTest(name=name, omitted=selectors):
                    call = self.instruction(
                        name, source=fixed + '.Source[0]', reference=fixed + '.Reference[0]',
                        result=fixed + '.Result[0]', compare=compare, output=output,
                    )
                    known = self.instruction()
                    engine = self.checked(
                        ['XIC(BitOK)MOV(1,ControlIndices[0])MOV(1,ControlIndices[1]);',
                         f'XIC(Enable){call};', f'AFI(){known};'],
                        position=11, result_position=2, flags=dict(EN=True, DN=True, FD=True),
                        result_flags=dict(DN=True),
                        mutate=lambda root: self.omitted_control_indices(root, selectors),
                    )
                    memory = engine.memory
                    self.assertEqual(memory.read('Packets'), engine.project.initial['packets'])
                    self.assertFalse(memory.read('Compare.EN'))
                    self.assertEqual(memory.read('Compare.POS'), 0)

                    for enable in (True, False):
                        memory.write('Enable', enable)
                        before = self.snapshot(engine)
                        with self.assertRaisesRegex(ModelError, 'Unknown.*ControlIndices'):
                            engine.step()
                        self.assertEqual(self.snapshot(engine), before)

                    memory.write('BitOK', True)
                    engine.step()
                    self.assertEqual(memory.read('ControlIndices'), [1, 1])
                    for record in ('Compare', 'Output'):
                        self.assertFalse(memory.read(f'{fixed}.{record}.DN'))
                        self.assertEqual(memory.read(f'{fixed}.{record}.POS'), 0)
                    memory.write('Enable', True)
                    engine.step()
                    self.assertEqual(memory.read(f'{fixed}.Result'), [32, 39, 31, 999])
                    self.assertEqual(memory.read(f'{fixed}.Compare.POS'), 40)
                    reference = [-2147483615, 129, 888] if name == 'DDT' else [0, 0, 888]
                    self.assertEqual(memory.read(f'{fixed}.Reference'), reference)
                    self.assertEqual(memory.read('Packets[0]'), engine.project.initial['packets'][0])

    def test_out_of_bounds_control_alias_loads_but_prescan_rejects_actual_overlap(self):
        def setup(root):
            self.packet(root, array=True)
            tags = root.find('./Controller/Tags')
            tags.find('./Tag[@Name="ResultIndex"]/Data/DataValue').set('Value', '2')
            E.SubElement(tags, 'Tag', Name='OutputView', DataType='CONTROL', TagType='Alias',
                         AliasFor='Packets[ResultIndex].Compare')

        for name in ('FBC', 'DDT'):
            with self.subTest(instruction=name):
                instruction = self.instruction(name, compare='Packets[0].Compare', output='OutputView')
                engine = self.checked([instruction + ';'], mutate=setup, flags={'EN': True, 'DN': True, 'FD': True})
                self.assertEqual(engine.memory.read('Packets'), engine.project.initial['packets'])
                self.assertIsNone(engine.last_cleared_program_fault)
                engine.memory.write('ResultIndex', 0)
                before = self.snapshot(engine)
                with self.assertRaisesRegex(ModelError, 'Prescan rolled back.*distinct storage'):
                    engine.enter_run()
                self.assertEqual(self.snapshot(engine), before)

    def test_omitted_control_address_keeps_storage_and_type_checks(self):
        def omitted_overlap(root):
            self.omitted_control_indices(root)
            output = root.find('./Controller/Tags/Tag[@Name="OutputView"]')
            output.set('AliasFor', 'Packets[ControlIndices[1]].Compare')

        call = self.instruction(compare='Packets[1].Compare', output='OutputView')
        engine = self.checked([call + ';'], mutate=omitted_overlap, flags=dict(EN=True, DN=True))
        engine.memory.write('ControlIndices[1]', 1)
        before = self.snapshot(engine)
        with self.assertRaisesRegex(ModelError, 'Prescan rolled back.*distinct storage'):
            engine.enter_run()
        self.assertEqual(self.snapshot(engine), before)
        with self.assertRaisesRegex(ModelError, 'distinct storage'):
            engine.step()
        self.assertEqual(self.snapshot(engine), before)

        def read_only(root):
            self.omitted_control_indices(root)
            root.find('./Controller/Tags/Tag[@Name="Packets"]').set('Constant', 'true')

        for ref, setup, message in (
            ('Packets[ControlIndices[1]].Result[0]', self.omitted_control_indices, 'writable CONTROL'),
            ('OutputView', read_only, 'Read-only destination'),
        ):
            with self.subTest(ref=ref):
                call = self.instruction(output=ref)
                engine = self.engine([call + ';'], mutate=setup)
                self.assertTrue(any(message in blocker for blocker in engine.blockers), engine.blockers)

    def test_deferred_control_address_still_checks_shape_and_permissions(self):
        def setup(root):
            self.packet(root, array=True)
            tags = root.find('./Controller/Tags')
            tags.find('./Tag[@Name="ResultIndex"]/Data/DataValue').set('Value', '2')

        for arguments, message in (
            (dict(output='Packets[2].Output'), 'outside bounds'),
            (dict(output='Packets[-1].Output'), 'outside bounds'),
            (dict(output='Packets[1 + 1].Output'), 'outside bounds'),
            (dict(output='Packets[ResultIndex].Source[0]'), 'writable CONTROL'),
        ):
            with self.subTest(arguments=arguments):
                engine = self.engine([self.instruction(**arguments) + ';'], mutate=setup)
                self.assertTrue(any(message in blocker for blocker in engine.blockers), engine.blockers)

        def read_only(root):
            setup(root)
            root.find('./Controller/Tags/Tag[@Name="Packets"]').set('Constant', 'true')

        engine = self.engine([self.instruction(output='Packets[ResultIndex].Output') + ';'], mutate=read_only)
        self.assertTrue(any('Read-only destination' in blocker for blocker in engine.blockers))

    def test_actual_source_reference_overlap_is_checked_after_parent_selection(self):
        e=self.checked([self.instruction('DDT',source='Packets[Index].Source[0]',reference='Packets[1].Source[0]')+';'],mutate=lambda root:self.packet(root,True));e.memory.write('Index',1);before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'disjoint DINT windows'):e.step()
        self.assertEqual(self.snapshot(e),before)

    def test_actual_result_overlap_is_checked_when_first_mismatch_needs_it(self):
        e=self.checked([self.instruction(source='Packets[1].Source[0]',result='Packets[Index].Source[0]')+';'],mutate=lambda root:self.packet(root,True));e.memory.write('Index',1);before=self.snapshot(e)
        with self.assertRaisesRegex(ModelError,'disjoint DINT windows'):e.step()
        self.assertEqual(self.snapshot(e),before)

    def test_disjoint_source_reference_and_result_can_share_one_array(self):
        original = (3, 0, 81, 0, 0, 82, -1, -1, 99)
        for operation in ('FBC', 'DDT'):
            with self.subTest(operation=operation):
                rung = self.instruction(operation, source='SourceView[0]', reference='Source[3]',
                                        result='SourceView[6]') + ';'
                e = self.checked([rung], source=original, length=40, capacity=2)
                e.step()
                reference = 3 if operation == 'DDT' else 0
                self.assertEqual(e.memory.read('Source'), [3, 0, 81, reference, 0, 82, 0, 1, 99])
                self.assertEqual(e.memory.read('Compare.POS'), 40)
                self.assertTrue(e.memory.read('Compare.DN'))

    def test_same_array_overlap_is_checked_across_windows_and_can_retry(self):
        original = (3, 0, 81, 0, 0, 82, -1, -1, 99)
        rung = self.instruction('DDT', source='SourceView[0]', reference='Source[Index]',
                                result='SourceView[ResultIndex]') + ';'
        e = self.checked([rung], source=original, length=40, capacity=2)
        m = e.memory
        m.write('Index', 1)
        m.write('ResultIndex', 6)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'disjoint DINT windows'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        m.write('Index', 3)
        m.write('ResultIndex', 4)
        before = self.snapshot(e)
        with self.assertRaisesRegex(ModelError, 'disjoint DINT windows'):
            e.step()
        self.assertEqual(self.snapshot(e), before)
        m.write('ResultIndex', 6)
        e.step()
        self.assertEqual(m.read('Source'), [3, 0, 81, 3, 0, 82, 0, 1, 99])

    def test_aliased_result_is_skipped_when_no_mismatch_needs_it(self):
        shared = (3, 0, 99)
        rung = self.instruction(result='SourceView[ResultIndex]') + ';'
        e = self.checked([rung], source=shared, reference=shared, length=40, capacity=2)
        e.memory.write('ResultIndex', 1)
        e.step()
        self.assertTrue(e.memory.read('Compare.DN'))
        self.assertFalse(e.memory.read('Compare.FD'))
        self.assertEqual(e.memory.read('Source'), list(shared))

    def test_compare_and_result_controls_must_still_be_distinct(self):
        self.assertTrue(self.engine([self.instruction(output='ControlView')+';']).blockers)

    def test_control_pos_dependencies_in_all_array_roles_are_blocked(self):
        for args in (dict(source='Source[Cursor]'),dict(reference='Reference[Compare.POS]'),dict(result='Result[OutputCursor]')):
            self.assertTrue(any('CONTROL.POS' in b for b in self.engine([self.instruction(**args)+';']).blockers))

    def test_read_only_alias_inputs_supported_but_writable_roles_blocked(self):
        def constant(root):root.find('./Controller/Tags/Tag[@Name="Reference"]').set('Constant','true')
        e=self.checked([self.indirect()+';'],mutate=constant);e.step();self.assertEqual(e.memory.read('Result[0]'),32)
        self.assertTrue(self.engine([self.indirect('DDT')+';'],mutate=constant).blockers)

    def test_limits_precede_live_indices_and_result_capacity_is_lazy(self):
        e=self.checked([self.indirect()+';'],length=4097);e.memory.values['index']=None
        with self.assertRaisesRegex(ModelError,'4096-bit'):e.step()
        e=self.checked([self.indirect('DDT')+';'],capacity=4097);e.memory.values['resultindex']=None
        with self.assertRaisesRegex(ModelError,'4096-element'):e.step()

    def test_late_failure_restores_learning_results_controls_and_time(self):
        e=self.checked([self.indirect('DDT')+';','CPT(GuardResult,1/FaultDivisor);']);e.memory.write('FaultDivisor',0);before=self.snapshot(e)
        with self.assertRaises(ModelError):e.step()
        self.assertEqual(self.snapshot(e),before);e.memory.write('FaultDivisor',1);e.step();self.assertEqual(e.memory.read('Reference')[:2],[-2147483615,129])


if __name__=='__main__':unittest.main()
