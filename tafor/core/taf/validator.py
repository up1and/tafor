import datetime
import re

from tafor.core.parsers.base import Pattern
from tafor.core.taf.compose import groupSpan, normalizeTemperatureTime
from tafor.core.taf.rules import formatTrendPeriod
from tafor.core.utils.time import isOverlap, parseDayHour, parseTime, utcnow


class TemperatureFieldSchema:
    """Syntax acceptability schema for temperature group fields."""

    def __init__(self):
        self.patterns = {
            'value': re.compile(Pattern.temperature, re.IGNORECASE),
            'time': re.compile(Pattern.dayHour),
        }

    def isAcceptable(self, field, value, state=None):
        if not value:
            return False
        pattern = self.patterns.get(field)
        if pattern is None:
            return True
        return pattern.fullmatch(value) is not None


class SegmentFieldSchema:
    """Syntax acceptability schema for TAF/Trend segment fields."""

    def __init__(self, weathers=(), intensityWeathers=(), indicator=''):
        if indicator == 'PRIMARY':
            weathers = [w for w in weathers if w != 'NSW']

        self.patterns = {
            'wind': re.compile(Pattern.wind, re.IGNORECASE),
            'gust': re.compile(Pattern.gust, re.IGNORECASE),
            'visibility': re.compile(Pattern.vis),
            'cloud1': re.compile(f'({Pattern.cloud})|({Pattern.vv})', re.IGNORECASE),
            'cloud2': re.compile(Pattern.cloud, re.IGNORECASE),
            'cloud3': re.compile(Pattern.cloud, re.IGNORECASE),
            'cb': re.compile(Pattern.cloud, re.IGNORECASE),
            'weather': re.compile('|'.join(weathers), re.IGNORECASE) if weathers else None,
            'weatherWithIntensity': (
                re.compile(f'[-+]?({"|".join(intensityWeathers)})', re.IGNORECASE)
                if intensityWeathers else None
            ),
            'date': re.compile(Pattern.date),
        }
        self.sequencePatterns = {
            'aaa': re.compile(Pattern.aaa, re.IGNORECASE),
            'ccc': re.compile(Pattern.ccc, re.IGNORECASE),
        }
        self.periodPatterns = {
            'period': re.compile(Pattern.period),
            'fmPeriod': re.compile(Pattern.fmPeriod),
            'trendPeriod': re.compile(Pattern.trendPeriod),
            'trendFmTlPeriod': re.compile(Pattern.trendFmTlPeriod),
        }

    def isAcceptable(self, field, value, state=None):
        if not value:
            return False

        if field == 'sequence':
            modifier = getattr(state, 'modifier', None)
            if state is not None and modifier is None:
                return False
            pattern = self.sequencePatterns['ccc' if modifier == 'COR' else 'aaa']
            return pattern.fullmatch(value) is not None

        if field == 'period':
            if state is not None and hasattr(state, 'fmChecked'):
                key = 'trendFmTlPeriod' if (state.fmChecked and state.tlChecked) else 'trendPeriod'
                return self.periodPatterns[key].fullmatch(value) is not None
            if getattr(state, 'indicator', '') == 'FM':
                return self.periodPatterns['fmPeriod'].fullmatch(value) is not None
            if state is not None and hasattr(state, 'indicator'):
                return self.periodPatterns['period'].fullmatch(value) is not None
            return bool(value)

        if field in self.patterns:
            pattern = self.patterns[field]
            if pattern is None:
                return False
            return pattern.fullmatch(value) is not None

        return True

def parseTemperature(value):
    return -int(value[1:]) if 'M' in value else int(value)


def parseTemperatureTime(text, durations):
    """A temperature's day-hour as a datetime, or None if it does not parse.

    None is the answer for both callers, but they read it differently: for the
    temperature being checked an unparsable time is the error, for one of its
    siblings it just means "not in the comparison". That is the old behaviour
    kept as is -- the checked time failed the rule, a sibling's was skipped.
    """
    try:
        return parseDayHour(text[:2], text[2:], durations[0], delta='month')
    except (ValueError, IndexError):
        pass


def parseWindSpeed(text):
    """The speed in knots a wind or gust group carries.

    '36045' -> 45, 'VRB05' -> 5, '00000' -> 0 and 'P49' -> 50, since
    P49 means 50 or more. It is three characters, so the two-character
    slice this replaces returned '49' and understated the speed by one.
    Returns None when the text carries no readable speed.
    """
    if not text:
        return None

    speed = text[-3:] if text.endswith('P49') else text[-2:]
    if speed == 'P49':
        return 50

    try:
        return int(speed)
    except ValueError:
        return None


class TafFormValidator:
    WEATHER_CONFLICT = 'weather_conflict'
    GUST_SPEED_INSUFFICIENT = 'gust_speed_insufficient'
    CLOUD_HEIGHT_CONFLICT = 'cloud_height_conflict'
    CLOUD_OKTAS_EXCEED = 'cloud_oktas_exceed'
    CLOUD_ABOVE_OVC = 'cloud_above_ovc'
    GROUP_PERIOD_EXCEED = 'group_period_exceed'
    GROUP_START_INVALID = 'group_start_invalid'
    GROUP_END_INVALID = 'group_end_invalid'
    GROUP_OVERLAP = 'group_overlap'
    FM_TIME_INVALID = 'fm_time_invalid'
    TEMP_TIME_INVALID = 'temp_time_invalid'
    TEMP_MAX_LESS_MIN = 'temp_max_less_min'
    TEMP_MIN_GREATER_MAX = 'temp_min_greater_max'

    @staticmethod
    def checkWeather(state):
        weather = state.accepted('weather')
        weatherWithIntensity = state.accepted('weatherWithIntensity')
        if not weather or not weatherWithIntensity:
            return None

        if 'TS' in weather and ('TS' in weatherWithIntensity or 'RA' in weatherWithIntensity):
            return TafFormValidator.WEATHER_CONFLICT

        return None

    @staticmethod
    def checkGust(state):
        wind = state.accepted('wind')
        gust = state.accepted('gust')
        # A gust of P49 is left unchecked; that is the long-standing
        # behaviour and the parse below would otherwise read it as 50.
        if not wind or not gust or gust == 'P49':
            return None

        windSpeed = parseWindSpeed(wind)
        gustSpeed = parseWindSpeed(gust)
        if windSpeed == 0 or gustSpeed - windSpeed < 5:
            return TafFormValidator.GUST_SPEED_INSUFFICIENT

        return None

    @staticmethod
    def checkCloud(state, lineValue):
        if not lineValue:
            return None

        clouds = [cloud for cloud in state.clouds if cloud]
        cb = next((cloud for cloud in clouds if cloud.endswith('CB')), '')

        # A CB layer is an independent phenomena layer and may share the
        # height of an ordinary layer; duplicate heights are only checked
        # between the ordinary cloud rows
        heights = [cloud[3:6] for cloud in clouds if not cloud.endswith('CB')]
        if len(heights) != len(set(heights)):
            return TafFormValidator.CLOUD_HEIGHT_CONFLICT

        cloudCover = {'FEW': 1, 'SCT': 3, 'BKN': 5, 'OVC': 8}
        if cb:
            cbCover = cloudCover.get(cb[:3], 0)
            cbHeight = cb[3:6]
            for cloud in clouds:
                if cloud == cb:
                    continue
                cover = cloudCover.get(cloud[:3], 0)
                if cbHeight == cloud[3:6] and cbCover + cover > 8:
                    return TafFormValidator.CLOUD_OKTAS_EXCEED

        orderedClouds = sorted(clouds, key=lambda cloud: int(cloud[3:6]) if cloud[3:6].isdigit() else 0)
        covers = [cloud[:3] for cloud in orderedClouds]
        if 'OVC' in covers:
            index = covers.index('OVC')
            if index + 1 < len(covers):
                return TafFormValidator.CLOUD_ABOVE_OVC

        return None

    @staticmethod
    def checkGroupPeriod(groupState, primaryState, span):
        if not groupState.period or not primaryState.period:
            return None

        if groupState.durations is None or primaryState.durations is None:
            return None

        # The indicator is the group's own, so no caller can hand in a flag that
        # disagrees with the state it is asking about. `span` stays an argument:
        # the UI also needs it for the wording of the error.
        isBecmg = groupState.indicator == 'BECMG'

        start, end = groupState.durations
        primaryStart, primaryEnd = primaryState.durations

        if end - start > datetime.timedelta(hours=span):
            return TafFormValidator.GROUP_PERIOD_EXCEED

        if start < primaryStart or primaryEnd < start:
            return TafFormValidator.GROUP_START_INVALID

        if end < primaryStart or primaryEnd < end or (isBecmg and end == primaryEnd):
            return TafFormValidator.GROUP_END_INVALID

        return None

    @staticmethod
    def checkGroupOverlap(groupState, siblings):
        if groupState.durations is None:
            return None

        for sibling in siblings:
            if sibling.durations and isOverlap(groupState.durations, sibling.durations):
                return TafFormValidator.GROUP_OVERLAP

        return None

    @staticmethod
    def checkFmPeriod(groupState, primaryState):
        if groupState.durations is None or primaryState.durations is None:
            return None

        start, _ = groupState.durations
        primaryStart, primaryEnd = primaryState.durations

        if start < primaryStart or primaryEnd <= start:
            return TafFormValidator.FM_TIME_INVALID

        return None

    @staticmethod
    def checkFmOverlap(groupState, siblings):
        if groupState.durations is None:
            return None

        time = groupState.durations[0]
        for sibling in siblings:
            if sibling.durations and sibling.durations[0] <= time <= sibling.durations[1]:
                return TafFormValidator.GROUP_OVERLAP

        return None

    @staticmethod
    def checkTemperatureTime(tempState, temperatures, durations):
        """One temperature's time: inside the validity period, and clear of the rest.

        Three rules, and the third is the one that is easy to miss:

        - inside `[durations[0], durations[1]]`
        - no two temperatures share an instant -- a TX and a TN never coincide
        - two temperatures of the *same* mode never share a day -- FT30 is
          TX TN TX, and its two TX have to fall on different days
        """
        timeText = tempState.accepted('time')
        if not timeText:
            return None

        if durations is None or durations[0] is None:
            return TafFormValidator.TEMP_TIME_INVALID

        time = parseTemperatureTime(timeText, durations)
        if time is None or not durations[0] <= time <= durations[1]:
            return TafFormValidator.TEMP_TIME_INVALID

        for other in temperatures:
            otherTimeText = other.accepted('time')
            if other is tempState or not otherTimeText:
                continue

            otherTime = parseTemperatureTime(otherTimeText, durations)
            if otherTime is None:
                continue

            if otherTime == time:
                return TafFormValidator.TEMP_TIME_INVALID

            if other.mode == tempState.mode and otherTime.day == time.day:
                return TafFormValidator.TEMP_TIME_INVALID

        return None

    @staticmethod
    def checkTemperature(tempState, temperatures):
        """The value has to clear the others: a max above the lowest of them, a
        min below the highest.
        """
        valueText = tempState.accepted('value')
        if not valueText:
            return None

        others = [parseTemperature(t.accepted('value')) for t in temperatures
                  if t is not tempState and t.accepted('value')]
        if not others:
            return None

        temperature = parseTemperature(valueText)
        if tempState.mode == 'max':
            if temperature <= min(others):
                return TafFormValidator.TEMP_MAX_LESS_MIN
        elif tempState.mode == 'min':
            if max(others) <= temperature:
                return TafFormValidator.TEMP_MIN_GREATER_MAX

        return None


class TrendFormValidator:
    TREND_TIME_INVALID = 'trend_time_invalid'

    @staticmethod
    def checkPeriod(value, now=None):
        if not value:
            return None

        if now is None:
            now = utcnow()

        delta = datetime.timedelta(hours=2, minutes=30)
        periods = [parseTime(text, basetime=now) for text in value.split('/')]

        if None in periods:
            return TrendFormValidator.TREND_TIME_INVALID

        if len(periods) == 2:
            if periods[1] <= periods[0]:
                periods[1] = periods[1] + datetime.timedelta(days=1)

            if periods[1] - periods[0] > datetime.timedelta(hours=2):
                return TrendFormValidator.TREND_TIME_INVALID

        for time in periods:
            if (time - delta) > now:
                return TrendFormValidator.TREND_TIME_INVALID

        return None


def validateSegment(state, scope):
    """Validate one segment scope, returning ``(patch, issues)``."""
    if getattr(state, 'isNosig', False):
        return ({}, [])

    if scope == 'gust':
        if state.wind == '00000' or not state.accepted('gust'):
            return ({}, [])
        error = TafFormValidator.checkGust(state)
        if error:
            return ({'gust': ''}, [(error, {})])
        return ({}, [])

    if scope in ('weather', 'weatherWithIntensity'):
        if state.isCavok:
            return ({}, [])
        error = TafFormValidator.checkWeather(state)
        if error:
            return ({scope: ''}, [(error, {})])
        return ({}, [])

    if scope in ('cloud1', 'cloud2', 'cloud3', 'cb'):
        if state.isCavok or state.isNsc:
            return ({}, [])
        value = state.accepted(scope)
        if not value:
            return ({}, [])
        error = TafFormValidator.checkCloud(state, value)
        if error:
            return ({scope: ''}, [(error, {})])
        return ({}, [])

    return ({}, [])


def validateTemperature(state, primary, scope):
    """Validate and normalize one temperature group scope."""
    if scope == 'time':
        text = state.accepted('time')
        if not primary.period or not text:
            return ({}, [])

        error = TafFormValidator.checkTemperatureTime(
            state,
            primary.temperatures,
            primary.durations,
        )
        if error:
            return ({'time': ''}, [(error, {})])

        time = parseDayHour(
            text[:2],
            text[2:],
            primary.durations[0],
            delta='month',
        )
        normalized = normalizeTemperatureTime(time, primary.durations)
        if normalized and normalized != state.time:
            return ({'time': normalized}, [])
        return ({}, [])

    if scope == 'value':
        if not state.accepted('value'):
            return ({}, [])

        error = TafFormValidator.checkTemperature(state, primary.temperatures)
        if error:
            return ({'value': ''}, [(error, {})])
        return ({}, [])

    return ({}, [])


def validateGroup(state, draft, scope):
    """Validate a TAF change group segment including period and sibling overlap."""
    if scope == 'period':
        if state.indicator == 'FM':
            error = TafFormValidator.checkFmPeriod(state, draft.primary)
            if error:
                return ({'period': ''}, [(error, {})])

            error = TafFormValidator.checkFmOverlap(state, draft.selectedStates('BECMG'))
            if error:
                return ({'period': ''}, [(error, {})])
            return ({}, [])

        span = groupSpan(state.indicator, draft.spec)
        error = TafFormValidator.checkGroupPeriod(state, draft.primary, span)
        if error:
            return ({'period': ''}, [(error, {'span': span})])

        siblings = [s for s in draft.selectedStates(state.indicator) if s is not state]
        error = TafFormValidator.checkGroupOverlap(state, siblings)
        if error:
            return ({'period': ''}, [(error, {})])
        return ({}, [])

    return validateSegment(state, scope)


def validateTrend(state, scope, now=None):
    """Validate a METAR Trend forecast segment including period normalization."""
    if scope == 'period':
        periodActive = (not state.isNosig) and any((state.atChecked, state.fmChecked, state.tlChecked))
        if not periodActive:
            return ({}, [])

        period = state.period
        if period and not state.isFieldAcceptable('period', period):
            return ({}, [])

        formatted = formatTrendPeriod(
            period,
            atChecked=state.atChecked,
            fmChecked=state.fmChecked,
            tlChecked=state.tlChecked,
        )
        error = TrendFormValidator.checkPeriod(formatted, now=now)
        if error:
            return ({'period': ''}, [(error, {})])
        if formatted != period:
            return ({'period': formatted}, [])
        return ({}, [])

    return validateSegment(state, scope)
