import datetime
import re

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


class SigmetFormValidator:
    START_TOO_FAR = 'start_too_far'
    END_NOT_GREATER = 'end_not_greater'
    PERIOD_TOO_LONG = 'period_too_long'
    FLIGHT_LEVEL_INVALID = 'flight_level_invalid'

    @staticmethod
    def validatePeriod(state, span, now=None):
        durations = state.durations
        if durations is None:
            return None

        if now is None:
            now = utcnow()

        start, end = durations

        if start - now > datetime.timedelta(hours=24):
            return SigmetFormValidator.START_TOO_FAR

        if end <= start:
            return SigmetFormValidator.END_NOT_GREATER

        if end - start > datetime.timedelta(hours=span):
            return SigmetFormValidator.PERIOD_TOO_LONG

        return None

    @staticmethod
    def validateFlightLevel(base, top):
        if not (base and top):
            return None

        if int(top) <= int(base):
            return SigmetFormValidator.FLIGHT_LEVEL_INVALID

        return None


def validateSigmet(state, span, scope, now=None):
    """Validate one SIGMET/AIRMET editor scope, returning ``(patch, issues)``."""
    if scope == 'period':
        error = SigmetFormValidator.validatePeriod(state, span, now=now)
        if error == SigmetFormValidator.START_TOO_FAR:
            return ({'beginningTime': ''}, [(error, {})])
        if error in (SigmetFormValidator.END_NOT_GREATER, SigmetFormValidator.PERIOD_TOO_LONG):
            return ({'endingTime': ''}, [(error, {})])
        return ({}, [])

    if scope in ('flightLevelBase', 'flightLevelTop'):
        if getattr(state, 'flightLevelFormat', None) != '':
            return ({}, [])
        base = state.accepted('flightLevelBase')
        top = state.accepted('flightLevelTop')
        error = SigmetFormValidator.validateFlightLevel(base, top)
        if error:
            return ({scope: ''}, [(error, {})])
        return ({}, [])

    return ({}, [])
