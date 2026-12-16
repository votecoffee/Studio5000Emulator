"""Render documented Logix alarm message variables from an event sample."""

import re


TOKEN = re.compile(
    r'/\*([SN]):([0-9]{1,3})\s+%([A-Za-z][A-Za-z0-9]*)'
    r'(?:\s+(NOFILL|SPACEFILL|ZEROFILL)\s+DP:([0-9]{1,2}))?\s*\*/',
    re.IGNORECASE,
)
UNAVAILABLE = '***'


def render(template, event):
    if '/*' not in template:
        return template
    context = {
        'conditionname': event['kind'],
        'inputvalue': event['input'],
        'limitvalue': event.get('limit', event.get('trip_value')),
        'severity': event['severity'],
        **dict.fromkeys(('tag1', 'tag2', 'tag3', 'tag4')),
    }
    for tag in event.get('associated_tags', ()):
        value = tag['value']
        if tag['type'] == 'LINT' and value is not None:
            value = int(value)
        context[f"tag{tag['slot']}"] = value

    def substitute(match):
        kind, width, name, fill, decimals = match.groups()
        name = name.casefold()
        width = int(width)
        if kind.upper() == 'S':
            if width != 0 or fill or name not in context:
                return match[0]
            value = context[name]
            return value if isinstance(value, str) else UNAVAILABLE
        if fill is None or name not in context or width > 512 or int(decimals) > 15:
            return match[0]
        value = context[name]
        if not isinstance(value, (int, float)):
            return UNAVAILABLE
        places = int(decimals)
        # Keep LINT and BOOL on the integer path across decimal formatting.
        if isinstance(value, int):
            result = str(int(value)) + ('.' + '0' * places if places else '')
        else:
            result = f'{value:.{places}f}'
        if fill.upper() == 'ZEROFILL':
            return result.zfill(width)
        if fill.upper() == 'SPACEFILL':
            return result.rjust(width)
        return result

    return TOKEN.sub(substitute, template)
