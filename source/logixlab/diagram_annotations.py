"""Parse the drawing comments shared by function blocks and sequential charts."""

MAX_NOTE_CHARS = 4096


def text_box(element, number, language, *, coordinate_limit=0xffffffff):
    from .model import ModelError

    if set(element.attrib) - {'ID', 'X', 'Y', 'Width'} or len(element):
        raise ModelError(f'Unsupported {language} TextBox attributes/content')
    text = element.text or ''
    if len(text) > MAX_NOTE_CHARS:
        raise ModelError(f'{language} TextBox exceeds the text limit')
    number(element.get('Width', '0'), 'TextBox Width')
    return {
        'text': text,
        'x': number(element.get('X', '0'), 'X', coordinate_limit),
        'y': number(element.get('Y', '0'), 'Y', coordinate_limit),
    }


def attachment(element, number, language):
    from .model import ModelError

    if set(element.attrib) != {'FromID', 'ToID'} or len(element) or (element.text or '').strip():
        raise ModelError(f'Unsupported {language} Attachment attributes/content')
    return (number(element.get('FromID'), 'Attachment FromID'),
            number(element.get('ToID'), 'Attachment ToID'))
