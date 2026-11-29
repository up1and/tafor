import ast
import dataclasses
import datetime
import pathlib

from tafor.core.taf.compose import completeGroupPeriod
from tafor.core.taf.rules import (
    formatTrendPeriod,
    groupPeriodRules,
    normalizePeriod,
    segmentRules,
    separatePeriod,
    trendRules,
)
from tafor.core.taf.spec import SpecFT24
from tafor.core.taf.states import SegmentState, TrendState
from tafor.core.utils.time import parsePeriod


def _baseState(**overrides):
    state = SegmentState(
        'MPS',
        wind='24008',
        gust='15',
        visibility='9999',
        weather='RA',
        weatherWithIntensity='-SHRA',
        cloud1='SCT020',
        cloud2='BKN030',
        cloud3='OVC040',
        cb='BKN025',
        isCavok=False,
        isNsc=False,
    )
    for key, value in overrides.items():
        setattr(state, key, value)
    return state


def _trendState(**overrides):
    state = TrendState(
        'MPS',
        wind='24008',
        gust='15',
        visibility='9999',
        weather='RA',
        weatherWithIntensity='-SHRA',
        cloud1='SCT020',
        cloud2='BKN030',
        cloud3='OVC040',
        cb='BKN025',
        isCavok=False,
        isNsc=False,
        isNosig=False,
        indicator='BECMG',
        atChecked=False,
        fmChecked=False,
        tlChecked=False,
        period='',
    )
    for key, value in overrides.items():
        setattr(state, key, value)
    return state


class TestPureModule:

    def test_rules_module_does_not_import_pyqt(self):
        rulesPath = pathlib.Path(__file__).resolve().parents[2] / 'tafor' / 'core' / 'taf' / 'rules.py'
        tree = ast.parse(rulesPath.read_text(encoding='utf-8'))

        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)

        assert all(not name.startswith('PyQt5') for name in imports)


class TestSegmentRules:

    def test_cavok_clears_nsc_and_weather_group(self):
        previous = _baseState(isNsc=True)
        state = _baseState(isCavok=True, isNsc=True)

        segmentRules(state, previous, {'isCavok'}, 'user')

        assert state.isCavok is True
        assert state.isNsc is False
        for key in ('visibility', 'weather', 'weatherWithIntensity', 'cloud1', 'cloud2', 'cloud3', 'cb'):
            assert getattr(state, key) == ''

    def test_nsc_clears_cavok_and_clouds_only(self):
        previous = _baseState(isCavok=True)
        state = _baseState(isCavok=True, isNsc=True)

        segmentRules(state, previous, {'isNsc'}, 'user')

        assert state.isCavok is False
        assert state.isNsc is True
        assert state.visibility == '9999'
        assert state.weather == 'RA'
        for key in ('cloud1', 'cloud2', 'cloud3', 'cb'):
            assert getattr(state, key) == ''

    def test_calm_wind_clears_gust(self):
        previous = _baseState()
        state = _baseState(wind='00000', gust='15')

        segmentRules(state, previous, {'wind'}, 'user')

        assert state.gust == ''

    def test_nsw_clears_weather_with_intensity(self):
        previous = _baseState()
        state = _baseState(weather='nsw', weatherWithIntensity='-SHRA')

        segmentRules(state, previous, {'weather'}, 'user')

        assert state.weatherWithIntensity == ''

    def test_vertical_visibility_clears_upper_clouds(self):
        previous = _baseState()
        state = _baseState(cloud1='VV005')

        segmentRules(state, previous, {'cloud1'}, 'user')

        assert state.cloud1 == 'VV005'
        assert state.cloud2 == ''
        assert state.cloud3 == ''
        assert state.cb == ''


class TestTrendRules:

    def test_separate_period_and_format_trend_period(self):
        assert separatePeriod('0915', '091') == '0915/'
        assert separatePeriod('0915', '0915/') == '0915'

        assert formatTrendPeriod('2400', atChecked=True) == '0000'
        assert formatTrendPeriod('2400', fmChecked=True, tlChecked=False) == '0000'
        assert formatTrendPeriod('0000', tlChecked=True, fmChecked=False) == '2400'
        assert formatTrendPeriod('2400', fmChecked=True, tlChecked=True) == '2400'

    def test_tempo_clears_at_and_resets_period(self):
        previous = _trendState(indicator='BECMG', atChecked=True, period='0915')
        state = _trendState(indicator='TEMPO', atChecked=True, period='0915')

        trendRules(state, previous, {'indicator'}, 'user')

        assert state.atChecked is False
        assert state.period == ''

    def test_at_and_fm_tl_mutual_exclusion(self):
        previous = _trendState(fmChecked=True, tlChecked=True, period='0915/1015')
        state = _trendState(atChecked=True, fmChecked=True, tlChecked=True, period='0915/1015')

        trendRules(state, previous, {'atChecked'}, 'user')

        assert state.atChecked is True
        assert state.fmChecked is False
        assert state.tlChecked is False
        assert state.period == ''

        previous = _trendState(atChecked=True, period='0915')
        state = _trendState(atChecked=True, fmChecked=True, period='0915')

        trendRules(state, previous, {'fmChecked'}, 'user')

        assert state.atChecked is False
        assert state.fmChecked is True
        assert state.period == ''

    def test_system_sync_with_same_snapshot_keeps_period(self):
        state = _trendState(fmChecked=True, tlChecked=True, period='0915/1015')
        previous = dataclasses.replace(state)

        trendRules(state, previous, {f.name for f in dataclasses.fields(state)}, 'system')

        assert state.period == '0915/1015'

    def test_user_typing_fm_tl_period_inserts_separator(self):
        previous = _trendState(fmChecked=True, tlChecked=True, period='091')
        state = _trendState(fmChecked=True, tlChecked=True, period='0915')

        trendRules(state, previous, {'period'}, 'user')

        assert state.period == '0915/'


class TestGroupPeriodRules:

    WINDOW = (datetime.datetime(2026, 8, 10, 12), datetime.datetime(2026, 8, 12, 0))

    def test_normalize_period_inserts_separator_and_handles_midnight(self):
        assert normalizePeriod('1012', '101', None) == '1012/'
        assert normalizePeriod('1012', '1012/', None) == '1012'
        assert normalizePeriod('1012/1200', '1012/120', self.WINDOW) == '1012/1124'
        assert normalizePeriod('1012/1124', '1012/112', self.WINDOW) == '1012/1124'

    def test_group_period_rules_completes_and_retries_after_refused_start(self):
        base = self.WINDOW[0]
        assert groupPeriodRules(
            '1012',
            '101',
            primaryDurations=self.WINDOW,
            indicator='BECMG',
            spec=SpecFT24,
            autoComplete=True,
            parseWindow=lambda text: parsePeriod(text, base),
        ) == completeGroupPeriod('1012', self.WINDOW, 'BECMG', SpecFT24)

        assert groupPeriodRules(
            '9999',
            '999',
            primaryDurations=self.WINDOW,
            indicator='BECMG',
            spec=SpecFT24,
            autoComplete=True,
            parseWindow=lambda text: parsePeriod(text, base),
        ) == '9999'

        # Replacing a refused 4-digit start still completes cleanly
        assert groupPeriodRules(
            '1014',
            '9999',
            primaryDurations=self.WINDOW,
            indicator='BECMG',
            spec=SpecFT24,
            autoComplete=True,
            parseWindow=lambda text: parsePeriod(text, base),
        ) == '1014/1015'

        # Deleting the slash back from a completed period does not re-complete
        assert groupPeriodRules(
            '1014',
            '1014/1015',
            primaryDurations=self.WINDOW,
            indicator='BECMG',
            spec=SpecFT24,
            autoComplete=True,
            parseWindow=lambda text: parsePeriod(text, base),
        ) == '1014'

    def test_group_period_rules_without_primary_window_leaves_text(self):
        assert groupPeriodRules(
            '1012',
            '101',
            primaryDurations=None,
            indicator='BECMG',
            spec=SpecFT24,
            autoComplete=True,
        ) == '1012'
