import datetime
import json

from tafor.core.models import Base, Metar, Other, MessageMixin, Sigmet, Taf, Trend, createDatabase
from tafor.core.parsers import formatReport

DECLARED_INDEXES = {
    'ix_metars_created',
    'ix_tafs_type_created',
    'ix_tafs_created',
    'ix_sigmets_type_created',
}


class TestDeclaredIndexes:

    def test_metadata_declares_indexes(self):
        names = {i.name for table in Base.metadata.tables.values() for i in table.indexes}
        assert DECLARED_INDEXES <= names


class TestMessageMixin:

    """rawText/isCnl used to be copy-pasted into all five models.

    They now share MessageMixin, so this pins the behaviour down once.
    """

    def test_aftn_payload_is_rejoined_with_four_blank_lines(self):
        message = Taf(text='TAF ZSSS 120000Z', protocol='aftn',
                       raw=json.dumps(['PART1', 'PART2']))

        separator = (chr(13) + chr(10)) * 4
        assert message.rawText() == 'PART1' + separator + 'PART2'

    def test_non_aftn_payload_is_returned_as_is(self):
        message = Taf(text='TAF ZSSS 120000Z', protocol='ftp', raw='PLAIN TEXT')

        assert message.rawText() == 'PLAIN TEXT'

    def test_missing_payload_reads_as_empty(self):
        assert Taf(text='TAF', protocol='aftn', raw=None).rawText() == ''
        assert Taf(text='TAF', protocol='aftn', raw='').rawText() == ''

    def test_is_cnl_detects_the_cancel_token(self):
        assert Taf(text='TAF ZSSS CNL ABC', protocol='aftn').isCnl() is True
        assert Taf(text='TAF ZSSS 120000Z', protocol='aftn').isCnl() is False

    def test_is_cnl_accepts_the_message_terminator(self):
        # A TAF cancel ends in 'CNL='; the terminator must not hide the token
        assert Taf(text='TAF AMD YUSO 100800Z 1009/1018 CNL=', protocol='aftn').isCnl() is True
        assert Taf(text='TAF ZSSS 120000Z=', protocol='aftn').isCnl() is False

    def test_every_message_model_shares_the_mixin(self):
        for cls in [Taf, Metar, Trend, Sigmet, Other]:
            assert issubclass(cls, MessageMixin), cls.__name__


class TestFormatReport:

    def test_taf_renders_with_heading_and_multiline_body(self):
        taf = Taf(
            type='FT',
            heading='FTZJ41 ZJHK 100600',
            text='TAF ZJHK 100500Z 1006/1112 14004MPS 9999 SCT020 BECMG 1012/1014 00000MPS=',
            created=datetime.datetime(2026, 6, 10, 6, 0),
        )
        assert formatReport(taf) == (
            'FTZJ41 ZJHK 100600\n'
            'TAF ZJHK 100500Z 1006/1112 14004MPS 9999 SCT020\n'
            'BECMG 1012/1014 00000MPS='
        )

    def test_sigmet_joins_heading_and_text(self):
        sig = Sigmet(type='WS', heading='WSZJ31 ZJHK 100700', text='ZJSA SIGMET 1=')
        assert formatReport(sig) == 'WSZJ31 ZJHK 100700\nZJSA SIGMET 1='

    def test_sigmet_without_heading_returns_text(self):
        sig = Sigmet(type='WS', heading=None, text='ZJSA SIGMET 1=')
        assert formatReport(sig) == 'ZJSA SIGMET 1='

    def test_metar_trend_other_return_text(self):
        assert formatReport(Metar(type='SA', text='METAR ZJHK=')) == 'METAR ZJHK='
        assert formatReport(Trend(text='NOSIG=')) == 'NOSIG='
        assert formatReport(Other(text='CUSTOM TEXT=')) == 'CUSTOM TEXT='


class TestDatabaseSession:

    def test_nested_sessions_are_independent(self):
        database = createDatabase(uri='sqlite:///:memory:')
        try:
            with database.session() as outer:
                outer.add(Metar(type='SA', text='METAR OUTER='))
                with database.session() as inner:
                    assert inner is not outer
                    inner.add(Metar(type='SA', text='METAR INNER='))
                # Committing/closing the inner session must not discard or break
                # the outer session's pending work.
                assert outer.is_active

            with database.session() as check:
                texts = {m.text for m in check.query(Metar).all()}
                assert texts == {'METAR OUTER=', 'METAR INNER='}
        finally:
            database.engine.dispose()
