"""Parse and normalize immediate CASE labels in the selector comparison type."""
import re
from .integer_math import WIDE_TYPES, integer_bounds
from .lreal_expressions import immediate as floating_immediate
from .model import INT_BITS, ModelError,coerce,literal
from .numeric_storage import typed_literal
from .st_literals import RADIX, SUFFIX

TYPED_NUMBER=rf'(?:{RADIX}|\d+){SUFFIX}(?!\w)'
FRACTION=r'(?:\d+\.(?!\.)\d*|\.\d+)'
EXPONENT=r'[eE][+-]?\d+'
LREAL_NUMBER=rf'(?:{FRACTION}(?:{EXPONENT})?|\d+{EXPONENT})[Ll](?!\w)'
NUMBER=rf'{LREAL_NUMBER}|{TYPED_NUMBER}|{RADIX}(?!\w)|(?:{FRACTION}|\d+)(?:{EXPONENT})?'


def labels(text):
    ranges=[]
    for item in text.split(','):
        parts=item.split('..');values=[]
        if not 1<=len(parts)<=2:raise ModelError('CASE labels require numeric literals or a range')
        for part in parts:
            match=re.fullmatch(r'\s*([+-]?)\s*('+NUMBER+r')\s*',part)
            if match is None:raise ModelError('CASE labels require numeric literals')
            sign,token=match.groups()
            try:
                if '#' in token:
                    dtype,value=typed_literal(token)
                    value=coerce(-value if sign=='-' else value,dtype)
                    if dtype=='DINT':dtype=None
                elif token[-1] in 'LlUu':
                    dtype,value=typed_literal(sign+token)
                else:
                    value=literal(token)
                    value=-value if sign=='-' else value
                    dtype=None
            except ValueError as error:
                raise ModelError('Invalid CASE numeric literal') from error
            values.append((value,dtype))
        lo,hi=values[0],values[-1]
        if lo[0]>hi[0]:raise ModelError('Descending CASE range is unsupported')
        ranges.append((lo,hi))
    return ranges


def normalize(ranges,dtype):
    result=[]
    for pair in ranges:
        converted=[]
        for value,label_type in pair:
            if label_type is not None and label_type!=dtype:
                raise ModelError(f'{label_type} CASE label requires a matching selector')
            if dtype in ('REAL','LREAL'):
                if dtype=='LREAL' and label_type is None:
                    value=floating_immediate(value)
            else:
                if type(value) is not int:raise ModelError('Integer CASE requires integer labels')
                if dtype in WIDE_TYPES and label_type is None:coerce(value,'DINT')
            try:converted.append(coerce(value,dtype))
            except (ValueError,OverflowError) as error:raise ModelError(f'CASE label outside finite {dtype} range') from error
        if converted[0]>converted[1]:
            raise ModelError('Descending CASE range after label conversion')
        result.append(tuple(converted))
    return result


def omitted_integer_branch(cases, dtype, otherwise, error):
    """Return the one branch that would run for every value of a missing tag."""
    if dtype not in INT_BITS:
        raise error
    minimum, maximum = integer_bounds(dtype)
    for ranges, body in cases:
        intersecting = sorted((lo, hi) for lo, hi in ranges if lo <= maximum and hi >= minimum)
        if not intersecting:
            continue
        next_value = minimum
        for lo, hi in intersecting:
            if lo > next_value:
                break
            next_value = max(next_value, hi + 1)
            if next_value > maximum:
                return body
        # An earlier partial match prevents any later branch from applying to every value.
        raise error
    return otherwise


def description():
    return dict(numeric_types=['SINT','INT','DINT',*sorted(WIDE_TYPES),'REAL','LREAL'],labels='Immediate numeric values, lists and inclusive ascending ranges',
                comparison='DINT or exact wide integers, float32 REAL or binary64 LREAL; labels follow the selector type',
                integer_promotion='Mixed wide selectors use the highest-ranked source tag type when it covers all source tag ranges',
                selection='First matching branch; otherwise ELSE or retain previous values',
                nonfinite_float_selector='A direct REAL or LREAL tag containing NaN or either infinity matches no finite label in the v35 ControlLogix 5580 model.',
                omitted_integer_selector='A direct omitted integer tag can select a branch when its entire declared range leads to the same body.',
                native_runtime_parity=False)
