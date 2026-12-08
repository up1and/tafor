import datetime

import pytest

from tafor.core.geometry.sketch import (
    CircleSketch, CorridorSketch, EntireSketch, LineSketch, PolygonSketch,
    RectangularSketch,
)
from tafor.core.models import Sigmet
from tafor.core.parsers import SigmetParser
from tafor.core.sigmet.compose import (
    adjustCancelBeginning, category, composeHeading, formatLocation, nextSequence,
    typhoonCircleFeature, validDuration, validPeriod,
)
from tafor.core.states import SigmetMonitorService, SigmetMonitorState

NOW = datetime.datetime(2026, 8, 23, 12, 0)
PERIOD_START = datetime.datetime(2026, 8, 23, 12, 10)


def test_compose_heading():
    now = datetime.datetime(2026, 8, 23, 12, 5)

    assert composeHeading('WS', 'NT36', 'YUSO', now) == 'WSNT36 YUSO 231205'
    assert composeHeading('WS', '', 'YUSO', now) == 'WS YUSO 231205'


def test_category_files_wa_under_airmet():
    assert category('WA') == 'AIRMET'


def test_category_files_the_other_designators_under_sigmet():
    assert category('WS') == 'SIGMET'
    assert category('WC') == 'SIGMET'
    assert category('WV') == 'SIGMET'


def test_valid_duration():
    assert validDuration('WS') == 4
    assert validDuration('WC') == 6
    assert validDuration('WV') == 6
    assert validDuration('WA') == 4

    with pytest.raises(KeyError):
        validDuration('XX')


def test_next_sequence_ignores_yesterday_and_midnight():
    today = datetime.datetime(2026, 8, 23, 12)
    entries = [
        'WSNT36 YUSO 231200',   # issued today, counted
        'WSNT36 YUSO 221200',   # issued yesterday, ignored
        'WSNT36 YUSO 230000',   # issued at 0000, ignored
        'WSNT36 YUSO',          # no issue time, counted
    ]

    assert nextSequence(entries, today) == 3
    assert nextSequence([], today) == 1


def test_next_sequence_ignores_yesterday_and_midnight_for_feed_text():
    today = datetime.datetime(2026, 8, 23, 12)
    entries = [
        'ZJSA SIGMET 1 VALID 222355/230355 ZJHK-\nZJSA SANYA FIR OBSC TS=',   # yesterday VALID start, ignored
        'ZJSA SIGMET 2 VALID 230000/230400 ZJHK-\nZJSA SANYA FIR OBSC TS=',   # 0000 VALID start, ignored
        'ZJSA SIGMET 1 VALID 230100/230500 ZJHK-\nZJSA SANYA FIR OBSC TS=',   # today VALID start, counted
        # Today's CNL referencing yesterday's valid window must still count as today's report
        'ZJSA SIGMET 2 VALID 230010/230355 ZJHK-\nZJSA SANYA FIR CNL SIGMET 1 222355/230355=',
    ]

    assert nextSequence(entries, today) == 3


def test_valid_period_wc_uses_next_full_hour():
    now = datetime.datetime(2026, 8, 23, 12, 3)

    start, end = validPeriod('WC', 6, now)

    assert start == datetime.datetime(2026, 8, 23, 13, 0)
    assert end == datetime.datetime(2026, 8, 23, 19, 0)


def test_valid_period_others_ceil_to_ten_minutes():
    now = datetime.datetime(2026, 8, 23, 12, 3)

    start, end = validPeriod('WS', 4, now)

    assert start == datetime.datetime(2026, 8, 23, 12, 10)
    assert end == datetime.datetime(2026, 8, 23, 16, 10)


def test_adjust_cancel_beginning_uses_later_input_within_12h():
    beginning = adjustCancelBeginning('231300', PERIOD_START, '231600', NOW)

    assert beginning == datetime.datetime(2026, 8, 23, 13, 0)


def test_adjust_cancel_beginning_backs_off_from_ending():
    beginning = adjustCancelBeginning('231300', PERIOD_START, '231300', NOW)

    assert beginning == datetime.datetime(2026, 8, 23, 12, 50)


def test_adjust_cancel_beginning_keeps_period_start_beyond_12h():
    beginning = adjustCancelBeginning('240100', PERIOD_START, '231600', NOW)

    assert beginning == PERIOD_START


def test_adjust_cancel_beginning_keeps_period_start_when_input_earlier():
    beginning = adjustCancelBeginning('231205', PERIOD_START, '231600', NOW)

    assert beginning == PERIOD_START


def test_polygon_text_lists_points_then_prepends_wi_when_done():
    sketch = PolygonSketch('initial')
    assert formatLocation(sketch, None) == ''

    sketch.addPoint((110.0, 20.0))
    sketch.addPoint((111.0, 21.0))
    assert formatLocation(sketch, None) == 'N2000 E11000 - N2100 E11100'

    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 21.0), (112.0, 20.0)])
    assert formatLocation(sketch, None) == 'WI N2000 E11000 - N2100 E11100 - N2000 E11200'


def test_line_text_reports_boundary_parallel_lines():
    sketch = LineSketch('initial')
    sketch.restore(coordinates=[(0.0, 0.0), (10.0, 0.0), (10.0, 5.0), (0.0, 5.0)])
    fir = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]

    assert formatLocation(sketch, fir) == 'S OF LINE N0500 E01000 - N0500 E00000'


def test_line_text_in_progress_lists_points():
    sketch = LineSketch('initial')
    sketch.addPoint((110.0, 20.0))
    sketch.addPoint((111.0, 21.0))

    assert formatLocation(sketch, None) == 'N2000 E11000 - N2100 E11100'


def test_circle_text_rounds_radius_to_deviation():
    sketch = CircleSketch('initial')
    sketch.addPoint((110.0, 20.0))
    sketch.addPoint((110.0, 20.05))

    assert formatLocation(sketch, None) == 'PSN N2000 E11000 / WI 5KM OF CENTRE'


def test_circle_text_omits_radius_when_with_radius_is_false():
    sketch = CircleSketch('final', withRadius=False)
    sketch.restore(center=(110.0, 20.0), radius=30)

    assert formatLocation(sketch, None) == 'PSN N2000 E11000'


def test_corridor_text_reports_width_between_points():
    sketch = CorridorSketch('initial')
    sketch.restore(coordinates=[(110.0, 20.0), (111.0, 21.0)], radius=25)

    assert formatLocation(sketch, None) == 'APRX 25KM WID LINE BTN N2000 E11000 - N2100 E11100'


def test_rectangular_text_reports_shared_coordinates():
    # a band spanning the whole FIR width: its E/W edges lie on the FIR
    # boundary, so only the two boundary-parallel lines are reported
    sketch = RectangularSketch('initial')
    sketch.restore(coordinates=[(100.0, 3.0), (110.0, 3.0), (110.0, 6.0), (100.0, 6.0)])
    boundaries = [(100.0, 0.0), (110.0, 0.0), (110.0, 10.0), (100.0, 10.0)]

    text = formatLocation(sketch, boundaries)

    assert set(text.split(' AND ')) == {'N OF N0300', 'S OF N0600'}


def test_rectangular_text_is_empty_before_the_area_is_clipped():
    sketch = RectangularSketch('initial')
    sketch.addPoint((110.0, 20.0))
    sketch.addPoint((111.0, 21.0))

    assert formatLocation(sketch, None) == ''


def test_entire_text():
    sketch = EntireSketch('initial')
    assert formatLocation(sketch, None) == ''

    sketch.restore(boundaries=[(110.0, 20.0), (111.0, 21.0), (112.0, 20.0)])
    assert formatLocation(sketch, None) == 'ENTIRE FIR'


class TestTyphoonCircleFeature:

    def test_a_complete_position_builds_a_point_feature(self):
        feature = typhoonCircleFeature('N2417', 'E14129', '50', 'initial')

        assert feature['type'] == 'Feature'
        assert feature['properties'] == {'location': 'initial', 'radius': 50}
        lon, lat = feature['geometry']['coordinates']
        assert lon == pytest.approx(141.483, abs=0.01)
        assert lat == pytest.approx(24.283, abs=0.01)

    def test_missing_coordinates_collapse_to_none(self):
        assert typhoonCircleFeature('', 'E14129', '50', 'initial') is None
        assert typhoonCircleFeature('N2417', '', '50', 'initial') is None


def makeMonitor():
    return SigmetMonitorService(SigmetMonitorState(), None)


def test_sync_sigmet_reminder_adds_entry_on_send():
    monitor = makeMonitor()
    expired = datetime.datetime(2026, 8, 23, 16, 0)
    message = Sigmet(
        uuid='u1',
        type='WS',
        heading='WSCI35 ZJHK 231200',
        text='ZJSA SIGMET 1 VALID 231200/231600 ZJHK-\nZJSA SANYA FIR OBSC TS=',
        created=NOW,
    )

    monitor.updateReminders(message)

    assert set(monitor.entries) == {'u1'}
    assert monitor.entries['u1']['time'] == expired
    assert monitor.entries['u1']['text'].identity() == ('ZJSA', 'SIGMET', '1', '231200/231600')


def test_sync_sigmet_reminder_skips_entries_without_a_validity():
    monitor = makeMonitor()
    message = Sigmet(
        uuid='u1',
        type='WS',
        text='ZJSA SANYA FIR OBSC TS=',
        created=NOW,
    )

    monitor.updateReminders(message)

    assert monitor.entries == {}


def test_a_cancel_leaves_the_other_product_category_alone():
    """A SIGMET A3 and an AIRMET A3 share a number: one cancellation only
    drops the reminder it names.

    Regression: the reminder list matched on sequence + validity, so the
    other product's reminder vanished with it.
    """
    monitor = makeMonitor()
    expiry = datetime.datetime(2026, 8, 23, 16, 0)
    monitor.add(
        'sig',
        SigmetParser('ZJSA SIGMET A3 VALID 231200/231600 ZJHK-\nZJSA SANYA FIR OBSC TS=', created=NOW),
        expiry,
    )
    monitor.add(
        'air',
        SigmetParser('ZJSA AIRMET A3 VALID 231200/231600 ZJHK-\nZJSA SANYA FIR ISOL TS=', created=NOW),
        expiry,
    )

    cancel = Sigmet(
        uuid='u9',
        type='WA',
        heading='WACI35 ZJHK 231200',
        text='ZJSA AIRMET 7 VALID 231200/231600 ZJHK-\nZJSA SANYA FIR CNL AIRMET A3 231200/231600=',
        created=NOW,
    )
    monitor.updateReminders(cancel)

    assert 'sig' in monitor.entries
    assert 'air' not in monitor.entries


def test_a_cancel_leaves_another_units_report_alone():
    """Two units can issue the same number for the same window."""
    monitor = makeMonitor()
    expiry = datetime.datetime(2026, 8, 23, 16, 0)
    monitor.add(
        'ours',
        SigmetParser('ZJSA SIGMET A3 VALID 231200/231600 ZJHK-\nZJSA SANYA FIR OBSC TS=', created=NOW),
        expiry,
    )
    monitor.add(
        'theirs',
        SigmetParser('ZBPE SIGMET A3 VALID 231200/231600 ZBAA-\nZBPE BEIJING FIR SEV TURB=', created=NOW),
        expiry,
    )

    cancel = Sigmet(
        uuid='u9',
        type='WS',
        heading='WSCI35 ZBAA 231200',
        text='ZBPE SIGMET 9 VALID 231200/231600 ZBAA-\nZBPE BEIJING FIR CNL SIGMET A3 231200/231600=',
        created=NOW,
    )
    monitor.updateReminders(cancel)

    assert 'ours' in monitor.entries
    assert 'theirs' not in monitor.entries


def test_sync_sigmet_reminder_cancel_drops_matching_entry():
    monitor = makeMonitor()
    expiry = datetime.datetime(2026, 8, 23, 16, 0)
    monitor.add(
        'u1',
        SigmetParser('ZJSA SIGMET A3 VALID 231200/231600 ZJHK-\nZJSA SANYA FIR OBSC TS=', created=NOW),
        expiry,
    )
    monitor.add(
        'u2',
        SigmetParser('ZJSA SIGMET A4 VALID 231200/231600 ZJHK-\nZJSA SANYA FIR OBSC TS=', created=NOW),
        expiry,
    )
    cancel = Sigmet(
        uuid='u3',
        type='WS',
        heading='WSCI35 ZJHK 231200',
        text='ZJSA SIGMET 5 VALID 231200/231600 ZJHK-\nZJSA SANYA FIR CNL SIGMET A3 231200/231600=',
        created=NOW,
    )

    monitor.updateReminders(cancel)

    assert 'u1' not in monitor.entries
    assert 'u2' in monitor.entries


def test_update_reminders_matches_feed_entry_when_local_cancel_carries_heading():
    monitor = makeMonitor()
    expiry = datetime.datetime(2026, 8, 23, 16, 0)
    feed = Sigmet(
        uuid='feed-1',
        type='WS',
        heading=None,
        text='ZJSA SIGMET 2 VALID 231200/231600 ZJHK-\nZJSA SANYA FIR OBSC TS=',
        source='api',
        created=NOW,
    )
    monitor.updateReminders(feed)
    assert 'feed-1' in monitor.entries

    cancel = Sigmet(
        uuid='local-cancel',
        type='WS',
        heading='WSCI35 ZJHK 231300',
        text='ZJSA SIGMET 3 VALID 231300/231600 ZJHK-\nZJSA SANYA FIR CNL SIGMET 2 231200/231600=',
        created=NOW,
    )
    monitor.updateReminders(cancel)

    assert 'feed-1' not in monitor.entries
