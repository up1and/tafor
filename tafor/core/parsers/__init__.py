from tafor.core.parsers.base import splitHeading
from tafor.core.parsers.metar import MetarParser
from tafor.core.parsers.sigmet import SigmetParser
from tafor.core.parsers.taf import TafParser, TafValidator
from tafor.core.parsers.advisory import AshAdvisoryParser, TyphoonAdvisoryParser


def formatReport(message):
    if message.category == 'TAF':
        parser = TafParser(message.text, created=message.created)
        parts = [message.heading, parser.renderer()]
        return '\n'.join(filter(None, parts))

    if message.category in ('SIGMET', 'AIRMET'):
        parts = [message.heading, message.text]
        return '\n'.join(filter(None, parts))

    return message.text


__all__ = [
    'TafParser',
    'TafValidator',
    'MetarParser',
    'SigmetParser',
    'TyphoonAdvisoryParser',
    'AshAdvisoryParser',
    'formatReport',
    'splitHeading',
]
