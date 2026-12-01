import re


sigmetPhenomena = {
    'OBSC': ('TS', 'TSGR'),
    'EMBD': ('TS', 'TSGR'),
    'FRQ': ('TS', 'TSGR'),
    'SQL': ('TS', 'TSGR'),
    'SEV': ('TURB', 'ICE', 'ICE (FZRA)', 'MTW'),
    'HVY': ('DS', 'SS'),
    'RDOACT': ('CLD',),
}

airmetPhenomena = {
    'ISOL': ('CB', 'TCU', 'TS', 'TSGR'),
    'OCNL': ('CB', 'TCU', 'TS', 'TSGR'),
    'FRQ': ('CB', 'TCU'),
    'MOD': ('TURB', 'ICE', 'MTW'),
}


def descriptionOptions(designator='WS'):
    """Return available description options for ``designator``."""
    table = airmetPhenomena if designator == 'WA' else sigmetPhenomena
    return tuple(table)


def phenomenonOptions(designator, description):
    """Return available phenomenon options for ``designator`` and ``description``."""
    table = airmetPhenomena if designator == 'WA' else sigmetPhenomena
    return table.get(description, next(iter(table.values())))


def flightLevelFormats(phenomenon):
    """Return available flight level format options for ``phenomenon``."""
    if phenomenon in ('CB', 'TCU', 'TS', 'TSGR'):
        return ('', 'TOP', 'ABV', 'SFC', 'TOP ABV')
    return ('', 'ABV', 'BLW', 'SFC')


def flightLevelRules(state, previous, changed, source):
    """Clear masked flight level inputs based on the selected format."""
    fmt = state.flightLevelFormat
    if fmt in ('TOP', 'TOP ABV', 'SFC', 'BLW'):
        state.flightLevelBase = ''
    elif fmt == 'ABV':
        state.flightLevelTop = ''


def movementRules(state, previous, changed, source):
    """Clear movement speed when direction is stationary (STNR)."""
    if state.direction == 'STNR':
        state.speed = ''


def observationRules(state, previous, changed, source):
    """Synchronize observed/forecast time against validity beginning time."""
    if 'observedTime' in changed:
        return

    if 'comeFrom' not in changed and 'beginningTime' not in changed:
        return

    comeFrom = state.comeFrom
    beginSuffix = state.beginningTime[2:]
    if comeFrom == 'OBS':
        state.observedTime = beginSuffix
        return

    prevSuffix = previous.beginningTime[2:]
    if state.observedTime in (beginSuffix, prevSuffix):
        state.observedTime = ''


def forecastRules(state, previous, changed, source, *, hasDurations=True):
    """Synchronize forecast time against overlap mode and validity ending time."""
    if not state.hasForecast:
        state.forecastTime = ''
        return

    if 'forecastTime' in changed:
        return

    if 'hasForecast' in changed or 'endingTime' in changed:
        ending = state.endingTime
        if hasDurations and ending:
            state.forecastTime = ending[2:]


def generalRules(
    state,
    previous,
    changed,
    source,
    *,
    hasDurations=True,
):
    """Apply cross-field derivation rules for General/AIRMET SIGMET forms."""
    phenomena = phenomenonOptions(state.designator, state.description)
    if state.phenomenon not in phenomena:
        state.phenomenon = phenomena[0]

    formats = flightLevelFormats(state.phenomenon)
    phenomenonChanged = state.phenomenon != previous.phenomenon
    if state.flightLevelFormat not in formats or (
        source == 'user'
        and ('phenomenon' in changed or phenomenonChanged)
        and 'flightLevelFormat' not in changed
    ):
        state.flightLevelFormat = 'TOP' if state.phenomenon in ('CB', 'TCU', 'TS', 'TSGR') else ''

    flightLevelRules(state, previous, changed, source)
    movementRules(state, previous, changed, source)
    observationRules(state, previous, changed, source)
    forecastRules(state, previous, changed, source, hasDurations=hasDurations)


def ashRules(state, previous, changed, source, *, hasDurations=True):
    """Apply cross-field derivation rules for Volcanic Ash SIGMET forms."""
    state.isEruption = (state.phenomenon or 'ERUPTION') == 'ERUPTION'
    flightLevelRules(state, previous, changed, source)
    movementRules(state, previous, changed, source)
    observationRules(state, previous, changed, source)
    forecastRules(state, previous, changed, source, hasDurations=hasDurations)


def typhoonRules(state, previous, changed, source, *, hasDurations=True, calcForecast=None):
    """Apply cross-field derivation rules for Tropical Cyclone SIGMET forms."""
    movementRules(state, previous, changed, source)
    observationRules(state, previous, changed, source)
    forecastRules(state, previous, changed, source, hasDurations=hasDurations)

    triggerKeys = {
        'currentLatitude',
        'currentLongitude',
        'speed',
        'direction',
        'forecastTime',
        'beginningTime',
        'observedTime',
        'endingTime',
        'hasForecast',
    }
    if (
        source == 'user'
        and calcForecast is not None
        and not (changed & {'forecastLatitude', 'forecastLongitude'})
        and (changed & triggerKeys)
    ):
        positions = calcForecast()
        if positions:
            state.forecastLatitude, state.forecastLongitude = positions
        else:
            state.forecastLatitude = ''
            state.forecastLongitude = ''


def filterCustomText(text):
    """Strip disallowed characters and uppercase free-form SIGMET text."""
    return re.sub(r'[^A-Za-z0-9)(\/\.\s,-]+', '', text).upper()


def customRules(state, previous, changed, source):
    """Apply character filtering to custom SIGMET text."""
    state.text = filterCustomText(state.text)


def cancelRules(state, previous, changed, source, *, resolveValid, adjustBeginning):
    """Derive cancelled period and adjusted header validity times."""
    if source in ('clear', 'init'):
        return

    if ('cancelIndex' in changed or 'cancelSequence' in changed) and not (
        'cancelBeginningTime' in changed or 'cancelEndingTime' in changed
    ):
        key = state.cancelIndex
        valid = resolveValid(key if key is not None else state.cancelSequence)
        if valid:
            begin, end = valid.split('/')
            state.cancelBeginningTime = begin
            state.cancelEndingTime = end
        else:
            state.cancelBeginningTime = ''
            state.cancelEndingTime = ''

    if changed & {'cancelIndex', 'cancelSequence', 'cancelBeginningTime', 'cancelEndingTime'}:
        adjustBeginning(state, state.cancelBeginningTime, state.cancelEndingTime)
