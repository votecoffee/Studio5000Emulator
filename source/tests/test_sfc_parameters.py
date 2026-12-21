"""Exercise SFC SbrRet through saved charts and cross-language callers."""

import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from logixlab.model import ModelError, Project
from logixlab.runtime import Engine


SAMPLE = Path(__file__).resolve().parents[1] / 'samples' / 'SFCParameterLab.L5X'
CHART = 'MainProgram/BatchChart'
RLL_CALL = 'XIC(ExecuteCall)JSR(BatchChart,2,Increment,FinishRequest,BatchTotal,BatchDone);'


class SFCParameterTests(unittest.TestCase):
    def lab(self, edit=None, *, mode='project', selected=''):
        path = SAMPLE
        if edit is not None:
            root = ET.parse(SAMPLE)
            program = root.find('./Controller/Programs/Program')
            edit(program, program.find('./Routines/Routine[@Name="BatchChart"]/SFCContent'))
            path = Path(self.enterContext(tempfile.TemporaryDirectory())) / SAMPLE.name
            root.write(path, encoding='utf-8', xml_declaration=True)
        return Engine(Project(path), mode, selected)

    def test_fbd_passes_live_inputs_and_receives_scan_results(self):
        engine = self.lab()
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        self.assertEqual(memory.read('Program:MainProgram.StepAmount'), 0)
        self.assertEqual(memory.read('BatchTotal'), 0)
        for enabled, increment, finish, total, done, transferred in (
                (True, 3, False, 3, False, 3),
                (False, 100, False, 3, False, 3),
                (True, 5, False, 8, False, 5),
                (True, 7, True, 8, True, 7),
                (True, 9, False, 8, True, 9)):
            with self.subTest(increment=increment):
                memory.write('ExecuteCall', enabled)
                memory.write('Increment', increment)
                memory.write('FinishRequest', finish)
                engine.step(10)
                self.assertEqual(memory.read('BatchTotal'), total)
                self.assertIs(memory.read('BatchDone'), done)
                self.assertEqual(memory.read('Program:MainProgram.StepAmount'), transferred)
                samples = [row for row in engine.trace if row.get('detail') == 'SBR/RET']
                self.assertEqual(len(samples), int(enabled))
                if enabled:
                    self.assertEqual([pin['value'] for pin in samples[0]['input_samples']], [increment, finish])
                    self.assertEqual([pin['value'] for pin in samples[0]['return_samples']], [total, done])

    def test_ladder_and_st_calls_use_the_same_chart_boundary(self):
        for kind in ('RLL', 'ST'):
            def edit(program, _):
                main = program.find('./Routines/Routine[@Name="MainRoutine"]')
                main.set('Type', kind)
                main.remove(main.find('FBDContent'))
                if kind == 'RLL':
                    rung = ET.SubElement(ET.SubElement(main, 'RLLContent'), 'Rung', Number='0', Type='N')
                    ET.SubElement(rung, 'Text').text = RLL_CALL
                else:
                    line = ET.SubElement(ET.SubElement(main, 'STContent'), 'Line', Number='0')
                    line.text = ('IF ExecuteCall THEN '
                                 'JSR(BatchChart,2,Increment,FinishRequest,BatchTotal,BatchDone); END_IF;')
            with self.subTest(kind=kind):
                engine = self.lab(edit)
                self.assertEqual(engine.blockers, [])
                engine.step(10)
                self.assertEqual(engine.memory.read('BatchTotal'), 3)
                engine.memory.write('FinishRequest', True)
                engine.step(10)
                self.assertTrue(engine.memory.read('BatchDone'))

    def test_paused_invocation_returns_retained_result(self):
        def edit(program, _):
            main = program.find('./Routines/Routine[@Name="MainRoutine"]')
            main.set('Type', 'ST')
            main.remove(main.find('FBDContent'))
            line = ET.SubElement(ET.SubElement(main, 'STContent'), 'Line', Number='0')
            line.text = ('IF FinishRequest THEN SFP(BatchChart,1); END_IF; '
                         'JSR(BatchChart,2,Increment,FinishRequest,BatchTotal,BatchDone);')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        engine.step(10)
        memory.write('FinishRequest', True)
        memory.write('Increment', 7)
        memory.write('BatchTotal', 42)
        engine.step(10)
        self.assertTrue(engine.sequential_charts.is_paused(engine.project.routines[CHART.lower()]))
        self.assertFalse(memory.read('BatchDone'))
        self.assertEqual(memory.read('BatchTotal'), 3)
        self.assertEqual(memory.read('Program:MainProgram.StepAmount'), 7)

    def test_static_multi_index_formal_keeps_its_comma(self):
        def edit(program, chart):
            tag = ET.SubElement(program.find('Tags'), 'Tag', Name='Matrix', DataType='DINT',
                                TagType='Base', Dimensions='2,2')
            array = ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                                  'Array', DataType='DINT', Dimensions='2,2')
            ET.SubElement(array, 'Element', Index='[0,1]', Value='0')
            chart.find('SbrRet').set('In', 'Matrix[0,1], FinishStep')
            chart.find('./Step/Action/Body/STContent/Line').text = 'Count := Count + Matrix[0,1];'
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        engine.step(10)
        self.assertEqual(engine.memory.read('BatchTotal'), 3)

    @staticmethod
    def indexed_parameters(program, chart):
        tags = program.find('Tags')
        slot = ET.SubElement(tags, 'Tag', Name='Slot', DataType='DINT', TagType='Base')
        ET.SubElement(ET.SubElement(slot, 'Data', Format='Decorated'),
                      'DataValue', DataType='DINT', Value='0')
        for name, dimensions, cells in (
            ('InputMatrix', '2,2', (('[0,0]', '11'), ('[0,1]', '12'), ('[1,0]', '13'), ('[1,1]', '14'))),
            ('ChartResults', '2', (('[0]', '20'), ('[1]', '21'))),
            ('CallerResults', '2', (('[0]', '40'), ('[1]', '41'))),
        ):
            tag = ET.SubElement(tags, 'Tag', Name=name, DataType='DINT',
                                TagType='Base', Dimensions=dimensions)
            array = ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                                  'Array', DataType='DINT', Dimensions=dimensions)
            for index, value in cells:
                ET.SubElement(array, 'Element', Index=index, Value=value)

        program.find('./Routines/Routine[@Name="MainRoutine"]//JSR').set('Ret', 'CallerResults[Slot] BatchDone')
        chart.find('SbrRet').attrib.update(In='InputMatrix[Slot, 1], FinishStep',
                                           Ret='ChartResults[Slot], Complete.X')
        chart.find('./Step/Action/Body/STContent/Line').text = (
            'Count := InputMatrix[Slot, 1]; Slot := 1 - Slot; ChartResults[Slot] := Count * 10; '
            'IF Increment < 0 THEN Slot := 2; END_IF;'
        )

    def test_indexed_chart_inputs_and_returns_follow_their_transfer_boundaries(self):
        engine = self.lab(self.indexed_parameters)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        prefix = 'Program:MainProgram.'
        for entered, exited, increment, expected in ((0, 1, 3, 30), (1, 0, 5, 50)):
            with self.subTest(entered=entered):
                memory.write('Increment', increment)
                engine.step(10)
                self.assertEqual(memory.read(prefix + 'Slot'), exited)
                self.assertEqual(memory.read(prefix + f'InputMatrix[{entered},1]'), increment)
                self.assertEqual(memory.read(prefix + f'ChartResults[{exited}]'), expected)
                self.assertEqual(memory.read(prefix + f'CallerResults[{entered}]'), expected)
                samples = next(row for row in engine.trace if row.get('detail') == 'SBR/RET')
                self.assertEqual(samples['input_samples'][0], {
                    'address': prefix + f'InputMatrix[{entered}][1]', 'type': 'DINT', 'value': increment,
                })
                self.assertEqual(samples['return_samples'][0], {
                    'address': prefix + f'ChartResults[{exited}]', 'type': 'DINT', 'value': expected,
                })
        self.assertEqual(memory.read(prefix + 'InputMatrix'), [[11, 3], [13, 5]])
        self.assertEqual(memory.read(prefix + 'CallerResults'), [30, 50])

    def test_skipped_call_ignores_live_indices_and_late_bad_index_rolls_back_the_chart(self):
        engine = self.lab(self.indexed_parameters)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        prefix = 'Program:MainProgram.'
        memory.write(prefix + 'Slot', 2)
        memory.write('ExecuteCall', False)
        engine.step(10)
        self.assertEqual(memory.read(prefix + 'InputMatrix'), [[11, 12], [13, 14]])
        self.assertFalse(any(row.get('detail') == 'SBR/RET' for row in engine.trace))
        memory.write(prefix + 'Slot', 0)
        memory.write('ExecuteCall', True)
        memory.write('Increment', -1)
        before = engine.sequential_charts.positions.copy()
        with self.assertRaisesRegex(ModelError, 'Array index outside bounds'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 1)
        self.assertEqual(memory.read(prefix + 'Slot'), 0)
        self.assertEqual(memory.read(prefix + 'InputMatrix'), [[11, 12], [13, 14]])
        self.assertEqual(memory.read(prefix + 'ChartResults'), [20, 21])
        self.assertEqual(memory.read(prefix + 'CallerResults'), [40, 41])
        self.assertEqual(engine.sequential_charts.positions, before)
        self.assertEqual(engine.calls.stack, [])
        memory.write('Increment', 5)
        engine.step(10)
        self.assertEqual(memory.read(prefix + 'CallerResults'), [50, 41])

    def test_indexed_chart_inputs_reject_overlap_at_the_selected_addresses(self):
        def edit(program, chart):
            self.indexed_parameters(program, chart)
            program.find('./Routines/Routine[@Name="MainRoutine"]//JSR').set('In', 'Increment 9 FinishRequest')
            chart.find('SbrRet').set('In', 'InputMatrix[Slot,1], InputMatrix[0,1], FinishStep')

        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        prefix = 'Program:MainProgram.'
        with self.assertRaisesRegex(ModelError, 'Overlapping parameter destinations'):
            engine.step(10)
        self.assertEqual(memory.read(prefix + 'InputMatrix'), [[11, 12], [13, 14]])
        memory.write(prefix + 'Slot', 1)
        engine.step(10)
        self.assertEqual(memory.read(prefix + 'InputMatrix'), [[11, 9], [13, 3]])

    def test_invalid_parameter_lists_and_signatures_fail_at_load(self):
        cases = (
            ('only one SbrRet', lambda p, c: ET.SubElement(c, 'SbrRet', ID='21', In='', Ret='')),
            ('Duplicate SFC', lambda p, c: c.find('SbrRet').set('ID', '10')),
            ('empty parameter', lambda p, c: c.find('SbrRet').set('In', 'StepAmount,,FinishStep')),
            ('at most 40', lambda p, c: c.find('SbrRet').set('Ret', ','.join(['Count'] * 41))),
            ('type', lambda p, c: c.find('SbrRet').set('In', 'FinishStep,StepAmount')),
            ('counts', lambda p, c: c.find('SbrRet').set('Ret', 'Count')),
            ('writable tag', lambda p, c: c.find('SbrRet').set('In', '5,FinishStep')),
            ('Invalid SFC directed link', lambda p, c: c.find('DirectedLink').set('FromID', '11')),
        )
        for message, edit in cases:
            with self.subTest(message=message):
                engine = self.lab(edit)
                self.assertIn(message, str(engine.blockers))
                self.assertEqual(engine.prescan_count, 0)

    def test_parameterized_chart_harness_needs_a_caller(self):
        engine = self.lab(mode='routine', selected=CHART)
        self.assertIn('Parameterized routine requires a JSR caller', str(engine.blockers))

    def test_unknown_return_rolls_back_chart_and_input_copies(self):
        def edit(program, chart):
            tag = ET.SubElement(program.find('Tags'), 'Tag', Name='UnknownValues',
                                DataType='DINT', TagType='Base', Dimensions='2')
            array = ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'),
                                  'Array', DataType='DINT', Dimensions='2')
            ET.SubElement(array, 'Element', Index='[0]', Value='0')
            chart.find('SbrRet').set('Ret', 'UnknownValues[1], Complete.X')
        engine = self.lab(edit)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('FinishRequest', True)
        with self.assertRaisesRegex(ModelError, 'Unknown'):
            engine.step(10)
        self.assertEqual(engine.scan_count, 0)
        self.assertEqual(memory.read('Program:MainProgram.StepAmount'), 0)
        self.assertFalse(memory.read('Program:MainProgram.FinishStep'))
        self.assertFalse(memory.read('Program:MainProgram.Complete.X'))
        self.assertEqual(engine.sequential_charts.active(engine.project.routines[CHART.lower()]), '0')
        self.assertEqual(engine.trace, [])
