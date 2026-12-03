"""Bounded little-endian numeric COP/CPS regions, without aggregate ABI guesses."""
from itertools import islice
import math
import re
import struct
from .integer_math import CONTROLLERS, dint_radix
from .model import ModelError,coerce,dimensions,literal
from .real_math import real

FORMATS={'SINT':'b','INT':'h','DINT':'i','LINT':'q','USINT':'B','UINT':'H','UDINT':'I','ULINT':'Q','REAL':'f','LREAL':'d'}
SIZES={name:struct.calcsize('<'+fmt) for name,fmt in FORMATS.items()}
MAX_BYTES=32768
MAX_VISITS=100000
MAX_STATIC_ALIAS_HOPS = 8


def available(project):
    return project.version == '35' and project.processor.upper() in CONTROLLERS


def block_literal(ref):
    word = dint_radix(ref)
    return literal(ref) if word is None else word


def read_length(engine, ref, scope):
    word = dint_radix(ref) if available(engine.project) else None
    return engine.extensions.integer(ref, scope) if word is None else word


def static_reference(memory, ref, scope, *, follow_aliases=False):
    if scope in memory.frames:
        return False
    seen = set()
    while True:
        match = re.fullmatch(r'(?:Program:(\w+)\.)?([A-Za-z_]\w*)(?:\[\s*\d+(?:\s*,\s*\d+)*\s*\]|\.\w+)*', ref)
        if not match:
            return False
        owner, name = match.groups()
        key = f'Program:{owner or scope}.{name}'.lower()
        tag = memory.project.tags.get(key) or memory.project.tags.get(name.lower())
        if tag is None:
            return False
        if not tag.alias:
            return True
        if not follow_aliases or tag.key in seen or len(seen) >= MAX_STATIC_ALIAS_HOPS:
            return False
        seen.add(tag.key)
        # AliasFor is evaluated in the alias declaration's scope.
        ref, scope = tag.alias.strip(), tag.scope


def preflight(engine,op,scope,*,ladder=False):
    """Check numeric copy structure without live lengths, values or indices."""
    memory=engine.memory;project=memory.project
    if not available(project):return False
    previous=memory.structural;memory.structural=True
    try:
        st=memory.resolve(op.args[0],scope)[2];dt=memory.check_writable(op.args[1],scope)[2]
        if st not in FORMATS or dt not in FORMATS:return False
        location(memory,op.args[0],scope);location(memory,op.args[1],scope,writable=True)
        try:count=block_literal(op.args[2])
        except ValueError:
            key,parts,dtype=memory.resolve(op.args[2],scope)
            if dtype not in ('SINT','INT','DINT') or isinstance(memory.at(key,parts),(dict,list)):
                raise ModelError('Numeric-copy length requires scalar SINT, INT or DINT')
        else:
            if type(count) is not int or not 0<=count<=100000:
                raise ModelError('Block length must be an integer in 0..100000')
            # Retain static transfer-cap diagnostics only for fully known regions.
            # Aliases/AOI bindings can contain indirect starts outside the text.
            if all(static_reference(memory,ref,scope) for ref in op.args[:2]):
                plan(engine,op,scope,count,ladder=ladder)
    finally:memory.structural=previous
    return True


def location(memory,ref,scope,*,writable=False):
    key,parts,dtype=(memory.check_writable if writable else memory.resolve)(ref,scope)
    if key is None or any(isinstance(p,tuple) for p in parts):raise ModelError('Numeric copy operands must be declared non-bit tags')
    value=memory.values[key];candidate=None
    for i,part in enumerate(parts):
        if isinstance(value,dict):candidate=None
        if isinstance(value,list) and candidate is None:candidate=(parts[:i],value)
        value=value[part]
    if isinstance(value,list) and candidate is None:candidate=(parts,value)
    return key,parts,dtype,candidate


def dint_record_fields(project, dtype, layouts, depth):
    if dtype == 'DINT':
        return {}
    if not depth or dtype.upper() in project.aois:
        return
    name = dtype.lower()
    cache_key = name, depth
    if cache_key in layouts:
        return layouts[cache_key]
    schema = project.udts.get(name)
    if (schema is None or schema.get('Class', 'User') != 'User'
            or schema.get('Family', 'NoFamily') != 'NoFamily'):
        return

    # DINT leaves occupy complete four-byte slots. Arrays and nested
    # records built only from those slots introduce no alignment gaps.
    fields = {}
    for member in schema.findall('./Members/Member'):
        field = member.get('Name', '')
        if (not field or field in fields or member.get('Hidden', 'false').lower() != 'false'
                or member.get('AOILocal', 'false').lower() != 'false'
                or member.get('Target') or member.get('AliasFor') or member.get('BitNumber')
                or len(dimensions(member.get('Dimension', '0'))) > 1):
            return
        children = dint_record_fields(project, member.get('DataType', ''), layouts, depth - 1)
        if children is None:
            return
        fields[field] = children
    if fields and len({field.casefold() for field in fields}) == len(fields):
        layouts[cache_key] = fields
        return fields


def dint_base_fields(memory, key):
    tag = memory.project.tags[key]
    if tag.tag_class == 'Standard':
        return dint_record_fields(memory.project, tag.dtype, {}, 8)


def dint_slot_paths(value, fields, start, path=()):
    if isinstance(value, list):
        first = start[0] if start else 0
        for index in range(first, len(value)):
            child_start = start[1:] if index == first else ()
            yield from dint_slot_paths(value[index], fields, child_start, path + (index,))
        return
    if not fields:
        yield list(path)
        return
    if not isinstance(value, dict) or value.keys() != fields.keys():
        raise ModelError('Numeric record storage differs from its declared DINT fields')

    names = list(fields)
    first = names.index(start[0]) if start else 0
    for index in range(first, len(names)):
        name = names[index]
        child_start = start[1:] if index == first else ()
        yield from dint_slot_paths(value[name], fields[name], child_start, path + (name,))


def prefix(memory,ref,scope,count,*,writable=False,dint_base=False):
    key,parts,dtype,candidate=location(memory,ref,scope,writable=writable)
    if not count:return key,[],dtype
    if dint_base and dtype == 'DINT' and any(isinstance(part, str) for part in parts):
        fields = dint_base_fields(memory, key)
        if fields:
            paths = list(islice(dint_slot_paths(memory.values[key], fields, parts), count))
            if not paths or paths[0][:len(parts)] != parts:
                raise ModelError('Numeric window start does not match a declared DINT slot')
            return key, paths, dtype
    if candidate is None:return key,[parts],dtype
    base, array = candidate
    selection = parts[len(base):]
    if array and not isinstance(array[0], list) and len(selection) <= 1:
        start = selection[0] if selection else 0
        end = min(start + count, len(array))
        if end > MAX_VISITS:
            raise ModelError('Numeric-copy region traversal limit exceeded')
        return key, [base + [index] for index in range(start, end)], dtype

    def flatten(path,value):
        if isinstance(value,list):
            for i,item in enumerate(value):yield from flatten(path+[i],item)
        else:yield path
    result=[];started=False
    for visited,path in enumerate(flatten(*candidate),1):
        if visited>MAX_VISITS:raise ModelError('Numeric-copy region traversal limit exceeded')
        if not started and path[:len(parts)]==parts:started=True
        if started:
            result.append(path)
            if len(result)==count:break
    if not started:raise ModelError('Numeric-copy start does not address an array element')
    return key,result,dtype


def plan(engine,op,scope,count,*,ladder=False):
    memory=engine.memory;st=memory.resolve(op.args[0],scope)[2];dt=memory.check_writable(op.args[1],scope)[2]
    if st not in FORMATS or dt not in FORMATS:return None
    if not available(memory.project):
        if st==dt:return None
        raise ModelError('Mixed numeric copies require the v35 ControlLogix 5580 software profile')
    if type(count) is not int or not 0<=count<=100000:raise ModelError('Block length must be an integer in 0..100000')
    requested=count*SIZES[dt]
    dint_base = ladder and scope not in memory.frames
    source_count = min((requested + SIZES[st] - 1) // SIZES[st], MAX_BYTES // SIZES[st] + 1)
    dest_count = min(count, MAX_BYTES // SIZES[dt] + 1)
    source = prefix(memory, op.args[0], scope, source_count, dint_base=dint_base)
    dest = prefix(memory, op.args[1], scope, dest_count, writable=True, dint_base=dint_base)
    size=min(requested,len(source[1])*SIZES[st],len(dest[1])*SIZES[dt])
    if size>MAX_BYTES:raise ModelError('Numeric-copy transfer exceeds 32768 bytes')
    return source,dest,size


def encode(value,dtype,*,allow_nonfinite=False):
    if (allow_nonfinite and dtype in ('REAL', 'LREAL')
            and type(value) is float and not math.isfinite(value)):
        if dtype == 'REAL' and math.isnan(value):
            # Converting a signaling NaN with struct.pack('<f') would quiet it.
            image = int.from_bytes(struct.pack('<d', value), 'little')
            sign = (image >> 32) & 0x80000000
            fraction = (image >> 29) & 0x007fffff
            return (sign | 0x7f800000 | (fraction or 0x00400000)).to_bytes(4, 'little')
        return struct.pack('<' + FORMATS[dtype], value)
    if dtype=='REAL':value=real(value)
    elif dtype=='LREAL':
        if type(value) not in (int,float):raise ModelError('Numeric-copy source must be a known numeric scalar')
        value=coerce(value,dtype)
    elif type(value) is not int:raise ModelError('Numeric-copy source must be a known integer')
    else:value=coerce(value,dtype)
    try:return struct.pack('<'+FORMATS[dtype],value)
    except (struct.error,OverflowError) as error:raise ModelError('Numeric-copy source value cannot be encoded') from error


def decode(raw,dtype,*,allow_nonfinite=False):
    value=struct.unpack('<'+FORMATS[dtype],raw)[0]
    if allow_nonfinite and dtype in ('REAL', 'LREAL') and not math.isfinite(value):
        if dtype == 'REAL' and math.isnan(value):
            # Store the original sign and fraction in the host binary64 NaN.
            image = int.from_bytes(raw, 'little')
            sign = (image & 0x80000000) << 32
            fraction = (image & 0x007fffff) << 29
            value = struct.unpack('<d', (sign | 0x7ff0000000000000 | fraction).to_bytes(8, 'little'))[0]
        return value
    return real(value) if dtype=='REAL' else coerce(value,'LREAL') if dtype=='LREAL' else value


def execute(engine,specification):
    source,dest,size=specification;sk,sparts,st=source;dk,dparts,dt=dest
    engine.budget-=size
    if engine.budget<0:raise ModelError('Numeric-copy byte budget exceeded')
    memory=engine.memory
    if st==dt:
        # Retain established forward overlap propagation and unknown-value copies.
        for source_part,dest_part in zip(sparts[:size//SIZES[st]],dparts):memory.store(dk,dest_part,memory.at(sk,source_part))
        return
    raw=b''.join(encode(memory.at(sk,p),st,allow_nonfinite=True)
                 for p in sparts[:(size+SIZES[st]-1)//SIZES[st]])[:size]
    writes=[]
    for i,part in enumerate(dparts[:(size+SIZES[dt]-1)//SIZES[dt]]):
        chunk=raw[i*SIZES[dt]:(i+1)*SIZES[dt]]
        if len(chunk)<SIZES[dt]:
            try:chunk+=encode(memory.at(dk,part),dt,allow_nonfinite=True)[len(chunk):]
            except ModelError as error:raise ModelError('Partial numeric-copy destination must be known') from error
        writes.append((part,decode(chunk,dt,allow_nonfinite=True)))
    for part,value in writes:memory.store(dk,part,value)


def write_effects(engine,op,scope):
    """Protect every written cell, conservatively for indirect/dynamic regions."""
    from . import aggregate_copy
    aggregate=aggregate_copy.write_effects(engine,op,scope)
    if aggregate is not None:return aggregate
    memory=engine.memory;count=read_length(engine,op.args[2],scope)
    spec=plan(engine,op,scope,count)
    if spec is None:key,parts,_=memory.region(op.args[1],count,scope)
    else:
        _,(key,parts,dtype),size=spec;parts=parts[:(size+SIZES[dtype]-1)//SIZES[dtype]]
    parse_length = block_literal if available(memory.project) else literal
    try:parse_length(op.args[2]);static=True
    except ValueError:static=False
    static=static and all(re.fullmatch(r'\s*\d+\s*(?:,\s*\d+\s*)*',s) for s in re.findall(r'\[([^\]]*)\]',op.args[1]))
    if static:return [(key,p) for p in parts]
    key,parts,_,candidate=location(memory,op.args[1],scope,writable=True)
    return [(key,candidate[0] if candidate else parts)]


def description(project):
    return dict(profile='v35-5580-numeric-COP-CPS',instructions=['COP','CPS'],languages=['RLL','ST'],
                available=available(project), types=sorted(FORMATS),endianness='little',
                length='Destination element count, 0..100000; scalar SINT/INT/DINT tag or decimal/grouped radix DINT immediate',
                transfer='Minimum of requested bytes and remaining source/destination numeric-region bytes; at most 32768 bytes',
                partial='Preserve uncopied bytes in final destination element; its prior value must be known',
                boundaries='Scalar, member or array region; ladder DINT operands in qualified UDTs use the base-tag boundary',
                dint_base_record='Ladder DINT operands in explicit DINT-only UDTs follow member declaration order and row-major record order to the source or destination base-tag boundary',
                overlap='Same-type copies propagate forward sequentially for COP and CPS, preserving established model behavior',
                unknowns='Same-type copies retain logical unknowns; mixed-type reads require known numeric source values',
                floating_images='REAL and LREAL byte copies preserve signed zero, infinities and NaN sign and payload bits, including partial destination patches',
                lreal='Eight-byte little-endian binary64 images; mixed numeric regions, partial bytes and logical same-type copies; no aggregate ABI or native synchronization claim',
                selection='Structural numeric preflight; false/prescan skip live lengths, indices and values; true retains actual region and byte checks',
                zero_length='Resolve live source/destination addresses without reading their numeric values',
                atomicity='Both execute inside one model instruction; no native task/I/O/remote-client synchronization claim',
                budget='One budget unit per actual transferred byte; whole-advance rollback on failure',
                native_runtime_parity=False,
                remaining=['Native aggregate/BOOL/string layouts and other cross-member/base-tag copying',
                           'Native faults/partial effects, scheduling/interruption and other controller profiles'])
