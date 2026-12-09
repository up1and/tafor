import datetime

from tafor.core.taf.states import GroupState, PrimaryState, SegmentState, TemperatureState, TrendState
from tafor.core.taf.validator import (
    SegmentFieldSchema,
    checkCloud,
    checkFmOverlap,
    checkFmPeriod,
    checkGroupOverlap,
    checkGroupPeriod,
    checkGust,
    checkTemperature,
    checkTemperatureTime,
    checkTrendPeriod,
    checkWeather,
    parseTemperature,
)
from tafor.core.utils.time import parseTime


def primary(durations, period='1009/1018'):
    state = PrimaryState('MPS')
    state.period = period
    state.durations = durations
    return state


def group(durations, period='1012/1016', indicator='TEMPO'):
    state = GroupState('MPS', indicator=indicator)
    state.period = period
    state.durations = durations
    return state


DAY9 = datetime.datetime(2026, 6, 10, 9, 0)
DAY9_18 = (datetime.datetime(2026, 6, 10, 9, 0), datetime.datetime(2026, 6, 10, 18, 0))


def test_parse_temperature_negative():
    assert parseTemperature('M03') == -3


def test_parse_temperature_positive():
    assert parseTemperature('18') == 18


class TestCheckWeather:

    def test_thunderstorm_with_precipitation_conflicts(self):
        state = SegmentState('MPS')
        state.weather = 'TS'
        state.weatherWithIntensity = 'TSRA'
        assert checkWeather(state) == 'Weather phenomena conflict'

    def test_thunderstorm_with_rain_conflicts(self):
        state = SegmentState('MPS')
        state.weather = 'TS'
        state.weatherWithIntensity = '-RA'
        assert checkWeather(state) == 'Weather phenomena conflict'

    def test_thunderstorm_alone_passes(self):
        state = SegmentState('MPS')
        state.weather = 'TS'
        state.weatherWithIntensity = 'NSW'
        assert checkWeather(state) is None

    def test_empty_side_passes(self):
        state = SegmentState('MPS')
        state.weather = 'TS'
        assert checkWeather(state) is None

        state.weather = ''
        state.weatherWithIntensity = 'TSRA'
        assert checkWeather(state) is None


class TestCheckGust:

    def test_p49_always_allowed(self):
        state = SegmentState('MPS')
        state.wind = '0800'
        state.gust = 'P49'
        assert checkGust(state) is None

    def test_gust_below_threshold_rejected(self):
        state = SegmentState('MPS')
        state.wind = '0805'
        state.gust = '08'
        assert checkGust(state) == 'Gust speed must be greater than wind speed by at least 5'

    def test_gust_equal_to_wind_rejected(self):
        state = SegmentState('MPS')
        state.wind = '0810'
        state.gust = '10'
        assert checkGust(state) == 'Gust speed must be greater than wind speed by at least 5'

    def test_calm_wind_rejected(self):
        state = SegmentState('MPS')
        state.wind = '0800'
        state.gust = '30'
        assert checkGust(state) == 'Gust speed must be greater than wind speed by at least 5'

    def test_sufficient_gust_passes(self):
        state = SegmentState('MPS')
        state.wind = '0810'
        state.gust = '18'
        assert checkGust(state) is None


class TestCheckCloud:

    def test_duplicate_height_rejected(self):
        state = SegmentState('MPS')
        state.clouds = ['FEW030', 'SCT030']
        assert checkCloud(state, 'BKN030') == 'Cloud layers with different amounts should not share a height'

    def test_cb_and_cloud_oktas_exceed(self):
        state = SegmentState('MPS')
        state.clouds = ['SCT030', 'OVC030CB']
        assert checkCloud(state, 'FEW010') == 'Cloud cover cannot be more than 8 oktas at the same height'

    def test_lone_cb_at_any_height_passes(self):
        state = SegmentState('MPS')
        state.clouds = ['BKN030CB']
        assert checkCloud(state, 'OVC040') is None

    def test_editing_another_line_ignores_the_cb_self_oktas(self):
        # any ordinary row edit used to trip the okta check against the CB
        state = SegmentState('MPS')
        state.clouds = ['BKN040', 'BKN030CB']
        assert checkCloud(state, 'BKN040') is None

    def test_cb_plus_cloud_oktas_exceed(self):
        state = SegmentState('MPS')
        state.clouds = ['OVC030', 'SCT030CB']
        assert checkCloud(state, 'FEW010') == 'Cloud cover cannot be more than 8 oktas at the same height'

    def test_cloud_and_cb_at_the_same_height_pass(self):
        # a CB layer is an independent phenomena layer and may share the
        # height of an ordinary cloud layer
        state = SegmentState('MPS')
        state.clouds = ['SCT020', 'SCT020CB']
        assert checkCloud(state, 'SCT020') is None

    def test_different_cover_cb_at_the_same_height_passes(self):
        state = SegmentState('MPS')
        state.clouds = ['BKN020', 'SCT020CB']
        assert checkCloud(state, 'SCT020') is None

    def test_heavy_cb_flags_from_either_line(self):
        # the 8-okta cap still applies to a same-height cloud + CB pair,
        # no matter which line triggered the check
        state = SegmentState('MPS')
        state.clouds = ['OVC030', 'BKN030CB']
        assert checkCloud(state, 'FEW010') == 'Cloud cover cannot be more than 8 oktas at the same height'
        assert checkCloud(state, 'OVC030') == 'Cloud cover cannot be more than 8 oktas at the same height'

    def test_cb_and_cloud_at_the_same_height_still_exceed_oktas(self):
        state = SegmentState('MPS')
        state.clouds = ['OVC030', 'BKN030CB']
        assert checkCloud(state, 'FEW010') == 'Cloud cover cannot be more than 8 oktas at the same height'

    def test_featherweight_cb_still_exceeds_oktas_with_a_heavy_cloud(self):
        state = SegmentState('MPS')
        state.clouds = ['OVC030', 'FEW030CB']
        assert checkCloud(state, 'FEW010') == 'Cloud cover cannot be more than 8 oktas at the same height'

    def test_cloud_above_ovc_rejected(self):
        state = SegmentState('MPS')
        state.clouds = ['OVC030', 'BKN040']
        assert checkCloud(state, 'FEW010') == 'No cloud layer may be reported above an overcast layer'

    def test_ordinary_stacking_passes(self):
        state = SegmentState('MPS')
        state.clouds = ['FEW030']
        assert checkCloud(state, 'SCT040') is None

    def test_empty_line_value_passes(self):
        state = SegmentState('MPS')
        state.clouds = ['FEW030']
        assert checkCloud(state, '') is None


class TestCheckGroupPeriod:

    def test_within_primary_period_passes(self):
        error = checkGroupPeriod(
            group((datetime.datetime(2026, 6, 10, 10), datetime.datetime(2026, 6, 10, 16))),
            primary(DAY9_18), span=6)
        assert error is None

    def test_period_longer_than_span_rejected(self):
        error = checkGroupPeriod(
            group((datetime.datetime(2026, 6, 10, 10), datetime.datetime(2026, 6, 10, 17))),
            primary(DAY9_18), span=6)
        assert error == 'Change group time more than 6 hours'

    def test_start_before_primary_rejected(self):
        error = checkGroupPeriod(
            group((datetime.datetime(2026, 6, 10, 8, 30), datetime.datetime(2026, 6, 10, 12))),
            primary(DAY9_18), span=6)
        assert error == 'Start time of change group is not correct'

    def test_end_after_primary_rejected(self):
        error = checkGroupPeriod(
            group((datetime.datetime(2026, 6, 10, 15), datetime.datetime(2026, 6, 10, 19))),
            primary(DAY9_18), span=6)
        assert error == 'End time of change group is not correct'

    def test_becmg_may_not_end_with_primary(self):
        becmg = group((datetime.datetime(2026, 6, 10, 12), datetime.datetime(2026, 6, 10, 18)), indicator='BECMG')
        error = checkGroupPeriod(becmg, primary(DAY9_18), span=6)
        assert error == 'End time of change group is not correct'

        # The same period is fine as TEMPO. The indicator is read off the group
        # itself, so the two calls cannot disagree about which rule applies.
        tempo = group(becmg.durations, indicator='TEMPO')
        assert checkGroupPeriod(tempo, primary(DAY9_18), span=6) is None

    def test_missing_period_passes(self):
        empty = group(None, period='')
        assert checkGroupPeriod(empty, primary(DAY9_18), span=6) is None


class TestCheckGroupOverlap:

    def test_overlapping_siblings_rejected(self):
        error = checkGroupOverlap(
            group((datetime.datetime(2026, 6, 10, 10), datetime.datetime(2026, 6, 10, 12))),
            [group((datetime.datetime(2026, 6, 10, 11), datetime.datetime(2026, 6, 10, 13)))])
        assert error == 'Change group times overlap'

    def test_touching_groups_pass(self):
        # isOverlap only reports a positive intersection
        error = checkGroupOverlap(
            group((datetime.datetime(2026, 6, 10, 10), datetime.datetime(2026, 6, 10, 12))),
            [group((datetime.datetime(2026, 6, 10, 12), datetime.datetime(2026, 6, 10, 14)))])
        assert error is None

    def test_sibling_without_period_ignored(self):
        error = checkGroupOverlap(
            group((datetime.datetime(2026, 6, 10, 10), datetime.datetime(2026, 6, 10, 12))),
            [group(None)])
        assert error is None


class TestCheckFmPeriod:

    def test_start_inside_primary_passes(self):
        error = checkFmPeriod(
            group((datetime.datetime(2026, 6, 10, 12), datetime.datetime(2026, 6, 10, 12)), indicator='FM'),
            primary(DAY9_18))
        assert error is None

    def test_start_on_primary_end_rejected(self):
        error = checkFmPeriod(
            group((datetime.datetime(2026, 6, 10, 18), datetime.datetime(2026, 6, 10, 18)), indicator='FM'),
            primary(DAY9_18))
        assert error == 'Time of change group is not correct'

    def test_start_before_primary_rejected(self):
        error = checkFmPeriod(
            group((datetime.datetime(2026, 6, 10, 7), datetime.datetime(2026, 6, 10, 7)), indicator='FM'),
            primary(DAY9_18))
        assert error == 'Time of change group is not correct'

    def test_missing_durations_passes(self):
        assert checkFmPeriod(group(None, indicator='FM'), primary(None)) is None


class TestCheckFmOverlap:

    def test_instant_inside_sibling_rejected(self):
        error = checkFmOverlap(
            group((datetime.datetime(2026, 6, 10, 12), datetime.datetime(2026, 6, 10, 12)), indicator='FM'),
            [group((datetime.datetime(2026, 6, 10, 11), datetime.datetime(2026, 6, 10, 13)))])
        assert error == 'Change group times overlap'

    def test_instant_outside_siblings_passes(self):
        error = checkFmOverlap(
            group((datetime.datetime(2026, 6, 10, 12), datetime.datetime(2026, 6, 10, 12)), indicator='FM'),
            [group((datetime.datetime(2026, 6, 10, 13), datetime.datetime(2026, 6, 10, 15)))])
        assert error is None

    def test_instant_on_sibling_start_rejected(self):
        # FM bounds are inclusive, unlike checkGroupOverlap
        error = checkFmOverlap(
            group((datetime.datetime(2026, 6, 10, 13), datetime.datetime(2026, 6, 10, 13)), indicator='FM'),
            [group((datetime.datetime(2026, 6, 10, 13), datetime.datetime(2026, 6, 10, 15)))])
        assert error == 'Change group times overlap'


class TestCheckTemperatureTime:
    """Three rules for a temperature's time (core-taf-design.md §3.2):

      1. inside the validity period
      2. no two temperatures share an instant -- a TX and a TN never coincide
      3. two of the same mode never share a day -- FT30 is TX TN TX

    The check takes the raw material (`temperatures`, `durations`) rather than the
    two prepared lists the old signature wanted, so the sibling lists cannot be
    built from a different batch than the one being checked.
    """

    def temperature(self, mode='max', time=''):
        state = TemperatureState(mode)
        state.time = time
        return state

    def check(self, target, others=(), durations=DAY9_18):
        return checkTemperatureTime(target, [target] + list(others), durations)

    def test_empty_time_passes(self):
        assert self.check(self.temperature()) is None

    def test_missing_primary_period_rejected(self):
        assert self.check(self.temperature(time='1012'), durations=None) == 'The time of temperature is not correct'

    def test_unparsable_time_rejected(self):
        assert self.check(self.temperature(time='9999')) == 'The time of temperature is not correct'

    def test_time_inside_primary_passes(self):
        assert self.check(self.temperature(time='1012')) is None

    def test_the_period_bounds_themselves_pass(self):
        assert self.check(self.temperature(time='1009')) is None
        assert self.check(self.temperature(time='1018')) is None

    def test_time_outside_primary_rejected(self):
        assert self.check(self.temperature(time='1019')) == 'The time of temperature is not correct'

    def test_a_time_before_the_period_is_rejected(self):
        # 1008 is earlier than the period start, so it rolls to the next month
        assert self.check(self.temperature(time='1008')) == 'The time of temperature is not correct'

    def test_time_already_used_by_other_mode_rejected(self):
        # rule 2
        target = self.temperature('max', '1012')
        assert self.check(target, [self.temperature('min', '1012')]) == 'The time of temperature is not correct'

    def test_different_modes_may_share_a_day(self):
        # why rule 2 is about the instant while rule 3 is about the day
        target = self.temperature('max', '1012')
        assert self.check(target, [self.temperature('min', '1015')]) is None

    def test_same_day_as_same_mode_sibling_rejected(self):
        # rule 3: two TX may not share a day even at different hours
        target = self.temperature('max', '1012')
        assert self.check(target, [self.temperature('max', '1015')]) == 'The time of temperature is not correct'

    def test_the_third_group_of_a_thirty_hour_report(self):
        # FT30 is TX TN TX: the second TX has to move to the next day
        spanning = (datetime.datetime(2026, 6, 10, 9, 0), datetime.datetime(2026, 6, 11, 18, 0))
        first = self.temperature('max', '1012')
        second = self.temperature('min', '1015')

        third = self.temperature('max', '1018')
        assert self.check(third, [first, second], spanning) == 'The time of temperature is not correct'

        third.time = '1118'
        assert self.check(third, [first, second], spanning) is None

    def test_a_temperature_is_not_its_own_sibling(self):
        target = self.temperature('max', '1012')
        assert checkTemperatureTime(target, [target, target], DAY9_18) is None

    def test_a_sibling_with_an_unparsable_time_is_skipped(self):
        # a sibling that does not parse is not a clash, it is simply absent
        target = self.temperature('max', '1012')
        assert self.check(target, [self.temperature('max', '9999')]) is None

    def test_a_sibling_with_a_blank_time_is_skipped(self):
        target = self.temperature('max', '1012')
        assert self.check(target, [self.temperature('max', '')]) is None


class TestCheckTemperature:
    """Every max temperature must be strictly greater than every min temperature."""

    def temperature(self, mode='max', value=''):
        state = TemperatureState(mode)
        state.value = value
        return state

    def check(self, target, others=()):
        return checkTemperature(target, [target] + list(others))

    def test_max_above_min_passes(self):
        assert self.check(self.temperature('max', '12'), [self.temperature('min', 'M03')]) is None

    def test_max_equal_to_min_rejected(self):
        assert self.check(self.temperature('max', '10'), [self.temperature('min', '10')]) == 'The maximum temperature needs to be greater than the minimum temperature'

    def test_max_below_min_rejected(self):
        assert self.check(self.temperature('max', 'M05'), [self.temperature('min', '10')]) == 'The maximum temperature needs to be greater than the minimum temperature'

    def test_min_below_max_passes(self):
        assert self.check(self.temperature('min', 'M08'), [self.temperature('max', 'M05')]) is None

    def test_min_equal_to_max_rejected(self):
        assert self.check(self.temperature('min', 'M05'), [self.temperature('max', 'M05')]) == 'The minimum temperature needs to be less than the maximum temperature'

    def test_min_above_max_rejected(self):
        assert self.check(self.temperature('min', '02'), [self.temperature('max', 'M05')]) == 'The minimum temperature needs to be less than the maximum temperature'

    def test_empty_value_passes(self):
        assert self.check(self.temperature('max', ''), [self.temperature('min', '10')]) is None

    def test_no_other_value_passes(self):
        assert self.check(self.temperature('max', '10')) is None

    def test_blank_siblings_are_skipped(self):
        assert self.check(self.temperature('max', '10'), [self.temperature('min', '')]) is None

    def test_a_temperature_is_not_its_own_reference(self):
        target = self.temperature('max', '10')
        assert checkTemperature(target, [target, target]) is None

    def test_max_must_exceed_highest_min(self):
        target = self.temperature('max', '05')
        assert self.check(target, [self.temperature('min', '10'),
                                   self.temperature('min', 'M02')]) == 'The maximum temperature needs to be greater than the minimum temperature'
        assert self.check(self.temperature('max', '12'), [self.temperature('min', '10'),
                                                          self.temperature('min', 'M02')]) is None

    def test_min_must_be_below_lowest_max(self):
        target = self.temperature('min', '24')
        assert self.check(target, [self.temperature('max', '20'),
                                   self.temperature('max', '25')]) == 'The minimum temperature needs to be less than the maximum temperature'
        assert self.check(self.temperature('min', '18'), [self.temperature('max', '20'),
                                                          self.temperature('max', '25')]) is None

    def test_same_mode_temperatures_do_not_bound_each_other(self):
        assert self.check(self.temperature('max', '05'), [self.temperature('max', '10')]) is None
        assert self.check(self.temperature('max', '20'), [self.temperature('max', '20')]) is None
        assert self.check(self.temperature('min', '10'), [self.temperature('min', '05')]) is None


class TestCheckTrendPeriod:
    """checkTrendPeriod receives the raw trend group text from the
    TAF trend editor: 'HHMM' for AT/FM/TL groups and 'HHMM/HHMM' for FM+TL
    (see widgets/taf.py validatePeriod). parseTime resolves 4-digit groups
    against the real clock, so expectations are built relative to utcnow().
    """

    def now(self):
        return datetime.datetime.utcnow()

    def test_empty_passes(self):
        assert checkTrendPeriod('') is None

    def test_single_time_within_horizon_passes(self):
        value = (self.now() + datetime.timedelta(hours=1)).strftime('%H%M')
        assert checkTrendPeriod(value, now=self.now()) is None

    def test_single_time_beyond_horizon_rejected(self):
        value = (self.now() + datetime.timedelta(hours=5)).strftime('%H%M')
        assert checkTrendPeriod(value, now=self.now()) == 'Trend valid time is not correct'

    def test_span_within_two_hours_passes(self):
        start = (self.now() + datetime.timedelta(minutes=10)).strftime('%H%M')
        end = (self.now() + datetime.timedelta(hours=2)).strftime('%H%M')
        value = '{}/{}'.format(start, end)
        assert checkTrendPeriod(value, now=self.now()) is None

    def test_span_over_two_hours_rejected(self):
        start = (self.now() + datetime.timedelta(minutes=10)).strftime('%H%M')
        end = (self.now() + datetime.timedelta(minutes=140)).strftime('%H%M')
        value = '{}/{}'.format(start, end)
        assert checkTrendPeriod(value, now=self.now()) == 'Trend valid time is not correct'

    def test_end_text_before_start_text_is_rejected(self):
        # The validator bumps a non-increasing end by one day, which lands
        # the span far beyond the 2h limit
        start = (self.now() + datetime.timedelta(minutes=140)).strftime('%H%M')
        end = (self.now() + datetime.timedelta(minutes=30)).strftime('%H%M')
        value = '{}/{}'.format(start, end)
        assert checkTrendPeriod(value, now=self.now()) == 'Trend valid time is not correct'

    def test_unparseable_group_rejected(self):
        for value in ('1', '10', '102', '24 00'):
            assert checkTrendPeriod(value, now=self.now()) == 'Trend valid time is not correct'

    def test_unparseable_span_rejected(self):
        start = (self.now() + datetime.timedelta(minutes=10)).strftime('%H%M')
        for value in (start + '/1', start + '/10'):
            assert checkTrendPeriod(value, now=self.now()) == 'Trend valid time is not correct'

    def test_fm_tl_period_pattern_accepts_midnight_and_rejects_single_2400(self):
        schema = SegmentFieldSchema()
        state = TrendState('MPS', fmChecked=True, tlChecked=True)

        for valid in ('2200/2400', '2300/0030', '0915/1000', '0000/0100'):
            assert schema.isAcceptable('period', valid, state) is True

        for invalid in ('2400', '2400/0100', '2200/2401', '2200'):
            assert schema.isAcceptable('period', invalid, state) is False


class TestSegmentFieldSchemaWeather:

    def test_dirty_entries_are_ignored_without_regex_error(self):
        schema = SegmentFieldSchema(
            weathers=['+RA', '(BAD', '[X', '', 'FG', 'BR BCFG', 'TS'],
            intensityWeathers=['-RA', '(BAD', '[X', '', 'TS', 'TSRA'],
        )

        assert schema.isAcceptable('weather', 'FG') is True
        assert schema.isAcceptable('weather', 'BR BCFG') is True
        assert schema.isAcceptable('weather', '+RA') is False
        assert schema.isAcceptable('weather', '(BAD') is False

        assert schema.isAcceptable('weatherWithIntensity', 'TSRA') is True
        assert schema.isAcceptable('weatherWithIntensity', '-TSRA') is True
        assert schema.isAcceptable('weatherWithIntensity', '+TS') is True
        assert schema.isAcceptable('weatherWithIntensity', '(BAD') is False

    def test_empty_or_all_invalid_weather_lists_reject_inputs(self):
        schema = SegmentFieldSchema(
            weathers=['(BAD', '+'],
            intensityWeathers=['-RA', '[X'],
        )

        assert schema.isAcceptable('weather', 'FG') is False
        assert schema.isAcceptable('weatherWithIntensity', '-RA') is False
        assert schema.isAcceptable('weatherWithIntensity', '-') is False
        assert schema.isAcceptable('weatherWithIntensity', '+') is False


if __name__ == '__main__':
    import pytest
    pytest.main([__file__])
