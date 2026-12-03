"""Bounded exact temporal calculations and result conversion across ladder files."""
import copy
import itertools
import unittest
from pathlib import Path
from xml.etree import ElementTree as E

import test_radix_expressions as fixtures
from test_floating_string_conditions import add_strings
from logixlab.expressions import Expression
from logixlab.model import ModelError, Project
from logixlab.runtime import Engine
from logixlab import time_values

STAMP=1767225600000001000
DURATIONS=('TIME32','TIME','LTIME')
DATES=('DT','LDT')


class TemporalArithmeticTests(unittest.TestCase):
    engine=fixtures.RadixExpressionTests.engine
    snapshot=staticmethod(fixtures.RadixExpressionTests.snapshot)
    fault=fixtures.RadixExpressionTests.fault

    def make(self,rungs,*,source='LTIME',other='TIME',dest='LTIME',values=(1001,1,0),file=False,change=None,**kwargs):
        def fields(root):
            add_strings(root)
            if change:change(root)
        if not file:kwargs.update(types=(source,other,dest),values=values)
        return self.engine(rungs,file=file,dtype=source,mutate=fields,**kwargs)

    def read(self,e,ref):return e.memory.read(ref,allow_time=True)

    def test_identity_all_same_family_results_establish_unknown_destinations(self):
        for family,base in ((DURATIONS,1000),(DATES,STAMP)):
            for source,dest in itertools.product(family,repeat=2):
                e=self.make(['CPT(Dest,Source);'],source=source,other=source,dest=dest,values=(base//time_values.ns_per_tick(source),0,0))
                e.memory.values['dest']=None;e.step();self.assertEqual(self.read(e,'Dest'),base//time_values.ns_per_tick(dest),(source,dest))

    def test_cpt_direct_temporal_copy_keeps_omission_with_address_and_rollback_checks(self):
        from test_time_values import TimeValueTests

        e = self.make([
            'XIC(StartPB)CPT(Dest,Packet.Ticks[SpeedSetpoint])OTE(RunLatch);',
            'CPT(DisplayedPartCount,100/SpeedCommand);',
        ], values=(0, 0, 99), change=TimeValueTests.array_tags)
        m = e.memory
        m.write('SpeedCommand', 1)
        m.write('SpeedSetpoint', 99)
        e.step()
        self.assertEqual(self.read(e, 'Dest'), 99)
        m.write('StartPB', True)
        self.fault(e, 'outside bounds')
        m.values['speedsetpoint'] = None
        self.fault(e, 'Unknown.*SpeedSetpoint')
        m.write('SpeedSetpoint', 0)
        m.write('SpeedCommand', 0)
        self.fault(e, 'zero')
        m.write('SpeedCommand', 1)
        e.step()
        self.assertIsNone(m.values['dest'])
        self.assertTrue(m.read('RunLatch'))
        m.write('SpeedSetpoint', 2)
        e.step()
        self.assertEqual(self.read(e, 'Dest'), 9)
        self.assertEqual(m.read('Packet')['Ticks'], [None, None, 9])

    def test_fal_omitted_direct_copy_obeys_destination_precision_and_rollback(self):
        def fields(root):
            self.target(root, 'LTIME' if widening else 'TIME')
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue.find('Element[@Index="[1]"]'))
            target = tags.find('Tag[@Name="Target"]/Data/Array')
            for index in range(4):
                E.SubElement(target, 'Element', Index=f'[{index}]', Value=str(91 + index))

        for widening in (True, False):
            with self.subTest(widening=widening):
                e = self.make(['FAL(Ctl,?,?,ALL,Target[Ctl.POS],Queue[Ctl.POS]);',
                               'CPT(SpeedCommand,100/SpeedSetpoint);'],
                              source='TIME' if widening else 'LTIME', file=True,
                              queue=(2000, 4000, 6000, 8000, 99), change=fields)
                m = e.memory
                m.write('SpeedSetpoint', 1)
                if widening:
                    m.write('SpeedSetpoint', 0)
                    self.fault(e, 'zero')
                    m.write('SpeedSetpoint', 1)
                    e.step()
                    self.assertEqual(self.read(e, 'Target'), [2000000, None, 6000000, 8000000, 99])
                else:
                    self.fault(e, 'Unknown.*Queue')
                    m.write('Queue[1]', 4001)
                    self.fault(e, 'discard')
                    m.write('Queue[1]', 4000)
                    e.step()
                    self.assertEqual(self.read(e, 'Target'), [2, 4, 6, 8, 99])
                self.assertTrue(m.read('Ctl.DN'))

    def test_st_direct_temporal_assignment_carries_omitted_dates_when_exact(self):
        def st(root):
            routine = root.find('./Controller/Programs/Program/Routines/Routine')
            routine.set('Type', 'ST')
            routine.remove(routine.find('RLLContent'))
            E.SubElement(E.SubElement(routine, 'STContent'), 'Line', Number='0').text = (
                'IF StartPB THEN Dest:=Source; END_IF;'
            )

        for source, dest, saved, output in (('DT', 'LDT', 42, 42000), ('LDT', 'DT', 42000, 42)):
            with self.subTest(source=source, dest=dest):
                e = self.make([], source=source, dest=dest, values=(0, 0, 99), change=st)
                m = e.memory
                m.values['source'] = None
                e.step()
                self.assertEqual(self.read(e, 'Dest'), 99)
                m.write('StartPB', True)
                if source == 'DT':
                    e.step()
                    self.assertIsNone(m.values['dest'])
                else:
                    self.fault(e, 'Unknown.*Source')
                m.write('Source', saved)
                e.step()
                self.assertEqual(self.read(e, 'Dest'), output)

    def test_cpt_single_operation_with_an_omission_checks_the_whole_result_domain(self):
        for expression, source, dest, safe in (
            ('Source+LT#1ns', 'TIME32', 'LTIME', True),
            ('LT#1ns-Source', 'TIME32', 'LTIME', True),
            ('Source-T#1us', 'TIME32', 'TIME', True),
            ('Source+LT#999ns', 'DT', 'LDT', True),
            ('Source+LT#1000ns', 'DT', 'LDT', False),
            ('Source+LT#1ns', 'TIME32', 'TIME', False),
            ('(Source+LT#1ns)-LT#1ns', 'LTIME', 'LTIME', False),
        ):
            with self.subTest(expression=expression, source=source, dest=dest):
                e = self.make([f'CPT(Dest,{expression});'], source=source, dest=dest, values=(0, 0, 99))
                e.memory.values['source'] = None
                if safe:
                    e.step()
                    self.assertIsNone(e.memory.values['dest'])
                else:
                    self.fault(e, 'Unknown.*Source')

    def test_fal_omitted_arithmetic_restores_partial_writes_and_control_on_later_fault(self):
        def fields(root):
            self.target(root)
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue.find('Element[@Index="[1]"]'))
            target = tags.find('Tag[@Name="Target"]/Data/Array')
            E.SubElement(target, 'Element', Index='[1]', Value='77')

        e = self.make([
            'FAL(Ctl,?,?,ALL,Target[Ctl.POS],LT#1ns-Queue[Ctl.POS]);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], source='TIME32', file=True, change=fields)
        memory = e.memory
        memory.write('SpeedSetpoint', 0)
        self.fault(e, 'zero')
        self.assertEqual(self.read(e, 'Target'), [None, 77, None, None, 99])
        self.assertFalse(memory.read('Ctl.DN'))
        memory.write('SpeedSetpoint', 4)
        e.step()
        self.assertEqual(self.read(e, 'Target'), [-1999, None, -5999, -7999, 99])
        self.assertTrue(memory.read('Ctl.DN'))
        self.assertFalse(memory.read('Ctl.ER'))

    def test_st_omitted_arithmetic_is_lazy_and_recovers_with_a_known_tick(self):
        from test_time_values import TimeValueTests

        def st(root):
            TimeValueTests.array_tags(root)
            routine = root.find('./Controller/Programs/Program/Routines/Routine')
            routine.set('Type', 'ST')
            routine.remove(routine.find('RLLContent'))
            E.SubElement(E.SubElement(routine, 'STContent'), 'Line', Number='0').text = (
                'IF StartPB THEN Dest:=LT#0ns-Packet.Ticks[SpeedSetpoint]; END_IF;'
            )

        e = self.make([], values=(0, 0, 99), change=st)
        memory = e.memory
        memory.write('SpeedSetpoint', 99)
        e.step()
        self.assertEqual(self.read(e, 'Dest'), 99)
        memory.write('StartPB', True)
        self.fault(e, 'outside bounds')
        memory.values['speedsetpoint'] = None
        self.fault(e, 'Unknown.*SpeedSetpoint')
        memory.write('SpeedSetpoint', 0)
        e.step()
        self.assertIsNone(memory.values['dest'])
        memory.write('SpeedSetpoint', 2)
        e.step()
        self.assertEqual(self.read(e, 'Dest'), -9)

    def test_cpt_and_fal_process_two_omitted_operands_when_the_result_fits(self):
        def fields(root):
            self.target(root, 'TIME')
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]')
            array = queue.find('Data/Array')
            array.remove(array.find('Element[@Index="[1]"]'))
            alternate = copy.deepcopy(queue)
            alternate.set('Name', 'Alternate')
            tags.append(alternate)
            preview = E.SubElement(tags, 'Tag', Name='Preview', DataType='LTIME', TagType='Base')
            E.SubElement(E.SubElement(preview, 'Data', Format='Decorated'), 'DataValue',
                         DataType='LTIME', Value='77')

        e = self.make([
            'XIC(StartPB)CPT(Preview,Queue[1]-Alternate[1]);',
            'XIC(StartPB)FAL(Ctl,?,?,ALL,Target[Ctl.POS],Queue[Ctl.POS]+Alternate[Ctl.POS]);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], source='TIME32', file=True, change=fields)
        memory = e.memory
        memory.write('StartPB', True)
        memory.write('SpeedSetpoint', 0)
        self.fault(e, 'zero')
        self.assertEqual(self.read(e, 'Preview'), 77)
        self.assertFalse(memory.read('Ctl.DN'))
        memory.write('SpeedSetpoint', 4)
        e.step()
        self.assertIsNone(memory.values['preview'])
        self.assertEqual(self.read(e, 'Target'), [4, None, 12, 16, 99])
        self.assertTrue(memory.read('Ctl.DN'))

        memory.write('StartPB', False)
        e.step()
        memory.write('Queue[1]', 4)
        memory.write('Alternate[1]', 5)
        memory.write('StartPB', True)
        e.step()
        self.assertEqual(self.read(e, 'Preview'), -1000)
        self.assertEqual(self.read(e, 'Target'), [4, 9, 12, 16, 99])

    def test_nested_cpt_carries_omissions_through_checked_intermediate_ranges(self):
        for expression, source, dest, safe in (
            ('(Source+LT#1ns)+LT#999ns', 'TIME32', 'TIME', True),
            ('-(Source+LT#1ns)-LT#999ns', 'TIME32', 'TIME', True),
            ('-Source', 'LTIME', 'LTIME', True),
            ('(Source+LT#1ns)+LT#998ns', 'DT', 'LDT', True),
            ('(Source+LT#1ns)+LT#998ns', 'TIME32', 'TIME', False),
            ('(Source+LT#1ns)-LT#1ns', 'LTIME', 'LTIME', False),
            ('(Source-LT#1ns)+LT#1ns', 'DT', 'LDT', False),
        ):
            with self.subTest(expression=expression, source=source, dest=dest):
                e = self.make([f'CPT(Dest,{expression});'], source=source, dest=dest, values=(0, 0, 99))
                e.memory.values['source'] = None
                if safe:
                    e.step()
                    self.assertIsNone(e.memory.values['dest'])
                else:
                    self.fault(e, 'Unknown.*Source')

        e = self.make(['CPT(Dest,(Mask+LT#1ns)+(Source-Source));'],
                      source='DT', other='TIME32', values=(0, 0, 99))
        e.memory.values['source'] = None
        e.memory.values['mask'] = None
        e.step()
        self.assertIsNone(e.memory.values['dest'])

        e = self.make(['CPT(Dest,Source+(LT#31d_12h_59m_59s_999ms_999us_999ns+LT#1ns));'],
                      source='TIME32', values=(0, 0, 99))
        e.memory.values['source'] = None
        self.fault(e, 'LTIME requires exact ticks')

    def test_nested_temporal_omissions_validate_the_other_live_operand(self):
        from test_time_values import TimeValueTests

        e = self.make(['CPT(Dest,(Source+LT#0ns)+Packet.Ticks[SpeedSetpoint]);'],
                      source='TIME32', values=(0, 0, 99), change=TimeValueTests.array_tags)
        memory = e.memory
        memory.values['source'] = None
        memory.write('SpeedSetpoint', 99)
        self.fault(e, 'outside bounds')
        memory.values['speedsetpoint'] = None
        self.fault(e, 'Unknown.*SpeedSetpoint')
        memory.write('SpeedSetpoint', 2)
        e.step()
        self.assertIsNone(memory.values['dest'])
        memory.write('Source', 3)
        e.step()
        self.assertEqual(self.read(e, 'Dest'), 3009)

    def test_nested_cpt_cancels_repeated_omitted_cells_after_intermediate_checks(self):
        for expression, source, dest, expected in (
            ('(Source+LT#1ns)-Source', 'TIME32', 'LTIME', 1),
            ('-(Source+LT#1ns)+Source', 'TIME32', 'LTIME', -1),
            ('(Source+LT#1ns)-Source', 'DT', 'LTIME', 1),
            ('(Source+Source)-Source', 'TIME32', 'TIME', None),
            ('(Source+T#1us)-(Source+LT#0ns)', 'TIME32', 'TIME', 1),
        ):
            with self.subTest(expression=expression, source=source):
                e = self.make([f'CPT(Dest,{expression});'], source=source, dest=dest, values=(0, 0, 99))
                e.memory.values['source'] = None
                e.step()
                self.assertEqual(e.memory.values['dest'], expected)

        for source, dest, reason in (
            ('LTIME', 'LTIME', 'Unknown.*Source'),
            ('TIME32', 'TIME', 'fractional ticks'),
        ):
            with self.subTest(source=source, dest=dest):
                e = self.make(['CPT(Dest,(Source+LT#1ns)-Source);'],
                              source=source, dest=dest, values=(0, 0, 99))
                e.memory.values['source'] = None
                self.fault(e, reason)

    def test_nested_cpt_matches_omitted_cells_by_live_address(self):
        from test_time_values import TimeValueTests

        e = self.make(['CPT(Dest,(Packet.Ticks[SpeedSetpoint]+LT#0ns)-FirstTick);'],
                      values=(0, 0, 99), change=TimeValueTests.array_tags)
        memory = e.memory
        memory.write('SpeedSetpoint', 99)
        self.fault(e, 'outside bounds')
        memory.write('SpeedSetpoint', 1)
        self.fault(e, 'Unknown.*Packet')
        memory.write('SpeedSetpoint', 0)
        e.step()
        self.assertEqual(self.read(e, 'Dest'), 0)
        memory.write('Packet.Ticks[0]', 5)
        memory.write('SpeedSetpoint', 2)
        e.step()
        self.assertEqual(self.read(e, 'Dest'), 4)

    def test_nested_fal_cancels_omitted_cells_through_aliases_and_rolls_back(self):
        def fields(root):
            self.target(root)
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue.find('Element[@Index="[1]"]'))
            E.SubElement(tags, 'Tag', Name='QueueAlias', TagType='Alias', AliasFor='Queue')

        e = self.make([
            'FAL(Ctl,?,?,ALL,Target[Ctl.POS],(Queue[Ctl.POS]+LT#1ns)-QueueAlias[Ctl.POS]);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], source='TIME32', file=True, change=fields)
        e.memory.write('SpeedSetpoint', 0)
        self.fault(e, 'zero')
        e.memory.write('SpeedSetpoint', 1)
        e.step()
        self.assertEqual(self.read(e, 'Target'), [1, 1, 1, 1, 99])
        self.assertEqual(self.read(e, 'Queue'), [2, None, 6, 8, 99])
        self.assertTrue(e.memory.read('Ctl.DN'))

    def test_nested_fal_writes_exact_results_around_an_omitted_element(self):
        def fields(root):
            self.target(root, 'TIME')
            queue = root.find('./Controller/Tags/Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue.find('Element[@Index="[1]"]'))

        e = self.make([
            'FAL(Ctl,?,?,ALL,Target[Ctl.POS],-(Queue[Ctl.POS]+LT#1ns)-LT#999ns);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], source='TIME32', file=True, change=fields)
        e.memory.write('SpeedSetpoint', 0)
        self.fault(e, 'zero')
        e.memory.write('SpeedSetpoint', 1)
        e.step()
        self.assertEqual(self.read(e, 'Target'), [-3, None, -7, -9, 99])
        self.assertTrue(e.memory.read('Ctl.DN'))

    def test_mixed_duration_addition_and_date_arithmetic_results(self):
        for source,other,dest in itertools.product(DURATIONS,repeat=3):
            e=self.make(['CPT(Dest,Source+Mask);'],source=source,other=other,dest=dest,values=(1000//time_values.ns_per_tick(source),2000//time_values.ns_per_tick(other),0))
            e.step();self.assertEqual(self.read(e,'Dest'),3000//time_values.ns_per_tick(dest))
        for date,duration,dest in itertools.product(DATES,DURATIONS,DATES):
            for expression,sign in [('Source+Mask',1),('Mask+Source',1),('Source-Mask',-1)]:
                e=self.make([f'CPT(Dest,{expression});'],source=date,other=duration,dest=dest,values=(STAMP//time_values.ns_per_tick(date),1000//time_values.ns_per_tick(duration),0))
                e.step();self.assertEqual(self.read(e,'Dest'),(STAMP+sign*1000)//time_values.ns_per_tick(dest))
        for source,other,dest in itertools.product(DATES,DATES,DURATIONS):
            e=self.make(['CPT(Dest,Source-Mask);'],source=source,other=other,dest=dest,values=((STAMP+2000)//time_values.ns_per_tick(source),STAMP//time_values.ns_per_tick(other),0))
            e.step();self.assertEqual(self.read(e,'Dest'),2000//time_values.ns_per_tick(dest))

    def test_cpt_interprets_legacy_lint_sources_as_nanosecond_timestamps(self):
        for expression, source, other, dest, values, expected in (
            ('(Source+LT#1ns)+LT#999ns', 'LINT', 'DINT', 'DT', (STAMP, 0, 99), STAMP // 1000 + 1),
            ('T#1us+Source', 'LINT', 'DINT', 'LDT', (STAMP, 0, 99), STAMP + 1000),
            ('Source-Mask', 'DT', 'LINT', 'LTIME', (STAMP // 1000, STAMP + 1, 99), -1),
            ('Source-Mask', 'LINT', 'LINT', 'LTIME', (STAMP, STAMP - 1, 99), 1),
            ('Source', 'LINT', 'DINT', 'LDT', (STAMP, 0, 99), STAMP),
            ('Source-Mask', 'LINT', 'LINT', 'LINT', (-5, 1, 99), -6),
        ):
            with self.subTest(expression=expression, source=source, dest=dest):
                e = self.make([f'CPT(Dest,{expression});'], source=source, other=other,
                              dest=dest, values=values)
                e.step()
                self.assertEqual(self.read(e, 'Dest'), expected)

    def test_cpt_needs_a_valid_legacy_timestamp_even_for_same_cell_subtraction(self):
        e = self.make(['XIC(StartPB)CPT(Dest,Source-Source);'],
                      source='LINT', dest='LTIME', values=(0, 0, 99))
        memory = e.memory
        memory.values['source'] = None
        e.step()
        self.assertEqual(self.read(e, 'Dest'), 99)
        memory.write('StartPB', True)
        self.fault(e, 'Unknown.*Source')
        memory.write('Source', time_values.BOUNDS['LDT'][1] + 1)
        self.fault(e, 'LDT requires exact ticks')
        memory.write('Source', STAMP)
        e.step()
        self.assertEqual(self.read(e, 'Dest'), 0)

        for expression, other in (('Source+Mask', 'LINT'), ('Source+Mask', 'DINT'), ('Source+1L', 'LINT')):
            with self.subTest(expression=expression, other=other):
                e = self.make([f'AFI()CPT(Dest,{expression});'], source='LINT', other=other, dest='LDT',
                              values=(STAMP, 0, 0), checked=False)
                self.assertTrue(e.blockers)

    def test_fal_legacy_timestamp_faults_restore_earlier_writes_and_control(self):
        def fields(root):
            self.target(root, 'DT')
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue.find('Element[@Index="[1]"]'))
            E.SubElement(tags, 'Tag', Name='LegacyStamps', TagType='Alias', AliasFor='Queue')

        e = self.make([
            'FAL(Ctl,?,?,ALL,Target[Ctl.POS],LegacyStamps[Ctl.POS]+T#1us);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], source='LINT', file=True, queue=(STAMP, STAMP + 1000, STAMP + 2000, STAMP + 3000, 99),
            change=fields)
        memory = e.memory
        memory.write('SpeedSetpoint', 4)
        self.fault(e, 'Unknown.*LegacyStamps')
        for bad, reason in ((-1, 'LDT requires exact ticks'), (STAMP + 1, 'fractional ticks')):
            memory.write('Queue[1]', bad)
            self.fault(e, reason)
        memory.write('Queue[1]', STAMP + 1000)
        memory.write('SpeedSetpoint', 0)
        self.fault(e, 'zero')
        self.assertEqual(self.read(e, 'Target'), [None, None, None, None, 99])
        self.assertFalse(memory.read('Ctl.DN'))
        memory.write('SpeedSetpoint', 4)
        e.step()
        self.assertEqual(self.read(e, 'Target'), [STAMP // 1000 + index for index in range(1, 5)] + [99])
        self.assertTrue(memory.read('Ctl.DN'))

    def test_cpt_writes_exact_legacy_timestamp_results_and_checks_the_calendar(self):
        for expression, source, value, expected in (
            ('Source', 'DT', STAMP // 1000, STAMP),
            ('Source+LT#1ns', 'DT', STAMP // 1000, STAMP + 1),
            ('(Source-T#1us)+LT#1ns', 'LINT', STAMP, STAMP - 999),
            ('LDT#1970-01-01-00:00:00.000_000_001+LT#1ns', 'DINT', 0, 2),
            ('Source-1L', 'LINT', -5, -6),
        ):
            with self.subTest(expression=expression):
                e = self.make([f'CPT(Dest,{expression});'], source=source, dest='LINT', values=(value, 0, 99))
                e.step()
                self.assertEqual(self.read(e, 'Dest'), expected)

        for expression, value in (('Source+LT#1ns', time_values.BOUNDS['LDT'][1]), ('Source-LT#1ns', 0)):
            with self.subTest(expression=expression, value=value):
                e = self.make([f'CPT(Dest,{expression});'], source='LDT', dest='LINT', values=(value, 0, 99))
                self.fault(e, 'LDT requires exact ticks')

        for expression in ('LT#1ns+T#1us', 'Source-DT#1970-01-01-00:00:00'):
            with self.subTest(expression=expression):
                e = self.make([f'AFI()CPT(Dest,{expression});'], source='DT', dest='LINT', checked=False,
                              values=(0, 0, 99))
                self.assertTrue(e.blockers)

    def test_cpt_carries_omitted_timestamp_to_lint_only_when_the_calendar_is_guaranteed(self):
        for offset, safe in ((999, True), (1000, False)):
            with self.subTest(offset=offset):
                e = self.make([f'CPT(Dest,Source+LT#{offset}ns);'], source='DT', dest='LINT',
                              values=(0, 0, 99))
                e.memory.values['source'] = None
                if safe:
                    e.step()
                    self.assertIsNone(e.memory.values['dest'])
                else:
                    self.fault(e, 'Unknown.*Source')
                e.memory.write('Source', STAMP // 1000)
                e.step()
                self.assertEqual(self.read(e, 'Dest'), STAMP + offset)

    def test_fal_writes_lint_timestamps_including_omissions_and_keeps_guard_cells(self):
        def fields(root):
            self.target(root, 'LINT')
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue.find('Element[@Index="[1]"]'))
            E.SubElement(tags, 'Tag', Name='LegacyTarget', TagType='Alias', AliasFor='Target')

        e = self.make([
            'FAL(Ctl,?,?,ALL,LegacyTarget[Ctl.POS],Queue[Ctl.POS]+LT#1ns);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], source='DT', file=True, queue=(STAMP // 1000, STAMP // 1000 + 1, STAMP // 1000 + 2,
                                        STAMP // 1000 + 3, 99), change=fields)
        memory = e.memory
        memory.write('SpeedSetpoint', 0)
        self.fault(e, 'zero')
        self.assertFalse(memory.read('Ctl.DN'))
        memory.write('SpeedSetpoint', 4)
        e.step()
        self.assertEqual(self.read(e, 'Target'), [STAMP + 1, None, STAMP + 2001, STAMP + 3001, 99])
        self.assertTrue(memory.read('Ctl.DN'))

    def test_constants_unary_signs_exact_intermediates_and_nanosecond_dates(self):
        for dest,expression,want in [('LDT','DT#2026-01-01-00:00:00.000_001+LT#1ns',STAMP+1),
                ('LDT','LT#1ns+DT#2026-01-01-00:00:00.000_001',STAMP+1),
                ('LTIME','LDT#2026-01-01-00:00:00.000_001_001-DT#2026-01-01-00:00:00.000_001',1),
                ('LTIME','-(T#1us-LT#1ns)',-999),('LTIME','+(LT#-1ns)',-1),
                ('TIME','LT#1ns+LT#999ns',1),('LTIME','T#0s-T#1us',-1000)]:
            e=self.make([f'CPT(Dest,{expression});'],dest=dest);e.step();self.assertEqual(self.read(e,'Dest'),want,expression)

    def test_same_omitted_timestamp_has_zero_elapsed_time_in_cpt_cmp_and_st(self):
        e = self.make(['CPT(Dest,Source-Source);', 'CMP((Source-Source)=T32#0us)OTE(RunLatch);'],
                      source='LDT', dest='TIME32', values=(STAMP, 1, 99))
        e.memory.values['source'] = None
        e.step()
        self.assertEqual(self.read(e, 'Dest'), 0)
        self.assertTrue(e.memory.read('RunLatch'))

        def st(root):
            routine = root.find('./Controller/Programs/Program/Routines/Routine')
            routine.set('Type', 'ST')
            routine.remove(routine.find('RLLContent'))
            E.SubElement(E.SubElement(routine, 'STContent'), 'Line', Number='0').text = 'Dest:=Source-Source;'

        e = self.make([], source='DT', dest='TIME', values=(STAMP // 1000, 1, 99), change=st)
        e.memory.values['source'] = None
        e.step()
        self.assertEqual(self.read(e, 'Dest'), 0)
        self.assertIsNone(e.memory.values['source'])

    def test_fal_and_fsc_use_current_cell_identity_with_omitted_dates(self):
        def fields(root):
            self.target(root, 'TIME32')
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue[0])
            E.SubElement(tags, 'Tag', Name='StampView', TagType='Alias', AliasFor='Queue')

        for logic, result in (
            ('FAL(Ctl,?,?,ALL,Target[Ctl.POS],Queue[Ctl.POS]-StampView[Ctl.POS]);', 'DN'),
            ('FSC(Ctl,?,?,ALL,(Queue[Ctl.POS]-StampView[Ctl.POS])=T32#0us);', 'FD'),
        ):
            with self.subTest(result=result):
                e = self.make([logic], source='LDT', file=True, change=fields)
                e.step()
                self.assertTrue(e.memory.read('Ctl.' + result))
                self.assertEqual(self.read(e, 'Queue'), [None, 4, 6, 8, 99])
                if result == 'DN':
                    self.assertEqual(self.read(e, 'Target'), [0, 0, 0, 0, 99])
                else:
                    self.assertEqual(e.memory.read('Ctl.POS'), 0)

    def test_invalid_families_operators_numeric_strings_shapes_permissions_and_profiles(self):
        for expression in ('DT#1970-01-01-00:00:00+DT#1970-01-01-00:00:00','T#1us-DT#1970-01-01-00:00:00',
                '-DT#1970-01-01-00:00:00','Source*Mask','Source/Mask','Source MOD Mask','Source**Mask',
                'Source AND Mask','Source+1','Source+1UL','ABS(Source)','Word','StartPB'):
            self.assertTrue(self.make([f'AFI()CPT(Dest,{expression});'],checked=False).blockers,expression)
        self.assertTrue(self.make(['AFI()CPT(Dest,Source);'],dest='DINT',checked=False).blockers)
        self.assertTrue(self.make(['AFI()CPT(Dest,Source);'],source='LDT',dest='LTIME',values=(STAMP,1,0),checked=False).blockers)
        def constant(root):root.find('./Controller/Tags/Tag[@Name="Dest"]').set('Constant','true')
        self.assertTrue(self.make(['AFI()CPT(Dest,Source);'],change=constant,checked=False).blockers)
        for key,value in [('ProcessorType','1756-L75'),('MajorRev','34')]:
            self.assertTrue(self.make(['AFI()CPT(Dest,Source);'],change=lambda root:root.find('Controller').set(key,value),checked=False).blockers)

    def test_fractional_destination_ticks_are_atomic_and_false_paths_skip_values(self):
        e=self.make(['XIC(StartPB)CPT(Dest,Source+LT#0ns);'],dest='TIME')
        e.memory.values['source']=None;e.step();e.memory.write('StartPB',True);self.fault(e,'Unknown')
        e.memory.write('Source',1001);self.fault(e,'discard');e.memory.write('Source',1000);e.step();self.assertEqual(self.read(e,'Dest'),1)
        e=self.make(['CPT(Dest,Source);'],source='LDT',dest='DT',values=(STAMP+1,0,0));self.fault(e,'discard')
        e.memory.write('Source',STAMP);e.step();self.assertEqual(self.read(e,'Dest'),STAMP//1000)

    def test_destination_and_canonical_intermediate_ranges_rollback_then_repair(self):
        e=self.make(['CPT(Dest,Source+T#1us);'],source='TIME32',other='TIME32',dest='TIME32',values=(2147483647,0,0))
        self.fault(e,'range|requires');e.memory.write('Source',0);e.step();self.assertEqual(self.read(e,'Dest'),1)
        for dest,expression in [('LDT','LDT#2250-12-31-23:59:59.999_999_999+LT#1ns'),
                ('LDT','DT#1970-01-01-00:00:00-LT#1ns'),
                ('LTIME','LT#31d_12h_59m_59s_999ms_999us_999ns+LT#1ns'),
                ('LTIME','DT#2250-01-01-00:00:00-DT#1970-01-01-00:00:00'),
                ('LTIME','(LT#31d_12h_59m_59s_999ms_999us_999ns+LT#1ns)-LT#1ns')]:
            e=self.make([f'CPT(Dest,{expression});'],dest=dest);self.fault(e,'range|requires')

    def test_elapsed_conditions_use_arithmetic_and_eager_string_operands(self):
        e=self.make(['CMP(((Source-Mask)>T#2us)&&(Word>OtherWord))OTE(RunLatch);'],source='LDT',other='DT',values=(STAMP+2001,STAMP//1000,0))
        e.step();self.assertTrue(e.memory.read('RunLatch'));e.memory.write('Source',STAMP+2000);e.step();self.assertFalse(e.memory.read('RunLatch'))
        e.memory.values['word']['DATA'][0]=None;self.fault(e,'unknown active')

    def test_cmp_same_omitted_time_cell_and_tick_constraints_are_determinate(self):
        from test_time_values import TimeValueTests

        e = self.make([
            'XIC(StartPB)CMP((FirstTick=Packet.Ticks[SpeedSetpoint])&&(Source<>LT#1ns))OTE(RunLatch);',
            'CPT(DisplayedPartCount,100/SpeedCommand);',
        ], source='TIME32', values=(0, 0, 0), change=TimeValueTests.array_tags)
        m = e.memory
        m.values['source'] = None
        m.write('SpeedCommand', 1)
        m.write('SpeedSetpoint', 99)
        e.step()
        self.assertFalse(m.read('RunLatch'))
        m.write('StartPB', True)
        self.fault(e, 'outside bounds')
        m.write('SpeedSetpoint', 1)
        self.fault(e, 'Unknown')
        m.write('SpeedSetpoint', 0)
        m.write('SpeedCommand', 0)
        self.fault(e, 'zero')
        m.write('SpeedCommand', 1)
        e.step()
        self.assertTrue(m.read('RunLatch'))
        self.assertEqual(m.read('Packet')['Ticks'], [None, None, 9])

    def test_cmp_reads_both_boolean_branches_and_rejects_indeterminate_time_relations(self):
        e = self.make(['CMP((Source=LT#1ns)&&PartSensor)OTE(RunLatch);'],
                      source='TIME32', values=(0, 0, 0))
        m = e.memory
        m.values['source'] = None
        m.values['partsensor'] = None
        self.fault(e, 'Unknown.*PartSensor')
        m.write('PartSensor', True)
        e.step()
        self.assertFalse(m.read('RunLatch'))

        e = self.make(['CMP((Source+LT#1ns)<T#0us)OTE(RunLatch);'],
                      source='TIME32', values=(0, 0, 0))
        e.memory.values['source'] = None
        self.fault(e, 'Unknown.*Source')

    def test_fsc_resolves_alias_identity_on_an_omitted_timestamp(self):
        def fields(root):
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue[0])
            E.SubElement(tags, 'Tag', Name='StampView', TagType='Alias', AliasFor='Queue')

        e = self.make(['FSC(Ctl,?,?,ALL,Queue[Ctl.POS]=StampView[Ctl.POS]);'],
                      source='LDT', file=True, change=fields)
        e.step()
        self.assertTrue(e.memory.read('Ctl.FD'))
        self.assertEqual(e.memory.read('Ctl.POS'), 0)
        self.assertEqual(self.read(e, 'Queue'), [None, 4, 6, 8, 99])

    def test_st_single_time_relation_uses_omitted_range_then_exact_known_ticks(self):
        def st(root):
            routine = root.find('./Controller/Programs/Program/Routines/Routine')
            routine.set('Type', 'ST')
            routine.remove(routine.find('RLLContent'))
            E.SubElement(E.SubElement(routine, 'STContent'), 'Line', Number='0').text = (
                'RunLatch:=Source<LT#1h; MotorRunning:=Source<>LT#1ns;'
            )

        e = self.make([], source='TIME32', values=(0, 0, 0), change=st)
        e.memory.values['source'] = None
        e.step()
        self.assertTrue(e.memory.read('RunLatch'))
        self.assertTrue(e.memory.read('MotorRunning'))
        e.memory.write('Source', 2147483647)
        e.step()
        self.assertTrue(e.memory.read('RunLatch'))
        self.assertTrue(e.memory.read('MotorRunning'))

    def test_selected_alias_outputs_preserve_unknown_siblings_and_live_indices(self):
        def arrays(root):
            tags=root.find('./Controller/Tags')
            for name in ('Source','Dest'):
                tag=tags.find(f'Tag[@Name="{name}"]');tag.set('Dimensions','3');tag.remove(tag.find('Data'))
                array=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Array',DataType='LTIME',Dimensions='3')
                for index,value in ([(1,1001)] if name=='Source' else [(0,101),(2,999)]):E.SubElement(array,'Element',Index=f'[{index}]',Value=str(value))
            tag=E.SubElement(tags,'Tag',Name='SourceIndex',DataType='DINT',TagType='Base');E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value='99')
            E.SubElement(tags,'Tag',Name='Selected',DataType='LTIME',TagType='Alias',AliasFor='Dest[SpeedCommand]')
        e=self.make(['XIC(StartPB)CPT(Selected,Source[SourceIndex]+LT#1ns);'],change=arrays)
        e.memory.write('SpeedCommand',99);e.step();e.memory.write('StartPB',True);self.fault(e,'outside bounds')
        e.memory.write('SpeedCommand',1);e.memory.write('SourceIndex',0);self.fault(e,'Unknown')
        e.memory.write('SourceIndex',1);e.step();self.assertEqual(self.read(e,'Dest'),[101,1002,999]);self.assertIsNone(e.memory.values['source'][0])

    def test_fal_all_types_all_modes_add_temporal_values_without_repeating_cells(self):
        for dtype,mode in itertools.product(time_values.TYPES,('ALL','1','INC')):
            e=self.make([f'XIC(StartPB)FAL(Ctl,?,?,{mode},Queue[Ctl.POS],Queue[Ctl.POS]+T#1us);'],source=dtype,file=True)
            e.memory.write('StartPB',True);e.step()
            if mode=='1':
                e.memory.write('StartPB',False)
                for _ in range(3):e.step()
            elif mode=='INC':
                prior=self.read(e,'Queue');e.step();self.assertEqual(self.read(e,'Queue'),prior)
                for _ in range(3):e.memory.write('StartPB',False);e.step();e.memory.write('StartPB',True);e.step()
            delta=1 if time_values.ns_per_tick(dtype)==1000 else 1000
            self.assertEqual(self.read(e,'Queue'),[v+delta for v in (2,4,6,8)]+[99]);self.assertTrue(e.memory.read('Ctl.DN'))

    @staticmethod
    def target(root,dtype='LTIME'):
        tag=E.SubElement(root.find('./Controller/Tags'),'Tag',Name='Target',DataType=dtype,TagType='Base',Dimensions='5')
        array=E.SubElement(E.SubElement(tag,'Data',Format='Decorated'),'Array',DataType=dtype,Dimensions='5');E.SubElement(array,'Element',Index='[4]',Value='99')

    def test_fal_mixed_precision_establishes_unknown_targets_and_rejects_lost_ticks(self):
        e=self.make(['FAL(Ctl,?,?,ALL,Target[Ctl.POS],Queue[Ctl.POS]+LT#1ns);'],source='TIME',file=True,change=self.target)
        e.step();self.assertEqual(self.read(e,'Target'),[2001,4001,6001,8001,99])
        e=self.make(['FAL(Ctl,?,?,ALL,Target[Ctl.POS],Queue[Ctl.POS]+LT#0ns);'],source='LTIME',file=True,queue=(2000,4001,6000,8000,99),change=lambda root:self.target(root,'TIME'))
        self.fault(e,'discard');self.assertEqual(self.read(e,'Target'),[None,None,None,None,99]);self.assertFalse(e.memory.read('Ctl.ER'))
        e.memory.write('Queue[1]',4000);e.step();self.assertEqual(self.read(e,'Target'),[2,4,6,8,99])

    def test_numeric_and_inc_fal_precision_retry_preserves_prior_committed_prefix(self):
        for mode in ('1','INC'):
            e=self.make([f'XIC(StartPB)FAL(Ctl,?,?,{mode},Target[Ctl.POS],Queue[Ctl.POS]+LT#0ns);'],file=True,queue=(2000,4001,6000,8000,99),change=lambda root:self.target(root,'TIME'))
            e.memory.write('StartPB',True);e.step()
            e.memory.write('StartPB',False)
            if mode=='INC':e.step();e.memory.write('StartPB',True)
            self.fault(e,'discard');self.assertEqual(self.read(e,'Target')[:2],[2,None]);self.assertEqual(e.memory.read('Ctl.POS'),0);self.assertFalse(e.memory.read('Ctl.ER'))
            e.memory.write('Queue[1]',4000);e.step();self.assertEqual(self.read(e,'Target')[:2],[2,4]);self.assertEqual(e.memory.read('Ctl.POS'),1)

    def test_mid_file_range_and_unknown_failures_restore_prefix_and_control(self):
        e=self.make(['FAL(Ctl,?,?,ALL,Queue[Ctl.POS],Queue[Ctl.POS]-T#3us);'],source='DT',file=True,queue=(4,2,6,8,99))
        self.fault(e,'range|requires');e.memory.write('Queue[1]',4);e.step();self.assertEqual(self.read(e,'Queue'),[1,1,3,5,99])
        e=self.make(['FAL(Ctl,?,?,ALL,Queue[Ctl.POS],Queue[Ctl.POS]+LT#1ns);'],file=True)
        e.memory.values['queue'][1]=None;self.fault(e,'Unknown');e.memory.write('Queue[1]',4);e.step();self.assertEqual(self.read(e,'Queue'),[3,5,7,9,99])

    def test_fsc_elapsed_arithmetic_all_modes_match_and_resume(self):
        for mode in ('ALL','1','INC'):
            e=self.make([f'XIC(StartPB)FSC(Ctl,?,?,{mode},((Queue[Ctl.POS]-LDT#1970-01-01-00:00:00)>T#0us)&&(Codes[Ctl.POS]=Word));'],source='LDT',file=True)
            e.memory.write('StartPB',True);e.step()
            if mode=='1':e.memory.write('StartPB',False);e.step()
            elif mode=='INC':e.memory.write('StartPB',False);e.step();e.memory.write('StartPB',True);e.step()
            self.assertTrue(e.memory.read('Ctl.FD'));self.assertEqual(e.memory.read('Ctl.POS'),1);e.memory.write('Ctl.IN',False);e.memory.write_string('Word','D')
            if mode=='INC':e.memory.write('StartPB',False);e.step();e.memory.write('StartPB',True)
            e.step()
            if mode=='1':e.step()
            elif mode=='INC':e.memory.write('StartPB',False);e.step();e.memory.write('StartPB',True);e.step()
            self.assertTrue(e.memory.read('Ctl.DN'));self.assertEqual(e.memory.read('Ctl.POS'),3)

    def test_fal_timestamp_outputs_feed_elapsed_fsc_with_separate_controls(self):
        from test_control_operations import control_data
        def fields(root):
            self.target(root,'LDT');tag=E.SubElement(root.find('./Controller/Tags'),'Tag',Name='FindCtl',DataType='CONTROL',TagType='Base')
            control_data(E.SubElement(tag,'Data',Format='Decorated'),4)
        for mode in ('ALL','1','INC'):
            e=self.make([f'XIC(StartPB)FAL(Ctl,?,?,{mode},Target[Ctl.POS],Queue[Ctl.POS]+LT#1ns);',
                         f'XIC(StopPB)FSC(FindCtl,?,?,{mode},((Target[FindCtl.POS]-Queue[FindCtl.POS])=LT#1ns)&&(Codes[FindCtl.POS]=Word));'],source='DT',file=True,change=fields)
            e.memory.write('StartPB',True);e.step()
            if mode=='1':
                e.memory.write('StartPB',False)
                for _ in range(3):e.step()
            elif mode=='INC':
                for _ in range(3):e.memory.write('StartPB',False);e.step();e.memory.write('StartPB',True);e.step()
            self.assertEqual(self.read(e,'Target'),[2001,4001,6001,8001,99]);e.memory.write('StopPB',True);e.step()
            if mode=='1':e.memory.write('StopPB',False);e.step()
            elif mode=='INC':e.memory.write('StopPB',False);e.step();e.memory.write('StopPB',True);e.step()
            self.assertTrue(e.memory.read('FindCtl.FD'));self.assertEqual(e.memory.read('FindCtl.POS'),1)

    def test_warm_aoi_temporal_arrays_and_late_fault_restore_canonical_progress(self):
        import test_aoi_files as aois
        h=aois.AOIFileTests();h.setUp();self.addCleanup(h.doCleanups)
        def fields(root):
            for tag in root.findall('./Controller/Tags/Tag'):
                if tag.get('Name') not in ('InputA','InputB','OutputA','OutputB'):continue
                tag.set('DataType','LDT');array=tag.find('./Data/Array');array.set('DataType','LDT')
                if tag.get('Name').startswith('Input'):
                    for element in array:element.set('Value',str((int(element.get('Index')[1:-1])+1)*1000))
            aoi=root.find('.//AddOnInstructionDefinition')
            for param in aoi.findall('./Parameters/Parameter'):
                if param.get('Name') in ('Input','Output'):param.set('DataType','LDT')
            scratch=aoi.find('./LocalTags/LocalTag[@Name="Scratch"]');scratch.set('DataType','LDT')
            for text in aoi.findall('.//Rung/Text'):
                text.text=text.text.replace('Input[Calc.POS]*Gain+Bias','Input[Calc.POS]+LT#1ns').replace('Input[LocalCalc.POS]+Bias','Input[LocalCalc.POS]+LT#2ns').replace('Input[Find.POS]>=Threshold','Input[Find.POS]>LDT#1970-01-01-00:00:00')
                if 'CPT(Total,' in text.text:text.text='NOP();'
        e=h.checked(fields,kind='1');e.memory.write('Transform',True);e.memory.write('Search',True);e.step();self.assertEqual(self.read(e,'OutputA')[0],1001);self.assertEqual(self.read(e,'DriverA.Scratch')[0],1002)
        e.memory.write('Transform',False);e.memory.write('Search',False);e.memory.write('FaultDivisor',0);self.fault(e,'zero');e.memory.write('FaultDivisor',1);e.step();self.assertEqual(self.read(e,'OutputA')[:2],[1001,2001])

    def test_generic_cache_scopes_and_public_example_precision_recovery_report(self):
        with self.assertRaises(ModelError):Expression('T#1us+LT#1ns')
        with self.assertRaises(ModelError):Expression('T#1us+LT#1ns',structured=True)
        e=Engine(Project(Path(__file__).resolve().parents[1]/'samples/WideExpressionLab.L5X'));self.assertEqual(e.blockers,[]);e.step()
        e.memory.write('TemporalMathEnabled',True);self.fault(e,'outside bounds');e.memory.write('TemporalMathIndex',1);e.step()
        for name,want in {'Elapsed':1,'Next':STAMP+1,'Total':2001,'Negative':-1,'Selected':[101,2001,999]}.items():self.assertEqual(self.read(e,'TemporalMath'+name),want,name)
        self.assertTrue(e.memory.read('TemporalMathMatch'));e.memory.write('TemporalMathCoarseEnabled',True);self.fault(e,'discard')
        e.memory.write('TemporalHighDuration',1000);e.step();self.assertEqual(self.read(e,'TemporalMathCoarse'),2);self.assertFalse(e.memory.read('TemporalMathMatch'))
        e.memory.write('TemporalMathLateDivisor',0);self.fault(e,'zero');e.memory.write('TemporalMathLateDivisor',1);e.step()
        report=e.report()['temporal_expressions'];self.assertEqual(report['consumers'],['CPT','CMP','FAL','FSC']);self.assertFalse(report['native_runtime_parity'])


    def test_cmp_resolves_arithmetic_ranges_precision_and_shared_omitted_cells(self):
        for expression, source, expected in (
            ('(Source+LT#1ns)>Source', 'TIME32', True),
            ('(Source+LT#1ns)>Source', 'DT', True),
            ('(Source+LT#1ns)<Source', 'TIME32', False),
            ('(Source+LT#1ns)>LT#-1h', 'TIME32', True),
            ('(Source+LT#1ns)=T#0us', 'TIME32', False),
            ('(Source+LT#1ns)<>T#0us', 'TIME32', True),
            ('(Source+Mask+LT#2h)>T#0us', 'TIME32', True),
            ('(Source+LT#1ns)=LT#1ns', 'TIME32', None),
            ('(Source+LT#1ns)>Source', 'LTIME', None),
            ('(Source+Mask)>T#0us', 'TIME32', None),
        ):
            with self.subTest(expression=expression, source=source):
                e = self.make([f'CMP({expression})OTE(RunLatch);'], source=source, other='TIME32',
                              values=(0, 0, 0))
                e.memory.values['source'] = None
                e.memory.values['mask'] = None
                if expected is None:
                    self.fault(e, 'Unknown.*Source')
                else:
                    e.step()
                    self.assertEqual(e.memory.read('RunLatch'), expected)

    def test_cmp_uses_legacy_lint_timestamps_when_a_time_operand_selects_the_profile(self):
        for expression, other, values, expected in (
            ('Source>Mask', 'DT', (STAMP + 1, STAMP // 1000, 0), True),
            ('Mask<Source', 'DT', (STAMP + 1, STAMP // 1000, 0), True),
            ('Source=Mask', 'DT', (STAMP + 1, STAMP // 1000, 0), False),
            ('(Source-Mask)=LT#1ns', 'LINT', (STAMP + 1, STAMP, 0), True),
            ('(Source+LT#1ns)>LDT#2026-01-01-00:00:00.000_001_000',
             'DINT', (STAMP, 0, 0), True),
            ('Source<Mask', 'LINT', (-5, -1, 0), True),
        ):
            with self.subTest(expression=expression, other=other):
                e = self.make([f'CMP({expression})OTE(RunLatch);'], source='LINT', other=other,
                              values=values)
                e.step()
                self.assertEqual(e.memory.read('RunLatch'), expected)

    def test_cmp_omission_inference_requires_known_calendar_valid_raw_lint(self):
        for expression, can_infer in (('Source<>Mask', True), ('(Source-Mask)<>T#0us', False)):
            with self.subTest(expression=expression):
                e = self.make([f'CMP({expression})OTE(RunLatch);'],
                              source='LINT', other='DT', values=(STAMP + 1, 0, 0))
                memory = e.memory
                memory.values['mask'] = None
                if can_infer:
                    e.step()
                    self.assertTrue(memory.read('RunLatch'))
                else:
                    # DT could be far enough from the known LINT to overflow a duration.
                    self.fault(e, 'Unknown.*Mask')
                memory.write('Mask', STAMP // 1000)
                memory.values['source'] = None
                self.fault(e, 'Unknown.*Source')
                memory.write('Source', -1)
                self.fault(e, 'LDT requires exact ticks')
                memory.write('Source', STAMP + 1)
                e.step()
                self.assertTrue(memory.read('RunLatch'))

    def test_fsc_legacy_timestamps_find_first_match_after_retry(self):
        def fields(root):
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue.find('Element[@Index="[1]"]'))
            E.SubElement(tags, 'Tag', Name='LegacyQueue', TagType='Alias', AliasFor='Queue')

        e = self.make([
            'XIC(StartPB)FSC(Ctl,?,?,ALL,LegacyQueue[Ctl.POS]>DT#2026-01-01-00:00:00.000_001);',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], source='LINT', file=True, queue=(STAMP, STAMP + 1, STAMP + 2, STAMP + 3, 99),
            change=fields)
        memory = e.memory
        memory.write('SpeedSetpoint', 4)
        e.step()
        self.assertFalse(memory.read('Ctl.FD'))
        memory.write('StartPB', True)
        self.fault(e, 'Unknown.*LegacyQueue')
        memory.write('Queue[1]', -1)
        self.fault(e, 'LDT requires exact ticks')
        memory.write('Queue[1]', STAMP + 1)
        memory.write('SpeedSetpoint', 0)
        self.fault(e, 'zero')
        self.assertFalse(memory.read('Ctl.FD'))
        memory.write('SpeedSetpoint', 4)
        e.step()
        self.assertEqual(memory.read('Ctl.POS'), 1)
        self.assertTrue(memory.read('Ctl.FD'))

    def test_cmp_with_omitted_arithmetic_validates_both_live_operands(self):
        from test_time_values import TimeValueTests

        e = self.make(['XIC(StartPB)CMP((Source+LT#1ns)<>Packet.Ticks[SpeedSetpoint])OTE(RunLatch);'],
                      source='TIME32', values=(0, 0, 0), change=TimeValueTests.array_tags)
        memory = e.memory
        memory.values['source'] = None
        memory.write('SpeedSetpoint', 99)
        e.step()
        memory.write('StartPB', True)
        self.fault(e, 'outside bounds')
        memory.values['speedsetpoint'] = None
        self.fault(e, 'Unknown.*SpeedSetpoint')
        memory.write('SpeedSetpoint', 2)
        e.step()
        self.assertTrue(memory.read('RunLatch'))

    def test_fsc_finds_first_match_using_arithmetic_on_an_omitted_cell(self):
        def fields(root):
            tags = root.find('./Controller/Tags')
            queue = tags.find('Tag[@Name="Queue"]/Data/Array')
            queue.remove(queue.find('Element[@Index="[1]"]'))
            E.SubElement(tags, 'Tag', Name='QueueView', TagType='Alias', AliasFor='Queue')

        e = self.make([
            'FSC(Ctl,?,?,ALL,((Queue[Ctl.POS]+LT#1ns)>QueueView[Ctl.POS])&&(Codes[Ctl.POS]=Word));',
            'CPT(SpeedCommand,100/SpeedSetpoint);',
        ], source='TIME32', file=True, change=fields)
        e.memory.write('SpeedSetpoint', 0)
        self.fault(e, 'zero')
        self.assertFalse(e.memory.read('Ctl.FD'))
        e.memory.write('SpeedSetpoint', 4)
        e.step()
        self.assertTrue(e.memory.read('Ctl.FD'))
        self.assertEqual(e.memory.read('Ctl.POS'), 1)
        self.assertEqual(self.read(e, 'Queue'), [2, None, 6, 8, 99])


if __name__=='__main__':unittest.main()
