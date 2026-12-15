"""The alarm evaluators shared by the ladder, ST and FBD runtimes."""
from . import ladder_alarm, ladder_analog_alarm


MODELS = {'ALMD': ladder_alarm, 'ALMA': ladder_analog_alarm}
