"""Tests for tafor/core/sigmet/validator.py."""

import datetime

from tafor.core.sigmet.states import SigmetGeneralState
from tafor.core.sigmet.validator import checkFlightLevel, checkPeriod


NOW = datetime.datetime(2026, 6, 10, 8, 0)


def state(durations=None):
    """A message state whose only varying field is the period."""
    s = SigmetGeneralState(unit='KMH')
    s.durations = durations
    return s


class TestCheckPeriod:

    def test_incomplete_input_passes(self):
        assert checkPeriod(state(None), span=4, now=NOW) is None

    def test_valid_period_passes(self):
        durations = (NOW + datetime.timedelta(hours=1), NOW + datetime.timedelta(hours=3))
        assert checkPeriod(state(durations), span=4, now=NOW) is None

    def test_start_over_24_hours_ahead_rejected(self):
        start = NOW + datetime.timedelta(hours=25)
        durations = (start, start + datetime.timedelta(hours=2))
        assert checkPeriod(state(durations), span=4, now=NOW) == (
            'beginningTime',
            'Start time cannot be less than the current time',
        )

    def test_start_in_the_distant_past_passes(self):
        # Only a future cap exists: an arbitrarily old start is accepted
        start = NOW - datetime.timedelta(days=30)
        durations = (start, start + datetime.timedelta(hours=2))
        assert checkPeriod(state(durations), span=4, now=NOW) is None

    def test_end_equal_to_start_rejected(self):
        durations = (NOW, NOW)
        assert checkPeriod(state(durations), span=4, now=NOW) == (
            'endingTime',
            'Ending time must be greater than the beginning time',
        )

    def test_end_before_start_rejected(self):
        durations = (NOW, NOW - datetime.timedelta(hours=1))
        assert checkPeriod(state(durations), span=4, now=NOW) == (
            'endingTime',
            'Ending time must be greater than the beginning time',
        )

    def test_period_over_span_rejected(self):
        durations = (NOW, NOW + datetime.timedelta(hours=5))
        assert checkPeriod(state(durations), span=4, now=NOW) == (
            'endingTime',
            'Valid period more than the permitted hours',
        )

    def test_period_on_span_boundary_passes(self):
        durations = (NOW, NOW + datetime.timedelta(hours=4))
        assert checkPeriod(state(durations), span=4, now=NOW) is None

    def test_now_defaults_to_utcnow(self):
        start = datetime.datetime.utcnow() + datetime.timedelta(hours=25)
        durations = (start, start + datetime.timedelta(hours=1))
        assert checkPeriod(state(durations), span=4) == (
            'beginningTime',
            'Start time cannot be less than the current time',
        )


class TestCheckFlightLevel:

    def test_missing_values_pass(self):
        assert checkFlightLevel('', '') is None
        assert checkFlightLevel('245', '') is None
        assert checkFlightLevel('', '320') is None

    def test_top_above_base_passes(self):
        assert checkFlightLevel('245', '320') is None

    def test_top_equal_to_base_rejected(self):
        assert checkFlightLevel('245', '245') == 'The top flight level needs to be greater than the base flight level'

    def test_top_below_base_rejected(self):
        assert checkFlightLevel('320', '245') == 'The top flight level needs to be greater than the base flight level'

    def test_non_numeric_input_raises(self):
        # The Qt regexp validator on the line edits is the only guard, the
        # validator itself does int() without handling errors
        import pytest
        with pytest.raises(ValueError):
            checkFlightLevel('abc', '320')


if __name__ == '__main__':
    import pytest
    pytest.main([__file__])
