import datetime
import re

from tafor.core import translate
from tafor.core.parsers.base import Pattern
from tafor.core.utils.time import utcnow


class SigmetFieldSchema:
    """Syntax acceptability schema for SIGMET/AIRMET editor fields."""

    def __init__(self, speedRange=(1, 99), baseRange=(1, 999), topRange=(100, 999)):
        self.patterns = {
            'beginningTime': re.compile(Pattern.date),
            'endingTime': re.compile(Pattern.date),
            'cancelBeginningTime': re.compile(Pattern.date),
            'cancelEndingTime': re.compile(Pattern.date),
            'sequence': re.compile(Pattern.sequence, re.IGNORECASE),
            'cancelSequence': re.compile(Pattern.sequence, re.IGNORECASE),
            'observedTime': re.compile(Pattern.time),
            'forecastTime': re.compile(Pattern.time),
            'currentLatitude': re.compile(Pattern.latitude, re.IGNORECASE),
            'forecastLatitude': re.compile(Pattern.latitude, re.IGNORECASE),
            'currentLongitude': re.compile(Pattern.longitude, re.IGNORECASE),
            'forecastLongitude': re.compile(Pattern.longitude, re.IGNORECASE),
        }
        self.ranges = {
            'speed': speedRange,
            'flightLevelBase': baseRange,
            'flightLevelTop': topRange,
            'top': (100, 999),
            'radius': (1, 999),
        }

    def isAcceptable(self, field, value, state=None):
        if not value:
            return False

        if field == 'cancelSequence':
            value = value.strip()
            if not value:
                return False

        if field in self.patterns:
            return self.patterns[field].fullmatch(value) is not None

        if field in self.ranges:
            if not value.isdigit():
                return False
            lo, hi = self.ranges[field]
            return lo <= int(value) <= hi

        return True


def checkPeriod(state, span, now=None):
    durations = state.durations
    if durations is None:
        return None

    if now is None:
        now = utcnow()

    start, end = durations

    if start - now > datetime.timedelta(hours=24):
        return (
            'beginningTime',
            translate('Core', 'Start time cannot be less than the current time')
        )

    if end <= start:
        return (
            'endingTime',
            translate('Core', 'Ending time must be greater than the beginning time')
        )

    if end - start > datetime.timedelta(hours=span):
        return (
            'endingTime',
            translate('Core', 'Valid period more than the permitted hours')
        )

    return None


def checkFlightLevel(base, top):
    if not (base and top):
        return None

    if int(top) <= int(base):
        return translate(
            'Core',
            'The top flight level needs to be greater than the base flight level'
        )

    return None


def validateSigmet(state, span, scope, now=None):
    """Validate one SIGMET/AIRMET editor scope, returning ``(patch, messages)``."""
    if scope == 'period':
        error = checkPeriod(state, span, now=now)
        if error:
            field, message = error
            return ({field: ''}, [message])
        return ({}, [])

    if scope in ('flightLevelBase', 'flightLevelTop'):
        if getattr(state, 'flightLevelFormat', None) != '':
            return ({}, [])
        base = state.accepted('flightLevelBase')
        top = state.accepted('flightLevelTop')
        error = checkFlightLevel(base, top)
        if error:
            return ({scope: ''}, [error])
        return ({}, [])

    return ({}, [])
