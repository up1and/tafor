import datetime

from tafor.core.models import Trend
from tafor.core.parsers.metar import MetarParser
from tafor.core.taf import TafDraft, TrendDraft
from tafor.core.taf.spec import SpecFC, SpecFT24, SpecFT30


FROZEN = datetime.datetime(2026, 6, 10, 8, 0)


def draft(spec=SpecFC):
    return TafDraft(spec, now=lambda: FROZEN)


def ready(spec=SpecFC):
    """A draft with a complete primary and group state tree built without widgets."""
    return TafDraft(spec, unit='KT', icao='ZUUU', now=lambda: FROZEN)


class TestPeriodNavigation:

    def test_taf_is_the_report_at_the_current_offset(self):
        assert draft().taf().period() == '1009/1018'

    def test_prev_steps_one_report_back(self):
        d = draft()
        d.prev()

        assert d.offset == -1
        assert d.taf().period() == '1006/1015'

    def test_prev_stops_at_minus_two(self):
        d = draft()
        for _ in range(5):
            d.prev()

        assert d.offset == -2
        assert d.taf().period() == '1003/1012'

    def test_can_prev_until_minus_two(self):
        d = draft()
        assert d.hasPrevious()

        d.prev()
        assert d.hasPrevious()

        d.prev()
        assert not d.hasPrevious()

    def test_reset_goes_back_to_the_current_report(self):
        d = draft()
        d.prev()
        assert d.isBackdated()

        d.toCurrent()

        assert d.offset == 0
        assert not d.isBackdated()
        assert d.taf().period() == '1009/1018'

    def test_the_spec_decides_the_step(self):
        d = draft(SpecFT24)
        assert d.taf().period() == '1006/1106'

        d.prev()
        assert d.taf().period() == '1000/1024'


class TestGroupSelection:

    def test_toggle_selects_and_deselects(self):
        d = draft()

        assert d.toggle('BECMG', 1) is None
        assert d.selectedKeys() == (('BECMG', 1),)

        assert d.toggle('BECMG', 1) is None
        assert d.selectedKeys() == ()

    def test_active_groups_are_ordered_by_family(self):
        d = draft()
        for group in (('TEMPO', 1), ('BECMG', 1), ('FM', 1)):
            assert d.toggle(*group) is None

        assert d.selectedKeys() == (('FM', 1), ('BECMG', 1), ('TEMPO', 1))

    def test_a_family_must_be_contiguous_from_the_front(self):
        d = draft()

        assert d.toggle('BECMG', 2) == 'group_not_contiguous'
        assert d.selectedKeys() == ()

        assert d.toggle('BECMG', 1) is None
        assert d.toggle('BECMG', 2) is None
        assert d.selectedKeys() == (('BECMG', 1), ('BECMG', 2))

    def test_at_most_five_groups(self):
        d = draft()
        for group in (('FM', 1), ('BECMG', 1), ('BECMG', 2), ('BECMG', 3), ('TEMPO', 1)):
            assert d.toggle(*group) is None

        assert d.toggle('TEMPO', 2) == 'too_many_groups'
        assert d.selectedKeys() == (('FM', 1), ('BECMG', 1), ('BECMG', 2), ('BECMG', 3),
                                    ('TEMPO', 1))

    def test_deselecting_cascades_to_the_later_groups_of_the_family(self):
        d = draft()
        for group in (('BECMG', 1), ('BECMG', 2), ('BECMG', 3), ('TEMPO', 1)):
            d.toggle(*group)

        d.toggle('BECMG', 2)

        assert d.selectedKeys() == (('BECMG', 1), ('TEMPO', 1))

    def test_the_cascade_leaves_the_other_families_alone(self):
        d = draft()
        for group in (('FM', 1), ('TEMPO', 1), ('TEMPO', 2)):
            d.toggle(*group)

        d.toggle('FM', 1)

        assert d.selectedKeys() == (('TEMPO', 1), ('TEMPO', 2))

    def test_begin_empties_what_the_draft_holds(self):
        d = ready()
        d.prev()
        d.toggle('BECMG', 1)
        d.primary.period = '1006/1015'
        d.primary.durations = (FROZEN, FROZEN)
        d.groups[('BECMG', 1)].period = '1006/1015'

        d.clear()

        assert d.offset == 0
        assert d.selectedKeys() == ()
        assert d.primary.period == ''
        assert d.primary.durations is None
        assert d.groups[('BECMG', 1)].period == ''
        assert d.selectedStates() == []


class TestStateTreeOwnership:

    def test_draft_builds_primary_temperatures_and_all_groups_without_qt(self):
        d = TafDraft(
            SpecFC,
            unit='KT',
            icao='ZUUU',
            weathers=['BR', 'NSW'],
            intensityWeathers=['RA'],
            now=lambda: FROZEN,
        )

        assert d.primary.icao == 'ZUUU'
        assert d.primary.unit == 'KT'
        assert [t.mode for t in d.primary.temperatures] == ['max', 'min']
        assert [t.switchable for t in d.primary.temperatures] == [False, False]
        assert sorted(d.groups) == [
            ('BECMG', 1), ('BECMG', 2), ('BECMG', 3),
            ('FM', 1),
            ('TEMPO', 1), ('TEMPO', 2), ('TEMPO', 3),
        ]
        assert d.primary.isFieldAcceptable('weather', 'NSW') is False
        assert d.groups[('BECMG', 1)].isFieldAcceptable('weather', 'NSW') is True

    def test_30_hour_spec_builds_three_temperature_groups(self):
        d = TafDraft(SpecFT30, now=lambda: FROZEN)

        assert [t.mode for t in d.primary.temperatures] == ['max', 'min', 'max']
        assert [t.switchable for t in d.primary.temperatures] == [False, False, True]

    def test_families_combines_order_and_group_counts(self):
        assert TafDraft.families == {'FM': 1, 'BECMG': 3, 'TEMPO': 3}
        assert not hasattr(TafDraft, 'groupCounts')


class TestSelectedStates:
    """The draft answers "what is in this report" with states, not keys: the
    groups read each other's windows to make sense of their own periods."""

    def test_active_states_follow_the_selection_order(self):
        d = ready()
        for group in (('TEMPO', 1), ('BECMG', 1), ('BECMG', 2)):
            d.toggle(*group)

        assert [state.indicator for state in d.selectedStates()] == ['BECMG', 'BECMG', 'TEMPO']

    def test_a_family_narrows_the_lookup(self):
        d = ready()
        for group in (('BECMG', 1), ('TEMPO', 1)):
            d.toggle(*group)

        assert [state.indicator for state in d.selectedStates('BECMG')] == ['BECMG']
        assert d.selectedStates('FM') == []


class TestCompose:
    """The draft answers two questions on its own: what it is, and whether it
    could go. Both used to be the presenter's, assembled from the states there.
    """

    def filled(self):
        d = ready()
        p = d.primary
        p.icao = 'ZUUU'
        p.date = '100800'
        p.period = '1009/1018'
        p.durations = d.taf().durations()
        p.wind = '24008'
        p.visibility = '9999'
        p.clouds = ['SCT020']
        p.temperatures[0].value = '12'
        p.temperatures[0].time = '1012'
        p.temperatures[1].value = 'M03'
        p.temperatures[1].time = '1015'
        return d

    def test_the_draft_composes_its_own_heading_and_body(self):
        message = self.filled().compose()

        assert message.type == 'FC'
        assert message.heading == 'FC ZUUU 100800'
        assert message.text == 'TAF ZUUU 100800Z 1009/1018 24008KT 9999 SCT020 TX12/1012Z TNM03/1015Z='
        assert message.text.endswith('=')

    def test_missing_temperatures_make_the_draft_unacceptable(self):
        d = self.filled()
        d.primary.temperatures[1].value = ''

        assert d.isAcceptable() is False

    def test_an_unselected_group_stays_out_of_the_body(self):
        d = self.filled()

        assert 'BECMG' not in d.compose().text

    def test_a_selected_group_joins_the_body(self):
        d = self.filled()
        d.toggle('BECMG', 1)
        group = d.groups[('BECMG', 1)]
        group.period = '1012/1014'
        group.durations = (d.taf().durations()[0], d.taf().durations()[1])
        group.wind = '30010'

        assert 'BECMG 1012/1014' in d.compose().text

    def test_a_report_with_a_header_and_weather_is_acceptable(self):
        assert self.filled().isAcceptable() is True

    def test_an_empty_draft_is_not_acceptable(self):
        assert ready().isAcceptable() is False

    def test_a_selected_group_has_to_be_acceptable_too(self):
        d = self.filled()
        d.toggle('BECMG', 1)

        # the group has no period and no weather yet
        assert d.isAcceptable() is False


class TestTrendDraft:

    def test_builds_trend_state_and_schema_without_qt(self):
        d = TrendDraft(unit='KT', weathers=['BR', 'NSW'], intensityWeathers=['RA'])

        assert d.state.unit == 'KT'
        assert d.isAcceptable() is False
        assert d.state.isFieldAcceptable('weather', 'NSW') is True
        assert d.state.isFieldAcceptable('weatherWithIntensity', '-RA') is True
        assert d.state.isFieldAcceptable('weather', 'XX') is False

    def test_load_replaces_state_from_metar_tokens(self):
        d = TrendDraft(unit='MPS', weathers=['BR', 'NSW'], intensityWeathers=['RA'])
        parser = MetarParser('METAR ZJHK 210900Z 14004MPS 4500 TEMPO 24008G15MPS -RA BKN030CB=')

        loaded = d.load(parser.trends[0].tokens)

        assert loaded is d.state
        assert d.state.indicator == 'TEMPO'
        assert d.state.wind == '24008'
        assert d.state.gust == '15'
        assert d.state.weatherWithIntensity == '-RA'
        assert d.state.cb == 'BKN030'
        assert d.isAcceptable() is True

        message = d.compose()
        assert isinstance(message, Trend)
        assert message.text == 'TEMPO 24008G15MPS -RA BKN030CB='

    def test_clear_empties_trend_state(self):
        d = TrendDraft()
        d.state.isNosig = True
        assert d.isAcceptable() is True
        assert d.compose().text == 'NOSIG='

        d.clear()

        assert d.state.isNosig is False
        assert d.isAcceptable() is False


class TestHeadlessPipelineValidation:

    def test_taf_draft_edits_validates_and_composes_without_qt(self):
        d = TafDraft(SpecFC, unit='KT', icao='ZUUU', autoComplete=True, now=lambda: FROZEN)
        d.begin(period='1009/1018')
        notified = []
        d.notified.connect(notified.append)

        d.pipelines['primary'].edit({
            'date': '100800',
            'wind': '24008',
            'gust': '10',
            'visibility': '9999',
            'cloud1': 'SCT020',
            'cloud2': 'BKN020',
        })
        d.pipelines[('temp', 0)].edit({'value': '12', 'time': '1012'})
        d.pipelines[('temp', 1)].edit({'value': 'M03', 'time': '1015'})

        d.toggle('BECMG', 1)
        d.toggle('BECMG', 2)
        d.pipelines[('BECMG', 1)].edit({'period': '1011', 'wind': '30012'})
        assert d.groups[('BECMG', 1)].period == '1011/1012'
        assert d.pipelines[('BECMG', 1)].validate('period') == []

        d.pipelines[('BECMG', 2)].edit({'period': '1011/1013', 'wind': '32015'})

        messages = d.validate()
        assert 'Gust speed must be greater than wind speed by at least 5' in messages
        assert 'Cloud layers with different amounts should not share a height' in messages
        assert 'Change group times overlap' in messages
        assert notified == messages
        assert d.primary.gust == ''
        assert d.primary.cloud2 == ''
        assert d.groups[('BECMG', 1)].period == ''
        assert d.isAcceptable() is False

        d.pipelines[('BECMG', 1)].edit({'period': '1010/1011'})
        assert d.validate() == []
        assert d.isAcceptable() is True
        message = d.compose()
        assert 'BECMG 1010/1011 30012KT' in message.text
        assert 'BECMG 1011/1013 32015KT' in message.text

    def test_trend_draft_validates_period_without_qt(self):
        d = TrendDraft(now=lambda: FROZEN)
        notified = []
        d.notified.connect(notified.append)

        d.pipeline.edit({'indicator': 'BECMG', 'isCavok': True, 'atChecked': True})
        d.pipeline.edit({'period': '1400'})
        messages = d.validate()

        assert messages == ['Trend valid time is not correct']
        assert notified == messages
        assert d.state.period == ''
        assert d.isAcceptable() is False

        d.pipeline.edit({'period': '0930'})
        assert d.validate() == []
        assert d.isAcceptable() is True
        assert d.compose().text == 'BECMG AT0930 CAVOK='


class TestTemperaturePipeline:

    def test_switch_ignores_non_switchable_groups(self):
        d = TafDraft(SpecFT30, now=lambda: FROZEN)
        d.begin(period='1006/1112')

        assert d.pipelines[('temp', 0)].switch() == []
        assert d.pipelines[('temp', 1)].switch() == []
        assert [t.mode for t in d.primary.temperatures] == ['max', 'min', 'max']

    def test_switch_revalidates_siblings_and_clears_invalid_states(self):
        d = TafDraft(SpecFT30, now=lambda: FROZEN)
        d.begin(period='1006/1112')
        notified = []
        d.notified.connect(notified.append)

        d.pipelines[('temp', 0)].edit({'value': '20', 'time': '1012'})
        d.pipelines[('temp', 1)].edit({'value': '24', 'time': '1015'})
        d.pipelines[('temp', 2)].edit({'value': '25', 'time': '1110'})

        messages = d.pipelines[('temp', 2)].switch()

        assert d.primary.temperatures[2].mode == 'min'
        assert d.primary.temperatures[2].value == ''
        assert d.primary.temperatures[0].value == ''
        assert d.primary.temperatures[1].value == '24'
        assert len(messages) == 2
        assert notified == messages

    def test_switch_clears_same_day_same_mode_time_clash(self):
        d = TafDraft(SpecFT30, now=lambda: FROZEN)
        d.begin(period='1006/1112')

        d.pipelines[('temp', 0)].edit({'value': '20', 'time': '1012'})
        d.pipelines[('temp', 1)].edit({'value': '10', 'time': '1015'})
        d.pipelines[('temp', 2)].edit({'value': '08', 'time': '1018'})

        messages = d.pipelines[('temp', 2)].switch()

        assert d.primary.temperatures[2].mode == 'min'
        assert d.primary.temperatures[2].value == '08'
        assert d.primary.temperatures[2].time == ''
        assert d.primary.temperatures[0].time == '1012'
        assert d.primary.temperatures[1].time == '1015'
        assert messages == ['The time of temperature is not correct']

    def test_validate_rejects_min_above_lowest_max(self):
        d = TafDraft(SpecFT30, now=lambda: FROZEN)
        d.begin(period='1006/1112')

        d.pipelines[('temp', 0)].edit({'value': '20', 'time': '1012'})
        d.pipelines[('temp', 2)].edit({'value': '25', 'time': '1110'})
        d.pipelines[('temp', 1)].edit({'value': '24', 'time': '1015'})

        messages = d.pipelines[('temp', 1)].validate('value')

        assert d.primary.temperatures[1].value == ''
        assert d.primary.temperatures[0].value == '20'
        assert d.primary.temperatures[2].value == '25'
        assert messages == ['The minimum temperature needs to be less than the maximum temperature']

    def test_clearing_one_temperature_revalidates_siblings(self):
        d = TafDraft(SpecFT30, now=lambda: FROZEN)
        d.begin(period='1006/1112')

        d.pipelines[('temp', 0)].edit({'value': '20', 'time': '1012'})
        d.pipelines[('temp', 1)].edit({'value': '24', 'time': '1015'})
        d.pipelines[('temp', 2)].edit({'value': '', 'time': '1110'})

        messages = d.pipelines[('temp', 2)].validate('value')

        assert d.primary.temperatures[0].value == ''
        assert d.primary.temperatures[1].value == '24'
        assert len(messages) == 1

    def test_validate_cascades_between_max_and_min_groups(self):
        d = TafDraft(SpecFT30, now=lambda: FROZEN)
        d.begin(period='1006/1112')

        d.pipelines[('temp', 0)].edit({'value': '20', 'time': '1012'})
        d.pipelines[('temp', 1)].edit({'value': '18', 'time': '1015'})
        d.pipelines[('temp', 2)].edit({'value': '25', 'time': '1110'})
        assert d.pipelines[('temp', 1)].validate('value') == []

        d.pipelines[('temp', 1)].edit({'value': '24', 'time': '1015'})
        messages = d.pipelines[('temp', 0)].validate('value')

        assert d.primary.temperatures[0].value == ''
        assert d.primary.temperatures[1].value == '24'
        assert d.primary.temperatures[2].value == '25'
        assert messages == ['The maximum temperature needs to be greater than the minimum temperature']
