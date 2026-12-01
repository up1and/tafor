"""Direct tests for tafor/core/sigmet/states.py."""

import pytest

from tafor.core.sigmet.states import (
    MessageState,
    SigmetAshState,
    SigmetCancelState,
    SigmetCustomState,
    SigmetGeneralState,
    SigmetState,
    SigmetTyphoonState,
)
from tafor.core.sigmet.validator import SigmetFieldSchema

FIR = 'ZJSA'
HEADER_LINE = 'ZJSA SIGMET 2 VALID 100930/101430 ZJHK-'
HEADER_FIELDS = ['area', 'sign', 'sequence', 'beginningTime', 'endingTime', 'icao']


def headerFields(**fields):
    values = {
        'area': 'ZJSA',
        'sign': 'SIGMET',
        'sequence': '2',
        'beginningTime': '100930',
        'endingTime': '101430',
        'icao': 'ZJHK',
    }
    values.update(fields)
    return values


def message(**fields):
    return MessageState(**headerFields(**fields))


def general(**fields):
    defaults = headerFields(
        unit='KMH',
        description='SEV',
        phenomenon='TS',
        comeFrom='OBS',
        observedTime='100800',
        flightLevelBase='80',
        flightLevelTop='120',
        direction='NE',
        speed='25',
        intensityChange='NC',
    )
    defaults.update(fields)
    return SigmetGeneralState(**defaults)


def typhoon(length='KM', **fields):
    defaults = headerFields(
        designator='WC',
        unit='KMH',
        length=length,
        phenomenon='TC',
        name='SALLY',
        currentLatitude='N1800',
        currentLongitude='E11500',
        top='500',
        comeFrom='OBS',
        observedTime='100800',
        direction='W',
        speed='20',
        intensityChange='NC',
    )
    defaults.update(fields)
    return SigmetTyphoonState(**defaults)


def ash(**fields):
    defaults = headerFields(
        designator='WV',
        unit='KMH',
        phenomenon='ASH',
        name='ASHVAL',
        currentLatitude='N1500',
        currentLongitude='E07348',
        flightLevelBase='310',
        flightLevelTop='450',
        comeFrom='OBS',
        observedTime='100800',
        direction='ESE',
        speed='65',
        intensityChange='NC',
    )
    defaults.update(fields)
    return SigmetAshState(**defaults)


def cancel(**fields):
    defaults = headerFields(
        cancelSequence='1',
        cancelBeginningTime='100930',
        cancelEndingTime='101430',
    )
    defaults.update(fields)
    return SigmetCancelState(**defaults)


def custom(**fields):
    defaults = headerFields(text='TS OBS')
    defaults.update(fields)
    return SigmetCustomState(**defaults)


class TestMessageStateHeader:

    def test_compose_header_produces_the_first_line_with_a_trailing_dash(self):
        assert message().composeHeader() == HEADER_LINE

    def test_a_complete_header_is_acceptable(self):
        assert message().hasAcceptableHeader() is True

    @pytest.mark.parametrize('field', HEADER_FIELDS)
    def test_any_blank_field_is_not_acceptable(self, field):
        assert message(**{field: ''}).hasAcceptableHeader() is False

    def test_clear_resets_every_header_field(self):
        state = message()
        state.clear()
        for field in HEADER_FIELDS:
            assert getattr(state, field) == ''

    def test_message_state_tracks_designator_with_ws_default(self):
        assert MessageState().designator == 'WS'
        assert MessageState(designator='WC').designator == 'WC'

    def test_clear_preserves_selected_designator(self):
        state = message(designator='WC')
        state.clear()
        assert state.designator == 'WC'


class TestSigmetStateHelpers:

    def test_observation_wording_follows_come_from(self):
        state = SigmetState(**headerFields(unit='KMH'))
        state.comeFrom = 'OBS'
        state.observedTime = '100800'
        assert state.observation() == 'OBS AT 100800Z'

        state.comeFrom = 'FCST'
        state.observedTime = '101000'
        assert state.observation() == 'FCST AT 101000Z'

    def test_an_observation_without_a_time_composes_nothing(self):
        state = SigmetState(**headerFields(unit='KMH'))
        state.comeFrom = 'OBS'
        assert state.observation() == ''

    def test_a_forecast_without_a_time_degrades_to_the_come_from(self):
        state = SigmetState(**headerFields(unit='KMH'))
        state.comeFrom = 'FCST'
        assert state.observation() == 'FCST'

    def test_stationary_wins_over_any_speed(self):
        state = SigmetState(**headerFields(unit='KMH'))
        state.direction = 'STNR'
        state.speed = '25'
        assert state.movement() == 'STNR'

    def test_movement_without_a_speed_is_none(self):
        state = SigmetState(**headerFields(unit='KMH'))
        state.direction = 'NE'
        assert state.movement() is None

    def test_movement_casts_the_speed_and_appends_the_unit(self):
        state = SigmetState(**headerFields(unit='KMH'))
        state.direction = 'NE'
        state.speed = '25'
        assert state.movement() == 'MOV NE 25KMH'

    @pytest.mark.parametrize('base, top, expected', [
        ('80', '120', 'FL080/120'),
        ('80', '', 'FL080'),
        ('', '120', 'FL120'),
        ('', '', ''),
    ])
    def test_flight_level_without_a_format(self, base, top, expected):
        state = SigmetState(**headerFields(unit='KMH'))
        state.flightLevelBase = base
        state.flightLevelTop = top
        assert state.flightLevel() == expected

    @pytest.mark.parametrize('format, expected', [
        ('TOP', 'TOP FL120'),
        ('TOP ABV', 'TOP ABV FL120'),
        ('BLW', 'BLW FL120'),
    ])
    def test_top_family_formats_use_the_top(self, format, expected):
        state = SigmetState(**headerFields(unit='KMH'))
        state.flightLevelFormat = format
        state.flightLevelTop = '120'
        assert state.flightLevel() == expected

    def test_the_abv_format_uses_the_base(self):
        state = SigmetState(**headerFields(unit='KMH'))
        state.flightLevelFormat = 'ABV'
        state.flightLevelBase = '80'
        assert state.flightLevel() == 'ABV FL080'

    def test_the_sfc_format_uses_the_top(self):
        state = SigmetState(**headerFields(unit='KMH'))
        state.flightLevelFormat = 'SFC'
        state.flightLevelTop = '450'
        assert state.flightLevel() == 'SFC/FL450'


class TestSigmetGeneralState:

    def test_compose_message_interpolates_the_location_and_keeps_the_movement(self):
        messageText = general().composeMessage(FIR, {'location': 'N2000 E11000'})
        assert messageText == '\n'.join([
            HEADER_LINE,
            'ZJSA SEV TS OBS AT 100800Z N2000 E11000 FL080/120 MOV NE 25KMH NC=',
        ])

    def test_a_missing_location_key_drops_the_area_without_leaving_a_gap(self):
        messageText = general().composeMessage(FIR, {})
        assert messageText == '\n'.join([
            HEADER_LINE,
            'ZJSA SEV TS OBS AT 100800Z FL080/120 MOV NE 25KMH NC=',
        ])

    def test_compose_message_in_forecast_mode_swaps_movement_for_the_forecast_tail(self):
        locations = {'location': 'N2000 E11000', 'forecastLocation': 'N2100 E11100'}
        messageText = general(hasForecast=True, forecastTime='101000').composeMessage(FIR, locations)
        assert messageText == '\n'.join([
            HEADER_LINE,
            'ZJSA SEV TS OBS AT 100800Z N2000 E11000 FL080/120 NC FCST AT 101000Z N2100 E11100=',
        ])

    def test_a_complete_state_is_acceptable(self):
        assert general().isAcceptable() is True

    def test_a_state_without_a_hazard_is_not_acceptable(self):
        assert general(description='', phenomenon='').isAcceptable() is False

    def test_a_state_without_a_flight_level_is_not_acceptable(self):
        state = general(flightLevelBase='', flightLevelTop='', flightLevelFormat='')
        assert state.isAcceptable() is False

    def test_a_state_without_a_movement_is_not_acceptable(self):
        assert general(direction='', speed='').isAcceptable() is False

    def test_an_observation_needs_a_time(self):
        assert general(observedTime='').isAcceptable() is False

    def test_forecast_mode_demands_the_forecast_time(self):
        assert general(hasForecast=True, forecastTime='').isAcceptable() is False
        assert general(hasForecast=True, forecastTime='101000').isAcceptable() is True

    def test_clear_resets_its_fields_and_header_but_keeps_the_unit(self):
        state = general(hasForecast=True, forecastTime='101000')
        state.clear()
        assert state.description == ''
        assert state.phenomenon == ''
        assert state.observedTime == ''
        assert state.flightLevelTop == ''
        assert state.direction == ''
        assert state.hasForecast is False
        assert state.sequence == ''
        assert state.unit == 'KMH'


class TestSigmetTyphoonState:

    def test_flight_level_overrides_the_base_machinery(self):
        state = typhoon(flightLevelFormat='ABV', flightLevelBase='080')
        assert state.flightLevel() == 'TOP FL500'

    def test_compose_message_in_polygon_mode_interpolates_the_location(self):
        messageText = typhoon().composeMessage(FIR, {'location': 'N2000 E11000'})
        assert messageText == '\n'.join([
            HEADER_LINE,
            'ZJSA TC SALLY PSN N1800 E11500 CB OBS AT 100800Z N2000 E11000 TOP FL500 MOV W 20KMH NC=',
        ])

    def test_compose_message_in_circle_mode_describes_the_radius(self):
        messageText = typhoon(mode='circle', radius='200').composeMessage(FIR, {})
        assert messageText == '\n'.join([
            HEADER_LINE,
            'ZJSA TC SALLY PSN N1800 E11500 CB OBS AT 100800Z WI 200KM OF TC CENTRE TOP FL500 MOV W 20KMH NC=',
        ])

    def test_the_circle_radius_uses_the_configured_length_unit(self):
        messageText = typhoon(length='NM', mode='circle', radius='200').composeMessage(FIR, {})
        assert 'WI 200NM OF TC CENTRE' in messageText

    def test_compose_message_branches_on_the_forecast_position_not_forecast_mode(self):
        state = typhoon(forecastTime='101000', forecastLatitude='N1740', forecastLongitude='E11430')
        assert state.forecastPosition() == 'FCST AT 101000Z TC CENTRE PSN N1740 E11430'
        messageText = state.composeMessage(FIR, {'location': 'N2000 E11000'})
        assert messageText == '\n'.join([
            HEADER_LINE,
            'ZJSA TC SALLY PSN N1800 E11500 CB OBS AT 100800Z N2000 E11000 TOP FL500 NC FCST AT 101000Z TC CENTRE PSN N1740 E11430=',
        ])

    def test_a_complete_state_is_acceptable(self):
        assert typhoon().isAcceptable() is True

    @pytest.mark.parametrize('field', ['phenomenon', 'name', 'currentLatitude', 'currentLongitude', 'top'])
    def test_a_missing_required_field_is_not_acceptable(self, field):
        assert typhoon(**{field: ''}).isAcceptable() is False

    def test_circle_mode_demands_a_radius(self):
        assert typhoon(mode='circle').isAcceptable() is False
        assert typhoon(mode='circle', radius='200').isAcceptable() is True

    def test_forecast_mode_demands_the_forecast_position(self):
        state = typhoon(hasForecast=True, forecastTime='')
        assert state.isAcceptable() is False

    def test_without_forecast_mode_a_missing_movement_is_rejected(self):
        state = typhoon(forecastTime='101000', forecastLatitude='N1740',
                        forecastLongitude='E11430', direction='', speed='')
        assert state.isAcceptable() is False

    def test_calc_forecast_position_needs_time_speed_and_direction(self):
        assert typhoon(forecastTime='').calcForecastPosition() is None
        assert typhoon(speed='').calcForecastPosition() is None
        assert typhoon(direction='STNR').calcForecastPosition() is None

    def test_calc_forecast_position_needs_a_time_basis(self):
        state = typhoon(forecastTime='101000', observedTime='', beginningTime='')
        assert state.calcForecastPosition() is None

    def test_calc_forecast_position_smoke(self):
        assert typhoon(forecastTime='101000').calcForecastPosition()

    def test_clear_resets_its_fields_and_the_mode(self):
        state = typhoon(mode='circle', radius='200', name='SALLY')
        state.clear()
        assert state.name == ''
        assert state.top == ''
        assert state.mode == 'polygon'
        assert state.sequence == ''
        assert state.designator == 'WC'
        assert state.unit == 'KMH'


class TestSigmetAshState:

    def test_an_eruption_composes_the_cld_position(self):
        messageText = ash().composeMessage(FIR, {'location': 'N2000 E11000'})
        assert messageText == '\n'.join([
            HEADER_LINE,
            'ZJSA VA ASH MT ASHVAL PSN N1500 E07348 VA CLD OBS AT 100800Z N2000 E11000 FL310/450 MOV ESE 65KMH NC=',
        ])

    def test_a_non_eruption_degrades_the_position_to_the_observation(self):
        messageText = ash(isEruption=False).composeMessage(FIR, {'location': 'N2000 E11000'})
        assert messageText == '\n'.join([
            HEADER_LINE,
            'ZJSA VA ASH OBS AT 100800Z N2000 E11000 FL310/450 MOV ESE 65KMH NC=',
        ])

    def test_an_eruption_demands_the_volcano_position(self):
        assert ash(currentLatitude='', currentLongitude='').isAcceptable() is False

    def test_a_non_eruption_needs_no_coordinates(self):
        assert ash(isEruption=False, currentLatitude='', currentLongitude='').isAcceptable() is True

    def test_the_phenomenon_and_name_are_not_required(self):
        assert ash(phenomenon='', name='').isAcceptable() is True

    def test_forecast_mode_demands_the_forecast_time(self):
        assert ash(hasForecast=True, forecastTime='').isAcceptable() is False

    def test_forecast_mode_demands_the_flight_level(self):
        assert ash(hasForecast=True, forecastTime='101000').isAcceptable() is True
        state = ash(hasForecast=True, forecastTime='101000',
                    flightLevelBase='', flightLevelTop='')
        assert state.isAcceptable() is False

    def test_clear_resets_its_fields_and_eruption_defaults_back_on(self):
        state = ash(isEruption=False, name='ASHVAL')
        state.clear()
        assert state.name == ''
        assert state.currentLatitude == ''
        assert state.isEruption is True
        assert state.sequence == ''
        assert state.designator == 'WV'
        assert state.unit == 'KMH'


class TestSigmetCancelState:

    def test_compose_message_cancels_by_sign_and_sequence(self):
        messageText = cancel().composeMessage(FIR)
        assert messageText == '\n'.join([
            HEADER_LINE,
            'ZJSA CNL SIGMET 1 100930/101430=',
        ])

    def test_a_complete_state_is_acceptable(self):
        assert cancel().isAcceptable() is True

    @pytest.mark.parametrize('field', ['cancelSequence', 'cancelBeginningTime', 'cancelEndingTime'])
    def test_a_missing_cancel_field_is_not_acceptable(self, field):
        assert cancel(**{field: ''}).isAcceptable() is False

    def test_clear_resets_its_fields(self):
        state = cancel()
        state.clear()
        assert state.cancelSequence == ''
        assert state.cancelBeginningTime == ''
        assert state.cancelEndingTime == ''
        assert state.sequence == ''


class TestSigmetCustomState:

    def test_compose_message_joins_the_free_text(self):
        messageText = custom().composeMessage(FIR)
        assert messageText == '\n'.join([
            HEADER_LINE,
            'ZJSA TS OBS=',
        ])

    def test_an_empty_text_is_not_acceptable(self):
        assert custom(text='').isAcceptable() is False

    def test_a_filled_text_is_acceptable(self):
        assert custom().isAcceptable() is True

    def test_clear_resets_its_fields(self):
        state = custom()
        state.clear()
        assert state.text == ''
        assert state.sequence == ''


class TestSigmetFieldSchema:

    def test_partial_inputs_stay_on_state_while_excluded_from_composed_output(self):
        schema = SigmetFieldSchema()
        state = general(
            observedTime='10',
            flightLevelFormat='TOP',
            flightLevelTop='50',
            direction='NE',
            speed='0',
            schema=schema,
        )

        assert state.observedTime == '10'
        assert state.accepted('observedTime') == ''
        assert state.accepted('flightLevelTop') == ''
        assert state.accepted('speed') == ''
        assert state.observation() == ''
        assert state.flightLevel() == ''
        assert state.movement() is None
        assert state.isAcceptable() is False

        state.observedTime = '1008'
        state.flightLevelTop = '120'
        state.speed = '25'
        assert state.observation() == 'OBS AT 1008Z'
        assert state.flightLevel() == 'TOP FL120'
        assert state.movement() == 'MOV NE 25KMH'
        assert state.isAcceptable() is True

    def test_typhoon_schema_filters_partial_coordinates_top_and_radius(self):
        schema = SigmetFieldSchema()
        state = typhoon(
            currentLatitude='N2',
            top='99',
            mode='circle',
            radius='0',
            observedTime='0800',
            schema=schema,
        )

        assert state.accepted('currentLatitude') == ''
        assert state.accepted('top') == ''
        assert state.accepted('radius') == ''
        assert state.isAcceptable() is False

        state.currentLatitude = 'N2000'
        state.top = '420'
        state.radius = '200'
        assert state.isAcceptable() is True
        assert 'WI 200KM OF TC CENTRE' in state.composeMessage(FIR, {})

    def test_cancel_and_custom_schema_strip_without_mutating_raw_input(self):
        schema = SigmetFieldSchema()
        cancelState = cancel(cancelSequence=' 2 ', schema=schema)
        assert cancelState.cancelSequence == ' 2 '
        assert cancelState.accepted('cancelSequence') == '2'
        assert cancelState.isAcceptable() is True
        assert 'CNL SIGMET 2 100930/101430=' in cancelState.composeMessage(FIR)

        customState = custom(text='  TS OBS  ', schema=schema)
        assert customState.text == '  TS OBS  '
        assert customState.accepted('text') == 'TS OBS'
        assert customState.isAcceptable() is True
        assert 'ZJSA TS OBS=' in customState.composeMessage(FIR)

    def test_snapshot_isolates_state(self):
        state = general(schema=SigmetFieldSchema())
        snap = state.snapshot()

        state.beginningTime = '101000'
        assert snap.beginningTime == '100930'
