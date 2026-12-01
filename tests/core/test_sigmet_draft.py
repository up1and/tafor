"""Tests for tafor/core/sigmet/draft.py, mirroring test_taf_draft.py."""

import datetime

import pytest

from tafor.core.sigmet import SigmetDraft, SigmetFormValidator
from tafor.core.sigmet.states import (
    SigmetAshState,
    SigmetCancelState,
    SigmetCustomState,
    SigmetGeneralState,
    SigmetTyphoonState,
)

MOMENT = datetime.datetime(2026, 6, 10, 9, 30)


def draft(form='general'):
    d = SigmetDraft()
    if form != 'general':
        d.select(form)
    return d


class TestFormSelection:

    def test_starts_on_the_general_product(self):
        d = draft()
        assert d.form == 'general'
        assert d.designator == 'WS'

    def test_selecting_a_product_form_sets_its_designator(self):
        for form, designator in SigmetDraft.products.items():
            d = draft(form='cancel')
            assert d.select(form) is True
            assert d.form == form
            assert d.designator == designator

    def test_selecting_the_current_form_changes_nothing(self):
        d = draft()
        assert d.select('general') is False
        assert d.form == 'general'
        assert d.designator == 'WS'

    def test_cancel_keeps_the_selected_product(self):
        d = draft(form='typhoon')
        assert d.select('cancel') is True
        assert d.form == 'cancel'
        assert d.designator == 'WC'
        assert d.body.designator == 'WC'

    def test_custom_keeps_the_selected_product(self):
        d = draft(form='ash')
        assert d.select('custom') is True
        assert d.form == 'custom'
        assert d.designator == 'WV'
        assert d.body.designator == 'WV'

    def test_selecting_a_product_syncs_active_body_designator(self):
        d = SigmetDraft()

        assert d.body.designator == 'WS'

        d.select('typhoon')
        assert d.body.designator == 'WC'

        d.select('cancel')
        assert d.body.designator == 'WC'

        d.select('airmet')
        assert d.body.designator == 'WA'

    def test_initial_form_sets_designator_and_rejects_non_product_form(self):
        d = SigmetDraft(form='typhoon')
        assert d.form == 'typhoon'
        assert d.designator == 'WC'
        assert d.body.designator == 'WC'

        with pytest.raises(ValueError):
            SigmetDraft(form='cancel')

    def test_selecting_unknown_form_raises(self):
        d = draft()
        with pytest.raises(ValueError):
            d.select('unknown')


class TestStateOwnership:

    def test_draft_owns_designator_and_all_six_bodies_without_qt(self):
        d = SigmetDraft(unit='KT', length='NM')

        assert set(d.bodies) == {'general', 'typhoon', 'ash', 'airmet', 'cancel', 'custom'}
        assert isinstance(d.bodies['general'], SigmetGeneralState)
        assert isinstance(d.bodies['typhoon'], SigmetTyphoonState)
        assert isinstance(d.bodies['ash'], SigmetAshState)
        assert isinstance(d.bodies['airmet'], SigmetGeneralState)
        assert isinstance(d.bodies['cancel'], SigmetCancelState)
        assert isinstance(d.bodies['custom'], SigmetCustomState)
        assert d.bodies['general'].designator == 'WS'
        assert d.bodies['typhoon'].designator == 'WC'
        assert d.bodies['ash'].designator == 'WV'
        assert d.bodies['airmet'].designator == 'WA'
        assert d.bodies['typhoon'].unit == 'KT'
        assert d.bodies['typhoon'].length == 'NM'
        assert d.bodies['ash'].isFieldAcceptable('speed', '150') is True
        assert d.bodies['general'].isFieldAcceptable('speed', '150') is False
        assert d.bodies['airmet'].isFieldAcceptable('flightLevelTop', '150') is True
        assert d.bodies['airmet'].isFieldAcceptable('flightLevelTop', '200') is False

    def test_select_switches_current_body(self):
        d = SigmetDraft()
        assert d.body is d.bodies['general']

        d.select('typhoon')
        assert d.body is d.bodies['typhoon']

    def test_clear_empties_every_body_including_header_fields(self):
        d = SigmetDraft()
        d.bodies['general'].sequence = '5'
        d.bodies['general'].description = 'SEV'
        d.bodies['custom'].text = 'CUSTOM TEXT'

        d.clear()

        assert d.bodies['general'].sequence == ''
        assert d.bodies['general'].description == ''
        assert d.bodies['custom'].text == ''


class TestDerivedValues:

    def test_span_follows_the_designator(self):
        for form, hours in [('general', 4), ('typhoon', 6), ('ash', 6), ('airmet', 4)]:
            assert draft(form=form).span() == hours

    def test_category_follows_the_designator(self):
        assert draft(form='airmet').category() == 'AIRMET'
        assert draft(form='typhoon').category() == 'SIGMET'
        assert draft().category() == 'SIGMET'

    def test_the_product_forms_carry_a_sketch(self):
        for form in SigmetDraft.products:
            assert draft(form=form).hasSketch() is True

    def test_cancel_and_custom_carry_no_sketch(self):
        assert draft(form='cancel').hasSketch() is False
        assert draft(form='custom').hasSketch() is False


class TestCompose:
    """The draft answers what it is and whether it could go; the canvas is the
    editor's half of the second question, not the draft's."""

    def document(self, form='general'):
        d = SigmetDraft(fir='YUDD SHANLON FIR', airport='ZJHK', bulletinNumber='2',
                        now=lambda: MOMENT)
        d.select(form)
        for name, value in [('area', 'ZJSA'), ('sign', 'SIGMET'), ('sequence', '2'),
                            ('beginningTime', '100930'), ('endingTime', '101430'),
                            ('icao', 'ZJHK')]:
            setattr(d.body, name, value)
        return d

    def test_the_heading_comes_from_the_drafts_own_facts(self):
        d = self.document('custom')
        d.body.text = 'OBSC TS'

        message = d.compose()

        assert message.type == 'WS'
        assert message.heading == 'WS2 ZJHK 100930'
        assert message.text == 'ZJSA SIGMET 2 VALID 100930/101430 ZJHK-\nYUDD SHANLON FIR OBSC TS='

    def test_a_sketch_location_reaches_the_body(self):
        d = self.document()
        d.body.description = 'SEV'
        d.body.phenomenon = 'TS'

        assert 'N2000 E11000' in d.compose({'location': 'N2000 E11000'}).text

    def test_a_body_without_a_sketch_composes_with_no_locations(self):
        d = self.document('custom')
        d.body.text = 'OBSC TS'

        assert d.compose().text.endswith('OBSC TS=')


class TestAcceptability:

    def test_a_fresh_draft_is_not_acceptable(self):
        assert SigmetDraft().isAcceptable() is False

    def test_the_selected_body_decides(self):
        d = TestCompose().document('custom')

        assert d.isAcceptable() is False

        d.body.text = 'OBSC TS'
        assert d.isAcceptable() is True


class TestHeadlessPipelineValidation:

    def test_sigmet_draft_validates_period_and_flight_level_without_qt(self, frozen_time):
        d = SigmetDraft(fir='YUDD SHANLON FIR', airport='ZJHK', now=lambda: MOMENT)
        notified = []
        d.notified.connect(lambda code, params: notified.append((code, params)))

        d.pipeline.edit({
            'description': 'EMBD',
            'phenomenon': 'TS',
            'sequence': '1',
            'beginningTime': '100800',
            'endingTime': '101500',
        })
        d.pipeline.edit({
            'flightLevelFormat': '',
            'flightLevelBase': '360',
            'flightLevelTop': '200',
        })

        issues = d.validate()
        assert issues == [
            (SigmetFormValidator.PERIOD_TOO_LONG, {}),
            (SigmetFormValidator.FLIGHT_LEVEL_INVALID, {}),
        ]
        assert notified == issues
        assert d.body.endingTime == ''
        assert d.body.flightLevelTop == ''

    def test_sigmet_cancel_resolves_candidates_in_core(self):
        d = SigmetDraft(fir='YUDD SHANLON FIR', airport='ZJHK', now=lambda: MOMENT)
        d.select('cancel')
        d.pipeline.edit({
            'sequence': '2',
            'candidates': [('1', '100930/101330')],
            'cancelIndex': 0,
            'cancelSequence': '1',
        })

        assert d.body.cancelBeginningTime == '100930'
        assert d.body.cancelEndingTime == '101330'
        assert d.body.endingTime == '101330'
        assert d.isAcceptable() is True
