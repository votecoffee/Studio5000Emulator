"""Bounded FBD execution with typed wires, named connectors and feedback."""
import heapq
import re
from dataclasses import replace
from functools import partial
from graphlib import CycleError, TopologicalSorter
from . import alarm_operands, diagram_annotations, fbd_aois, fbd_bitwise, fbd_blocks, fbd_compare, fbd_functions, time_values
from .calls import overlaps
from .comparisons import nonfinite_float
from .integer_math import bit_pattern, bit_value
from .model import INT_BITS, ModelError, Op, coerce
from .numeric_copy import static_reference
from .numeric_storage import convert
from .real_math import real

FLOAT_TYPES = frozenset(('REAL', 'LREAL'))
NUMERIC_TYPES = FLOAT_TYPES | INT_BITS.keys()
SCALARS = NUMERIC_TYPES | time_values.TYPES | {'BOOL'}
MAX_NODES=512
MAX_WIRES=4096
MAX_SHEETS=512
CONNECTORS=('ICon','OCon')
TRANSFERS=('SBR','RET')
BLOCK_KINDS=('Block',fbd_aois.KIND)
FEEDBACK_RECEIVERS=(*BLOCK_KINDS,'Function','JSR','RET')
INSTRUCTION_KINDS=(*BLOCK_KINDS,'Function','JSR',*TRANSFERS)
WIRE_ATTRS={'FromID','FromParam','ToID','ToParam'}
ATTRS={
    'IRef':{'ID','X','Y','Operand','HideDesc'},'ORef':{'ID','X','Y','Operand','HideDesc'},
    'ICon':{'ID','X','Y','Name'},'OCon':{'ID','X','Y','Name'},
    'Block':{'ID','X','Y','Type','Operand','VisiblePins','HideDesc'},
    'Function':{'ID','X','Y','Type'},
    fbd_aois.KIND:{'ID','X','Y','Name','Operand','VisiblePins','HideDesc'},
    'JSR':{'ID','X','Y','Routine','In','Ret'},
    **dict.fromkeys(TRANSFERS,{'ID','X','Y','Routine','In','Ret'}),
    'Wire':WIRE_ATTRS,'FeedbackWire':WIRE_ATTRS}


def uint(text,label,limit=0xffffffff):
    if not isinstance(text,str) or not re.fullmatch(r'[0-9]+',text) or len(text)>10 or int(text)>limit:
        raise ModelError('FBD '+label+' must be a bounded unsigned integer')
    return int(text)


def transfer_pin(names, name, *, direction):
    matches = [candidate for candidate in names if candidate.casefold() == name.casefold()]
    if len(matches) != 1:
        raise ModelError(f'Invalid FBD {direction} pin or ambiguous parameter: {name}')
    return matches[0]


def pin_sample(dtype, value):
    exact_integer = dtype in ('LINT', 'ULINT') or dtype in time_values.TYPES
    return {'type': dtype, 'value': str(value) if exact_integer and value is not None else value}


def parse(element, definitions):
    if any(child.tag not in ('Description','FBDContent') for child in element):
        raise ModelError('Unsupported/protected FBD routine content')
    contents=element.findall('FBDContent')
    if len(contents)!=1:raise ModelError('FBD requires one unprotected FBDContent; online edit variants remain unsupported')
    content=contents[0]
    if set(content.attrib)-{'SheetSize','SheetOrientation'}:
        raise ModelError('FBD content attributes/online edits remain unsupported')
    if not 0<len(content)<=MAX_SHEETS or any(sheet.tag!='Sheet' for sheet in content):
        raise ModelError('FBD requires Sheet elements within the routine sheet limit')
    sheets=[];node_count=wire_count=note_count=0
    for worksheet in content:
        sheet=parse_sheet(worksheet, definitions)
        sheets.append(sheet)
        node_count+=len(sheet['nodes']);wire_count+=len(sheet['wires'])+len(sheet.get('attachments', ()))
        note_count+=len(sheet.get('notes', ()))
        if node_count+note_count>MAX_NODES or wire_count>MAX_WIRES:
            raise ModelError('FBD routine node/wire limits exceeded')
    if len({sheet['number'] for sheet in sheets})!=len(sheets):
        raise ModelError('Duplicate FBD sheet number')
    if not node_count:raise ModelError('FBD empty routine')
    # Drawing IDs are local to their sheet. Preserve IDs where possible for trace consumers.
    next_id=max(node['id'] for sheet in sheets for items in (sheet['nodes'], sheet.get('notes', ()))
                for node in items)+1
    nodes={};wires=[]
    for sheet in sheets:
        ids={}
        for node in sheet['nodes']:
            original=node['id']
            ident=next_id if original in nodes else original
            if ident==next_id:next_id+=1
            ids[original]=node['id']=ident
            nodes[ident]=node
        for wire in sheet['wires']:
            wire['source']=ids[wire['source']]
            wire['target']=ids[wire['target']]
        for attachment in sheet.get('attachments', ()):
            attachment['target'] = ids[attachment['target']]
        wires.extend(sheet['wires'])
    graph=dict(number=sheets[0]['number'])
    transfers={}
    for ident,node in nodes.items():
        kind=node['kind']
        if kind not in TRANSFERS:continue
        if kind in transfers:raise ModelError('Only one FBD '+kind+' is permitted per routine')
        if node.get('routine') and node['routine'].casefold()!=element.get('Name','').casefold():
            raise ModelError('FBD '+kind+' Routine must name its containing routine')
        transfers[kind]=ident
    if transfers:graph['transfers']=transfers
    if len(sheets)>1 or any(node['kind'] in CONNECTORS for node in nodes.values()):
        graph['sheets']=sheets
        nodes,wires=resolve_connectors(nodes,wires)
    else:
        graph.update((key, sheets[0][key]) for key in ('notes', 'attachments') if key in sheets[0])
    graph.update(nodes=list(nodes.values()),wires=wires,order=execution_order(nodes,wires))
    return graph


def parse_sheet(sheet, definitions):
    if set(sheet.attrib)-{'Number'}:raise ModelError('Unsupported FBD Sheet attribute')
    number=uint(sheet.get('Number'),'sheet number');nodes={};wires=[]
    notes, attachments = {}, []
    if len(sheet)>MAX_NODES+MAX_WIRES+1:raise ModelError('FBD sheet size limit exceeded')
    for child in sheet:
        kind=child.tag
        if kind=='Description':continue
        if kind == 'TextBox':
            note = diagram_annotations.text_box(child, uint, 'FBD', coordinate_limit=10000)
            ident = uint(child.get('ID'), 'TextBox ID')
            if ident in nodes or ident in notes:
                raise ModelError('Duplicate FBD element ID')
            notes[ident] = dict(id=ident, **note)
            continue
        if kind == 'Attachment':
            attachments.append(diagram_annotations.attachment(child, uint, 'FBD'))
            continue
        if kind not in ATTRS:raise ModelError('Unsupported FBD element '+kind)
        if set(child.attrib)-ATTRS[kind] or (kind not in BLOCK_KINDS and len(child)) or (child.text or '').strip():
            raise ModelError('Unsupported FBD '+kind+' attributes/content')
        if kind in ('Wire','FeedbackWire'):
            wire=dict(source=uint(child.get('FromID'),'FromID'),source_pin=child.get('FromParam',''),
                      target=uint(child.get('ToID'),'ToID'),target_pin=child.get('ToParam',''))
            if kind=='FeedbackWire':wire['feedback']=True
            wires.append(wire)
            continue
        ident=uint(child.get('ID'),'element ID')
        if ident in nodes or ident in notes:raise ModelError('Duplicate FBD element ID')
        node=dict(id=ident,kind=kind)
        if kind in CONNECTORS:
            name=child.get('Name','').strip()
            if not name:raise ModelError('FBD connector name is required')
            node['name']=name
        elif kind=='JSR':
            routine=child.get('Routine','').strip()
            if not re.fullmatch(r'[A-Za-z_]\w*',routine):raise ModelError('Invalid FBD JSR routine name')
            node.update(type='JSR',operand=routine,inputs=child.get('In','').split(),returns=child.get('Ret','').split())
        elif kind in TRANSFERS:
            inputs=child.get('In','').split()
            returns=child.get('Ret','').split()
            if inputs and returns:raise ModelError('Ambiguous FBD '+kind+' parameter attributes')
            node.update(type=kind,parameters=inputs or returns)
            if child.get('Routine','').strip():node['routine']=child.get('Routine').strip()
        elif kind=='Function':
            name=child.get('Type','')
            if name not in fbd_functions.INPUTS:raise ModelError('Unsupported FBD function '+name)
            node['type']=name
        else:
            operand=child.get('Operand','').strip()
            if not operand:raise ModelError('FBD operand is required')
            node['operand']=operand
        node.update(x=uint(child.get('X','0'),'X',10000),y=uint(child.get('Y','0'),'Y',10000))
        if kind=='Block':
            name=child.get('Type','')
            if name not in fbd_blocks.TYPES:raise ModelError('Unsupported FBD block '+name)
            node['type']=name
            arrays = block_arrays(child, name)
            if arrays:
                node['arrays'] = arrays
            schema=fbd_blocks.PINS[fbd_blocks.TYPES[name]]
            if any(pin not in schema for pin in child.get('VisiblePins','').split()):
                raise ModelError('Unknown FBD visible pin')
        elif kind == fbd_aois.KIND:
            fbd_aois.parse(child, node, definitions)
        nodes[ident]=node
    if len(nodes)+len(notes)>MAX_NODES or len(wires)+len(attachments)>MAX_WIRES:
        raise ModelError('FBD sheet node/wire limits exceeded')
    for source, target in attachments:
        if source not in notes or target not in nodes:
            raise ModelError('FBD attachment requires a text box and a drawing element on the same sheet')
    incoming=set();outgoing=set()
    for wire in wires:
        source,target=nodes.get(wire['source']),nodes.get(wire['target'])
        if source is None or target is None:raise ModelError('FBD wire references a missing element on its sheet')
        if source['kind'] == 'RET' or target['kind'] == 'SBR':
            raise ModelError('FBD routine boundaries allow wires out of SBR and into RET')
        if source['kind'] in ('ORef','OCon') or target['kind'] in ('IRef','ICon'):
            raise ModelError('Invalid FBD wire direction')
        if wire.get('feedback') and (source['kind'] not in (*BLOCK_KINDS,'ICon')
                                     or target['kind'] not in FEEDBACK_RECEIVERS):
            raise ModelError('FBD feedback requires a block output and a block, function, JSR or RET input')
        if wire['source']==wire['target']:wire['feedback']=True
        if source['kind'] in ('IRef','ICon') and not wire['source_pin']:wire['source_pin']='In'
        if target['kind'] in ('ORef','OCon') and not wire['target_pin']:wire['target_pin']='Out'
        if source['kind'] == fbd_aois.KIND:
            source_pins = source['outputs']
            wire['source_pin'] = fbd_aois.pin_name(source, wire['source_pin'], 'outputs')
        elif source['kind']=='Function':
            output=fbd_functions.output_pin(source['type'])
            source_pins=(output,)
            if not wire['source_pin']:wire['source_pin']=output
        elif source['kind'] in ('JSR','SBR'):
            source_pins=source['returns'] if source['kind']=='JSR' else source['parameters']
            wire['source_pin']=transfer_pin(source_pins,wire['source_pin'],direction='source')
        else:
            source_pins=('In',) if source['kind'] in ('IRef','ICon') else fbd_blocks.OUTPUTS[fbd_blocks.TYPES[source['type']]]
        if wire['source_pin'] not in source_pins:raise ModelError('Invalid FBD source pin')
        if target['kind'] in ('ORef','OCon'):target_pins=('Out',)
        elif target['kind'] in ('JSR','RET'):
            if target['kind']=='JSR' and wire['target_pin']=='EnableIn':
                target_pins=('EnableIn',)
            else:
                target_pins=target['inputs'] if target['kind']=='JSR' else target['parameters']
                wire['target_pin']=transfer_pin(target_pins,wire['target_pin'],direction='destination')
        elif target['kind'] == fbd_aois.KIND:
            target_pins = target['inputs']
            wire['target_pin'] = fbd_aois.pin_name(target, wire['target_pin'], 'inputs')
        elif target['kind']=='Function':
            target_pins=fbd_functions.INPUTS[target['type']]
            if len(target_pins)==1 and not wire['target_pin']:wire['target_pin']=target_pins[0]
        else:
            dtype=fbd_blocks.TYPES[target['type']]
            target_pins=set(fbd_blocks.SCHEMAS[dtype])-set(fbd_blocks.OUTPUTS[dtype])
        if wire['target_pin'] not in target_pins:raise ModelError('Invalid FBD destination pin')
        pin=(wire['target'],wire['target_pin'])
        if pin in incoming:raise ModelError('Multiple FBD wires drive one input')
        incoming.add(pin);outgoing.add((wire['source'],wire['source_pin']))
    for ident,node in nodes.items():
        if node['kind'] in ('ORef','OCon') and (ident,'Out') not in incoming:
            raise ModelError('FBD '+node['kind']+' requires one incoming wire')
        if node['kind']=='ICon' and (ident,'In') not in outgoing:
            raise ModelError('FBD ICon requires an outgoing wire')
        if node['kind'] == fbd_aois.KIND:
            for pin in node['required_pins']:
                wired = incoming if pin in node['inputs'] else outgoing
                if (ident,pin) not in wired:
                    raise ModelError('FBD AOI required pin is unwired: '+pin)
        elif node['kind']=='Function':
            if (ident,fbd_functions.output_pin(node['type'])) not in outgoing or any(
                    (ident,pin) not in incoming for pin in fbd_functions.INPUTS[node['type']]):
                raise ModelError('FBD '+node['type']+' requires all input and output pins wired')
    result=dict(number=number,nodes=list(nodes.values()),wires=wires)
    if notes:
        result['notes'] = list(notes.values())
    if attachments:
        result['attachments'] = [dict(source=source, target=target) for source, target in attachments]
    description=sheet.findtext('Description','').strip()
    if description:result['description']=description
    return result


def block_arrays(element, instruction):
    required, optional = fbd_blocks.ARRAY_OPERANDS.get(instruction, ((), ()))
    params = required + optional
    bindings = {}
    for child in element:
        if child.tag != 'Array' or set(child.attrib) != {'Name', 'Operand'} or len(child):
            raise ModelError('Unsupported FBD Block array content')
        if (child.text or '').strip() or (child.tail or '').strip():
            raise ModelError('Unexpected text in FBD Block array content')
        name = child.attrib['Name']
        operand = child.attrib['Operand'].strip()
        if name not in params or name in bindings or not operand:
            raise ModelError('Invalid or duplicate FBD '+instruction+' array binding: '+name)
        bindings[name] = operand
    missing = [param for param in required if param not in bindings]
    if missing:
        raise ModelError('FBD '+instruction+' requires '+', '.join(missing))
    if any(param in bindings for param in optional) and not all(param in bindings for param in optional):
        raise ModelError('FBD '+instruction+' requires the complete optional array group: '+', '.join(optional))
    return bindings


def resolve_connectors(nodes,wires):
    drivers={wire['target']:wire for wire in wires if nodes[wire['target']]['kind']=='OCon'}
    producers={}
    consumers=set()
    for ident,node in nodes.items():
        if node['kind']=='OCon':
            name=node['name'].casefold()
            if name in producers:raise ModelError('Duplicate FBD OCon name: '+node['name'])
            producers[name]=drivers[ident]
        elif node['kind']=='ICon':
            consumers.add(node['name'].casefold())
    if producers.keys()!=consumers:
        names=', '.join(sorted(producers.keys() ^ consumers))
        raise ModelError('Unmatched FBD connector names: '+names)
    resolved={}
    for name in producers:
        current=name
        pending=set()
        while current not in resolved:
            if current in pending:raise ModelError('Cyclic FBD connector path: '+current)
            pending.add(current)
            wire=producers[current]
            source=nodes[wire['source']]
            if source['kind']!='ICon':
                resolved[current]=(wire['source'],wire['source_pin'])
                break
            current=source['name'].casefold()
        for link in pending:
            resolved[link]=resolved[current]
    for node in nodes.values():
        if node['kind']=='ICon':
            node['signal_source']=resolved[node['name'].casefold()][0]
    executable={ident:node for ident,node in nodes.items() if node['kind'] not in CONNECTORS}
    signal_wires=[]
    for wire in wires:
        if nodes[wire['target']]['kind']=='OCon':continue
        source=nodes[wire['source']]
        if source['kind']=='ICon':
            ident,pin=resolved[source['name'].casefold()]
            if ident==wire['target']:wire['feedback']=True
            wire=dict(wire,source=ident,source_pin=pin)
        signal_wires.append(wire)
    return executable,signal_wires


def execution_order(nodes,wires):
    dependencies={ident:set() for ident,node in nodes.items() if node['kind'] not in TRANSFERS}
    flow={}
    delayed = TopologicalSorter()
    for wire in wires:
        source,target=wire['source'],wire['target']
        feedback=wire.get('feedback',False)
        if feedback and (nodes[source]['kind'] not in BLOCK_KINDS
                         or nodes[target]['kind'] not in FEEDBACK_RECEIVERS):
            raise ModelError('FBD feedback requires a backed block output, including through named connectors')
        if nodes[source]['kind'] in BLOCK_KINDS and nodes[target]['kind'] in FEEDBACK_RECEIVERS:
            if flow.setdefault((source,target),feedback)!=feedback:
                raise ModelError('FBD wires in the same direction between two blocks must use consistent feedback')
        if feedback:
            # A single block may feed itself with its previous output.
            if source != target:
                delayed.add(target, source)
        elif nodes[source]['kind']!='SBR' and nodes[target]['kind']!='RET':
            dependencies[target].add(source)
    try:
        delayed.prepare()
    except CycleError as error:
        path = ' -> '.join(str(ident) for ident in error.args[1])
        raise ModelError(f'FBD feedback loop marks every wire Assume Data Available ({path})') from error
    # Stable ID tie ordering is a software policy, not a native execution-order claim.
    followers={ident:[] for ident in dependencies};degree={ident:len(deps) for ident,deps in dependencies.items()}
    for ident,deps in dependencies.items():
        for source in deps:followers[source].append(ident)
    ready=[i for i,n in degree.items() if not n];heapq.heapify(ready);order=[]
    while ready:
        ident=heapq.heappop(ready);order.append(ident)
        for target in followers[ident]:
            degree[target]-=1
            if not degree[target]:heapq.heappush(ready,target)
    if len(order)!=len(dependencies):raise ModelError('Cyclic FBD wires require feedback to break the dependency cycle')
    return order


def jump(node):
    inputs=node['inputs']
    return Op('JSR',[node['operand'],str(len(inputs)),*inputs,*node['returns']])


def wire_sample(wire, current, prior):
    samples = prior if wire.get('feedback') else current
    return samples[wire['source'], wire['source_pin']]


class FunctionBlocks:
    def __init__(self,engine):
        self.engine=engine
        self.memory=engine.memory
        self.function_types={}
        self.input_constants={}
        self.wire_conversions={}
        self.indexed_outputs=set()
        self.inout_writes={}

    def validate(self,routine,scope,*,aoi_stack=()):
        from .integer_math import CONTROLLERS
        if self.engine.project.version!='35' or self.engine.project.processor.upper() not in CONTROLLERS:
            raise ModelError('FBD requires the v35 ControlLogix 5580 software profile')
        graph=routine.diagram
        if not graph:raise ModelError('Missing FBD graph')
        types={};readers=[];writers=[];records=[];callees=[];inouts=[];functions={};constants={}
        output_refs, indexed_output_bases = [], []
        alarm_outputs = set()
        fixed_inouts, indexed_inouts = {}, {}
        drivers = {(wire['target'],wire['target_pin']):wire for wire in graph['wires']}
        sources = {(wire['source'],wire['source_pin']) for wire in graph['wires']}
        for node in graph['nodes']:
            kind=node['kind']
            ident=node['id']
            if aoi_stack and (kind in TRANSFERS or kind == 'JSR'):
                raise ModelError('JSR/SBR/RET within an AOI is unsupported')
            if kind in TRANSFERS:
                self.engine.calls.validate_operands(Op(kind,node['parameters']),scope,kind='FBD')
                types[ident] = {}
                for ref in node['parameters']:
                    if kind=='SBR' and (ident,ref) in sources:
                        types[ident][ref] = self.transfer_operand(ref, scope).dtype
                    elif kind=='RET' and (ident,ref) in drivers:
                        operand = self.transfer_operand(ref,scope,writable=True)
                        types[ident][ref] = operand.dtype
                        writers.append(operand)
                continue
            if kind=='Function':
                functions[node['id']]=node['type']
                continue
            ref=node['operand']
            if kind=='Block':
                fbd_blocks.validate(self.engine,node,scope)
                arrays = node.get('arrays', {})
                backing_refs = (ref, arrays['StorageArray']) if 'StorageArray' in arrays else (ref,)
                for backing_ref in backing_refs:
                    value=self.operand(backing_ref,scope,writable=True)
                    if any(overlaps(value,other) for other in records):
                        raise ModelError('Overlapping FBD backing records or storage arrays remain unsupported')
                    records.append(value)
                readers.extend(self.operand(operand,scope)
                               for param,operand in arrays.items() if param != 'StorageArray')
                dtype=fbd_blocks.TYPES[node['type']]
                types[node['id']]=fbd_blocks.PINS[dtype]
            elif kind == fbd_aois.KIND:
                if not static_reference(self.memory, ref, scope, follow_aliases=True, follow_bindings=True):
                    raise ModelError('FBD AOI requires a fixed backing address: ' + ref)
                value = self.engine.calls.operand(ref, scope, writable=True)
                if any(overlaps(value, other) for other in records):
                    raise ModelError('Overlapping FBD backing records or storage arrays remain unsupported')
                records.append(value)
                read, written, indexed = fbd_aois.validate(self.engine, node, scope, aoi_stack)
                readers.extend(read)
                inouts.extend(written.values())
                if written:
                    fixed_inouts[ident] = tuple(written)
                if indexed:
                    indexed_inouts[ident] = indexed
                types[node['id']] = node['inputs'] | node['outputs']
            elif kind=='JSR':
                key,_,_=self.engine.calls.call_spec(jump(node),scope)
                callees.append(key)
                pins = {'EnableIn':'BOOL'} if (ident,'EnableIn') in drivers else {}
                for parameter in node['inputs']:
                    if parameter!='EnableIn' and (ident,parameter) in drivers:
                        operand = self.transfer_operand(parameter,scope,writable=True)
                        pins[parameter] = operand.dtype
                        writers.append(operand)
                for parameter in node['returns']:
                    if (ident,parameter) in sources:
                        if parameter.casefold() in {pin.casefold() for pin in pins}:
                            raise ModelError('FBD JSR input and output pin names must be distinct')
                        pins[parameter] = self.transfer_operand(parameter, scope, writable=True).dtype
                types[ident]=pins
            else:
                if alarm_operands.is_operand(ref):
                    if kind == 'IRef':
                        dtype, _ = alarm_operands.read(self.engine, ref, scope, type_only=True)
                        if dtype not in SCALARS:
                            raise ModelError(f'FBD alarm IRef does not support {dtype} operands')
                        types[ident] = {'In': dtype}
                    else:
                        identity, _, field, dtype = alarm_operands.destination(self.engine, ref, scope)
                        target = identity, field
                        if target in alarm_outputs:
                            raise ModelError('FBD ORef overlap at ' + ref)
                        alarm_outputs.add(target)
                        types[ident] = {'Out': dtype}
                    continue
                value = self.reference_operand(ref, scope, writable=kind == 'ORef')
                types[node['id']]={('In' if kind=='IRef' else 'Out'):value.dtype}
                if kind == 'ORef':
                    output_refs.append(value)
                    if value.deferred_overlap:
                        indexed_output_bases.append(self.operand(ref.split('[', 1)[0].removesuffix('.'), scope))
                if value.key is None:constants[node['id']]=value.immediate
        # IRefs latch before graph writes. Array and AOI bindings read live data.
        live_refs = readers + records
        conflict_message = 'FBD ORef overlap with another output, backing record, array or routine parameter'
        # Indexed transfers claim actual cells against other transfers at runtime.
        # Reserve their tags against graph references that execute at other phases.
        transfer_regions = [replace(writer, parts=[]) if writer.deferred_overlap else writer
                            for writer in writers]
        for i, (writer, region) in enumerate(zip(writers, transfer_regions)):
            if (any(overlaps(region, other) for other in live_refs)
                    or any(overlaps(writer, other) for other in writers[:i])):
                raise ModelError(conflict_message)
        indexed_bases = [base for bindings in indexed_inouts.values() for base in bindings.values()]
        # A deferred subscript can select any cell under its fixed base.
        if any(overlaps(base, other) for base in indexed_output_bases for other in live_refs):
            raise ModelError(conflict_message)
        for i, value in enumerate(output_refs):
            if any(overlaps(value, other) for other in live_refs + writers + output_refs[:i]):
                raise ModelError(conflict_message)
        for value in readers:
            if any(overlaps(value, other) for other in records):
                raise ModelError('FBD array or AOI binding overlaps a backing record or storage array')
        graph_refs = live_refs + writers + output_refs
        for i, value in enumerate(inouts):
            if any(overlaps(value, other) for other in graph_refs + inouts[:i]):
                raise ModelError('FBD AOI InOut has an overlapping graph reference')
        for value in indexed_bases:
            if any(overlaps(value, other) for other in live_refs):
                raise ModelError('FBD AOI InOut has an overlapping graph reference')
        signatures = {}
        for ident in graph['order']:
            name = functions.get(ident)
            if name is None:
                continue
            pins = fbd_functions.INPUTS[name]
            inputs = {}
            for pin in pins:
                wire = drivers[ident,pin]
                inputs[pin] = types[wire['source']][wire['source_pin']]
            operand_type, result_type = fbd_functions.types(name, inputs.values())
            signatures[ident] = (operand_type, result_type, inputs)
            types[ident] = inputs | {fbd_functions.output_pin(name):result_type}
        nodes = {node['id']: node for node in graph['nodes']}
        conversions = {}
        for wire in graph['wires']:
            source, target = wire['source'], wire['target']
            source_type = types[source][wire['source_pin']]
            dest_type = types[target][wire['target_pin']]
            if source_type == dest_type and source_type in SCALARS:
                continue
            source_kind, target_kind = nodes[source]['kind'], nodes[target]['kind']
            pair = (source_type, dest_type)
            temporal_move = time_values.move_allowed(*pair) and (
                target_kind in (fbd_aois.KIND, 'JSR', 'RET')
                or target_kind == 'ORef' and source_kind in ('IRef', fbd_aois.KIND, 'SBR', 'JSR')
            )
            numeric_conversion = (target_kind in (*BLOCK_KINDS, 'ORef', 'JSR', 'RET')
                                  and set(pair) <= NUMERIC_TYPES)
            if not (temporal_move or numeric_conversion):
                raise ModelError('FBD wires require matching scalar types outside supported wire conversions')
            logical_input = target_kind == 'Block' and nodes[target]['type'] in fbd_bitwise.INSTRUCTIONS
            conversions[target, wire['target_pin']] = (*pair, logical_input)
        self.function_types[routine.key]=signatures
        self.input_constants[routine.key]=constants
        self.wire_conversions[routine.key] = conversions
        # Compare resolved InOut writes across calls and with ORefs at publication.
        inout_writes = {
            ident: tuple(bindings) for ident, bindings in indexed_inouts.items()
        } if len(indexed_bases) > 1 or output_refs or fixed_inouts or writers else {}
        if indexed_output_bases or indexed_bases or any(writer.deferred_overlap for writer in writers):
            for ident, pins in fixed_inouts.items():
                inout_writes[ident] = inout_writes.get(ident, ()) + pins
        self.inout_writes[routine.key] = inout_writes
        if indexed_output_bases:
            self.indexed_outputs.add(routine.key)
        else:
            self.indexed_outputs.discard(routine.key)
        return callees

    def reference_operand(self, ref, scope, *, writable):
        fixed = static_reference(self.memory, ref, scope, follow_aliases=True, follow_bindings=True)
        base, bracket, _ = ref.partition('[')
        indexed = (not fixed and bracket
                   and static_reference(self.memory, base.removesuffix('.'), scope,
                                        follow_aliases=True, follow_bindings=True))
        if indexed:
            # Check types and shape now. Read the index when sampling or publishing.
            structural, constants = self.memory.structural, self.memory.structural_constant_indices
            self.memory.structural = self.memory.structural_constant_indices = True
            try:
                value = self.engine.calls.operand(ref, scope, writable=writable, indirect=True)
            finally:
                self.memory.structural, self.memory.structural_constant_indices = structural, constants
        else:
            value = self.operand(ref, scope, writable=writable)
            if value.key is not None and not fixed:
                raise ModelError('FBD references require supported scalar tags with static indices')
        if value.dtype not in SCALARS or value.dims:
            raise ModelError('FBD references require a supported scalar tag or literal')
        return value

    def transfer_operand(self, ref, scope, *, writable=False):
        if static_reference(self.memory, ref, scope, follow_aliases=True):
            operand = self.operand(ref, scope, writable=writable)
        else:
            structural, constants = self.memory.structural, self.memory.structural_constant_indices
            self.memory.structural = self.memory.structural_constant_indices = True
            try:
                operand = self.engine.calls.operand(ref, scope, writable=writable, indirect=True)
            finally:
                self.memory.structural, self.memory.structural_constant_indices = structural, constants
        if operand.key is None or operand.dtype not in SCALARS or operand.dims:
            raise ModelError('FBD wired parameters require supported scalar tags')
        return operand

    def operand(self, ref, scope, *, writable=False):
        value = self.engine.calls.operand(ref, scope, writable=writable, fbd_reference=True)
        if (scope in self.memory.frames and value.key is not None
                and not static_reference(self.memory, ref, scope, follow_aliases=True, follow_bindings=True)):
            raise ModelError('FBD logic within an AOI requires a fixed address: ' + ref)
        return value

    def raw(self,ref,scope):
        key,parts,_=self.memory.resolve(ref,scope);value=self.memory.at(key, (), mutable=False)
        for part in parts:
            if value is None:return None
            value=bool((value>>part[1])&1) if isinstance(part,tuple) else value[part]
        return value

    def prescan(self,routine,scope,depth):
        for node in routine.diagram['nodes']:
            self.charge()
            if node['kind']=='Block':fbd_blocks.prescan(self.engine,node,scope)
            elif node['kind']==fbd_aois.KIND:
                self.engine.addons.call(fbd_aois.operation(node),False,scope,depth+1,prescan=True,fbd=True)

    def charge(self):
        self.engine.budget-=1
        if self.engine.budget<0:raise ModelError('FBD instruction/wire budget exceeded')

    @staticmethod
    def wire_value(value, conversion, ref, *, preserve_floating_exception=False):
        if conversion is None or value is None:
            return value
        source, dest, logical_input = conversion
        try:
            if preserve_floating_exception and source in FLOAT_TYPES and dest in FLOAT_TYPES and nonfinite_float(value):
                return value
            if source in FLOAT_TYPES and dest in INT_BITS and nonfinite_float(value):
                raise ModelError(f'Nonfinite {source} cannot be stored in {dest}')
            if source in time_values.TYPES or dest in time_values.TYPES:
                return time_values.convert_move(value, source, dest)
            if source in INT_BITS and dest in INT_BITS:
                if logical_input and INT_BITS[source] <= INT_BITS[dest]:
                    return bit_value(bit_pattern(value, source), dest)
                return coerce(value, dest)
            if dest == 'REAL' and source not in ('LINT', 'ULINT'):
                return real(value)
            return convert(value, source, dest)
        except (ModelError, ValueError, OverflowError) as error:
            raise ModelError(f'FBD wire to {ref}: {error}') from error

    def transfer_inputs(self, wires, values, prior, scope, claimed, conversions, *, published=(), inout_claims=()):
        operands = {}
        pending = []
        for wire in wires:
            ref = wire['target_pin']
            self.charge()
            value = wire_sample(wire, values, prior)
            if value is None:
                raise ModelError('FBD parameter input is unknown: ' + ref)
            dest = self.engine.calls.operand(ref, scope, writable=True, indirect=True)
            if any(overlaps(dest, other) for other in inout_claims):
                raise ModelError(f'FBD wired parameter and InOut overlap at {dest.ref}')
            if any(overlaps(dest, other) for other in published):
                raise ModelError(f'FBD ORef and wired parameter overlap at {dest.ref}')
            if any(overlaps(dest, other) for other in claimed):
                raise ModelError(f'FBD wired parameter overlap at {dest.ref}')
            claimed.append(dest)
            operands[ref] = dest
            converted = self.wire_value(value, conversions.get((wire['target'], ref)), ref,
                                        preserve_floating_exception=True)
            pending.append((ref, dest, converted))

        # Capture every destination before a parameter can write another's index.
        samples = {}
        for ref, dest, value in pending:
            if nonfinite_float(value):
                self.memory.write_floating_exception(dest.ref, value, dest.scope)
            else:
                self.memory.write(dest.ref, value, dest.scope)
            samples[ref] = pin_sample(dest.dtype, value)
        return samples, operands

    def execute_call(self, node, wires, output_pins, values, prior, scope, depth, claimed, inout_claims, conversions):
        # Decide enable before copying any parameter wires into their tags.
        samples={}
        enable=next((wire for wire in wires if wire['target_pin']=='EnableIn'),None)
        enabled=True
        if enable is not None:
            self.charge()
            enabled=wire_sample(enable, values, prior)
            if type(enabled) is not bool:raise ModelError('FBD JSR EnableIn is unknown or not BOOL')
            samples['EnableIn']=pin_sample('BOOL',enabled)
        if enabled:
            inputs, sources = self.transfer_inputs((wire for wire in wires if wire is not enable),
                                                   values, prior, scope, claimed, conversions, inout_claims=inout_claims)
            samples.update(inputs)
            destinations = self.engine.calls.call(jump(node), scope, depth, wired_sources=sources)
            operands = dict(zip(node['returns'], destinations, strict=True))
        else:
            operands = {ref: self.engine.calls.operand(ref, scope, indirect=True) for ref in output_pins}
        samples.update(self.transfer_outputs(node, output_pins, values, operands))
        return enabled,samples

    def transfer_outputs(self, node, pins, values, operands):
        samples={}
        for ref in pins:
            operand = operands[ref]
            value = self.raw(operand.ref, operand.scope)
            values[(node['id'],ref)]=value
            samples[ref]=pin_sample(operand.dtype,value)
        return samples

    def publish_outputs(self, pending, scope, *, indexed, claimed, transfer_writes, capture):
        destinations = []
        if indexed or claimed or transfer_writes or capture:
            resolved = []
            for ref, value in pending:
                if alarm_operands.is_operand(ref):
                    resolved.append((ref, value, scope))
                    continue
                dest = self.engine.calls.operand(ref, scope, writable=True, indirect=True, fbd_reference=True)
                if any(overlaps(dest, previous) for previous in claimed):
                    raise ModelError(f'FBD ORef and InOut overlap at {dest.ref}')
                if any(overlaps(dest, other) for other in transfer_writes):
                    raise ModelError(f'FBD ORef and wired parameter overlap at {dest.ref}')
                if any(overlaps(dest, other) for other in destinations):
                    raise ModelError(f'FBD ORef overlap at {dest.ref}')
                destinations.append(dest)
                resolved.append((dest.ref, value, ''))
            # Resolve the entire batch before any ORef can change another index.
        else:
            resolved = ((ref, value, scope) for ref, value in pending)
        for ref, value, target_scope in resolved:
            if alarm_operands.is_operand(ref):
                alarm_operands.write(self.engine, ref, target_scope, value)
            elif nonfinite_float(value):
                self.memory.write_floating_exception(ref, value, target_scope)
            else:
                self.memory.write(ref, value, target_scope)
        return destinations

    def execute(self,routine,scope,depth,context=''):
        graph=routine.diagram;nodes={n['id']:n for n in graph['nodes']};values={};pending=[]
        transfers=graph.get('transfers',{})
        inputs={ident:[] for ident in nodes};outputs={ident:set() for ident in nodes};prior={}
        for wire in graph['wires']:
            inputs[wire['target']].append(wire)
            outputs[wire['source']].add(wire['source_pin'])
        if 'SBR' in transfers:
            node=nodes[transfers['SBR']]
            self.charge()
            received = self.engine.calls.receive(Op('SBR', node['parameters']), scope)
            operands = dict(zip(node['parameters'], received, strict=True))
            pin_samples = self.transfer_outputs(node, outputs[node['id']], values, operands)
            self.visit(routine,node,context,True,pin_samples or None)
        for wire in graph['wires']:
            if wire.get('feedback'):
                source,pin=wire['source'],wire['source_pin']
                if (source,pin) not in prior:
                    prior[(source,pin)]=self.raw(nodes[source]['operand']+'.'+pin,scope)
        # Sample every IRef once before block writes; unknowns travel on wires.
        constants=self.input_constants[routine.key]
        signatures=self.function_types[routine.key]
        conversions=self.wire_conversions[routine.key]
        inout_writes = self.inout_writes[routine.key]
        claimed = []
        transfer_writes = []
        for node in graph['nodes']:
            if node['kind']!='IRef':continue
            self.charge();ref=node['operand']
            if alarm_operands.is_operand(ref):
                _, value = alarm_operands.read(self.engine, ref, scope)
            else:
                value=constants[node['id']] if node['id'] in constants else self.raw(ref,scope)
            values[(node['id'],'In')]=value
        for ident in graph['order']:
            node=nodes[ident];kind=node['kind']
            if kind=='IRef':continue
            self.charge()
            pin_samples=None
            if kind=='JSR':
                enabled,pin_samples=self.execute_call(node, inputs[ident], outputs[ident], values,
                                                      prior, scope, depth, transfer_writes, claimed, conversions)
            elif kind=='Function':
                name=node['type'];samples={}
                for wire in inputs[ident]:
                    self.charge()
                    samples[wire['target_pin']]=wire_sample(wire, values, prior)
                operand_type,result_type,input_types=signatures[ident]
                args=[samples[pin] for pin in fbd_functions.INPUTS[name]]
                result=fbd_functions.evaluate(self.engine, name, args, operand_type, result_type,
                                              (input_types[pin] for pin in fbd_functions.INPUTS[name]))
                output=fbd_functions.output_pin(name)
                values[(ident,output)]=result
                samples[output]=result
                pin_samples = {
                    pin: pin_sample(dtype,samples[pin])
                    for pin, dtype in (input_types | {output: result_type}).items()
                }
                enabled=True
            elif kind in BLOCK_KINDS:
                for wire in inputs[ident]:
                    self.charge()
                    value=wire_sample(wire, values, prior)
                    ref=node['operand']+'.'+wire['target_pin'];key,parts,dtype=self.memory.check_writable(ref,scope)
                    conversion = conversions.get((ident, wire['target_pin']))
                    floating_pin = dtype in FLOAT_TYPES and (
                        kind == fbd_aois.KIND
                        or kind == 'Block' and node['type'] in fbd_compare.INSTRUCTIONS and dtype == 'REAL'
                    )
                    value = self.wire_value(value, conversion, ref,
                                            preserve_floating_exception=floating_pin)
                    if parts and isinstance(parts[-1], tuple):
                        if value is None:raise ModelError('FBD input bit value is unknown: '+ref)
                        self.memory.write(ref,value,scope)
                    else:
                        preserve_exception = floating_pin and nonfinite_float(value)
                        self.memory.store(key,parts,value if preserve_exception or value is None else coerce(value,dtype))
                wired_enable=any(w['target_pin']=='EnableIn' for w in inputs[ident])
                if kind == fbd_aois.KIND:
                    enabled = self.raw(node['operand']+'.EnableIn',scope) if wired_enable else True
                    if type(enabled) is not bool:raise ModelError(node['type']+' EnableIn is unknown or not BOOL')
                    pins = inout_writes.get(ident)
                    check = partial(fbd_aois.claim_writes, self.engine, pins=pins, claimed=claimed,
                                    transfer_writes=transfer_writes) if pins else None
                    enabled = self.engine.addons.call(fbd_aois.operation(node),enabled,scope,depth+1,
                                                      fbd=True,check_bindings=check)
                else:
                    fbd_blocks.execute(self.engine,node,scope,wired_enable=wired_enable)
                    enabled=bool(self.raw(node['operand']+'.EnableOut',scope))
                for pin in outputs[ident]:
                    values[(ident,pin)]=self.raw(node['operand']+'.'+pin,scope)
            else:
                wire=inputs[ident][0];self.charge();value=values[(wire['source'],wire['source_pin'])]
                if value is None:raise ModelError('FBD output value is unknown: '+node['operand'])
                value = self.wire_value(value, conversions.get((ident, wire['target_pin'])), node['operand'],
                                        preserve_floating_exception=True)
                pending.append((node['operand'],value))
                continue
            self.visit(routine,node,context,enabled,pin_samples)
        published = self.publish_outputs(pending, scope, indexed=routine.key in self.indexed_outputs,
                                         claimed=claimed, transfer_writes=transfer_writes,
                                         capture='RET' in transfers and bool(inputs[transfers['RET']]))
        if 'RET' in transfers:
            node=nodes[transfers['RET']]
            self.charge()
            pin_samples, sources = self.transfer_inputs(inputs[node['id']], values, prior, scope, transfer_writes,
                                                        conversions, published=published, inout_claims=claimed)
            self.engine.calls.returned(Op('RET', node['parameters']), scope, wired_sources=sources)
            self.visit(routine,node,context,True,pin_samples or None)
        if len(self.engine.trace)>5000:self.engine.trace=self.engine.trace[-5000:]

    def visit(self,routine,node,context,enabled,pin_samples=None):
        entry=dict(routine=routine.key,context=context,number=str(node['id']),language='FBD',
            power=enabled,events=[],detail=node['type'],task=self.engine._executing_task,release_ms=self.engine.time_ms)
        if pin_samples:entry['pin_samples']=pin_samples
        self.engine.trace.append(entry)


def description():
    return dict(profile='v35-5580-multi-sheet-signals',instructions=sorted(fbd_blocks.TYPES),
                graph='Ordered sheets with IRef/ORef, named ICon/OCon, supported blocks and typed feedback from backed blocks to blocks, functions, JSR or RET inputs',
                ordering='IRefs and feedback source pins sampled at routine entry; current-value dependencies with numeric-ID ties; ORefs written after all blocks',
                calls='Typed same-program JSR with optional BOOL EnableIn and wired parameter tags. '
                      'JSR, SBR and RET support indexed wired scalar parameters. '
                      'Wired parameter writes and ORefs may share an array with distinct selected cells. '
                      'An IRef on a wired parameter cell latches its value before JSR and RET wire writes. '
                      'SBR exposes received inputs before graph execution. RET samples wired results after ORefs are written.',
                aois='Standard AOIs with numeric Input/Output wire conversions and named fixed or indexed '
                     'InOut bindings. Ladder, ST and FBD bodies share AOI execution and scan modes.',
                functions=dict(instructions=sorted(fbd_functions.INPUTS),
                               inputs='BOOL gates, integer masked comparisons, integer and rounded REAL/LREAL bitwise operands, ranked numeric arithmetic/comparisons/advanced math, and REAL/LREAL truncation',
                               output='Numeric Dest, BOOL Dest for comparisons and limits, or BOOL Out for gates. TRN_F returns LINT. On a zero divisor DIV_F returns the typed dividend and MOD_F returns typed zero. Both record Type 4 Code 4 in a scheduled Program. No backing tag or enable pin.'),
                references='Scalar tags and tag-based alarm attributes, indexed tag references in programs and FBD AOI bodies, integer and floating-point wire conversion, time/date moves, and distinct output destinations',
                  floating_output_references='Preserve runtime NaN and signed infinity on REAL/LREAL wires into REAL/LREAL ORefs, including indexed output tags.',
                limits=dict(sheets=MAX_SHEETS,nodes=MAX_NODES,wires=MAX_WIRES),blocks=fbd_blocks.description(),selectors=fbd_blocks.selector_description(),
                native_runtime_parity=False,
                remaining=['Explicit execution orders, other feedback endpoints and overlapping live bindings',
                           'Other blocks/function forms, additional wired parameter types and native transfer/edit integration and lifecycle/status/fault parity'])
