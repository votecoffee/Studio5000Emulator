"""Standard DINT and REAL tags used for simulated producer/consumer delivery."""
import re

from .integer_math import CONTROLLERS
from .model import ModelError, coerce, unknown_shape
from .task_timing import microseconds


PEER_NAME = re.compile(r'[A-Za-z_][A-Za-z_0-9]{0,39}')
PEER_TYPES = frozenset(('DINT', 'REAL'))
MAX_ELEMENTS = 125


def require_storage(project, tag, kind, dims, decorated):
    if (project.version != '35' or project.processor.upper() not in CONTROLLERS
            or tag.scope or tag.tag_class != 'Standard' or tag.alias or tag.constant
            or not PEER_NAME.fullmatch(tag.name or '') or tag.dtype.upper() not in PEER_TYPES
            or (dims and (len(dims) != 1 or dims[0] > MAX_ELEMENTS))):
        raise ModelError(f'{kind} tag requires a Standard v35 ControlLogix 5580 controller '
                         'DINT or REAL scalar or flat array of at most 125 elements')
    if decorated is not None and (len(decorated) != 1
            or decorated[0].get('DataType', '').upper() != tag.dtype.upper()
            or decorated[0].tag != ('Array' if dims else 'DataValue')):
        raise ModelError(f'{kind} tag requires matching decorated data type and shape')
    if decorated is None:
        tag.value = unknown_shape(tag.value)


def connection(element, name):
    nodes = element.findall(name)
    if (len(nodes) != 1 or len(nodes[0]) or (nodes[0].text or '').strip()
            or any(node.tag.rsplit('}', 1)[-1].casefold() == name.casefold() and node is not nodes[0]
                   for node in element.iter())):
        raise ModelError(f'Tag requires one canonical {name} declaration')
    return nodes[0]


def consumed_source(project, element, tag, dims, decorated):
    require_storage(project, tag, 'Consumed', dims, decorated)
    info = connection(element, 'ConsumeInfo')
    producer, remote_tag = info.get('Producer', ''), info.get('RemoteTag', '')
    rpi = microseconds(info.get('RPI'))
    if (not PEER_NAME.fullmatch(producer) or not PEER_NAME.fullmatch(remote_tag)
            or rpi is None or not 196 <= rpi <= 536870911
            or info.get('RemoteFile') not in (None, '', '0')
            or info.get('RemoteInstance') not in (None, '', '0')):
        raise ModelError('Consumed tag requires a named Producer, RemoteTag and valid RPI')
    # RPI qualifies the declaration. The software feed determines arrival time.
    return producer.casefold(), remote_tag.casefold()


def delivery_value(tag, payload):
    if tag.dtype.upper() != payload['data_type'].upper():
        raise ModelError('Consumed delivery data type does not match the configured tag')
    if tag.consumed_from != (payload['producer'].casefold(), payload['remote_tag'].casefold()):
        raise ModelError('Consumed delivery producer or remote tag does not match ConsumeInfo')
    value = payload['value']
    if isinstance(tag.value, list):
        if not isinstance(value, list) or len(value) != len(tag.value):
            raise ModelError('Consumed delivery requires a whole array of the configured length')
        return [scalar(item, tag.dtype) for item in value]
    return scalar(value, tag.dtype)


def scalar(value, dtype):
    if type(value) not in ((int,) if dtype.upper() == 'DINT' else (int, float)):
        raise ModelError(f'Consumed delivery requires {dtype.upper()} values')
    return coerce(value, dtype)
