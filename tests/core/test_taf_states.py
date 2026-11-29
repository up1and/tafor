import datetime

import pytest

from tafor.core.taf.states import GroupState, PrimaryState, SegmentState, TemperatureState, TrendState
from tafor.core.taf.validator import SegmentFieldSchema, TemperatureFieldSchema


# One representative value per content field of SegmentState. "Acceptable"
# means "there is something to transmit", so any one of these alone is enough.
CONTENT = {
    'wind': '27010',
    'visibility': '5000',
    'weather': 'RA',
    'weatherWithIntensity': '-RA',
    'isCavok': True,
    'isNsc': True,
    'clouds': ['BKN010'],
}

# The CB layer is not a field of its own: it is an entry of `clouds`, marked
# by its 'CB' suffix.
CB_LAYER = ['BKN030CB']


def group(period='1012/1016', **fields):
    state = GroupState('MPS')
    state.period = period
    for name, value in fields.items():
        setattr(state, name, value)
    return state


def trend(period='1012/1016', **fields):
    state = TrendState('MPS')
    state.period = period
    for name, value in fields.items():
        setattr(state, name, value)
    return state


def tokens(**texts):
    """The parser's token dicts, as a lexed group hands them over."""
    return {key: {'text': text, 'error': []} for key, text in texts.items()}


def primary(**fields):
    """A primary that satisfies everything a test does not change."""
    state = PrimaryState('MPS')
    state.icao = 'ZSSS'
    state.date = '101200'
    state.period = '1012/1021'
    state.wind = '27010'
    state.visibility = '9999'
    state.clouds = ['SCT020']
    for name, value in fields.items():
        setattr(state, name, value)
    return state


def temperature(mode='max', value='12', time='1012'):
    state = TemperatureState(mode)
    state.value = value
    state.time = time
    return state


def temperatures(*pairs):
    """One group per (mode, value, time); '' for a field left blank."""
    return [temperature(*pair) for pair in pairs]


class TestComposeWeather:

    def test_wind_and_unit_are_joined(self):
        state = SegmentState('MPS')
        state.wind = '27010'
        assert state.composeWeather() == '27010MPS'

    def test_gust_is_inserted_after_the_wind(self):
        state = SegmentState('MPS')
        state.wind = '27010'
        state.gust = '25'
        assert state.composeWeather() == '27010G25MPS'

    def test_cavok_replaces_visibility_and_clouds(self):
        state = SegmentState('MPS')
        state.wind = '27010'
        state.visibility = '5000'
        state.clouds = ['BKN010']
        state.isCavok = True
        assert state.composeWeather() == '27010MPS CAVOK'

    def test_nsc_with_a_real_visibility_prints_nsc(self):
        state = SegmentState('MPS')
        state.wind = '27010'
        state.visibility = '5000'
        state.isNsc = True
        assert state.composeWeather() == '27010MPS 5000 NSC'

    def test_nsc_without_a_real_visibility_collapses_to_cavok(self):
        state = SegmentState('MPS')
        state.wind = '27010'
        state.isNsc = True
        assert state.composeWeather() == '27010MPS CAVOK'

        state.visibility = '9999'
        assert state.composeWeather() == '27010MPS CAVOK'

    def test_nsc_with_weather_prints_nsc(self):
        state = SegmentState('MPS')
        state.wind = '27010'
        state.weather = 'RA'
        state.isNsc = True
        assert state.composeWeather() == '27010MPS RA NSC'

    def test_clouds_are_ordered_by_height_not_by_row(self):
        state = SegmentState('MPS')
        state.clouds = ['OVC040', 'BKN010', 'SCT020']
        assert state.composeWeather() == 'BKN010 SCT020 OVC040'

    def test_the_cb_layer_takes_part_in_the_height_order(self):
        state = SegmentState('MPS')
        state.clouds = ['OVC040', 'BKN010CB']
        assert state.composeWeather() == 'BKN010CB OVC040'

    def test_an_unparsable_height_sorts_first(self):
        state = SegmentState('MPS')
        state.clouds = ['BKN010', 'VV///']
        assert state.composeWeather() == 'VV/// BKN010'


class TestPrimaryStateIsAcceptable:
    """The temperature groups are necessary conditions, all of them.

    The rule used to live in `TafPrimarySegment.hasAcceptableInput`, which read
    `all([date, period, wind] + [t.hasAcceptableInput() for t in self.temperatures])`.
    Extracting it into `PrimaryState` added `if t.value or t.time`, which turns
    "every group is filled" into "every *started* group is finished" -- and an
    `all()` over an empty sequence is True, so a TAF with no temperature at all
    was accepted. Restored 2026-09-18; see `.workbuddy/probe-6/`.
    """

    def test_a_complete_report_is_acceptable(self):
        assert primary(temperatures=temperatures(('max', '12', '1012'),
                                                 ('min', 'M03', '1015'))).isAcceptable() is True

    def test_no_temperature_group_at_all_is_not_acceptable(self):
        state = primary(temperatures=temperatures(('max', '', ''), ('min', '', '')))
        assert state.isAcceptable() is False

    def test_a_missing_temperature_group_is_not_acceptable(self):
        state = primary(temperatures=temperatures(('max', '12', '1012'), ('min', '', '')))
        assert state.isAcceptable() is False

    def test_a_half_filled_temperature_group_is_not_acceptable(self):
        # the pre-existing half of the rule: a started group has to be finished
        state = primary(temperatures=temperatures(('max', '12', '1012'), ('min', 'M03', '')))
        assert state.isAcceptable() is False

    def test_a_third_group_is_required_too(self):
        # the 30 hour spec offers three; every one of them counts
        state = primary(temperatures=temperatures(('max', '12', '1012'),
                                                  ('min', 'M03', '1015'),
                                                  ('max', '', '')))
        assert state.isAcceptable() is False

    def test_cancelling_needs_no_temperature(self):
        state = primary(modifier='CNL', sequence='AAA',
                        temperatures=temperatures(('max', '', ''), ('min', '', '')))
        assert state.isAcceptable() is True

    def test_an_amendment_needs_them_as_well(self):
        state = primary(modifier='AMD', sequence='AAA',
                        temperatures=temperatures(('max', '12', '1012'), ('min', '', '')))
        assert state.isAcceptable() is False


class TestGroupStateIsAcceptable:

    def test_a_period_alone_is_not_enough(self):
        assert group().isAcceptable() is False

    def test_content_alone_is_not_enough(self):
        assert group(period='', wind='27010').isAcceptable() is False

    def test_a_cb_layer_alone_is_enough(self):
        assert group(clouds=CB_LAYER).isAcceptable() is True

    @pytest.mark.parametrize('field', sorted(CONTENT))
    def test_any_single_content_field_is_enough(self, field):
        assert group(**{field: CONTENT[field]}).isAcceptable() is True

    @pytest.mark.parametrize('field', sorted(CONTENT))
    def test_a_blank_content_field_is_ignored(self, field):
        blank = '' if isinstance(CONTENT[field], str) else (False if CONTENT[field] is True else [])
        assert group(**{field: blank}).isAcceptable() is False


class TestTrendStateIsAcceptable:

    def test_nosig_is_acceptable_on_its_own(self):
        state = trend(period='', isNosig=True)
        assert state.isAcceptable() is True

    @pytest.mark.parametrize('field', sorted(CONTENT))
    def test_any_single_content_field_is_enough(self, field):
        assert trend(**{field: CONTENT[field]}).isAcceptable() is True

    def test_an_empty_trend_is_not_acceptable(self):
        assert trend(period='').isAcceptable() is False

    def test_a_cb_layer_alone_is_enough(self):
        assert trend(clouds=CB_LAYER).isAcceptable() is True

    @pytest.mark.parametrize('flag', ['atChecked', 'fmChecked', 'tlChecked'])
    def test_a_time_flag_demands_a_period(self, flag):
        assert trend(period='', wind='27010', **{flag: True}).isAcceptable() is False
        assert trend(period='1012/1016', wind='27010', **{flag: True}).isAcceptable() is True


class TestTrendStateFromTokens:
    """A parsed trend group's tokens, read into the state the form renders."""

    def test_nosig_is_carried_over(self):
        assert TrendState.fromTokens(tokens(nosig='NOSIG'), 'MPS', []).isNosig is True

    @pytest.mark.parametrize('sign', ['BECMG', 'TEMPO'])
    def test_the_sign_becomes_the_indicator(self, sign):
        assert TrendState.fromTokens(tokens(sign=sign), 'MPS', []).indicator == sign

    def test_fm_and_tl_share_one_period(self):
        state = TrendState.fromTokens(tokens(fmtl='FM0912 TL1016'), 'MPS', [])
        assert (state.fmChecked, state.tlChecked, state.atChecked) == (True, True, False)
        assert state.period == '0912/1016'

    @pytest.mark.parametrize('flag,prefix', [('atChecked', 'AT'), ('fmChecked', 'FM'), ('tlChecked', 'TL')])
    def test_a_single_time_keeps_its_prefix_as_the_flag(self, flag, prefix):
        state = TrendState.fromTokens(tokens(fmtl=prefix + '0912'), 'MPS', [])
        assert getattr(state, flag) is True
        assert state.period == '0912'

    def test_the_wind_loses_its_unit_and_keeps_the_gust_apart(self):
        state = TrendState.fromTokens(tokens(wind='24008G15MPS'), 'MPS', [])
        assert (state.wind, state.gust) == ('24008', '15')

    def test_the_wind_unit_comes_off_in_either_system(self):
        assert TrendState.fromTokens(tokens(wind='24008KT'), 'KT', []).wind == '24008'

    def test_weather_is_split_by_the_configured_phenomena(self):
        state = TrendState.fromTokens(tokens(weather='-RA BR'), 'MPS', ['RA'])
        assert state.weatherWithIntensity == '-RA'
        assert state.weather == 'BR'

    def test_an_unsigned_phenomenon_follows_the_settings(self):
        # 'RA' may be listed either way; the settings decide the box,
        # because only the box that lists it keeps it on the next collect().
        state = TrendState.fromTokens(tokens(weather='RA'), 'MPS', ['RA'])
        assert state.weatherWithIntensity == 'RA'

    def test_a_cb_layer_keeps_its_suffix(self):
        state = TrendState.fromTokens(tokens(cloud='SCT020 BKN030CB'), 'MPS', [])
        assert state.clouds == ['SCT020', 'BKN030CB']

    def test_a_towering_cumulus_layer_stays_a_layer(self):
        # The CB box re-suffixes what it holds with 'CB', so TCU cannot go
        # there without turning into CB on the way back to the message.
        state = TrendState.fromTokens(tokens(cloud='BKN030TCU'), 'MPS', [])
        assert state.clouds == ['BKN030TCU']

    def test_nsc_does_not_become_a_layer(self):
        state = TrendState.fromTokens(tokens(cloud='NSC'), 'MPS', [])
        assert state.isNsc is True
        assert state.clouds == []

    def test_sky_clear_stays_a_layer(self):
        # Only NSC has a box of its own; SKC would be lost if dropped here.
        state = TrendState.fromTokens(tokens(cloud='SKC'), 'MPS', [])
        assert state.clouds == ['SKC']
        assert state.isNsc is False

    def test_cavok_is_carried_over(self):
        assert TrendState.fromTokens(tokens(cavok='CAVOK'), 'MPS', []).isCavok is True


class TestStateClear:
    """`clear()` empties everything the state owns, derived window included.

    `PrimaryState` always reset `durations`; `GroupState` did not, so a cleared
    group kept a window describing a period it no longer had. Nothing read it
    while every clear also emptied the selection -- but "nothing reads it yet"
    is not a contract, and the two states should not differ on it.
    """

    WINDOW = (datetime.datetime(2026, 6, 10, 6), datetime.datetime(2026, 6, 10, 12))

    def test_a_cleared_group_drops_its_derived_window(self):
        state = group()
        state.durations = self.WINDOW
        state.clear()
        assert state.period == ''
        assert state.durations is None

    def test_a_cleared_primary_drops_its_derived_window(self):
        state = primary()
        state.durations = self.WINDOW
        state.clear()
        assert state.period == ''
        assert state.durations is None


class TestFieldSchemas:

    def test_partial_inputs_stay_on_state_while_excluded_from_composed_output(self):
        schema = SegmentFieldSchema(weathers=['NSW', 'BR'], intensityWeathers=['RA'])
        state = SegmentState(
            'MPS',
            wind='240',
            gust='1',
            visibility='500',
            weather='B',
            weatherWithIntensity='-R',
            cloud1='SCT02',
            cb='BKN03',
            schema=schema,
        )

        assert state.wind == '240'
        assert state.accepted('wind') == ''
        assert state.clouds == []
        assert state.composeWeather() == ''

        state.wind = '24010'
        state.cloud1 = 'SCT020'
        state.cb = 'BKN030'
        assert state.clouds == ['SCT020', 'BKN030CB']
        assert state.composeWeather() == '24010MPS SCT020 BKN030CB'

    def test_primary_schema_disallows_nsw_and_scopes_sequence_by_modifier(self):
        schema = SegmentFieldSchema(weathers=['NSW', 'BR'], intensityWeathers=['RA'], indicator='PRIMARY')
        state = PrimaryState('MPS', icao='ZSSS', schema=schema)
        state.date = '101200'
        state.period = '1012/1021'
        state.wind = '27010'
        state.visibility = '9999'
        state.cloud1 = 'SCT020'
        state.weather = 'NSW'
        state.sequence = 'AAA'
        state.temperatures = [
            TemperatureState('max', value='12', time='1012', schema=TemperatureFieldSchema()),
            TemperatureState('min', value='M03', time='1015', schema=TemperatureFieldSchema()),
        ]

        assert state.accepted('weather') == ''
        assert state.accepted('sequence') == ''

        state.modifier = 'AMD'
        assert state.accepted('sequence') == 'AAA'
        assert state.isAcceptable() is True

        state.modifier = 'COR'
        assert state.accepted('sequence') == ''
        assert state.isAcceptable() is False

        state.sequence = 'CCA'
        assert state.accepted('sequence') == 'CCA'
        assert state.isAcceptable() is True

    def test_group_and_trend_period_schemas(self):
        schema = SegmentFieldSchema(weathers=['NSW', 'BR'], intensityWeathers=['RA'])
        becmg = GroupState('MPS', indicator='BECMG', wind='24010', period='1012', schema=schema)
        assert becmg.accepted('period') == ''
        assert becmg.isAcceptable() is False
        assert becmg.composeMessage() == 'BECMG 24010MPS'

        becmg.period = '1012/1014'
        assert becmg.accepted('period') == '1012/1014'
        assert becmg.isAcceptable() is True

        fm = GroupState('MPS', indicator='FM', wind='24010', period='1012/1014', schema=schema)
        assert fm.accepted('period') == ''
        fm.period = '101200'
        assert fm.accepted('period') == '101200'

        trendState = TrendState('MPS', wind='24010', fmChecked=True, tlChecked=True, period='0915', schema=schema)
        assert trendState.accepted('period') == ''
        assert trendState.isAcceptable() is False

        trendState.period = '0915/1015'
        assert trendState.accepted('period') == '0915/1015'
        assert trendState.isAcceptable() is True
        assert trendState.composeMessage() == 'BECMG FM0915 TL1015 24010MPS'

    def test_temperature_schema_filters_partial_values(self):
        schema = TemperatureFieldSchema()
        temp = TemperatureState('max', value='M', time='101', schema=schema)

        assert temp.value == 'M'
        assert temp.time == '101'
        assert temp.accepted('value') == ''
        assert temp.accepted('time') == ''
        assert temp.isAcceptable() is False
        assert temp.composeMessage() == ''

        temp.value = 'M05'
        temp.time = '1012'
        assert temp.isAcceptable() is True
        assert temp.composeMessage() == 'TXM05/1012Z'

    def test_snapshot_returns_isolated_copy(self):
        segment = SegmentState('MPS', wind='27010', cloud1='SCT020')
        snap = segment.snapshot()
        segment.wind = '09010'
        assert snap.wind == '27010'

        temp = TemperatureState('max', value='12', time='1012')
        tempSnap = temp.snapshot()
        temp.value = '15'
        assert tempSnap.value == '12'
