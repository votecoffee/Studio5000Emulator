"""Bind L5X FBD AOI nodes to the shared Add-On Instruction runtime."""

from .model import ModelError, Op
from .numeric_copy import static_reference


KIND = 'AddOnInstruction'


def parse(element, node, definitions):
    name = element.get('Name', '').strip()
    definition = definitions.get(name.upper())
    if definition is None:
        raise ModelError('Unknown FBD Add-On Instruction: ' + name)
    if definition.problems:
        raise ModelError('Invalid FBD AOI definition ' + name + ': ' + '; '.join(definition.problems))

    pins = {}
    for parameter in definition.parameters:
        direction = parameter.get('Usage')
        if direction in ('Input', 'Output'):
            pin = parameter.get('Name')
            pins[pin.casefold()] = (pin, direction, parameter.get('DataType', '').upper())

    bindings = {}
    for child in element:
        if (child.tag != 'InOutParameter' or set(child.attrib) != {'Name', 'Argument'}
                or len(child) or (child.text or '').strip() or (child.tail or '').strip()):
            raise ModelError('Unsupported FBD AddOnInstruction InOut content')
        param, ref = child.get('Name').casefold(), child.get('Argument').strip()
        if not ref or param in bindings:
            raise ModelError('Missing or duplicate FBD AOI InOut argument')
        bindings[param] = ref
    inouts = {parameter.get('Name').casefold(): parameter.get('Name') for parameter in definition.inouts}
    if bindings.keys() != inouts.keys():
        raise ModelError('FBD AOI requires exactly the named InOut bindings from its definition')
    visible = element.get('VisiblePins', '').split()
    if any(pin.casefold() not in pins and pin.casefold() not in inouts for pin in visible):
        raise ModelError('Unknown FBD AOI visible pin')
    node.update(type=definition.name, inouts={name: bindings[key] for key, name in inouts.items()},
                inputs={pin: dtype for pin, usage, dtype in pins.values() if usage == 'Input'},
                outputs={pin: dtype for pin, usage, dtype in pins.values() if usage == 'Output'},
                required_pins=[p.get('Name') for p in definition.required if p.get('Usage') != 'InOut'])


def pin_name(node, name, direction):
    return next((pin for pin in node[direction] if pin.casefold() == name.casefold()), name)


def operation(node):
    return Op(node['type'].upper(), [node['operand'], *node['inouts'].values()])


def validate(engine, node, scope, stack):
    op = operation(node)
    definition = engine.project.aois[op.name]
    readers, writers = [], []
    indexed = set()
    memory = engine.memory
    for pin, ref in node['inouts'].items():
        if ref == '0':
            continue  # The common AOI binder checks whether this InOut can be null.
        writable = pin.casefold() not in definition.constant_inouts
        if static_reference(memory, ref, scope, follow_aliases=True, follow_bindings=True):
            value = engine.calls.operand(ref, scope, writable=writable)
        else:
            base, bracket, _ = ref.partition('[')
            if (not bracket or scope in memory.frames
                    or not static_reference(memory, base, scope, follow_aliases=True)):
                raise ModelError('FBD AOI InOut requires a fixed address or an explicitly indexed array element: ' + ref)
            # Reserve the fixed base against other live reads and writes.
            value = engine.calls.operand(base, scope, writable=writable)
            indexed.add(pin.casefold())
        (writers if writable else readers).append(value)
    engine.addons.validate(op, scope, stack, fbd=True, indexed_fbd_inouts=indexed)
    return readers, writers
