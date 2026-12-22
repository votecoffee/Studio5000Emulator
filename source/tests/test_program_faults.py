"""Clean model fault records never survive an unclassified fault as zeros."""
import base64
import copy
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from unittest.mock import patch
import test_runtime as fixtures
from logixlab.expressions import SubscriptOverflowError
from logixlab.model import ArrayBoundsError, ModelError


def add_fault_dint_array(tags, name, values):
    size = len(values)
    tag = ET.SubElement(tags,'Tag',Name=name,DataType='DINT',Dimensions=str(size),TagType='Base')
    data = ET.SubElement(tag,'Data',Format='Decorated')
    array = ET.SubElement(data,'Array',DataType='DINT',Dimensions=str(size))
    for index,value in enumerate(values):
        ET.SubElement(array,'Element',Index=f'[{index}]',Value=str(value))


def ladder_fault_fixture(root, *, clear=True, handler_tail=None, main_tail=None, destination=False, copy_op=None,
                         fault_code=20):
    controller = root.find('Controller')
    program = controller.find('./Programs/Program')
    program.set('FaultRoutineName','RecoverMove')
    tags = controller.find('Tags')
    arrays = [('LabValues',[12,13]), ('FaultWords',[0]*11)]
    if copy_op:
        arrays.append(('LabCopy',[81,82]))
    for name, values in arrays:
        add_fault_dint_array(tags,name,values)
    scalars = [('LabIndex','DINT','0'), ('CapturedFault','DINT','0'), ('FaultWitness','BOOL','1')]
    if copy_op:
        scalars.append(('CopyLength','DINT','2'))
    for name, dtype, value in scalars:
        tag = ET.SubElement(tags,'Tag',Name=name,DataType=dtype,TagType='Base')
        ET.SubElement(ET.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType=dtype,Value=value)

    def rungs(content, lines):
        content.clear()
        for index, line in enumerate(lines):
            rung = ET.SubElement(content,'Rung',Number=str(index),Type='N')
            ET.SubElement(rung,'Text').text = line

    routines = program.find('Routines')
    if copy_op:
        operands = 'LabValues[0],LabCopy[LabIndex]' if destination else 'LabValues[LabIndex],LabCopy[0]'
        instruction = f'{copy_op}({operands},CopyLength)'
    else:
        instruction = 'MOV(93,LabValues[LabIndex])' if destination else 'MOV(LabValues[LabIndex],SpeedCommand)'
    rungs(routines.find('./Routine/RLLContent'),
          ['XIC(StartPB)'+instruction+'ADD(SpeedCommand,1,SpeedCommand);','MOV(91,SpeedSetpoint);']
          + ([main_tail] if main_tail else []))
    recovery = ET.SubElement(routines,'Routine',Name='RecoverMove',Type='RLL')
    handler = ['OTE(FaultWitness);', 'GSV(Program,THIS,MajorFaultRecord,FaultWords[0]);',
               'MOV(FaultWords[2],CapturedFault);']
    if clear:
        handler.append(f'EQU(CapturedFault,{(fault_code << 16) | 4})CLR(FaultWords[2])'
                       'SSV(Program,MainProgram,MajorFaultRecord,FaultWords[0]);')
    rungs(ET.SubElement(recovery,'RLLContent'),handler+([handler_tail] if handler_tail else []))


def controller_fault_fallback_fixture(root, *, clear_at_program=False, clear_at_controller=True,
                                      program_tail=None, controller_tail=None, main_tail=None,
                                      copy_op=None, destination=False, fault_code=20):
    ladder_fault_fixture(root, clear=clear_at_program, handler_tail=program_tail, main_tail=main_tail,
                         copy_op=copy_op, destination=destination, fault_code=fault_code)
    controller = root.find('Controller')
    program = controller.find('./Programs/Program')
    if clear_at_program is None:
        del program.attrib['FaultRoutineName']
        routines = program.find('Routines')
        routines.remove(routines.find('./Routine[@Name="RecoverMove"]'))
    controller.set('MajorFaultProgram','FaultHandler')
    fault_handler = ET.SubElement(controller.find('Programs'),'Program',Name='FaultHandler',
                                  MainRoutineName='Capture',Disabled='false',Class='Standard')
    tags = ET.SubElement(fault_handler,'Tags')
    for name in ('SeenCode','InputCode','ReturnCode'):
        tag = ET.SubElement(tags,'Tag',Name=name,DataType='DINT',TagType='Base')
        ET.SubElement(ET.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value='0')
    routines = ET.SubElement(fault_handler,'Routines')

    def add(name, lines):
        routine = ET.SubElement(routines,'Routine',Name=name,Type='RLL')
        content = ET.SubElement(routine,'RLLContent')
        for index,line in enumerate(lines):
            rung = ET.SubElement(content,'Rung',Number=str(index),Type='N')
            ET.SubElement(rung,'Text').text = line

    add('Capture',[f'JSR(Report,1,{(fault_code << 16) | 4},SeenCode);'])
    lines = ['SBR(InputCode);','GSV(Program,THIS,MajorFaultRecord,FaultWords[0]);',
             'MOV(FaultWords[2],ReturnCode);']
    if clear_at_controller:
        lines.append('EQU(ReturnCode,InputCode)CLR(FaultWords[2])'
                     'SSV(Program,FaultHandler,MajorFaultRecord,FaultWords[0]);')
    if controller_tail:
        lines.append(controller_tail)
    add('Report',lines+['RET(ReturnCode);'])


def add_jsr_fault_call(root, *, return_destination=False):
    controller = root.find('Controller')
    tags = controller.find('Tags')
    for name,value in (('CallInput','70'),('CallRuns','0')):
        tag = ET.SubElement(tags,'Tag',Name=name,DataType='DINT',TagType='Base')
        ET.SubElement(ET.SubElement(tag,'Data',Format='Decorated'),'DataValue',DataType='DINT',Value=value)
    routines = controller.find('./Programs/Program/Routines')
    args = '9,LabValues[LabIndex]' if return_destination else 'LabValues[LabIndex],SpeedCommand'
    routines.find('./Routine/RLLContent/Rung/Text').text = (
        f'XIC(StartPB)JSR(CallWork,1,{args})ADD(SpeedCommand,1,SpeedCommand);')
    routine = ET.SubElement(routines,'Routine',Name='CallWork',Type='RLL')
    content = ET.SubElement(routine,'RLLContent')
    for index,line in enumerate(('SBR(CallInput);','ADD(CallRuns,1,CallRuns);','RET(CallInput);')):
        rung = ET.SubElement(content,'Rung',Number=str(index),Type='N')
        ET.SubElement(rung,'Text').text = line


def set_fault_instruction(root, instruction):
    text = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent/Rung/Text')
    text.text = f'XIC(StartPB){instruction}ADD(SpeedCommand,1,SpeedCommand);'


def nested_aoi_array_fault_fixture(root, *, clear=True, bad_call_operand=False,
                                   work='MOV(Samples[Index+1],Scaled)', fault_code=20,
                                   handler_tail='MOV(0,LabIndex);'):
    ladder_fault_fixture(root, clear=clear, fault_code=fault_code, handler_tail=handler_tail)
    sample = Path(__file__).resolve().parents[1] / 'samples/AOILab.L5X'
    source = ET.parse(sample).find('Controller')
    controller = root.find('Controller')
    definitions = ET.SubElement(controller,'AddOnInstructionDefinitions')
    for name,text in (
        ('LabScale',f'MOV(73,Result)MOV(88,Samples[0]){work}ADD(Scaled,11,Result);'),
        ('LabWrapper','MOV(7,Result)LabScale(Core,Raw,2.0,Result,Index,Samples)ADD(Result,100,Result);'),
    ):
        definition = source.find(f'./AddOnInstructionDefinitions/AddOnInstructionDefinition[@Name="{name}"]')
        definitions.append(definition)
        parameters = definition.find('Parameters')
        ET.SubElement(parameters,'Parameter',Name='Index',TagType='Base',DataType='DINT',
                      Usage='Input',Required='true',Visible='true')
        ET.SubElement(parameters,'Parameter',Name='Samples',TagType='Base',DataType='DINT',Dimensions='2',
                      Usage='InOut',Required='true',Visible='true')
        definition.find('./Routines/Routine[@Name="Logic"]/RLLContent/Rung/Text').text = text
    controller.find('Tags').append(source.find('./Tags/Tag[@Name="NestedScale"]'))
    raw = 'LabValues[LabIndex]' if bad_call_operand else '2.5'
    set_fault_instruction(root,f'LabWrapper(NestedScale,{raw},SpeedCommand,LabIndex,LabValues)')


def aoi_null_fault_fixture(root, *, clear=True, false_logic=False, work='MOV(Optional[0],Scaled)',
                           false_work='CLR(Optional[0])', handler_tail='MOV(0,LabIndex);',
                           optional_dtype='DINT', record_dtype=None, extra_bindings=(), scalar_bindings=()):
    nested_aoi_array_fault_fixture(root, clear=clear, work=work, fault_code=95, handler_tail=handler_tail)
    bindings = [('Optional', optional_dtype, '0')]
    if record_dtype:
        add_fault_record_array(root, record_dtype)
        bindings.append(('RecordData', record_dtype, 'LabRecords'))
    bind_nested_aoi_inouts(root, *bindings, *extra_bindings, scalars=scalar_bindings)
    definitions = root.findall('./Controller/AddOnInstructionDefinitions/AddOnInstructionDefinition')
    for definition in definitions:
        definition.find('./Parameters/Parameter[@Name="Optional"]').set('CanBeNull', 'true')
    if false_logic:
        wrapper = next(definition for definition in definitions if definition.get('Name') == 'LabWrapper')
        set_aoi_false_routine(wrapper, f'MOV(7,Result){false_work}MOV(100,Result);')


def switch_aoi_nullable_record_fixture(root, dtype, work, *, optional_dtype=None,
                                       actual='LabRecords', extra_bindings=()):
    aoi_null_fault_fixture(root, work='MOV(1,Scaled)', false_logic=True, false_work=work,
                           optional_dtype=optional_dtype or dtype, record_dtype=dtype,
                           handler_tail=None, extra_bindings=extra_bindings)
    switch_aoi_call_binding(root, actual, 'LabRecords', *(tag for _, _, tag in extra_bindings))


def switch_aoi_call_binding(root, actual, *other_tags):
    content = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent')
    content.clear()
    arguments = ','.join(('{}', *other_tags))
    call = f'AFI()LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,{arguments});'
    lines = ('XIC(StartPB)JMP(NullCall);', call.format(actual), 'JMP(EndCalls);',
             'LBL(NullCall)' + call.format('0'), 'LBL(EndCalls)MOV(91,SpeedSetpoint);')
    for index, text in enumerate(lines):
        rung = ET.SubElement(content, 'Rung', Number=str(index), Type='N')
        ET.SubElement(rung, 'Text').text = text


def switch_aoi_nullable_queue_fixture(root, work, value=33):
    add_fault_dint_array(root.find('./Controller/Tags'), 'LabDest', [value, 99])
    switch_aoi_nullable_record_fixture(root, 'CONTROL', work, optional_dtype='DINT', actual='LabDest')


def switch_aoi_nullable_file_fixture(root, work):
    from logixlab.control_operations import default

    switch_aoi_nullable_queue_fixture(root, work)
    record = root.find('./Controller/Tags/Tag[@Name="LabRecords"]/Data/Array/Element[@Index="[0]"]/Structure')
    for member, value in (default() | dict(LEN=2)).items():
        record.find(f'DataValueMember[@Name="{member}"]').set('Value', str(int(value)))


def switch_aoi_nullable_clock_fixture(root, work, words):
    add_fault_dint_array(root.find('./Controller/Tags'), 'LabClockWords', words)
    switch_aoi_nullable_record_fixture(root, 'CONTROL', work, optional_dtype='DINT', actual='LabClockWords')


def aoi_clock_then_null_read_fixture(root, words, *, prescan=False):
    add_fault_dint_array(root.find('./Controller/Tags'), 'LabClockWords', words)
    work = 'SSV(WallClockTime,,CurrentValue,ClockData[0])GSV(WallClockTime,,CurrentValue,Optional[0])'
    aoi_null_fault_fixture(root, work='MOV(1,Scaled)' if prescan else work,
                           extra_bindings=(('ClockData', 'DINT', 'LabClockWords'),))
    if prescan:
        wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]')
        wrapper.set('ExecutePrescan', 'true')
        routine = ET.SubElement(wrapper.find('Routines'), 'Routine', Name='Prescan', Type='RLL')
        rung = ET.SubElement(ET.SubElement(routine, 'RLLContent'), 'Rung', Number='0', Type='N')
        ET.SubElement(rung, 'Text').text = f'EQU(Index,1){work};'


def minor_subscript_status_fixture(root, *, reporting=True, nested=False):
    controller = root.find('Controller')
    if reporting is not None:
        controller.set('ReportMinorOverflow', str(reporting).lower())
    if nested:
        nested_aoi_array_fault_fixture(root)
    else:
        ladder_fault_fixture(root, handler_tail='CLR(LabIndex);')
        set_fault_instruction(root, 'MOV(LabValues[LabIndex+1],SpeedCommand)')
    main = controller.find('./Programs/Program/Routines/Routine/RLLContent')
    ET.SubElement(ET.SubElement(main, 'Rung', Number='2', Type='N'), 'Text').text = (
        'XIC(S:MINOR)OTE(MotorRunning);')
    handler = controller.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung/Text')
    handler.text = 'XIC(S:MINOR)OTE(FaultWitness);'


def aoi_input_index_fault_fixture(root, *, clear=True):
    nested_aoi_array_fault_fixture(root, clear=clear, work='MOV(13,Scaled)')
    tags = root.find('./Controller/Tags')
    selector = ET.SubElement(tags, 'Tag', Name='LabSelect', TagType='Base', DataType='DINT')
    ET.SubElement(ET.SubElement(selector, 'Data', Format='Decorated'),
                  'DataValue', DataType='DINT', Value='0')
    instance = tags.find('Tag[@Name="NestedScale"]/Data/Structure')
    ET.SubElement(instance, 'DataValueMember', Name='Index', DataType='DINT', Value='0')
    ET.SubElement(instance, 'DataValueMember', Name='Readback', DataType='DINT', Value='55')
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]')
    for name, usage in (('Selected', 'InOut'), ('Readback', 'Input')):
        ET.SubElement(wrapper.find('Parameters'), 'Parameter', Name=name, TagType='Base',
                      DataType='DINT', Usage=usage, Required='true', Visible='true')
    logic = wrapper.find('./Routines/Routine[@Name="Logic"]/RLLContent/Rung/Text')
    logic.text = logic.text.rstrip(';') + 'MOV(Readback,Selected);'
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                               'LabValues[LabSelect],LabValues[NestedScale.Index])')


def set_aoi_false_routine(definition, text):
    definition.set('ExecuteEnableInFalse', 'true')
    routine = ET.SubElement(definition.find('Routines'), 'Routine', Name='EnableInFalse', Type='RLL')
    rung = ET.SubElement(ET.SubElement(routine, 'RLLContent'), 'Rung', Number='0', Type='N')
    ET.SubElement(rung, 'Text').text = text


def aoi_false_body_fault_fixture(root, *, clear=True, nested=False):
    nested_aoi_array_fault_fixture(root, clear=clear)
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]')
    work = 'LabScale(Core,Raw,2.0,Result,Index,Samples)' if nested else 'MOV(Samples[Index+1],Result)'
    set_aoi_false_routine(wrapper, f'OTL(EnableOut)MOV(89,Samples[0]){work}MOV(6,Samples[0]);')
    observed = 88 if nested else 89
    handler = root.find('.//Routine[@Name="RecoverMove"]/RLLContent')
    handler.find('Rung/Text').text = (
        f'EQU(LabValues[0],{observed})XIO(NestedScale.EnableOut)OTE(FaultWitness);')


def aoi_output_index_fault_fixture(root, *, clear=True, authored_false=False):
    nested_aoi_array_fault_fixture(root, clear=clear, work='MOV(13,Scaled)')
    tags = root.find('./Controller/Tags')
    tags.find('Tag[@Name="LabValues"]/Data/Array/Element[@Index="[0]"]').set('Value', '0')
    instance = tags.find('Tag[@Name="NestedScale"]/Data/Structure')
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]')
    parameters = wrapper.find('Parameters')
    output_position = list(parameters).index(parameters.find('Parameter[@Name="Result"]'))
    for name, dtype in (('EarlyBit', 'BOOL'), ('EarlyIndex', 'DINT')):
        parameters.insert(output_position, ET.Element('Parameter', Name=name, TagType='Base',
                          DataType=dtype, Usage='Output', Required='true', Visible='true'))
        ET.SubElement(instance, 'DataValueMember', Name=name, DataType=dtype, Value='0')
        output_position += 1
    logic = wrapper.find('./Routines/Routine[@Name="Logic"]/RLLContent/Rung/Text')
    logic.text = logic.text.replace(');', ')OTU(EarlyBit)MOV(Index,EarlyIndex);')
    if authored_false:
        set_aoi_false_routine(wrapper, 'MOV(88,Samples[0])MOV(124,Result)OTU(EarlyBit)'
                                      'MOV(Index,EarlyIndex)OTL(EnableOut);')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,LabValues[1].0,LabValues[0],'
                               'LabValues[LabValues[0]],LabIndex,LabValues)')
    handler = root.find('.//Routine[@Name="RecoverMove"]/RLLContent')
    handler.find('Rung/Text').text = 'EQU(LabValues[0],88)EQU(LabValues[1],13)OTE(FaultWitness);'
    handler.find('Rung[last()]/Text').text = 'MOV(1,LabIndex)MOV(0,LabValues[0]);'


def aoi_prescan_operand_fault_fixture(root, stage):
    if stage == 'input':
        aoi_input_index_fault_fixture(root)
    elif stage == 'output':
        aoi_output_index_fault_fixture(root)
    else:
        nested_aoi_array_fault_fixture(root, bad_call_operand=stage == 'binding')
    authored = {
        'authored': 'MOV(89,Samples[0])MOV(Samples[Index+1],Result)MOV(61,Result);',
        'authored_nested': 'MOV(89,Samples[0])LabScale(Core,Raw,2.0,Result,Index,Samples)MOV(61,Result);',
        'authored_division': 'MOV(89,Samples[0])DIV(1,Samples[Index],Result);',
    }
    if stage == 'nested' or stage in authored:
        wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]')
        routines = wrapper.find('Routines')
        wrapper.set('ExecutePrescan', 'true')
        if stage == 'nested':
            logic = routines.find('Routine[@Name="Logic"]/RLLContent/Rung/Text')
            logic.text = logic.text.replace('LabScale(Core,Raw,', 'LabScale(Core,Samples[Index+1],')
        prescan = ET.SubElement(routines, 'Routine', Name='Prescan', Type='RLL')
        rung = ET.SubElement(ET.SubElement(prescan, 'RLLContent'), 'Rung', Number='0', Type='N')
        ET.SubElement(rung, 'Text').text = authored.get(stage, 'MOV(61,Result);')
    main = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent')
    ET.SubElement(ET.SubElement(main, 'Rung', Number='2', Type='N'), 'Text').text = 'OTE(FaultWitness);'


def omitted_aoi_binding_fixture(root, stage):
    aoi_prescan_operand_fault_fixture(root, 'input')
    tags = root.find('./Controller/Tags')
    add_fault_dint_array(tags, 'LabSelectors', [0, 0])
    selectors = tags.find('Tag[@Name="LabSelectors"]/Data/Array')
    selectors.remove(selectors.find('Element[@Index="[0]"]'))
    add_fault_dint_array(tags, 'LabOutputs', [91, 92])
    raw = 'LabValues[LabSelectors[0]]' if stage == 'input' else '2.5'
    result = 'LabOutputs[LabSelectors[0]]' if stage == 'output' else 'SpeedCommand'
    selected = 'LabValues[LabSelectors[0]]' if stage == 'inout' else 'LabValues[LabSelect]'
    set_fault_instruction(root, f'LabWrapper(NestedScale,{raw},{result},LabIndex,LabValues,'
                               f'{selected},LabValues[NestedScale.Index])')
    main = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent')
    for index, rung in enumerate(main, 1):
        rung.set('Number', str(index))
    initializer = ET.Element('Rung', Number='0', Type='N')
    ET.SubElement(initializer, 'Text').text = 'XIC(PartSensor)MOV(1,LabSelectors[0]);'
    main.insert(0, initializer)


def omitted_authored_prescan_call_fixture(root, stage):
    aoi_prescan_operand_fault_fixture(root, 'authored_nested')
    tags = root.find('./Controller/Tags')
    tags.find('Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '1')
    add_fault_dint_array(tags, 'LabSelectors', [0, 0])
    selectors = tags.find('Tag[@Name="LabSelectors"]/Data/Array')
    selectors.remove(selectors.find('Element[@Index="[1]"]'))
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]')
    ET.SubElement(wrapper.find('Parameters'), 'Parameter', Name='Selectors', TagType='Base',
                  DataType='DINT', Usage='InOut', Dimensions='2', Required='true', Visible='true')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,LabSelectors)')

    inner = root.find('.//AddOnInstructionDefinition[@Name="LabScale"]')
    inner_logic = inner.find('./Routines/Routine[@Name="Logic"]/RLLContent/Rung/Text')
    inner_logic.text = inner_logic.text.replace('Samples[Index+1]', 'Samples[Index]')
    if stage == 'input':
        ET.SubElement(inner.find('Parameters'), 'Parameter', Name='Readback', TagType='Base',
                      DataType='DINT', Usage='Input', Required='true', Visible='true')
        logic = wrapper.find('./Routines/Routine[@Name="Logic"]/RLLContent/Rung/Text')
        logic.text = logic.text.replace('Index,Samples)', '0,Samples,Samples[1])')
        call = 'LabScale(Core,7.0,2.0,Result,Index,Samples,Samples[Selectors[Core.Index]])'
    else:
        call = 'LabScale(Core,Samples[Selectors[Index]],2.0,Result,Index,Samples)'
    authored = wrapper.find('./Routines/Routine[@Name="Prescan"]/RLLContent/Rung/Text')
    authored.text = f'MOV(89,Samples[0]){call}MOV(61,Result);'


def omitted_authored_prescan_instruction_fixture(root, instruction, *, separate_tail=False):
    omitted_authored_prescan_call_fixture(root, 'binding')
    authored = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/'
                         'Routines/Routine[@Name="Prescan"]/RLLContent')
    first = authored.find('Rung/Text')
    if separate_tail:
        first.text = f'MOV(89,Samples[0]){instruction};'
        rung = ET.SubElement(authored, 'Rung', Number='1', Type='N')
        ET.SubElement(rung, 'Text').text = 'MOV(61,Result);'
    else:
        first.text = f'MOV(89,Samples[0]){instruction}MOV(61,Result);'
    main = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent')
    rung = ET.SubElement(main, 'Rung', Number='3', Type='N')
    ET.SubElement(rung, 'Text').text = 'XIC(PartSensor)MOV(LabValues[LabSelectors[1]],SpeedCommand);'


def omitted_aoi_copy_index_fixture(root, stage):
    aoi_prescan_operand_fault_fixture(root, stage)
    tags = root.find('./Controller/Tags')
    tags.find('Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '1')
    add_fault_dint_array(tags, 'LabSelectors', [0, 0])
    selectors = tags.find('Tag[@Name="LabSelectors"]/Data/Array')
    selectors.remove(selectors.find('Element[@Index="[1]"]'))
    add_fault_dint_array(tags, 'LabOutputs', [91, 92])
    if stage == 'input':
        set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                                   'LabValues[LabSelect],LabValues[LabSelectors[NestedScale.Index]])')
    else:
        set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,LabValues[1].0,LabValues[0],'
                                   'LabOutputs[LabSelectors[LabValues[0]]],LabIndex,LabValues)')
        wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]')
        wrapper.set('ExecutePrescan', 'true')
        routine = ET.SubElement(wrapper.find('Routines'), 'Routine', Name='Prescan', Type='RLL')
        rung = ET.SubElement(ET.SubElement(routine, 'RLLContent'), 'Rung', Number='0', Type='N')
        ET.SubElement(rung, 'Text').text = 'MOV(77,Result)MOV(Index,EarlyIndex);'

    main = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent')
    for index, rung in enumerate(main, 1):
        rung.set('Number', str(index))
    initializer = ET.Element('Rung', Number='0', Type='N')
    ET.SubElement(initializer, 'Text').text = 'XIC(PartSensor)MOV(1,LabSelectors[1]);'
    main.insert(0, initializer)


def add_fault_record_array(root, dtype, name='LabRecords', **initial):
    members = {
        'TIMER':dict(PRE=100,ACC=4,EN=False,TT=False,DN=False),
        'COUNTER':dict(PRE=3,ACC=7,CU=False,CD=False,DN=True,OV=False,UN=False),
        'CONTROL':dict(LEN=9,POS=1,EN=True,EU=True,DN=True,EM=True,ER=True,UL=True,IN=True,FD=True),
    }[dtype] | initial
    tags = root.find('./Controller/Tags')
    tag = ET.SubElement(tags,'Tag',Name=name,DataType=dtype,TagType='Base',Dimensions='2')
    array = ET.SubElement(ET.SubElement(tag,'Data',Format='Decorated'),'Array',DataType=dtype,Dimensions='2')
    for index in range(2):
        obj = ET.SubElement(ET.SubElement(array,'Element',Index=f'[{index}]'),'Structure',DataType=dtype)
        for member,value in members.items():
            data_type = 'BOOL' if type(value) is bool else 'DINT'
            ET.SubElement(obj,'DataValueMember',Name=member,DataType=data_type,Value=str(int(value)))


def omitted_timer_counter_index(root, name):
    ladder_fault_fixture(root, main_tail='OTE(FaultWitness);')
    is_timer = name in ('TON', 'TOF', 'RTO')
    dtype = 'TIMER' if is_timer else 'COUNTER'
    add_fault_record_array(root, dtype, **(dict(EN=True, TT=True) if is_timer else {}))
    controller = root.find('Controller')
    tags = controller.find('Tags')
    add_fault_dint_array(tags, 'LabSelectors', [0, 0])
    selectors = tags.find('Tag[@Name="LabSelectors"]/Data/Array')
    selectors.remove(selectors.find('Element[@Index="[0]"]'))
    ET.SubElement(tags, 'Tag', Name='SelectedRecord', DataType=dtype, TagType='Alias',
                  AliasFor='LabRecords[LabSelectors[0]]')
    rungs = controller.find('./Programs/Program/Routines/Routine/RLLContent')
    rungs.find('Rung[@Number="0"]/Text').text = 'XIC(PartSensor)MOV(1,LabSelectors[0]);'
    rungs.find('Rung[@Number="1"]/Text').text = f'XIC(StartPB){name}(SelectedRecord,?,?);'


def omitted_authored_prescan_record_fixture(root, instruction, dtype, **initial):
    omitted_authored_prescan_instruction_fixture(root, instruction, separate_tail=True)
    add_fault_record_array(root, dtype, **initial)
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters')
    ET.SubElement(wrapper, 'Parameter', Name='Records', TagType='Base', DataType=dtype,
                  Usage='InOut', Dimensions='2', Required='true', Visible='true')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                               'LabSelectors,LabRecords)')


def omitted_authored_prescan_queue_fixture(root, instruction, **control):
    from logixlab.control_operations import default

    omitted_authored_prescan_record_fixture(root, instruction, 'CONTROL', **(default() | control))
    add_fault_dint_array(root.find('./Controller/Tags'), 'LabQueue', [99, 6, 2, 4, 77])
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters')
    ET.SubElement(wrapper, 'Parameter', Name='Window', TagType='Base', DataType='DINT',
                  Usage='InOut', Dimensions='5', Required='true', Visible='true')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                               'LabSelectors,LabRecords,LabQueue)')


def omitted_authored_prescan_bit_diagnostic_fixture(root, instruction):
    omitted_authored_prescan_queue_fixture(root, instruction)
    tags = root.find('./Controller/Tags')
    records = tags.find('Tag[@Name="LabRecords"]/Data/Array')
    for index, settings in enumerate((dict(LEN=4, ER=1, FD=1), dict(LEN=3, POS=1, DN=1))):
        record = records.find(f'Element[@Index="[{index}]"]/Structure')
        for member, value in settings.items():
            record.find(f'DataValueMember[@Name="{member}"]').set('Value', str(value))
    add_fault_dint_array(tags, 'LabOffsets', [-1, -1, 88])
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters')
    ET.SubElement(wrapper, 'Parameter', Name='Offsets', TagType='Base', DataType='DINT',
                  Usage='InOut', Dimensions='3', Required='true', Visible='true')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                               'LabSelectors,LabRecords,LabQueue,LabOffsets)')


def omitted_authored_prescan_statistics_fixture(root, instruction):
    omitted_authored_prescan_queue_fixture(root, instruction, LEN=3)
    tags = root.find('./Controller/Tags')
    tag = ET.SubElement(tags, 'Tag', Name='LabStats', TagType='Base', DataType='REAL', Dimensions='2')
    data = ET.SubElement(tag, 'Data', Format='Decorated')
    array = ET.SubElement(data, 'Array', DataType='REAL', Dimensions='2')
    ET.SubElement(array, 'Element', Index='[0]', Value='11')
    ET.SubElement(array, 'Element', Index='[1]', Value='22')
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters')
    ET.SubElement(wrapper, 'Parameter', Name='Results', TagType='Base', DataType='REAL',
                  Usage='InOut', Dimensions='2', Required='true', Visible='true')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                               'LabSelectors,LabRecords,LabQueue,LabStats)')


def bind_nested_aoi_inouts(root, *arrays, scalars=()):
    controller = root.find('Controller')
    bindings = (*arrays, *scalars)
    array_names = {formal for formal, _, _ in arrays}
    for definition in controller.findall('./AddOnInstructionDefinitions/AddOnInstructionDefinition'):
        for formal, dtype, _ in bindings:
            parameter = ET.SubElement(definition.find('Parameters'), 'Parameter', Name=formal,
                                      TagType='Base', DataType=dtype, Usage='InOut',
                                      Required='true', Visible='true')
            if formal in array_names:
                parameter.set('Dimensions', '2')
    wrapper = controller.find('./AddOnInstructionDefinitions/AddOnInstructionDefinition[@Name="LabWrapper"]')
    logic = wrapper.find('./Routines/Routine[@Name="Logic"]/RLLContent/Rung/Text')
    formals = ','.join(formal for formal, _, _ in bindings)
    actuals = ','.join(actual for _, _, actual in bindings)
    logic.text = logic.text.replace('Index,Samples)', f'Index,Samples,{formals})')
    set_fault_instruction(root, f'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,{actuals})')


def nested_aoi_record_fault_fixture(root, dtype, work, *, fault_code=20,
                                    handler_tail='MOV(0,LabIndex);', **initial):
    nested_aoi_array_fault_fixture(root, work=work, fault_code=fault_code, handler_tail=handler_tail)
    add_fault_record_array(root, dtype, **initial)
    bind_nested_aoi_inouts(root, ('RecordData', dtype, 'LabRecords'))


def nested_aoi_timer_value_fault_fixture(root, opcode, member, *, fault_code=34):
    work = f'XIC(Samples[1].0){opcode}(RecordData[1],?,?)MOV(13,Scaled)'
    correction = 100 if member == 'PRE' else 4
    repair = f'MOV(LabRecords[1].{member},LabIndex)MOV({correction},LabRecords[1].{member});'
    nested_aoi_record_fault_fixture(root, 'TIMER', work, fault_code=fault_code, handler_tail=repair)


def add_bit_diagnostic_tags(root, *, single=False, include_control=True):
    from logixlab.control_operations import default

    if include_control:
        add_fault_record_array(root,'CONTROL',**(default()|dict(LEN=4,ER=True,IN=single)))
    tags = root.find('./Controller/Tags')
    add_fault_dint_array(tags,'LabQueue',[0,0,99])
    add_fault_dint_array(tags,'LabResults',[-1,-1,88])


def switch_aoi_nullable_bit_diagnostic_fixture(root, work, operand='result'):
    from logixlab.control_operations import default

    add_bit_diagnostic_tags(root, include_control=False)
    dtype, actual = {
        'source': ('DINT', 'LabValues'), 'reference': ('DINT', 'LabQueue'),
        'result': ('DINT', 'LabResults'), 'compare_control': ('CONTROL', 'LabRecords'),
        'result_control': ('CONTROL', 'LabRecords'),
    }[operand]
    switch_aoi_nullable_record_fixture(root, 'CONTROL', work, optional_dtype=dtype, actual=actual,
                                      extra_bindings=(('ReferenceData', 'DINT', 'LabQueue'),
                                                      ('ResultData', 'DINT', 'LabResults')))
    records = root.find('./Controller/Tags/Tag[@Name="LabRecords"]/Data/Array')
    for record, length in zip(records, (4, 3)):
        for member, value in (default() | dict(LEN=length)).items():
            record.find(f'Structure/DataValueMember[@Name="{member}"]').set('Value', str(int(value)))


def nested_aoi_bit_diagnostic_fault_fixture(root, work):
    nested_aoi_array_fault_fixture(root, work=work)
    add_bit_diagnostic_tags(root)
    bind_nested_aoi_inouts(root, ('ReferenceData', 'DINT', 'LabQueue'),
                           ('ResultData', 'DINT', 'LabResults'),
                           ('RecordData', 'CONTROL', 'LabRecords'))


def bit_result_slot_fault_fixture(root, name, *, position=0, member=False):
    start, repaired_start = (1, 0) if position else (2, 1)
    ladder_fault_fixture(root, handler_tail=f'MOV({repaired_start},LabIndex);')
    add_bit_diagnostic_tags(root)
    tags = root.find('./Controller/Tags')
    result = 'LabResults'
    if member:
        wrap_fault_array_member(root, result, 'ResultPacket')
        result += '.Slots'
    tags.find('Tag[@Name="LabIndex"]/Data/DataValue').set('Value', str(start))
    tags.find('Tag[@Name="FaultWitness"]/Data/DataValue').set('Value', '0')
    record = tags.find('Tag[@Name="LabRecords"]/Data/Array/Element[@Index="[1]"]/Structure')
    record.find('DataValueMember[@Name="LEN"]').set('Value', '2')
    record.find('DataValueMember[@Name="POS"]').set('Value', str(position))
    for er in tags.findall('Tag[@Name="LabRecords"]/Data/Array/Element/Structure/DataValueMember[@Name="ER"]'):
        er.set('Value', '0')
    error_check = 'XIC(LabRecords[0].ER)EQU(LabResults.Guard,777)' if member else ''
    root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung/Text').text = (
        f'{error_check}EQU({result}[2],88)EQU(LabQueue[0],0)OTE(FaultWitness);')
    set_fault_instruction(root, f'{name}(LabValues[0],LabQueue[0],{result}[LabIndex],'
                               'LabRecords[0],?,?,LabRecords[1],?,?)')


def bit_input_extent_fault_fixture(root, name, operand):
    ladder_fault_fixture(root, handler_tail='MOV(32,LabRecords[0].LEN);')
    add_bit_diagnostic_tags(root)
    tags = root.find('./Controller/Tags')
    source = 'LabValues[LabIndex]' if operand == 'source' else 'LabValues[0]'
    reference = 'LabQueue[LabIndex]' if operand == 'reference' else 'LabQueue[0]'
    tags.find('Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '1' if operand == 'source' else '2')
    tags.find('Tag[@Name="FaultWitness"]/Data/DataValue').set('Value', '0')
    records = tags.find('Tag[@Name="LabRecords"]/Data/Array')
    for index, length in enumerate((33, 3)):
        records.find(f'Element[@Index="[{index}]"]/Structure/DataValueMember[@Name="LEN"]').set('Value', str(length))
    records.find('Element[@Index="[0]"]/Structure/DataValueMember[@Name="ER"]').set('Value', '0')
    root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung/Text').text = (
        'XIC(LabRecords[0].ER)EQU(LabResults[0],-1)EQU(LabResults[1],-1)EQU(LabResults[2],88)'
        'EQU(LabQueue[0],0)EQU(LabQueue[2],99)OTE(FaultWitness);')
    set_fault_instruction(root, f'{name}({source},{reference},LabResults[0],LabRecords[0],?,?,LabRecords[1],?,?)')


def add_array_calculation_tags(root, *, include_control=True):
    from logixlab.control_operations import default

    if include_control:
        add_fault_record_array(root,'CONTROL',**(default()|dict(LEN=3)))
    tags = root.find('./Controller/Tags')
    add_fault_dint_array(tags,'LabQueue',[99,6,2,4,77])
    tag = ET.SubElement(tags,'Tag',Name='LabStats',TagType='Base',DataType='REAL',Dimensions='2')
    array = ET.SubElement(ET.SubElement(tag,'Data',Format='Decorated'),'Array',DataType='REAL',Dimensions='2')
    for index,value in enumerate(('11','22')):
        ET.SubElement(array,'Element',Index=f'[{index}]',Value=value)


def nested_aoi_array_calculation_fixture(root, work, *, window='LabQueue', **fault_options):
    nested_aoi_array_fault_fixture(root, work=work, **fault_options)
    add_array_calculation_tags(root)
    bind_nested_aoi_inouts(root, ('RecordData', 'CONTROL', 'LabRecords'),
                           ('Window', 'DINT', window),
                           ('StatsResult', 'REAL', 'LabStats'))


def switch_aoi_nullable_statistics_fixture(root, work, operand):
    add_array_calculation_tags(root, include_control=False)
    dtype, actual = {'source': ('DINT', 'LabQueue'), 'result': ('REAL', 'LabStats'),
                     'control': ('CONTROL', 'LabRecords')}[operand]
    switch_aoi_nullable_record_fixture(
        root, 'CONTROL', work, optional_dtype=dtype, actual=actual,
        extra_bindings=(('Window', 'DINT', 'LabQueue'), ('StatsResult', 'REAL', 'LabStats')))


def nested_aoi_file_cursor_fault_fixture(root, work, member, *, fault_code=21):
    correction = 3 if member == 'LEN' else 0
    repair = f'MOV(LabRecords[0].{member},FaultWords[3])MOV({correction},LabRecords[0].{member});'
    nested_aoi_array_calculation_fixture(root, work, fault_code=fault_code, handler_tail=repair)
    handler = root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung/Text')
    handler.text = 'XIC(LabRecords[0].ER)OTE(FaultWitness);'


def nested_aoi_queue_unload_fault_fixture(root, work):
    nested_aoi_array_calculation_fixture(root, work)
    record = root.find('./Controller/Tags/Tag[@Name="LabRecords"]/Data/Array/Element[@Index="[0]"]/Structure')
    for field in ('LEN', 'POS'):
        record.find(f'DataValueMember[@Name="{field}"]').set('Value', '2')
    handler = root.find('.//Routine[@Name="RecoverMove"]/RLLContent')
    handler.find('Rung/Text').text = 'XIC(LabRecords[0].ER)OTE(FaultWitness);'
    handler.find('Rung[last()]/Text').text = (
        'MOV(LabQueue[0],FaultWords[3])MOV(LabQueue[1],FaultWords[4])'
        'MOV(LabRecords[0].POS,FaultWords[5])MOV(0,LabIndex);')


def nested_aoi_file_all_fault_fixture(root, work):
    nested_aoi_array_calculation_fixture(root, work)
    root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung[last()]/Text').text = (
        'MOV(LabQueue[0],FaultWords[3])MOV(LabValues[0],FaultWords[4])'
        'MOV(LabRecords[0].POS,FaultWords[5])MOV(2,LabRecords[0].LEN);')


def sort_extent_fault_fixture(root, *, member=False):
    ladder_fault_fixture(root, handler_tail='MOV(1,LabIndex);',
                         main_tail='XIC(PartSensor)RES(LabRecords[0]);' if member else None)
    add_array_calculation_tags(root)
    tags = root.find('./Controller/Tags')
    tags.find('Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '4')
    tags.find('Tag[@Name="FaultWitness"]/Data/DataValue').set('Value', '0')
    root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung/Text').text = (
        'XIC(LabRecords[0].ER)OTE(FaultWitness);')
    table = 'LabQueue'
    if member:
        wrap_fault_array_member(root, table, 'SortPacket')
        table += '.Slots'
    set_fault_instruction(root, f'SRT({table}[LabIndex],0,LabRecords[0],?,?)')


def add_string_recovery_tags(root):
    from test_string_operations import string_data

    tags = root.find('./Controller/Tags')
    for name, texts in (('LabText',['AbC123AbC','XY']), ('LabTextResults',['KEEP','TAIL'])):
        tag = ET.SubElement(tags,'Tag',Name=name,DataType='STRING',TagType='Base',Dimensions='2')
        array = ET.SubElement(ET.SubElement(tag,'Data',Format='Decorated'),'Array',DataType='STRING',Dimensions='2')
        for index, value in enumerate(texts):
            element = ET.SubElement(array,'Element',Index=f'[{index}]')
            data = string_data(element,value).find('ArrayMember')
            if name == 'LabTextResults':
                data.find('Element[@Index="[81]"]').set('Value','33')
                data.remove(data.find('Element[@Index="[20]"]'))
    add_fault_dint_array(tags,'LabPositions',[1,1])
    tag = ET.SubElement(tags,'Tag',Name='LabReals',DataType='REAL',TagType='Base',Dimensions='2')
    array = ET.SubElement(ET.SubElement(tag,'Data',Format='Decorated'),'Array',DataType='REAL',Dimensions='2')
    for index, value in enumerate(('2.5','6.25')):
        ET.SubElement(array,'Element',Index=f'[{index}]',Value=value)


def aoi_string_minor_fixture(root, work, *, false_logic=False, late_error=False, short_result=False,
                             file_search=False):
    extra_bindings = ()
    if file_search:
        initial = dict.fromkeys(('EN', 'EU', 'DN', 'EM', 'ER', 'UL', 'IN', 'FD'), False)
        add_fault_record_array(root, 'CONTROL', LEN=2, POS=0, **initial)
        extra_bindings = (('RecordData', 'CONTROL', 'LabRecords'),)
    nested_aoi_string_fault_fixture(root, work, extra_bindings=extra_bindings)
    controller = root.find('Controller')
    controller.set('ReportMinorOverflow', 'false')
    tag = ET.SubElement(controller.find('Tags'), 'Tag', Name='StringMinorCount',
                        DataType='INT', TagType='Base')
    ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'), 'DataValue',
                  DataType='INT', Value='0')
    source = controller.find('./Tags/Tag[@Name="LabText"]/Data/Array/Element[@Index="[1]"]')
    data = source.find('./Structure/ArrayMember[@Name="DATA"]')
    for index in (2, 3):
        data.remove(data.find(f'Element[@Index="[{index}]"]'))

    if short_result:
        from test_string_operations import string_data

        result = controller.find('./Tags/Tag[@Name="LabTextResults"]')
        array = result.find('Data/Array')
        for item in (result, array, *controller.findall('.//Parameter[@Name="TextResult"]')):
            item.set('DataType', 'STRING_16')
        for cell, text in zip(array, ('KEEP', 'TAIL'), strict=True):
            cell.remove(cell.find('Structure'))
            string_data(cell, text, 16, 'STRING_16')

    if false_logic:
        wrapper = controller.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]')
        set_aoi_false_routine(wrapper, work + ';')

    content = controller.find('./Programs/Program/Routines/Routine/RLLContent')
    lines = ['XIC(S:MINOR)OTE(MotorRunning);', 'GSV(Program,THIS,MinorFaultRecord,FaultWords[0]);',
             'GSV(FaultLog,,MinorEvents,StringMinorCount);']
    if late_error:
        lines.append('XIC(PartSensor)CPT(SpeedCommand,1/LabIndex);')
    for number, text in enumerate(lines, len(content)):
        rung = ET.SubElement(content, 'Rung', Number=str(number), Type='N')
        ET.SubElement(rung, 'Text').text = text


def nested_aoi_string_fault_fixture(root, work, *, optional_dtype=None, extra_bindings=()):
    add_string_recovery_tags(root)
    bindings = (('TextSource', 'STRING', 'LabText'),
                ('TextResult', 'STRING', 'LabTextResults'),
                ('Positions', 'DINT', 'LabPositions'),
                ('RealValues', 'REAL', 'LabReals'), *extra_bindings)
    if optional_dtype:
        aoi_null_fault_fixture(root, work=work, optional_dtype=optional_dtype, extra_bindings=bindings)
    else:
        nested_aoi_array_fault_fixture(root, work=work)
        bind_nested_aoi_inouts(root, *bindings)


def omitted_authored_prescan_string_fixture(root, instruction):
    omitted_authored_prescan_instruction_fixture(root, instruction)
    add_string_recovery_tags(root)
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters')
    for name, dtype in (('TextSource', 'STRING'), ('TextResult', 'STRING'),
                        ('Positions', 'DINT'), ('RealValues', 'REAL')):
        ET.SubElement(wrapper, 'Parameter', Name=name, TagType='Base', DataType=dtype,
                      Usage='InOut', Dimensions='2', Required='true', Visible='true')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                               'LabSelectors,LabText,LabTextResults,LabPositions,LabReals)')


def omitted_authored_prescan_float_predicate_fixture(root, instruction, dtype, *, omit_value=False):
    omitted_authored_prescan_instruction_fixture(root, instruction, separate_tail=True)
    tags = root.find('./Controller/Tags')
    tag = ET.SubElement(tags, 'Tag', Name='LabFloats', DataType=dtype, TagType='Base', Dimensions='2')
    array = ET.SubElement(ET.SubElement(tag, 'Data', Format='Decorated'), 'Array', DataType=dtype, Dimensions='2')
    ET.SubElement(array, 'Element', Index='[0]', Value='2.5')
    if not omit_value:
        ET.SubElement(array, 'Element', Index='[1]', Value='6.25')
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters')
    ET.SubElement(wrapper, 'Parameter', Name='Floats', TagType='Base', DataType=dtype,
                  Usage='InOut', Dimensions='2', Required='true', Visible='true')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                               'LabSelectors,LabFloats)')


def add_system_value_recovery_tags(root):
    tags = root.find('./Controller/Tags')
    add_fault_dint_array(tags,'LabClockWords',[77]*9)
    add_fault_dint_array(tags,'LabSetpoints',[600000,650000])


def nested_aoi_clock_fault_fixture(root, work, words):
    nested_aoi_array_fault_fixture(root, work=work)
    add_fault_dint_array(root.find('./Controller/Tags'), 'LabClockWords', words)
    bind_nested_aoi_inouts(root, ('ClockData', 'DINT', 'LabClockWords'))


def omitted_authored_prescan_clock_fixture(root, instruction, words):
    omitted_authored_prescan_instruction_fixture(root, instruction, separate_tail=True)
    add_fault_dint_array(root.find('./Controller/Tags'), 'LabClockWords', words)
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters')
    ET.SubElement(wrapper, 'Parameter', Name='ClockData', TagType='Base', DataType='DINT',
                  Usage='InOut', Dimensions=str(len(words)), Required='true', Visible='true')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                               'LabSelectors,LabClockWords)')


def add_stateful_recovery_tags(root, mnemonic):
    from test_ladder_alarm import SAMPLE as ALARM_SAMPLE
    from test_ladder_pid import SAMPLE as PID_SAMPLE

    sample,name = {
        'PID':(PID_SAMPLE,'Loop'), 'ALMD':(ALARM_SAMPLE,'MotorAlarm'),
        'ALMA':(ALARM_SAMPLE,'PressureAlarm'),
    }[mnemonic]
    tags = root.find('./Controller/Tags')
    record = ET.parse(sample).find(f'./Controller/Tags/Tag[@Name="{name}"]')
    tags.append(record)
    if mnemonic == 'PID':
        add_fault_dint_array(tags,'LabOutputs',[77,88])
    return record


def nested_aoi_stateful_fault_fixture(root, mnemonic, work):
    nested_aoi_array_fault_fixture(root, work=work)
    record = add_stateful_recovery_tags(root, mnemonic)
    arrays = (('Outputs', 'DINT', 'LabOutputs'),) if mnemonic == 'PID' else ()
    bind_nested_aoi_inouts(root, *arrays, scalars=(('RecordData', record.get('DataType'), record.get('Name')),))


def switch_aoi_nullable_message_fixture(root, *, authored_prescan=False):
    sample = Path(__file__).resolve().parents[1] / 'samples/MessageLab.L5X'
    saved = ET.parse(sample).find('./Controller/Tags')
    tags = root.find('./Controller/Tags')
    for name in ('ReadControl', 'ReadValue', 'VirtualValue'):
        tags.append(saved.find(f'Tag[@Name="{name}"]'))
    aoi_null_fault_fixture(root, work='MSG(Optional)', false_logic=True,
                           false_work='XIC(Index.0)MSG(Optional)', handler_tail=None,
                           optional_dtype='MESSAGE')
    for parameter in root.findall('.//Parameter[@Name="Optional"]'):
        parameter.attrib.pop('Dimensions')
    switch_aoi_call_binding(root, 'ReadControl')
    if authored_prescan:
        wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]')
        wrapper.set('ExecutePrescan', 'true')
        routine = ET.SubElement(wrapper.find('Routines'), 'Routine', Name='Prescan', Type='RLL')
        rung = ET.SubElement(ET.SubElement(routine, 'RLLContent'), 'Rung', Number='0', Type='N')
        ET.SubElement(rung, 'Text').text = 'MSG(Optional);'


def switch_aoi_nullable_stateful_fixture(root, mnemonic, work, *, record_operand=False):
    record = add_stateful_recovery_tags(root, mnemonic)
    name = record.get('Name')
    arrays = (('Outputs', 'DINT', 'LabOutputs'),) if mnemonic == 'PID' else ()
    scalars = () if record_operand else (('RecordData', record.get('DataType'), name),)
    aoi_null_fault_fixture(root, work='MOV(1,Scaled)', false_logic=True, false_work=work, handler_tail=None,
                           optional_dtype=record.get('DataType') if record_operand else 'DINT',
                           extra_bindings=arrays, scalar_bindings=scalars)
    if record_operand:
        for parameter in root.findall('.//Parameter[@Name="Optional"]'):
            parameter.attrib.pop('Dimensions')
    actual = name if record_operand else 'LabOutputs' if mnemonic == 'PID' else 'LabValues'
    switch_aoi_call_binding(root, actual, *(tag for _, _, tag in (*arrays, *scalars)))


def add_fault_pid_array(root):
    add_stateful_recovery_tags(root, 'PID')
    tag = root.find('./Controller/Tags/Tag[@Name="Loop"]')
    tag.set('Dimensions', '2')
    data = tag.find('Data')
    record = data.find('Structure')
    data.remove(record)
    array = ET.SubElement(data, 'Array', DataType='PID', Dimensions='2')
    for index in range(2):
        ET.SubElement(array, 'Element', Index=f'[{index}]').append(copy.deepcopy(record))
    return array


def omitted_authored_prescan_pid_fixture(root, instruction):
    omitted_authored_prescan_instruction_fixture(root, instruction, separate_tail=True)
    records = add_fault_pid_array(root)
    for ctl in records.findall('./Element/Structure/DataValueMember[@Name="CTL"]'):
        ctl.set('Value', '-2147483648')
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters')
    for name, dtype in (('Loops', 'PID'), ('Outputs', 'DINT')):
        ET.SubElement(wrapper, 'Parameter', Name=name, TagType='Base', DataType=dtype,
                      Usage='InOut', Dimensions='2', Required='true', Visible='true')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                               'LabSelectors,Loop,LabOutputs)')


def omitted_authored_prescan_alarm_fixture(root, mnemonic, instruction, *, preset=0):
    omitted_authored_prescan_instruction_fixture(root, instruction, separate_tail=True)
    record = add_stateful_recovery_tags(root, mnemonic)
    parameters = record.find("./Data[@Format='Alarm']/*")
    parameters.set('MinDurationPRE', str(preset))
    if mnemonic == 'ALMD':
        parameters.set('OperAck', 'true')
        parameters.set('UseProgTime', 'true')
        parameters.set('ProgTime', '222222')
    else:
        parameters.set('OperAckAll', 'true')
    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters')
    ET.SubElement(wrapper, 'Parameter', Name='RecordData', TagType='Base', DataType=record.get('DataType'),
                  Usage='InOut', Required='true', Visible='true')
    set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                               f'LabSelectors,{record.get("Name")})')


def configure_for_recovery(root, *lines):
    tags = root.find('./Controller/Tags')
    add_fault_dint_array(tags,'LoopIndex',[77,88])
    add_fault_dint_array(tags,'LoopBounds',[1,2])
    content = root.find('./Controller/Programs/Program/Routines/Routine[@Name="Reporting"]/RLLContent')
    content.clear()
    for index,line in enumerate(lines):
        rung = ET.SubElement(content,'Rung',Number=str(index),Type='N')
        ET.SubElement(rung,'Text').text = line


def wrap_fault_array_member(root, name, schema):
    controller = root.find('Controller')
    tags = controller.find('Tags')
    tag = tags.find(f'Tag[@Name="{name}"]')
    dimension = tag.attrib.pop('Dimensions')
    datatype = ET.SubElement(controller.find('DataTypes'), 'DataType', Name=schema,
                             Family='NoFamily', Class='User')
    members = ET.SubElement(datatype, 'Members')
    ET.SubElement(members, 'Member', Name='Slots', DataType='DINT', Dimension=dimension)
    ET.SubElement(members, 'Member', Name='Guard', DataType='DINT', Dimension='0')
    tag.set('DataType', schema)
    data = tag.find('Data')
    array = data.find('Array')
    data.remove(array)
    record = ET.SubElement(data, 'Structure', DataType=schema)
    array.tag = 'ArrayMember'
    array.set('Name', 'Slots')
    record.append(array)
    ET.SubElement(record, 'DataValueMember', Name='Guard', DataType='DINT', Value='777')


def add_fault_queue_start(root, *, member):
    tags = root.find('./Controller/Tags')
    add_fault_dint_array(tags, 'LabQueue', [31, 47, 99])
    target = 'LabQueue'
    if member:
        wrap_fault_array_member(root, 'LabQueue', 'QueuePacket')
        target += '.Slots'
    tags.find('Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '1')
    ET.SubElement(tags, 'Tag', Name='QueueStart', DataType='DINT', TagType='Alias',
                  AliasFor=f'{target}[LabIndex]')


def queue_load_slot_fixture(root, name, *, member=False):
    ladder_fault_fixture(root, handler_tail='CLR(LabRecords[0].POS)MOV(66,LabValues[0]);')
    add_fault_record_array(root, 'CONTROL', LEN=4, POS=1, ER=False)
    add_fault_queue_start(root, member=member)
    root.find('.//Tag[@Name="FaultWitness"]/Data/DataValue').set('Value', '0')
    root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung/Text').text = (
        'XIC(LabRecords[0].ER)OTE(FaultWitness);')
    set_fault_instruction(root, f'{name}(LabValues[0],QueueStart,LabRecords[0],?,?)')


def member_extent_fault_fixture(root, name, position):
    shift = name in ('BSL', 'BSR')
    length, repaired_length = (65, 4) if shift else (3, 2)
    ladder_fault_fixture(root, handler_tail=f'MOV({repaired_length},LabRecords[0].LEN);')
    add_fault_record_array(root, 'CONTROL', LEN=length, POS=position, ER=False)
    add_fault_queue_start(root, member=True)
    root.find('.//Tag[@Name="FaultWitness"]/Data/DataValue').set('Value', '0')
    root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung/Text').text = (
        'XIC(LabRecords[0].ER)OTE(FaultWitness);')
    operands = 'QueueStart,LabRecords[0],LabValues[0].0,?' if shift else 'QueueStart,LabValues[0],LabRecords[0],?,?'
    set_fault_instruction(root, f'{name}({operands})')


def sql_row_fault_fixture(root, *, member):
    ladder_fault_fixture(root, handler_tail='CLR(LabIndex)MOV(66,LabValues[1]);')
    add_fault_record_array(root, 'CONTROL', LEN=4, POS=1, ER=False)
    add_fault_queue_start(root, member=member)
    root.find('.//Tag[@Name="FaultWitness"]/Data/DataValue').set('Value', '0')
    root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung/Text').text = (
        'XIC(LabRecords[0].ER)OTE(FaultWitness);')
    set_fault_instruction(root, 'SQL(QueueStart,LabValues[LabIndex+1],LabRecords[0],?,?)')


def sequencer_read_rows_fixture(root):
    ladder_fault_fixture(root)
    add_fault_record_array(root, 'CONTROL', LEN=4, POS=1, ER=False)
    add_fault_queue_start(root, member=True)
    set_fault_instruction(root, 'SQO(QueueStart,255,LabValues[LabIndex],LabRecords[0],?,?)')
    content = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent')
    ET.SubElement(ET.SubElement(content, 'Rung', Number='2', Type='N'), 'Text').text = (
        'XIC(StartPB)SQI(QueueStart,255,LabValues[LabIndex],LabRecords[1],?,?)OTE(FaultWitness);')


def ladder_fault_load(*, controller_fallback=False, call_fault=None, instruction=None,
                      record_type=None, record_members=None, queue_values=None, **options):
    root = ET.parse(fixtures.SAMPLE).getroot()
    root.set('TargetName','LadderFaultLab')
    root.find('Controller').set('Name','LadderFaultLab')
    build = controller_fault_fallback_fixture if controller_fallback else ladder_fault_fixture
    build(root, **options)
    if record_type is not None:
        add_fault_record_array(root,record_type,**(record_members or {}))
    if queue_values is not None:
        add_fault_dint_array(root.find('./Controller/Tags'),'LabQueue',queue_values)
    if call_fault is not None:
        add_jsr_fault_call(root, return_destination=call_fault=='return')
    if instruction is not None:
        set_fault_instruction(root, instruction)
    return {'name':'LadderProgramFault.L5X', 'content':base64.b64encode(ET.tostring(root)).decode()}


class ProgramFaultTests(unittest.TestCase):
    setUp=fixtures.RuntimeTests.setUp
    engine=fixtures.RuntimeTests.engine

    def test_normal_status_needs_real_owner_clean_whole_project_and_idle_untested_source(self):
        engine=self.engine(['NOP();'],mutate=lambda root:root.find('./Controller/Programs/Program').set('TestEdits','false'))
        args=dict(source_sha256=engine.project.sha256,task_owner=7,idle=True)
        self.assertEqual(engine.program_status_attributes('MainProgram',**args),{1:bytes(2)})
        for update in ({'task_owner':None},{'task_owner':0},{'task_owner':True},{'task_owner':65536},
                       {'idle':False},{'source_sha256':'a'*64}):
            self.assertEqual(engine.program_status_attributes('MainProgram',**{**args,**update}),{})
        engine.fault='unknown';engine.fault=''
        self.assertEqual(engine.program_status_attributes('MainProgram',**args),{})

    def test_clean_model_records_are_44_bytes_and_reads_do_not_scan(self):
        engine=self.engine(['NOP();']);digest=engine.project.sha256
        self.assertEqual(engine.program_fault_attributes('MAINPROGRAM',source_sha256=digest),{20:bytes(44),21:bytes(44)})
        self.assertEqual(engine.scan_count,0)
        engine.step();self.assertEqual(engine.program_fault_description()['known_clean_programs'],1)
        for name,sha in ((None,digest),('Missing',digest),('MainProgram','b'*64)):
            self.assertEqual(engine.program_fault_attributes(name,source_sha256=sha),{})

    def test_fault_history_stays_unknown_after_later_success_until_new_engine(self):
        engine=self.engine(['CPT(SpeedCommand,SpeedCommand/SpeedSetpoint);']);digest=engine.project.sha256
        engine.memory.write('SpeedSetpoint',0)
        with self.assertRaises(ModelError):engine.step()
        self.assertEqual(engine.program_fault_attributes('MainProgram',source_sha256=digest),{})
        engine.memory.write('SpeedSetpoint',1);engine.step();self.assertEqual(engine.fault,'')
        self.assertEqual(engine.program_fault_attributes('MainProgram',source_sha256=digest),{})
        self.assertTrue(engine.program_fault_description()['unclassified_fault_seen_since_reset'])
        reset=self.engine(['NOP();'])
        self.assertEqual(reset.program_fault_attributes('MainProgram',source_sha256=reset.project.sha256),{20:bytes(44),21:bytes(44)})

    def test_prescan_and_external_worker_fault_assignments_invalidate_clean_history(self):
        engine=self.engine(['NOP();'])
        with patch.object(engine,'_prescan',side_effect=ModelError('prescan failure')):
            with self.assertRaises(ModelError):engine.enter_run()
        engine.fault='';self.assertEqual(engine.program_fault_attributes('MainProgram',source_sha256=engine.project.sha256),{})
        engine=self.engine(['NOP();']);engine.fault='external input failure';engine.fault=''
        self.assertEqual(engine.program_fault_description()['known_clean_programs'],0)

    def test_unexecutable_disabled_and_routine_harness_states_have_no_native_clean_record(self):
        for mode in ('blocked','disabled','routine'):
            def mutate(root):
                if mode=='disabled':root.find('./Controller/Programs/Program').set('Disabled','true')
            engine=self.engine(['Unsupported();'] if mode=='blocked' else ['NOP();'],mutate=mutate,
                mode='routine' if mode=='routine' else 'project',routine='MainProgram/MainRoutine')
            self.assertEqual(engine.program_fault_attributes('MainProgram',source_sha256=engine.project.sha256),{})

    def test_empty_exception_message_still_invalidates_fault_record_history(self):
        engine=self.engine(['NOP();'])
        with patch.object(engine,'_routine',side_effect=ModelError('')):
            with self.assertRaises(ModelError):engine.step()
        self.assertEqual(engine.fault,'ModelError')
        self.assertEqual(engine.program_fault_attributes('MainProgram',source_sha256=engine.project.sha256),{})

    def test_bounded_ladder_recovery_skips_move_and_continues_same_rung(self):
        for destination, index in ((False,2),(True,-1)):
            with self.subTest(destination=destination):
                self.setUp()
                engine = self.engine(mutate=lambda root:ladder_fault_fixture(root,destination=destination))
                self.assertEqual(engine.blockers, [])
                self.assertIs(engine.memory.read('FaultWitness'), True)
                engine.memory.write('LabIndex',index)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                engine.memory.write('StartPB',True)
                engine.step()
                record = engine.last_cleared_program_fault
                self.assertEqual((record['type'],record['code'],record['instruction']), (4,20,'MOV'))
                self.assertEqual(record['routine'],'MainProgram/MainRoutine')
                self.assertEqual(record['handler'],{'routine':'MainProgram/RecoverMove','status':'cleared'})
                self.assertEqual(engine.memory.read('CapturedFault'),1310724)
                self.assertEqual(engine.memory.read('FaultWords[2]'),0)
                self.assertIsNone(engine.memory.at(*engine.memory.resolve('FaultWords[3]')[:2]))
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                self.assertEqual(engine.memory.read('SpeedSetpoint'),91)
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                self.assertEqual((engine.fault,engine.scan_count,engine.time_ms),('',2,20))
                visit = next(row for row in engine.trace if 'recovery_source' in row)
                source = engine.project.routines['mainprogram/mainroutine'].rungs[0]['text']
                self.assertEqual((visit['rung_index'],visit['recovery_source']),(0,source))
                event = next(event for event in visit['events'] if 'recovered_fault' in event)
                self.assertEqual((event['instruction'],event['recovered_fault'],event['out']),
                                 ('MOV',{'type':4,'code':20},True))
                self.assertEqual(engine.program_fault_attributes('MainProgram',source_sha256=engine.project.sha256),{})
                self.assertTrue(engine.program_fault_description()['simulated_recovery_seen_since_reset'])
                engine.memory.write('LabIndex',1)
                engine.step()
                self.assertIs(engine.last_cleared_program_fault,record)
                self.assertEqual(engine.memory.read('LabValues[1]'),93 if destination else 13)
                self.assertEqual(engine.memory.read('SpeedCommand'),52 if destination else 14)

    def test_reported_subscript_overflow_sets_minor_status_for_handler_and_current_scan(self):
        cases = (
            (True, False, 2**31 - 1, True),
            (True, True, 2**31 - 1, True),
            (False, False, 2**31 - 1, False),
            (None, False, 2**31 - 1, False),
            (True, False, 2, False),
        )
        for reporting, nested, index, expected in cases:
            with self.subTest(reporting=reporting, nested=nested, index=index):
                self.setUp()
                engine = self.engine(mutate=lambda root: minor_subscript_status_fixture(
                    root, reporting=reporting, nested=nested))
                self.assertEqual(engine.blockers, [])
                self.assertIs(engine.project.controller_configuration.report_minor_overflow, reporting)
                memory = engine.memory
                memory.write('LabIndex', index)
                memory.write('StartPB', True)
                memory.write('SpeedCommand', 50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code']), (4, 20))
                self.assertIs(memory.read('FaultWitness'), expected)
                self.assertEqual(engine.program_fault_description()['program_minor_overflow_records'], int(expected))
                self.assertEqual((engine._minor_fault_log.bits, engine._minor_fault_log.events),
                                 (16 if expected else 0, int(expected)))
                self.assertIs(memory.read('MotorRunning'), expected)
                self.assertEqual(memory.read('LabIndex'), 0)
                self.assertEqual(memory.read('SpeedCommand'), 51)
                engine.step()
                self.assertFalse(memory.read('MotorRunning'))
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_integer_zero_divisor_continues_without_dispatching_the_program_handler(self):
        for instruction, at_zero, at_three in (('MOD', 1, 2), ('DIV', 8, 3)):
            for reporting in (True, False, None):
                self.check_integer_zero_divisor(instruction, at_zero, at_three, reporting)

    def check_integer_zero_divisor(self, instruction, at_zero, at_three, reporting):
        with self.subTest(instruction=instruction, reporting=reporting):
            self.setUp()

            def setup(root):
                minor_subscript_status_fixture(root, reporting=reporting)
                set_fault_instruction(root, f'{instruction}(7,LabIndex,SpeedCommand)')

            engine = self.engine(mutate=setup)
            self.assertEqual(engine.blockers, [])
            memory = engine.memory
            self.assertIs(engine.project.controller_configuration.report_minor_overflow, reporting)
            memory.write('FaultWitness', False)
            memory.write('LabIndex', 0)
            memory.write('SpeedCommand', 50)
            engine.step()
            self.assertEqual(memory.read('SpeedCommand'), 50)
            self.assertFalse(memory.read('MotorRunning'))

            memory.write('StartPB', True)
            engine.step()
            self.assertEqual(memory.read('SpeedCommand'), at_zero)
            self.assertIs(memory.read('MotorRunning'), reporting is True)
            self.assertFalse(memory.read('FaultWitness'))
            self.assertIsNone(engine.last_cleared_program_fault)

            memory.write('LabIndex', 3)
            engine.step()
            self.assertEqual(memory.read('SpeedCommand'), at_three)
            self.assertFalse(memory.read('MotorRunning'))

    def test_ladder_can_set_test_and_clear_minor_status_without_a_tag(self):
        engine = self.engine([
            'XIC(StartPB)OTL(S:MINOR);',
            'XIC(S:MINOR)OTE(MotorRunning);',
            'OTU(S:MINOR);',
            'XIO(S:MINOR)OTE(PartPulse);',
            'XIC(StartPB)OTE(S:MINOR);',
        ])
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StartPB', True)
        engine.step()
        self.assertTrue(engine.memory.read('MotorRunning'))
        self.assertTrue(engine.memory.read('PartPulse'))
        engine.memory.write('StartPB', False)
        engine.step()
        self.assertFalse(engine.memory.read('MotorRunning'))
        self.assertTrue(engine.memory.read('PartPulse'))
        self.assertNotIn('s:minor', engine.memory.values)

    def test_array_subscript_overflow_skips_move_and_reuses_repaired_index(self):
        for selector,index,repaired in (('LabIndex+1',2**31-1,0),('LabIndex/-1',-2**31,-1),
                                        ('LabIndex**2',46341,1)):
            with self.subTest(selector=selector):
                self.setUp()
                def setup(root):
                    ladder_fault_fixture(root,handler_tail=f'MOV({repaired},LabIndex);')
                    tags=root.find('./Controller/Tags')
                    ET.SubElement(tags,'Tag',Name='LabAlias',DataType='DINT',TagType='Alias',AliasFor='LabValues')
                    set_fault_instruction(root,f'MOV(LabAlias[{selector}],SpeedCommand)')

                engine=self.engine(mutate=setup)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabIndex',index)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                engine.memory.write('StartPB',True)
                engine.step()
                fault=engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'MOV'))
                self.assertIn('DINT overflow in subscript',fault['detail'])
                self.assertEqual(engine.memory.read('CapturedFault'),1310724)
                self.assertEqual(engine.memory.read('LabIndex'),repaired)
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                event=next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                self.assertEqual((event['recovered_fault'],event['out']),({'type':4,'code':20},True))
                engine.step()
                self.assertEqual(engine.memory.read('SpeedCommand'),14)
                self.assertIs(engine.last_cleared_program_fault,fault)

    def test_array_subscript_overflow_is_distinct_from_bit_and_divide_failures(self):
        engine=self.engine(mutate=ladder_fault_fixture)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabIndex',2**31-1)
        with self.assertRaises(ArrayBoundsError):
            engine.memory.read('LabValues[LabIndex + 1]')
        with self.assertRaises(SubscriptOverflowError):
            engine.memory.read('SpeedCommand.[LabIndex + 1]')
        with self.assertRaisesRegex(ModelError,'divide by zero') as failure:
            engine.memory.read('LabValues[LabIndex/0]')
        self.assertNotIsInstance(failure.exception,ArrayBoundsError)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_nested_ladder_aoi_fault_unwinds_and_resumes_after_outer_call(self):
        engine = self.engine(mutate=nested_aoi_array_fault_fixture)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabIndex',2**31-1)
        engine.memory.write('SpeedCommand',50)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        engine.memory.write('StartPB',True)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'LABWRAPPER'))
        self.assertIn('AOI:LabScale/Logic, MOV: DINT overflow in subscript',fault['detail'])
        self.assertEqual(fault['handler'],{'routine':'MainProgram/RecoverMove','status':'cleared'})
        self.assertEqual(engine.memory.read('CapturedFault'),1310724)
        self.assertEqual(engine.memory.read('LabIndex'),0)
        self.assertEqual(engine.memory.read('SpeedCommand'),51)
        self.assertEqual(engine.memory.read('NestedScale.Result'),7.0)
        self.assertEqual(engine.memory.read('NestedScale.Core.Result'),73.0)
        self.assertEqual(engine.memory.read('LabValues'),[88,13])
        recovered = next(event for row in engine.trace for event in row['events'] if event.get('recovered_fault'))
        self.assertEqual((recovered['instruction'],recovered['out']),('LABWRAPPER',True))
        self.assertIsNone(engine.addons.caller_program)
        engine.step()
        self.assertEqual(engine.memory.read('SpeedCommand'),125)
        self.assertIs(engine.last_cleared_program_fault,fault)

    def test_nested_aoi_block_faults_leave_windows_untouched_until_retry(self):
        cases = (
            ('COP(Samples[Index+1],Samples[0],1)MOV(Samples[0],Scaled)', [13,13], 125),
            ('CPS(Samples[0],Samples[Index+1],1)MOV(Samples[1],Scaled)', [88,88], 200),
            ('FLL(28,Samples[Index+1],1)MOV(Samples[1],Scaled)', [88,28], 140),
            ('FLL(28,Samples[Index+1],0)MOV(Samples[1],Scaled)', [88,13], 125),
        )
        for work,values,result in cases:
            with self.subTest(work=work):
                self.setUp()
                engine=self.engine(mutate=lambda root:nested_aoi_array_fault_fixture(root,work=work))
                self.assertEqual(engine.blockers,[])
                engine.memory.write('StartPB',True)
                engine.memory.write('LabIndex',2**31-1)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                fault=engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {work[:3]}: DINT overflow in subscript',fault['detail'])
                self.assertEqual(engine.memory.read('LabValues'),[88,13])
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                self.assertEqual(engine.memory.read('NestedScale.Result'),7.0)
                self.assertEqual(engine.memory.read('NestedScale.Core.Result'),73.0)
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'),values)
                self.assertEqual(engine.memory.read('SpeedCommand'),result)
                self.assertIs(engine.last_cleared_program_fault,fault)

    def test_nested_aoi_scalar_array_faults_skip_result_write_and_retry(self):
        cases = (
            ('ADD(Samples[Index+1],5,Scaled)', [88,13], 130),
            ('SUB(Samples[Index+1],5,Scaled)', [88,13], 120),
            ('MUL(Samples[Index+1],2,Scaled)', [88,13], 138),
            ('DIV(Samples[Index+1],1,Scaled)', [88,13], 125),
            ('MOD(Samples[Index+1],5,Scaled)', [88,13], 115),
            ('NEG(Samples[Index+1],Scaled)', [88,13], 99),
            ('ABS(Samples[Index+1],Scaled)', [88,13], 125),
            ('CPT(Scaled,Samples[Index+1]+1)', [88,13], 126),
            ('CPT(Samples[Index+1],Samples[0]+1)MOV(Samples[1],Scaled)', [88,89], 201),
            ('CLR(Samples[Index+1])MOV(Samples[1],Scaled)', [88,0], 112),
            ('AND(Samples[Index+1],5,Samples[0])MOV(Samples[0],Scaled)', [5,13], 117),
            ('OR(Samples[0],1,Samples[Index+1])MOV(Samples[1],Scaled)', [88,89], 201),
            ('XOR(Samples[Index+1],5,Samples[0])MOV(Samples[0],Scaled)', [8,13], 120),
            ('NOT(Samples[0],Samples[Index+1])MOV(Samples[1],Scaled)', [88,-89], 23),
            ('MVM(5,Samples[Index+1],Samples[0])MOV(Samples[0],Scaled)', [85,13], 197),
            ('MVM(15,0,Samples[Index+1])MOV(Samples[1],Scaled)', [88,13], 125),
            ('BTD(Samples[0],0,Samples[Index+1],0,4)MOV(Samples[1],Scaled)', [88,8], 120),
            ('XIC(Samples[Index+1].0)MOV(13,Scaled)', [88,13], 125),
            ('XIO(Samples[Index+1].1)MOV(13,Scaled)', [88,13], 125),
            ('EQU(Samples[Index+1],13)MOV(13,Scaled)', [88,13], 125),
            ('EQU(Samples[Index+1],12)MOV(13,Scaled)', [88,13], 174),
            ('NEQ(Samples[Index+1],14)MOV(13,Scaled)', [88,13], 125),
            ('LES(Samples[Index+1],14)MOV(13,Scaled)', [88,13], 125),
            ('LEQ(Samples[Index+1],13)MOV(13,Scaled)', [88,13], 125),
            ('GRT(Samples[Index+1],12)MOV(13,Scaled)', [88,13], 125),
            ('GEQ(Samples[Index+1],13)MOV(13,Scaled)', [88,13], 125),
            ('LIM(12,Samples[Index+1],14)MOV(13,Scaled)', [88,13], 125),
            ('MEQ(15,Samples[Index+1],13)MOV(13,Scaled)', [88,13], 125),
            ('CMP(Samples[Index+1]+1=14)MOV(13,Scaled)', [88,13], 125),
            ('FRD(Samples[Index+1],Samples[0])MOV(Samples[0],Scaled)', [13,13], 125),
            ('FRD(16#1234,Samples[Index+1])MOV(Samples[1],Scaled)', [88,1234], 1346),
            ('TOD(Samples[Index+1],Samples[0])MOV(Samples[0],Scaled)', [19,13], 131),
            ('TOD(1234,Samples[Index+1])MOV(Samples[1],Scaled)', [88,4660], 4772),
            ('SWPB(Samples[Index+1],WORD,Samples[0])MOV(13,Scaled)', [851968,13], 125),
            ('SWPB(Samples[0],WORD,Samples[Index+1])MOV(13,Scaled)', [88,5767168], 125),
            ('SIZE(Samples[Index+1],0,Scaled)', [88,13], 114),
            ('SIZE(Samples,0,Samples[Index+1])MOV(Samples[1],Scaled)', [88,2], 114),
            ('TRN(-12.75L,Samples[Index+1])MOV(Samples[1],Scaled)', [88,-12], 100),
            ('SQR(Samples[Index+1],Samples[0])MOV(Samples[0],Scaled)', [4,13], 116),
            ('SQR(2147483648L,Samples[Index+1])MOV(Samples[1],Scaled)', [88,46341], 46453),
            ('XPY(2L,Samples[Index+1],Samples[0])MOV(Samples[0],Scaled)', [8192,13], 8304),
            ('LN(Samples[Index+1],Samples[0])MOV(Samples[0],Scaled)', [3,13], 115),
            ('LOG(100,Samples[Index+1])MOV(Samples[1],Scaled)', [88,2], 114),
            ('DEG(1,Samples[Index+1])MOV(Samples[1],Scaled)', [88,57], 169),
            ('RAD(180,Samples[Index+1])MOV(Samples[1],Scaled)', [88,3], 115),
            ('SIN(1.5707963267948966L,Samples[Index+1])MOV(Samples[1],Scaled)', [88,1], 113),
            ('COS(0,Samples[Index+1])MOV(Samples[1],Scaled)', [88,1], 113),
            ('TAN(0,Samples[Index+1])MOV(Samples[1],Scaled)', [88,0], 112),
            ('ASN(1,Samples[Index+1])MOV(Samples[1],Scaled)', [88,2], 114),
            ('ACS(0,Samples[Index+1])MOV(Samples[1],Scaled)', [88,2], 114),
            ('ATN(1,Samples[Index+1])MOV(Samples[1],Scaled)', [88,1], 113),
        )
        for work,values,result in cases:
            with self.subTest(work=work):
                self.setUp()
                engine = self.engine(mutate=lambda root:nested_aoi_array_fault_fixture(root,work=work))
                self.assertEqual(engine.blockers,[])
                engine.memory.write('StartPB',True)
                engine.memory.write('LabIndex',2**31-1)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                fault = engine.last_cleared_program_fault
                opcode = work.split('(',1)[0]
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {opcode}: DINT overflow in subscript',fault['detail'])
                self.assertEqual(engine.memory.read('LabIndex'),0)
                self.assertEqual(engine.memory.read('LabValues'),[88,13])
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                self.assertEqual(engine.memory.read('NestedScale.Result'),7.0)
                self.assertEqual(engine.memory.read('NestedScale.Core.Result'),73.0)
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'),values)
                self.assertEqual(engine.memory.read('SpeedCommand'),result)
                self.assertIs(engine.last_cleared_program_fault,fault)

    def test_nested_aoi_false_branch_skips_indexed_operands(self):
        work = ('[AFI()XIC(Samples[Index+1].0)CMP(Samples[Index+1]=13)'
                'MVM(5,7,Samples[Index+1])SQR(Samples[Index+1],Scaled)'
                'XPY(2L,Samples[Index+1],Samples[0]),NOP()]MOV(13,Scaled)')
        engine = self.engine(mutate=lambda root:nested_aoi_array_fault_fixture(root,work=work))
        self.assertEqual(engine.blockers,[])
        engine.memory.write('StartPB',True)
        engine.memory.write('LabIndex',2**31-1)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(engine.memory.read('LabIndex'),2**31-1)
        self.assertEqual(engine.memory.read('LabValues'),[88,13])
        self.assertEqual(engine.memory.read('SpeedCommand'),125)

    def test_nested_aoi_coil_and_ons_array_faults_skip_the_write_and_retry(self):
        cases = (
            ('OTE', '', 1, 15, 125),
            ('OTE', 'AFI()', 2, 9, 174),
            ('OTL', '', 1, 15, 125),
            ('OTU', '', 2, 9, 125),
            ('ONS', '', 1, 15, 125),
        )
        for name, gate, bit, repaired_word, speed in cases:
            with self.subTest(instruction=name, gate=gate):
                self.setUp()
                work = f'{gate}{name}(Samples[Index+1].{bit})MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_array_fault_fixture(root, work=work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write('LabValues[1]', 13)
                engine.memory.write('LabIndex', 2)
                engine.memory.write('SpeedCommand', 50)
                engine.memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {name}: Array index outside bounds', fault['detail'])
                self.assertEqual(engine.memory.read('LabValues'), [88,13])
                self.assertEqual(engine.memory.read('LabIndex'), 0)
                self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'), [88,repaired_word])
                self.assertEqual(engine.memory.read('SpeedCommand'), speed)
                self.assertIs(engine.last_cleared_program_fault, fault)
                if name == 'ONS':
                    engine.step()
                    self.assertEqual(engine.memory.read('SpeedCommand'), 174)

    def test_nested_aoi_false_latches_skip_invalid_index(self):
        work = '[AFI()OTL(Samples[Index+1].1)OTU(Samples[Index+1].2),NOP()]MOV(13,Scaled)'
        engine = self.engine(mutate=lambda root:nested_aoi_array_fault_fixture(root, work=work))
        self.assertEqual(engine.blockers, [])
        engine.memory.write('LabIndex', 2)
        engine.memory.write('StartPB', True)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(engine.memory.read('LabIndex'), 2)
        self.assertEqual(engine.memory.read('LabValues'), [88,13])
        self.assertEqual(engine.memory.read('SpeedCommand'), 125)

    def test_nested_aoi_pulse_fault_restores_packed_word_before_handler(self):
        for fallback, name, initial, pulsed, held in (
            (False, 'OSR', 9, 15, 11),
            (False, 'OSF', 11, 13, 9),
            (True, 'OSR', 9, 15, 11),
        ):
            with self.subTest(fallback=fallback, instruction=name):
                self.setUp()
                gate = 'AFI()' if name == 'OSF' else ''
                work = f'{gate}{name}(Samples[1].1,Samples[Index+1].2)MOV(13,Scaled)'

                def configure(root):
                    nested_aoi_array_fault_fixture(root, work=work)
                    root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung[last()]/Text').text = (
                        'MOV(LabValues[1],FaultWords[3])MOV(0,LabIndex);')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write('LabValues[1]', initial)
                engine.memory.write('LabIndex', 2)
                engine.memory.write('SpeedCommand', 50)
                engine.memory.write('StartPB', True)
                with patch('logixlab.bit_logic.available', return_value=not fallback):
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                    self.assertIn(f'AOI:LabScale/Logic, {name}: Array index outside bounds', fault['detail'])
                    self.assertEqual(engine.memory.read('FaultWords[3]'), initial)
                    self.assertEqual(engine.memory.read('LabValues'), [88,initial])
                    self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                    engine.step()
                    self.assertEqual(engine.memory.read('LabValues'), [88,pulsed])
                    engine.step()
                    self.assertEqual(engine.memory.read('LabValues'), [88,held])
                    self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_dtr_array_fault_keeps_reference_on_either_rung_state(self):
        for power in (True, False):
            with self.subTest(power=power):
                self.setUp()
                operation = 'DTR(7,255,Samples[Index+1])'
                if not power:
                    operation = f'[AFI(){operation},NOP()]'
                work = operation + 'MOV(Samples[1],Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_array_fault_fixture(root, work=work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write('LabValues[1]', 13)
                engine.memory.write('LabIndex', 2)
                engine.memory.write('SpeedCommand', 50)
                engine.memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn('AOI:LabScale/Logic, DTR: Array index outside bounds', fault['detail'])
                self.assertEqual(engine.memory.read('LabValues'), [88,13])
                self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                self.assertEqual(engine.memory.read('LabIndex'), 0)
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'), [88,7])
                self.assertEqual(engine.memory.read('SpeedCommand'), 119)
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_string_array_faults_preserve_result_until_retry(self):
        cases = (
            ('CONCAT(TextSource[0],TextSource[1],TextResult[Index+1])',
             'LabTextResults[1]', 'AbC123AbCXY'),
            ('MID(TextSource[0],3,Positions[Index+1],TextResult[1])', 'LabTextResults[1]', 'AbC'),
            ('DTOS(Samples[Index+1],TextResult[1])', 'LabTextResults[1]', '13'),
            ('STOD(TextSource[0],Samples[Index+1])', 'LabValues[1]', 123),
            ('FIND(TextSource[0],TextSource[1],Positions[Index+1],Samples[0])', 'LabValues[0]', 0),
            ('INSERT(TextSource[0],TextSource[Index+1],1,TextResult[1])',
             'LabTextResults[1]', 'XYAbC123AbC'),
            ('DELETE(TextSource[0],Positions[Index+1],1,TextResult[1])',
             'LabTextResults[1]', 'bC123AbC'),
            ('LOWER(TextSource[0],TextResult[Index+1])', 'LabTextResults[1]', 'abc123abc'),
            ('UPPER(TextSource[Index+1],TextResult[1])', 'LabTextResults[1]', 'XY'),
            ('STOR(TextSource[0],RealValues[Index+1])', 'LabReals[1]', 123.0),
            ('RTOS(RealValues[Index+1],TextResult[1])', 'LabTextResults[1]', '6.25'),
        )
        for instruction, target, expected in cases:
            with self.subTest(instruction=instruction):
                self.setUp()
                work = instruction + 'MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_string_fault_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                engine.memory.write('LabIndex', 2)
                engine.memory.write('SpeedCommand', 50)
                engine.memory.write('StartPB', True)
                saved = copy.deepcopy({name: engine.memory.read(name)
                                       for name in ('LabText', 'LabTextResults', 'LabPositions', 'LabReals')})
                engine.step()
                fault = engine.last_cleared_program_fault
                opcode = instruction.split('(', 1)[0]
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {opcode}: Array index outside bounds', fault['detail'])
                for name, value in saved.items():
                    self.assertEqual(engine.memory.read(name), value)
                self.assertEqual(engine.memory.read('LabValues'), [88,13])
                self.assertEqual(engine.memory.read('LabIndex'), 0)
                self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                engine.step()
                if isinstance(expected, str):
                    self.assertEqual(engine.memory.string(target), expected)
                    data = engine.memory.read(target)['DATA']
                    self.assertEqual(data[len(expected):],
                                     saved['LabTextResults'][1]['DATA'][len(expected):])
                else:
                    self.assertEqual(engine.memory.read(target), expected)
                    self.assertEqual(engine.memory.read('LabTextResults'), saved['LabTextResults'])
                self.assertEqual(engine.memory.read('LabTextResults[0]'), saved['LabTextResults'][0])
                self.assertEqual(engine.memory.read('LabText'), saved['LabText'])
                self.assertEqual(engine.memory.read('SpeedCommand'), 125)
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_false_branch_skips_indexed_strings(self):
        work = ('[AFI()CONCAT(TextSource[0],TextSource[Index+1],TextResult[Index+1])'
                'STOR(TextSource[Index+1],RealValues[Index+1]),NOP()]MOV(13,Scaled)')
        engine = self.engine(mutate=lambda root:nested_aoi_string_fault_fixture(root, work))
        self.assertEqual(engine.blockers, [])
        engine.memory.write('LabIndex', 2)
        engine.memory.write('StartPB', True)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(engine.memory.read('LabIndex'), 2)
        self.assertEqual(engine.memory.string('LabTextResults[1]'), 'TAIL')
        self.assertEqual(engine.memory.read('LabReals'), [2.5,6.25])
        self.assertEqual(engine.memory.read('SpeedCommand'), 125)

    def test_nested_aoi_string_operand_errors_keep_scan_rollback(self):
        cases = (
            ('STOD(TextSource[1],Samples[1])', 'LabText[1].LEN', -1, 'LEN/DATA unknown'),
            ('STOR(TextSource[1],RealValues[1])', 'LabText[1]', '2.1.3', 'malformed decimal'),
        )
        for work, operand, value, error in cases:
            with self.subTest(instruction=work):
                self.setUp()
                engine = self.engine(mutate=lambda root:nested_aoi_string_fault_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                engine.memory.write('StartPB', True)
                engine.memory.write(operand, value)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError, error):
                    engine.step()
                self.assertEqual(engine.memory.values, before)
                self.assertEqual(engine.scan_count, 0)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_nested_aoi_statistics_faults_preserve_result_and_control(self):
        operands = (
            ('Window[Index+1]', 'StatsResult[0]', 'RecordData[0]', 0, 0),
            ('Window[1]', 'StatsResult[Index+1]', 'RecordData[0]', 1, 0),
            ('Window[1]', 'StatsResult[0]', 'RecordData[Index+1]', 0, 1),
        )
        for name, expected in (('AVE', 4.0), ('STD', 2.0)):
            for source, dest, control, result_index, control_index in operands:
                with self.subTest(instruction=name, source=source, dest=dest, control=control):
                    self.setUp()
                    work = f'{name}({source},0,{dest},{control},?,?)MOV(13,Scaled)'
                    engine = self.engine(mutate=lambda root:nested_aoi_array_calculation_fixture(root, work))
                    self.assertEqual(engine.blockers, [])
                    engine.enter_run()
                    before = copy.deepcopy(engine.memory.read('LabRecords'))
                    engine.memory.write('LabIndex', 4)
                    engine.memory.write('SpeedCommand', 50)
                    engine.memory.write('StartPB', True)
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4,20,'LABWRAPPER'))
                    self.assertIn(f'AOI:LabScale/Logic, {name}: Array index outside bounds', fault['detail'])
                    self.assertEqual(engine.memory.read('LabRecords'), before)
                    self.assertEqual(engine.memory.read('LabStats'), [11.0,22.0])
                    self.assertEqual(engine.memory.read('LabIndex'), 0)
                    self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                    engine.step()
                    results = [11.0,22.0]
                    results[result_index] = expected
                    self.assertEqual(engine.memory.read('LabStats'), results)
                    control_after = before.copy()
                    control_after[control_index] = before[control_index] | dict(EN=True, DN=True, ER=False, POS=3)
                    self.assertEqual(engine.memory.read('LabRecords'), control_after)
                    self.assertEqual(engine.memory.read('LabQueue'), [99,6,2,4,77])
                    self.assertEqual(engine.memory.read('SpeedCommand'), 125)
                    self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_sort_faults_leave_window_intact_and_latch_member_error(self):
        work = 'SRT(Window[Index+1],0,RecordData[0],?,?)MOV(Window[1],Scaled)'
        for member, index, diagnostic in (
            (False, 4, 'Array index outside bounds'),
            (False, 3, 'SRT LEN exceeds the selected dimension/member boundary'),
            (True, 3, 'SRT LEN exceeds the selected dimension/member boundary'),
        ):
            with self.subTest(member=member, index=index):
                self.setUp()
                table = 'LabQueue.Slots' if member else 'LabQueue'

                def configure(root):
                    nested_aoi_array_calculation_fixture(root, work, window=table)
                    if member:
                        wrap_fault_array_member(root, 'LabQueue', 'SortPacket')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('LabIndex', index)
                engine.memory.write('SpeedCommand', 50)
                engine.memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4,20,'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, SRT: {diagnostic}', fault['detail'])
                self.assertEqual(engine.memory.read(table), [99,6,2,4,77])
                self.assertEqual(engine.memory.read('LabRecords'), [before[0] | dict(ER=member), before[1]])
                self.assertEqual(engine.memory.read('LabIndex'), 0)
                self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                if member:
                    engine.memory.write('LabRecords[0].ER', False)
                engine.step()
                self.assertEqual(engine.memory.read(table), [99,2,4,6,77])
                self.assertEqual(engine.memory.read('LabRecords'),
                                 [before[0] | dict(EN=True, DN=True), before[1]])
                self.assertEqual(engine.memory.read('SpeedCommand'), 114)
                engine.memory.write('LabIndex', 4)
                engine.step()
                self.assertEqual(engine.memory.read(table), [99,2,4,6,77])
                self.assertIs(engine.last_cleared_program_fault, fault)
                if member:
                    self.assertEqual(engine.memory.read('LabQueue.Guard'), 777)

    def test_nested_aoi_statistics_extent_checks_result_before_latching_error(self):
        for name in ('AVE', 'STD'):
            with self.subTest(instruction=name):
                self.setUp()
                work = f'{name}(Window[4],0,StatsResult[Index+1],RecordData[0],?,?)MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_array_calculation_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('LabIndex', 2)
                engine.memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code']), (4,20))
                self.assertEqual(engine.memory.read('LabRecords'), before)
                engine.step()
                self.assertEqual(engine.memory.read('LabRecords'),
                                 [before[0] | dict(EN=True, DN=False, ER=True, POS=1), before[1]])
                self.assertEqual(engine.memory.read('LabStats'), [11.0,22.0])
                self.assertEqual(engine.memory.read('SpeedCommand'), 125)
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_file_all_faults_restore_writes_and_control_before_handler(self):
        position = 'RecordData[0].POS'
        cases = (
            ('FAL', f'Window[0],Window[0]+Samples[{position}]', [200,6,2,4,77], [88,13]),
            ('FAL', f'Samples[{position}],Window[{position}]+1', [99,6,2,4,77], [100,7]),
            ('FSC', f'Samples[{position}]=7', [99,6,2,4,77], [88,13]),
        )
        for name, operands, queue_after, values_after in cases:
            with self.subTest(instruction=name, operands=operands):
                self.setUp()
                work = f'{name}(RecordData[0],?,?,ALL,{operands})MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_file_all_fault_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                control_before = copy.deepcopy(engine.memory.read('LabRecords'))
                retry_before = {('labrecords', (0,))} if name == 'FAL' else set()
                engine._file_arithmetic_retry.update(retry_before)
                engine.memory.write('StartPB', True)
                engine.memory.write('SpeedCommand', 50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4,20,'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {name}: Array index outside bounds', fault['detail'])
                self.assertEqual(engine.memory.read('FaultWords')[3:6], [99,88,0])
                self.assertEqual(engine.memory.read('LabQueue'), [99,6,2,4,77])
                self.assertEqual(engine.memory.read('LabValues'), [88,13])
                self.assertEqual(engine.memory.read('LabRecords'),
                                 [control_before[0] | dict(LEN=2), control_before[1]])
                self.assertEqual(engine._file_arithmetic_retry, retry_before)
                self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'), queue_after)
                self.assertEqual(engine.memory.read('LabValues'), values_after)
                self.assertEqual(engine.memory.read('LabRecords[0].POS'), 1)
                self.assertTrue(engine.memory.read('LabRecords[0].DN'))
                self.assertFalse(engine._file_arithmetic_retry)
                self.assertEqual(engine.memory.read('SpeedCommand'), 125)
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_numeric_file_fault_preserves_previous_chunk_on_false_rung(self):
        for name in ('FAL', 'FSC'):
            with self.subTest(instruction=name):
                self.setUp()
                current = 'Window[RecordData[0].POS+2]'
                operands = f'{current},{current}+1' if name == 'FAL' else f'{current}=0'
                work = f'[XIC(Samples[1].0){name}(RecordData[0],?,?,2,{operands}),NOP()]MOV(13,Scaled)'

                def configure(root):
                    nested_aoi_array_calculation_fixture(root, work)
                    root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung[last()]/Text').text = (
                        'MOV(3,LabRecords[0].LEN);')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write('LabRecords[0].LEN', 4)
                engine.memory.write('StartPB', True)
                engine.step()
                self.assertEqual(engine.memory.read('LabRecords[0].POS'), 1)
                control = copy.deepcopy(engine.memory.read('LabRecords')[0])
                committed = [99,6,3,5,77] if name == 'FAL' else [99,6,2,4,77]
                self.assertEqual(engine.memory.read('LabQueue'), committed)
                engine.memory.write('LabValues[1]', 12)
                engine.memory.write('SpeedCommand', 50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code']), (4,20))
                self.assertIn(f'AOI:LabScale/Logic, {name}: Array index outside bounds', fault['detail'])
                self.assertEqual(engine.memory.read('LabQueue'), committed)
                self.assertEqual(engine.memory.read('LabRecords')[0], control | dict(LEN=3))
                self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'),
                                 [99,6,3,5,78] if name == 'FAL' else committed)
                self.assertEqual(engine.memory.read('LabRecords')[0],
                                 control | dict(LEN=3, POS=2, DN=True, EN=False))
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_file_inc_array_fault_preserves_pending_edge(self):
        for name in ('FAL', 'FSC'):
            with self.subTest(instruction=name):
                self.setUp()
                source = 'Samples[Index+RecordData[0].POS]'
                operands = f'Window[RecordData[0].POS],{source}' if name == 'FAL' else f'{source}=13'
                work = f'[XIC(Samples[1].0){name}(RecordData[0],?,?,INC,{operands}),NOP()]MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_array_calculation_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write('LabRecords[0].LEN', 2)
                engine.memory.write('StartPB', True)
                for position in (0, 1):
                    engine.memory.write('LabValues[1]', 13)
                    engine.memory.write('LabIndex', 2)
                    control = copy.deepcopy(engine.memory.read('LabRecords'))
                    progress = engine._file_incremental.copy()
                    queue = copy.deepcopy(engine.memory.read('LabQueue'))
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['code'], fault['instruction']), (20,'LABWRAPPER'))
                    self.assertIn(f'AOI:LabScale/Logic, {name}: Array index outside bounds', fault['detail'])
                    self.assertEqual(engine.memory.read('LabRecords'), control)
                    self.assertEqual(engine.memory.read('LabQueue'), queue)
                    self.assertEqual(engine._file_incremental, progress)
                    engine.step()
                    self.assertEqual(engine.memory.read('LabRecords[0].POS'), position)
                    self.assertEqual(engine._file_incremental, {('labrecords', (0,))})
                    if position == 0:
                        engine.memory.write('LabValues[1]', 12)
                        engine.step()
                self.assertTrue(engine.memory.read('LabRecords[0].DN'))
                self.assertEqual(engine.memory.read('LabRecords[0].FD'), name == 'FSC')
                self.assertEqual(engine.memory.read('LabQueue'),
                                 [88,13,2,4,77] if name == 'FAL' else [99,6,2,4,77])

    def test_nested_aoi_queue_load_faults_restore_position_and_enable(self):
        cases = (
            ('FFL(Samples[Index+1],Window[0],RecordData[0],?,?)', 2,
             'Array index outside bounds', [99,13,2,4,77]),
            ('LFL(Samples[1],Window[Index+1],RecordData[0],?,?)', 3,
             'load position exceeds the array boundary', [99,6,13,4,77]),
        )
        for instruction, index, diagnostic, expected in cases:
            with self.subTest(instruction=instruction):
                self.setUp()
                work = instruction + 'MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_array_calculation_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write('LabRecords[0].POS', 1)
                engine.memory.write('LabRecords[0].EN', False)
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('LabIndex', index)
                engine.memory.write('SpeedCommand', 50)
                engine.memory.write('StartPB', True)
                engine.step()
                opcode = instruction[:3]
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4,20,'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {opcode}:', fault['detail'])
                self.assertIn(diagnostic, fault['detail'])
                self.assertEqual(engine.memory.read('LabQueue'), [99,6,2,4,77])
                self.assertEqual(engine.memory.read('LabRecords'), before)
                self.assertEqual(engine.memory.read('LabIndex'), 0)
                self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'), expected)
                self.assertEqual(engine.memory.read('LabRecords'),
                                 [before[0] | dict(EN=True, POS=2, DN=False, EM=False), before[1]])
                self.assertEqual(engine.memory.read('SpeedCommand'), 125)
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'), expected)
                self.assertEqual(engine.memory.read('LabRecords[0].POS'), 2)
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_queue_unload_restores_queue_before_dependent_index_retry(self):
        cases = (
            ('FFU', 'Window[0]-5+Index', 99, [6,0,2,4,77]),
            ('LFU', 'Window[1]+1+Index', 6, [99,0,2,4,77]),
        )
        for opcode, selector, value, expected in cases:
            with self.subTest(instruction=opcode):
                self.setUp()
                work = f'{opcode}(Window[0],Samples[{selector}],RecordData[0],?,?)MOV(Samples[1],Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_queue_unload_fault_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write('LabRecords[0].EU', False)
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('LabIndex', 2)
                engine.memory.write('SpeedCommand', 50)
                engine.memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4,20,'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {opcode}: Array index outside bounds', fault['detail'])
                self.assertEqual(engine.memory.read('FaultWords')[3:6], [99,6,2])
                self.assertEqual(engine.memory.read('LabQueue'), [99,6,2,4,77])
                self.assertEqual(engine.memory.read('LabRecords'), before)
                self.assertEqual(engine.memory.read('LabValues'), [88,13])
                self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'), expected)
                self.assertEqual(engine.memory.read('LabValues'), [88,value])
                self.assertEqual(engine.memory.read('LabRecords'),
                                 [before[0] | dict(EU=True, POS=1, DN=False, EM=False), before[1]])
                self.assertEqual(engine.memory.read('SpeedCommand'), value+112)
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'), expected)
                self.assertEqual(engine.memory.read('LabRecords[0].POS'), 1)
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_queue_unload_extent_retains_instruction_error_latch(self):
        for opcode, expected, value in (('FFU', [99,2,0,4,77], 6), ('LFU', [99,6,0,4,77], 2)):
            with self.subTest(instruction=opcode):
                self.setUp()
                work = f'{opcode}(Window[Index+1],Samples[1],RecordData[0],?,?)MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_queue_unload_fault_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write('LabRecords[0].EU', False)
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('StartPB', True)
                engine.memory.write('LabIndex', 3)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4,20,'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {opcode}:', fault['detail'])
                self.assertIn('LEN exceeds the remaining array elements', fault['detail'])
                self.assertEqual(engine.memory.read('LabQueue'), [99,6,2,4,77])
                error = opcode == 'LFU'
                self.assertEqual(engine.memory.read('LabRecords'), [before[0] | dict(ER=error), before[1]])
                self.assertIs(engine.memory.read('FaultWitness'), error)
                self.assertEqual(engine.memory.read('LabValues'), [88,13])
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'), expected)
                self.assertEqual(engine.memory.read('LabValues'), [88,value])
                self.assertEqual(engine.memory.read('LabRecords[0].POS'), 1)
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_bit_shifts_restore_control_and_retry_the_same_edge(self):
        for opcode, table, source, index, shifted in (
            ('BSL', 'Window[1]', 'Samples[Index+1].0', 2, 13),
            ('BSR', 'Window[Index+1]', 'Samples[1].0', 4, 11),
        ):
            with self.subTest(opcode=opcode):
                self.setUp()
                work = f'{opcode}({table},RecordData[0],{source},?)MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root: nested_aoi_array_calculation_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                memory = engine.memory
                memory.write('LabRecords[0].LEN', 4)
                memory.write('LabIndex', index)
                memory.write('StartPB', True)
                before = copy.deepcopy(memory.read('LabRecords'))
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {opcode}:', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), before)
                self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
                self.assertEqual(memory.read('LabIndex'), 0)
                engine.step()
                self.assertEqual(memory.read('LabQueue'), [99, shifted, 2, 4, 77])
                self.assertEqual(memory.read('LabRecords[0].POS'), 4)
                self.assertEqual(memory.read('SpeedCommand'), 125)
                engine.step()
                self.assertEqual(memory.read('LabQueue'), [99, shifted, 2, 4, 77])
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_shift_extent_sets_control_error_before_handler(self):
        for opcode, shifted in (('BSL', 75), ('BSR', 78)):
            with self.subTest(opcode=opcode):
                self.setUp()

                def configure(root):
                    work = f'{opcode}(Window[Index+1],RecordData[0],Samples[1].0,?)'
                    nested_aoi_array_calculation_fixture(root, work)
                    handler = root.find('.//Routine[@Name="RecoverMove"]/RLLContent')
                    handler.find('Rung/Text').text = 'XIC(LabRecords[0].ER)OTE(FaultWitness);'
                    handler.find('Rung[last()]/Text').text = 'MOV(4,LabRecords[0].LEN);'

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                memory = engine.memory
                memory.write('LabRecords[0].LEN', 33)
                memory.write('LabIndex', 3)
                memory.write('StartPB', True)
                before = copy.deepcopy(memory.read('LabRecords'))
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn('LEN exceeds the remaining array bits', fault['detail'])
                self.assertTrue(memory.read('FaultWitness'))
                self.assertEqual(memory.read('LabRecords'), [before[0] | dict(LEN=4, ER=True), before[1]])
                self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
                engine.step()
                self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, shifted])
                self.assertFalse(memory.read('LabRecords[0].ER'))
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_sequencers_restore_position_then_retry_the_selected_row(self):
        cases = (
            ('SQI(Window[0],255,Samples[Index+1],RecordData[0],?,?)', [99, 13, 2, 4, 77], 13, 1),
            ('SQO(Window[0],255,Samples[Index+1],RecordData[0],?,?)', [99, 13, 2, 4, 77], 2, 2),
            ('SQL(Window[Index+1],Samples[1],RecordData[0],?,?)', [99, 13, 2, 13, 77], 13, 2),
        )
        for instruction, expected_table, expected_value, expected_position in cases:
            opcode = instruction[:3]
            with self.subTest(opcode=opcode):
                self.setUp()
                work = instruction + 'MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root: nested_aoi_array_calculation_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                memory = engine.memory
                memory.write('LabRecords[0].POS', 1)
                memory.write('LabRecords[0].EN', False)
                memory.write('LabRecords[0].ER', True)
                memory.write('LabQueue[1]', 13)
                memory.write('LabIndex', 2)
                memory.write('StartPB', True)
                before = copy.deepcopy(memory.read('LabRecords'))
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {opcode}:', fault['detail'])
                if opcode == 'SQL':
                    self.assertIn('position exceeds the selected table boundary', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), before)
                self.assertEqual(memory.read('LabQueue'), [99, 13, 2, 4, 77])
                self.assertEqual(memory.read('LabValues[1]'), 13)
                engine.step()
                self.assertEqual(memory.read('LabQueue'), expected_table)
                self.assertEqual(memory.read('LabValues[1]'), expected_value)
                self.assertEqual(memory.read('LabRecords[0].POS'), expected_position)
                self.assertFalse(memory.read('LabRecords[0].ER'))
                self.assertEqual(memory.read('SpeedCommand'), 125)
                engine.step()
                self.assertEqual(memory.read('LabRecords[0].POS'), expected_position)
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_held_sqo_keeps_position_through_an_output_fault(self):
        work = 'SQO(Window[0],255,Samples[Index+1],RecordData[0],?,?)'
        engine = self.engine(mutate=lambda root: nested_aoi_array_calculation_fixture(root, work))
        self.assertEqual(engine.blockers, [])
        engine.enter_run()
        memory = engine.memory
        memory.write('LabRecords[0].EN', False)
        memory.write('StartPB', True)
        engine.step()
        self.assertEqual(memory.read('LabRecords[0].POS'), 1)
        self.assertEqual(memory.read('LabValues[1]'), 6)
        before = copy.deepcopy(memory.read('LabRecords'))
        memory.write('LabQueue[1]', 17)
        memory.write('LabIndex', 2)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
        self.assertIn('AOI:LabScale/Logic, SQO:', fault['detail'])
        self.assertEqual(memory.read('LabRecords'), before)
        self.assertEqual(memory.read('LabValues[1]'), 6)
        engine.step()
        self.assertEqual(memory.read('LabValues[1]'), 17)
        self.assertEqual(memory.read('LabRecords'), before)
        self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_bit_diagnostic_restores_partial_result_and_reference_writes(self):
        for opcode in ('FBC', 'DDT'):
            with self.subTest(opcode=opcode):
                self.setUp()

                def configure(root):
                    work = (f'{opcode}(Samples[0],ReferenceData[0],ResultData[Index],'
                            'RecordData[0],?,?,RecordData[1],?,?)MOV(13,Scaled)')
                    nested_aoi_bit_diagnostic_fault_fixture(root, work)
                    handler = root.find('.//Routine[@Name="RecoverMove"]/RLLContent')
                    handler.find('Rung/Text').text = (
                        'EQU(LabResults[2],88)EQU(LabQueue[0],0)EQU(LabRecords[1].POS,0)OTE(FaultWitness);')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                memory = engine.memory
                memory.write('LabRecords[0].LEN', 8)
                memory.write('LabRecords[1].LEN', 3)
                memory.write('LabIndex', 2)
                memory.write('StartPB', True)
                before = copy.deepcopy(memory.read('LabRecords'))
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {opcode}:', fault['detail'])
                self.assertIn('result position exceeds the selected array boundary', fault['detail'])
                self.assertTrue(memory.read('FaultWitness'))
                self.assertEqual(memory.read('LabRecords'), before)
                self.assertEqual(memory.read('LabResults'), [-1, -1, 88])
                self.assertEqual(memory.read('LabQueue'), [0, 0, 99])
                self.assertEqual(memory.read('LabIndex'), 0)

                engine.step()
                self.assertEqual(memory.read('LabResults'), [3, 4, 6])
                self.assertEqual(memory.read('LabQueue'), [88 if opcode == 'DDT' else 0, 0, 99])
                self.assertEqual(memory.read('LabRecords[0].POS'), 8)
                self.assertEqual(memory.read('LabRecords[1].POS'), 3)
                self.assertEqual(memory.read('SpeedCommand'), 125)
                engine.step()
                self.assertEqual(memory.read('LabResults'), [3, 4, 6])
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_bit_diagnostic_input_extent_sets_compare_error_before_handler(self):
        for opcode in ('FBC', 'DDT'):
            with self.subTest(opcode=opcode):
                self.setUp()

                def configure(root):
                    work = (f'{opcode}(Samples[1],ReferenceData[0],ResultData[0],'
                            'RecordData[0],?,?,RecordData[1],?,?)')
                    nested_aoi_bit_diagnostic_fault_fixture(root, work)
                    handler = root.find('.//Routine[@Name="RecoverMove"]/RLLContent')
                    handler.find('Rung/Text').text = (
                        'XIC(LabRecords[0].ER)EQU(LabQueue[0],0)EQU(LabResults[0],-1)OTE(FaultWitness);')
                    handler.find('Rung[last()]/Text').text = 'MOV(32,LabRecords[0].LEN);'

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                memory = engine.memory
                memory.write('LabRecords[0].LEN', 33)
                memory.write('LabRecords[0].ER', False)
                memory.write('LabRecords[1].LEN', 3)
                memory.write('StartPB', True)
                before = copy.deepcopy(memory.read('LabRecords'))
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn('source bit exceeds the selected array boundary', fault['detail'])
                self.assertTrue(memory.read('FaultWitness'))
                self.assertEqual(memory.read('LabRecords'), [before[0] | dict(LEN=32, ER=True), before[1]])
                self.assertEqual(memory.read('LabResults'), [-1, -1, 88])
                self.assertEqual(memory.read('LabQueue'), [0, 0, 99])

                engine.step()
                self.assertEqual(memory.read('LabResults'), [0, 2, 3])
                self.assertEqual(memory.read('LabQueue'), [13 if opcode == 'DDT' else 0, 0, 99])
                self.assertEqual(memory.read('LabRecords[0].POS'), 32)
                self.assertFalse(memory.read('LabRecords[0].ER'))
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_gsv_array_fault_preserves_entire_clock_destination(self):
        from test_gsv_wall_clock import FIELDS, MICROSECONDS

        work = 'GSV(WallClockTime,,DateTime,ClockData[Index])MOV(13,Scaled)'
        engine = self.engine(mutate=lambda root: nested_aoi_clock_fault_fixture(root, work, [77] * 9))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabIndex', 9)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(memory.read('LabIndex'), 9)
        memory.write('StartPB', True)
        memory.write('SpeedCommand', 50)
        with patch('logixlab.wall_clock.time.time_ns', return_value=MICROSECONDS * 1000):
            engine.step()
            fault = engine.last_cleared_program_fault
            self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
            self.assertIn('AOI:LabScale/Logic, GSV: Array index outside bounds', fault['detail'])
            self.assertEqual(memory.read('LabClockWords'), [77] * 9)
            self.assertEqual(memory.read('LabIndex'), 0)
            self.assertEqual(memory.read('SpeedCommand'), 51)
            engine.step()
        self.assertEqual(memory.read('LabClockWords'), [*FIELDS, 77, 77])
        self.assertEqual(memory.read('SpeedCommand'), 125)
        self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_ssv_array_fault_leaves_wall_clock_until_a_valid_retry(self):
        from test_gsv_wall_clock import FIELDS, MICROSECONDS

        work = 'SSV(WallClockTime,,DateTime,ClockData[Index])MOV(13,Scaled)'
        words = [*FIELDS, 77, 77]
        engine = self.engine(mutate=lambda root: nested_aoi_clock_fault_fixture(root, work, words))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        previous = engine.wall_clock_state
        memory.write('LabIndex', 9)
        memory.write('StartPB', True)
        memory.write('SpeedCommand', 50)
        raw = MICROSECONDS + 1_000_000
        with patch('logixlab.wall_clock.time.time_ns', return_value=raw * 1000):
            engine.step()
            fault = engine.last_cleared_program_fault
            self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
            self.assertIn('AOI:LabScale/Logic, SSV: Array index outside bounds', fault['detail'])
            self.assertEqual(engine.wall_clock_state, previous)
            self.assertEqual(memory.read('LabClockWords'), words)
            self.assertEqual(memory.read('LabIndex'), 0)
            self.assertEqual(memory.read('SpeedCommand'), 51)
            engine.step()
            self.assertEqual(engine.wall_time(), MICROSECONDS)
        self.assertEqual(memory.read('LabClockWords'), words)
        self.assertEqual(memory.read('SpeedCommand'), 125)
        self.assertIs(engine.last_cleared_program_fault, fault)

    def test_code_95_from_null_gsv_leaves_clock_words_until_retry(self):
        from test_gsv_wall_clock import MICROSECONDS, WORDS

        work = 'GSV(WallClockTime,,CurrentValue,Optional[0])'
        saved = [77, 88, 99]
        engine = self.engine(mutate=lambda root: switch_aoi_nullable_clock_fixture(root, work, saved))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        clock_before = engine.wall_clock_state
        memory.write('StartPB', True)
        with patch('logixlab.wall_clock.time.time_ns', return_value=MICROSECONDS * 1000):
            engine.step()
            fault = engine.last_cleared_program_fault
            self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
            self.assertIn('AOI:LabWrapper/EnableInFalse, GSV:', fault['detail'])
            self.assertEqual(memory.read('LabClockWords'), saved)
            self.assertEqual(memory.read('SpeedSetpoint'), 91)
            self.assertEqual(engine.wall_clock_state, clock_before)
            memory.write('StartPB', False)
            engine.step()
        self.assertEqual(memory.read('LabClockWords'), [*WORDS, 99])

    def test_code_95_from_null_ssv_preserves_the_clock_until_retry(self):
        from test_gsv_wall_clock import MICROSECONDS, WORDS

        work = 'SSV(WallClockTime,,CurrentValue,Optional[0])'
        saved = [*WORDS, 99]
        engine = self.engine(mutate=lambda root: switch_aoi_nullable_clock_fixture(root, work, saved))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        clock_before = engine.wall_clock_state
        raw = MICROSECONDS + 10_000_000
        with patch('logixlab.wall_clock.time.time_ns', return_value=raw * 1000):
            memory.write('StartPB', True)
            engine.step()
            fault = engine.last_cleared_program_fault
            self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
            self.assertIn('AOI:LabWrapper/EnableInFalse, SSV:', fault['detail'])
            self.assertEqual(engine.wall_time(), raw)
            self.assertEqual(engine.wall_clock_state, clock_before)
            memory.write('StartPB', False)
            engine.step()
            self.assertEqual(engine.wall_time(), MICROSECONDS)
        self.assertEqual(memory.read('LabClockWords'), saved)

    def test_cleared_null_gsv_retains_completed_ssv_in_same_aoi(self):
        from test_gsv_wall_clock import MICROSECONDS, WORDS

        engine = self.engine(mutate=lambda root: aoi_clock_then_null_read_fixture(root, WORDS))
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StartPB', True)
        engine.memory.write('SpeedCommand', 50)
        raw = MICROSECONDS + 10_000_000
        with patch('logixlab.wall_clock.time.time_ns', return_value=raw * 1000):
            engine.step()
            self.assertEqual(engine.wall_time(), MICROSECONDS)
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code']), (4, 95))
        self.assertIn('AOI:LabScale/Logic, GSV:', fault['detail'])
        self.assertEqual(engine.memory.read('SpeedCommand'), 51)

    def test_null_gsv_after_ssv_in_authored_prescan_rolls_back_clock(self):
        from test_gsv_wall_clock import MICROSECONDS, WORDS

        engine = self.engine(mutate=lambda root: aoi_clock_then_null_read_fixture(root, WORDS, prescan=True))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabIndex', 1)
        saved = copy.deepcopy((memory.values, memory.frames))
        before = engine.wall_clock_state
        raw = MICROSECONDS + 10_000_000
        with patch('logixlab.wall_clock.time.time_ns', return_value=raw * 1000):
            with self.assertRaisesRegex(ModelError, 'Prescan rolled back:.*Type 4 Code 95'):
                engine.enter_run()
            self.assertEqual(engine.wall_time(), raw)
        self.assertEqual((memory.values, memory.frames), saved)
        self.assertEqual(engine.wall_clock_state, before)
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertIsNone(engine._wall_clock_pending)

    def test_false_gsv_and_ssv_skip_null_clock_operands(self):
        for opcode in ('GSV', 'SSV'):
            with self.subTest(opcode=opcode):
                self.setUp()
                work = f'XRP(Optional){opcode}(WallClockTime,,CurrentValue,Optional[0])'
                engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(root, work=work))
                self.assertEqual(engine.blockers, [])
                before = engine.wall_clock_state
                engine.memory.write('StartPB', True)
                engine.step()
                self.assertEqual(engine.wall_clock_state, before)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_omitted_authored_prescan_clock_addresses_preserve_words_and_time(self):
        from test_gsv_wall_clock import FIELDS, MICROSECONDS, WORDS

        for opcode, expected, saved, raw, following in (
            ('GSV', [77, *FIELDS, 88, 99], [77] * 8 + [88, 99], MICROSECONDS, ''),
            ('SSV', [77, *FIELDS, *WORDS], [77, *FIELDS, 88, 99], MICROSECONDS + 10_000_000,
             'GSV(WallClockTime,,CurrentValue,ClockData[8])'),
        ):
            with self.subTest(opcode=opcode), patch('logixlab.wall_clock.time.time_ns', return_value=raw * 1000):
                self.setUp()
                work = f'{opcode}(WallClockTime,,DateTime,ClockData[Selectors[Index]])' + following
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_clock_fixture(root, work, saved))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertEqual(memory.read('LabClockWords'), saved)
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertEqual(engine.wall_time(), raw)
                self.assertIsNone(engine.wall_clock_state.last_set_cst_us)
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabClockWords'), expected)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual(engine.wall_time(), MICROSECONDS)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_clock_preview_does_not_publish_setting_or_consume_update_interval(self):
        from logixlab.runtime import Engine
        from test_gsv_wall_clock import FIELDS, MICROSECONDS, WORDS

        saved = [77, *FIELDS, 88, 99]
        work = ('SSV(WallClockTime,,DateTime,ClockData[Selectors[Index]])'
                'GSV(WallClockTime,,CurrentValue,ClockData[8])')
        original = self.engine(mutate=lambda root: omitted_authored_prescan_clock_fixture(root, work, saved))
        starting = copy.deepcopy(original.project.initial)
        starting['labselectors'][1] = 1
        raw = MICROSECONDS + 10_000_000
        with patch('logixlab.wall_clock.time.time_ns', return_value=raw * 1000):
            engine = Engine(original.project, starting_values=starting, defer_prescan=True,
                            coordinated_clock=original.coordinated_clock)
            self.assertEqual(engine.blockers, [])
            self.assertEqual(engine.memory.read('LabClockWords'), saved)
            self.assertEqual(engine.memory.read('LabValues'), [12, 13])
            self.assertEqual(engine.wall_time(), raw)
            self.assertIsNone(engine.wall_clock_state.last_set_cst_us)
            self.assertIsNone(engine._wall_clock_pending)

            engine.enter_run()
            self.assertEqual(engine.memory.read('LabClockWords'), [77, *FIELDS, *WORDS])
            self.assertEqual(engine.wall_time(), MICROSECONDS)

    def test_late_authored_prescan_fault_discards_staged_clock_setting(self):
        from test_gsv_wall_clock import FIELDS, MICROSECONDS

        work = ('SSV(WallClockTime,,DateTime,ClockData[Selectors[Index]])'
                'GSV(WallClockTime,,DateTime,ClockData[Selectors[Index]+8])')
        saved = [77, *FIELDS, 88, 99]
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_clock_fixture(root, work, saved))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.write('LabValues[0]', 12)
        initial = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        clock_before = engine.wall_clock_state
        count = engine.prescan_count
        raw = MICROSECONDS + 10_000_000
        with patch('logixlab.wall_clock.time.time_ns', return_value=raw * 1000):
            with self.assertRaisesRegex(ModelError, r'Prescan rolled back:.*modeled array/member boundary'):
                engine.enter_run()
            self.assertEqual(engine.wall_time(), raw)
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), initial)
        self.assertEqual(engine.wall_clock_state, clock_before)
        self.assertIsNone(engine._wall_clock_pending)
        self.assertEqual(engine.prescan_count, count)

    def test_nested_aoi_clock_short_window_keeps_scan_rollback(self):
        for opcode in ('GSV', 'SSV'):
            with self.subTest(opcode=opcode):
                self.setUp()
                work = f'{opcode}(WallClockTime,,DateTime,ClockData[Index])'
                engine = self.engine(mutate=lambda root: nested_aoi_clock_fault_fixture(root, work, [77] * 9))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('LabIndex', 8)
                memory.write('StartPB', True)
                before = copy.deepcopy(memory.values)
                previous = engine.wall_clock_state
                with self.assertRaisesRegex(ModelError, 'modeled array/member boundary'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual(engine.wall_clock_state, previous)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_nested_aoi_pid_array_fault_preserves_output_and_solver_history(self):
        work = 'PID(RecordData,Samples[1],0,Outputs[Index],0,0,0)MOV(13,Scaled)'
        engine = self.engine(mutate=lambda root: nested_aoi_stateful_fault_fixture(root, 'PID', work))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabValues[1]', 12)
        memory.write('StartPB', True)
        engine.step()
        self.assertEqual(memory.read('LabOutputs'), [57, 88])
        self.assertEqual(memory.read('Loop.DATA[0]'), 19)
        before = copy.deepcopy((memory.read('Loop'), engine.last_timer))
        memory.write('LabIndex', 2)
        memory.write('SpeedCommand', 50)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
        self.assertIn('AOI:LabScale/Logic, PID: Array index outside bounds', fault['detail'])
        self.assertEqual((memory.read('Loop'), engine.last_timer), before)
        self.assertEqual(memory.read('LabOutputs'), [57, 88])
        self.assertEqual(memory.read('SpeedCommand'), 51)
        engine.step()
        self.assertEqual(memory.read('LabOutputs'), [76, 88])
        self.assertEqual(memory.read('Loop.DATA[0]'), 38)
        self.assertEqual(memory.read('SpeedCommand'), 125)

    def test_omitted_authored_prescan_pid_preserves_the_interrupted_call(self):
        for instruction, solved, outputs in (
            ('PID(Loops[0],Samples[Selectors[Index]],0,Outputs[0],0,0,0)', 0, [56, 88]),
            ('PID(Loops[0],Samples[1],0,Outputs[Selectors[1]],0,0,0)', 0, [77, 56]),
            ('PID(Loops[Selectors[1]],Samples[1],0,Outputs[1],0,0,0)', 1, [77, 56]),
            ('PID(Loops[0],Samples[1],0,Outputs[0],0,Samples[1].[Selectors[Index]],Samples[0])',
             0, [56, 88]),
            ('AFI()PID(Loops[Selectors[1]],Samples[Selectors[Index]+1],0,Outputs[0],0,0,0)',
             None, [77, 88]),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_pid_fixture(root, instruction))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                saved = engine.project.initial['loop']
                self.assertEqual(memory.read('Loop'), saved)
                self.assertEqual(memory.read('LabOutputs'), [77, 88])
                self.assertFalse(engine.last_timer)
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabOutputs'), outputs)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                if solved is None:
                    self.assertEqual(memory.read('Loop'), [saved[0], saved[1] | dict(CTL=0)])
                    self.assertFalse(engine.last_timer)
                else:
                    self.assertEqual(memory.read(f'Loop[{1 - solved}]'), saved[1 - solved])
                    self.assertTrue(memory.read(f'Loop[{solved}].INI'))
                    self.assertEqual(memory.read(f'Loop[{solved}].DATA[0]'), 18.5)
                    self.assertEqual(set(engine.last_timer), {('RLL-PID', 'loop', (solved,))})
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_omitted_authored_prescan_pid_keeps_previous_solver_sample(self):
        prior = 'PID(Loops[0],Samples[1],0,Outputs[0],0,0,0)'
        interrupted = 'PID(Loops[1],Samples[1],0,Outputs[Selectors[Index]],0,0,0)'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_pid_fixture(root, prior + interrupted))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        self.assertEqual(memory.read('LabOutputs'), [56, 88])
        self.assertEqual(memory.read('Loop[1]'), engine.project.initial['loop'][1])
        self.assertEqual(set(engine.last_timer), {('RLL-PID', 'loop', (0,))})
        self.assertEqual(engine.last_timer[('RLL-PID', 'loop', (0,))]['integral'], 18.5)

        memory.write('LabSelectors[1]', 1)
        engine.enter_run()
        self.assertEqual(memory.read('LabOutputs'), [56, 56])
        self.assertEqual(memory.read('SpeedCommand'), 61)
        self.assertEqual(set(engine.last_timer), {('RLL-PID', 'loop', (0,)), ('RLL-PID', 'loop', (1,))})

    def test_authored_prescan_pid_still_requires_known_values_and_disjoint_live_operands(self):
        for cv, pv, diagnostic in (
            ('Outputs[0]', 'Selectors[Index]', 'Prescan rolled back:.*Unknown'),
            ('Loops[0].OUT', 'Samples[1]', 'operands cannot overlap'),
        ):
            with self.subTest(cv=cv, pv=pv):
                self.setUp()
                work = f'PID(Loops[0],{pv},0,{cv},0,0,0)'
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_pid_fixture(root, work))
                self.assertEqual(len(engine.blockers), 1)
                self.assertRegex(engine.blockers[0], diagnostic)
                self.assertEqual(engine.memory.read('Loop'), engine.project.initial['loop'])
                self.assertEqual(engine.prescan_count, 0)

        self.setUp()
        work = 'PID(Loops[0],Samples[1],0,Loops[Selectors[Index]].OUT,0,0,0)'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_pid_fixture(root, work))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        engine.enter_run()
        self.assertEqual(memory.read('Loop[1].OUT'), 55.5)
        self.assertEqual(memory.read('SpeedCommand'), 61)

        memory.write('LabSelectors[1]', 0)
        before = copy.deepcopy((memory.values, engine.last_timer))
        with self.assertRaisesRegex(ModelError, r'Prescan rolled back:.*operands cannot overlap'):
            engine.enter_run()
        self.assertEqual((memory.values, engine.last_timer), before)

    def test_authored_prescan_alarms_defer_reached_omitted_indices_before_consuming_ack(self):
        cases = (
            ('ALMD', 'MotorAlarm', 'OperAck', 'InAlarm', True,
             'ALMD(RecordData,Samples[1].[Selectors[Index]],0,0,0)'),
            ('ALMD', 'MotorAlarm', 'OperAck', 'InAlarm', False,
             'AFI()ALMD(RecordData,Samples[1].[Selectors[Index]],0,0,0)'),
            ('ALMA', 'PressureAlarm', 'OperAckAll', 'HInAlarm', True,
             'ALMA(RecordData,Samples[Selectors[Index]-1],0,0,0)'),
            ('ALMA', 'PressureAlarm', 'OperAckAll', 'HInAlarm', True,
             'ALMA(RecordData,Samples[0],Samples[1].[Selectors[Index]],0,0)'),
        )
        for name, tag, command, active, power, instruction in cases:
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_alarm_fixture(
                    root, name, instruction))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertEqual(memory.read(tag), engine.project.initial[tag.lower()])
                self.assertTrue(memory.read(f'{tag}.{command}'))
                self.assertFalse(engine.last_timer)
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertFalse(memory.read(f'{tag}.{command}'))
                self.assertEqual(memory.read(f'{tag}.{active}'), power)
                self.assertEqual(memory.read(f'{tag}.EnableOut'), power)
                self.assertEqual(set(engine.last_timer), {(name, tag.lower())})
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_alma_preserves_an_earlier_qualification_sample(self):
        work = ('ALMA(RecordData,Samples[0],0,0,0)OTL(RecordData.OperAckAll)'
                'ALMA(RecordData,Samples[Selectors[Index]-1],0,0,0)')
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_alarm_fixture(root, 'ALMA', work, preset=20))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        history = engine.last_timer[('ALMA', 'pressurealarm')]
        self.assertEqual(history.high, (0, False))
        self.assertEqual(memory.read('PressureAlarm.In'), 89)
        self.assertTrue(memory.read('PressureAlarm.OperAckAll'))
        self.assertFalse(memory.read('PressureAlarm.HInAlarm'))
        self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])

        memory.write('LabSelectors[1]', 1)
        engine.enter_run()
        self.assertEqual(engine.last_timer[('ALMA', 'pressurealarm')].high, history.high)
        self.assertFalse(memory.read('PressureAlarm.OperAckAll'))
        self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_false_alma_skips_missing_input_and_command_addresses(self):
        work = 'AFI()ALMA(RecordData,Samples[Selectors[Index]],Samples[1].[Selectors[Index]],0,0)'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_alarm_fixture(root, 'ALMA', work))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        saved = engine.project.initial['pressurealarm']
        self.assertEqual(memory.read('PressureAlarm'), saved | dict(EnableIn=False, EnableOut=False))
        self.assertTrue(memory.read('PressureAlarm.OperAckAll'))
        self.assertFalse(engine.last_timer)
        self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_alarms_still_need_required_values_at_known_addresses(self):
        for name, tag, instruction in (
            ('ALMD', 'motoralarm', 'ALMD(RecordData,Selectors[Index].0,0,0,0)'),
            ('ALMA', 'pressurealarm', 'ALMA(RecordData,Selectors[Index],0,0,0)'),
        ):
            with self.subTest(name=name):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_alarm_fixture(
                    root, name, instruction))
                self.assertEqual(len(engine.blockers), 1)
                self.assertRegex(engine.blockers[0], r'Prescan rolled back:.*Unknown.*Selectors')
                self.assertEqual(engine.memory.read(tag), engine.project.initial[tag])
                self.assertEqual(engine.memory.read('LabValues'), [12, 13])
                self.assertEqual(engine.prescan_count, 0)

    def test_nested_aoi_digital_alarm_command_fault_defers_operator_ack(self):
        work = 'LES(Index,2)ALMD(RecordData,Samples[Index].0,0,0,0)'
        engine = self.engine(mutate=lambda root: nested_aoi_stateful_fault_fixture(root, 'ALMD', work))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('StartPB', True)
        for _ in range(3):
            engine.step()
        self.assertTrue(memory.read('MotorAlarm.InAlarmUnack'))
        memory.write('MotorAlarm.OperAck', True)
        memory.write('LabIndex', 2)
        before = copy.deepcopy((memory.read('MotorAlarm'), engine.last_timer))
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
        self.assertIn('AOI:LabScale/Logic, ALMD: Array index outside bounds', fault['detail'])
        self.assertEqual((memory.read('MotorAlarm'), engine.last_timer), before)
        self.assertTrue(memory.read('MotorAlarm.OperAck'))
        engine.step()
        self.assertTrue(memory.read('MotorAlarm.Acked'))
        self.assertFalse(memory.read('MotorAlarm.OperAck'))
        self.assertEqual(memory.read('MotorAlarm.AlarmCount'), 1)

    def test_nested_aoi_analog_alarm_array_fault_preserves_qualification(self):
        work = 'ALMA(RecordData,Samples[Index+1],0,0,0)'
        engine = self.engine(mutate=lambda root: nested_aoi_stateful_fault_fixture(root, 'ALMA', work))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('StartPB', True)
        memory.write('LabValues[1]', 90)
        engine.step()
        self.assertFalse(memory.read('PressureAlarm.HInAlarm'))
        before = copy.deepcopy((memory.read('PressureAlarm'), engine.last_timer))
        memory.write('LabIndex', 2)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
        self.assertIn('AOI:LabScale/Logic, ALMA: Array index outside bounds', fault['detail'])
        self.assertEqual((memory.read('PressureAlarm'), engine.last_timer), before)
        engine.step()
        self.assertTrue(memory.read('PressureAlarm.HInAlarm'))
        self.assertTrue(memory.read('PressureAlarm.HHInAlarm'))
        self.assertEqual(memory.read('PressureAlarm.HAlarmCount'), 1)

    def test_nested_aoi_queue_position_past_len_keeps_scan_rollback(self):
        work = 'FFU(Window[0],Samples[1],RecordData[0],?,?)'
        engine = self.engine(mutate=lambda root:nested_aoi_queue_unload_fault_fixture(root, work))
        self.assertEqual(engine.blockers, [])
        engine.enter_run()
        engine.memory.write('LabRecords[0].EU', False)
        engine.memory.write('LabRecords[0].POS', 3)
        engine.memory.write('StartPB', True)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'POS beyond LEN'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 0)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_nested_aoi_negative_file_cursors_recover_with_instruction_specific_state(self):
        cases = (
            ('SRT(Window[1],0,RecordData[0],?,?)', 'POS', [99, 2, 4, 6, 77], 11.0, 0),
            ('STD(Window[1],0,StatsResult[0],RecordData[0],?,?)', 'LEN', [99, 6, 2, 4, 77], 2.0, 3),
            ('FAL(RecordData[0],?,?,ALL,Window[RecordData[0].POS+1],30)', 'LEN', [99, 30, 30, 30, 77], 11.0, 2),
            ('FSC(RecordData[0],?,?,ALL,Window[RecordData[0].POS+1]=2)', 'POS', [99, 6, 2, 4, 77], 11.0, 1),
        )
        for work, member, queue, statistic, position in cases:
            with self.subTest(instruction=work):
                self.setUp()
                opcode = work[:3]
                engine = self.engine(mutate=lambda root: nested_aoi_file_cursor_fault_fixture(root, work, member))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                memory = engine.memory
                before = copy.deepcopy(memory.read('LabRecords'))
                memory.write(f'LabRecords[0].{member}', -1)
                memory.write('StartPB', True)
                memory.write('SpeedCommand', 50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 21, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {opcode} requires nonnegative LEN/POS', fault['detail'])
                self.assertEqual(memory.read('CapturedFault'), 1376260)
                self.assertEqual(memory.read('FaultWords[3]'), -1)
                self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
                self.assertEqual(memory.read('LabStats'), [11.0, 22.0])
                self.assertEqual(memory.read('SpeedCommand'), 51)
                self.assertEqual(memory.read('LabRecords'), [before[0] | dict(ER=opcode == 'SRT'), before[1]])
                self.assertIs(memory.read('FaultWitness'), opcode == 'SRT')
                if opcode == 'SRT':
                    engine.step()
                    self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
                    memory.write('LabRecords[0].ER', False)
                engine.step()
                self.assertEqual(memory.read('LabQueue'), queue)
                self.assertEqual(memory.read('LabStats'), [statistic, 22.0])
                self.assertEqual(memory.read('LabRecords[0].POS'), position)
                self.assertIs(memory.read('LabRecords[0].FD'), opcode == 'FSC')

    def test_nested_aoi_negative_inc_length_preserves_pending_edge_and_progress(self):
        for opcode, operands, first, second in (
            ('FAL', 'Window[RecordData[0].POS+1],Window[RecordData[0].POS+1]+1',
             [99, 7, 2, 4, 77], [99, 7, 3, 4, 77]),
            ('FSC', 'Window[RecordData[0].POS+1]=2', [99, 6, 2, 4, 77], [99, 6, 2, 4, 77]),
        ):
            with self.subTest(opcode=opcode):
                self.setUp()
                work = f'[XIC(Samples[1].0){opcode}(RecordData[0],?,?,INC,{operands}),NOP()]'
                engine = self.engine(mutate=lambda root: nested_aoi_file_cursor_fault_fixture(root, work, 'LEN'))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('StartPB', True)
                engine.step()
                self.assertEqual(memory.read('LabRecords[0].POS'), 0)
                self.assertEqual(memory.read('LabQueue'), first)
                memory.write('LabValues[1]', 12)
                engine.step()
                self.assertFalse(memory.read('LabRecords[0].EN'))
                progress = engine._file_incremental.copy()
                self.assertEqual(progress, {('labrecords', (0,))})
                memory.write('LabRecords[0].LEN', -1)
                memory.write('LabValues[1]', 13)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 21, 'LABWRAPPER'))
                self.assertEqual(engine._file_incremental, progress)
                self.assertEqual(memory.read('LabQueue'), first)
                self.assertEqual(memory.read('LabRecords[0].POS'), 0)
                self.assertFalse(memory.read('LabRecords[0].EN'))
                engine.step()
                self.assertEqual(memory.read('LabQueue'), second)
                self.assertEqual(memory.read('LabRecords[0].POS'), 1)
                self.assertIs(memory.read('LabRecords[0].FD'), opcode == 'FSC')

    def test_uncleared_nested_aoi_negative_file_cursor_rolls_back(self):
        for work in ('SRT(Window[1],0,RecordData[0],?,?)', 'FAL(RecordData[0],?,?,ALL,Window[0],99)'):
            with self.subTest(instruction=work):
                self.setUp()
                engine = self.engine(mutate=lambda root: nested_aoi_file_cursor_fault_fixture(
                    root, work, 'POS', fault_code=20))
                self.assertEqual(engine.blockers, [])
                engine.memory.write('LabRecords[0].POS', -1)
                engine.memory.write('StartPB', True)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError, 'Program fault 4/21.*without clearing'):
                    engine.step()
                self.assertEqual(engine.memory.values, before)
                self.assertEqual(engine.scan_count, 0)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_nested_aoi_scalar_errors_roll_back_without_handler(self):
        for work,index,cause in (
            ('DIV(Samples[0],Index,Scaled)', 0, 'AOI parameter SpeedCommand: Nonfinite REAL cannot be stored in DINT'),
            ('MUL(2147483647,2,Samples[1])', 0, 'DINT overflow'),
            ('CPT(Scaled,Samples[1]/Index)', 0, 'divide by zero'),
            ('FRD(16#FFFFFFFFFFFFFFFFUL,Samples[0])', 0, 'DINT overflow'),
            ('SIZE(Samples,Index,Scaled)', 1, 'SIZE dimension exceeds array rank'),
            ('LN(-1,Scaled)', 0, 'LN outside the finite'),
            ('LN(-1.0L,Samples[1])', 0, 'LN outside the finite LREAL'),
            ('XPY(2L,64,Samples[0])', 0, 'DINT overflow in XPY'),
        ):
            with self.subTest(work=work):
                self.setUp()
                engine = self.engine(mutate=lambda root:nested_aoi_array_fault_fixture(root,work=work))
                self.assertEqual(engine.blockers,[])
                engine.memory.write('StartPB',True)
                engine.memory.write('LabIndex',index)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError,cause):
                    engine.step()
                self.assertEqual(engine.memory.values,before)
                self.assertEqual(engine.scan_count,0)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_nested_aoi_record_copy_and_fill_resolve_addresses_before_writing(self):
        for work,expected in (
            ('COP(RecordData[Index+1],RecordData[0],1)', [31,31]),
            ('FLL(0,RecordData[Index+1],1)', [7,0]),
        ):
            with self.subTest(work=work):
                self.setUp()

                def setup(root):
                    nested_aoi_record_fault_fixture(root, 'TIMER', work+'MOV(13,Scaled)', ACC=7)

                engine=self.engine(mutate=setup)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('StartPB',True)
                engine.memory.write('LabIndex',1)
                engine.memory.write('LabRecords[1].ACC',31)
                engine.step()
                fault=engine.last_cleared_program_fault
                self.assertEqual((fault['code'],fault['instruction']),(20,'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {work[:3]}: Array index outside bounds',fault['detail'])
                self.assertEqual([engine.memory.read(f'LabRecords[{i}].ACC') for i in range(2)],[7,31])
                engine.step()
                self.assertEqual([engine.memory.read(f'LabRecords[{i}].ACC') for i in range(2)],expected)

    def test_nested_aoi_timer_array_fault_preserves_record_and_execution_time(self):
        for name in ('TON', 'TOF', 'RTO'):
            with self.subTest(instruction=name):
                self.setUp()
                # TOF must keep running with false incoming power inside the enabled AOI.
                gate = 'AFI()' if name == 'TOF' else ''
                work = f'{gate}{name}(RecordData[Index+1],?,?)MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_record_fault_fixture(root, 'TIMER', work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write('LabRecords[1].ACC', 4)
                engine.memory.write('LabRecords[1].DN', name == 'TOF')
                engine.memory.write('StartPB', True)
                engine.step(dt=10)
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                clock = engine.last_timer.copy()
                self.assertIn(('labrecords', (1,)), clock)
                engine.memory.write('LabIndex', 2)
                engine.memory.write('SpeedCommand', 50)
                engine.step(dt=10)
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {name}: Array index outside bounds', fault['detail'])
                self.assertEqual(engine.memory.read('LabRecords'), before)
                self.assertEqual(engine.last_timer, clock)
                self.assertEqual(engine.memory.read('LabIndex'), 0)
                self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                engine.step(dt=10)
                self.assertEqual(engine.memory.read('LabRecords[1].ACC'), before[1]['ACC']+20)
                self.assertEqual(engine.memory.read('LabRecords')[0], before[0])
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_counter_array_fault_keeps_first_valid_edge(self):
        for name, edge, delta in (('CTU','CU',1), ('CTD','CD',-1)):
            with self.subTest(instruction=name):
                self.setUp()
                work = f'{name}(RecordData[Index+1],?,?)MOV(RecordData[1].ACC,Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_record_fault_fixture(root, 'COUNTER', work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write(f'LabRecords[1].{edge}', False)
                engine.memory.write('LabIndex', 2**31-1)
                engine.memory.write('StartPB', True)
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['code'], fault['instruction']), (20, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabScale/Logic, {name}: DINT overflow in subscript', fault['detail'])
                self.assertEqual(engine.memory.read('LabRecords'), before)
                self.assertEqual(engine.memory.read('LabIndex'), 0)
                engine.step()
                self.assertTrue(engine.memory.read(f'LabRecords[1].{edge}'))
                self.assertEqual(engine.memory.read('LabRecords[1].ACC'), before[1]['ACC']+delta)
                engine.step()
                self.assertEqual(engine.memory.read('LabRecords[1].ACC'), before[1]['ACC']+delta)
                self.assertEqual(engine.memory.read('LabRecords')[0], before[0])
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_nested_aoi_reset_array_fault_preserves_records_and_control_progress(self):
        for dtype in ('TIMER', 'COUNTER', 'CONTROL'):
            with self.subTest(dtype=dtype):
                self.setUp()
                work = 'XIC(Samples[1].0)RES(RecordData[Index+1])MOV(13,Scaled)'
                engine = self.engine(mutate=lambda root:nested_aoi_record_fault_fixture(root, dtype, work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                engine.memory.write('LabIndex', 2)
                engine.memory.write('StartPB', True)
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                selected, sibling = ('labrecords', (1,)), ('labrecords', (0,))
                progress = {selected, sibling} if dtype == 'CONTROL' else set()
                engine._file_incremental.update(progress)
                engine._file_arithmetic_retry.update(progress)
                engine.memory.write('LabValues[1]', 12)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(engine.memory.read('LabIndex'), 2)
                self.assertEqual(engine.memory.read('LabRecords'), before)
                self.assertEqual(engine._file_incremental, progress)
                self.assertEqual(engine._file_arithmetic_retry, progress)
                engine.memory.write('LabValues[1]', 13)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['code'], fault['instruction']), (20, 'LABWRAPPER'))
                self.assertIn('AOI:LabScale/Logic, RES: Array index outside bounds', fault['detail'])
                self.assertEqual(engine.memory.read('LabRecords'), before)
                self.assertEqual(engine._file_incremental, progress)
                self.assertEqual(engine._file_arithmetic_retry, progress)
                engine.step()
                retained, cleared = ('LEN','POS') if dtype == 'CONTROL' else ('PRE','ACC')
                self.assertEqual(engine.memory.read('LabRecords')[1], {
                    field: value if field == retained else 0 if field == cleared else False
                    for field, value in before[1].items()
                })
                self.assertEqual(engine.memory.read('LabRecords')[0], before[0])
                self.assertEqual(engine._file_incremental, progress-{selected})
                self.assertEqual(engine._file_arithmetic_retry, progress-{selected})

    def test_nested_aoi_negative_timer_value_recovery_preserves_the_last_execution(self):
        for opcode in ('TON', 'TOF', 'RTO'):
            for member, correction in (('PRE', 100), ('ACC', 4)):
                with self.subTest(opcode=opcode, member=member):
                    self.setUp()
                    engine = self.engine(mutate=lambda root: nested_aoi_timer_value_fault_fixture(
                        root, opcode, member))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    memory.write('StartPB', True)
                    engine.step()
                    if opcode == 'TOF':
                        memory.write('LabValues[1]', 12)
                    engine.step()
                    expected = copy.deepcopy(memory.read('LabRecords'))
                    expected[1][member] = correction
                    clock = engine.last_timer.copy()
                    prior_result = memory.read('NestedScale.Result')
                    memory.write(f'LabRecords[1].{member}', -1)
                    memory.write('SpeedCommand', 50)
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 34, 'LABWRAPPER'))
                    self.assertIn(f'AOI:LabScale/Logic, {opcode}: TIMER.{member} is negative', fault['detail'])
                    self.assertEqual(memory.read('CapturedFault'), 2228228)
                    self.assertEqual(memory.read('LabIndex'), -1)
                    self.assertEqual(memory.read('LabRecords'), expected)
                    self.assertEqual(engine.last_timer, clock)
                    self.assertEqual(memory.read('SpeedCommand'), 51)
                    self.assertEqual(memory.read('NestedScale.Result'), 7)
                    self.assertNotEqual(prior_result, 7)
                    engine.step()
                    self.assertEqual(memory.read('LabRecords[1].ACC'), expected[1]['ACC'] + 20)
                    self.assertEqual(memory.read('LabRecords[0]'), expected[0])
                    self.assertIs(engine.last_cleared_program_fault, fault)

    def test_uncleared_nested_aoi_negative_timer_value_rolls_back(self):
        engine = self.engine(mutate=lambda root: nested_aoi_timer_value_fault_fixture(
            root, 'TON', 'PRE', fault_code=20))
        self.assertEqual(engine.blockers, [])
        engine.enter_run()
        engine.memory.write('StartPB', True)
        engine.memory.write('LabRecords[1].PRE', -1)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'Program fault 4/34.*without clearing'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 0)
        self.assertFalse(engine.last_timer)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_invalid_fill_length_in_aoi_rolls_back_without_handler(self):
        work='FLL(28,Samples[0],Index)MOV(Samples[1],Scaled)'
        engine=self.engine(mutate=lambda root:nested_aoi_array_fault_fixture(root,work=work))
        self.assertEqual(engine.blockers,[])
        engine.memory.write('StartPB',True)
        engine.memory.write('LabIndex',-1)
        before=copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError,'FLL length must be an integer'):
            engine.step()
        self.assertEqual(engine.memory.values,before)
        self.assertEqual(engine.scan_count,0)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_code_95_from_nested_aoi_resumes_after_outer_call(self):
        work_items = ('MOV(Optional[0],Scaled)', 'MOV(40,Optional[0])',
                      'XIC(Optional[0].0)', 'XIO(Optional[0].0)',
                      'OTL(Optional[0].0)', 'OTU(Optional[0].0)',
                      'EQU(Optional[0],1)', 'NEQ(1,Optional[0])',
                      'LES(Optional[0],1)', 'LEQ(Optional[0],1)',
                      'GRT(Optional[0],1)', 'GEQ(Optional[0],1)',
                      'LIM(0,Optional[0],100)', 'MEQ(Optional[0],0,0)',
                      'CMP(Optional[0] > 0)', 'CMP(Optional[0] = Optional[0])',
                      'CPT(Samples[1],Optional[0]+1)', 'CPT(Optional[0],100)',
                      'ADD(Optional[0],1,Samples[1])', 'DIV(8,0,Optional[0])',
                      'NEG(Optional[0],Samples[1])', 'NOT(Optional[0],Samples[1])',
                      'XOR(Optional[0],Optional[0],Samples[1])',
                      'SQR(Optional[0],Samples[1])', 'XPY(2,Optional[0],Samples[1])',
                      'COP(Optional[0],Samples[0],2)', 'CPS(Samples[0],Optional[0],2)',
                      'COP(Samples[0],Samples[0],Optional[0])',
                      'FLL(Optional[0],Samples[0],2)', 'FLL(7,Optional[0],2)', 'FLL(7,Samples[0],Optional[0])',
                      'SIZE(Optional,0,Samples[1])', 'SIZE(Samples,Optional[0],Samples[1])',
                      'SIZE(Samples,0,Optional[0])', 'TRN(4.2,Optional[0])',
                      'MVM(Optional[0],255,Samples[1])', 'MVM(255,Optional[0],Samples[1])',
                      'MVM(255,255,Optional[0])', 'MVM(Optional[0],0,Samples[1])',
                      'BTD(Optional[0],0,Samples[1],8,8)', 'BTD(17,0,Optional[0],8,8)',
                      'FRD(Optional[0],Samples[1])', 'FRD(16#1234,Optional[0])',
                      'TOD(Optional[0],Samples[1])', 'TOD(45,Optional[0])',
                      'SWPB(Optional[0],REVERSE,Samples[1])', 'SWPB(Samples[0],REVERSE,Optional[0])')
        cases = [(work, 'DINT') for work in work_items]
        cases.extend((('ISNAN(Optional[0])', 'REAL'), ('ISINF(Optional[0])', 'REAL'),
                      ('TRN(Optional[0],Samples[1])', 'REAL')))
        for work, dtype in cases:
            with self.subTest(work=work):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(
                    root, work=work, optional_dtype=dtype))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('SpeedCommand', 50)
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code']), (4, 95))
                self.assertEqual(fault['instruction'], 'LABWRAPPER')
                opcode = work.partition('(')[0]
                self.assertIn(f'AOI:LabScale/Logic, {opcode}:', fault['detail'])
                self.assertEqual(fault['handler'], {'routine': 'MainProgram/RecoverMove', 'status': 'cleared'})
                self.assertEqual(memory.read('CapturedFault'), (95 << 16) | 4)
                self.assertEqual(memory.read('SpeedCommand'), 51)
                self.assertEqual(memory.read('SpeedSetpoint'), 91)
                self.assertEqual(memory.read('NestedScale.Result'), 7.0)
                self.assertEqual(memory.read('NestedScale.Core.Result'), 73.0)
                self.assertEqual(memory.read('LabValues'), [88, 13])
                event = next(e for row in engine.trace for e in row['events'] if e.get('recovered_fault'))
                self.assertTrue(event['out'])
                self.assertEqual(event['recovered_fault'], {'type': 4, 'code': 95})

    def test_code_95_from_null_string_operands_preserves_destination_data(self):
        cases = (
            ('CONCAT(TextResult[0],Optional[0],TextResult[0])', 'STRING'),
            ('MID(Optional[0],2,2,TextResult[0])', 'STRING'),
            ('MID(TextSource[0],Optional[0],2,TextResult[0])', 'DINT'),
            ('FIND(TextSource[0],Optional[0],1,Positions[0])', 'STRING'),
            ('FIND(TextSource[0],TextSource[1],1,Optional[0])', 'DINT'),
            ('INSERT(TextSource[0],Optional[0],2,TextResult[0])', 'STRING'),
            ('DELETE(TextSource[0],2,1,Optional[0])', 'STRING'),
            ('LOWER(Optional[0],TextResult[0])', 'STRING'),
            ('UPPER(TextSource[0],Optional[0])', 'STRING'),
            ('DTOS(Optional[0],TextResult[0])', 'DINT'),
            ('STOD(TextSource[0],Optional[0])', 'DINT'),
            ('STOD(Optional[0],Positions[0])', 'STRING'),
            ('STOR(TextSource[0],Optional[0])', 'REAL'),
            ('STOR(Optional[0],RealValues[0])', 'STRING'),
            ('RTOS(RealValues[0],Optional[0])', 'STRING'),
            ('RTOS(Optional[0],TextResult[0])', 'REAL'),
        )
        for work, dtype in cases:
            with self.subTest(work=work):
                self.setUp()
                engine = self.engine(mutate=lambda root: nested_aoi_string_fault_fixture(
                    root, work, optional_dtype=dtype))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write_string('LabText[0]', '12.5')
                watched = ('LabText', 'LabTextResults', 'LabPositions', 'LabReals')
                before = copy.deepcopy([memory.read(tag) for tag in watched])
                memory.write('StartPB', True)
                memory.write('SpeedCommand', 50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                opcode = work.partition('(')[0]
                self.assertIn(f'AOI:LabScale/Logic, {opcode}:', fault['detail'])
                self.assertEqual([memory.read(tag) for tag in watched], before)
                self.assertEqual(memory.read('LabValues[0]'), 88)
                self.assertEqual(memory.read('SpeedCommand'), 51)

    def test_false_string_operations_skip_null_operands(self):
        cases = (('INSERT(TextSource[0],Optional[0],2,TextResult[0])', 'STRING'),
                 ('LOWER(Optional[0],TextResult[0])', 'STRING'),
                 ('DTOS(Optional[0],TextResult[0])', 'DINT'))
        for work, dtype in cases:
            with self.subTest(work=work):
                self.setUp()
                engine = self.engine(mutate=lambda root: nested_aoi_string_fault_fixture(
                    root, 'XRP(Optional)' + work, optional_dtype=dtype))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                before = copy.deepcopy(memory.read('LabTextResults'))
                memory.write('StartPB', True)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(memory.read('LabTextResults'), before)

    def test_code_95_from_matching_record_copy_or_fill_preserves_the_array(self):
        cases = (('COP(Optional[0],RecordData[0],2)', 'TIMER'),
                 ('CPS(RecordData[0],Optional[0],2)', 'TIMER'),
                 ('FLL(0,Optional[0],2)', 'TIMER'),
                 ('FLL(Optional[0],RecordData[0],2)', 'DINT'),
                 ('FLL(0,RecordData[0],Optional[0])', 'DINT'))
        for work, dtype in cases:
            with self.subTest(work=work):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(
                    root, work=work, optional_dtype=dtype, record_dtype='TIMER',
                    handler_tail='MOV(LabRecords[0].ACC,LabIndex);'))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('StartPB', True)
                memory.write('SpeedCommand', 50)
                memory.write('LabRecords[0].ACC', 19)
                memory.write('LabRecords[1].ACC', 31)
                saved = copy.deepcopy(memory.read('LabRecords'))
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                opcode = work.partition('(')[0]
                self.assertIn(f'AOI:LabScale/Logic, {opcode}:', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), saved)
                self.assertEqual(memory.read('LabIndex'), 19)
                self.assertEqual(memory.read('SpeedCommand'), 51)

    def test_null_guard_skips_operands_on_false_rungs(self):
        instructions = ('XIC(Optional[0].0)', 'XIO(Optional[0].0)', 'OTL(Optional[0].0)', 'OTU(Optional[0].0)',
                        'EQU(Optional[0],1)', 'CMP(Optional[0] > 0)', 'LIM(0,Optional[0],100)',
                        'MEQ(Optional[0],255,0)', 'CPT(Samples[1],Optional[0]+1)',
                        'ADD(1,2,Optional[0])', 'XOR(Optional[0],0,Samples[1])', 'SQR(Optional[0],Samples[1])',
                        'COP(Optional[0],Samples[0],2)', 'CPS(Samples[0],Optional[0],2)',
                        'FLL(Optional[0],Samples[0],2)', 'SIZE(Optional,0,Samples[1])',
                        'TRN(4.2,Optional[0])', 'MVM(Optional[0],255,Samples[1])',
                        'BTD(17,0,Optional[0],8,8)', 'FRD(Optional[0],Samples[1])',
                        'TOD(45,Optional[0])', 'SWPB(Optional[0],REVERSE,Samples[1])')
        for instruction in instructions:
            with self.subTest(instruction=instruction):
                self.setUp()
                work = f'XRP(Optional){instruction}'
                engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(root, work=work))
                self.assertEqual(engine.blockers, [])
                engine.memory.write('StartPB', True)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(engine.memory.read('LabValues[0]'), 88)

    def test_false_relation_skips_string_type_probe(self):
        engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(
            root, work='XRP(Optional)EQU(Optional[0],1)'))
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StartPB', True)
        with patch.object(engine.extensions, 'is_string', wraps=engine.extensions.is_string) as probe:
            engine.step()
        probe.assert_not_called()

    def test_code_95_from_enable_in_false_keeps_false_rung_power(self):
        cases = (('CLR', 'CLR(Optional[0])'),
                 ('OTE', 'XRP(Optional)OTE(Optional[0].0)'),
                 ('ONS', 'XRP(Optional)ONS(Optional[0].0)'))
        for opcode, work in cases:
            with self.subTest(opcode=opcode):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(
                    root, false_logic=True, false_work=work))
                self.assertEqual(engine.blockers, [])
                engine.memory.write('SpeedCommand', 50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code']), (4, 95))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual(engine.memory.read('SpeedCommand'), 50)
                self.assertEqual(engine.memory.read('NestedScale.Result'), 7.0)
                self.assertFalse(engine.memory.read('NestedScale.EnableOut'))
                event = next(e for row in engine.trace for e in row['events'] if e.get('recovered_fault'))
                self.assertFalse(event['out'])

    def test_code_95_null_pulse_restores_packed_storage_before_handler(self):
        for opcode, prefix, initial in (('OSR', '', 0x52), ('OSF', 'XRP(Optional)', 0x53)):
            with self.subTest(opcode=opcode):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(
                    root, false_logic=True, false_work=f'{prefix}{opcode}(Samples[0].0,Optional[0].0)',
                    handler_tail='MOV(LabValues[0],LabIndex);'))
                self.assertEqual(engine.blockers, [])
                engine.memory.write('LabValues[0]', initial)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code']), (4, 95))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual(engine.memory.read('LabValues[0]'), initial)
                self.assertEqual(engine.memory.read('LabIndex'), initial)

    def test_code_95_from_null_queue_payload_restores_slots_and_edge(self):
        cases = (('FFL', 'Optional[0],Samples[0]', 1, [12, 33], 33, 2, 'EN'),
                 ('LFL', 'Optional[0],Samples[0]', 1, [12, 33], 33, 2, 'EN'),
                 ('FFU', 'Samples[0],Optional[0]', 2, [13, 0], 12, 1, 'EU'),
                 ('LFU', 'Samples[0],Optional[0]', 2, [12, 0], 13, 1, 'EU'))
        for opcode, operands, start, expected, output, finish, edge in cases:
            with self.subTest(opcode=opcode):
                self.setUp()
                work = f'{opcode}({operands},RecordData[0],?,?)'
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_queue_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                for member, value in (('LEN', 2), ('POS', start), (edge, False), ('ER', False)):
                    memory.write(f'LabRecords[0].{member}', value)
                before = copy.deepcopy(memory.read('LabRecords'))
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual(memory.read('LabValues'), [12, 13])
                self.assertEqual(memory.read('LabRecords'), before)
                memory.write('StartPB', False)
                engine.step()
                self.assertEqual(memory.read('LabValues'), expected)
                self.assertEqual(memory.read('LabDest'), [output, 99])
                self.assertEqual(memory.read('LabRecords[0].POS'), finish)
                self.assertTrue(memory.read(f'LabRecords[0].{edge}'))

    def test_code_95_from_null_sequencer_payload_restores_position(self):
        cases = (('SQL', 'Samples[0],Optional[0]', 33, [12, 33], 33, 1),
                 ('SQO', 'Samples[0],-1,Optional[0]', 33, [12, 13], 13, 1),
                 ('SQI', 'Samples[0],-1,Optional[0]', 12, [12, 13], 12, 0))
        for opcode, operands, initial, table, output, position in cases:
            with self.subTest(opcode=opcode):
                self.setUp()
                work = f'{opcode}({operands},RecordData[0],?,?)'
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_queue_fixture(root, work, initial))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                for member, value in (('LEN', 1), ('POS', 0), ('EN', False), ('ER', True)):
                    memory.write(f'LabRecords[0].{member}', value)
                before = copy.deepcopy(memory.read('LabRecords'))
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual(memory.read('LabValues'), [12, 13])
                self.assertEqual(memory.read('LabRecords'), before)
                memory.write('StartPB', False)
                engine.step()
                self.assertEqual(memory.read('LabValues'), table)
                self.assertEqual(memory.read('LabDest[0]'), output)
                self.assertEqual(memory.read('LabRecords[0].POS'), position)
                self.assertFalse(memory.read('LabRecords[0].ER'))

    def test_code_95_from_null_shift_source_restores_controls(self):
        for opcode in ('BSL', 'BSR'):
            with self.subTest(opcode=opcode):
                self.setUp()
                work = f'{opcode}(Samples[0],RecordData[0],Optional[0].0,?)'
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_queue_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('LabRecords[0].LEN', 33)
                memory.write('LabRecords[0].EN', False)
                before = copy.deepcopy(memory.read('LabRecords'))
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code']), (4, 95))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), before)
                self.assertEqual(memory.read('LabValues'), [12, 13])
                memory.write('StartPB', False)
                engine.step()
                self.assertEqual(memory.read('LabRecords[0].POS'), 33)
                self.assertTrue(memory.read('LabRecords[0].EN'))

    def test_unreached_null_queue_and_sequencer_operands_are_skipped(self):
        cases = (
            ('XRP(Optional)FFL(Optional[0],Samples[0],RecordData[0],?,?)', True, 0, False),
            ('XRP(Optional)SQO(Samples[0],-1,Optional[0],RecordData[0],?,?)', True, 0, False),
            ('FFL(Optional[0],Samples[0],RecordData[0],?,?)', True, 0, True),
            ('SQO(Samples[0],0,Optional[0],RecordData[0],?,?)', False, 1, True),
        )
        for work, enabled, expected_position, expected_enable in cases:
            with self.subTest(work=work):
                self.setUp()
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_queue_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                for member, value in (('LEN', 1), ('POS', 0), ('EN', enabled)):
                    engine.memory.write(f'LabRecords[0].{member}', value)
                engine.memory.write('StartPB', True)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(engine.memory.read('LabRecords[0].POS'), expected_position)
                self.assertIs(engine.memory.read('LabRecords[0].EN'), expected_enable)
                self.assertEqual(engine.memory.read('LabValues'), [12, 13])

    def test_false_sqi_skips_null_control_record(self):
        engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(
            root, optional_dtype='CONTROL', work='XRP(Optional)SQI(Samples[0],-1,12,Optional[0],?,?)'))
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StartPB', True)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(engine.memory.read('SpeedSetpoint'), 91)

    def test_code_95_from_null_statistics_operands_preserves_result_and_control(self):
        cases = (('AVE', 'source', 3), ('STD', 'source', 3), ('AVE', 'result', 3),
                 ('STD', 'result', 3), ('AVE', 'control', 3), ('STD', 'result', 5))
        for opcode, operand, length in cases:
            with self.subTest(opcode=opcode, operand=operand, length=length):
                self.setUp()
                source = 'Optional[1]' if operand == 'source' else 'Window[1]'
                result = 'Optional[0]' if operand == 'result' else 'StatsResult[0]'
                control = 'Optional[0]' if operand == 'control' else 'RecordData[0]'
                work = f'{opcode}({source},0,{result},{control},?,?)'
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_statistics_fixture(root, work, operand))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                for member, value in (('LEN', length), ('POS', 0), ('EN', False), ('DN', False), ('ER', False)):
                    memory.write(f'LabRecords[0].{member}', value)
                before = copy.deepcopy(memory.read('LabRecords'))
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), before)
                self.assertEqual(memory.read('LabStats'), [11.0, 22.0])
                self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
                memory.write('LabRecords[0].LEN', 3)
                memory.write('StartPB', False)
                engine.step()
                self.assertEqual(memory.read('LabStats'), [4.0 if opcode == 'AVE' else 2.0, 22.0])
                self.assertEqual(memory.read('LabRecords[0].POS'), 3)
                self.assertTrue(memory.read('LabRecords[0].DN'))

    def test_code_95_from_null_sort_preserves_array_for_retry(self):
        work = 'SRT(Optional[1],0,RecordData[0],?,?)'
        engine = self.engine(mutate=lambda root: switch_aoi_nullable_statistics_fixture(root, work, 'source'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        for member, value in (('LEN', 3), ('POS', 0), ('EN', False), ('DN', False), ('ER', False)):
            memory.write(f'LabRecords[0].{member}', value)
        before = copy.deepcopy(memory.read('LabRecords'))
        memory.write('StartPB', True)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
        self.assertIn('AOI:LabWrapper/EnableInFalse, SRT:', fault['detail'])
        self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
        self.assertEqual(memory.read('LabRecords'), before)
        memory.write('StartPB', False)
        engine.step()
        self.assertEqual(memory.read('LabQueue'), [99, 2, 4, 6, 77])
        self.assertEqual(memory.read('LabRecords[0].POS'), 0)
        self.assertTrue(memory.read('LabRecords[0].DN'))

    def test_code_95_from_null_file_operands_preserves_all_control(self):
        position = 'RecordData[0].POS'
        samples, optional = f'Samples[{position}]', f'Optional[{position}]'
        cases = (('FAL', f'{samples},{optional}'), ('FAL', f'{optional},{samples}'),
                 ('FSC', f'{optional}=13'))
        for opcode, operands in cases:
            with self.subTest(opcode=opcode, operands=operands):
                self.setUp()
                work = f'{opcode}(RecordData[0],?,?,ALL,{operands})'
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_file_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                before = copy.deepcopy(memory.read('LabRecords'))
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), before)
                self.assertEqual(memory.read('LabValues'), [12, 13])
                self.assertEqual(memory.read('LabDest'), [33, 99])
                memory.write('StartPB', False)
                engine.step()
                self.assertTrue(memory.read('LabRecords[0].DN'))
                self.assertEqual(memory.read('LabRecords[0].POS'), 1)

    def test_null_file_operand_retry_keeps_prior_chunk_and_pending_edge(self):
        for opcode in ('FAL', 'FSC'):
            for mode in ('1', 'INC'):
                with self.subTest(opcode=opcode, mode=mode):
                    self.setUp()
                    position = 'RecordData[0].POS'
                    source = f'Optional[{position}]'
                    operands = f'Samples[{position}],{source}' if opcode == 'FAL' else f'{source}=99'
                    work = f'XIC(Index.0){opcode}(RecordData[0],?,?,{mode},{operands})'
                    engine = self.engine(mutate=lambda root: switch_aoi_nullable_file_fixture(root, work))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    memory.write('LabIndex', 1)
                    engine.step()
                    committed = [33, 13] if opcode == 'FAL' else [12, 13]
                    self.assertEqual(memory.read('LabValues'), committed)
                    self.assertTrue(memory.read('LabRecords[0].EN'))
                    memory.write('StartPB', True)
                    memory.write('LabIndex', 0)
                    if mode == 'INC':
                        engine.step()
                        self.assertIsNone(engine.last_cleared_program_fault)
                        self.assertFalse(memory.read('LabRecords[0].EN'))
                        memory.write('LabIndex', 1)
                    before = copy.deepcopy(memory.read('LabRecords'))
                    progress = engine._file_incremental.copy()
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'], fault['code']), (4, 95))
                    self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                    self.assertEqual(memory.read('LabRecords'), before)
                    self.assertEqual(memory.read('LabValues'), committed)
                    self.assertEqual(engine._file_incremental, progress)
                    memory.write('StartPB', False)
                    engine.step()
                    self.assertEqual(memory.read('LabRecords[0].POS'), 1)
                    self.assertTrue(memory.read('LabRecords[0].DN'))
                    self.assertIs(memory.read('LabRecords[0].FD'), opcode == 'FSC')
                    self.assertEqual(memory.read('LabValues'), [33, 99] if opcode == 'FAL' else committed)

    def test_aois_record_string_to_numeric_faults_and_continue(self):
        cases = (
            ('STOD(TextSource[0],Positions[0])', 'LabPositions[0]', 0, False),
            ('STOR(TextSource[0],RealValues[0])', 'LabReals[0]', 71, True),
        )
        for instruction, result, expected, false_logic in cases:
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
                    root, instruction + 'OTL(Samples[1].7)', false_logic=false_logic))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('StartPB', not false_logic)
                for count, (code, source, value) in enumerate(
                    ((51, 'LabText[0].LEN', 83), (53, 'LabText[0]', '9' * 40)), 1,
                ):
                    memory.write(result, 71)
                    memory.write(source, value)
                    engine.step()
                    self.assertEqual(memory.read(result), expected)
                    self.assertEqual(memory.read('FaultWords[2]'), (code << 16) | 4)
                    self.assertEqual(memory.read('StringMinorCount'), count)
                    self.assertTrue(memory.read('MotorRunning'))
                    self.assertTrue(memory.read('LabValues[1].7'))
                    self.assertIsNone(engine.last_cleared_program_fault)

    def test_numeric_string_conversions_in_aois_use_decisive_prefixes(self):
        cases = (
            ('STOD(TextSource[1],Positions[0])', 'LabPositions[0]', '.', -12),
            ('STOR(TextSource[1],RealValues[0])', 'LabReals[0]', ' ', -12.5),
        )
        for instruction, result, delimiter, corrected in cases:
            for false_logic in (False, True):
                with self.subTest(instruction=instruction, enable_in_false=false_logic):
                    self.setUp()
                    engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
                        root, instruction + 'OTL(Samples[1].7)', false_logic=false_logic))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    memory.write('StartPB', not false_logic)
                    memory.write('LabText[1].LEN', 4)
                    memory.write('LabText[1].DATA[0]', ord('7'))
                    memory.write('LabText[1].DATA[1]', ord(delimiter))
                    self.assertIsNone(memory.read('LabText[1]', mutable=False)['DATA'][2])
                    engine.step()
                    self.assertEqual(memory.read(result), 7)
                    self.assertTrue(memory.read('LabValues[1].7'))
                    self.assertEqual(memory.read('StringMinorCount'), 0)
                    self.assertIsNone(memory.read('LabText[1]', mutable=False)['DATA'][2])

                    memory.write('LabText[1].DATA[1]', ord('8'))
                    before = copy.deepcopy(memory.values)
                    with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
                        engine.step()
                    self.assertEqual(memory.values, before)

                    memory.write('LabText[1]', '-12.5')
                    engine.step()
                    self.assertEqual(memory.read(result), corrected)

    def test_aoi_cmp_uses_decisive_string_lengths_and_bytes(self):
        work = 'CMP(TextSource[1]<>TextResult[0])OTL(Samples[1].7)'
        for false_logic in (False, True):
            with self.subTest(enable_in_false=false_logic):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
                    root, work, false_logic=false_logic))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('StartPB', not false_logic)
                memory.write('LabText[1].LEN', 4)
                memory.write('LabTextResults[0]', 'XYZZ')
                before = copy.deepcopy(memory.values)
                with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
                    engine.step()
                self.assertEqual(memory.values, before)
                self.assertEqual(engine.scan_count, 0)

                for target in ('XY', 'XZZZ'):
                    memory.write('LabValues[1].7', False)
                    memory.write('LabTextResults[0]', target)
                    engine.step()
                    self.assertTrue(memory.read('LabValues[1].7'))
                    self.assertEqual(memory.read('StringMinorCount'), 0)
                    self.assertIsNone(memory.read('LabText[1].DATA')[2])

    def test_aoi_fsc_partial_strings_preserve_first_match_order(self):
        for mode in ('ALL', '2'):
            for false_logic in (False, True):
                with self.subTest(mode=mode, enable_in_false=false_logic):
                    work = f'FSC(RecordData[0],?,?,{mode},TextSource[1-RecordData[0].POS]=TextResult[0])'
                    self.setUp()
                    engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
                        root, work + 'OTL(Samples[1].7)', false_logic=false_logic, file_search=True))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    memory.write('StartPB', not false_logic)
                    memory.write('LabText[1].LEN', 4)
                    memory.write('LabText[0]', 'XYZZ')
                    memory.write('LabTextResults[0]', 'XYZZ')
                    before = copy.deepcopy(memory.values)
                    with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
                        engine.step()
                    self.assertEqual(memory.values, before)
                    self.assertEqual(engine.scan_count, 0)

                    # Byte 2 stays unknown, but the later mismatch rules out row zero.
                    memory.write('LabText[1].DATA[3]', ord('Q'))
                    engine.step()
                    control = memory.read('LabRecords[0]')
                    self.assertEqual(control['POS'], 1)
                    self.assertTrue(control['FD'])
                    self.assertTrue(control['IN'])
                    self.assertTrue(control['DN'])
                    self.assertTrue(memory.read('LabValues[1].7'))
                    self.assertEqual(memory.read('StringMinorCount'), 0)
                    self.assertIsNone(memory.read('LabText[1].DATA')[2])

    def test_aoi_fsc_string_ordering_uses_bounds_without_skipping_possible_matches(self):
        work = ('FSC(RecordData[0],?,?,ALL,TextSource[1-RecordData[0].POS]>=TextResult[0])'
                'OTL(Samples[1].7)')
        engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
            root, work, false_logic=True, file_search=True))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('StartPB', False)
        memory.write('LabText[1].LEN', 4)
        memory.write('LabText[1].DATA[3]', ord('['))
        memory.write('LabText[0]', 'XY\xffZ')
        memory.write('LabTextResults[0]', 'XY\xffZ')
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'unknown active DATA'):
            engine.step()
        self.assertEqual(memory.values, before)
        self.assertEqual(engine.scan_count, 0)

        memory.write('LabText[1].DATA[3]', ord('Q'))
        engine.step()
        control = memory.read('LabRecords[0]')
        self.assertEqual(control['POS'], 1)
        self.assertTrue(control['FD'])
        self.assertTrue(control['IN'])
        self.assertTrue(control['DN'])
        self.assertTrue(memory.read('LabValues[1].7'))
        self.assertIsNone(memory.read('LabText[1].DATA')[2])

    def test_stod_conversion_fault_still_requires_a_live_destination(self):
        work = 'STOD(TextSource[0],Samples[Index])'
        engine = self.engine(mutate=lambda root: nested_aoi_string_fault_fixture(root, work))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('StartPB', True)
        memory.write('LabText[0].LEN', 83)
        memory.write('LabIndex', 2)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code']), (4, 20))
        self.assertIn('STOD:', fault['detail'])
        self.assertEqual(memory.read('LabValues'), [88, 13])

        engine.step()
        self.assertEqual(memory.read('LabIndex'), 0)
        self.assertEqual(memory.read('LabValues'), [0, 13])
        self.assertIs(engine.last_cleared_program_fault, fault)

    def test_stod_clear_and_minor_fault_record_roll_back_with_later_error(self):
        engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
            root, 'STOD(TextSource[0],Positions[0])', late_error=True))
        self.assertEqual(engine.blockers, [])
        engine.enter_run()
        memory = engine.memory
        memory.write('LabText[0].LEN', 83)
        memory.write('LabPositions[0]', 71)
        memory.write('StartPB', True)
        memory.write('PartSensor', True)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(memory.values, before)

        memory.write('StartPB', False)
        memory.write('PartSensor', False)
        engine.step()
        self.assertEqual(memory.read('LabPositions[0]'), 71)
        self.assertEqual(memory.read('FaultWords[2]'), 0)
        self.assertEqual(memory.read('StringMinorCount'), 0)

    def test_aois_report_string_position_faults_and_continue_the_rung(self):
        cases = (
            ('MID(TextSource[0],3,Positions[0],TextResult[0])', 'LabPositions[0]', 9, False),
            ('INSERT(TextSource[0],TextSource[1],Positions[0],TextResult[0])', 'LabPositions[0]', 83, True),
            ('FIND(TextSource[0],TextSource[1],1,Positions[0])', 'LabText[0]', '', True),
            ('DELETE(TextSource[0],Positions[0],1,TextResult[0])', 'LabPositions[0]', 0, False),
        )
        for instruction, operand, value, false_logic in cases:
            with self.subTest(instruction=instruction, enable_in_false=false_logic):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
                    root, instruction + 'OTL(Samples[1].7)', false_logic=false_logic))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('StartPB', not false_logic)
                memory.write('LabText[1].LEN', 4)
                memory.write('LabPositions[0]', -17)
                memory.write(operand, value)
                saved_position = memory.read('LabPositions[0]')
                before = copy.deepcopy(memory.read('LabTextResults'))
                engine.step()
                self.assertEqual(memory.read('LabTextResults'), before)
                self.assertEqual(memory.read('LabPositions[0]'), saved_position)
                self.assertTrue(memory.read('LabValues[1].7'))
                self.assertTrue(memory.read('MotorRunning'))
                self.assertEqual(memory.read('FaultWords[2]'), (56 << 16) | 4)
                self.assertEqual(memory.read('StringMinorCount'), 1)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_string_position_minor_fault_rolls_back_with_later_error(self):
        engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
            root, 'DELETE(TextSource[0],0,1,TextResult[0])', late_error=True))
        self.assertEqual(engine.blockers, [])
        engine.enter_run()
        memory = engine.memory
        memory.write('StartPB', True)
        memory.write('PartSensor', True)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(memory.values, before)

        memory.write('StartPB', False)
        memory.write('PartSensor', False)
        engine.step()
        self.assertEqual(memory.string('LabTextResults[0]'), 'KEEP')
        self.assertEqual(memory.read('FaultWords[2]'), 0)
        self.assertEqual(memory.read('StringMinorCount'), 0)

    def test_aois_report_oversized_source_len_before_reading_source_bytes(self):
        cases = (
            ('MID(TextSource[0],17,1,TextResult[0])', False),
            ('INSERT(TextSource[1],TextSource[0],1,TextResult[0])', True),
            ('FIND(TextSource[1],TextSource[0],1,Positions[0])', True),
        )
        for instruction, false_logic in cases:
            with self.subTest(instruction=instruction, enable_in_false=false_logic):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
                    root, instruction + 'OTL(Samples[1].7)', false_logic=false_logic, short_result=True))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('StartPB', not false_logic)
                memory.write('LabText[0].LEN', 83)
                memory.write('LabText[1].LEN', 4)
                memory.write('LabPositions[0]', -17)
                self.assertIsNone(memory.read('LabText[1].DATA')[2])
                original = copy.deepcopy(memory.read('LabTextResults'))
                engine.step()
                self.assertEqual(memory.read('LabTextResults'), original)
                self.assertEqual(memory.read('LabPositions[0]'), -17)
                self.assertTrue(memory.read('LabValues[1].7'))
                self.assertTrue(memory.read('MotorRunning'))
                self.assertEqual(memory.read('FaultWords[2]'), (51 << 16) | 4)
                self.assertEqual(memory.read('StringMinorCount'), 1)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_source_length_minor_fault_rolls_back_with_later_error(self):
        engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
            root, 'LOWER(TextSource[0],TextResult[0])', late_error=True))
        self.assertEqual(engine.blockers, [])
        engine.enter_run()
        memory = engine.memory
        memory.write('LabText[0].LEN', 83)
        memory.write('StartPB', True)
        memory.write('PartSensor', True)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(memory.values, before)

        memory.write('StartPB', False)
        memory.write('PartSensor', False)
        engine.step()
        self.assertEqual(memory.string('LabTextResults[0]'), 'KEEP')
        self.assertEqual(memory.read('FaultWords[2]'), 0)
        self.assertEqual(memory.read('StringMinorCount'), 0)

    def test_nested_aois_record_capacity_fault_before_reading_source_data(self):
        cases = (
            ('MID(TextSource[1],17,1,TextResult[0])', False),
            ('DELETE(TextSource[1],1,1,TextResult[0])', True),
            ('LOWER(TextSource[1],TextResult[0])', False),
            ('UPPER(TextSource[1],TextResult[0])', True),
        )
        for instruction, false_logic in cases:
            with self.subTest(instruction=instruction, enable_in_false=false_logic):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
                    root, instruction + 'OTL(Samples[1].7)', false_logic=false_logic, short_result=True))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('StartPB', not false_logic)
                memory.write('LabText[1].LEN', 18)
                self.assertIsNone(memory.read('LabText[1].DATA')[2])
                before = copy.deepcopy(memory.read('LabTextResults'))
                engine.step()
                self.assertEqual(memory.read('LabTextResults'), before)
                self.assertTrue(memory.read('LabValues[1].7'))
                self.assertEqual(memory.read('FaultWords[2]'), (52 << 16) | 4)
                self.assertEqual(memory.read('StringMinorCount'), 1)
                self.assertTrue(memory.read('MotorRunning'))
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_aoi_string_capacity_minor_fault_rolls_back_on_later_error(self):
        engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
            root, 'MID(TextSource[1],17,1,TextResult[0])', late_error=True, short_result=True))
        self.assertEqual(engine.blockers, [])
        engine.enter_run()
        memory = engine.memory
        memory.write('LabText[1].LEN', 17)
        memory.write('StartPB', True)
        memory.write('PartSensor', True)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(memory.values, before)

        memory.write('StartPB', False)
        memory.write('PartSensor', False)
        engine.step()
        self.assertEqual(memory.string('LabTextResults[0]'), 'KEEP')
        self.assertEqual(memory.read('FaultWords[2]'), 0)
        self.assertEqual(memory.read('StringMinorCount'), 0)
        self.assertFalse(memory.read('MotorRunning'))

    def test_aoi_concat_clips_and_records_code_51_for_calling_program(self):
        work = 'CONCAT(TextSource[0],TextSource[1],TextResult[0])'
        for false_logic in (False, True):
            with self.subTest(enable_in_false=false_logic):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(
                    root, work, false_logic=false_logic))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('LabText[0]', 'A' * 80)
                memory.write('LabText[1].LEN', 4)
                memory.write('StartPB', not false_logic)
                engine.step()
                self.assertEqual(memory.string('LabTextResults[0]'), 'A' * 80 + 'XY')
                self.assertEqual(memory.string('LabTextResults[1]'), 'TAIL')
                self.assertTrue(memory.read('MotorRunning'))
                self.assertEqual(memory.read('FaultWords[2]'), (51 << 16) | 4)
                self.assertEqual(memory.read('StringMinorCount'), 1)
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabText[0].LEN', 83)
                saved = copy.deepcopy(memory.read('LabTextResults'))
                engine.step()
                self.assertEqual(memory.read('LabTextResults'), saved)
                self.assertTrue(memory.read('MotorRunning'))
                self.assertEqual(memory.read('StringMinorCount'), 2)

    def test_aoi_string_relations_report_minor_fault_and_continue(self):
        relations = ('EQU', 'NEQ', 'LES', 'LEQ', 'GRT', 'GEQ')
        paths = [f'{opcode}(TextSource[0],TextSource[1])OTE(Samples[1].{index})'
                 for index, opcode in enumerate(relations)]
        work = '[' + ','.join(paths + ['NOP()']) + ']'
        engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(root, work))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabValues[1]', 0)
        memory.write('LabText[0].LEN', 83)
        memory.write('StartPB', True)
        engine.step()
        self.assertEqual(memory.read('LabValues[1]'), 2)
        self.assertEqual(memory.read('StringMinorCount'), 6)
        self.assertTrue(memory.read('MotorRunning'))
        self.assertEqual(memory.read('FaultWords[2]'), (51 << 16) | 4)

        for index in (0, 1):
            memory.write(f'LabText[{index}]', 'ABC')
        engine.step()
        self.assertEqual(memory.read('LabValues[1]'), 0b101001)
        self.assertEqual(memory.read('StringMinorCount'), 6)
        self.assertFalse(memory.read('MotorRunning'))

    def test_aoi_concat_result_and_minor_record_roll_back_on_later_fault(self):
        work = 'CONCAT(TextSource[0],TextSource[1],TextResult[0])'
        engine = self.engine(mutate=lambda root: aoi_string_minor_fixture(root, work, late_error=True))
        self.assertEqual(engine.blockers, [])
        engine.enter_run()
        memory = engine.memory
        memory.write('LabText[0]', 'A' * 82)
        memory.write('StartPB', True)
        memory.write('PartSensor', True)
        before = copy.deepcopy(memory.values)
        with self.assertRaisesRegex(ModelError, 'zero'):
            engine.step()
        self.assertEqual(memory.values, before)

        memory.write('StartPB', False)
        memory.write('PartSensor', False)
        engine.step()
        self.assertEqual(memory.string('LabTextResults[0]'), 'KEEP')
        self.assertEqual(memory.read('FaultWords[2]'), 0)
        self.assertEqual(memory.read('StringMinorCount'), 0)
        self.assertFalse(memory.read('MotorRunning'))

    def test_nullable_message_recovers_on_both_rung_states(self):
        for index in (0, 1):
            with self.subTest(power=bool(index)):
                self.setUp()
                engine = self.engine(mutate=switch_aoi_nullable_message_fixture)
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                memory = engine.memory
                before = copy.deepcopy(memory.read('ReadControl'))
                memory.write('LabIndex', index)
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                self.assertIn('AOI:LabWrapper/EnableInFalse, MSG:', fault['detail'])
                self.assertEqual(memory.read('ReadControl'), before)
                self.assertEqual(memory.read('ReadValue'), 0)
                self.assertFalse(engine._messages)
                self.assertFalse(memory.message_cache)

    def test_null_message_call_does_not_interrupt_an_existing_request(self):
        engine = self.engine(mutate=switch_aoi_nullable_message_fixture)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabIndex', 1)
        engine.step()
        self.assertTrue(memory.read('ReadControl.EW'))
        self.assertEqual(set(engine._messages), {'readcontrol'})
        request = engine._messages['readcontrol']
        memory.write('StartPB', True)
        engine.step()
        self.assertEqual(engine.last_cleared_program_fault['code'], 95)
        self.assertTrue(memory.read('ReadControl.ST'))
        self.assertEqual(engine._messages['readcontrol'].request, request.request)
        self.assertTrue(engine._messages['readcontrol'].enabled)
        engine.step()
        self.assertTrue(memory.read('ReadControl.DN'))
        self.assertEqual(memory.read('ReadValue'), 17)
        self.assertFalse(engine._messages)

        memory.write('StartPB', False)
        memory.write('LabIndex', 0)
        engine.step()
        self.assertFalse(memory.read('ReadControl.EN'))
        memory.write('VirtualValue', 23)
        memory.write('LabIndex', 1)
        for _ in range(3):
            engine.step()
        self.assertTrue(memory.read('ReadControl.DN'))
        self.assertEqual(memory.read('ReadValue'), 23)

    def test_null_message_probe_does_not_allow_array_control(self):
        def configure(root):
            switch_aoi_nullable_message_fixture(root)
            parameter = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters/Parameter[@Name="Optional"]')
            parameter.set('Dimensions', '2')
            # Keep only the null call so the rejection comes from MSG validation.
            content = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent')
            content.remove(content.find('Rung[@Number="1"]'))

        engine = self.engine(mutate=configure)
        self.assertTrue(engine.blockers)
        self.assertTrue(all('MSG in an AOI requires an InOut bound to a configured scalar MESSAGE'
                            in fault for fault in engine.blockers), engine.blockers)

    def test_authored_prescan_null_message_rolls_back_queued_request(self):
        engine = self.engine(mutate=lambda root: switch_aoi_nullable_message_fixture(
            root, authored_prescan=True))
        self.assertEqual(len(engine.blockers), 1)
        self.assertIn('Prescan rolled back: Type 4 Code 95', engine.blockers[0])
        self.assertEqual(engine.memory.at('readcontrol', (), mutable=False), engine.project.initial['readcontrol'])
        self.assertFalse(engine._messages)
        self.assertFalse(engine.memory.message_cache)
        self.assertEqual(engine.prescan_count, 0)

    def test_code_95_from_null_pid_output_preserves_integral_until_retry(self):
        work = 'PID(RecordData,Samples[1],0,Optional[0],0,0,0)'
        engine = self.engine(mutate=lambda root: switch_aoi_nullable_stateful_fixture(root, 'PID', work))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabValues[1]', 12)
        engine.step()
        before = copy.deepcopy((memory.read('Loop'), engine.last_timer))
        self.assertEqual(memory.read('LabOutputs'), [57, 88])
        self.assertEqual(memory.read('Loop.DATA[0]'), 19)

        memory.write('StartPB', True)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
        self.assertIn('AOI:LabWrapper/EnableInFalse, PID:', fault['detail'])
        self.assertEqual((memory.read('Loop'), engine.last_timer), before)
        self.assertEqual(memory.read('LabOutputs'), [57, 88])

        memory.write('StartPB', False)
        engine.step()
        self.assertEqual(memory.read('LabOutputs'), [76, 88])
        self.assertEqual(memory.read('Loop.DATA[0]'), 38)

    def test_code_95_from_null_alarm_operands_preserves_commands_and_qualification(self):
        for opcode, work in (
            ('ALMD', 'ALMD(RecordData,Optional[0].0,0,0,0)'),
            ('ALMA', 'ALMA(RecordData,Optional[0],0,0,0)'),
        ):
            with self.subTest(opcode=opcode):
                self.setUp()
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_stateful_fixture(root, opcode, work))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                if opcode == 'ALMD':
                    tag = 'MotorAlarm'
                    for _ in range(3):
                        engine.step()
                    self.assertTrue(memory.read(f'{tag}.InAlarmUnack'))
                    memory.write(f'{tag}.OperAck', True)
                else:
                    tag = 'PressureAlarm'
                    memory.write('LabValues[0]', 90)
                    engine.step()
                    self.assertFalse(memory.read(f'{tag}.HInAlarm'))
                    self.assertIsNotNone(engine.last_timer[('ALMA', tag.lower())].high)
                before = copy.deepcopy((memory.read(tag), engine.last_timer))

                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual((memory.read(tag), engine.last_timer), before)

                memory.write('StartPB', False)
                engine.step()
                if opcode == 'ALMD':
                    self.assertTrue(memory.read(f'{tag}.Acked'))
                    self.assertFalse(memory.read(f'{tag}.OperAck'))
                    self.assertEqual(memory.read(f'{tag}.AlarmCount'), 1)
                else:
                    self.assertTrue(memory.read(f'{tag}.HInAlarm'))
                    self.assertEqual(memory.read(f'{tag}.HAlarmCount'), 1)

    def test_false_stateful_instructions_still_require_the_record_address(self):
        cases = (
            ('PID', 'Loop', 'EN', 'AFI()PID(Optional,Samples[1],0,Outputs[0],0,0,0)'),
            ('ALMD', 'MotorAlarm', 'EnableOut', 'AFI()ALMD(Optional,0,0,0,0)'),
            ('ALMA', 'PressureAlarm', 'EnableOut', 'AFI()ALMA(Optional,Samples[0],0,0,0)'),
        )
        for opcode, tag, flag, work in cases:
            with self.subTest(opcode=opcode):
                self.setUp()
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_stateful_fixture(
                    root, opcode, work, record_operand=True))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                memory = engine.memory
                memory.write(f'{tag}.{flag}', True)
                before = copy.deepcopy((memory.read(tag), engine.last_timer))
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code']), (4, 95))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual((memory.read(tag), engine.last_timer), before)
                memory.write('StartPB', False)
                engine.step()
                self.assertFalse(memory.read(f'{tag}.{flag}'))

    def test_false_pid_and_alma_skip_null_data_operands(self):
        cases = (
            ('PID', 'Loop', 'EN', 'AFI()PID(RecordData,Samples[1],0,Optional[0],0,0,0)'),
            ('ALMA', 'PressureAlarm', 'EnableOut', 'AFI()ALMA(RecordData,Optional[0],0,0,0)'),
        )
        for opcode, tag, flag, work in cases:
            with self.subTest(opcode=opcode):
                self.setUp()
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_stateful_fixture(root, opcode, work))
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                memory = engine.memory
                memory.write(f'{tag}.{flag}', True)
                memory.write('StartPB', True)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertFalse(memory.read(f'{tag}.{flag}'))
                self.assertFalse(engine.last_timer)

    def test_code_95_from_null_bit_diagnostic_preserves_state_until_retry(self):
        bindings = {
            'source': 'Samples[0]', 'reference': 'ReferenceData[0]', 'result': 'ResultData[0]',
            'compare_control': 'RecordData[0]', 'result_control': 'RecordData[1]',
        }
        for opcode in ('FBC', 'DDT'):
            for role in bindings:
                with self.subTest(opcode=opcode, operand=role):
                    self.setUp()
                    args = bindings | {role: 'Optional[1]' if role == 'result_control' else 'Optional[0]'}
                    work = ('{opcode}({source},{reference},{result},'
                            '{compare_control},?,?,{result_control},?,?)').format(opcode=opcode, **args)
                    engine = self.engine(mutate=lambda root: switch_aoi_nullable_bit_diagnostic_fixture(
                        root, work, role))
                    self.assertEqual(engine.blockers, [])
                    engine.enter_run()
                    memory = engine.memory
                    before = copy.deepcopy(memory.read('LabRecords'))
                    memory.write('StartPB', True)
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                    self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                    self.assertEqual(memory.read('LabRecords'), before)
                    self.assertEqual(memory.read('LabResults'), [-1, -1, 88])
                    self.assertEqual(memory.read('LabQueue'), [0, 0, 99])
                    memory.write('StartPB', False)
                    engine.step()
                    self.assertEqual(memory.read('LabResults'), [2, 3, 88])
                    self.assertEqual(memory.read('LabQueue'), [12 if opcode == 'DDT' else 0, 0, 99])
                    self.assertTrue(memory.read('LabRecords[0].DN'))

    def test_unreached_null_bit_diagnostic_data_is_skipped(self):
        for opcode in ('FBC', 'DDT'):
            for state in ('false', 'held', 'match'):
                with self.subTest(opcode=opcode, state=state):
                    self.setUp()
                    gate = 'XRP(Optional)' if state == 'false' else ''
                    work = f'{gate}{opcode}(Samples[0],ReferenceData[0],Optional[0],RecordData[0],?,?,RecordData[1],?,?)'
                    engine = self.engine(mutate=lambda root: switch_aoi_nullable_bit_diagnostic_fixture(root, work))
                    self.assertEqual(engine.blockers, [])
                    engine.enter_run()
                    memory = engine.memory
                    if state == 'match':
                        memory.write('LabValues[0]', 0)
                    else:
                        memory.write('LabRecords[0].EN', True)
                        memory.write('LabRecords[0].FD', True)
                    memory.write('StartPB', True)
                    engine.step()
                    self.assertIsNone(engine.last_cleared_program_fault)
                    self.assertEqual(memory.read('LabResults'), [-1, -1, 88])
                    self.assertEqual(memory.read('LabQueue'), [0, 0, 99])
                    self.assertIs(memory.read('LabRecords[0].EN'), state != 'false')
                    self.assertIs(memory.read('LabRecords[0].FD'), state == 'held')
                    self.assertIs(memory.read('LabRecords[0].DN'), state == 'match')

    def test_dtr_null_reference_faults_even_on_false_rung(self):
        for gate in ('', 'AFI()'):
            with self.subTest(gate=gate):
                self.setUp()
                work = f'{gate}DTR(Samples[0],15,Optional[0])'
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_queue_fixture(root, work))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code']), (4, 95))
                self.assertIn('AOI:LabWrapper/EnableInFalse, DTR:', fault['detail'])
                self.assertEqual(memory.read('LabDest'), [33, 99])
                memory.write('StartPB', False)
                engine.step()
                self.assertEqual(memory.read('LabDest'), [12, 99])

    def test_null_ddt_result_preserves_work_from_the_previous_enable_edge(self):
        work = 'XIC(Index.0)DDT(Samples[0],ReferenceData[0],Optional[0],RecordData[0],?,?,RecordData[1],?,?)'
        engine = self.engine(mutate=lambda root: switch_aoi_nullable_bit_diagnostic_fixture(root, work))
        self.assertEqual(engine.blockers, [])
        engine.enter_run()
        memory = engine.memory
        memory.write('LabRecords[0].IN', True)
        memory.write('LabIndex', 1)
        engine.step()
        self.assertEqual(memory.read('LabQueue'), [4, 0, 99])
        self.assertEqual(memory.read('LabResults'), [2, -1, 88])

        memory.write('StartPB', True)
        memory.write('LabIndex', 0)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        before = copy.deepcopy(memory.read('LabRecords'))
        self.assertEqual(before[0]['POS'], 3)
        self.assertFalse(before[0]['EN'])
        self.assertEqual(before[1]['POS'], 1)

        memory.write('LabIndex', 1)
        engine.step()
        self.assertEqual(engine.last_cleared_program_fault['code'], 95)
        self.assertEqual(memory.read('LabRecords'), before)
        self.assertEqual(memory.read('LabQueue'), [4, 0, 99])
        self.assertEqual(memory.read('LabResults'), [2, -1, 88])

        memory.write('StartPB', False)
        engine.step()
        self.assertEqual(memory.read('LabQueue'), [12, 0, 99])
        self.assertEqual(memory.read('LabResults'), [2, 3, 88])
        self.assertTrue(memory.read('LabRecords[0].DN'))
        self.assertEqual(memory.read('LabRecords[1].POS'), 2)

    def test_inactive_file_operations_skip_null_data(self):
        for opcode, operands in (('FAL', 'Samples[0],Optional[0]'), ('FSC', 'Optional[0]=33')):
            for gate, mode, control in (
                ('XRP(Optional)', 'ALL', {}),
                ('XRP(Optional)', '1', {}),
                ('', 'INC', {'EN': True}),
                ('', 'ALL', {'ER': True}),
                ('', '1', {'DN': True}),
            ):
                with self.subTest(opcode=opcode, gate=gate, mode=mode, control=control):
                    self.setUp()
                    work = f'{gate}{opcode}(RecordData[0],?,?,{mode},{operands})'
                    engine = self.engine(mutate=lambda root: switch_aoi_nullable_file_fixture(root, work))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    for member, value in (dict(LEN=2) | control).items():
                        memory.write(f'LabRecords[0].{member}', value)
                    before = copy.deepcopy(memory.read('LabRecords'))
                    memory.write('StartPB', True)
                    engine.step()
                    self.assertIsNone(engine.last_cleared_program_fault)
                    self.assertEqual(memory.read('LabRecords'), before)
                    self.assertEqual(memory.read('LabValues'), [12, 13])

    def test_null_file_control_is_required_even_on_false_rung(self):
        for opcode, operands in (('FAL', 'Samples[0],1'), ('FSC', 'Samples[0]=13')):
            for mode in ('ALL', 'INC'):
                with self.subTest(opcode=opcode, mode=mode):
                    self.setUp()
                    work = f'XRP(Optional){opcode}(Optional[0],?,?,{mode},{operands})'
                    engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(
                        root, work=work, optional_dtype='CONTROL'))
                    self.assertEqual(engine.blockers, [])
                    engine.memory.write('StartPB', True)
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'], fault['code']), (4, 95))
                    self.assertIn(f'AOI:LabScale/Logic, {opcode}:', fault['detail'])

    def test_false_and_held_array_operations_skip_null_array(self):
        for opcode, call in (('AVE', 'AVE(Optional[1],0,StatsResult[0],RecordData[0],?,?)'),
                             ('STD', 'STD(Optional[1],0,StatsResult[0],RecordData[0],?,?)'),
                             ('SRT', 'SRT(Optional[1],0,RecordData[0],?,?)')):
            for held in (False, True):
                with self.subTest(opcode=opcode, held=held):
                    self.setUp()
                    work = call if held else 'XRP(Optional)' + call
                    engine = self.engine(mutate=lambda root: switch_aoi_nullable_statistics_fixture(root, work, 'source'))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    for member, value in (('LEN', 3), ('POS', 0), ('EN', True), ('DN', True), ('ER', False)):
                        memory.write(f'LabRecords[0].{member}', value)
                    memory.write('StartPB', True)
                    engine.step()
                    self.assertIsNone(engine.last_cleared_program_fault)
                    self.assertIs(memory.read('LabRecords[0].EN'), held)
                    self.assertIs(memory.read('LabRecords[0].DN'), held)
                    self.assertEqual(memory.read('LabStats'), [11.0, 22.0])
                    self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])

    def test_code_95_from_null_timer_preserves_last_execution(self):
        for opcode in ('TON', 'TOF', 'RTO'):
            with self.subTest(opcode=opcode):
                self.setUp()
                prefix = 'EQU(Index,1)' if opcode == 'TOF' else ''
                work = f'{prefix}{opcode}(Optional[0],?,?)'
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_record_fixture(root, 'TIMER', work))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('LabIndex', 1)
                engine.step(dt=10)
                memory.write('LabIndex', 0)
                engine.step(dt=10)
                before = copy.deepcopy(memory.read('LabRecords'))
                clock = engine.last_timer.copy()
                self.assertIn(('labrecords', (0,)), clock)
                memory.write('StartPB', True)
                engine.step(dt=10)
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), before)
                self.assertEqual(engine.last_timer, clock)
                self.assertEqual(memory.read('SpeedSetpoint'), 91)
                memory.write('StartPB', False)
                engine.step(dt=7)
                self.assertEqual(memory.read('LabRecords[0].ACC'), before[0]['ACC'] + 17)
                self.assertEqual(memory.read('LabRecords')[1], before[1])

    def test_code_95_from_null_counter_preserves_edge(self):
        for opcode, edge, delta in (('CTU', 'CU', 1), ('CTD', 'CD', -1)):
            with self.subTest(opcode=opcode):
                self.setUp()
                work = f'EQU(Index,1){opcode}(Optional[0],?,?)'
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_record_fixture(root, 'COUNTER', work))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                original = memory.read('LabRecords[0].ACC')
                memory.write('LabIndex', 1)
                engine.step()
                self.assertTrue(memory.read(f'LabRecords[0].{edge}'))
                self.assertEqual(memory.read('LabRecords[0].ACC'), original + delta)
                before = copy.deepcopy(memory.read('LabRecords'))
                memory.write('StartPB', True)
                memory.write('LabIndex', 0)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                self.assertIn(f'AOI:LabWrapper/EnableInFalse, {opcode}:', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), before)
                memory.write('StartPB', False)
                memory.write('LabIndex', 1)
                engine.step()
                self.assertEqual(memory.read('LabRecords[0].ACC'), original + delta)
                memory.write('LabIndex', 0)
                engine.step()
                memory.write('LabIndex', 1)
                engine.step()
                self.assertEqual(memory.read('LabRecords[0].ACC'), original + 2 * delta)

    def test_code_95_from_powered_null_reset_preserves_record(self):
        for dtype, member in (('TIMER', 'ACC'), ('COUNTER', 'ACC'), ('CONTROL', 'POS')):
            with self.subTest(dtype=dtype):
                self.setUp()
                engine = self.engine(mutate=lambda root: switch_aoi_nullable_record_fixture(
                    root, dtype, 'RES(Optional[0])'))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                before = copy.deepcopy(memory.read('LabRecords'))
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 95, 'LABWRAPPER'))
                self.assertIn('AOI:LabWrapper/EnableInFalse, RES:', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), before)
                memory.write('StartPB', False)
                engine.step()
                self.assertEqual(memory.read(f'LabRecords[0].{member}'), 0)
                self.assertEqual(memory.read('LabRecords[1]'), before[1])

    def test_false_reset_does_not_resolve_nullable_record(self):
        for dtype in ('TIMER', 'COUNTER', 'CONTROL'):
            with self.subTest(dtype=dtype):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(
                    root, optional_dtype=dtype, work='XRP(Optional)RES(Optional[0])'))
                self.assertEqual(engine.blockers, [])
                engine.memory.write('StartPB', True)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(engine.memory.read('SpeedSetpoint'), 91)

    def test_code_95_from_null_timer_or_counter_during_prescan_stops_startup(self):
        for opcode, dtype in (('TON', 'TIMER'), ('CTU', 'COUNTER')):
            with self.subTest(opcode=opcode):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(
                    root, optional_dtype=dtype, work=f'XRP(Optional){opcode}(Optional[0],?,?)'))
                self.assertIn('Prescan rolled back: Type 4 Code 95', ' '.join(engine.blockers))
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_code_95_from_null_ote_during_prescan_stops_startup(self):
        engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(
            root, work='XRP(Optional)OTE(Optional[0].0)'))
        self.assertIn('Prescan rolled back: Type 4 Code 95', ' '.join(engine.blockers))
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_uncleared_code_95_rolls_back_body_and_handler_changes(self):
        engine = self.engine(mutate=lambda root: aoi_null_fault_fixture(root, clear=False))
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StartPB', True)
        before = copy.deepcopy((engine.memory.values, engine.memory.frames))
        with self.assertRaisesRegex(ModelError, 'Program fault 4/95.*completed without clearing'):
            engine.step()
        self.assertEqual((engine.memory.values, engine.memory.frames), before)
        self.assertEqual(engine.scan_count, 0)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_unhandled_nested_aoi_fault_rolls_back_local_and_reference_writes(self):
        engine=self.engine(mutate=lambda root:nested_aoi_array_fault_fixture(root,clear=False))
        self.assertEqual(engine.blockers,[])
        engine.memory.write('StartPB',True)
        engine.memory.write('LabIndex',2)
        before=copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError,'completed without clearing'):
            engine.step()
        self.assertEqual(engine.memory.values,before)
        self.assertEqual(engine.scan_count,0)
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertIsNone(engine.addons.caller_program)

    def test_enabled_aoi_binding_fault_skips_the_call_until_the_index_is_repaired(self):
        engine = self.engine(mutate=lambda root: nested_aoi_array_fault_fixture(
            root, bad_call_operand=True, work='MOV(13,Scaled)'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        before = copy.deepcopy(memory.read('NestedScale'))
        frames = copy.deepcopy(memory.frames)
        memory.write('StartPB', True)
        memory.write('LabIndex', 2)
        memory.write('SpeedCommand', 50)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
        self.assertIn('AOI call binding: Array index outside bounds', fault['detail'])
        self.assertEqual(memory.read('NestedScale'), before)
        self.assertEqual(memory.frames, frames)
        self.assertEqual(memory.read('LabValues'), [12, 13])
        self.assertEqual(memory.read('SpeedCommand'), 51)
        self.assertEqual(memory.read('LabIndex'), 0)
        engine.step()
        self.assertEqual(memory.read('LabValues'), [88, 13])
        self.assertEqual(memory.read('SpeedCommand'), 125)

    def test_nested_aoi_binding_fault_preserves_prior_caller_writes(self):
        for prefix, operands, retry_speed in (
            ('', 'Core,Samples[Index+1],2.0,Result,Index,Samples', 125),
            ('', 'Core,Raw,2.0,Samples[Index+1],Index,Samples', 108),
            ('AFI()', 'Core,Samples[Index+1],2.0,Result,Index,Samples', 8),
        ):
            with self.subTest(prefix=prefix, operands=operands):
                self.setUp()

                def configure(root):
                    nested_aoi_array_fault_fixture(root, work='MOV(13,Scaled)')
                    wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Routines')
                    logic = wrapper.find('Routine[@Name="Logic"]/RLLContent/Rung/Text')
                    logic.text = f'MOV(7,Result){prefix}LabScale({operands})ADD(Result,100,Result);'

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                before = copy.deepcopy(memory.read('NestedScale.Core'))
                saved_samples = memory.read('LabValues')[:]
                memory.write('StartPB', True)
                memory.write('LabIndex', 2)
                memory.write('SpeedCommand', 50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn('AOI:LabWrapper/Logic, LABSCALE: AOI call binding:', fault['detail'])
                self.assertEqual(memory.read('NestedScale.Core'), before)
                self.assertEqual(memory.read('NestedScale.Result'), 7)
                self.assertEqual(memory.read('LabValues'), saved_samples)
                self.assertEqual(memory.read('SpeedCommand'), 51)
                engine.step()
                self.assertEqual(memory.read('SpeedCommand'), retry_speed)

    def test_false_aoi_binding_fault_recovers_without_energizing_the_rung(self):
        engine = self.engine(mutate=lambda root: nested_aoi_array_fault_fixture(root, bad_call_operand=True))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabIndex', 2)
        memory.write('SpeedCommand', 50)
        instance = copy.deepcopy(memory.read('NestedScale'))
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
        self.assertIn('AOI call binding: Array index outside bounds', fault['detail'])
        self.assertEqual(memory.read('NestedScale'), instance)
        self.assertEqual(memory.read('SpeedCommand'), 50)
        self.assertFalse(next(event['out'] for row in engine.trace for event in row['events']
                              if event.get('recovered_fault')))
        engine.step()
        self.assertEqual(memory.read('NestedScale.Raw'), 12)
        self.assertFalse(memory.read('NestedScale.EnableOut'))
        self.assertEqual(memory.read('LabValues'), [12, 13])
        self.assertEqual(memory.read('SpeedCommand'), 50)

    def test_aoi_input_transfer_fault_restores_instance_and_previous_inout_binding(self):
        engine = self.engine(mutate=aoi_input_index_fault_fixture)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        instance = copy.deepcopy(memory.read('NestedScale'))
        prior_binding = memory.frames['@AOI:nestedscale']['selected']
        memory.write('LabSelect', 1)
        memory.write('LabIndex', 2)
        memory.write('SpeedCommand', 50)
        memory.write('StartPB', True)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
        self.assertIn('AOI input transfer: Array index outside bounds', fault['detail'])
        self.assertEqual(memory.read('NestedScale'), instance)
        self.assertEqual(memory.frames['@AOI:nestedscale']['selected'], prior_binding)
        self.assertEqual(memory.read('LabValues'), [12, 13])
        self.assertEqual(memory.read('SpeedCommand'), 51)
        self.assertEqual(memory.read('LabIndex'), 0)
        engine.step()
        self.assertEqual(memory.frames['@AOI:nestedscale']['selected'], ('LabValues[1]', ''))
        self.assertEqual(memory.read('LabValues'), [88, 12])
        self.assertEqual(memory.read('SpeedCommand'), 125)

    def test_aoi_prescan_skips_faulting_parameter_stage_and_initializes_later_rungs(self):
        for stage in ('binding', 'input', 'output', 'nested'):
            with self.subTest(stage=stage):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_prescan_operand_fault_fixture(root, stage))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('LabIndex', 2)
                memory.write('SpeedCommand', 50)
                memory.write('FaultWitness', True)
                memory.write('NestedScale.Result', 77)
                if stage == 'output':
                    memory.write('LabValues[0]', 0)
                    memory.write('LabValues[1]', 13)
                    memory.write('NestedScale.EarlyIndex', 2)
                before = copy.deepcopy((memory.read('NestedScale'), memory.frames))
                samples = memory.read('LabValues')[:]
                count = engine.prescan_count
                engine.enter_run()
                self.assertEqual(engine.prescan_count, count + 1)
                self.assertEqual(engine.scan_count, 0)
                self.assertFalse(memory.read('FaultWitness'))
                self.assertEqual(memory.read('SpeedCommand'), 50)
                self.assertEqual(memory.read('LabIndex'), 2)
                self.assertEqual(memory.read('CapturedFault'), 0)
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(memory.read('LabValues'), samples)
                if stage in ('binding', 'input'):
                    self.assertEqual((memory.read('NestedScale'), memory.frames), before)
                if stage == 'nested':
                    self.assertEqual(memory.read('NestedScale.Result'), 77)
                    memory.write('LabIndex', 0)
                    engine.enter_run()
                    self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_omitted_aoi_binding_index_defers_prescan_until_ladder_can_supply_it(self):
        for stage in ('input', 'output', 'inout'):
            with self.subTest(stage=stage):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_aoi_binding_fixture(root, stage))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(memory.values['labselectors'][0])
                self.assertEqual(memory.values['nestedscale'], engine.project.initial['nestedscale'])
                self.assertEqual(memory.read('LabValues'), [12, 13])
                self.assertEqual(memory.read('LabOutputs'), [91, 92])

                memory.write('SpeedCommand', 50)
                memory.write('StartPB', True)
                before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
                with self.assertRaisesRegex(ModelError, 'Unknown.*LabSelectors'):
                    engine.step()
                self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))
                self.assertIsNone(engine.last_cleared_program_fault)
                if stage != 'input':
                    memory.write('StartPB', False)
                    engine.step()
                    self.assertIsNone(memory.values['labselectors'][0])
                    memory.write('StartPB', True)

                memory.write('PartSensor', True)
                engine.step()
                self.assertEqual(memory.read('LabSelectors[0]'), 1)
                self.assertEqual(memory.read('NestedScale.Result'), 124)
                self.assertEqual(memory.read('SpeedCommand'), 51 if stage == 'output' else 125)
                self.assertEqual(memory.read('LabOutputs'), [91, 124 if stage == 'output' else 92])
                if stage == 'inout':
                    self.assertEqual(memory.frames['@AOI:nestedscale']['selected'], ('LabValues[1]', ''))

    def test_prescan_omitted_aoi_input_transfer_restores_the_prior_instance_and_binding(self):
        engine = self.engine(mutate=lambda root: omitted_aoi_copy_index_fixture(root, 'input'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        self.assertIsNone(memory.values['labselectors'][1])
        self.assertEqual(memory.values['nestedscale'], engine.project.initial['nestedscale'])
        self.assertFalse(memory.read('FaultWitness'))
        self.assertIsNone(engine.last_cleared_program_fault)

        frame = '@AOI:nestedscale'
        previous = memory.frames[frame]['selected']
        memory.write('LabSelect', 1)
        memory.write('NestedScale.Raw', 17.0)
        instance = copy.deepcopy(memory.read('NestedScale', mutable=False))
        engine.enter_run()
        self.assertEqual(memory.read('NestedScale', mutable=False), instance)
        self.assertEqual(memory.frames[frame]['selected'], previous)

        memory.write('StartPB', True)
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        with self.assertRaisesRegex(ModelError, 'Unknown.*LabSelectors'):
            engine.step()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertIsNone(engine.last_cleared_program_fault)
        memory.write('PartSensor', True)
        engine.step()
        self.assertEqual(memory.read('LabSelectors[1]'), 1)
        self.assertEqual(memory.read('NestedScale.Readback'), 13)
        self.assertEqual(memory.frames[frame]['selected'], ('LabValues[1]', ''))
        self.assertEqual(memory.read('SpeedCommand'), 125)

    def test_prescan_omitted_aoi_output_transfer_undoes_copies_and_retains_the_body(self):
        engine = self.engine(mutate=lambda root: omitted_aoi_copy_index_fixture(root, 'output'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        self.assertIsNone(memory.values['labselectors'][1])
        self.assertEqual(memory.read('LabValues'), [0, 13])
        self.assertEqual(memory.read('LabOutputs'), [91, 92])
        self.assertEqual(memory.read('NestedScale.Result'), 77)
        self.assertFalse(memory.read('NestedScale.EnableOut'))
        self.assertFalse(memory.read('FaultWitness'))
        self.assertIsNone(engine.last_cleared_program_fault)

        memory.write('StartPB', True)
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        with self.assertRaisesRegex(ModelError, 'Unknown.*LabSelectors'):
            engine.step()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertIsNone(engine.last_cleared_program_fault)
        memory.write('PartSensor', True)
        engine.step()
        self.assertEqual(memory.read('LabSelectors[1]'), 1)
        self.assertEqual(memory.read('LabValues'), [1, 12])
        self.assertEqual(memory.read('LabOutputs'), [91, 124])

    def test_omitted_aoi_output_index_keeps_write_permission_validation(self):
        def configure(root):
            omitted_aoi_binding_fixture(root, 'output')
            root.find('./Controller/Tags/Tag[@Name="LabOutputs"]').set('Constant', 'true')

        engine = self.engine(mutate=configure)
        self.assertTrue(any('Read-only destination LabOutputs' in blocker for blocker in engine.blockers),
                        engine.blockers)

    def test_nested_omitted_aoi_binding_skips_the_outer_prescan_tail(self):
        def configure(root):
            aoi_prescan_operand_fault_fixture(root, 'nested')
            samples = root.find('./Controller/Tags/Tag[@Name="LabValues"]/Data/Array')
            samples.remove(samples.find('Element[@Index="[0]"]'))
            logic = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/'
                              'Routines/Routine[@Name="Logic"]/RLLContent/Rung/Text')
            logic.text = logic.text.replace('Samples[Index+1]', 'Samples[Samples[Index]]')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        self.assertIsNone(memory.values['labvalues'][0])
        self.assertFalse(memory.read('FaultWitness'))
        self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertFalse(engine.addons.prescanning)

        memory.write('LabValues[0]', 1)
        engine.enter_run()
        self.assertEqual(memory.read('NestedScale.Result'), 61)
        self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_aoi_prescan_still_faults_on_omitted_input_at_a_known_address(self):
        engine = self.engine(mutate=lambda root: omitted_aoi_binding_fixture(root, 'input'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[0]', 1)
        memory.values['labvalues'][1] = None
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, 'Prescan rolled back:.*Unknown.*LabValues'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_authored_aoi_prescan_array_fault_skips_outputs_and_retains_prior_writes(self):
        for stage, retained in (('authored', 89), ('authored_nested', 88)):
            with self.subTest(stage=stage):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_prescan_operand_fault_fixture(root, stage))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('LabIndex', 2)
                memory.write('SpeedCommand', 50)
                memory.write('NestedScale.Result', 77)
                memory.write('FaultWitness', True)
                count = engine.prescan_count
                engine.enter_run()
                self.assertEqual(engine.prescan_count, count + 1)
                self.assertEqual(engine.scan_count, 0)
                self.assertEqual(memory.read('LabValues'), [retained, 13])
                # Logic prescan already copied the inner AOI's initial output.
                self.assertEqual(memory.read('NestedScale.Result'), 0)
                self.assertEqual(memory.read('SpeedCommand'), 50)
                self.assertFalse(memory.read('FaultWitness'))
                self.assertFalse(memory.read('NestedScale.EnableOut'))
                self.assertEqual(memory.read('CapturedFault'), 0)
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertFalse(engine.addons.prescan_recovery)
                memory.write('LabIndex', 0)
                engine.enter_run()
                self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_omitted_nested_aoi_parameter_aborts_the_authored_prescan_tail(self):
        for stage in ('binding', 'input'):
            with self.subTest(stage=stage):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_call_fixture(root, stage))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertIsNone(memory.values['labselectors'][1])
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertFalse(memory.read('NestedScale.EnableOut'))
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertFalse(engine.addons.prescan_recovery)

                if stage == 'input':
                    self.assertEqual(memory.read('NestedScale.Core.Raw'), 2.5)
                    self.assertEqual(memory.read('NestedScale.Core.Index'), 0)
                    self.assertEqual(memory.read('NestedScale.Core.Readback'), 13)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabValues'), [88, 13])
                self.assertEqual(memory.read('NestedScale.Result'), 61)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_mov_and_clr_skip_the_interrupted_authored_prescan_tail(self):
        for instruction, samples in (
            ('MOV(Samples[Selectors[Index]],Samples[0])', [13, 13]),
            ('MOV(42,Samples[Selectors[Index]])', [89, 42]),
            ('CLR(Samples[Selectors[Index]])', [89, 0]),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertIsNone(memory.values['labselectors'][1])
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertFalse(engine.addons.prescan_recovery)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabValues'), samples)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

                memory.values['labselectors'][1] = None
                memory.write('PartSensor', True)
                before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
                with self.assertRaisesRegex(ModelError, 'Unknown.*LabSelectors'):
                    engine.step()
                self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_authored_prescan_mov_still_needs_the_value_at_a_known_index(self):
        instruction = 'MOV(Samples[Selectors[Index]],Samples[0])'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.write('LabValues[0]', 12)
        memory.values['labvalues'][1] = None
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, 'Prescan rolled back:.*Unknown.*Samples'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_block_instructions_skip_omitted_array_starts_during_authored_prescan(self):
        for instruction, index, samples in (
            ('COP(Samples[Selectors[Index]],Samples[0],1)', 1, [13, 13]),
            ('CPS(Samples[0],Samples[Selectors[Index]],1)', 1, [89, 89]),
            ('FLL(42,Samples[Selectors[Index]],2)', 0, [42, 42]),
            ('FLL(Samples[Selectors[Index]],Samples[0],1)', 1, [13, 13]),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertIsNone(memory.values['labselectors'][1])
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', index)
                engine.enter_run()
                self.assertEqual(memory.read('LabValues'), samples)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_block_instructions_still_need_the_value_of_a_known_length_address(self):
        for instruction in (
            'COP(Samples[0],Samples[1],Selectors[Index])',
            'CPS(Samples[0],Samples[1],Selectors[Index])',
            'FLL(42,Samples[0],Selectors[Index])',
        ):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertTrue(any('Prescan rolled back:' in blocker and 'Unknown' in blocker
                                    and 'Selectors[Index]' in blocker for blocker in engine.blockers),
                                engine.blockers)
                self.assertEqual(engine.memory.read('LabValues'), [12, 13])
                self.assertEqual(engine.prescan_count, 0)

    def test_authored_prescan_copy_propagates_an_omitted_value_at_a_known_start(self):
        instruction = 'COP(Samples[Selectors[Index]],Samples[0],1)'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.values['labvalues'][1] = None
        engine.enter_run()
        self.assertEqual(memory.read('LabValues', mutable=False), [None, None])
        self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_bit_transfers_skip_omitted_array_indices_during_authored_prescan(self):
        for instruction, samples in (
            ('MVM(Samples[Selectors[Index]],15,Samples[0])', [93, 13]),
            ('MVM(42,Samples[Selectors[Index]],Samples[0])', [88, 13]),
            ('MVM(42,15,Samples[Selectors[Index]])', [89, 10]),
            ('BTD(Samples[Selectors[Index]],0,Samples[0],4,4)', [217, 13]),
            ('BTD(3,0,Samples[Selectors[Index]],1,2)', [89, 15]),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabValues'), samples)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_dtr_skips_omitted_array_indices_during_authored_prescan(self):
        for instruction, samples in (
            ('DTR(Samples[Selectors[Index]],255,Samples[0])', [13, 13]),
            ('DTR(Samples[0],Samples[Selectors[Index]],Samples[1])', [89, 9]),
            ('DTR(Samples[0],255,Samples[Selectors[Index]])', [89, 89]),
            ('DTR(Samples[Selectors[Index]],0,Samples[0])', [0, 13]),
        ):
            for powered in (False, True):
                with self.subTest(instruction=instruction, powered=powered):
                    self.setUp()
                    rung = instruction if powered else 'AFI()' + instruction
                    engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(
                        root, rung, separate_tail=True))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    self.assertEqual(memory.read('LabValues'), [89, 13])
                    self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                    self.assertFalse(memory.read('FaultWitness'))
                    self.assertIsNone(engine.last_cleared_program_fault)

                    memory.write('LabSelectors[1]', 1)
                    engine.enter_run()
                    self.assertEqual(memory.read('LabValues'), samples)
                    self.assertEqual(memory.read('SpeedCommand'), 61)
                    self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_dtr_still_needs_a_required_source_at_a_known_address(self):
        for prefix in ('', 'AFI()'):
            with self.subTest(prefix=prefix):
                self.setUp()
                instruction = prefix + 'DTR(Selectors[Index],255,Samples[1])'
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(
                    root, instruction, separate_tail=True))
                self.assertEqual(len(engine.blockers), 1)
                self.assertRegex(engine.blockers[0], r'Prescan rolled back:.*Unknown.*Selectors\[Index\]')
                self.assertEqual(engine.memory.read('LabValues'), [12, 13])
                self.assertEqual(engine.prescan_count, 0)

    def test_float_predicates_defer_omitted_indices_in_authored_prescan(self):
        for dtype in ('REAL', 'LREAL'):
            for name, sample in (('ISNAN', 'nan'), ('ISINF', 'inf'), ('ISINF', '-inf')):
                with self.subTest(dtype=dtype, instruction=name, sample=sample):
                    self.setUp()
                    instruction = f'{name}(Floats[Selectors[Index]])MOV(42,Samples[1])'
                    engine = self.engine(mutate=lambda root: omitted_authored_prescan_float_predicate_fixture(
                        root, instruction, dtype))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    self.assertEqual(memory.read('LabFloats[0]'), 2.5)
                    self.assertEqual(memory.read('LabFloats[1]'), 6.25)
                    self.assertEqual(memory.read('LabValues'), [89, 13])
                    self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                    self.assertIsNone(engine.last_cleared_program_fault)

                    memory.write('LabSelectors[1]', 0)
                    engine.enter_run()
                    self.assertEqual(memory.read('LabValues'), [89, 13])
                    self.assertEqual(memory.read('SpeedCommand'), 61)

                    memory.write_floating_exception('LabFloats[1]', float(sample))
                    memory.write('LabSelectors[1]', 1)
                    engine.enter_run()
                    self.assertEqual(str(memory.read('LabFloats[1]')), sample)
                    self.assertEqual(memory.read('LabValues'), [89, 42])
                    self.assertEqual(memory.read('SpeedCommand'), 61)
                    self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_float_predicates_skip_inactive_indices_and_require_reached_values(self):
        for name in ('ISNAN', 'ISINF'):
            with self.subTest(instruction=name):
                self.setUp()
                off = f'AFI(){name}(Floats[Selectors[Index]])MOV(42,Samples[1])'
                inactive = self.engine(mutate=lambda root: omitted_authored_prescan_float_predicate_fixture(
                    root, off, 'LREAL'))
                self.assertEqual(inactive.blockers, [])
                self.assertEqual(inactive.memory.read('SpeedCommand'), 61)
                self.assertEqual(inactive.memory.read('LabValues'), [89, 13])

                self.setUp()
                reached = f'{name}(Floats[Index])MOV(42,Samples[1])'
                active = self.engine(mutate=lambda root: omitted_authored_prescan_float_predicate_fixture(
                    root, reached, 'REAL', omit_value=True))
                self.assertEqual(len(active.blockers), 1)
                self.assertRegex(active.blockers[0], r'Prescan rolled back:.*Unknown.*Floats')
                self.assertEqual(active.memory.read('LabValues'), [12, 13])
                self.assertEqual(active.prescan_count, 0)

    def test_authored_prescan_mvm_still_needs_a_required_mask_at_a_known_address(self):
        instruction = 'MVM(42,Selectors[Index],Samples[1])'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
        self.assertTrue(any('Prescan rolled back:' in blocker and 'Unknown' in blocker
                            and 'Selectors[Index]' in blocker for blocker in engine.blockers), engine.blockers)
        self.assertEqual(engine.memory.read('LabValues'), [12, 13])
        self.assertEqual(engine.prescan_count, 0)

    def test_authored_prescan_partial_btd_still_needs_preserved_bits_at_a_known_address(self):
        instruction = 'BTD(3,0,Samples[Selectors[Index]],1,2)'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.write('LabValues[0]', 12)
        memory.values['labvalues'][1] = None
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, r'Prescan rolled back:.*Unknown.*Samples'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)

    def test_comparisons_skip_omitted_array_indices_during_authored_prescan(self):
        sample = 'Samples[Selectors[Index]]'
        instructions = (
            f'EQU({sample},13)', f'NEQ(12,{sample})',
            f'LES({sample},14)', f'LEQ(13,{sample})',
            f'GRT({sample},12)', f'GEQ(13,{sample})',
            f'LIM({sample},13,14)', f'LIM(12,{sample},14)', f'LIM(12,13,{sample})',
            f'MEQ({sample},7,5)', f'MEQ(29,{sample},31)', f'MEQ(5,7,{sample})',
            f'MEQ({sample},0,57)', f'CMP({sample} + 1 = 14)',
        )
        for instruction in instructions:
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_comparisons_still_fault_on_required_data_at_known_addresses(self):
        for instruction in ('EQU(Selectors[Index],13)', 'LIM(12,Selectors[Index],14)',
                            'MEQ(29,Selectors[Index],21)', 'CMP(Selectors[Index] + 1 = 14)'):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertTrue(any('Prescan rolled back:' in blocker and 'Unknown' in blocker
                                    and 'Selectors[Index]' in blocker for blocker in engine.blockers),
                                engine.blockers)
                self.assertEqual(engine.memory.read('LabValues'), [12, 13])
                self.assertEqual(engine.prescan_count, 0)

    def test_authored_prescan_equ_can_compare_the_same_omitted_cell_at_a_known_address(self):
        instruction = 'EQU(Selectors[Index],Selectors[Index])'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
        self.assertEqual(engine.blockers, [])
        self.assertIsNone(engine.memory.values['labselectors'][1])
        self.assertEqual(engine.memory.read('SpeedCommand'), 61)

    def test_bit_instructions_skip_omitted_indices_during_authored_prescan(self):
        sample = 'Samples[Selectors[Index]]'
        cases = (
            (f'XIC({sample}.0)MOV(7,Samples[0])', [7, 13]),
            (f'XIO({sample}.1)MOV(7,Samples[0])', [7, 13]),
            (f'OTE({sample}.1)', [89, 15]),
            (f'AFI()OTE({sample}.0)', [89, 12]),
            (f'OTL({sample}.1)', [89, 15]),
            (f'OTU({sample}.0)', [89, 12]),
            (f'ONS({sample}.1)MOV(7,Samples[0])', [7, 15]),
            (f'OSR({sample}.1,Samples[0].1)', [91, 15]),
            (f'OSF({sample}.1,Samples[0].0)', [88, 15]),
            ('XIC(Samples[0].[Selectors[Index]+2])MOV(7,Samples[0])', [7, 13]),
            ('AFI()OTE(Samples[0].[Selectors[Index]+2])', [81, 13]),
            ('ONS(Samples[1].[Selectors[Index]])MOV(7,Samples[0])', [7, 15]),
        )
        for instruction, expected in cases:
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(
                    root, instruction, separate_tail=True))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabValues'), expected)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_restores_packed_one_shot_storage_after_late_index_omission(self):
        cases = (
            ('OTU(Samples[0].0)OSR(Samples[0].0,Samples[Selectors[Samples[0]-88]].1)', 88, 89),
            ('AFI()OSF(Samples[0].0,Samples[Selectors[89-Samples[0]]].1)', 89, 88),
            ('OTU(Samples[0].0)OSR(Samples[0].0,Samples[1].[Selectors[Samples[0]-88]])', 88, 89),
            ('AFI()OSF(Samples[0].0,Samples[1].[Selectors[89-Samples[0]]])', 89, 88),
        )
        for instruction, original, stored in cases:
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(
                    root, instruction, separate_tail=True))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertEqual(memory.read('LabValues'), [original, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabValues'), [stored, 15])
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_false_contacts_and_latches_skip_live_addresses(self):
        instruction = 'AFI()XIC(Samples[Selectors[Index]].0)OTL(Samples[0].[Selectors[Index]])'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(
            root, instruction, separate_tail=True))
        self.assertEqual(engine.blockers, [])
        self.assertIsNone(engine.memory.values['labselectors'][1])
        self.assertEqual(engine.memory.read('LabValues'), [89, 13])
        self.assertEqual(engine.memory.read('SpeedCommand'), 61)

    def test_authored_prescan_bit_instructions_still_fault_on_required_data_at_known_addresses(self):
        for instruction in ('XIC(Selectors[Index].0)', 'ONS(Selectors[Index].0)', 'OTE(Selectors[Index].[0])',
                            'OSR(Samples[0].1,Selectors[Index].0)'):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertTrue(any('Prescan rolled back:' in blocker and 'Unknown' in blocker
                                    and 'Selectors[Index]' in blocker for blocker in engine.blockers),
                                engine.blockers)
                self.assertEqual(engine.memory.read('LabValues'), [12, 13])
                self.assertEqual(engine.prescan_count, 0)

    def test_authored_prescan_indirect_bit_selector_still_faults_for_an_invalid_bit(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(
            root, 'OTE(Samples[0].[Selectors[Index]])'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 32)
        memory.write('LabValues[0]', 12)
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, 'Prescan rolled back:.*Invalid indirect integer bit selection'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_omitted_indirect_bit_selector_still_faults_during_scan(self):
        def fixture(root):
            omitted_authored_prescan_instruction_fixture(root, 'OTE(Samples[0].[Selectors[Index]])')
            tail = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent/Rung[@Number="3"]/Text')
            tail.text = 'XIC(PartSensor)OTE(LabValues[0].[LabSelectors[1]]);'

        engine = self.engine(mutate=fixture)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        engine.enter_run()
        memory.values['labselectors'][1] = None
        memory.write('PartSensor', True)
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        with self.assertRaisesRegex(ModelError, 'Unknown.*LabSelectors'):
            engine.step()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_scalar_math_skips_omitted_indices_during_authored_prescan(self):
        sample = 'Samples[Selectors[Index]]'
        cases = (
            (f'ADD(Samples[0],1,{sample})', [89, 90]),
            (f'ADD(2147483647,1,{sample})', [89, -2147483648]),
            (f'SUB({sample},1,Samples[0])', [12, 13]),
            (f'MUL(2.0,{sample},Samples[0])', [26, 13]),
            (f'DIV(65,{sample},Samples[0])', [5, 13]),
            (f'MOD(20,{sample},Samples[0])', [7, 13]),
            (f'NEG({sample},Samples[0])', [-13, 13]),
            (f'ABS({sample},Samples[0])', [13, 13]),
            (f'AND({sample},0,Samples[0])', [0, 13]),
            (f'OR({sample},16,Samples[0])', [29, 13]),
            (f'XOR({sample},5,Samples[0])', [8, 13]),
            (f'NOT({sample},Samples[0])', [-14, 13]),
            (f'CPT(Samples[0],{sample}+1)', [14, 13]),
            (f'CPT({sample},Samples[0]+1)', [89, 90]),
        )
        for instruction, expected in cases:
            with self.subTest(instruction=instruction):
                self.setUp()

                def fixture(root):
                    omitted_authored_prescan_instruction_fixture(root, instruction)
                    root.find('Controller').set('ReportMinorOverflow', 'true')

                engine = self.engine(mutate=fixture)
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertFalse(memory.minor_fault)
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabValues'), expected)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_arithmetic_still_needs_required_values_at_resolved_addresses(self):
        for instruction in ('ADD(Selectors[Index],1,Samples[0])',
                            'CPT(Samples[0],Selectors[Index]+1)', 'AND(Selectors[Index],1,Samples[0])'):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertTrue(any('Prescan rolled back:' in blocker and 'Unknown' in blocker
                                    and 'Selectors[Index]' in blocker for blocker in engine.blockers),
                                engine.blockers)
                self.assertEqual(engine.memory.read('LabValues'), [12, 13])
                self.assertEqual(engine.prescan_count, 0)

    def test_authored_prescan_determines_zero_result_for_an_omitted_value_at_a_known_index(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(
            root, 'AND(Selectors[Index],0,Samples[0])'))
        self.assertEqual(engine.blockers, [])
        self.assertIsNone(engine.memory.values['labselectors'][1])
        self.assertEqual(engine.memory.read('LabValues'), [0, 13])
        self.assertEqual(engine.memory.read('SpeedCommand'), 61)

    def test_standalone_math_skips_omitted_indices_during_authored_prescan(self):
        from test_math_operands import CASES, instruction

        sample = 'Samples[Selectors[Index]]'
        cases = [(instruction(name, source=sample, dest='Samples[0]'), value, [result, value])
                 for name, (value, result) in CASES.items()]
        cases.extend((
            (f'SQR(-16,{sample})', 13, [89, 4]),
            (f'XPY(2,{sample},Samples[0])', 3, [8, 3]),
            (f'XPY({sample},0,Samples[0])', 13, [1, 13]),
        ))
        for text, source, expected in cases:
            with self.subTest(instruction=text):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, text))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertFalse(memory.minor_fault)
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                memory.write('LabValues[1]', source)
                engine.enter_run()
                self.assertEqual(memory.read('LabValues'), expected)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_standalone_math_requires_needed_values_at_resolved_addresses(self):
        for instruction in ('SQR(Selectors[Index],Samples[0])', 'XPY(2,Selectors[Index],Samples[0])'):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertTrue(any('Prescan rolled back:' in blocker and 'Unknown' in blocker
                                    and 'Selectors[Index]' in blocker for blocker in engine.blockers),
                                engine.blockers)
                self.assertEqual(engine.memory.read('LabValues'), [12, 13])
                self.assertEqual(engine.prescan_count, 0)

    def test_authored_prescan_xpy_can_evaluate_an_omitted_base_at_a_resolved_address(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(
            root, 'XPY(Selectors[Index],0,Samples[0])'))
        self.assertEqual(engine.blockers, [])
        self.assertIsNone(engine.memory.values['labselectors'][1])
        self.assertEqual(engine.memory.read('LabValues'), [1, 13])
        self.assertEqual(engine.memory.read('SpeedCommand'), 61)

    def test_authored_prescan_standalone_math_still_rolls_back_for_domain_errors(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(
            root, 'LN(Samples[Selectors[Index]],Samples[0])'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.write('LabValues[1]', 0)
        memory.write('LabValues[0]', 12)
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, 'Prescan rolled back:.*LN outside the finite REAL math profile'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_numeric_conversions_skip_omitted_indices_during_authored_prescan(self):
        sample = 'Samples[Selectors[Index]]'
        cases = (
            (f'FRD({sample},Samples[0])', 0x25, [25, 0x25]),
            (f'FRD(16#0000_0025,{sample})', 13, [89, 25]),
            (f'TOD({sample},Samples[0])', 13, [0x13, 13]),
            (f'TOD(37,{sample})', 13, [89, 0x37]),
            (f'SWPB({sample},REVERSE,Samples[0])', 13, [0x0D000000, 13]),
            (f'SWPB(Samples[0],WORD,{sample})', 13, [89, 0x00590000]),
            (f'TRN(-12.75L,{sample})', 13, [89, -12]),
            (f'SIZE({sample},0,Samples[0])', 13, [2, 13]),
            (f'SIZE(Samples,{sample},Samples[0])', 0, [2, 0]),
            (f'SIZE(Samples,0,{sample})', 13, [89, 2]),
        )
        for instruction, source, expected in cases:
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertFalse(memory.minor_fault)
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                memory.write('LabValues[1]', source)
                engine.enter_run()
                self.assertEqual(memory.read('LabValues'), expected)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_trn_can_defer_an_omitted_real_source_index(self):
        def fixture(root):
            omitted_authored_prescan_instruction_fixture(root, 'TRN(RealSamples[Selectors[Index]],Samples[0])')
            tags = root.find('./Controller/Tags')
            tag = ET.SubElement(tags, 'Tag', Name='LabRealSamples', DataType='REAL',
                                Dimensions='2', TagType='Base')
            data = ET.SubElement(tag, 'Data', Format='Decorated')
            array = ET.SubElement(data, 'Array', DataType='REAL', Dimensions='2')
            ET.SubElement(array, 'Element', Index='[0]', Value='6.25')
            ET.SubElement(array, 'Element', Index='[1]', Value='-6.25')
            wrapper = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Parameters')
            ET.SubElement(wrapper, 'Parameter', Name='RealSamples', TagType='Base', DataType='REAL',
                          Usage='InOut', Dimensions='2', Required='true', Visible='true')
            set_fault_instruction(root, 'LabWrapper(NestedScale,2.5,SpeedCommand,LabIndex,LabValues,'
                                       'LabSelectors,LabRealSamples)')

        engine = self.engine(mutate=fixture)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        self.assertEqual(memory.read('LabValues'), [89, 13])
        self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
        memory.write('LabSelectors[1]', 1)
        engine.enter_run()
        self.assertEqual(memory.read('LabValues'), [-6, 13])
        self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_conversions_require_needed_values_at_resolved_addresses(self):
        for instruction in ('FRD(Selectors[Index],Samples[0])', 'TOD(Selectors[Index],Samples[0])',
                            'SIZE(Samples,Selectors[Index],Samples[0])'):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertTrue(any('Prescan rolled back:' in blocker and 'Unknown' in blocker
                                    and 'Selectors[Index]' in blocker for blocker in engine.blockers),
                                engine.blockers)
                self.assertEqual(engine.memory.read('LabValues'), [12, 13])
                self.assertEqual(engine.prescan_count, 0)

    def test_authored_prescan_swpb_and_size_keep_their_resolved_omitted_value_rules(self):
        for instruction, expected in (
            ('SWPB(Selectors[Index],REVERSE,Samples[0])', None),
            ('SIZE(Selectors[Index],0,Samples[0])', 2),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(root, instruction))
                self.assertEqual(engine.blockers, [])
                self.assertIsNone(engine.memory.values['labselectors'][1])
                self.assertEqual(engine.memory.read('LabValues', mutable=False), [expected, 13])
                self.assertEqual(engine.memory.read('SpeedCommand'), 61)

    def test_authored_prescan_size_still_rolls_back_for_an_invalid_dimension(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_instruction_fixture(
            root, 'SIZE(Samples,Samples[Selectors[Index]],Samples[0])'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.write('LabValues[0]', 12)
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, r'Prescan rolled back:.*SIZE dimension must be 0\.\.2'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_string_instructions_skip_omitted_indices_during_authored_prescan(self):
        sel = 'Selectors[Index]'
        cases = (
            (f'CONCAT(TextSource[0],TextSource[1],TextResult[{sel}])', 'LabTextResults[1]', 'AbC123AbCXY'),
            (f'MID(TextSource[0],3,Positions[{sel}],TextResult[1])', 'LabTextResults[1]', 'AbC'),
            (f'DTOS(Samples[{sel}],TextResult[1])', 'LabTextResults[1]', '13'),
            (f'STOD(TextSource[0],Samples[{sel}])', 'LabValues[1]', 123),
            (f'FIND(TextSource[{sel}],TextSource[1],1,Samples[0])', 'LabValues[0]', 1),
            (f'INSERT(TextSource[0],TextSource[{sel}],1,TextResult[1])', 'LabTextResults[1]', 'XYAbC123AbC'),
            (f'DELETE(TextSource[0],Positions[{sel}],1,TextResult[1])', 'LabTextResults[1]', 'bC123AbC'),
            (f'LOWER(TextSource[0],TextResult[{sel}])', 'LabTextResults[1]', 'abc123abc'),
            (f'UPPER(TextSource[{sel}-1],TextResult[1])', 'LabTextResults[1]', 'ABC123ABC'),
            (f'STOR(TextSource[0],RealValues[{sel}])', 'LabReals[1]', 123.0),
            (f'RTOS(RealValues[{sel}],TextResult[1])', 'LabTextResults[1]', '6.25'),
        )
        for instruction, target, expected in cases:
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_string_fixture(root, instruction))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                saved_strings = engine.project.initial['labtextresults']
                self.assertEqual(memory.read('LabTextResults', mutable=False), saved_strings)
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('LabReals'), [2.5, 6.25])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                if isinstance(expected, str):
                    self.assertEqual(memory.string(target), expected)
                    data = memory.read(target, mutable=False)['DATA']
                    self.assertEqual(data[len(expected):], saved_strings[1]['DATA'][len(expected):])
                else:
                    self.assertEqual(memory.read(target), expected)
                    self.assertEqual(memory.read('LabTextResults', mutable=False), saved_strings)
                self.assertEqual(memory.read('LabTextResults[0]', mutable=False), saved_strings[0])
                self.assertEqual(memory.read('LabText', mutable=False), engine.project.initial['labtext'])
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_string_operations_require_a_needed_value_at_a_resolved_address(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_string_fixture(
            root, 'MID(TextSource[0],3,Selectors[Index],TextResult[1])'))
        self.assertTrue(any('Prescan rolled back:' in blocker and 'Unknown' in blocker
                            and 'Selectors[Index]' in blocker for blocker in engine.blockers),
                        engine.blockers)
        self.assertEqual(engine.memory.read('LabValues'), [12, 13])
        self.assertEqual(engine.memory.read('LabTextResults', mutable=False), engine.project.initial['labtextresults'])
        self.assertEqual(engine.prescan_count, 0)

    def test_authored_prescan_string_operations_still_roll_back_for_invalid_position(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_string_fixture(
            root, 'DELETE(TextSource[0],Positions[Selectors[Index]],1,TextResult[1])'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.write('LabPositions[1]', 0)
        memory.write('LabValues[0]', 12)
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, 'Prescan rolled back:.*DELETE: Type 4 Code 56'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_timers_and_counters_skip_omitted_records_during_authored_prescan(self):
        record = 'Records[Selectors[Index]]'
        cases = (
            (f'TON({record},?,?)', 'TIMER', {}, dict(EN=True, TT=True)),
            (f'AFI()TON({record},?,?)', 'TIMER', dict(EN=True, TT=True, DN=True),
             dict(EN=False, TT=False, DN=False, ACC=0)),
            (f'AFI()TOF({record},?,?)', 'TIMER', dict(EN=True, DN=True), dict(EN=False, TT=True)),
            (f'RTO({record},?,?)', 'TIMER', {}, dict(EN=True, TT=True)),
            (f'CTU({record},?,?)', 'COUNTER', {}, dict(CU=True, ACC=8)),
            (f'CTD({record},?,?)', 'COUNTER', {}, dict(CD=True, ACC=6)),
            (f'AFI()CTU({record},?,?)', 'COUNTER', dict(CU=True), dict(CU=False)),
            (f'RES({record})', 'TIMER', dict(EN=True, TT=True, DN=True),
             dict(ACC=0, EN=False, TT=False, DN=False)),
            (f'RES({record})', 'COUNTER', dict(CU=True, OV=True),
             dict(ACC=0, CU=False, CD=False, DN=False, OV=False, UN=False)),
        )
        for instruction, dtype, members, updates in cases:
            with self.subTest(instruction=instruction, dtype=dtype):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_record_fixture(
                    root, instruction, dtype, **members))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                initial = engine.project.initial['labrecords']
                self.assertEqual(memory.read('LabRecords', mutable=False), initial)
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertEqual(engine.last_timer, {})
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabRecords', mutable=False), [initial[0], initial[1] | updates])
                history = {('labrecords', (1,)): 0} if dtype == 'TIMER' and not instruction.startswith('RES(') else {}
                self.assertEqual(engine.last_timer, history)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_res_keeps_control_progress_until_the_index_resolves(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_record_fixture(
            root, 'RES(Records[Selectors[Index]])', 'CONTROL'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        initial = engine.project.initial['labrecords']
        sibling, selected = ('labrecords', (0,)), ('labrecords', (1,))
        progress = {sibling, selected}
        engine._file_incremental.update(progress)
        engine._file_arithmetic_retry.update(progress)
        engine.enter_run()
        self.assertEqual(engine._file_incremental, progress)
        self.assertEqual(engine._file_arithmetic_retry, progress)
        self.assertEqual(memory.read('LabRecords', mutable=False), initial)
        self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])

        memory.write('LabSelectors[1]', 1)
        engine.enter_run()
        reset = {member: 0 if member == 'POS' else False for member in initial[1] if member != 'LEN'}
        self.assertEqual(memory.read('LabRecords', mutable=False), [initial[0], initial[1] | reset])
        self.assertEqual(engine._file_incremental, {sibling})
        self.assertEqual(engine._file_arithmetic_retry, {sibling})
        self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_false_res_skips_its_unavailable_record_address(self):
        for dtype in ('TIMER', 'COUNTER', 'CONTROL'):
            with self.subTest(dtype=dtype):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_record_fixture(
                    root, 'AFI()RES(Records[Selectors[Index]])', dtype))
                self.assertEqual(engine.blockers, [])
                self.assertIsNone(engine.memory.values['labselectors'][1])
                self.assertEqual(engine.memory.read('LabRecords', mutable=False), engine.project.initial['labrecords'])
                self.assertEqual(engine.memory.read('SpeedCommand'), 61)

    def test_authored_prescan_timer_and_counter_faults_still_roll_back_at_resolved_addresses(self):
        for name, dtype, member, value, diagnostic in (
            ('TON', 'TIMER', 'PRE', None, r'TIMER\.PRE is unknown'),
            ('TON', 'TIMER', 'PRE', -1, r'TIMER\.PRE is negative'),
            ('CTU', 'COUNTER', 'ACC', None, r'COUNTER\.ACC is unknown'),
        ):
            with self.subTest(instruction=name, member=member, value=value):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_record_fixture(
                    root, f'{name}(Records[Selectors[Index]],?,?)', dtype))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('LabSelectors[1]', 1)
                memory.values['labrecords'][1][member] = value
                memory.write('LabValues[0]', 12)
                before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
                count = engine.prescan_count
                with self.assertRaisesRegex(ModelError, f'Prescan rolled back:.*{diagnostic}'):
                    engine.enter_run()
                self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
                self.assertEqual(engine.prescan_count, count)
                self.assertEqual(engine.last_timer, {})
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_authored_prescan_shifts_restore_control_on_an_omitted_operand_index(self):
        for instruction, shifted in (
            ('BSL(Window[1],Records[0],Samples[1].[Selectors[Index]-1],?)', 13),
            ('BSR(Window[Selectors[Index]],Records[0],Samples[1].0,?)', 11),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(
                    root, instruction, LEN=4, POS=2, DN=True, ER=True, UL=True))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                initial = engine.project.initial['labrecords']
                self.assertEqual(memory.read('LabRecords', mutable=False), initial)
                self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabQueue'), [99, shifted, 2, 4, 77])
                expected = initial[0] | dict(EN=True, DN=True, ER=False, UL=False, POS=4)
                self.assertEqual(memory.read('LabRecords', mutable=False), [expected, initial[1]])
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_loads_restore_control_on_an_omitted_operand_index(self):
        for instruction, queue in (
            ('FFL(Samples[Selectors[Index]],Window[0],Records[0],?,?)', [99, 13, 2, 4, 77]),
            ('LFL(Samples[1],Window[Selectors[Index]],Records[0],?,?)', [99, 6, 13, 4, 77]),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(
                    root, instruction, LEN=3, POS=1, DN=True))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                initial = engine.project.initial['labrecords']
                self.assertEqual(memory.read('LabRecords', mutable=False), initial)
                self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabQueue'), queue)
                expected = initial[0] | dict(EN=True, DN=False, EM=False, POS=2)
                self.assertEqual(memory.read('LabRecords', mutable=False), [expected, initial[1]])
                self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_unloads_restore_queue_and_control_after_late_omission(self):
        for name, selector, result, queue in (
            ('FFU', 'Window[0]-5', 5, [6, 0, 2, 4, 77]),
            ('LFU', '(6-Window[1])/6', 6, [5, 0, 2, 4, 77]),
        ):
            with self.subTest(instruction=name):
                self.setUp()
                # Both destinations select a known index until the unload moves a queue element.
                instruction = (f'MOV(5,Window[0])OTL(Records[0].ER){name}('
                               f'Window[0],Samples[Selectors[{selector}]],Records[0],?,?)')
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(
                    root, instruction, LEN=2, POS=2, DN=True))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                initial = engine.project.initial['labrecords']
                self.assertEqual(memory.read('LabRecords', mutable=False), [initial[0] | dict(ER=True), initial[1]])
                self.assertEqual(memory.read('LabQueue'), [5, 6, 2, 4, 77])
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabQueue'), queue)
                self.assertEqual(memory.read('LabValues'), [89, result])
                expected = initial[0] | dict(EU=True, DN=False, EM=False, POS=1, ER=True)
                self.assertEqual(memory.read('LabRecords', mutable=False), [expected, initial[1]])
                self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_shift_requires_a_known_word_at_a_resolved_source_address(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(
            root, 'BSL(Window[1],Records[0],Samples[Selectors[Index]].0,?)', LEN=4))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.values['labvalues'][1] = None
        memory.write('LabValues[0]', 12)
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, r'Prescan rolled back:.*Unknown.*Samples'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)

    def test_authored_prescan_sequencers_restore_control_on_omitted_indices(self):
        cases = (
            ('SQI(Window[0],255,Samples[Selectors[Index]],Records[0],?,?)MOV(7,Samples[0])',
             dict(POS=1), dict(ER=False), [99, 13, 2, 4, 77], [7, 13]),
            ('SQO(Window[0],255,Samples[Selectors[Records[0].POS]-1],Records[0],?,?)',
             {}, dict(POS=1, EN=True, DN=False, ER=False), [99, 13, 2, 4, 77], [13, 13]),
            ('SQO(Window[0],255,Samples[Selectors[Index]],Records[0],?,?)',
             dict(EN=True, POS=2, DN=False), dict(DN=True), [99, 13, 2, 4, 77], [89, 2]),
            ('SQO(Window[0],Samples[Selectors[Index]],Samples[0],Records[0],?,?)',
             {}, dict(POS=1, EN=True, DN=False, ER=False), [99, 13, 2, 4, 77], [93, 13]),
            ('SQL(Window[Selectors[Index]],Samples[1],Records[0],?,?)',
             {}, dict(POS=1, EN=True, DN=False, ER=False), [99, 13, 13, 4, 77], [89, 13]),
            ('SQL(Window[0],Samples[Selectors[Records[0].POS]-1],Records[0],?,?)',
             {}, dict(POS=1, EN=True, DN=False, ER=False), [99, 89, 2, 4, 77], [89, 13]),
        )
        for instruction, fields, updates, table, samples in cases:
            with self.subTest(instruction=instruction):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(
                    root, 'MOV(13,Window[1])' + instruction, **(dict(LEN=2, DN=True, ER=True) | fields)))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                initial = engine.project.initial['labrecords']
                self.assertEqual(memory.read('LabRecords', mutable=False), initial)
                self.assertEqual(memory.read('LabQueue'), [99, 13, 2, 4, 77])
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabRecords', mutable=False), [initial[0] | updates, initial[1]])
                self.assertEqual(memory.read('LabQueue'), table)
                self.assertEqual(memory.read('LabValues'), samples)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_sqo_zero_mask_skips_the_unavailable_output_address(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(
            root, 'SQO(Window[0],0,Samples[Selectors[Index]],Records[0],?,?)', LEN=2))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        self.assertIsNone(memory.values['labselectors'][1])
        self.assertEqual(memory.read('LabValues'), [89, 13])
        self.assertEqual(memory.read('LabRecords[0].POS'), 1)
        self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_sqo_still_needs_an_indeterminate_mask_at_a_resolved_address(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(
            root, 'SQO(Window[0],Selectors[Index],Samples[0],Records[0],?,?)', LEN=2))
        self.assertTrue(any('Prescan rolled back:' in blocker and 'Unknown' in blocker
                            and 'Selectors[Index]' in blocker for blocker in engine.blockers),
                        engine.blockers)
        self.assertEqual(engine.memory.read('LabRecords', mutable=False), engine.project.initial['labrecords'])
        self.assertEqual(engine.memory.read('LabValues'), [12, 13])
        self.assertEqual(engine.prescan_count, 0)

    def test_authored_prescan_sql_can_load_omitted_data_from_a_resolved_address(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(
            root, 'SQL(Window[0],Selectors[Index],Records[0],?,?)', LEN=2))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        self.assertIsNone(memory.values['labselectors'][1])
        self.assertEqual(memory.read('LabQueue', mutable=False), [99, None, 2, 4, 77])
        self.assertEqual(memory.read('LabRecords[0].POS'), 1)
        self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_statistics_skip_omitted_operand_indices(self):
        operands = (
            ('Window[Selectors[Index]]', 'Results[0]', 'Records[0]', 0, 0),
            ('Window[1]', 'Results[Selectors[Index]]', 'Records[0]', 1, 0),
            ('Window[1]', 'Results[0]', 'Records[Selectors[Index]]', 0, 1),
        )
        for name, result in (('AVE', 4.0), ('STD', 2.0)):
            for source, destination, control, result_index, control_index in operands:
                text = f'{name}({source},0,{destination},{control},?,?)'
                with self.subTest(instruction=text):
                    self.setUp()
                    engine = self.engine(mutate=lambda root: omitted_authored_prescan_statistics_fixture(root, text))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    initial = engine.project.initial['labrecords']
                    self.assertEqual(memory.read('LabRecords', mutable=False), initial)
                    self.assertEqual(memory.read('LabStats'), [11.0, 22.0])
                    self.assertEqual(memory.read('LabValues'), [89, 13])
                    self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                    self.assertFalse(memory.read('FaultWitness'))
                    self.assertIsNone(engine.last_cleared_program_fault)

                    memory.write('LabSelectors[1]', 1)
                    engine.enter_run()
                    results = [11.0, 22.0]
                    results[result_index] = result
                    records = initial.copy()
                    records[control_index] = records[control_index] | dict(EN=True, DN=True, ER=False, POS=3)
                    self.assertEqual(memory.read('LabStats'), results)
                    self.assertEqual(memory.read('LabRecords', mutable=False), records)
                    self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
                    self.assertEqual(memory.read('SpeedCommand'), 61)
                    self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_statistics_validate_destination_before_latching_extent_error(self):
        for name in ('AVE', 'STD'):
            with self.subTest(instruction=name):
                self.setUp()
                text = f'{name}(Window[4],0,Results[Selectors[Index]],Records[0],?,?)'
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_statistics_fixture(root, text))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                initial = engine.project.initial['labrecords']
                self.assertEqual(memory.read('LabRecords', mutable=False), initial)
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                expected = initial[0] | dict(EN=True, DN=False, ER=True, POS=1)
                self.assertEqual(memory.read('LabRecords', mutable=False), [expected, initial[1]])
                self.assertEqual(memory.read('LabStats'), [11.0, 22.0])
                self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_sort_skips_omitted_window_until_the_index_is_available(self):
        text = 'SRT(Window[Selectors[Index]],0,Records[0],?,?)'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(root, text, LEN=3))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        initial = engine.project.initial['labrecords']
        self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
        self.assertEqual(memory.read('LabRecords', mutable=False), initial)
        self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])

        memory.write('LabSelectors[1]', 1)
        engine.enter_run()
        self.assertEqual(memory.read('LabQueue'), [99, 2, 4, 6, 77])
        self.assertEqual(memory.read('LabRecords', mutable=False), [initial[0] | dict(EN=True, DN=True), initial[1]])
        self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_sort_still_requires_orderable_values_at_resolved_addresses(self):
        text = 'SRT(Window[Selectors[Index]],0,Records[0],?,?)'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(root, text, LEN=3))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.values['labqueue'][2] = None
        memory.write('LabValues[0]', 12)
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, r'Prescan rolled back:.*Unknown.*LabQueue\[2\]'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)

    def test_authored_prescan_file_instructions_restore_the_interrupted_all_or_numeric_call(self):
        fal = 'FAL(Records[0],?,?,'
        fsc = 'FSC(Records[0],?,?,'
        position = 'Records[0].POS'
        cases = (
            ('FAL ALL', 2, f'{fal}ALL,Window[0],Window[0]+Samples[Selectors[{position}]])',
             20, {}, 122, dict(EN=True, DN=True, POS=1)),
            ('FAL numeric', 3, f'RES(Records[0]){fal}1,Window[0],Window[0]+1)'
             f'{fal}2,Window[0],Window[0]+Samples[Selectors[{position}-1]])',
             21, dict(EN=True), 123, dict(EN=True, DN=True, POS=2)),
            ('FSC ALL', 2, f'{fsc}ALL,Samples[Selectors[{position}]]=13)',
             20, {}, 20, dict(EN=True, DN=True, FD=True, IN=True, POS=1)),
            ('FSC packed-bit', 2, f'{fsc}ALL,Samples[1].[Selectors[{position}]+1]=Samples[0].0)',
             20, {}, 20, dict(EN=True, DN=True, FD=True, IN=True, POS=1)),
            ('FSC numeric', 3, f'RES(Records[0]){fsc}1,Samples[0]=13)'
             f'{fsc}2,Samples[Selectors[{position}-1]]=13)',
             20, dict(EN=True), 20, dict(EN=True, DN=True, FD=True, IN=True, POS=2)),
        )
        for name, length, work, saved, before, result, after in cases:
            with self.subTest(instruction=name):
                self.setUp()
                text = 'MOV(20,Window[0])' + work
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(root, text, LEN=length))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                initial = engine.project.initial['labrecords']
                self.assertEqual(memory.read('LabQueue'), [saved, 6, 2, 4, 77])
                self.assertEqual(memory.read('LabRecords', mutable=False), [initial[0] | before, initial[1]])
                self.assertEqual(memory.read('LabValues'), [89, 13])
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertIsNone(engine.last_cleared_program_fault)

                if name == 'FAL ALL':
                    retry = ('labrecords', (0,))
                    engine._file_arithmetic_retry.add(retry)
                    engine.enter_run()
                    self.assertEqual(engine._file_arithmetic_retry, {retry})
                    self.assertEqual(memory.read('LabQueue[0]'), saved)

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                self.assertEqual(memory.read('LabQueue'), [result, 6, 2, 4, 77])
                self.assertEqual(memory.read('LabRecords', mutable=False), [initial[0] | after, initial[1]])
                self.assertFalse(engine._file_arithmetic_retry)
                self.assertEqual(memory.read('SpeedCommand'), 61)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))

    def test_authored_prescan_file_inc_keeps_prior_progress_on_omitted_row(self):
        for name, first, next_row, saved, result, flags in (
            ('FAL', 'Window[0],21', 'Window[1],Samples[Selectors[Records[0].POS]]', 21, 13, {}),
            ('FSC', 'Samples[0]=13', 'Samples[Selectors[Records[0].POS]]=13', 99, 6, dict(FD=True, IN=True)),
        ):
            with self.subTest(instruction=name):
                self.setUp()
                prefix = f'{name}(Records[0],?,?,INC,'
                text = f'RES(Records[0]){prefix}{first})[AFI(){prefix}{first}),NOP()]{prefix}{next_row})'
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(root, text, LEN=2))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                initial = engine.project.initial['labrecords']
                progress = {('labrecords', (0,))}
                self.assertEqual(engine._file_incremental, progress)
                self.assertEqual(memory.read('LabQueue'), [saved, 6, 2, 4, 77])
                self.assertEqual(memory.read('LabRecords', mutable=False), initial)
                self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])

                memory.write('LabSelectors[1]', 1)
                engine.enter_run()
                expected = initial[0] | dict(EN=True, DN=True, POS=1) | flags
                self.assertEqual(memory.read('LabRecords', mutable=False), [expected, initial[1]])
                self.assertEqual(memory.read('LabQueue'), [saved, result, 2, 4, 77])
                self.assertEqual(engine._file_incremental, progress)
                self.assertEqual(memory.read('SpeedCommand'), 61)

    def test_authored_prescan_file_arithmetic_still_rolls_back_for_required_data_at_a_resolved_address(self):
        text = 'FAL(Records[0],?,?,ALL,Window[0],Window[0]+Samples[Selectors[Records[0].POS]])'
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_queue_fixture(root, text, LEN=2))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.values['labvalues'][1] = None
        memory.write('LabValues[0]', 12)
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, r'Prescan rolled back:.*Unknown.*Samples'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)

    def test_authored_prescan_bit_diagnostic_restores_both_controls_for_omitted_indices(self):
        for name in ('FBC', 'DDT'):
            start = 'Selectors[Index]'
            for operand, source, reference, result, compare, control, selected in (
                ('source', f'Samples[{start}]', 'Window[0]', 'Offsets[0]', 'Records[0]', 'Records[1]', 0),
                ('reference', 'Samples[0]', f'Window[{start}]', 'Offsets[0]', 'Records[0]', 'Records[1]', 0),
                ('result', 'Samples[0]', 'Window[0]', f'Offsets[{start}]', 'Records[0]', 'Records[1]', 0),
                ('compare control', 'Samples[0]', 'Window[0]', 'Offsets[0]', f'Records[{start}]', 'Records[1]', 0),
                ('result control', 'Samples[0]', 'Window[0]', 'Offsets[0]', 'Records[0]', f'Records[{start}]', 1),
            ):
                with self.subTest(name=name, operand=operand):
                    self.setUp()
                    call = f'{name}({source},{reference},{result},{compare},?,?,{control},?,?)'
                    instruction = 'MOV(77,Window[4])MOV(-5,Offsets[2])' + call
                    engine = self.engine(mutate=lambda root: omitted_authored_prescan_bit_diagnostic_fixture(
                        root, instruction))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    initial = engine.project.initial['labrecords']
                    self.assertEqual(memory.read('LabRecords'), initial)
                    self.assertEqual(memory.read('LabOffsets'), [-1, -1, -5])
                    self.assertEqual(memory.read('LabQueue'), [99, 6, 2, 4, 77])
                    self.assertEqual(memory.read('LabValues'), [89, 13])
                    self.assertEqual(memory.read('SpeedCommand'), engine.project.initial['speedcommand'])
                    self.assertFalse(memory.read('FaultWitness'))
                    self.assertIsNone(engine.last_cleared_program_fault)

                    memory.write('LabSelectors[1]', selected)
                    engine.enter_run()
                    self.assertEqual(memory.read('LabRecords'), [
                        initial[0] | dict(POS=4, EN=True, DN=True, FD=True, ER=False),
                        initial[1] | dict(POS=2, DN=False),
                    ])
                    self.assertEqual(memory.read('LabOffsets'), [1, 3, -5])
                    self.assertEqual(memory.read('LabQueue'), [105 if name == 'DDT' else 99, 6, 2, 4, 77])
                    self.assertEqual(memory.read('SpeedCommand'), 61)
                    self.assertEqual(engine.scan_count, 0)

                    if operand.endswith(' control'):
                        memory.write('LabSelectors[1]', 1 - selected)
                        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
                        count = engine.prescan_count
                        with self.assertRaisesRegex(ModelError, r'Prescan rolled back:.*distinct storage'):
                            engine.enter_run()
                        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
                        self.assertEqual(engine.prescan_count, count)

    def test_authored_prescan_bit_diagnostic_rejects_fixed_control_overlap_at_load(self):
        for name in ('FBC', 'DDT'):
            with self.subTest(name=name):
                self.setUp()
                call = f'{name}(Samples[0],Window[0],Offsets[0],Records[0],?,?,Records[0],?,?)'
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_bit_diagnostic_fixture(root, call))
                self.assertEqual(len(engine.blockers), 1)
                self.assertIn(f'AOI:LabWrapper/Prescan, rung 0: {name}:', engine.blockers[0])
                self.assertIn('controls require distinct storage', engine.blockers[0])
                self.assertEqual(engine.prescan_count, 0)

    def test_authored_prescan_bit_diagnostic_only_defers_a_reached_missing_address(self):
        for name in ('FBC', 'DDT'):
            with self.subTest(name=name):
                self.setUp()
                call = f'{name}(Samples[1],Window[0],Offsets[Selectors[Index]],Records[0],?,?,Records[1],?,?)'
                engine = self.engine(mutate=lambda root: omitted_authored_prescan_bit_diagnostic_fixture(
                    root, 'MOV(13,Window[0])' + call))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                self.assertIsNone(memory.at('labselectors', [1], mutable=False))
                self.assertEqual(memory.read('LabOffsets'), [-1, -1, 88])
                self.assertEqual(memory.read('SpeedCommand'), 61)

                memory.values['labvalues'][1] = None
                memory.write('LabValues[0]', 12)
                memory.write('LabRecords[0].EN', False)
                memory.write('LabRecords[0].DN', False)
                memory.write('LabRecords[0].POS', 0)
                before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
                count = engine.prescan_count
                with self.assertRaisesRegex(ModelError, r'Prescan rolled back:.*Unknown.*LabValues'):
                    engine.enter_run()
                self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
                self.assertEqual(engine.prescan_count, count)

    def test_nested_aoi_at_a_known_address_still_needs_its_prescan_input_value(self):
        engine = self.engine(mutate=lambda root: omitted_authored_prescan_call_fixture(root, 'binding'))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabSelectors[1]', 1)
        memory.values['labvalues'][1] = None
        before = copy.deepcopy((memory.values, memory.frames, engine.addons.instances))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, 'Prescan rolled back:.*Unknown.*Samples'):
            engine.enter_run()
        self.assertEqual((memory.values, memory.frames, engine.addons.instances), before)
        self.assertEqual(engine.prescan_count, count)
        self.assertFalse(engine.addons.prescan_recovery)

    def test_omitted_nested_binding_in_an_authored_st_prescan_still_faults(self):
        def configure(root):
            omitted_authored_prescan_call_fixture(root, 'binding')
            routine = root.find('.//AddOnInstructionDefinition[@Name="LabWrapper"]/Routines/Routine[@Name="Prescan"]')
            routine.set('Type', 'ST')
            routine.remove(routine.find('RLLContent'))
            line = ET.SubElement(ET.SubElement(routine, 'STContent'), 'Line', Number='0')
            line.text = 'LabScale(Core,Samples[Selectors[Index]],2.0,Result,Index,Samples);'

        engine = self.engine(mutate=configure)
        self.assertTrue(any('Prescan rolled back:' in blocker and 'Unknown' in blocker and
                            'Selectors' in blocker for blocker in engine.blockers), engine.blockers)

    def test_non_array_fault_in_authored_aoi_prescan_still_rolls_back_startup(self):
        engine = self.engine(mutate=lambda root: aoi_prescan_operand_fault_fixture(root, 'authored_division'))
        self.assertEqual(engine.blockers, [])
        engine.memory.write('LabIndex', 1)
        engine.memory.write('LabValues[1]', 0)
        engine.memory.write('FaultWitness', True)
        before = copy.deepcopy((engine.memory.values, engine.memory.frames))
        count = engine.prescan_count
        with self.assertRaisesRegex(ModelError, r'Prescan rolled back:.*(?:[Dd]ivision|divide) by zero'):
            engine.enter_run()
        self.assertEqual((engine.memory.values, engine.memory.frames), before)
        self.assertEqual(engine.prescan_count, count)
        self.assertFalse(engine.addons.prescan_recovery)

    def test_aoi_false_body_fault_skips_output_copy_and_keeps_enableout_false(self):
        for nested, changed, output, origin in (
            (False, 89, 13, 'AOI:LabWrapper/EnableInFalse'),
            (True, 88, 24, 'AOI:LabScale/Logic'),
        ):
            with self.subTest(nested=nested):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_false_body_fault_fixture(root, nested=nested))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                saved_output = memory.read('NestedScale.Result')
                memory.write('LabIndex', 2)
                memory.write('SpeedCommand', 50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn(f'{origin}, MOV: Array index outside bounds', fault['detail'])
                self.assertEqual(memory.read('LabValues'), [changed, 13])
                self.assertEqual(memory.read('NestedScale.Result'), saved_output)
                self.assertEqual(memory.read('SpeedCommand'), 50)
                self.assertTrue(memory.read('FaultWitness'))
                self.assertFalse(memory.read('NestedScale.EnableOut'))
                self.assertFalse(next(event['out'] for row in engine.trace for event in row['events']
                                      if event.get('recovered_fault')))
                engine.step()
                self.assertEqual(memory.read('LabValues'), [6, 13])
                self.assertEqual(memory.read('SpeedCommand'), output)
                self.assertFalse(memory.read('NestedScale.EnableOut'))

    def test_uncleared_aoi_false_body_fault_rolls_back_body_writes(self):
        engine = self.engine(mutate=lambda root: aoi_false_body_fault_fixture(root, clear=False))
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('LabIndex', 2)
        before = copy.deepcopy((memory.values, memory.frames))
        with self.assertRaisesRegex(ModelError, 'completed without clearing'):
            engine.step()
        self.assertEqual((memory.values, memory.frames), before)
        self.assertEqual(engine.scan_count, 0)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_false_aoi_input_transfer_fault_preserves_the_previous_instance(self):
        engine = self.engine(mutate=aoi_input_index_fault_fixture)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        instance = copy.deepcopy(memory.read('NestedScale'))
        bindings = copy.deepcopy(memory.frames)
        memory.write('LabIndex', 2)
        memory.write('LabSelect', 2)
        memory.write('SpeedCommand', 50)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
        self.assertIn('AOI input transfer: Array index outside bounds', fault['detail'])
        self.assertEqual(memory.read('NestedScale'), instance)
        self.assertEqual(memory.frames, bindings)
        self.assertEqual(memory.read('SpeedCommand'), 50)
        memory.write('LabValues[0]', 11)
        engine.step()
        self.assertEqual(memory.read('NestedScale.Readback'), 11)
        self.assertNotIn('selected', memory.frames['@AOI:nestedscale'])
        self.assertEqual(memory.read('LabValues'), [11, 13])
        self.assertEqual(memory.read('SpeedCommand'), 50)

    def test_uncleared_aoi_input_transfer_fault_rolls_back_scan(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_input_index_fault_fixture(root, clear=False))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('LabSelect', 1)
                memory.write('LabIndex', 2)
                memory.write('StartPB', enabled)
                before = copy.deepcopy((memory.values, memory.frames))
                with self.assertRaisesRegex(ModelError, 'completed without clearing'):
                    engine.step()
                self.assertEqual((memory.values, memory.frames), before)
                self.assertEqual(engine.scan_count, 0)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_aoi_output_fault_restores_post_body_values_before_handler(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                self.setUp()
                engine = self.engine(mutate=lambda root: aoi_output_index_fault_fixture(
                    root, authored_false=not enabled))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('LabValues[0]', 0)
                memory.write('LabValues[1]', 13)
                memory.write('LabIndex', 2)
                memory.write('StartPB', enabled)
                memory.write('SpeedCommand', 50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'LABWRAPPER'))
                self.assertIn('AOI output transfer: Array index outside bounds', fault['detail'])
                self.assertTrue(memory.read('FaultWitness'))
                self.assertEqual(memory.read('NestedScale.Result'), 124)
                self.assertIs(memory.read('NestedScale.EnableIn'), enabled)
                self.assertIs(memory.read('NestedScale.EnableOut'), enabled)
                self.assertEqual(memory.read('SpeedCommand'), 51 if enabled else 50)
                self.assertEqual(memory.read('LabValues'), [0, 13])
                engine.step()
                self.assertEqual(memory.read('LabValues'), [1, 124])
                self.assertEqual(memory.read('SpeedCommand'), 52 if enabled else 50)
                self.assertIs(engine.last_cleared_program_fault, fault)

    def test_uncleared_aoi_output_index_fault_rolls_back_the_whole_scan(self):
        engine = self.engine(mutate=lambda root: aoi_output_index_fault_fixture(root, clear=False))
        self.assertEqual(engine.blockers, [])
        engine.memory.write('LabValues[0]', 0)
        engine.memory.write('LabValues[1]', 13)
        engine.memory.write('LabIndex', 2)
        engine.memory.write('StartPB', True)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError, 'completed without clearing'):
            engine.step()
        self.assertEqual(engine.memory.values, before)
        self.assertEqual(engine.scan_count, 0)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_failed_program_fault_recovery_rolls_back_the_scan(self):
        cases = (
            ({'clear':False}, 'completed without clearing'),
            ({'handler_tail':'MOV(LabValues[LabIndex],SpeedSetpoint);'}, 'Program fault 4/20'),
            ({'main_tail':'CPT(SpeedCommand,1/0);'}, 'divide by zero'),
        )
        for options, expected in cases:
            with self.subTest(options=options):
                self.setUp()
                engine = self.engine(mutate=lambda root:ladder_fault_fixture(root,**options))
                self.assertEqual(engine.blockers,[])
                engine.memory.write('StartPB',True)
                engine.memory.write('LabIndex',2)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError,expected):
                    engine.step()
                self.assertEqual(engine.memory.values,before)
                self.assertEqual((engine.scan_count,engine.time_ms,engine.trace,engine.changes),(0,0,[],[]))
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertIsNone(engine._program_fault)

    def test_program_fault_routine_stays_out_of_normal_call_and_harness_paths(self):
        for main_tail, expected in (
            ('JSR(RecoverMove,0);','Normal calls to a Program fault routine'),
            ('GSV(Program,THIS,MajorFaultRecord,FaultWords[0]);','MajorFaultRecord requires an assigned fault routine'),
        ):
            with self.subTest(main_tail=main_tail):
                self.setUp()
                engine = self.engine(mutate=lambda root:ladder_fault_fixture(root,main_tail=main_tail))
                self.assertTrue(any(expected in reason for reason in engine.blockers),engine.blockers)
        self.setUp()
        harness = self.engine(mutate=ladder_fault_fixture,mode='routine',routine='MainProgram/RecoverMove')
        self.assertIn('Program fault routine requires a scheduled ladder fault',harness.blockers)
        harness = self.engine(mode='routine',routine='MainProgram/MainRoutine')
        self.assertEqual(harness.blockers,[])
        harness.memory.write('StartPB',True)
        harness.memory.write('LabIndex',2)
        with self.assertRaisesRegex(ModelError,'Scan rolled back: Array index outside bounds'):
            harness.step()
        self.assertIsNone(harness.last_cleared_program_fault)

    def test_unhandled_move_fault_reaches_controller_handler_and_resumes(self):
        for clear_at_program, expected in (
            (True,'MainProgram/RecoverMove'), (False,'FaultHandler/Capture'), (None,'FaultHandler/Capture')
        ):
            with self.subTest(clear_at_program=clear_at_program):
                self.setUp()
                engine = self.engine(mutate=lambda root:controller_fault_fallback_fixture(
                    root, clear_at_program=clear_at_program))
                self.assertEqual(engine.blockers, [])
                engine.memory.write('LabIndex',2)
                engine.memory.write('StartPB',True)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['program']), (4,20,'MainProgram'))
                self.assertEqual(fault['handler'], {'routine':expected,'status':'cleared'})
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                self.assertEqual(engine.memory.read('SpeedSetpoint'),91)
                self.assertEqual(engine.memory.read('FaultWords[2]'),0)
                self.assertEqual(engine.memory.read('CapturedFault'),0 if clear_at_program is None else 1310724)
                self.assertEqual(engine.memory.read('SeenCode','FaultHandler'),0 if clear_at_program else 1310724)
                expected_trace = [key for key,enabled in (
                    ('MainProgram/RecoverMove',clear_at_program is not None),
                    ('FaultHandler/Report',not clear_at_program),
                    ('FaultHandler/Capture',not clear_at_program),
                    ('MainProgram/MainRoutine',True),
                ) if enabled]
                self.assertEqual(list(dict.fromkeys(row['routine'] for row in engine.trace)),expected_trace)
                self.assertIsNone(engine.module_major_fault)
                self.assertIsNone(engine.last_cleared_module_fault)
                self.assertEqual(engine.calls.stack,[])

    def test_controller_fallback_rolls_back_both_handlers_on_failure(self):
        cases = (
            ({'clear_at_controller':False},'Controller Fault Handler completed without clearing'),
            ({'controller_tail':'MUL(2147483647,2,SpeedSetpoint);'},'Controller Fault Handler: DINT overflow'),
            ({'program_tail':'MOV(LabValues[LabIndex],SpeedSetpoint);'},'Program fault routine: Array index outside bounds'),
            ({'main_tail':'CPT(SpeedCommand,1/0);'},'divide by zero'),
        )
        for options, expected in cases:
            with self.subTest(options=options):
                self.setUp()
                engine = self.engine(mutate=lambda root:controller_fault_fallback_fixture(root,**options))
                self.assertEqual(engine.blockers, [])
                engine.memory.write('LabIndex',2)
                engine.memory.write('StartPB',True)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError,expected):
                    engine.step()
                self.assertEqual(engine.memory.values,before)
                self.assertEqual((engine.scan_count,engine.time_ms,engine.trace,engine.changes),(0,0,[],[]))
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertIsNone(engine._program_fault)
                self.assertFalse(engine._handler_clear_requested)
                self.assertEqual(engine.calls.stack,[])

    def test_controller_fallback_requires_proof_that_a_program_handler_is_absent(self):
        def configure(root):
            controller_fault_fallback_fixture(root,clear_at_program=None)
            root.find('./Controller/Programs/Program').set('FaultRoutineName','Unresolved')
        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('LabIndex',2)
        engine.memory.write('StartPB',True)
        with self.assertRaisesRegex(ModelError,'Scan rolled back: Array index outside bounds'):
            engine.step()
        self.assertEqual(engine.memory.read('SeenCode','FaultHandler'),0)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_controller_fallback_restores_the_interrupted_call_and_first_scan(self):
        def configure(root):
            controller_fault_fallback_fixture(root,clear_at_program=None)
            programs = root.find('./Controller/Programs')
            routines = programs.find('./Program/Routines')
            main = routines.find('./Routine/RLLContent')
            previous = [rung.findtext('Text') for rung in main]
            main.clear()
            sub = ET.SubElement(routines,'Routine',Name='FaultingCall',Type='RLL')
            content = ET.SubElement(sub,'RLLContent')
            lines = ['SBR(SpeedCommand);', *previous,
                     'XIC(S:FS)MOV(52,SpeedCommand);', 'RET(SpeedCommand);']
            for index,line in enumerate(lines):
                rung = ET.SubElement(content,'Rung',Number=str(index),Type='N')
                ET.SubElement(rung,'Text').text = line
            ET.SubElement(ET.SubElement(main,'Rung',Number='0',Type='N'),'Text').text = (
                'JSR(FaultingCall,1,50,SpeedSetpoint);')
            handler = programs.find('./Program[@Name="FaultHandler"]/Routines/Routine/RLLContent')
            rung = ET.SubElement(handler,'Rung',Number='1',Type='N')
            ET.SubElement(rung,'Text').text = 'XIC(S:FS)MOV(-1,SeenCode);'

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('LabIndex',2)
        engine.memory.write('StartPB',True)
        engine.step()
        self.assertEqual(engine.last_cleared_program_fault['routine'],'MainProgram/FaultingCall')
        self.assertEqual(engine.memory.read('SeenCode','FaultHandler'),1310724)
        self.assertEqual(engine.memory.read('SpeedSetpoint'),52)
        self.assertEqual(engine.calls.stack,[])

    def test_block_copies_clear_bad_starts_without_copying_or_retrying(self):
        for copy_op in ('COP','CPS'):
            for destination, index in ((False,2),(True,-1)):
                with self.subTest(copy_op=copy_op,destination=destination):
                    self.setUp()
                    engine = self.engine(mutate=lambda root:ladder_fault_fixture(
                        root, copy_op=copy_op, destination=destination, handler_tail='CLR(LabIndex);'))
                    self.assertEqual(engine.blockers, [])
                    engine.memory.write('LabIndex',index)
                    engine.memory.write('SpeedCommand',50)
                    engine.step()
                    self.assertEqual(engine.memory.read('LabCopy'),[81,82])
                    self.assertIsNone(engine.last_cleared_program_fault)
                    engine.memory.write('StartPB',True)
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,copy_op))
                    self.assertEqual(fault['handler']['routine'],'MainProgram/RecoverMove')
                    self.assertEqual(engine.memory.read('CapturedFault'),1310724)
                    self.assertEqual(engine.memory.read('LabIndex'),0)
                    self.assertEqual(engine.memory.read('LabCopy'),[81,82])
                    self.assertEqual(engine.memory.read('SpeedCommand'),51)
                    event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                    self.assertEqual((event['instruction'],event['out']),(copy_op,True))
                    engine.step()
                    self.assertIs(engine.last_cleared_program_fault,fault)
                    self.assertEqual(engine.memory.read('LabCopy'),[12,13])
                    self.assertEqual(engine.memory.read('SpeedCommand'),52)

    def test_aggregate_copy_start_fault_reaches_controller_handler(self):
        from test_aggregate_copy import AggregateCopyTests

        def configure(root):
            controller_fault_fallback_fixture(root)
            AggregateCopyTests.fields(root)
            text = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent/Rung/Text')
            text.text = 'CPS(Records[0],CopyRecords[LabIndex],2)ADD(SpeedCommand,1,SpeedCommand);'

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('LabIndex',3)
        engine.memory.write('Records[0].Count',27)
        engine.memory.write('CopyRecords[2].Count',73)
        before = copy.deepcopy(engine.memory.read('CopyRecords'))
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['instruction'],fault['handler']['routine']),('CPS','FaultHandler/Capture'))
        self.assertEqual(engine.memory.read('SeenCode','FaultHandler'),1310724)
        self.assertEqual(engine.memory.read('CopyRecords'),before)
        self.assertEqual(engine.memory.read('SpeedCommand'),1)
        engine.memory.write('LabIndex',2)
        engine.step()
        self.assertEqual(engine.memory.read('CopyRecords')[:2],before[:2])
        self.assertEqual(engine.memory.read('CopyRecords[2].Count'),27)
        self.assertIs(engine.last_cleared_program_fault,fault)

    def test_invalid_copy_length_still_rolls_back_without_fault_recovery(self):
        engine = self.engine(mutate=lambda root:controller_fault_fallback_fixture(root,copy_op='COP'))
        self.assertEqual(engine.blockers, [])
        engine.memory.write('CopyLength',-1)
        engine.memory.write('StartPB',True)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError,'Scan rolled back: Block length'):
            engine.step()
        self.assertEqual(engine.memory.values,before)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_jsr_argument_fault_skips_call_and_preserves_transfers(self):
        for return_destination,index in ((False,2),(True,-1)):
            with self.subTest(return_destination=return_destination):
                self.setUp()

                def configure(root):
                    if return_destination:
                        controller_fault_fallback_fixture(root)
                    else:
                        ladder_fault_fixture(root,handler_tail='CLR(LabIndex);')
                    add_jsr_fault_call(root,return_destination=return_destination)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('LabIndex',index)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'JSR'))
                expected_handler = 'FaultHandler/Capture' if return_destination else 'MainProgram/RecoverMove'
                self.assertEqual(fault['handler']['routine'],expected_handler)
                self.assertEqual(engine.memory.read('CallInput'),70)
                self.assertEqual(engine.memory.read('CallRuns'),0)
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                self.assertFalse(any(row['routine']=='MainProgram/CallWork' for row in engine.trace))
                event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                self.assertEqual((event['instruction'],event['out']),('JSR',True))
                self.assertEqual(engine.calls.stack,[])
                if return_destination:
                    engine.memory.write('LabIndex',0)
                else:
                    self.assertEqual(engine.memory.read('LabIndex'),0)
                engine.step()
                self.assertIs(engine.last_cleared_program_fault,fault)
                self.assertEqual(engine.memory.read('CallRuns'),1)
                self.assertEqual(engine.memory.read('CallInput'),9 if return_destination else 12)
                self.assertEqual(engine.memory.read('LabValues'),[9,13] if return_destination else [12,13])
                self.assertEqual(engine.memory.read('SpeedCommand'),52 if return_destination else 13)

    def test_jsr_argument_recovery_does_not_intercept_callee_errors(self):
        for mnemonic in ('FOR','GSV','SQR','FRD','EQU','MOV'):
            with self.subTest(mnemonic=mnemonic):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root)
                    add_jsr_fault_call(root)
                    content = root.find('./Controller/Programs/Program/Routines/Routine[@Name="CallWork"]/RLLContent')
                    content[2].set('Number','4')
                    set_index = ET.Element('Rung',Number='2',Type='N')
                    ET.SubElement(set_index,'Text').text = 'MOV(2,LabIndex);'
                    content.insert(2,set_index)
                    faulting = ET.Element('Rung',Number='3',Type='N')
                    line = {
                        'FOR':'FOR(LoopBody,CallInput,0,0,1);',
                        'GSV':'GSV(Task,THIS,LastScanTime,LabValues[LabIndex]);',
                        'SQR':'SQR(LabValues[LabIndex],CallInput);',
                        'FRD':'FRD(LabValues[LabIndex],CallInput);',
                        'EQU':'EQU(LabValues[LabIndex],1)NOP();',
                        'MOV':'MOV(LabValues[LabIndex],CallInput);',
                    }[mnemonic]
                    ET.SubElement(faulting,'Text').text = line
                    content.insert(3,faulting)
                    if mnemonic=='FOR':
                        routines = root.find('./Controller/Programs/Program/Routines')
                        body = ET.SubElement(routines,'Routine',Name='LoopBody',Type='ST')
                        st = ET.SubElement(body,'STContent')
                        ET.SubElement(st,'Line',Number='0').text = 'SpeedCommand := LabValues[LabIndex];'

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('StartPB',True)
                before = copy.deepcopy(engine.memory.values)
                if mnemonic=='FOR':
                    with self.assertRaisesRegex(ModelError,'Scan rolled back: MainProgram/LoopBody, ST line 1: Array index outside bounds'):
                        engine.step()
                    self.assertEqual(engine.memory.values,before)
                    self.assertIsNone(engine.last_cleared_program_fault)
                else:
                    engine.step()
                    record = engine.last_cleared_program_fault
                    self.assertEqual((record['instruction'],record['routine']),(mnemonic,'MainProgram/CallWork'))
                    self.assertEqual(engine.memory.read('CallRuns'),1)
                    self.assertEqual(engine.memory.read('SpeedCommand'),13)
                self.assertEqual(engine.calls.stack,[])

    def test_structured_text_argument_fault_is_not_recovered_as_a_ladder_call(self):
        def configure(root):
            ladder_fault_fixture(root)
            add_jsr_fault_call(root)
            routines = root.find('./Controller/Programs/Program/Routines')
            routines.find('./Routine/RLLContent/Rung/Text').text = 'JSR(Bridge,0);'
            bridge = ET.SubElement(routines,'Routine',Name='Bridge',Type='ST')
            content = ET.SubElement(bridge,'STContent')
            ET.SubElement(content,'Line',Number='0').text = 'JSR(CallWork,1,LabValues[LabIndex],SpeedCommand);'

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('LabIndex',2)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError,'Bridge, ST line 1: Array index outside bounds'):
            engine.step()
        self.assertEqual(engine.memory.values,before)
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(engine.calls.stack,[])

    def test_arithmetic_array_faults_skip_the_write_and_resume_the_rung(self):
        expected = {'ADD':17,'SUB':7,'MUL':60,'DIV':2,'MOD':2,'NEG':-12,'ABS':12,'CPT':25}
        for mnemonic,result in expected.items():
            for destination,index in ((False,2),(True,-1)):
                with self.subTest(mnemonic=mnemonic,destination=destination):
                    self.setUp()
                    source = '12' if destination else 'LabValues[LabIndex]'
                    target = 'LabValues[LabIndex]' if destination else 'SpeedCommand'
                    if mnemonic=='CPT':
                        instruction = f'CPT({target},{source}*2+1)'
                    elif mnemonic in ('NEG','ABS'):
                        instruction = f'{mnemonic}({source},{target})'
                    else:
                        instruction = f'{mnemonic}({source},5,{target})'

                    def configure(root):
                        ladder_fault_fixture(root,handler_tail='CLR(LabIndex);')
                        set_fault_instruction(root,instruction)

                    engine = self.engine(mutate=configure)
                    self.assertEqual(engine.blockers, [])
                    engine.memory.write('LabIndex',index)
                    engine.memory.write('SpeedCommand',50)
                    engine.step()
                    self.assertIsNone(engine.last_cleared_program_fault)
                    engine.memory.write('StartPB',True)
                    engine.step()
                    record = engine.last_cleared_program_fault
                    self.assertEqual((record['type'],record['code'],record['instruction']),(4,20,mnemonic))
                    self.assertEqual(engine.memory.read('LabIndex'),0)
                    self.assertEqual(engine.memory.read('LabValues'),[12,13])
                    self.assertEqual(engine.memory.read('SpeedCommand'),51)
                    event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                    self.assertEqual((event['instruction'],event['out']),(mnemonic,True))
                    engine.step()
                    self.assertIs(engine.last_cleared_program_fault,record)
                    self.assertEqual(engine.memory.read('LabValues'),[result,13] if destination else [12,13])
                    self.assertEqual(engine.memory.read('SpeedCommand'),52 if destination else result+1)

    def test_arithmetic_errors_keep_existing_scan_rollback(self):
        for instruction,message in (
            ('DIV(-2147483648,-1,SpeedCommand)','DINT overflow'),
            ('MUL(2147483647,LabValues[LabIndex],SpeedCommand)','DINT overflow'),
            ('CPT(SpeedCommand,LabValues[LabIndex]/0)','divide by zero'),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    controller_fault_fallback_fixture(root)
                    set_fault_instruction(root,'MOV(44,SpeedCommand)'+instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('StartPB',True)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError,message):
                    engine.step()
                self.assertEqual(engine.memory.values,before)
                self.assertEqual((engine.scan_count,engine.time_ms,engine.trace),(0,0,[]))
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_bitwise_array_faults_preserve_the_destination_and_resume(self):
        expected = {'AND':(4,5),'OR':(13,5),'XOR':(9,0),'NOT':(-13,-6),'MVM':(52,13),'BTD':(60,5)}
        for mnemonic,(source_result,dest_result) in expected.items():
            for destination,index in ((False,2),(True,-1)):
                with self.subTest(mnemonic=mnemonic,destination=destination):
                    self.setUp()
                    source = '5' if destination else 'LabValues[LabIndex]'
                    target = 'LabValues[LabIndex]' if destination else 'SpeedCommand'
                    if mnemonic=='BTD':
                        instruction = f'BTD({source},0,{target},0,4)'
                    elif mnemonic=='MVM':
                        instruction = f'MVM({source},7,{target})'
                    elif mnemonic=='NOT':
                        instruction = f'NOT({source},{target})'
                    else:
                        instruction = f'{mnemonic}({source},5,{target})'

                    def configure(root):
                        ladder_fault_fixture(root,handler_tail='CLR(LabIndex);')
                        set_fault_instruction(root,instruction)

                    engine = self.engine(mutate=configure)
                    self.assertEqual(engine.blockers, [])
                    engine.memory.write('LabIndex',index)
                    engine.memory.write('SpeedCommand',50)
                    engine.step()
                    self.assertIsNone(engine.last_cleared_program_fault)
                    engine.memory.write('StartPB',True)
                    engine.step()
                    record = engine.last_cleared_program_fault
                    self.assertEqual((record['type'],record['code'],record['instruction']),(4,20,mnemonic))
                    self.assertEqual(engine.memory.read('LabIndex'),0)
                    self.assertEqual(engine.memory.read('LabValues'),[12,13])
                    self.assertEqual(engine.memory.read('SpeedCommand'),51)
                    event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                    self.assertEqual((event['instruction'],event['out']),(mnemonic,True))
                    engine.step()
                    self.assertIs(engine.last_cleared_program_fault,record)
                    self.assertEqual(engine.memory.read('LabValues'),[dest_result,13] if destination else [12,13])
                    self.assertEqual(engine.memory.read('SpeedCommand'),52 if destination else source_result+1)

    def test_mvm_mask_index_can_escalate_and_unknown_source_still_rolls_back(self):
        def configure(root):
            controller_fault_fallback_fixture(root)
            set_fault_instruction(root,'MVM(LabValues[0],LabValues[LabIndex],SpeedCommand)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('LabIndex',2)
        engine.memory.write('StartPB',True)
        engine.memory.write('SpeedCommand',50)
        engine.step()
        record = engine.last_cleared_program_fault
        self.assertEqual((record['instruction'],record['handler']['routine']),('MVM','FaultHandler/Capture'))
        self.assertEqual(engine.memory.read('SpeedCommand'),51)
        engine.memory.write('LabIndex',1)
        engine.memory.values['labvalues'][0] = None
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError,'Unknown initial'):
            engine.step()
        self.assertEqual(engine.memory.values,before)
        self.assertIs(engine.last_cleared_program_fault,record)
        self.assertEqual(engine.scan_count,1)

    def test_fill_clear_and_swap_operand_faults_skip_writes(self):
        cases = (
            ('FLL(LabValues[LabIndex],LabValues[0],2)',[13,13],52),
            ('FLL(7,LabValues[LabIndex],100000)',[12,7],52),
            ('FLL(7,LabValues[0],LabValues[LabIndex])',[7,7],52),
            ('FLL(7,LabValues[LabIndex],0)',[12,13],52),
            ('CLR(LabValues[LabIndex])',[12,0],52),
            ('SWPB(LabValues[LabIndex],REVERSE,SpeedCommand)',[12,13],0x0d000001),
            ('SWPB(LabValues[0],REVERSE,LabValues[LabIndex])',[12,0x0c000000],52),
        )
        for instruction,expected_values,expected_speed in cases:
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('LabIndex',2)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),
                                 (4,20,instruction.split('(',1)[0]))
                self.assertEqual(engine.memory.read('LabIndex'),1)
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                engine.step()
                self.assertIs(engine.last_cleared_program_fault,fault)
                self.assertEqual(engine.memory.read('LabValues'),expected_values)
                self.assertEqual(engine.memory.read('SpeedCommand'),expected_speed)

    def test_contact_and_comparison_faults_preserve_incoming_power(self):
        for instruction in (
            'XIC(LabValues[LabIndex].1)', 'XIO(LabValues[LabIndex].0)',
            'EQU(LabValues[LabIndex],12)', 'NEQ(LabValues[LabIndex],13)',
            'LES(LabValues[LabIndex],13)', 'LEQ(LabValues[LabIndex],12)',
            'GRT(LabValues[LabIndex],13)', 'GEQ(LabValues[LabIndex],14)',
            'LIM(1,LabValues[LabIndex],12)', 'MEQ(15,LabValues[LabIndex],12)',
            'CMP(LabValues[LabIndex]+1=13)',
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabIndex',2)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(engine.memory.read('LabIndex'),2)
                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),
                                 (4,20,instruction.split('(',1)[0]))
                self.assertEqual(engine.memory.read('LabIndex'),1)
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                self.assertEqual((event['in'],event['out']),(True,True))
                engine.step()
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                self.assertIs(engine.last_cleared_program_fault,fault)
                self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_bit_write_faults_leave_packed_bits_intact(self):
        for instruction,expected in (
            ('OTE(LabValues[LabIndex].1)',15), ('OTL(LabValues[LabIndex].1)',15),
            ('OTU(LabValues[LabIndex].0)',12), ('ONS(LabValues[LabIndex].1)',15),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.step()
                engine.memory.write('LabIndex',-1)
                engine.memory.write('StartPB',True)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertEqual(engine.last_cleared_program_fault['instruction'],instruction[:3])
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'),[12,expected])
                self.assertEqual(engine.memory.read('SpeedCommand'),52)
                if instruction.startswith('ONS'):
                    engine.step()
                    self.assertEqual(engine.memory.read('SpeedCommand'),52)

    def test_false_ote_fault_resumes_false_through_controller_handler(self):
        def configure(root):
            controller_fault_fallback_fixture(root,controller_tail='MOV(1,LabIndex);')
            set_fault_instruction(root,'OTE(LabValues[LabIndex].1)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.step()
        engine.memory.write('LabIndex',2)
        engine.memory.write('LabValues[1]',15)
        engine.memory.write('SpeedCommand',50)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['instruction'],fault['handler']['routine']),('OTE','FaultHandler/Capture'))
        event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
        self.assertEqual((event['in'],event['out']),(False,False))
        self.assertEqual(engine.memory.read('LabValues'),[12,15])
        self.assertEqual(engine.memory.read('SpeedCommand'),50)
        engine.step()
        self.assertEqual(engine.memory.read('LabValues'),[12,13])
        self.assertEqual(engine.memory.read('SpeedCommand'),50)

    def test_one_shot_output_fault_preserves_edge_and_packed_bits(self):
        for name, rising in (('OSR',True),('OSF',False)):
            with self.subTest(instruction=name):
                self.setUp()

                def configure(root):
                    handler = 'MOV(LabValues[0],FaultWords[3])MOV(1,LabIndex);'
                    if rising:
                        ladder_fault_fixture(root,handler_tail=handler)
                    else:
                        controller_fault_fallback_fixture(root,controller_tail=handler)
                    set_fault_instruction(root,f'{name}(LabValues[0].1,LabValues[LabIndex].1)')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabIndex',1)
                engine.memory.write('StartPB',not rising)
                engine.step()
                saved = 12 if rising else 14
                self.assertEqual(engine.memory.read('LabValues'),[saved,13])
                engine.memory.write('LabIndex',2)
                engine.memory.write('StartPB',rising)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,name))
                self.assertEqual(fault['handler']['routine'],
                                 'MainProgram/RecoverMove' if rising else 'FaultHandler/Capture')
                self.assertEqual(engine.memory.read('FaultWords[3]'),saved)
                self.assertEqual(engine.memory.read('LabValues'),[saved,13])
                self.assertEqual(engine.memory.read('SpeedCommand'),51 if rising else 50)
                event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                self.assertEqual((event['in'],event['out']),(rising,rising))
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'),[14 if rising else 12,15])
                self.assertFalse(any('recovery_source' in row for row in engine.trace))
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'),[14 if rising else 12,13])

    def test_one_shot_storage_fault_leaves_the_existing_pulse(self):
        def configure(root):
            ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
            set_fault_instruction(root,'OSR(LabValues[LabIndex].1,LabValues[0].0)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.step()
        engine.memory.write('LabValues[0].0',True)
        engine.memory.write('LabIndex',2)
        engine.step()
        self.assertEqual(engine.last_cleared_program_fault['instruction'],'OSR')
        self.assertEqual(engine.memory.read('LabValues'),[13,13])
        engine.step()
        self.assertEqual(engine.memory.read('LabValues'),[12,13])

    def test_one_shot_recovery_restores_unknown_lazy_storage(self):
        def configure(root):
            ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
            set_fault_instruction(root,'OSR(RunLatch,LabValues[LabIndex].1)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.step()
        key, parts, _ = engine.memory.resolve('RunLatch')
        engine.memory.store(key,parts,None)
        engine.memory.write('LabIndex',2)
        engine.step()
        self.assertEqual(engine.last_cleared_program_fault['instruction'],'OSR')
        self.assertIsNone(engine.memory.at(key,parts))
        engine.step()
        self.assertFalse(engine.memory.read('RunLatch'))

    def test_one_shot_output_index_observes_the_storage_write(self):
        def configure(root):
            ladder_fault_fixture(root,handler_tail='MOV(LabIndex,FaultWords[3])CLR(LabIndex);')
            set_fault_instruction(root,'OSR(LabIndex.0,LabValues[LabIndex].1)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.step()
        engine.memory.write('LabIndex',2)
        engine.memory.write('StartPB',True)
        engine.step()
        self.assertEqual(engine.last_cleared_program_fault['instruction'],'OSR')
        self.assertEqual(engine.memory.read('FaultWords[3]'),2)
        self.assertEqual(engine.memory.read('LabValues'),[12,13])
        engine.step()
        self.assertEqual(engine.memory.read('LabIndex'),1)
        self.assertEqual(engine.memory.read('LabValues'),[12,15])

    def test_timer_and_counter_prescan_skips_bad_index_and_continues_to_valid_record(self):
        for name in ('TON', 'TOF', 'RTO', 'CTU', 'CTD'):
            with self.subTest(instruction=name):
                self.setUp()
                is_timer = name in ('TON', 'TOF', 'RTO')

                def configure(root):
                    ladder_fault_fixture(root, handler_tail='CLR(LabIndex);')
                    controller = root.find('Controller')
                    controller.find('./Tags/Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '2')
                    if is_timer:
                        add_fault_record_array(root, 'TIMER', EN=True, TT=True, DN=True)
                    else:
                        add_fault_record_array(root, 'COUNTER')
                    set_fault_instruction(root, f'{name}(LabRecords[LabIndex],?,?)')
                    next_rung = controller.find('./Programs/Program/Routines/Routine/RLLContent/Rung[@Number="1"]/Text')
                    next_rung.text = f'AFI(){name}(LabRecords[1],?,?);'

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                initial = engine.project.initial['labrecords']
                records = engine.memory.read('LabRecords')
                self.assertEqual(records[0], initial[0])
                expected = dict(initial[1])
                if is_timer:
                    expected.update(EN=False, TT=False)
                    if name != 'RTO':
                        expected.update(DN=False, ACC=100 if name == 'TOF' else 0)
                else:
                    expected['CU' if name == 'CTU' else 'CD'] = True
                self.assertEqual(records[1], expected)
                self.assertEqual(engine.scan_count, 0)
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertFalse(engine.last_timer)

                engine.memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, name))
                self.assertEqual(engine.memory.read('LabIndex'), 0)
                self.assertEqual(engine.memory.read('LabRecords')[0], initial[0])

    def test_omitted_timer_and_counter_indices_skip_prescan_and_resolve_on_scan(self):
        for name, accumulators in (
            ('TON', (0, 0, 10)),
            ('TOF', (4, 0, 0)),
            ('RTO', (4, 4, 14)),
            ('CTU', (7, 8, 8)),
            ('CTD', (7, 6, 6)),
        ):
            with self.subTest(instruction=name):
                self.setUp()
                engine = self.engine(mutate=lambda root: omitted_timer_counter_index(root, name))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                initial = engine.project.initial['labrecords']
                self.assertEqual(memory.read('LabRecords', mutable=False), initial)
                self.assertEqual(memory.read('LabSelectors', mutable=False), [None, 0])
                self.assertFalse(memory.read('FaultWitness'))
                self.assertEqual(engine.prescan_count, 1)
                self.assertEqual(engine.last_timer, {})

                for power in (True, False):
                    memory.write('StartPB', power)
                    before = copy.deepcopy(memory.values)
                    with self.assertRaisesRegex(ModelError, 'Unknown.*LabSelectors'):
                        engine.step()
                    self.assertEqual(memory.values, before)
                    self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))
                    self.assertEqual(engine.last_timer, {})
                    self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('PartSensor', True)
                engine.step()
                self.assertEqual(memory.read('LabSelectors[0]'), 1)
                self.assertEqual(memory.read('LabRecords[1].ACC'), accumulators[0])
                self.assertTrue(memory.read('FaultWitness'))
                memory.write('StartPB', True)
                for expected in accumulators[1:]:
                    engine.step()
                    self.assertEqual(memory.read('LabRecords[1].ACC'), expected)
                self.assertEqual(memory.read('LabRecords[0]', mutable=False), initial[0])

    def test_timer_array_fault_preserves_records_and_last_execution_time(self):
        for name in ('TON','TOF','RTO'):
            with self.subTest(instruction=name):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='CLR(LabIndex);')
                    add_fault_record_array(root,'TIMER')
                    set_fault_instruction(root,f'{name}(LabRecords[LabIndex],?,?)')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('StartPB',True)
                engine.step()
                power = name != 'TOF'
                engine.memory.write('StartPB',power)
                engine.step()
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                clock = engine.last_timer.copy()
                engine.memory.write('LabIndex',2)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,name))
                self.assertEqual(engine.memory.read('LabRecords'),before)
                self.assertEqual(engine.last_timer,clock)
                self.assertEqual(engine.memory.read('SpeedCommand'),51 if power else 50)
                event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                self.assertEqual((event['in'],event['out']),(power,power))
                engine.step()
                self.assertEqual(engine.memory.read('LabRecords[0].ACC'),before[0]['ACC']+20)
                self.assertEqual(engine.memory.read('LabRecords')[1],before[1])
                self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_negative_timer_fields_recover_without_advancing_the_clock(self):
        for name in ('TON', 'TOF', 'RTO'):
            for member, correction in (('PRE', 100), ('ACC', 4)):
                with self.subTest(instruction=name, member=member):
                    self.setUp()

                    def configure(root):
                        repair = (f'MOV(LabRecords[0].{member},LabIndex)'
                                  f'MOV({correction},LabRecords[0].{member});')
                        if name == 'TOF':
                            controller_fault_fallback_fixture(root, fault_code=34, controller_tail=repair)
                        else:
                            ladder_fault_fixture(root, fault_code=34, handler_tail=repair)
                        add_fault_record_array(root, 'TIMER')
                        set_fault_instruction(root, f'{name}(LabRecords[0],?,?)')

                    engine = self.engine(mutate=configure)
                    self.assertEqual(engine.blockers, [])
                    engine.memory.write('StartPB', True)
                    engine.step()
                    power = name != 'TOF'
                    engine.memory.write('StartPB', power)
                    engine.step()
                    expected = copy.deepcopy(engine.memory.read('LabRecords'))
                    expected[0][member] = correction
                    clock = engine.last_timer.copy()
                    engine.memory.write(f'LabRecords[0].{member}', -1)
                    engine.memory.write('SpeedCommand', 50)
                    engine.step()

                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 34, name))
                    handler = 'MainProgram/RecoverMove' if power else 'FaultHandler/Capture'
                    self.assertEqual(fault['handler']['routine'], handler)
                    self.assertEqual(engine.memory.read('CapturedFault'), 2228228)
                    self.assertEqual(engine.memory.read('LabIndex'), -1)
                    self.assertEqual(engine.memory.read('LabRecords'), expected)
                    self.assertEqual(engine.last_timer, clock)
                    self.assertEqual(engine.memory.read('SpeedCommand'), 51 if power else 50)
                    event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                    self.assertEqual((event['in'], event['out'], event['recovered_fault']),
                                     (power, power, {'type': 4, 'code': 34}))
                    engine.step()
                    self.assertEqual(engine.memory.read('LabRecords[0].ACC'), expected[0]['ACC'] + 20)

    def test_uncleared_timer_fault_and_other_invalid_timer_values_roll_back(self):
        cases = ((True, -1, 'Program fault 4/34.*without clearing'),
                 (True, 2147483648, 'outside nonnegative DINT$'),
                 (True, None, 'outside nonnegative DINT$'))
        for power, value, detail in cases:
            with self.subTest(power=power, value=value):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root, fault_code=20)
                    add_fault_record_array(root, 'TIMER')
                    set_fault_instruction(root, 'TON(LabRecords[0],?,?)')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('StartPB', power)
                engine.memory.values['labrecords'][0]['PRE'] = value
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError, detail):
                    engine.step()
                self.assertEqual(engine.memory.values, before)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))
                self.assertFalse(engine.last_timer)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_counter_array_fault_preserves_the_next_counting_edge(self):
        for name,edge,delta in (('CTU','CU',1),('CTD','CD',-1)):
            with self.subTest(instruction=name):
                self.setUp()

                def configure(root):
                    controller_fault_fallback_fixture(root,controller_tail='CLR(LabIndex);')
                    add_fault_record_array(root,'COUNTER')
                    set_fault_instruction(root,f'{name}(LabRecords[LabIndex],?,?)')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.step()
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('LabIndex',-1)
                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['instruction'],fault['handler']['routine']),(name,'FaultHandler/Capture'))
                self.assertEqual(engine.memory.read('LabRecords'),before)
                engine.step()
                self.assertTrue(engine.memory.read(f'LabRecords[0].{edge}'))
                self.assertEqual(engine.memory.read('LabRecords[0].ACC'),7+delta)
                engine.step()
                self.assertEqual(engine.memory.read('LabRecords[0].ACC'),7+delta)
                self.assertEqual(engine.memory.read('LabRecords')[1],before[1])

    def test_reset_array_fault_retains_records_and_incremental_progress(self):
        for dtype in ('TIMER','COUNTER','CONTROL'):
            with self.subTest(type=dtype):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='CLR(LabIndex);')
                    add_fault_record_array(root,dtype)
                    set_fault_instruction(root,'RES(LabRecords[LabIndex])')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                selected,sibling = (('labrecords',(i,)) for i in range(2))
                if dtype == 'CONTROL':
                    engine._file_incremental.update((selected,sibling))
                progress = engine._file_incremental.copy()
                engine.memory.write('LabIndex',2)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(engine.memory.read('LabIndex'),2)
                engine.memory.write('StartPB',True)
                engine.step()
                self.assertEqual(engine.last_cleared_program_fault['instruction'],'RES')
                self.assertEqual(engine.memory.read('LabRecords'),before)
                self.assertEqual(engine._file_incremental,progress)
                engine.step()
                retained, cleared = ('LEN','POS') if dtype == 'CONTROL' else ('PRE','ACC')
                self.assertEqual(engine.memory.read('LabRecords')[0],{
                    field: value if field == retained else 0 if field == cleared else False
                    for field,value in before[0].items()
                })
                self.assertEqual(engine.memory.read('LabRecords')[1],before[1])
                self.assertEqual(engine._file_incremental,progress-{selected})

    def test_control_reset_keeps_address_when_it_changes_its_own_index(self):
        for offset in (1,2):
            with self.subTest(offset=offset):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root)
                    add_fault_record_array(root,'CONTROL')
                    set_fault_instruction(root,f'RES(LabRecords[{offset}-LabRecords[0].POS])')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabRecords[0].POS',offset)
                selected,sibling = (('labrecords',(i,)) for i in range(2))
                engine._file_incremental.update((selected,sibling))
                engine.memory.write('StartPB',True)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(engine.memory.read('LabRecords[0].POS'),0)
                self.assertEqual(engine.memory.read('LabRecords[1].POS'),1)
                self.assertEqual(engine._file_incremental,{sibling})

    def test_control_prescan_skips_out_of_bounds_without_mutating_any_control(self):
        instructions = (
            'BSL(LabQueue[0],LabRecords[LabIndex],StartPB,?)',
            'BSR(LabQueue[0],LabRecords[LabIndex],StartPB,?)',
            'FFL(12,LabQueue[0],LabRecords[LabIndex],?,?)',
            'FFU(LabQueue[0],LabValues[0],LabRecords[LabIndex],?,?)',
            'LFL(12,LabQueue[0],LabRecords[LabIndex],?,?)',
            'LFU(LabQueue[0],LabValues[0],LabRecords[LabIndex],?,?)',
            'SQL(LabQueue[0],12,LabRecords[LabIndex],?,?)',
            'SQO(LabQueue[0],255,LabValues[0],LabRecords[LabIndex],?,?)',
            'AVE(LabQueue[0],0,LabStats[0],LabRecords[LabIndex],?,?)',
            'STD(LabQueue[0],0,LabStats[0],LabRecords[LabIndex],?,?)',
            'FBC(LabValues[0],LabQueue[0],LabResults[0],LabRecords[1],?,?,LabRecords[LabIndex],?,?)',
            'DDT(LabValues[0],LabQueue[0],LabResults[0],LabRecords[1],?,?,LabRecords[LabIndex],?,?)',
        )
        for instruction in instructions:
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root)
                    add_array_calculation_tags(root)
                    tags = root.find('./Controller/Tags')
                    add_fault_dint_array(tags, 'LabResults', [-1, -1, 88])
                    tags.find('./Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '2')
                    compare = tags.find('./Tag[@Name="LabRecords"]/Data/Array/Element[@Index="[1]"]/Structure')
                    for member in ('EN', 'DN', 'FD', 'POS'):
                        compare.find(f'DataValueMember[@Name="{member}"]').set('Value', '1')
                    set_fault_instruction(root, instruction)
                    later = root.find('./Controller/Programs/Program/Routines/Routine/RLLContent/Rung[@Number="1"]/Text')
                    later.text = 'OTE(FaultWitness);'

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.enter_run()
                self.assertEqual(engine.memory.read('LabRecords'), engine.project.initial['labrecords'])
                self.assertFalse(engine.memory.read('FaultWitness'))
                self.assertEqual(engine.memory.read('LabIndex'), 2)
                self.assertEqual(engine.scan_count, 0)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_shift_array_faults_preserve_words_and_rearm_the_same_edge(self):
        for instruction,expected in (
            ('BSL(LabValues[0],LabRecords[0],LabValues[LabIndex].0,?)',[9,13]),
            ('BSR(LabValues[LabIndex],LabRecords[0],LabValues[0].2,?)',[12,14]),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
                    add_fault_record_array(root,'CONTROL')
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabRecords[0].LEN',4)
                engine.memory.write('LabIndex',2)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                controls = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('StartPB',True)
                engine.step()
                self.assertEqual(engine.last_cleared_program_fault['instruction'],instruction[:3])
                self.assertEqual(engine.memory.read('LabRecords'),controls)
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                engine.step()
                self.assertEqual(engine.memory.read('LabRecords[0].POS'),4)
                self.assertEqual(engine.memory.read('LabValues'),expected)
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'),expected)

    def test_shift_length_fault_sets_error_before_handler_and_retries_without_rearming(self):
        for op, start, expected in (
            ('BSL', 'LabValues[LabIndex]', 11),
            ('BSR', 'ShiftStart', 14),
        ):
            with self.subTest(op=op):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root, handler_tail='MOV(4,LabRecords[0].LEN);')
                    add_fault_record_array(root, 'CONTROL', LEN=33)
                    tags = root.find('./Controller/Tags')
                    tags.find('Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '1')
                    ET.SubElement(tags, 'Tag', Name='ShiftStart', DataType='DINT', TagType='Alias',
                                  AliasFor='LabValues[LabIndex]')
                    root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung/Text').text = (
                        'XIC(LabRecords[0].ER)OTE(FaultWitness);')
                    set_fault_instruction(root, f'{op}({start},LabRecords[0],LabValues[0].2,?)')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                memory.write('SpeedCommand', 50)
                engine.step()
                saved = memory.read('LabRecords')
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertFalse(saved[0]['ER'])

                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, op))
                self.assertIn('remaining array bits', fault['detail'])
                self.assertEqual(memory.read('LabValues'), [12, 13])
                self.assertEqual(memory.read('LabRecords'), [saved[0] | dict(LEN=4, ER=True), saved[1]])
                self.assertTrue(memory.read('FaultWitness'))
                self.assertEqual(memory.read('SpeedCommand'), 51)

                engine.step()
                self.assertEqual(memory.read('LabValues'), [12, expected])
                self.assertEqual(memory.read('LabRecords[0].POS'), 4)
                self.assertFalse(memory.read('LabRecords[0].ER'))
                engine.step()
                self.assertEqual(memory.read('LabValues'), [12, expected])

    def test_queue_load_bounds_preserve_position_and_skip_full_payload_reads(self):
        for instruction,expected in (
            ('FFL(LabValues[LabIndex],LabQueue[0],LabRecords[0],?,?)',[31,13,99]),
            ('LFL(LabValues[0],LabQueue[LabIndex],LabRecords[0],?,?)',[31,47,12]),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
                    add_fault_record_array(root,'CONTROL')
                    add_fault_dint_array(root.find('./Controller/Tags'),'LabQueue',[31,47,99])
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabRecords[0].LEN',2)
                engine.memory.write('LabIndex',3)
                engine.step()
                controls = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual(fault['instruction'],instruction[:3])
                self.assertEqual(engine.memory.read('LabRecords'),controls)
                self.assertEqual(engine.memory.read('LabQueue'),[31,47,99])
                engine.step()
                self.assertEqual(engine.memory.read('LabRecords[0].POS'),2)
                self.assertEqual(engine.memory.read('LabQueue'),expected)
                engine.memory.write('LabIndex',3)
                engine.memory.write('StartPB',False)
                engine.step()
                engine.memory.write('StartPB',True)
                engine.step()
                self.assertIs(engine.last_cleared_program_fault,fault)
                self.assertEqual(engine.memory.read('LabQueue'),expected)

    def test_queue_load_checks_only_the_reached_slot_and_retries_after_repair(self):
        for name, member in (('FFL', False), ('LFL', False), ('FFL', True), ('LFL', True)):
            with self.subTest(name=name, member=member):
                self.setUp()
                queue = 'LabQueue.Slots' if member else 'LabQueue'
                engine = self.engine(mutate=lambda root: queue_load_slot_fixture(root, name, member=member))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                engine.step()
                memory.write('StartPB', True)
                engine.step()
                self.assertEqual(memory.read(queue), [31, 47, 12])
                self.assertEqual(memory.read('LabRecords[0].POS'), 2)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(memory.read('LabRecords[0].POS'), 2)

                memory.write('StartPB', False)
                engine.step()
                saved = copy.deepcopy(memory.read('LabRecords'))
                memory.values['labvalues'][0] = None
                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, name))
                self.assertIn('load position', fault['detail'])
                self.assertEqual(memory.read(queue), [31, 47, 12])
                self.assertEqual(memory.read('LabRecords'), [saved[0] | dict(POS=0, ER=member), saved[1]])
                self.assertIs(memory.read('FaultWitness'), member)
                if member:
                    self.assertEqual(memory.read('LabQueue.Guard'), 777)

                engine.step()
                self.assertEqual(memory.read(queue), [31, 66, 12])
                self.assertEqual(memory.read('LabRecords[0].POS'), 1)
                if member:
                    self.assertEqual(memory.read('LabQueue.Guard'), 777)
                engine.step()
                self.assertEqual(memory.read(queue), [31, 66, 12])
                self.assertEqual(memory.read('LabRecords[0].POS'), 1)

    def test_queue_unload_bounds_restore_queue_and_control_before_handlers(self):
        for name,value,shifted in (('FFU',31,[47,0,99]),('LFU',47,[31,0,99])):
            for position in (0,2):
                with self.subTest(name=name,position=position):
                    self.setUp()

                    def configure(root):
                        handler = 'MOV(LabQueue[1],FaultWords[3])MOV(1,LabIndex);'
                        controller_fault_fallback_fixture(root,controller_tail=handler)
                        add_fault_record_array(root,'CONTROL')
                        add_fault_dint_array(root.find('./Controller/Tags'),'LabQueue',[31,47,99])
                        set_fault_instruction(root,f'{name}(LabQueue[0],LabValues[LabIndex],LabRecords[0],?,?)')

                    engine = self.engine(mutate=configure)
                    self.assertEqual(engine.blockers,[])
                    engine.memory.write('LabRecords[0].LEN',2)
                    engine.memory.write('LabRecords[0].POS',position)
                    engine.step()
                    controls = copy.deepcopy(engine.memory.read('LabRecords'))
                    engine.memory.write('LabIndex',2)
                    engine.memory.write('StartPB',True)
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['instruction'],fault['handler']['routine']),(name,'FaultHandler/Capture'))
                    self.assertEqual(engine.memory.read('FaultWords[3]'),47)
                    self.assertEqual(engine.memory.read('LabQueue'),[31,47,99])
                    self.assertEqual(engine.memory.read('LabValues'),[12,13])
                    self.assertEqual(engine.memory.read('LabRecords'),controls)
                    engine.step()
                    self.assertEqual(engine.memory.read('LabQueue'),shifted if position else [31,47,99])
                    self.assertEqual(engine.memory.read('LabValues'),[12,value if position else 0])
                    self.assertEqual(engine.memory.read('LabRecords[0].POS'),max(position-1,0))

    def test_queue_unload_extent_fault_preserves_data_until_the_repaired_edge(self):
        for name, value, unloaded in (('FFU', 47, [31, 99, 0]), ('LFU', 99, [31, 47, 0])):
            for position in (0, 2):
                with self.subTest(name=name, position=position):
                    self.setUp()

                    def configure(root):
                        ladder_fault_fixture(root, handler_tail='MOV(2,LabRecords[0].LEN);')
                        add_fault_record_array(root, 'CONTROL', LEN=3, POS=position, ER=False)
                        tags = root.find('./Controller/Tags')
                        add_fault_dint_array(tags, 'LabQueue', [31, 47, 99])
                        tags.find('Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '1')
                        ET.SubElement(tags, 'Tag', Name='QueueStart', DataType='DINT', TagType='Alias',
                                      AliasFor='LabQueue[LabIndex]')
                        root.find('.//Routine[@Name="RecoverMove"]/RLLContent/Rung/Text').text = (
                            'XIC(LabRecords[0].ER)OTE(FaultWitness);')
                        set_fault_instruction(root, f'{name}(QueueStart,LabValues[0],LabRecords[0],?,?)')

                    engine = self.engine(mutate=configure)
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    engine.step()
                    saved = memory.read('LabRecords')
                    self.assertIsNone(engine.last_cleared_program_fault)

                    memory.write('StartPB', True)
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, name))
                    self.assertIn('remaining array elements', fault['detail'])
                    self.assertEqual(memory.read('LabQueue'), [31, 47, 99])
                    self.assertEqual(memory.read('LabValues'), [12, 13])
                    self.assertEqual(memory.read('LabRecords'), [saved[0] | dict(LEN=2, ER=name == 'LFU'), saved[1]])
                    self.assertIs(memory.read('FaultWitness'), name == 'LFU')

                    engine.step()
                    self.assertEqual(memory.read('LabQueue'), unloaded if position else [31, 47, 99])
                    self.assertEqual(memory.read('LabValues'), [value if position else 0, 13])
                    self.assertEqual(memory.read('LabRecords[0].POS'), max(position - 1, 0))

    def test_member_shift_and_unload_extent_faults_preserve_the_neighboring_field(self):
        cases = (
            ('BSL', 2, 4, [31, 46, 99], 12, 4),
            ('BSR', 2, 4, [31, 39, 99], 12, 4),
            ('FFU', 0, 2, [31, 47, 99], 0, 0),
            ('FFU', 2, 2, [31, 99, 0], 47, 1),
            ('LFU', 2, 2, [31, 47, 0], 99, 1),
        )
        for name, position, length, slots, output, result_position in cases:
            with self.subTest(name=name, position=position):
                self.setUp()
                engine = self.engine(mutate=lambda root: member_extent_fault_fixture(root, name, position))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                engine.step()
                saved = memory.read('LabRecords')
                self.assertIsNone(engine.last_cleared_program_fault)

                memory.write('StartPB', True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, name))
                self.assertEqual(memory.read('LabQueue'), dict(Slots=[31, 47, 99], Guard=777))
                self.assertEqual(memory.read('LabValues'), [12, 13])
                self.assertEqual(memory.read('LabRecords'), [saved[0] | dict(LEN=length, ER=True), saved[1]])
                self.assertTrue(memory.read('FaultWitness'))

                engine.step()
                self.assertEqual(memory.read('LabQueue'), dict(Slots=slots, Guard=777))
                self.assertEqual(memory.read('LabValues'), [output, 13])
                self.assertEqual(memory.read('LabRecords[0].POS'), result_position)
                engine.step()
                self.assertEqual(memory.read('LabQueue'), dict(Slots=slots, Guard=777))

    def test_queue_unload_recovery_restores_aggregate_fields_with_unknown_values(self):
        def configure(root):
            ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
            add_fault_record_array(root,'CONTROL')
            add_fault_record_array(root,'TIMER','QueueTimers')
            add_fault_record_array(root,'TIMER','OutputTimers')
            set_fault_instruction(root,'FFU(QueueTimers[0],OutputTimers[LabIndex],LabRecords[0],?,?)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabRecords[0].LEN',2)
        engine.memory.write('LabRecords[0].POS',2)
        engine.memory.write('QueueTimers[1].ACC',27)
        engine.memory.read('QueueTimers')[0]['DN'] = None
        engine.step()
        queue = copy.deepcopy(engine.memory.read('QueueTimers'))
        outputs = copy.deepcopy(engine.memory.read('OutputTimers'))
        engine.memory.write('LabIndex',2)
        engine.memory.write('StartPB',True)
        engine.step()
        self.assertEqual(engine.last_cleared_program_fault['instruction'],'FFU')
        self.assertEqual(engine.memory.read('QueueTimers'),queue)
        self.assertEqual(engine.memory.read('OutputTimers'),outputs)
        engine.step()
        self.assertEqual(engine.memory.read('QueueTimers')[0],queue[1])
        self.assertEqual(engine.memory.read('OutputTimers')[1],queue[0])

    def test_fifo_unload_keeps_destination_index_evaluation_after_the_shift(self):
        def configure(root):
            ladder_fault_fixture(root,handler_tail='MOV(1,LabQueue[1]);')
            add_fault_record_array(root,'CONTROL')
            add_fault_dint_array(root.find('./Controller/Tags'),'LabQueue',[0,3,99])
            set_fault_instruction(root,'FFU(LabQueue[0],LabValues[LabQueue[0]],LabRecords[0],?,?)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabRecords[0].LEN',2)
        engine.memory.write('LabRecords[0].POS',2)
        engine.step()
        engine.memory.write('StartPB',True)
        engine.step()
        self.assertEqual(engine.last_cleared_program_fault['instruction'],'FFU')
        self.assertEqual(engine.memory.read('LabQueue'),[0,1,99])
        self.assertEqual(engine.memory.read('LabValues'),[12,13])
        engine.step()
        self.assertEqual(engine.memory.read('LabQueue'),[1,0,99])
        self.assertEqual(engine.memory.read('LabValues'),[12,0])

    def test_sequencer_array_faults_preserve_state_and_retry_with_the_same_position(self):
        for instruction,table,values in (
            ('SQI(LabQueue[0],255,LabValues[LabIndex],LabRecords[0],?,?)',[31,47,99],[12,13]),
            ('SQO(LabQueue[0],LabValues[LabIndex],LabValues[0],LabRecords[0],?,?)',[31,47,99],[13,13]),
            ('SQO(LabQueue[0],255,LabValues[LabIndex],LabRecords[0],?,?)',[31,47,99],[12,47]),
            ('SQO(LabQueue[0],16#FFFFFFFF,LabValues[LabIndex],LabRecords[0],?,?)',[31,47,99],[12,47]),
            ('SQL(LabQueue[0],LabValues[LabIndex],LabRecords[0],?,?)',[31,13,99],[12,13]),
            ('SQL(LabQueue[LabIndex],12,LabRecords[0],?,?)',[31,47,12],[12,13]),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
                    add_fault_record_array(root,'CONTROL')
                    add_fault_dint_array(root.find('./Controller/Tags'),'LabQueue',[31,47,99])
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                comparison = instruction.startswith('SQI')
                engine.memory.write('LabRecords[0].LEN',1)
                engine.memory.write('LabRecords[0].POS',int(comparison))
                engine.memory.write('LabIndex',3)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                controls = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,instruction[:3]))
                self.assertEqual(engine.memory.read('LabRecords'),controls)
                self.assertEqual(engine.memory.read('LabQueue'),[31,47,99])
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                engine.step()
                self.assertEqual(engine.memory.read('LabRecords[0].POS'),1)
                self.assertEqual(engine.memory.read('LabRecords')[1],controls[1])
                self.assertFalse(engine.memory.read('LabRecords[0].ER'))
                self.assertEqual(engine.memory.read('LabQueue'),table)
                self.assertEqual(engine.memory.read('LabValues'),values)
                self.assertEqual(engine.memory.read('SpeedCommand'),51 if comparison else 52)
                self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_held_sqo_array_fault_keeps_position_without_rearming_edge(self):
        def configure(root):
            controller_fault_fallback_fixture(root,controller_tail='MOV(1,LabIndex);')
            add_fault_record_array(root,'CONTROL')
            add_fault_dint_array(root.find('./Controller/Tags'),'LabQueue',[31,47,99])
            set_fault_instruction(root,'SQO(LabQueue[0],255,LabValues[LabIndex],LabRecords[0],?,?)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabRecords[0].LEN',2)
        engine.memory.write('LabRecords[0].POS',0)
        engine.step()
        engine.memory.write('StartPB',True)
        engine.step()
        controls = copy.deepcopy(engine.memory.read('LabRecords'))
        self.assertEqual(engine.memory.read('LabValues'),[47,13])
        engine.memory.write('LabIndex',2)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['instruction'],fault['handler']['routine']),('SQO','FaultHandler/Capture'))
        self.assertEqual(engine.memory.read('LabRecords'),controls)
        self.assertEqual(engine.memory.read('LabValues'),[47,13])
        engine.step()
        self.assertEqual(engine.memory.read('LabRecords'),controls)
        self.assertEqual(engine.memory.read('LabValues'),[47,47])

    def test_sql_row_fault_precedes_source_read_and_retries_without_crossing_the_table(self):
        for member in (False, True):
            with self.subTest(member=member):
                self.setUp()
                engine = self.engine(mutate=lambda root: sql_row_fault_fixture(root, member=member))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                table = 'LabQueue.Slots' if member else 'LabQueue'
                engine.step()
                saved = copy.deepcopy(memory.read('LabRecords'))
                memory.write('StartPB', True)

                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'SQL'))
                self.assertIn('SQL position exceeds the selected table boundary', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), [saved[0] | dict(ER=member), saved[1]])
                self.assertIs(memory.read('FaultWitness'), member)
                self.assertEqual(memory.read(table), [31, 47, 99])
                self.assertEqual(memory.read('LabIndex'), 0)

                engine.step()
                self.assertEqual(memory.read(table), [31, 47, 66])
                updated = [saved[0] | dict(POS=2, EN=True, DN=False), saved[1]]
                self.assertEqual(memory.read('LabRecords'), updated)

                memory.write('LabIndex', 1)
                engine.step()
                held_fault = engine.last_cleared_program_fault
                self.assertIsNot(held_fault, fault)
                self.assertEqual((held_fault['type'], held_fault['code'], held_fault['instruction']), (4, 20, 'SQL'))
                updated[0]['ER'] = member
                self.assertEqual(memory.read('LabRecords'), updated)
                self.assertEqual(memory.read(table), [31, 47, 66])

                memory.write('LabValues[1]', 77)
                engine.step()
                self.assertEqual(memory.read(table), [31, 47, 77])
                self.assertEqual(memory.read('LabRecords'), updated)
                if member:
                    self.assertEqual(memory.read('LabQueue.Guard'), 777)

    def test_sequencer_reads_check_reached_member_row_before_live_payload(self):
        engine = self.engine(mutate=sequencer_read_rows_fixture)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        memory.write('StartPB', True)

        engine.step()
        self.assertEqual(memory.read('LabValues'), [12, 99])
        self.assertTrue(memory.read('FaultWitness'))
        self.assertFalse(memory.read('LabRecords[0].ER'))
        self.assertFalse(memory.read('LabRecords[1].ER'))

        memory.write('LabIndex', 2)
        engine.step()
        self.assertEqual(memory.read('LabValues'), [12, 99])
        self.assertTrue(memory.read('LabRecords[0].ER'))
        self.assertTrue(memory.read('LabRecords[1].ER'))
        self.assertFalse(memory.read('FaultWitness'))
        self.assertIsNone(engine.last_cleared_program_fault)

        memory.write('LabIndex', 1)
        memory.write('LabValues[1]', 13)
        engine.step()
        self.assertEqual(memory.read('LabValues'), [12, 99])
        self.assertTrue(memory.read('FaultWitness'))
        self.assertTrue(memory.read('LabRecords[0].ER'))
        self.assertFalse(memory.read('LabRecords[1].ER'))
        self.assertEqual(memory.read('LabRecords[0].POS'), 1)
        self.assertEqual(memory.read('LabRecords[1].POS'), 1)
        self.assertEqual(memory.read('LabQueue'), dict(Slots=[31, 47, 99], Guard=777))

    def test_sequencer_row_errors_remain_separate_from_subscript_recovery(self):
        for instruction in (
            'SQI(LabQueue[LabIndex],0,LabValues[SpeedSetpoint],LabRecords[0],?,?)',
            'SQO(LabQueue[LabIndex],0,LabValues[SpeedSetpoint],LabRecords[0],?,?)',
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
                    add_fault_record_array(root,'CONTROL')
                    add_fault_dint_array(root.find('./Controller/Tags'),'LabQueue',[31,47,99])
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabRecords[0].LEN',1)
                engine.memory.write('SpeedSetpoint',99)
                engine.memory.write('StartPB',True)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                engine.memory.write('LabIndex',3)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual(fault['instruction'],instruction[:3])
                engine.memory.write('LabRecords[0].LEN',2)
                engine.memory.write('LabIndex',2)
                engine.step()
                self.assertTrue(engine.memory.read('LabRecords[0].ER'))
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                self.assertFalse(any('recovery_source' in row for row in engine.trace))
                self.assertIs(engine.last_cleared_program_fault,fault)

    def test_negative_file_cursor_reaches_program_handler_in_all_modes(self):
        from logixlab.control_operations import default

        for name in ('FAL', 'FSC'):
            for mode, member in (('ALL', 'LEN'), ('2', 'POS'), ('INC', 'POS')):
                with self.subTest(instruction=name, mode=mode):
                    self.setUp()

                    def configure(root):
                        handler = (f'MOV(LabRecords[0].{member},FaultWords[3])'
                                   f'MOV({2 if member == "LEN" else 0},LabRecords[0].{member});')
                        ladder_fault_fixture(root, handler_tail=handler, fault_code=21)
                        add_fault_record_array(root, 'CONTROL', **(default() | dict(LEN=2)))
                        args = 'LabValues[0],99' if name == 'FAL' else 'LabValues[0]=12'
                        set_fault_instruction(root, f'{name}(LabRecords[0],?,?,{mode},{args})')

                    engine = self.engine(mutate=configure)
                    self.assertEqual(engine.blockers, [])
                    engine.memory.write(f'LabRecords[0].{member}', -1)
                    engine.memory.write('SpeedCommand', 50)
                    engine.step()
                    self.assertIsNone(engine.last_cleared_program_fault)
                    engine.memory.write('StartPB', True)
                    engine.step()

                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 21, name))
                    self.assertEqual(fault['handler']['routine'], 'MainProgram/RecoverMove')
                    self.assertEqual(engine.memory.read('CapturedFault'), 1376260)
                    self.assertEqual(engine.memory.read('FaultWords[3]'), -1)
                    self.assertEqual(engine.memory.read('LabRecords')[0], default() | dict(LEN=2))
                    self.assertEqual(engine.memory.read('LabValues'), [12, 13])
                    self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                    self.assertFalse(engine._file_incremental)
                    event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                    self.assertEqual((event['in'], event['out'], event['recovered_fault']),
                                     (True, True, {'type': 4, 'code': 21}))
                    engine.step()
                    self.assertEqual(engine.memory.read('LabValues'), [99, 13] if name == 'FAL' else [12, 13])
                    self.assertEqual(engine.memory.read('LabRecords[0].FD'), name == 'FSC')

    def test_negative_file_cursor_reaches_controller_handler_on_active_false_numeric_rung(self):
        from logixlab.control_operations import default

        def configure(root):
            controller_fault_fallback_fixture(root, fault_code=21, controller_tail='MOV(3,LabRecords[0].LEN);')
            add_fault_record_array(root, 'CONTROL', **(default() | dict(LEN=3)))
            set_fault_instruction(root, 'FSC(LabRecords[0],?,?,1,LabRecords[0].POS=2)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StartPB', True)
        engine.memory.write('SpeedCommand', 50)
        engine.step()
        self.assertEqual(engine.memory.read('LabRecords')[0], default() | dict(LEN=3, EN=True))
        engine.memory.write('StartPB', False)
        engine.memory.write('LabRecords[0].LEN', -1)
        engine.step()

        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['handler']['routine']), (4, 21, 'FaultHandler/Capture'))
        self.assertEqual(engine.memory.read('Program:FaultHandler.SeenCode'), 1376260)
        self.assertEqual(engine.memory.read('CapturedFault'), 1376260)
        self.assertEqual(engine.memory.read('LabRecords')[0], default() | dict(LEN=3, EN=True))
        self.assertEqual(engine.memory.read('SpeedCommand'), 51)
        event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
        self.assertEqual((event['in'], event['out']), (False, False))
        engine.step()
        self.assertEqual(engine.memory.read('LabRecords[0].POS'), 1)

    def test_uncleared_negative_cursor_and_positive_position_past_length_roll_back(self):
        from logixlab.control_operations import default

        for position, detail in ((-1, 'Program fault 4/21.*without clearing'), (3, 'POS no greater than LEN')):
            with self.subTest(position=position):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root, fault_code=20)
                    add_fault_record_array(root, 'CONTROL', **(default() | dict(LEN=2)))
                    set_fault_instruction(root, 'FAL(LabRecords[0],?,?,ALL,LabValues[0],99)')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('StartPB', True)
                engine.memory.write('LabRecords[0].POS', position)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError, detail):
                    engine.step()
                self.assertEqual(engine.memory.values, before)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_cleared_fal_array_fault_restores_pending_arithmetic_retry(self):
        def configure(root):
            ladder_fault_fixture(root)
            add_array_calculation_tags(root)
            set_fault_instruction(root,'FAL(LabRecords[0],?,?,ALL,LabStats[LabRecords[0].POS],LabQueue[LabRecords[0].POS])')
        engine=self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        key,parts,_=engine.memory.resolve('LabRecords[0]');identity=(key,tuple(parts))
        engine._file_arithmetic_retry.add(identity)
        engine.memory.write('StartPB',True);engine.step()
        fault=engine.last_cleared_program_fault
        self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'FAL'))
        self.assertEqual(engine.memory.read('LabStats'),[11,22])
        self.assertEqual(engine._file_arithmetic_retry,{identity})

    def test_fal_all_restores_repeated_and_indirect_writes_before_handler(self):
        from logixlab.control_operations import default

        for dest,source,expected_queue,expected_values in (
            ('LabQueue[0]','LabQueue[0]+LabValues[LabRecords[0].POS]',[56,47,99],[12,13]),
            ('LabValues[LabRecords[0].POS]','LabQueue[LabRecords[0].POS]+1',[31,47,99],[32,48]),
        ):
            with self.subTest(destination=dest):
                self.setUp()

                def configure(root):
                    handler = ('MOV(LabQueue[0],FaultWords[3])MOV(LabValues[0],FaultWords[4])'
                               'MOV(LabRecords[0].POS,FaultWords[5])MOV(2,LabRecords[0].LEN);')
                    ladder_fault_fixture(root,handler_tail=handler)
                    add_fault_record_array(root,'CONTROL',**(default()|dict(LEN=3)))
                    add_fault_dint_array(root.find('./Controller/Tags'),'LabQueue',[31,47,99])
                    set_fault_instruction(root,f'FAL(LabRecords[0],?,?,ALL,{dest},{source})')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'FAL'))
                self.assertEqual(engine.memory.read('FaultWords')[3:6],[31,12,0])
                self.assertEqual(engine.memory.read('LabQueue'),[31,47,99])
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                self.assertEqual(engine.memory.read('LabRecords')[0],default()|dict(LEN=2))
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'),expected_queue)
                self.assertEqual(engine.memory.read('LabValues'),expected_values)
                self.assertTrue(engine.memory.read('LabRecords[0].DN'))
                self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_numeric_file_fault_keeps_prior_chunk_and_false_rung_state(self):
        from logixlab.control_operations import default

        for name in ('FAL','FSC'):
            with self.subTest(instruction=name):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='MOV(3,LabRecords[0].LEN);')
                    add_fault_record_array(root,'CONTROL',**(default()|dict(LEN=4)))
                    add_fault_dint_array(root.find('./Controller/Tags'),'LabQueue',[31,47,99])
                    current = 'LabQueue[LabRecords[0].POS]'
                    args = f'{current},{current}+1' if name=='FAL' else f'{current}=0'
                    set_fault_instruction(root,f'{name}(LabRecords[0],?,?,2,{args})')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('StartPB',True)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                before = copy.deepcopy(engine.memory.read('LabQueue'))
                self.assertEqual(before,[32,48,99] if name=='FAL' else [31,47,99])
                control = dict(engine.memory.read('LabRecords')[0],LEN=3)
                engine.memory.write('StartPB',False)
                engine.step()
                self.assertEqual(engine.last_cleared_program_fault['instruction'],name)
                self.assertEqual(engine.memory.read('LabQueue'),before)
                self.assertEqual(engine.memory.read('LabRecords')[0],control)
                event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                self.assertEqual((event['in'],event['out']),(False,False))
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'),[32,48,100] if name=='FAL' else before)
                self.assertEqual(engine.memory.read('LabRecords[0].POS'),2)
                self.assertTrue(engine.memory.read('LabRecords[0].DN'))

    def test_file_inc_faults_preserve_pending_edge_and_hidden_progress(self):
        from logixlab.control_operations import default

        for name in ('FAL','FSC'):
            with self.subTest(instruction=name):
                self.setUp()

                def configure(root):
                    controller_fault_fallback_fixture(root,controller_tail='CLR(LabIndex);')
                    add_fault_record_array(root,'CONTROL',**(default()|dict(LEN=2)))
                    add_fault_dint_array(root.find('./Controller/Tags'),'LabQueue',[31,47,99])
                    source = 'LabValues[LabIndex+LabRecords[0].POS]'
                    args = f'LabQueue[LabRecords[0].POS],{source}' if name=='FAL' else f'{source}=13'
                    set_fault_instruction(root,f'{name}(LabRecords[0],?,?,INC,{args})')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                for position in (0,1):
                    control = dict(engine.memory.read('LabRecords')[0])
                    progress = engine._file_incremental.copy()
                    engine.memory.write('LabIndex',2)
                    engine.memory.write('StartPB',True)
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['instruction'],fault['handler']['routine']),(name,'FaultHandler/Capture'))
                    self.assertEqual(engine.memory.read('LabRecords')[0],control)
                    self.assertEqual(engine._file_incremental,progress)
                    engine.step()
                    self.assertEqual(engine.memory.read('LabRecords[0].POS'),position)
                    self.assertEqual(engine._file_incremental,{('labrecords',(0,))})
                    if position==0:
                        engine.memory.write('StartPB',False)
                        engine.step()
                self.assertTrue(engine.memory.read('LabRecords[0].DN'))
                self.assertEqual(engine.memory.read('LabRecords[0].FD'),name=='FSC')
                self.assertEqual(engine.memory.read('LabQueue'),[12,13,99] if name=='FAL' else [31,47,99])

    def test_completed_inc_clears_progress_for_the_original_control_address(self):
        from logixlab.control_operations import default

        def configure(root):
            ladder_fault_fixture(root)
            add_fault_record_array(root,'CONTROL',**(default()|dict(LEN=2)))
            set_fault_instruction(root,'FSC(LabRecords[1-LabRecords[0].POS],?,?,INC,LabValues[0]=0)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabRecords[0].POS',1)
        engine.memory.write('LabRecords[0].DN',True)
        engine.memory.write('LabRecords[0].EN',True)
        engine._file_incremental.update({('labrecords',(0,)),('labrecords',(1,))})
        engine.step()
        self.assertEqual(engine.memory.read('LabRecords[0].POS'),0)
        self.assertFalse(engine.memory.read('LabRecords[0].DN'))
        self.assertEqual(engine._file_incremental,{('labrecords',(1,))})

    def test_bit_diagnostic_result_fault_restores_both_cursors_before_handler(self):
        for name,single in (('FBC',False),('DDT',True)):
            with self.subTest(instruction=name):
                self.setUp()

                def configure(root):
                    handler = ('MOV(LabRecords[0].POS,FaultWords[3])'
                               'MOV(LabRecords[1].POS,FaultWords[4])MOV(1,LabIndex);')
                    controller_fault_fallback_fixture(root,controller_tail=handler)
                    add_bit_diagnostic_tags(root,single=single)
                    set_fault_instruction(root,f'{name}(LabValues[0],LabQueue[0],LabResults[LabIndex],'
                                              'LabRecords[0],?,?,LabRecords[1],?,?)')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabRecords[1].LEN',2)
                engine.memory.write('LabRecords[1].POS',2)
                engine.memory.write('LabRecords[1].DN',True)
                engine.memory.write('LabIndex',3)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['instruction'],fault['handler']['routine']),(name,'FaultHandler/Capture'))
                self.assertEqual(engine.memory.read('FaultWords')[3:5],[0,2])
                self.assertEqual(engine.memory.read('LabRecords'),before)
                self.assertEqual(engine.memory.read('LabQueue'),[0,0,99])
                self.assertEqual(engine.memory.read('LabResults'),[-1,-1,88])
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                engine.step()
                self.assertEqual(engine.memory.read('LabRecords[0].POS'),3 if single else 4)
                self.assertEqual(engine.memory.read('LabResults'),[-1,2,88 if single else 3])
                self.assertEqual(engine.memory.read('LabQueue'),[4 if single else 0,0,99])
                if single:
                    engine.memory.write('StartPB',False)
                    engine.step()
                    before = copy.deepcopy(engine.memory.read('LabRecords'))
                    engine.memory.write('LabIndex',3)
                    engine.memory.write('StartPB',True)
                    engine.step()
                    self.assertEqual(engine.memory.read('FaultWords')[3:5],[3,1])
                    self.assertEqual(engine.memory.read('LabRecords'),before)
                    self.assertEqual(engine.memory.read('LabResults'),[-1,2,88])
                    self.assertEqual(engine.memory.read('LabQueue'),[4,0,99])
                    engine.step()
                    self.assertEqual(engine.memory.read('LabResults'),[-1,2,3])
                    self.assertEqual(engine.memory.read('LabQueue'),[12,0,99])
                    self.assertTrue(engine.memory.read('LabRecords[0].DN'))

    def test_bit_diagnostic_input_fault_does_not_consume_enable(self):
        for name,source,reference in (
            ('FBC','LabValues[LabIndex]','LabQueue[0]'),
            ('DDT','LabValues[0]','LabQueue[LabIndex]'),
        ):
            with self.subTest(instruction=name):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='CLR(LabIndex);')
                    add_bit_diagnostic_tags(root)
                    set_fault_instruction(root,f'{name}({source},{reference},LabResults[0],'
                                              'LabRecords[0],?,?,LabRecords[1],?,?)')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabRecords[1].LEN',2)
                engine.memory.write('LabIndex',3)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                before = copy.deepcopy(engine.memory.read('LabRecords'))
                engine.memory.write('StartPB',True)
                engine.step()
                self.assertEqual(engine.last_cleared_program_fault['instruction'],name)
                self.assertEqual(engine.memory.read('LabRecords'),before)
                self.assertEqual(engine.memory.read('LabResults'),[-1,-1,88])
                engine.step()
                self.assertTrue(engine.memory.read('LabRecords[0].DN'))
                self.assertEqual(engine.memory.read('LabResults'),[2,3,88])
                self.assertEqual(engine.memory.read('LabQueue'),[12 if name=='DDT' else 0,0,99])

    def test_bit_diagnostic_result_slot_fault_restores_earlier_writes_before_handler(self):
        for name, member in (('FBC', False), ('DDT', False), ('FBC', True), ('DDT', True)):
            with self.subTest(name=name, member=member):
                self.setUp()
                engine = self.engine(mutate=lambda root: bit_result_slot_fault_fixture(root, name, member=member))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                engine.step()
                saved = copy.deepcopy(memory.read('LabRecords'))
                slots = 'LabResults.Slots' if member else 'LabResults'
                memory.write('StartPB', True)

                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, name))
                self.assertIn('result position exceeds the selected array boundary', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), [saved[0] | dict(ER=member), saved[1]])
                self.assertEqual(memory.read(slots), [-1, -1, 88])
                self.assertEqual(memory.read('LabQueue'), [0, 0, 99])
                self.assertTrue(memory.read('FaultWitness'))
                self.assertEqual(memory.read('LabIndex'), 1)

                engine.step()
                self.assertEqual(memory.read(slots), [-1, 2, 3])
                self.assertEqual(memory.read('LabQueue'), [12 if name == 'DDT' else 0, 0, 99])
                self.assertTrue(memory.read('LabRecords[0].DN'))
                self.assertTrue(memory.read('LabRecords[1].DN'))
                self.assertFalse(memory.read('LabRecords[0].ER'))
                if member:
                    self.assertEqual(memory.read('LabResults.Guard'), 777)

    def test_bit_diagnostic_retries_a_position_at_capacity_after_array_fault(self):
        for name in ('FBC', 'DDT'):
            with self.subTest(name=name):
                self.setUp()
                engine = self.engine(mutate=lambda root: bit_result_slot_fault_fixture(root, name, position=2))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                engine.step()
                saved = memory.read('LabRecords')
                memory.write('StartPB', True)
                engine.step()

                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, name))
                self.assertIn('result position exceeds the selected array boundary', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), saved)
                self.assertEqual(memory.read('LabResults'), [-1, -1, 88])
                self.assertEqual(memory.read('LabQueue'), [0, 0, 99])
                self.assertEqual(memory.read('LabIndex'), 0)
                self.assertTrue(memory.read('FaultWitness'))

                engine.step()
                self.assertEqual(memory.read('LabResults'), [3, -1, 2])
                self.assertEqual(memory.read('LabQueue'), [12 if name == 'DDT' else 0, 0, 99])
                self.assertEqual(memory.read('LabRecords[1].POS'), 1)
                self.assertFalse(memory.read('LabRecords[1].DN'))
                self.assertTrue(memory.read('LabRecords[0].DN'))

    def test_bit_diagnostic_input_overrun_restores_data_and_exposes_compare_er(self):
        for name in ('FBC', 'DDT'):
            for operand, offsets, learned in (
                ('source', [0, 2, 3], [13, 0, 99]),
                ('reference', [3, 5, 6], [0, 0, 12]),
            ):
                with self.subTest(name=name, operand=operand):
                    self.setUp()
                    engine = self.engine(mutate=lambda root: bit_input_extent_fault_fixture(root, name, operand))
                    self.assertEqual(engine.blockers, [])
                    memory = engine.memory
                    engine.step()
                    saved = memory.read('LabRecords')
                    memory.write('StartPB', True)

                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, name))
                    self.assertIn(f'{operand} bit exceeds the selected array boundary', fault['detail'])
                    self.assertEqual(memory.read('LabRecords'), [saved[0] | dict(LEN=32, ER=True), saved[1]])
                    self.assertEqual(memory.read('LabResults'), [-1, -1, 88])
                    self.assertEqual(memory.read('LabQueue'), [0, 0, 99])
                    self.assertTrue(memory.read('FaultWitness'))

                    engine.step()
                    self.assertEqual(memory.read('LabResults'), offsets)
                    self.assertEqual(memory.read('LabQueue'), learned if name == 'DDT' else [0, 0, 99])
                    self.assertEqual(memory.read('LabValues'), [12, 13])
                    self.assertEqual(memory.read('LabRecords[0].POS'), 32)
                    self.assertTrue(memory.read('LabRecords[0].DN'))
                    self.assertFalse(memory.read('LabRecords[0].ER'))

    def test_bit_diagnostic_skips_result_selection_when_no_mismatch(self):
        def configure(root):
            ladder_fault_fixture(root)
            add_bit_diagnostic_tags(root)
            set_fault_instruction(root,'DDT(LabValues[0],LabQueue[0],LabResults[LabIndex],'
                                       'LabRecords[0],?,?,LabRecords[1],?,?)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabRecords[1].LEN',2)
        engine.memory.write('LabIndex',3)
        engine.memory.write('LabQueue[0]',12)
        engine.memory.write('StartPB',True)
        engine.step()
        self.assertTrue(engine.memory.read('LabRecords[0].DN'))
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(engine.memory.read('LabResults'), [-1, -1, 88])

    def test_dtr_array_fault_preserves_reference_on_both_rung_states(self):
        for power in (False,True):
            with self.subTest(power=power):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root, handler_tail='MOV(1,LabIndex);')
                    root.find('./Controller/Tags/Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '2')
                    set_fault_instruction(root, 'DTR(7,255,LabValues[LabIndex])')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                self.assertEqual(engine.memory.read('LabValues'), [12, 13])
                self.assertIsNone(engine.last_cleared_program_fault)
                engine.memory.write('StartPB',power)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertEqual(engine.last_cleared_program_fault['instruction'],'DTR')
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                self.assertEqual(engine.memory.read('SpeedCommand'),51 if power else 50)
                event = next(event for row in engine.trace for event in row['events'] if 'recovered_fault' in event)
                self.assertEqual((event['in'],event['out']),(power,power))
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'),[12,7])
                self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_sort_array_fault_preserves_array_until_the_selected_window_is_valid(self):
        def configure(root):
            ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
            add_array_calculation_tags(root)
            set_fault_instruction(root,'SRT(LabQueue[LabIndex],0,LabRecords[0],?,?)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabIndex',5)
        engine.memory.write('SpeedCommand',50)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        before = copy.deepcopy(engine.memory.read('LabRecords'))
        engine.memory.write('StartPB',True)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'SRT'))
        self.assertEqual(engine.memory.read('LabRecords'),before)
        self.assertEqual(engine.memory.read('LabQueue'),[99,6,2,4,77])
        self.assertEqual(engine.memory.read('SpeedCommand'),51)
        engine.step()
        self.assertEqual(engine.memory.read('LabQueue'),[99,2,4,6,77])
        self.assertTrue(engine.memory.read('LabRecords[0].DN'))
        self.assertEqual(engine.memory.read('LabRecords[0].POS'),0)
        self.assertEqual(engine.memory.read('LabRecords')[1],before[1])
        engine.memory.write('LabIndex',5)
        engine.step()
        self.assertIs(engine.last_cleared_program_fault,fault)
        self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_statistics_array_faults_preserve_result_and_control_for_the_next_scan(self):
        for name,expected in (('AVE',4.0),('STD',2.0)):
            for source,dest,output in (
                ('LabQueue[LabIndex]','LabStats[0]',0),
                ('LabQueue[1]','LabStats[LabIndex]',1),
            ):
                with self.subTest(instruction=name,source=source):
                    self.setUp()

                    def configure(root):
                        controller_fault_fallback_fixture(root,controller_tail='MOV(1,LabIndex);')
                        add_array_calculation_tags(root)
                        set_fault_instruction(root,f'{name}({source},0,{dest},LabRecords[0],?,?)')

                    engine = self.engine(mutate=configure)
                    self.assertEqual(engine.blockers,[])
                    engine.memory.write('LabIndex',5)
                    engine.step()
                    self.assertIsNone(engine.last_cleared_program_fault)
                    before = copy.deepcopy(engine.memory.read('LabRecords'))
                    engine.memory.write('StartPB',True)
                    engine.step()
                    fault = engine.last_cleared_program_fault
                    self.assertEqual((fault['instruction'],fault['handler']['routine']),(name,'FaultHandler/Capture'))
                    self.assertEqual(engine.memory.read('LabRecords'),before)
                    self.assertEqual(engine.memory.read('LabStats'),[11.0,22.0])
                    engine.step()
                    results = [11.0,22.0]
                    results[output] = expected
                    self.assertEqual(engine.memory.read('LabStats'),results)
                    self.assertEqual(engine.memory.read('LabRecords[0].POS'),3)
                    self.assertTrue(engine.memory.read('LabRecords[0].DN'))
                    self.assertEqual(engine.memory.read('LabRecords')[1],before[1])
                    self.assertEqual(engine.memory.read('LabQueue'),[99,6,2,4,77])
                    engine.memory.write('LabIndex',5)
                    engine.step()
                    self.assertIs(engine.last_cleared_program_fault,fault)
                    self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_std_negative_cursor_clears_through_program_handler(self):
        for member, correction in (('LEN', 3), ('POS', 0)):
            with self.subTest(member=member):
                self.setUp()

                def configure(root):
                    repair = f'MOV(LabRecords[0].{member},FaultWords[3])MOV({correction},LabRecords[0].{member});'
                    ladder_fault_fixture(root, fault_code=21, handler_tail=repair)
                    add_array_calculation_tags(root)
                    set_fault_instruction(root, 'STD(LabQueue[1],0,LabStats[0],LabRecords[0],?,?)')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                control = dict(engine.memory.read('LabRecords')[0])
                engine.memory.write(f'LabRecords[0].{member}', -1)
                engine.memory.write('StartPB', True)
                engine.step()

                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 21, 'STD'))
                self.assertEqual(fault['handler']['routine'], 'MainProgram/RecoverMove')
                self.assertEqual(engine.memory.read('FaultWords[3]'), -1)
                self.assertEqual(engine.memory.read('LabRecords')[0], control)
                self.assertEqual(engine.memory.read('LabStats'), [11.0, 22.0])
                engine.step()
                self.assertEqual(engine.memory.read('LabStats'), [2.0, 22.0])
                self.assertTrue(engine.memory.read('LabRecords[0].DN'))

    def test_sort_negative_cursor_latches_error_before_controller_handler(self):
        for member, correction in (('LEN', 3), ('POS', 0)):
            with self.subTest(member=member):
                self.setUp()

                def configure(root):
                    repair = f'MOV({correction},LabRecords[0].{member});'
                    controller_fault_fallback_fixture(root, fault_code=21,
                        program_tail='XIC(LabRecords[0].ER)MOV(1,LabIndex);',
                        controller_tail=repair)
                    add_array_calculation_tags(root)
                    set_fault_instruction(root, 'SRT(LabQueue[1],0,LabRecords[0],?,?)')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.memory.write(f'LabRecords[0].{member}', -1)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertFalse(engine.memory.read('LabRecords[0].ER'))
                engine.memory.write('StartPB', True)
                engine.memory.write('SpeedCommand', 50)
                engine.step()

                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 21, 'SRT'))
                self.assertEqual(fault['handler']['routine'], 'FaultHandler/Capture')
                self.assertEqual(engine.memory.read('LabIndex'), 1)
                self.assertEqual(engine.memory.read(f'LabRecords[0].{member}'), correction)
                self.assertTrue(engine.memory.read('LabRecords[0].ER'))
                self.assertEqual(engine.memory.read('LabQueue'), [99, 6, 2, 4, 77])
                self.assertEqual(engine.memory.read('SpeedCommand'), 51)
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'), [99, 6, 2, 4, 77])
                engine.memory.write('LabRecords[0].ER', False)
                engine.step()
                self.assertEqual(engine.memory.read('LabQueue'), [99, 2, 4, 6, 77])
                self.assertTrue(engine.memory.read('LabRecords[0].DN'))

    def test_uncleared_sort_fault_and_ave_negative_length_roll_back(self):
        cases = (
            ('SRT(LabQueue[1],0,LabRecords[0],?,?)', 'Program fault 4/21.*without clearing'),
            ('AVE(LabQueue[1],0,LabStats[0],LabRecords[0],?,?)', 'AVE requires at least one'),
        )
        for instruction, detail in cases:
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root, fault_code=20)
                    add_array_calculation_tags(root)
                    set_fault_instruction(root, instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.memory.write('LabRecords[0].LEN', -1)
                engine.memory.write('StartPB', True)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError, detail):
                    engine.step()
                self.assertEqual(engine.memory.values, before)
                self.assertEqual((engine.scan_count, engine.time_ms), (0, 0))
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_sort_extent_fault_preserves_control_and_retries_after_start_repair(self):
        for member in (False, True):
            with self.subTest(member=member):
                self.setUp()
                engine = self.engine(mutate=lambda root: sort_extent_fault_fixture(root, member=member))
                self.assertEqual(engine.blockers, [])
                memory = engine.memory
                table = 'LabQueue.Slots' if member else 'LabQueue'
                engine.step()
                saved = copy.deepcopy(memory.read('LabRecords'))
                memory.write('StartPB', True)
                memory.write('SpeedCommand', 50)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'SRT'))
                self.assertIn('LEN exceeds the selected dimension/member boundary', fault['detail'])
                self.assertEqual(memory.read('LabRecords'), [saved[0] | dict(ER=member), saved[1]])
                self.assertIs(memory.read('FaultWitness'), member)
                self.assertEqual(memory.read(table), [99, 6, 2, 4, 77])
                self.assertEqual(memory.read('LabStats'), [11.0, 22.0])
                self.assertEqual(memory.read('SpeedCommand'), 51)

                if member:
                    engine.step()
                    self.assertEqual(memory.read(table), [99, 6, 2, 4, 77])
                    self.assertTrue(memory.read('LabRecords[0].ER'))
                    memory.write('PartSensor', True)
                    engine.step()
                    memory.write('PartSensor', False)
                    self.assertEqual(memory.read(table), [99, 6, 2, 4, 77])
                    self.assertEqual(memory.read('LabRecords'), saved)

                engine.step()
                self.assertEqual(memory.read(table), [99, 2, 4, 6, 77])
                self.assertEqual(memory.read('LabRecords'), [saved[0] | dict(EN=True, DN=True), saved[1]])
                memory.write('LabIndex', 999)
                engine.step()
                self.assertIs(engine.last_cleared_program_fault, fault)
                self.assertEqual(memory.read(table), [99, 2, 4, 6, 77])
                if member:
                    self.assertEqual(memory.read('LabQueue.Guard'), 777)

    def test_std_extent_error_continues_without_invoking_a_fault_handler(self):
        def configure(root):
            sort_extent_fault_fixture(root)
            set_fault_instruction(root,'STD(LabQueue[LabIndex],0,LabStats[0],LabRecords[0],?,?)')
        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        memory = engine.memory
        memory.write('StartPB',True)
        memory.write('SpeedCommand',50)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(memory.read('LabIndex'),4)
        self.assertEqual(memory.read('LabStats[0]'),11)
        self.assertEqual(memory.read('SpeedCommand'),51)
        self.assertEqual([memory.read('LabRecords[0].'+n) for n in ('EN','DN','ER','POS')],
                         [True,False,True,1])
        memory.write('StartPB',False)
        engine.step()
        memory.write('LabIndex',1)
        memory.write('StartPB',True)
        engine.step()
        self.assertEqual(memory.read('LabStats[0]'),2)
        self.assertTrue(memory.read('LabRecords[0].DN'))

    def test_ave_extent_error_continues_without_invoking_a_fault_handler(self):
        def configure(root):
            sort_extent_fault_fixture(root)
            set_fault_instruction(root,'AVE(LabQueue[LabIndex],0,LabStats[0],LabRecords[0],?,?)')
        engine=self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        memory=engine.memory
        memory.write('StartPB',True)
        memory.write('SpeedCommand',50)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(memory.read('LabIndex'),4)
        self.assertEqual(memory.read('LabStats[0]'),11)
        self.assertEqual(memory.read('SpeedCommand'),51)
        self.assertEqual([memory.read('LabRecords[0].'+n) for n in ('EN','DN','ER','POS')],
                         [True,False,True,1])

    def test_bcd_size_and_truncate_array_faults_skip_the_result_write(self):
        cases = (
            ('FRD(LabValues[LabIndex],SpeedCommand)',0x23,[12,0x23],24),
            ('FRD(16#1234,LabValues[LabIndex])',13,[12,1234],52),
            ('TOD(LabValues[LabIndex],SpeedCommand)',13,[12,13],20),
            ('TOD(1234,LabValues[LabIndex])',13,[12,0x1234],52),
            ('TRN(LabStats[LabIndex],LabValues[0])',13,[-6,13],52),
            ('TRN(-12.75L,LabValues[LabIndex])',13,[12,-12],52),
            ('SIZE(LabValues[LabIndex],0,SpeedCommand)',13,[12,13],3),
            ('SIZE(LabValues,LabValues[LabIndex],LabValues[0])',0,[2,0],52),
            ('SIZE(LabValues,0,LabValues[LabIndex])',13,[12,2],52),
        )
        for instruction,saved,values,speed in cases:
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    controller_fault_fallback_fixture(root,controller_tail='MOV(1,LabIndex);')
                    add_array_calculation_tags(root)
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabValues[1]',saved)
                engine.memory.write('LabStats[1]',-6.75)
                engine.memory.write('LabIndex',2)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                mnemonic = instruction.split('(',1)[0]
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,mnemonic))
                self.assertEqual(fault['handler']['routine'],'FaultHandler/Capture')
                self.assertEqual(engine.memory.read('LabValues'),[12,saved])
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'),values)
                self.assertEqual(engine.memory.read('LabStats'),[11.0,-6.75])
                self.assertEqual(engine.memory.read('SpeedCommand'),speed)
                self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_conversion_range_and_size_dimension_errors_keep_scan_rollback(self):
        for instruction,message in (
            ('FRD(16#FFFFFFFFFFFFFFFFUL,LabValues[0])','DINT overflow'),
            ('SIZE(LabValues,LabIndex,LabValues[0])','SIZE dimension exceeds array rank'),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root)
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabIndex',1)
                engine.memory.write('StartPB',True)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError,message):
                    engine.step()
                self.assertEqual(engine.memory.values,before)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_standalone_math_array_faults_preserve_result_and_continue_rung(self):
        cases = (
            ('SQR(LabValues[LabIndex],LabValues[0])',[4,13],[11.0,22.0]),
            ('SQR(2147483648L,LabValues[LabIndex])',[12,46341],[11.0,22.0]),
            ('XPY(LabValues[LabIndex],2,LabValues[0])',[169,13],[11.0,22.0]),
            ('XPY(2L,LabValues[LabIndex],LabValues[0])',[8192,13],[11.0,22.0]),
            ('LN(LabStats[LabIndex],LabValues[0])',[3,13],[11.0,22.0]),
            ('LOG(100,LabValues[LabIndex])',[12,2],[11.0,22.0]),
            ('DEG(1,LabValues[LabIndex])',[12,57],[11.0,22.0]),
            ('RAD(180,LabValues[LabIndex])',[12,3],[11.0,22.0]),
            ('SIN(1.5707963267948966L,LabStats[LabIndex])',[12,13],[11.0,1.0]),
            ('COS(0,LabStats[LabIndex])',[12,13],[11.0,1.0]),
            ('TAN(0,LabValues[LabIndex])',[12,0],[11.0,22.0]),
            ('ASN(1,LabValues[LabIndex])',[12,2],[11.0,22.0]),
            ('ACS(1,LabValues[LabIndex])',[12,0],[11.0,22.0]),
            ('ATN(0,LabValues[LabIndex])',[12,0],[11.0,22.0]),
        )
        for instruction,values,stats in cases:
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    controller_fault_fallback_fixture(root,controller_tail='MOV(1,LabIndex);')
                    add_array_calculation_tags(root)
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabIndex',2)
                engine.memory.write('SpeedCommand',50)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                name = instruction.split('(',1)[0]
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,name))
                self.assertEqual(fault['handler']['routine'],'FaultHandler/Capture')
                self.assertEqual(engine.memory.read('LabValues'),[12,13])
                self.assertEqual(engine.memory.read('LabStats'),[11.0,22.0])
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                engine.step()
                self.assertEqual(engine.memory.read('LabValues'),values)
                self.assertEqual(engine.memory.read('LabStats'),stats)
                self.assertEqual(engine.memory.read('SpeedCommand'),52)
                self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_standalone_math_domain_and_overflow_keep_scan_rollback(self):
        for instruction,message in (
            ('LN(-1,LabValues[0])','LN outside the finite'),
            ('LOG(-1,LabValues[0])','LOG outside the finite'),
            ('XPY(2L,64,LabValues[0])','DINT overflow in XPY'),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root)
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('StartPB',True)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError,message):
                    engine.step()
                self.assertEqual(engine.memory.values,before)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_string_array_faults_skip_result_and_continue_the_rung(self):
        cases = (
            ('CONCAT(LabText[0],LabText[1],LabTextResults[LabIndex])','LabTextResults[1]','AbC123AbCXY'),
            ('MID(LabText[0],3,LabPositions[LabIndex],LabTextResults[1])','LabTextResults[1]','AbC'),
            ('DTOS(LabValues[LabIndex],LabTextResults[1])','LabTextResults[1]','13'),
            ('STOD(LabText[0],LabValues[LabIndex])','LabValues[1]',123),
            ('FIND(LabText[0],LabText[1],LabPositions[LabIndex],LabValues[0])','LabValues[0]',0),
            ('INSERT(LabText[0],LabText[LabIndex],1,LabTextResults[1])','LabTextResults[1]','XYAbC123AbC'),
            ('DELETE(LabText[0],LabPositions[LabIndex],1,LabTextResults[1])','LabTextResults[1]','bC123AbC'),
            ('LOWER(LabText[0],LabTextResults[LabIndex])','LabTextResults[1]','abc123abc'),
            ('UPPER(LabText[LabIndex],LabTextResults[1])','LabTextResults[1]','XY'),
            ('STOR(LabText[0],LabReals[LabIndex])','LabReals[1]',123.0),
            ('RTOS(LabReals[LabIndex],LabTextResults[1])','LabTextResults[1]','6.25'),
        )
        for instruction, target, expected in cases:
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
                    add_string_recovery_tags(root)
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabIndex',2)
                engine.memory.write('SpeedCommand',50)
                results = ('LabTextResults','LabValues','LabReals')
                saved = {name:copy.deepcopy(engine.memory.read(name)) for name in results}
                self.assertIsNone(saved['LabTextResults'][1]['DATA'][20])
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(engine.memory.read('LabIndex'),2)

                engine.memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                name = instruction.split('(',1)[0]
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,name))
                self.assertEqual(engine.memory.read('LabIndex'),1)
                self.assertEqual(engine.memory.read('SpeedCommand'),51)
                for result in results:
                    self.assertEqual(engine.memory.read(result),saved[result])

                engine.step()
                if isinstance(expected,str):
                    self.assertEqual(engine.memory.string(target),expected)
                    data = engine.memory.read(target)['DATA']
                    self.assertEqual(data[len(expected):],saved['LabTextResults'][1]['DATA'][len(expected):])
                else:
                    self.assertEqual(engine.memory.read(target),expected)
                    self.assertEqual(engine.memory.read('LabTextResults'),saved['LabTextResults'])
                self.assertEqual(engine.memory.read('LabTextResults[0]'),saved['LabTextResults'][0])
                self.assertEqual(engine.memory.read('SpeedCommand'),52)
                self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_string_operand_and_capacity_errors_keep_scan_rollback(self):
        for instruction, updates, message in (
            ('INSERT(LabText[0],LabText[1],LabPositions[0],LabTextResults[0])',
             {'LabPositions[0]':80}, '(?i)active string boundary'),
            ('STOR(LabText[1],LabReals[0])',{},'(?i)decimal|digit'),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
                    add_string_recovery_tags(root)
                    set_fault_instruction(root,instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('StartPB',True)
                for ref,value in updates.items():
                    engine.memory.write(ref,value)
                before = copy.deepcopy(engine.memory.values)
                with self.assertRaisesRegex(ModelError,message):
                    engine.step()
                self.assertEqual(engine.memory.values,before)
                self.assertEqual(engine.scan_count,0)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_ladder_string_fault_diagnostics_preserve_result(self):
        from test_string_operations import string_data

        cases = (
            ('MID(LabText[0],3,1,LabTextResults[0])', 'LabText[0].LEN', 83, 51),
            ('FIND(LabText[0],LabText[1],1,LabValues[0])', 'LabText[1].LEN', 83, 51),
            ('INSERT(LabText[0],LabText[1],1,LabTextResults[0])', 'LabText[1].LEN', 83, 51),
            ('DELETE(LabText[0],1,1,LabTextResults[0])', 'LabText[0].LEN', 83, 51),
            ('LOWER(LabText[0],LabTextResults[0])', 'LabText[0].LEN', 83, 51),
            ('UPPER(LabText[0],LabTextResults[0])', 'LabText[0].LEN', 83, 51),
            ('STOD(LabText[0],LabValues[0])', 'LabText[0].LEN', 83, 51),
            ('STOR(LabText[0],LabReals[0])', 'LabText[0].LEN', 83, 51),
            ('MID(LabText[0],4,1,ShortText)', 'LabText[0]', 'abcdef', 52),
            ('DELETE(LabText[0],1,1,ShortText)', 'LabText[0]', 'abcdef', 52),
            ('LOWER(LabText[0],ShortText)', 'LabText[0]', 'ABCDEF', 52),
            ('UPPER(LabText[0],ShortText)', 'LabText[0]', 'abcdef', 52),
            ('DTOS(LabValues[0],ShortText)', 'LabValues[0]', 123456, 52),
            ('RTOS(LabReals[0],ShortText)', 'LabReals[0]', 12.25, 52),
            ('STOD(LabText[0],LabValues[0])', 'LabText[0]', '-2147483649', 53),
            ('STOD(LabText[0],LabValues[0])', 'LabText[0]', '9' * 42, 53),
            ('STOD(LabText[0],SmallNumber)', 'LabText[0]', '128.5', 53),
            ('STOR(LabText[0],LabReals[0])', 'LabText[0]', '9' * 42, 53),
            ('FIND(LabText[0],LabText[1],LabPositions[0],LabValues[0])', 'LabPositions[0]', 0, 56),
            ('FIND(LabText[0],LabText[1],16#FFFF FFFF,LabValues[0])', 'LabText[0]', 'abc', 56),
            ('FIND(LabText[0],LabText[1],1,LabValues[0])', 'LabText[0]', '', 56),
            ('INSERT(LabText[0],LabText[1],LabPositions[0],LabTextResults[0])', 'LabPositions[0]', 83, 56),
            ('MID(LabText[0],LabPositions[0],1,LabTextResults[0])', 'LabPositions[0]', -1, 56),
            ('MID(LabText[0],3,LabPositions[0],LabTextResults[0])', 'LabPositions[0]', 9, 56),
            ('DELETE(LabText[0],LabPositions[0],1,LabTextResults[0])', 'LabPositions[0]', -1, 56),
            ('DELETE(LabText[0],LabPositions[0],1,LabTextResults[0])', 'LabPositions[0]', 0, 56),
            ('DELETE(LabText[0],16#0000 0000,1,LabTextResults[0])', 'LabText[0]', 'abc', 56),
            ('DELETE(LabText[0],LabPositions[0],1,LabTextResults[0])', 'LabPositions[0]', 10, 56),
        )
        for instruction, operand, value, code in cases:
            with self.subTest(instruction=instruction, operand=operand, code=code):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root, fault_code=code,
                                         main_tail='GSV(Program,THIS,MinorFaultRecord,FaultWords[0])'
                                                   'XIC(S:MINOR)OTE(MotorRunning);')
                    add_string_recovery_tags(root)
                    types = root.find('Controller/DataTypes')
                    if types is None:
                        types = ET.SubElement(root.find('Controller'), 'DataTypes')
                    dtype = ET.SubElement(types, 'DataType', Name='STRING_3', Family='StringFamily', Class='User')
                    members = ET.SubElement(dtype, 'Members')
                    ET.SubElement(members, 'Member', Name='LEN', DataType='DINT', Dimension='0')
                    ET.SubElement(members, 'Member', Name='DATA', DataType='SINT', Dimension='3')
                    tag = ET.SubElement(root.find('Controller/Tags'), 'Tag', Name='ShortText',
                                        DataType='STRING_3', TagType='Base')
                    string_data(ET.SubElement(tag, 'Data', Format='Decorated'), 'old', 3, 'STRING_3')
                    small = ET.SubElement(root.find('Controller/Tags'), 'Tag', Name='SmallNumber',
                                          DataType='SINT', TagType='Base')
                    ET.SubElement(ET.SubElement(small, 'Data', Format='Decorated'), 'DataValue',
                                  DataType='SINT', Value='17')
                    set_fault_instruction(root, instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                engine.memory.write(operand, value)
                engine.step()
                self.assertEqual(engine.fault, '')
                engine.memory.write('StartPB', True)
                before = copy.deepcopy(engine.memory.values)
                name = instruction.split('(', 1)[0]
                result = instruction.rsplit(',', 1)[1][:-1]
                expected = 0 if name == 'STOD' else copy.deepcopy(engine.memory.read(result))
                engine.step()
                self.assertEqual(engine.memory.read(result), expected)
                self.assertEqual(engine.memory.read('SpeedCommand'), before['speedcommand'] + 1)
                self.assertEqual(engine.memory.read('FaultWords[2]'), (code << 16) | 4)
                self.assertTrue(engine.memory.read('MotorRunning'))
                self.assertEqual(engine.scan_count, 2)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_string_fault_diagnostics_exclude_unqualified_inputs(self):
        for instruction, operand, value, message in (
            ('CONCAT(LabText[0],LabText[1],LabTextResults[0])', 'LabText[0].LEN', None, 'unknown or outside'),
            ('CONCAT(LabText[0],LabText[1],LabTextResults[0])', 'LabText[0].LEN', -1, 'unknown or outside'),
            ('MOV(LabText[0],LabTextResults[0])', 'LabText[0].LEN', 83, 'exceeds DATA capacity'),
            ('STOR(LabText[0],LabReals[0])', 'LabText[0]', '99.3.9', 'malformed decimal'),
            ('FIND(LabText[0],LabText[1],1,LabValues[0])', 'LabText[1]', '', 'nonempty'),
            ('INSERT(LabText[0],LabText[1],LabPositions[0],LabTextResults[0])',
             'LabPositions[0]', 11, 'modeled active string boundary'),
            ('MID(LabText[0],LabPositions[0],1,LabTextResults[0])', 'LabPositions[0]', None, 'unknown'),
        ):
            with self.subTest(instruction=instruction, operand=operand, value=value):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root)
                    add_string_recovery_tags(root)
                    set_fault_instruction(root, instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers, [])
                if value is None:
                    key, parts, _ = engine.memory.resolve(operand)
                    engine.memory.store(key, parts, value)
                else:
                    engine.memory.write(operand, value)
                engine.memory.write('StartPB', True)
                with self.assertRaisesRegex(ModelError, f'(?i){message}'):
                    engine.step()
                self.assertNotIn('Type 4 Code', engine.fault)

    def test_gsv_array_fault_preserves_the_complete_clock_window(self):
        from test_gsv_wall_clock import FIELDS, MICROSECONDS

        def configure(root):
            controller_fault_fallback_fixture(root,controller_tail='CLR(LabIndex);')
            add_system_value_recovery_tags(root)
            set_fault_instruction(root,'GSV(WallClockTime,,DateTime,LabClockWords[LabIndex])')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabIndex',9)
        engine.memory.write('SpeedCommand',50)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(engine.memory.read('LabIndex'),9)
        engine.memory.write('StartPB',True)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'GSV'))
        self.assertEqual(fault['handler']['routine'],'FaultHandler/Capture')
        self.assertEqual(engine.memory.read('LabClockWords'),[77]*9)
        self.assertEqual(engine.memory.read('SpeedCommand'),51)

        with patch('logixlab.wall_clock.time.time_ns',return_value=MICROSECONDS*1000):
            engine.step()
        self.assertEqual(engine.memory.read('LabClockWords'),[*FIELDS,77,77])
        self.assertEqual(engine.memory.read('SpeedCommand'),52)
        self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_ssv_array_fault_keeps_the_live_task_setting_until_a_later_scan(self):
        def configure(root):
            ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
            add_system_value_recovery_tags(root)
            set_fault_instruction(root,'SSV(Task,THIS,Watchdog,LabSetpoints[LabIndex])'
                                       'GSV(Task,THIS,Watchdog,LabValues[0])')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabIndex',2)
        engine.memory.write('SpeedCommand',50)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(engine.memory.read('LabIndex'),2)
        engine.memory.write('StartPB',True)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'SSV'))
        self.assertEqual(engine.memory.read('LabValues'),[500000,13])
        self.assertEqual(engine.memory.read('SpeedCommand'),51)

        engine.step()
        self.assertEqual(engine.memory.read('LabValues'),[650000,13])
        self.assertEqual(engine.memory.read('SpeedCommand'),52)
        self.assertFalse(any('recovery_source' in row for row in engine.trace))

    def test_system_value_short_window_and_invalid_setting_keep_scan_rollback(self):
        for instruction,index,message in (
            ('GSV(WallClockTime,,DateTime,LabClockWords[LabIndex])',8,'modeled array/member boundary'),
            ('SSV(Task,THIS,Watchdog,LabSetpoints[LabIndex])',0,'SSV Watchdog requires'),
        ):
            with self.subTest(instruction=instruction):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail='CLR(LabIndex);')
                    add_system_value_recovery_tags(root)
                    set_fault_instruction(root,'MOV(42,SpeedSetpoint)'+instruction)

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                engine.memory.write('LabIndex',index)
                engine.memory.write('LabSetpoints[0]',999)
                engine.memory.write('StartPB',True)
                before = copy.deepcopy(engine.memory.values)
                schedule = engine.scheduler_description()
                with self.assertRaisesRegex(ModelError,message):
                    engine.step()
                self.assertEqual(engine.memory.values,before)
                self.assertEqual(engine.scheduler_description(),schedule)
                self.assertEqual(engine.scan_count,0)
                self.assertIsNone(engine.last_cleared_program_fault)

    def test_pid_prescan_and_false_rung_skip_unused_indexed_operands(self):
        def configure(root):
            ladder_fault_fixture(root)
            add_stateful_recovery_tags(root,'PID')
            set_fault_instruction(root,'PID(Loop,LabValues[LabIndex],0,LabOutputs[LabIndex],0,0,0)')
            tags = root.find('./Controller/Tags')
            tags.find('Tag[@Name="LabIndex"]/Data/DataValue').set('Value','2')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        self.assertEqual(engine.prescan_count,1)
        engine.memory.write('Loop.EN',True)
        engine.step()
        self.assertFalse(engine.memory.read('Loop.EN'))
        self.assertEqual(engine.memory.read('LabOutputs'),[77,88])
        self.assertEqual(engine.last_timer,{})
        self.assertEqual(engine.memory.read('LabIndex'),2)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_pid_prescan_skips_saved_out_of_bounds_record_but_false_scan_faults(self):
        def configure(root):
            ladder_fault_fixture(root, main_tail='OTE(FaultWitness);', handler_tail='MOV(1,LabIndex);')
            records = add_fault_pid_array(root)
            for ctl in records.findall('./Element/Structure/DataValueMember[@Name="CTL"]'):
                ctl.set('Value', '-2147483648')
            tags = root.find('./Controller/Tags')
            tags.find('Tag[@Name="LabIndex"]/Data/DataValue').set('Value', '2')
            ET.SubElement(tags, 'Tag', Name='LoopView', DataType='PID', TagType='Alias', AliasFor='Loop[LabIndex]')
            set_fault_instruction(root, 'PID(LoopView,LabValues[0],0,LabOutputs[LabIndex],0,0,0)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        memory = engine.memory
        saved = copy.deepcopy(memory.read('Loop'))
        self.assertEqual(saved, engine.project.initial['loop'])
        self.assertFalse(memory.read('FaultWitness'))
        self.assertIsNone(engine.last_cleared_program_fault)
        self.assertEqual(engine.prescan_count, 1)

        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'], fault['code'], fault['instruction']), (4, 20, 'PID'))
        self.assertEqual(memory.read('Loop'), saved)
        self.assertEqual(memory.read('LabIndex'), 1)
        self.assertEqual(memory.read('LabOutputs'), [77, 88])
        self.assertEqual(engine.last_timer, {})

        engine.enter_run()
        self.assertTrue(memory.read('Loop[0].EN'))
        self.assertFalse(memory.read('Loop[1].EN'))
        self.assertEqual(memory.read('LabOutputs'), [77, 88])

    def test_pid_load_rejects_out_of_bounds_constant_record_subscripts(self):
        source = self.root
        for subscript in ('2', '-1', '1 + 1'):
            with self.subTest(subscript=subscript):
                self.root = copy.deepcopy(source)

                def configure(root):
                    ladder_fault_fixture(root)
                    add_fault_pid_array(root)
                    set_fault_instruction(root, f'PID(Loop[{subscript}],LabValues[0],0,LabOutputs[0],0,0,0)')

                engine = self.engine(mutate=configure)
                self.assertTrue(any('outside bounds' in blocker for blocker in engine.blockers), engine.blockers)

    def test_pid_checks_overlap_at_the_live_index(self):
        def configure(root):
            ladder_fault_fixture(root)
            add_fault_pid_array(root)
            set_fault_instruction(root,'PID(Loop[0],LabValues[0],0,Loop[LabIndex].OUT,0,0,0)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        memory = engine.memory
        memory.write('LabIndex',1)
        memory.write('StartPB',True)
        engine.step()
        self.assertEqual(memory.read('Loop[1].OUT'),57)

        memory.write('LabIndex',0)
        saved = copy.deepcopy((memory.values,engine.last_timer))
        with self.assertRaisesRegex(ModelError,'operands cannot overlap'):
            engine.step()
        self.assertEqual((memory.values,engine.last_timer),saved)
        self.assertEqual(engine.scan_count,1)
        self.assertIsNone(engine.last_cleared_program_fault)

    def test_pid_array_fault_preserves_control_record_cv_and_integral(self):
        def configure(root):
            controller_fault_fallback_fixture(root,controller_tail='CLR(LabIndex);')
            add_stateful_recovery_tags(root,'PID')
            set_fault_instruction(root,'PID(Loop,LabValues[0],0,LabOutputs[LabIndex],0,0,0)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        memory = engine.memory
        memory.write('StartPB',True)
        memory.write('SpeedCommand',50)
        engine.step()
        self.assertEqual(memory.read('LabOutputs'),[57,88])
        self.assertEqual(memory.read('Loop.DATA[0]'),19)
        saved = copy.deepcopy((memory.read('Loop'),engine.last_timer))
        memory.write('LabIndex',2)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'PID'))
        self.assertEqual(fault['handler']['routine'],'FaultHandler/Capture')
        self.assertEqual((memory.read('Loop'),engine.last_timer),saved)
        self.assertEqual(memory.read('LabOutputs'),[57,88])
        self.assertEqual(memory.read('SpeedCommand'),52)

        engine.step()
        self.assertEqual(memory.read('LabOutputs'),[76,88])
        self.assertEqual(memory.read('Loop.DATA[0]'),38)
        self.assertEqual(memory.read('SpeedCommand'),53)

    def test_digital_alarm_false_rung_fault_preserves_pending_acknowledgment(self):
        def configure(root):
            ladder_fault_fixture(root,handler_tail='MOV(1,LabIndex);')
            add_stateful_recovery_tags(root,'ALMD')
            set_fault_instruction(root,'ALMD(MotorAlarm,LabValues[LabIndex].0,0,0,0)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        memory = engine.memory
        memory.write('StartPB',True)
        for _ in range(3):
            engine.step()
        self.assertTrue(memory.read('MotorAlarm.InAlarmUnack'))
        memory.write('MotorAlarm.OperAck',True)
        memory.write('StartPB',False)
        memory.write('SpeedCommand',50)
        memory.write('LabIndex',2)
        saved = copy.deepcopy((memory.read('MotorAlarm'),engine.last_timer))
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'ALMD'))
        self.assertEqual((memory.read('MotorAlarm'),engine.last_timer),saved)
        self.assertEqual(memory.read('SpeedCommand'),50)
        self.assertFalse(next(event['out'] for row in engine.trace for event in row['events']
                              if event.get('recovered_fault')))

        engine.step()
        self.assertTrue(memory.read('MotorAlarm.Acked'))
        self.assertFalse(memory.read('MotorAlarm.OperAck'))
        self.assertTrue(memory.read('MotorAlarm.InAlarm'))
        self.assertEqual(memory.read('MotorAlarm.AlarmCount'),1)

    def test_analog_alarm_skips_sample_without_interrupting_qualification(self):
        def configure(root):
            ladder_fault_fixture(root,handler_tail='CLR(LabIndex);')
            add_stateful_recovery_tags(root,'ALMA')
            set_fault_instruction(root,'ALMA(PressureAlarm,LabValues[LabIndex],0,0,0)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        memory = engine.memory
        memory.write('LabIndex',2)
        memory.write('SpeedCommand',50)
        engine.step()
        self.assertIsNone(engine.last_cleared_program_fault)
        memory.write('LabIndex',0)
        memory.write('LabValues[0]',90)
        memory.write('StartPB',True)
        engine.step()
        self.assertFalse(memory.read('PressureAlarm.HInAlarm'))
        memory.write('LabIndex',2)
        saved = copy.deepcopy((memory.read('PressureAlarm'),engine.last_timer))
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'ALMA'))
        self.assertEqual((memory.read('PressureAlarm'),engine.last_timer),saved)
        self.assertEqual(memory.read('SpeedCommand'),52)

        engine.step()
        self.assertTrue(memory.read('PressureAlarm.HInAlarm'))
        self.assertTrue(memory.read('PressureAlarm.HHInAlarm'))
        self.assertEqual(memory.read('PressureAlarm.HAlarmCount'),1)
        self.assertEqual(memory.read('SpeedCommand'),53)

    def test_for_entry_array_fault_preserves_index_until_a_valid_scan(self):
        cases = (
            ('LoopIndex[LabIndex],0,1,1',[77,2],2),
            ('LoopIndex[0],LoopBounds[LabIndex],2,1',[3,88],1),
            ('LoopIndex[0],0,LoopBounds[LabIndex],1',[3,88],3),
            ('LoopIndex[0],0,1,LoopBounds[LabIndex]',[2,88],1),
        )
        for operands,indices,visits in cases:
            with self.subTest(operands=operands):
                self.setUp()

                def configure(root):
                    controller_fault_fallback_fixture(root,controller_tail=(
                        'MOV(LoopIndex[0],FaultWords[3])MOV(LoopIndex[1],FaultWords[4])MOV(1,LabIndex);'))
                    configure_for_recovery(root,'ADD(DisplayedPartCount,1,DisplayedPartCount);')
                    set_fault_instruction(root,f'FOR(Reporting,{operands})')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                memory = engine.memory
                memory.write('LabIndex',2)
                memory.write('SpeedCommand',50)
                engine.step()
                self.assertIsNone(engine.last_cleared_program_fault)
                self.assertEqual(memory.read('LabIndex'),2)

                memory.write('StartPB',True)
                engine.step()
                fault = engine.last_cleared_program_fault
                self.assertEqual((fault['type'],fault['code'],fault['instruction']),(4,20,'FOR'))
                self.assertEqual(fault['handler']['routine'],'FaultHandler/Capture')
                self.assertEqual(memory.read('LoopIndex'),[77,88])
                self.assertEqual(memory.read('FaultWords')[3:5],[77,88])
                self.assertEqual(memory.read('DisplayedPartCount'),0)
                self.assertEqual(memory.read('SpeedCommand'),51)
                self.assertEqual(engine.calls.stack,[])
                event = next(event for visit in engine.trace for event in visit['events'] if event['instruction']=='FOR')
                self.assertEqual(event['loop_trace'],{'visits':0,'exit':'bounds'})
                if operands.startswith('LoopIndex[LabIndex]'):
                    self.assertEqual(event['operand_samples'],[None]*5)
                else:
                    self.assertEqual(event['operand_samples'][1],{'address':'LoopIndex[0]','type':'DINT','value':77})
                    missing = operands.split(',').index('LoopBounds[LabIndex]') + 1
                    self.assertIsNone(event['operand_samples'][missing])

                engine.step()
                self.assertEqual(memory.read('LoopIndex'),indices)
                self.assertEqual(memory.read('DisplayedPartCount'),visits)
                self.assertEqual(memory.read('SpeedCommand'),52)
                self.assertEqual(engine.calls.stack,[])

    def test_for_late_operand_fault_retains_completed_body_work(self):
        cases = (
            ('LoopBounds[LabIndex],1',1,2,3,5),
            ('4,LoopBounds[LabIndex]',0,1,5,7),
        )
        for bounds,slot,stopped,finished,count in cases:
            with self.subTest(bounds=bounds):
                self.setUp()

                def configure(root):
                    ladder_fault_fixture(root,handler_tail=(
                        'MOV(LoopIndex[0],FaultWords[3])'
                        f'MOV(DisplayedPartCount,FaultWords[4])MOV({slot},LabIndex);'))
                    configure_for_recovery(root,'ADD(DisplayedPartCount,1,DisplayedPartCount);',
                                           'EQU(DisplayedPartCount,2)MOV(2,LabIndex);')
                    set_fault_instruction(root,f'FOR(Reporting,LoopIndex[0],0,{bounds})')

                engine = self.engine(mutate=configure)
                self.assertEqual(engine.blockers,[])
                memory = engine.memory
                memory.write('LabIndex',slot)
                memory.write('SpeedCommand',50)
                memory.write('StartPB',True)
                engine.step()
                self.assertEqual(engine.last_cleared_program_fault['instruction'],'FOR')
                self.assertEqual(memory.read('LoopIndex'),[stopped,88])
                self.assertEqual(memory.read('FaultWords')[3:5],[stopped,2])
                self.assertEqual(memory.read('DisplayedPartCount'),2)
                self.assertEqual(memory.read('SpeedCommand'),51)
                self.assertEqual(engine.calls.stack,[])
                event = next(event for visit in engine.trace for event in visit['events'] if event['instruction']=='FOR')
                self.assertEqual(event['loop_trace'],{'visits':2,'exit':'bounds'})
                self.assertEqual(event['operand_samples'][1],{'address':'LoopIndex[0]','type':'DINT','value':stopped})
                read_position = 3 if slot else 4
                self.assertEqual(event['operand_samples'][read_position],
                                 {'address':f'LoopBounds[{slot}]','type':'DINT','value':slot+1})

                engine.step()
                self.assertEqual(memory.read('LoopIndex'),[finished,88])
                self.assertEqual(memory.read('DisplayedPartCount'),count)
                self.assertEqual(memory.read('SpeedCommand'),52)

    def test_for_body_array_fault_is_recovered_at_the_body_instruction(self):
        def configure(root):
            ladder_fault_fixture(root,handler_tail='CLR(LabIndex);')
            configure_for_recovery(root,'MOV(LabValues[LabIndex],DisplayedPartCount)'
                                   'ADD(DisplayedPartCount,1,DisplayedPartCount);')
            set_fault_instruction(root,'FOR(Reporting,LoopIndex[0],0,0,1)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers,[])
        engine.memory.write('LabIndex',2)
        engine.memory.write('StartPB',True)
        engine.memory.write('SpeedCommand',50)
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['instruction'],fault['routine']),('MOV','MainProgram/Reporting'))
        self.assertEqual(engine.memory.read('DisplayedPartCount'),1)
        self.assertEqual(engine.memory.read('LoopIndex'),[1,88])
        self.assertEqual(engine.memory.read('SpeedCommand'),51)
        self.assertEqual(engine.calls.stack,[])

    def test_aggregate_fill_preserves_records_until_a_valid_start(self):
        from test_aggregate_fill import AggregateFillTests

        def configure(root):
            controller_fault_fallback_fixture(root)
            AggregateFillTests.fields(root)
            set_fault_instruction(root,'FLL(0,Records[LabIndex],100000)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('LabIndex',3)
        engine.memory.write('StartPB',True)
        engine.memory.write('Records[2].Count',73)
        before = copy.deepcopy(engine.memory.read('Records'))
        engine.step()
        fault = engine.last_cleared_program_fault
        self.assertEqual((fault['instruction'],fault['handler']['routine']),('FLL','FaultHandler/Capture'))
        self.assertEqual(engine.memory.read('Records'),before)
        engine.memory.write('LabIndex',2)
        engine.step()
        self.assertEqual(engine.memory.read('Records')[:2],before[:2])
        self.assertEqual(engine.memory.read('Records[2].Count'),0)
        self.assertIs(engine.last_cleared_program_fault,fault)

    def test_fill_keeps_lazy_zero_length_and_invalid_length_behavior(self):
        def configure(root):
            ladder_fault_fixture(root)
            set_fault_instruction(root,'FLL(LabValues[LabIndex],LabValues[0],SpeedCommand)')

        engine = self.engine(mutate=configure)
        self.assertEqual(engine.blockers, [])
        engine.memory.write('StartPB',True)
        engine.memory.write('LabIndex',2)
        engine.memory.write('SpeedCommand',0)
        engine.step()
        self.assertEqual(engine.memory.read('LabValues'),[12,13])
        self.assertEqual(engine.memory.read('SpeedCommand'),1)
        self.assertIsNone(engine.last_cleared_program_fault)
        engine.memory.write('SpeedCommand',-1)
        before = copy.deepcopy(engine.memory.values)
        with self.assertRaisesRegex(ModelError,'Numeric FLL length'):
            engine.step()
        self.assertEqual(engine.memory.values,before)
        self.assertEqual(engine.scan_count,1)
        self.assertIsNone(engine.last_cleared_program_fault)
