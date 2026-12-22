"""Matching basic-record COP/CPS with structural, lazy operand selection."""
from .integer_math import CONTROLLERS
from .model import ModelError
from .numeric_copy import (
    block_literal, execute as execute_byte_copy, ladder_record_base, location, logical_paths,
    nested_record_offset, operand_size, prefix, record_fields, record_window, static_reference,
)
from .numeric_fill import aggregate_template, scalar_count, MAX_ELEMENTS, AGGREGATE_SCALARS


def copy_nested_byte_span(engine, op, scope, operands, count, logical_count):
    """Extend matching ladder copies past a member within each enclosing layout."""
    memory = engine.memory
    layouts = []
    nested = False
    for ref, operand in zip(op.args[:2], operands):
        key, parts, dtype, _ = operand
        root, layout = ladder_record_base(memory, ref, scope, operand, temporal_fields=True)
        if layout is None:
            return False
        nested |= any(isinstance(part, str) for part in parts[len(root):])
        layouts.append((key, parts, dtype, root, layout))
    if not nested:
        return False

    element = record_fields(engine.project, operands[1][2], {}, 8, temporal_fields=True)
    if element is None:
        return False
    clipped = count * element.size
    logical_bytes = logical_count * element.size
    windows = []
    for key, parts, dtype, root, layout in layouts:
        window = record_window(memory, key, parts, dtype, clipped, root=root, layout=layout)
        windows.append(window)
        clipped = min(clipped, window.byte_size)
        if clipped <= logical_bytes:
            return False
    source_window, dest_window = windows
    forward_distance = 0
    if source_window.key == dest_window.key:
        key = source_window.key
        _, _, _, source_root, source_layout = layouts[0]
        _, _, _, dest_root, dest_layout = layouts[1]
        distance = dest_window.base_offset - source_window.base_offset
        if dest_root[:len(source_root)] == source_root:
            value = memory.at(key, source_root, mutable=False)
            forward_distance = distance + nested_record_offset(value, source_layout, dest_root[len(source_root):])
        elif source_root[:len(dest_root)] == dest_root:
            value = memory.at(key, dest_root, mutable=False)
            forward_distance = distance - nested_record_offset(value, dest_layout, source_root[len(dest_root):])
        # Divergent aggregate paths occupy disjoint storage even within one tag.
    execute_byte_copy(engine, (source_window, dest_window, clipped), forward_distance=forward_distance)
    return True


def handle(engine, op, scope, *, execute=False, ladder=False, check_destination=None):
    project = engine.project
    if project.version != '35' or project.processor.upper() not in CONTROLLERS:
        return False
    memory = engine.memory
    previous = memory.structural
    memory.structural = True
    try:
        source_key, _, source_type = memory.resolve(op.args[0], scope)
        dest_key, _, dest_type = memory.check_writable(op.args[1], scope)
        if not any(t in ('TIMER', 'COUNTER', 'CONTROL', 'PID') or t.lower() in project.udts
                   or t.upper() in project.predefined_string_capacities
                   for t in (source_type, dest_type)):
            return False
        if source_type != dest_type:
            if (ladder
                    and operand_size(memory, source_key, source_type, records=True)
                    and operand_size(memory, dest_key, dest_type, records=True)):
                return False
            raise ModelError('Aggregate COP/CPS require identical declared element types')
        template = aggregate_template(project, dest_type, instruction='COP/CPS')
        for ref, key in zip(op.args[:2], (source_key, dest_key)):
            if ladder and operand_size(memory, key, dest_type, records=True):
                location(memory, ref, scope)
            else:
                memory.region(ref, 0, scope)
        try:count = block_literal(op.args[2])
        except ValueError:
            count = None
            key, parts, dtype = memory.resolve(op.args[2], scope)
            if dtype not in ('SINT', 'INT', 'DINT') or isinstance(memory.at(key, parts), (dict, list)):
                raise ModelError('Aggregate COP/CPS length requires scalar SINT, INT or DINT')
        else:
            if type(count) is not int or not 0 <= count <= MAX_ELEMENTS:
                raise ModelError('Aggregate COP/CPS length must be an integer in 0..100000')
            for ref in op.args[:2]:
                if static_reference(memory, ref, scope):prefix(memory, ref, scope, count)
    finally:memory.structural = previous
    if not execute:return True

    if count is None:count = memory.read(op.args[2], scope)
    if type(count) is not int or not 0 <= count <= MAX_ELEMENTS:
        raise ModelError('Aggregate COP/CPS length must be an integer in 0..100000')
    # Capture all addresses before writing, including indices/lengths stored
    # inside the copied records. Values retain sequential overlap propagation.
    source_location = location(memory, op.args[0], scope, within_binding=True)
    dest_location = location(memory, op.args[1], scope, writable=True, within_binding=True)
    sk, source_parts, _, source_array = source_location
    dk, dest_parts, _, dest_array = dest_location
    sources = logical_paths(source_parts, source_array, count)
    destinations = logical_paths(dest_parts, dest_array, count)
    size = min(len(sources), len(destinations))
    if (ladder and count > size
            and any(isinstance(part, str) for part in (*source_parts, *dest_parts))
            and copy_nested_byte_span(engine, op, scope, (source_location, dest_location), count, size)):
        return True
    sources, destinations = sources[:size], destinations[:size]
    if check_destination is not None:
        for path in destinations:
            check_destination(dk, path)
    engine.budget -= len(destinations) * scalar_count(template)
    if engine.budget < 0:raise ModelError('Aggregate COP/CPS scalar-member budget exceeded')
    for source, dest in zip(sources, destinations):
        # Read each source in sequence for overlap. The store detaches the
        # record and journals the destination before it writes.
        memory.store(dk, dest, memory.at(sk, source, mutable=False))
    return True


def write_effects(engine,op,scope):
    """Track complete clipped records, conservatively for changing selections."""
    memory=engine.memory;previous=memory.structural;memory.structural=True
    try:
        if not handle(engine,op,scope):return None
        try:count=block_literal(op.args[2])
        except ValueError:count=None
        if count==0:return []
        if static_reference(memory, op.args[1], scope, follow_aliases=True):
            if static_reference(memory, op.args[0], scope, follow_aliases=True):
                _, sources, _ = prefix(memory, op.args[0], scope, MAX_ELEMENTS if count is None else count)
                count = len(sources)
            if count is not None:
                key, paths, _ = prefix(memory, op.args[1], scope, count, writable=True)
                return [(key, path) for path in paths]
        key,parts,_=memory.check_writable(op.args[1],scope)
        boundary=next((i for i,part in enumerate(parts) if isinstance(part,int)),len(parts))
        return [(key,parts[:boundary])]
    finally:memory.structural=previous


def description(project):
    return dict(available=project.version == '35' and project.processor.upper() in CONTROLLERS,
                instructions=['COP', 'CPS'], languages=['RLL', 'ST'],
                types='Identical TIMER/COUNTER/CONTROL/STRING/PID or explicit nested qualified UDT element types',
                pid='Copy represented CTL/REAL fields and DATA[17]; preserve each destination solver history until its ordinary INI/Run lifecycle resets it',
                udt_scalar_fields=sorted(AGGREGATE_SCALARS-{'BIT'}),
                length='Scalar SINT/INT/DINT tag or decimal/grouped radix DINT immediate, 0..100000',
                selection='Structural preflight; false/prescan skip saved lengths, values and dynamic indices',
                execution='Capture length and clipped source/destination windows before sequential stores; copy the minimum remaining element count',
                clipping=True,clipping_boundary='Logical copies clip to the selected array, member or scalar. Reached ladder byte spans clip at both qualified enclosing layouts.',
                ladder_member_span='Matching ladder copies can extend beyond a structure member using aligned bytes and the starting record size.',
                st_for_effects='Fixed starts clip to both record regions even with a runtime count; an indirect source with fixed count and destination uses the maximum destination window; other selections stay conservative',
                zero_length='Resolve both live addresses without reading record values',
                unknowns='Copy logical unknowns, full records and all string DATA; each destination owns independent storage',
                overlap='Forward propagation for logical records and overlapping ladder byte spans, including nested AOI bindings and partial or differently aligned fields.',
                work='Logical copies charge per represented scalar. Extended ladder spans charge per copied byte. Both use whole-advance rollback.',
                remaining=['Other packed layouts and mixed aggregate schemas beyond the qualified ladder byte layouts',
                           'Other operational/AOI aggregate schemas, private instruction-history transfer and native synchronization/fault/lifecycle parity'],
                native_runtime_parity=False)
