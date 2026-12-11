"""Value comparisons shared by Logix instructions and expressions."""
import operator

INSTRUCTION_RELATIONS = {
    'EQU': operator.eq,
    'NEQ': operator.ne,
    'LES': operator.lt,
    'LEQ': operator.le,
    'GRT': operator.gt,
    'GEQ': operator.ge,
}

EXPRESSION_RELATIONS = {
    '=': INSTRUCTION_RELATIONS['EQU'],
    '<>': INSTRUCTION_RELATIONS['NEQ'],
    '<': INSTRUCTION_RELATIONS['LES'],
    '<=': INSTRUCTION_RELATIONS['LEQ'],
    '>': INSTRUCTION_RELATIONS['GRT'],
    '>=': INSTRUCTION_RELATIONS['GEQ'],
}


def within_limits(low, value, high):
    """Test inclusive bounds, accepting the outer ranges when they are reversed."""
    if low <= high:
        return low <= value <= high
    return value >= low or value <= high
