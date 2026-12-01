import ast
import datetime
import pathlib

from tafor.core.sigmet.compose import adjustCancelBeginning
from tafor.core.sigmet.rules import (
    ashRules,
    cancelRules,
    customRules,
    descriptionOptions,
    filterCustomText,
    flightLevelFormats,
    flightLevelRules,
    forecastRules,
    generalRules,
    movementRules,
    observationRules,
    phenomenonOptions,
    typhoonRules,
)


from tafor.core.sigmet.states import (
    SigmetAshState,
    SigmetCancelState,
    SigmetCustomState,
    SigmetGeneralState,
    SigmetTyphoonState,
)


def _generalState(**overrides):
    defaults = {
        'sequence': '1',
        'beginningTime': '100810',
        'endingTime': '101210',
        'unit': 'KMH',
        'description': 'EMBD',
        'phenomenon': 'TS',
        'intensityChange': 'NC',
        'comeFrom': 'FCST',
        'observedTime': '',
        'hasForecast': False,
        'forecastTime': '',
        'flightLevelFormat': 'TOP',
        'flightLevelBase': '',
        'flightLevelTop': '360',
        'direction': 'N',
        'speed': '20',
    }
    defaults.update(overrides)
    return SigmetGeneralState(**defaults)


def _typhoonState(**overrides):
    defaults = {
        'sequence': '1',
        'beginningTime': '100810',
        'endingTime': '101210',
        'unit': 'KMH',
        'length': 'KM',
        'phenomenon': 'TC',
        'name': 'YAGI',
        'comeFrom': 'OBS',
        'observedTime': '',
        'hasForecast': False,
        'forecastTime': '',
        'direction': 'N',
        'speed': '20',
        'intensityChange': 'NC',
    }
    defaults.update(overrides)
    return SigmetTyphoonState(**defaults)


class TestPureSigmetRulesModule:

    def test_rules_module_does_not_import_pyqt(self):
        rulesPath = pathlib.Path(__file__).resolve().parents[2] / 'tafor' / 'core' / 'sigmet' / 'rules.py'
        tree = ast.parse(rulesPath.read_text(encoding='utf-8'))

        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)

        assert all(not name.startswith('PyQt5') for name in imports)


class TestSigmetPartRules:

    def test_flight_level_rules_clear_masked_endpoint(self):
        state = _generalState(flightLevelFormat='TOP', flightLevelBase='080', flightLevelTop='360')
        flightLevelRules(state, state.snapshot(), {'flightLevelFormat'}, 'user')
        assert state.flightLevelBase == ''
        assert state.flightLevelTop == '360'

        state = _generalState(flightLevelFormat='ABV', flightLevelBase='080', flightLevelTop='360')
        flightLevelRules(state, state.snapshot(), {'flightLevelFormat'}, 'user')
        assert state.flightLevelBase == '080'
        assert state.flightLevelTop == ''

    def test_movement_rules_clear_speed_when_stationary(self):
        state = _generalState(direction='STNR', speed='25')
        movementRules(state, state.snapshot(), {'direction'}, 'user')
        assert state.speed == ''

    def test_observation_rules_sync_and_clear_by_source(self):
        previous = _generalState(comeFrom='FCST', observedTime='')
        state = _generalState(comeFrom='OBS', observedTime='')
        observationRules(state, previous, {'comeFrom'}, 'user')
        assert state.observedTime == '0810'

        # Switching away from OBS clears observedTime when it matches beginningTime suffix
        previous = state.snapshot()
        state.comeFrom = 'FCST'
        observationRules(state, previous, {'comeFrom'}, 'user')
        assert state.observedTime == ''

        # Editing observedTime directly preserves manual values
        state = _generalState(comeFrom='OBS', observedTime='0750')
        observationRules(state, state.snapshot(), {'comeFrom', 'observedTime'}, 'user')
        assert state.observedTime == '0750'

    def test_forecast_rules_sync_and_clear_on_overlap(self):
        previous = _generalState(hasForecast=False, forecastTime='')
        state = _generalState(hasForecast=True, forecastTime='')
        forecastRules(state, previous, {'hasForecast'}, 'overlap', hasDurations=True)
        assert state.forecastTime == '1210'

        previous = state.snapshot()
        state.hasForecast = False
        forecastRules(state, previous, {'hasForecast'}, 'overlap', hasDurations=True)
        assert state.forecastTime == ''


class TestSigmetConcreteRules:

    def test_description_and_phenomenon_options_by_designator(self):
        assert descriptionOptions('WS') == ('OBSC', 'EMBD', 'FRQ', 'SQL', 'SEV', 'HVY', 'RDOACT')
        assert descriptionOptions('WA') == ('ISOL', 'OCNL', 'FRQ', 'MOD')

        assert phenomenonOptions('WS', 'SEV') == ('TURB', 'ICE', 'ICE (FZRA)', 'MTW')
        assert phenomenonOptions('WA', 'MOD') == ('TURB', 'ICE', 'MTW')
        assert phenomenonOptions('WS', 'UNKNOWN') == ('TS', 'TSGR')
        assert phenomenonOptions('WA', 'UNKNOWN') == ('CB', 'TCU', 'TS', 'TSGR')

    def test_general_rules_update_phenomenon_and_flight_level_format(self):
        previous = _generalState()
        state = _generalState(description='SEV')

        generalRules(state, previous, {'description'}, 'user')

        assert state.phenomenon == 'TURB'
        assert state.flightLevelFormat == ''
        assert 'TOP' not in flightLevelFormats('TURB')

    def test_ash_rules_derive_is_eruption(self):
        state = SigmetAshState(
            sequence='1',
            beginningTime='100810',
            endingTime='101210',
            unit='KMH',
            phenomenon='CLD',
            direction='N',
            comeFrom='FCST',
        )
        ashRules(state, state.snapshot(), {'phenomenon'}, 'user', hasDurations=False)
        assert state.isEruption is False

        state.phenomenon = 'ERUPTION'
        ashRules(state, state.snapshot(), {'phenomenon'}, 'user', hasDurations=False)
        assert state.isEruption is True

    def test_typhoon_rules_recompute_forecast_only_on_user_edits(self):
        called = []

        def fakeCalc():
            called.append(True)
            return ('N2200', 'E11500')

        previous = _typhoonState(speed='10', forecastLatitude='', forecastLongitude='')
        state = _typhoonState(speed='20', forecastLatitude='', forecastLongitude='')
        typhoonRules(state, previous, {'speed'}, 'user', calcForecast=fakeCalc)
        assert called == [True]
        assert (state.forecastLatitude, state.forecastLongitude) == ('N2200', 'E11500')

        # Map/advisory updates never overwrite coordinates with calcForecast
        called.clear()
        mapState = _typhoonState(speed='20', forecastLatitude='N2300', forecastLongitude='E11600')
        typhoonRules(mapState, previous, {'speed', 'forecastLatitude', 'forecastLongitude'}, 'map', calcForecast=fakeCalc)
        assert called == []
        assert (mapState.forecastLatitude, mapState.forecastLongitude) == ('N2300', 'E11600')

    def test_custom_rules_filter_and_uppercase(self):
        assert filterCustomText('embd ts= #12/3') == 'EMBD TS 12/3'
        state = SigmetCustomState(sequence='1', beginningTime='100810', endingTime='101210', text='embd ts=')
        customRules(state, state.snapshot(), {'text'}, 'user')
        assert state.text == 'EMBD TS'

    def test_cancel_rules_fill_candidate_valid_and_sync_header(self):
        now = datetime.datetime(2026, 6, 10, 8, 0)

        def resolveValid(key):
            return '100930/101430' if key in (0, '2') else None

        def adjustBeginning(target, cancelBegin, cancelEnd):
            if cancelEnd:
                target.endingTime = cancelEnd
            if cancelBegin:
                target.beginningTime = adjustCancelBeginning(
                    cancelBegin,
                    now + datetime.timedelta(minutes=10),
                    target.endingTime,
                    now,
                ).strftime('%d%H%M')

        state = SigmetCancelState(
            sequence='1',
            beginningTime='100810',
            endingTime='101210',
            cancelIndex=0,
            cancelSequence='2',
            cancelBeginningTime='',
            cancelEndingTime='',
        )
        cancelRules(
            state,
            state.snapshot(),
            {'cancelIndex', 'cancelSequence'},
            'seed',
            resolveValid=resolveValid,
            adjustBeginning=adjustBeginning,
        )
        assert state.cancelBeginningTime == '100930'
        assert state.cancelEndingTime == '101430'
        assert state.endingTime == '101430'
        assert state.beginningTime == '100930'
