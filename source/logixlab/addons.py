"""Add-On Instructions: copied parameters, reference bindings and scan modes.

Local values absent from the export remain unknown. Definition DefaultData is
not evidence of the saved state of an existing instance.
"""
from contextlib import contextmanager, nullcontext
from copy import copy

from . import time_values
from .calls import CallOperandBoundsError
from .comparisons import nonfinite_float
from .model import (ArrayBoundsError, INT_BITS, ModelError, Tag, UnknownArrayIndexError, UnknownValueError,
                    array_default, coerce, dimensions, literal, operations)
from .numeric_copy import static_reference
from .numeric_storage import available as numeric_available, convert, typed_literal


FLOAT_TYPES = frozenset(('REAL', 'LREAL'))
NUMERIC_PARAMETER_TYPES = FLOAT_TYPES | INT_BITS.keys()


class OmittedPrescanAddress(UnknownValueError):
    """An omitted address interrupts an eligible ladder AOI prescan operation."""


def _check_prescan_copy_address(resolve, ref, scope, stage):
    try:
        resolve(ref, scope)
    except UnknownValueError as error:
        raise OmittedPrescanAddress(f'AOI {stage} transfer: {error}') from error


def input_immediate(project, argument):
    """Decode declared numeric or temporal constants in the qualified v35 profile."""
    if not numeric_available(project):
        return None
    try:
        temporal = time_values.literal(argument)
    except ValueError as error:
        raise ModelError(str(error)) from error
    return temporal or typed_literal(argument)


def shape(value):
    result=[]
    while isinstance(value,list):
        result.append(len(value));value=value[0] if value else None
    return tuple(result)


class AddOns:
    def __init__(self,engine):
        self.engine=engine;self.memory=engine.memory
        self.validated=set();self.active=set();self.instances={}
        self.caller_program = None
        self.prescanning = False
        self.prescan_recovery = False
        self._previous_frames = None
        self._new_instances = None

    @contextmanager
    def track_bindings(self, *, rollback=False):
        """Restore bindings on failure or after a prescan preview."""
        previous_frames = self._previous_frames = {}
        new_instances = self._new_instances = []
        try:
            yield
        except Exception:
            rollback = True
            raise
        finally:
            self._previous_frames = None
            self._new_instances = None
            if rollback:
                for frame, bindings in previous_frames.items():
                    self._set_frame(frame, bindings)
                for address in new_instances:
                    self.instances.pop(address, None)

    @contextmanager
    def program_context(self, scope, *, prescan=False, recover_prescan=False):
        """Keep the outer Program and prescan state across nested AOI calls."""
        previous = self.caller_program, self.prescanning, self.prescan_recovery
        if scope not in self.memory.frames:
            self.caller_program = scope
        self.prescanning = self.prescanning or prescan
        self.prescan_recovery = self.prescan_recovery or recover_prescan
        try:
            yield
        finally:
            self.caller_program, self.prescanning, self.prescan_recovery = previous

    def _prepare_binding(self, op, scope, *, resolve_outputs_and_inouts=True,
                         defer_parameter_indices=False, fbd=False, postscan=False,
                         indexed_fbd_inouts=()):
        def parameter_address(resolve, argument):
            try:
                return resolve(argument, scope)
            except UnknownValueError:
                if not defer_parameter_indices:
                    raise
                previous = self.memory.structural, self.memory.structural_constant_indices
                try:
                    self.memory.structural = self.memory.structural_constant_indices = True
                    return resolve(argument, scope)
                finally:
                    self.memory.structural, self.memory.structural_constant_indices = previous

        definition=self.engine.project.aois[op.name]
        if definition.problems:raise ModelError('; '.join(definition.problems))
        parameters = definition.inouts if fbd else definition.required
        if len(op.args)!=len(parameters)+1:
            raise ModelError('Expected instance plus required parameters in definition order')
        key,parts,dtype=self.memory.check_writable(op.args[0],scope)
        if dtype!=definition.name.upper() or not isinstance(self.memory.at(key, parts, mutable=False), dict):
            raise ModelError('Instance must be a scalar tag/member of type '+definition.name)
        address=self.memory.address(key,parts);frame='@AOI:'+address.lower()
        bindings={}
        for item in definition.parameters+definition.locals:
            if item.get('Usage')!='InOut':bindings[item.get('Name').lower()]=(address+'.'+item.get('Name'),'')
        for parameter,argument in zip(parameters,op.args[1:]):
            usage=parameter.get('Usage');expected=parameter.get('DataType','').upper()
            if postscan and usage != 'InOut':
                continue
            if not resolve_outputs_and_inouts and usage in ('Output', 'InOut'):
                continue
            if usage=='InOut':
                parameter_name = parameter.get('Name').lower()
                reference = argument.strip().lower()
                caller_bindings = self.memory.frames.get(scope, {})
                base = reference.partition('.')[0].partition('[')[0]
                caller_null = base in caller_bindings and caller_bindings[base] is None
                if caller_null and base != reference:
                    raise ModelError(f'Passing part of a null AOI InOut reference is unsupported: {argument}')
                if reference == '0' or caller_null:
                    if parameter_name not in definition.nullable_inouts:
                        raise ModelError(f"{parameter.get('Name')}: Null InOut requires CanBeNull")
                    bindings[parameter_name] = None
                    continue
                resolve = self.memory.resolve if parameter_name in definition.constant_inouts else self.memory.check_writable
                if parameter_name in indexed_fbd_inouts:
                    previous = self.memory.structural, self.memory.structural_constant_indices
                    self.memory.structural = self.memory.structural_constant_indices = True
                    try:
                        k, p, t = resolve(argument, scope)
                    finally:
                        self.memory.structural, self.memory.structural_constant_indices = previous
                else:
                    k, p, t = parameter_address(resolve, argument)
                if k is None:raise ModelError('InOut requires a tag reference')
                if any(isinstance(x,tuple) for x in p):raise ModelError('InOut bit selections are unsupported')
                if t != expected:
                    raise ModelError(f"{parameter.get('Name')}: InOut requires type {expected}, received {t}")
                declared = dimensions(parameter.get('Dimensions', '0'))
                actual = shape(self.memory.at(k, p, mutable=False))
                if parameter_name in indexed_fbd_inouts and (declared or actual):
                    raise ModelError(f"{parameter.get('Name')}: indexed FBD InOut must select a scalar element")
                larger_vector = (len(declared) == len(actual) == 1 and actual[0] > declared[0]
                                 and numeric_available(self.engine.project))
                if actual != declared and not larger_vector:
                    raise ModelError(f"{parameter.get('Name')}: InOut dimensions {actual} do not meet {declared}")
                bindings[parameter_name]=(self.memory.address(k,p),'')
            elif usage=='Output':
                key, parts, dtype = parameter_address(self.memory.check_writable, argument)
                if dtype != expected and not (
                    numeric_available(self.engine.project)
                    and ({expected, dtype} <= NUMERIC_PARAMETER_TYPES
                         or time_values.move_allowed(expected, dtype))
                ):
                    raise ModelError(parameter.get('Name')+': Output destination type must match exactly')
                if parts and isinstance(parts[-1], tuple):
                    _, _, width, signed = parts[-1]
                    if not (numeric_available(self.engine.project) and signed and width in (8, 16, 32)):
                        raise ModelError('Output bit selections require v35 5580 SINT, INT, or DINT storage')
                elif isinstance(self.memory.at(key, parts, mutable=False), (dict, list)):
                    raise ModelError(parameter.get('Name')+': Output destination type must match exactly')
            else:
                immediate=input_immediate(self.engine.project,argument)
                if immediate is not None:
                    source_type,value=immediate
                    if source_type!='DINT' and source_type!=expected:
                        raise ModelError('Typed AOI Input constant must match its declared parameter type')
                else:
                    try:value=literal(argument);source_type='BOOL' if isinstance(value,bool) else 'REAL' if isinstance(value,float) else 'DINT'
                    except ValueError:
                        k, p, source_type = parameter_address(self.memory.resolve, argument)
                        value = self.memory.at(k, p, mutable=False) if not any(isinstance(x, tuple) for x in p) else False
                if isinstance(value,(dict,list)):raise ModelError('Input requires a scalar value')
                temporal_move = (time_values.available(self.engine.project)
                                 and time_values.move_allowed(source_type, expected))
                if expected in time_values.TYPES and source_type != expected and not temporal_move:
                    raise ModelError(parameter.get('Name')+': Time/date Input source type must match exactly or support an exact conversion')
                if expected=='BOOL' and source_type!='BOOL' and argument.strip().upper() not in ('0','1'):
                    raise ModelError('BOOL Input requires BOOL or literal 0/1')
                if expected!='BOOL' and source_type=='BOOL':raise ModelError('Numeric Input does not accept BOOL')
                if source_type not in ('BOOL','SINT','INT','DINT','REAL') and source_type!=expected and not temporal_move:
                    if not (numeric_available(self.engine.project)
                            and {source_type, expected} <= NUMERIC_PARAMETER_TYPES):
                        raise ModelError('Unsupported Input conversion')
        return definition,frame,address,bindings

    def reference_present(self, scope, operand):
        name = operand.strip().lower()
        bindings = self.memory.frames.get(scope, {})
        if name in bindings:
            _, _, dtype = self.memory.resolve(scope.removeprefix('@AOI:'))
            if name in self.engine.project.aois[dtype].nullable_inouts:
                return bindings[name] is not None
        raise ModelError('XRP/XRN requires a bare nullable AOI InOut parameter')

    @contextmanager
    def _validate_null_operands(self, definition, frame, bindings):
        absent = [parameter for parameter in definition.required
                  if parameter.get('Name').lower() in bindings and
                  bindings[parameter.get('Name').lower()] is None]
        if not absent:
            yield
            return
        # Validate guarded data operands using their declared type and shape.
        # The frame still contains a null reference. These tags exist only
        # in this validation view and can never be read by a scan.
        project = self.engine.project
        view = copy(project)
        view.tags = project.tags.copy()
        values = self.memory.values.copy()
        probes = {}
        index = 0
        for parameter in absent:
            while True:
                name = f'_aoi_null_{index}'
                index += 1
                if name not in view.tags:
                    break
            dtype = parameter.get('DataType').upper()
            # MESSAGE storage is created from a configured tag. An absent
            # binding supplies only its declared type and dimensions.
            default = {} if dtype == 'MESSAGE' else project.default(dtype)
            value = array_default(default, dimensions(parameter.get('Dimensions', '0')))
            view.tags[name] = Tag(name, dtype, value)
            values[name] = value
            probes[parameter.get('Name').lower()] = (name, '')
        self.memory.null_validation_bindings[frame] = probes
        original_values, original_cache = self.memory.values, self.memory._resolved
        self.memory._resolved = original_cache.copy()
        self.memory.values = values
        self.engine.project = self.memory.project = view
        try:
            yield
        finally:
            self.engine.project = self.memory.project = project
            self.memory.values, self.memory._resolved = original_values, original_cache
            del self.memory.null_validation_bindings[frame]

    def _set_frame(self, frame, bindings):
        if self._previous_frames is not None:
            self._previous_frames.setdefault(frame, self.memory.frames.get(frame))
        if bindings is None:
            self.memory.frames.pop(frame, None)
        else:
            self.memory.frames[frame] = bindings

    def _register_instance(self, address, definition, frame):
        if address not in self.instances:
            self.instances[address] = {'definition': definition.name, 'scope': frame}
            if self._new_instances is not None:
                self._new_instances.append(address)

    def validate(self,op,scope,stack=(),*,fbd=False,indexed_fbd_inouts=()):
        defer_indices = self.engine.mode == 'project' and numeric_available(self.engine.project)
        definition, frame, address, bindings = self._prepare_binding(
            op, scope, defer_parameter_indices=defer_indices, fbd=fbd,
            indexed_fbd_inouts=indexed_fbd_inouts
        )
        self._set_frame(frame, bindings)
        self._register_instance(address, definition, frame)
        if definition.name.upper() in stack:raise ModelError('Recursive AOI call: '+definition.name)
        with self.program_context(scope), self._validate_null_operands(definition, frame, bindings):
            identity=(definition.name.upper(),frame,tuple(op.args[1:]),scope,self.caller_program,fbd)
            if identity in self.validated:return
            self.validated.add(identity);self.active.add(definition.name)
            # Keep the caller expressions for static checks. Resolved frame
            # addresses can reflect a saved selection or a preflight placeholder.
            authored = {
                item.get('Name').lower(): (f'{op.args[0]}.{item.get("Name")}', scope)
                for item in definition.parameters + definition.locals
                if item.get('Usage') != 'InOut'
            }
            authored.update({
                item.get('Name').lower(): (
                    bindings[item.get('Name').lower()] if item.get('Name').lower() in indexed_fbd_inouts
                    else (argument, scope)
                )
                for item, argument in zip(definition.inouts if fbd else definition.required, op.args[1:])
                if item.get('Usage') == 'InOut'
            })
            self.memory.validation_bindings[frame] = authored
            previous=self.memory.validating;self.memory.validating=True
            try:
                names=['logic']+[name.lower() for name in ('Prescan','EnableInFalse') if definition.modes[name]]
                for name in names:
                    self.validate_routine(definition.routines[name], frame, stack + (op.name,))
            finally:
                self.memory.validating = previous
                del self.memory.validation_bindings[frame]

    def validate_routine(self, routine, frame, stack):
        engine = self.engine
        if routine.problems:
            raise ModelError(routine.key + ': ' + '; '.join(routine.problems))
        if routine.kind == 'FBD':
            engine.function_blocks.validate(routine, frame, aoi_stack=stack)
            return
        if routine.kind == 'ST':
            try:
                engine.structured.validate(routine, frame)
            except ModelError as error:
                raise ModelError(f'{routine.key}: {error}') from error
        engine._build_labels(routine)
        for rung in routine.rungs:
            for nested in operations(rung['nodes']):
                old_structural = self.memory.structural
                if routine.kind == 'ST':
                    self.memory.structural = True
                try:
                    if nested.name in ('JSR', 'SBR', 'RET', 'FOR', 'BRK'):
                        raise ModelError('JSR/SBR/RET/FOR/BRK within an AOI is unsupported')
                    if nested.name in engine.project.aois:
                        self.validate(nested, frame, stack)
                    elif not (routine.kind == 'ST' and nested.name == 'MID'):
                        engine._validate(nested, frame, kind=routine.kind)
                    if nested.name == 'JMP' and nested.args[0].lower() not in engine.labels[routine.key.lower()]:
                        raise ModelError('Missing label ' + nested.args[0])
                except ModelError as error:
                    raise ModelError(f'{routine.key}, rung {rung["number"]}: {nested.name}: {error}') from error
                finally:
                    self.memory.structural = old_structural

    @contextmanager
    def postscan_frame(self, op, scope, *, fbd=False, validate=False):
        definition = self.engine.project.aois[op.name]
        if validate:
            parameters = definition.inouts if fbd else definition.required
            caller = self.memory.frames.get(scope, {})
            references = list(op.args[:1])
            for parameter, argument in zip(parameters, op.args[1:]):
                if parameter.get('Usage') != 'InOut':
                    continue
                reference = argument.strip().lower()
                nullable = parameter.get('Name').lower() in definition.nullable_inouts
                if nullable and (reference == '0' or caller.get(reference, ()) is None):
                    continue
                references.append(argument)
            for ref in references:
                if not static_reference(self.memory, ref, scope, follow_aliases=True, follow_bindings=True):
                    raise ModelError(f'SFC Automatic Reset requires a fixed AOI instance or InOut address for {ref}')
        definition, frame, address, bindings = self._prepare_binding(op, scope, fbd=fbd, postscan=True)
        previous = self.memory.frames.get(frame)
        self._set_frame(frame, bindings)
        try:
            with self.program_context(scope):
                yield definition, frame, address
        finally:
            self._set_frame(frame, previous)

    def validate_postscan(self, definition, frame, stack):
        previous = self.memory.validating
        self.memory.validating = True
        try:
            with self._validate_null_operands(definition, frame, self.memory.frames[frame]):
                self.validate_routine(definition.routines['postscan'], frame, stack)
        finally:
            self.memory.validating = previous

    def call(self,op,power,scope,depth,prescan=False,*,recover_prescan=False,fbd=False,check_bindings=None,check_destination=None):
        if depth>32:raise ModelError('AOI nesting limit exceeded')
        definition = self.engine.project.aois[op.name]
        copy_outputs = prescan or power or definition.modes['EnableInFalse']
        qualified = numeric_available(self.engine.project)
        if prescan:
            recover_operands = qualified and recover_prescan
        else:
            recover_operands = qualified and (not self.prescanning or self.prescan_recovery)
        defer_prescan_indices = recover_prescan and recover_operands
        # In v35, a false ladder call without EnableInFalse only copies Inputs.
        resolve_outputs_and_inouts = fbd or copy_outputs or not qualified
        try:
            definition, frame, address, bindings = self._prepare_binding(
                op, scope, resolve_outputs_and_inouts=resolve_outputs_and_inouts, fbd=fbd
            )
        except ArrayBoundsError as error:
            if fbd and prescan:
                return False  # An indexed InOut may be unavailable until normal execution.
            if recover_operands:
                raise CallOperandBoundsError(op, f'AOI call binding: {error}') from error
            raise
        except UnknownValueError as error:
            if fbd and prescan and isinstance(error, UnknownArrayIndexError):
                return False
            if defer_prescan_indices:
                raise OmittedPrescanAddress(f'AOI call binding: {error}') from error
            raise
        if check_bindings is not None:
            check_bindings(bindings)
        previous = self.memory.frames.get(frame)
        self._set_frame(frame, bindings)
        enabled = bool(power and not prescan)
        try:
            with self._transfer(op, 'input', recover_operands):
                self.memory.write(address+'.EnableIn', enabled)
                self.memory.write('EnableOut', enabled, frame)
                if not fbd:
                    self._copy_inputs(definition, op, scope, frame, defer_indices=defer_prescan_indices,
                                      check_destination=check_destination)
        except (CallOperandBoundsError, OmittedPrescanAddress):
            self._set_frame(frame, previous)
            raise
        self._register_instance(address, definition, frame)
        if copy_outputs:
            try:
                with self.program_context(scope, prescan=prescan, recover_prescan=prescan and recover_operands):
                    if prescan:
                        self.engine._prescan_routine(definition.routines['logic'],frame,depth+1)
                        if definition.modes['Prescan']:
                            self.engine._execute_routine(definition.routines['prescan'],frame,depth+1,address)
                    else:
                        mode = 'logic' if power else 'enableinfalse'
                        self.engine._execute_routine(definition.routines[mode],frame,depth+1,address,
                                                     check_destination=check_destination)
                if not fbd:
                    with self._transfer(op, 'output', recover_operands):
                        self._copy_outputs(definition, op, scope, frame, defer_indices=defer_prescan_indices,
                                           check_destination=check_destination)
            finally:
                if not enabled:
                    self.memory.write('EnableOut', False, frame)
        return bool(power and self.memory.read('EnableOut',frame))

    @contextmanager
    def _transfer(self, op, stage, recover_operands):
        stores = self.memory.atomic_stores() if recover_operands else nullcontext()
        try:
            with stores:
                yield
        except ArrayBoundsError as error:
            if recover_operands:
                raise CallOperandBoundsError(op, f'AOI {stage} transfer: {error}') from error
            raise

    def _copy_inputs(self, definition, op, scope, frame, *, defer_indices=False, check_destination=None):
        for parameter, argument in zip(definition.required, op.args[1:]):
            if parameter.get('Usage') != 'Input':
                continue
            immediate = input_immediate(self.engine.project, argument)
            if immediate is not None:
                source_type, value = immediate
            else:
                if defer_indices:
                    try:
                        literal(argument)
                    except ValueError:
                        _check_prescan_copy_address(self.memory.resolve, argument, scope, 'input')
                try:
                    value = literal(argument)
                except ValueError:
                    source_type = self.memory.resolve(argument, scope)[2]
                    value = self.memory.read(argument, scope, allow_time=source_type in time_values.TYPES,
                                             mutable=False)
                else:
                    source_type = 'REAL' if isinstance(value, float) else ''
                if isinstance(value, float) and not nonfinite_float(value):
                    value = coerce(value, source_type)
            name = parameter.get('Name')
            if check_destination is not None:
                key, parts, _ = self.memory.check_writable(name, frame)
                check_destination(key, parts)
            self._store_parameter(name, value, frame, source_type)

    def _store_parameter(self, ref, value, scope, source_type):
        dest_type = self.memory.resolve(ref, scope)[2]
        if dest_type in INT_BITS and nonfinite_float(value):
            raise ModelError(f'AOI parameter {ref}: Nonfinite {source_type or "floating-point"} cannot be stored in {dest_type}')
        if source_type != dest_type and time_values.move_allowed(source_type, dest_type):
            try:
                value = time_values.convert_move(value, source_type, dest_type)
            except ValueError as error:
                raise ModelError(f'AOI parameter {ref}: {error}') from error
        elif source_type in ('LINT', 'ULINT') and dest_type == 'REAL':
            value = convert(value, source_type, dest_type)
        if (nonfinite_float(value) and numeric_available(self.engine.project)
                and dest_type in FLOAT_TYPES):
            self.memory.write_floating_exception(ref, value, scope)
        else:
            self.memory.write(ref, value, scope)

    def _copy_outputs(self, definition, op, scope, frame, *, defer_indices=False, check_destination=None):
        for parameter, argument in zip(definition.required, op.args[1:]):
            if parameter.get('Usage') == 'Output':
                source_type = parameter.get('DataType', '').upper()
                value = self.memory.read(parameter.get('Name'), frame,
                                         allow_time=source_type in time_values.TYPES, mutable=False)
                if defer_indices:
                    _check_prescan_copy_address(self.memory.check_writable, argument, scope, 'output')
                if check_destination is not None:
                    key, parts, _ = self.memory.check_writable(argument, scope)
                    check_destination(key, parts)
                self._store_parameter(argument, value, scope, source_type)

    def report(self):
        project=self.engine.project
        return {'definitions':len(project.aois),'active_definitions':sorted(self.active),
                'instances':self.instances,
                'typed_inputs':dict(available=numeric_available(project),types=['LINT','UDINT','ULINT','LREAL'],
                    radix_bases=[2,8,16],syntax='Decimal and attached radix L/l, U/u and UL/ul/Ul/uL integers; finite floating L/l values',
                    contract='Required scalar Input parameters only; exact declared type and literal range; ordinary copied-input lifecycle',
                    excluded='Aggregate literals, numeric promotion, Output/InOut constants and other controller profiles',native_runtime_parity=False),
                'temporal_parameters':dict(available=time_values.available(project),types=sorted(time_values.TYPES),
                    contract='Scalar Input and Output tags support exact precision changes and raw date ticks through LINT; typed literals require matching Input types',
                    native_runtime_parity=False),
                'dint_radix_inputs':dict(available=numeric_available(project),radix_bases=[2,8,16],
                    contract='Grouped unsuffixed signed DINT words, with existing DINT input conversions',
                    lifecycle='Required scalar Inputs are copied in prescan and on reached calls, including false ladder calls',
                    native_runtime_parity=False),
                'numeric_outputs':dict(available=numeric_available(project),types=sorted(NUMERIC_PARAMETER_TYPES),
                    contract='Scalar copied Outputs between integer and floating-point types; checked ranges and nearest-even rounding',
                    native_math_status=False,native_runtime_parity=False),
                'prescan_parameter_binding':'Whole-project v35 5580 ladder prescan can skip an AOI when an omitted parameter index prevents binding or a later copy, including calls from an authored ladder Prescan routine. Required values at known addresses still follow normal copy rules.',
                'local_state_policy':'Hidden saved local values remain unknown; Prescan or normal writes must establish them before reads',
                'inout_arrays':dict(larger_one_dimension=numeric_available(project),
                    contract='Exact element type; one-dimensional actual length may exceed formal length',
                    bounds='References and SIZE use the actual array; other ranks require exact dimensions',
                    native_runtime_parity=False),
                'constant_inouts':{a.name:sorted(a.constant_inouts) for a in project.aois.values() if a.constant_inouts},
                'nullable_inouts':{a.name:sorted(a.nullable_inouts) for a in project.aois.values() if a.nullable_inouts},
                'local_aliases':{a.name:{name:target.reference for name,target in a.local_aliases.items()}
                                 for a in project.aois.values() if a.local_aliases},
                'definition_issues':{a.name:a.problems for a in project.aois.values() if a.problems},
                'instructions':{a.name:dict(__import__('collections').Counter(op.name for r in a.routines.values()
                                           for rung in r.rungs for op in operations(rung['nodes'])))
                                for a in project.aois.values()}}
