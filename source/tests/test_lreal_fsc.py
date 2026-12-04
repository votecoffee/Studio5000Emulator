"""Floating FSC comparisons, match/inhibit state and transactional progress."""
import math
import unittest

import test_aoi_files as aois
import test_file_bcd as files


class LrealFscTests(unittest.TestCase):
    setUp = files.FileBcdTests.setUp
    engine = files.FileBcdTests.engine
    checked = files.FileBcdTests.checked
    snapshot = staticmethod(files.FileBcdTests.snapshot)
    fault = files.FileBcdTests.fault

    @staticmethod
    def omit_rows(*indices):
        def mutate(root):
            queue = root.find("./Controller/Tags/Tag[@Name='Queue']/Data/Array")
            for index in indices:
                queue.remove(queue.find(f"Element[@Index='[{index}]']"))
        return mutate

    def test_all_passes_definite_misses_and_finds_first_match_in_each_floating_profile(self):
        for dtype, limit in (('SINT', '127.0'), ('USINT', '255.0'), ('SINT', '127.0L')):
            with self.subTest(dtype=dtype, limit=limit):
                e = self.checked([f'FSC(Ctl,?,?,ALL,(Queue[Ctl.POS]>{limit})||(Ctl.POS>=2));'],
                                 source_type=dtype, values=(0, 0, 1, 2, 99), mutate=self.omit_rows(0, 1, 2, 3))
                e.step()
                self.assertEqual(e.memory.read('Ctl.POS'), 2)
                self.assertTrue(e.memory.read('Ctl.FD'))
                self.assertTrue(e.memory.read('Ctl.IN'))
                self.assertFalse(e.memory.read('Ctl.DN'))
                e.memory.write('Ctl.IN', False)
                e.step()
                self.assertEqual(e.memory.read('Ctl.POS'), 3)
                self.assertTrue(e.memory.read('Ctl.DN'))
                self.assertEqual(e.memory.read('Queue')[:4], [None] * 4)

    def test_numeric_false_continuation_keeps_eager_faults_and_cursor(self):
        e = self.checked([
            'XIC(StartPB)FSC(Ctl,?,?,1,(Queue[Ctl.POS]>127.0L)||(Ctl.POS>=1)||(1.0L/Divisor<0));',
        ], source_type='SINT', values=(0, 0, 1, 2, 99), mutate=self.omit_rows(0, 1))
        memory = e.memory
        memory.write('StartPB', True)
        e.step()
        self.assertEqual(memory.read('Ctl.POS'), 0)
        self.assertFalse(memory.read('Ctl.FD'))
        memory.write('StartPB', False)
        memory.write('Divisor', 0)
        self.fault(e, 'divide by zero')
        memory.write('Divisor', 1)
        e.step()
        self.assertEqual(memory.read('Ctl.POS'), 1)
        self.assertTrue(memory.read('Ctl.FD'))

    def test_inc_ambiguous_row_retains_progress_and_pending_edge(self):
        e = self.checked(['XIC(StartPB)FSC(Ctl,?,?,INC,Queue[Ctl.POS]>(127.0L-Ctl.POS));'],
                         source_type='SINT', values=(0, 0, 1, 2, 99), mutate=self.omit_rows(0, 1))
        memory = e.memory
        memory.write('StartPB', True)
        e.step()
        self.assertEqual(memory.read('Ctl.POS'), 0)
        self.assertFalse(memory.read('Ctl.FD'))
        memory.write('StartPB', False)
        e.step()
        memory.write('StartPB', True)
        self.fault(e, 'Unknown.*Queue')
        memory.write('Queue[1]', 127)
        e.step()
        self.assertEqual(memory.read('Ctl.POS'), 1)
        self.assertTrue(memory.read('Ctl.IN'))

    def test_all_rolls_back_instead_of_skipping_a_possible_earlier_match(self):
        e = self.checked(['FSC(Ctl,?,?,ALL,Queue[Ctl.POS]>(127.0L-Ctl.POS));'],
                         source_type='SINT', values=(1, 1, 127, 4, 99), mutate=self.omit_rows(0, 1))
        self.fault(e, 'Unknown.*Queue')
        e.memory.write('Queue[1]', 126)
        e.step()
        self.assertEqual(e.memory.read('Ctl.POS'), 2)
        self.assertTrue(e.memory.read('Ctl.FD'))

    def test_direct_fsc_inequality_matches_nan_and_arithmetic_still_faults(self):
        for dtype in ('REAL', 'LREAL'):
            with self.subTest(dtype=dtype):
                e = self.checked(['DIV(0.0,0.0,Queue[0]);',
                                  'FSC(Ctl,?,?,ALL,Queue[Ctl.POS]<>0.0);'], source_type=dtype)
                e.step()
                self.assertTrue(math.isnan(e.memory.read('Queue[0]')))
                self.assertTrue(e.memory.read('Ctl.FD'))
                self.assertTrue(e.memory.read('Ctl.IN'))
                self.assertEqual(e.memory.read('Ctl.POS'), 0)

                e = self.checked(['DIV(0.0,0.0,Queue[0]);',
                                  'FSC(Ctl,?,?,ALL,(Queue[Ctl.POS]+0.0)<>0.0);'], source_type=dtype)
                self.fault(e, 'Nonfinite')

    def test_floating_fsc_matches_shared_omitted_integer_in_search_order(self):
        for dtype, threshold in (('DINT', '1.0'), ('ULINT', '1.0'), ('LINT', '1.0L')):
            with self.subTest(dtype=dtype):
                e = self.checked([
                    f'FSC(Ctl,?,?,ALL,(Queue[Ctl.POS]=Queue[SpeedCommand])&&(Ctl.POS>={threshold}));',
                ], source_type=dtype, position=1, length=4, mutate=self.omit_rows(1, 2))
                memory = e.memory
                memory.write('SpeedCommand', 2)
                self.fault(e, 'Unknown')
                for position in (1, 2):
                    memory.write('SpeedCommand', position)
                    e.step()
                    self.assertEqual(memory.read('Ctl.POS'), position)
                    self.assertTrue(memory.read('Ctl.FD'))
                    self.assertTrue(memory.read('Ctl.IN'))
                    memory.write('Ctl.IN', False)
                self.assertEqual(memory.read('Queue')[1:3], [None, None])

    def test_strict_shared_float_fsc_is_false_for_omitted_nan_and_finite_values(self):
        for dtype in ('REAL', 'LREAL'):
            with self.subTest(dtype=dtype):
                e = self.checked([
                    'XIC(StartPB)DIV(0,0,Queue[0]);',
                    'XIC(PartSensor)FSC(Ctl,?,?,ALL,Queue[Ctl.POS]<Queue[Ctl.POS]);',
                ], source_type=dtype, length=1, mutate=self.omit_rows(0))
                memory = e.memory
                for value in (None, float('nan'), 1.0):
                    memory.write('PartSensor', False)
                    memory.write('StartPB', False)
                    e.step()
                    if value is not None:
                        if math.isnan(value):
                            memory.write('StartPB', True)
                        else:
                            memory.write('Queue[0]', value)
                    memory.write('PartSensor', True)
                    e.step()
                    self.assertTrue(memory.read('Ctl.DN'))
                    self.assertFalse(memory.read('Ctl.FD'))
                self.assertEqual(memory.read('Queue[0]'), 1.0)

    def test_all_finds_a_binary64_only_difference_and_resumes_after_match(self):
        engine = self.checked(['FSC(Ctl,?,?,ALL,Queue[Ctl.POS]>1.0L);'],
                              source_type='LREAL', values=(1, 1+2**-52, 1, 2, 777))
        engine.step()
        self.assertEqual(engine.memory.read('Ctl.POS'), 1)
        self.assertTrue(engine.memory.read('Ctl.IN'))
        self.assertTrue(engine.memory.read('Ctl.FD'))
        self.assertFalse(engine.memory.read('Ctl.DN'))
        engine.memory.values['queue'][2] = None
        engine.step()
        self.assertEqual(engine.memory.read('Ctl.POS'), 1)
        engine.memory.write('Ctl.IN', False)
        self.fault(engine, 'Unknown')
        engine.memory.write('Queue[2]', 1)
        engine.step()
        self.assertEqual(engine.memory.read('Ctl.POS'), 3)
        self.assertTrue(engine.memory.read('Ctl.DN'))

    def test_lreal_literal_selects_binary64_for_every_relation(self):
        for operator, result in (('=',False),('<>',True),('<',True),('<=',True),('>',False),('>=',False)):
            with self.subTest(operator=operator):
                engine = self.checked([f'FSC(Ctl,?,?,ALL,0.1L-0.1{operator}0);'])
                engine.step()
                self.assertIs(engine.memory.read('Ctl.FD'), result)
                self.assertEqual(engine.memory.read('Ctl.POS'), 0 if result else 3)
        engine = self.checked(['FSC(Ctl,?,?,ALL,9007199254740993L=9007199254740992.0L);'])
        engine.step()
        self.assertTrue(engine.memory.read('Ctl.FD'))

    def test_numeric_search_continues_on_false_and_consumes_both_boolean_operands(self):
        engine = self.checked(['XIC(StartPB)FSC(Ctl,?,?,1,(Queue[Ctl.POS]>=2.5L)||(1.0L/Divisor<0));'],
                              source_type='LREAL', values=(1, 2.5, 3.5, 4, 777))
        engine.memory.write('StartPB', True)
        engine.step()
        self.assertEqual(engine.memory.read('Ctl.POS'), 0)
        engine.memory.write('StartPB', False)
        engine.memory.write('Divisor', 0)
        self.fault(engine, 'divide by zero')
        engine.memory.write('Divisor', 1)
        engine.step()
        self.assertEqual(engine.memory.read('Ctl.POS'), 1)
        self.assertTrue(engine.memory.read('Ctl.IN'))

    def test_incremental_search_requires_an_edge_and_fault_retains_its_progress(self):
        engine = self.checked(['XIC(StartPB)FSC(Ctl,?,?,INC,Queue[Ctl.POS]>=2.5L);'],
                              source_type='LREAL', values=(1, 2.5, 3.5, 4, 777), length=3)
        engine.memory.values['queue'][1] = None
        engine.memory.write('StartPB', True)
        engine.step()
        engine.step()
        self.assertEqual(engine.memory.read('Ctl.POS'), 0)
        engine.memory.write('StartPB', False)
        engine.step()
        engine.memory.write('StartPB', True)
        self.fault(engine, 'Unknown')
        engine.memory.write('Queue[1]', 2.5)
        engine.step()
        self.assertEqual(engine.memory.read('Ctl.POS'), 1)
        self.assertTrue(engine.memory.read('Ctl.IN'))

    def test_warm_aoi_search_restores_independent_controls_on_a_later_fault(self):
        fixture = aois.AOIFileTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        def binary64_search(root):
            for text in root.findall('.//AddOnInstructionDefinition/Routines/Routine/RLLContent/Rung/Text'):
                text.text = text.text.replace('Input[Find.POS]>=Threshold', 'Input[Find.POS]+0.5L>2.25L')
        engine = fixture.checked(binary64_search, kind='ALL')
        engine.step()
        fixture.write(engine, Search=True, FaultDivisor=0)
        self.fault(engine, 'zero')
        fixture.write(engine, FaultDivisor=1)
        engine.step()
        self.assertEqual((engine.memory.read('FindA.POS'), engine.memory.read('FindB.POS')), (0, 1))
        self.assertTrue(engine.memory.read('FindA.FD'))
        self.assertTrue(engine.memory.read('FindB.IN'))

    def test_lreal_type_and_grammar_guards_apply_on_false_rungs(self):
        for expression in ('0.1L', '0.1L>Queue', '0.1L>StartPB', '1e999L>0',
                           'FRD(1)+0.1L>0', '(1.0L AND 1)=1', '16#10000000000000000L>0'):
            with self.subTest(expression=expression):
                self.assertTrue(self.engine([f'AFI()FSC(Ctl,?,?,ALL,{expression});']).blockers)
        for field, value in (('ProcessorType','1756-L75'), ('MajorRev','34')):
            self.assertTrue(self.engine(['AFI()FSC(Ctl,?,?,ALL,0.1L>0);'],
                                        mutate=lambda root: root.find('Controller').set(field,value)).blockers)
