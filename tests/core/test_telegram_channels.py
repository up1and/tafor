import datetime
import re

import pytest

from tafor.core.models import Other, Sigmet, Taf
from tafor.core.repositories import MessageRepository
from tafor.core.telegram.channels import (
    AFTNChannel, FileChannel, Line, TransmissionService, isResendable, counterKey, createChannel)
from tafor.core.telegram.generator import AFTNMessageGenerator, FileMessageGenerator


class FakeConf:

    def __init__(self, values):
        self.values = values

    def __getattr__(self, name):
        try:
            return self.values[name]
        except KeyError:
            raise AttributeError(name)

    def get(self, name):
        return self.values[name]


class FakeMessage:

    def __init__(self, heading='NT36 YUSO 231200', text='TAF YUSO 231200Z 2312/2412 03003MPS=',
                 confirmed=False, created=None, category='TAF'):
        self.heading = heading
        self.text = text
        self.confirmed = confirmed
        self.created = created or datetime.datetime.utcnow()
        self.category = category


def makeConf():
    return FakeConf({
        'channel': 'YMC',
        'channelSequenceNumber': '3',
        'channelSequenceLength': '4',
        'maxSendAddress': '21',
        'originatorAddress': 'YUSOYMYX',
        'tafAddress': 'YUSO3001',
        'trendAddress': 'YUSO3010',
        'sigmetAddress': 'YUSOSIGM',
        'airmetAddress': 'YUSOAIRM',
        'trendIdentifier': 'TRENDING',
        'ftpHost': 'ftp://example.com/upload',
        'airport': 'YUSO',
        'fileSequenceNumber': '9',
    })


def test_create_channel_by_protocol():
    conf = makeConf()

    assert isinstance(createChannel('aftn', conf), AFTNChannel)
    assert isinstance(createChannel('ftp', conf), FileChannel)
    assert isinstance(createChannel('serial', conf), AFTNChannel)

    assert createChannel('aftn', conf).protocol == 'aftn'
    assert createChannel('ftp', conf).protocol == 'ftp'
    assert createChannel('serial', conf).protocol == 'aftn'


def test_a_channel_resolves_its_generator_and_counter_from_its_protocol():
    conf = makeConf()

    aftn = AFTNChannel(conf)
    assert aftn.generator is AFTNMessageGenerator
    assert aftn.counterKey == 'channelSequenceNumber'

    ftp = FileChannel(conf)
    assert ftp.generator is FileMessageGenerator
    assert ftp.counterKey == 'fileSequenceNumber'


def test_counter_key_looks_up_the_config_field_by_protocol():
    assert counterKey('aftn') == 'channelSequenceNumber'
    assert counterKey('ftp') == 'fileSequenceNumber'


def test_aftn_build_params_for_taf():
    channel = AFTNChannel(makeConf())
    params = channel.buildParams(FakeMessage())

    assert params['text'] == 'NT36 YUSO 231200\nTAF YUSO 231200Z 2312/2412 03003MPS='
    assert params['channel'] == 'YMC'
    assert params['number'] == '3'
    assert params['priority'] == 'GG'
    assert params['address'] == 'YUSO3001'
    assert params['originator'] == 'YUSOYMYX'
    assert params['sequenceLength'] == '4'
    assert params['maxSendAddress'] == '21'


def test_aftn_priority_ff_for_sigmet_and_amended_taf():
    channel = AFTNChannel(makeConf())

    assert channel.buildParams(FakeMessage(category='SIGMET'))['priority'] == 'FF'
    assert channel.buildParams(FakeMessage(text='TAF AMD YUSO ...'))['priority'] == 'FF'


def test_aftn_defaults_when_blank():
    conf = makeConf()
    conf.values['channelSequenceLength'] = ''
    conf.values['maxSendAddress'] = ''
    channel = AFTNChannel(conf)

    params = channel.buildParams(FakeMessage())

    assert params['sequenceLength'] == 4
    assert params['maxSendAddress'] == 21


def test_aftn_build_params_for_trend():
    channel = AFTNChannel(makeConf())
    message = FakeMessage(heading='ignored', text='NOSIG=', category='TREND')

    params = channel.buildParams(message)

    assert params['address'] == 'YUSO3010'
    assert params['text'] == 'TRENDING NOSIG='


def test_aftn_build_params_for_custom():
    channel = AFTNChannel(makeConf())
    message = Other(text='SOME TEXT')

    params = channel.buildParams(message, priority='FF', address='YUSO YUSI')

    assert params == {
        'text': 'SOME TEXT',
        'channel': 'YMC',
        'number': '3',
        'priority': 'FF',
        'address': 'YUSO YUSI',
        'originator': 'YUSOYMYX',
        'sequenceLength': '4',
        'maxSendAddress': '21',
    }


def test_aftn_generate_for_custom():
    channel = AFTNChannel(makeConf())
    message = Other(text='SOME TEXT')

    generator = channel.generate(message, priority='FF', address='YUSO YUSI')
    lines = generator.toString().split('\r\n')

    assert lines[0] == 'ZCZC YMC0003'
    assert lines[1] == 'FF YUSO YUSI'
    assert 'SOME TEXT' in generator.toString()
    assert generator.toString().endswith('NNNN')


def test_generate_stamps_the_telegram_with_its_generation_time(frozen_time):
    conf = makeConf()

    assert AFTNChannel(conf).generate(FakeMessage()).generated == frozen_time
    assert FileChannel(conf).generate(FakeMessage()).generated == frozen_time


def test_file_channel_build_params():
    channel = FileChannel(makeConf())

    params = channel.buildParams(FakeMessage())

    assert params == {
        'text': 'NT36 YUSO 231200\nTAF YUSO 231200Z 2312/2412 03003MPS=',
        'number': '9',
    }


def test_channels_handle_missing_heading():
    conf = makeConf()
    body = 'ZJSA SIGMET 1 VALID 100730/101430 ZJHK-\nZJSA SANYA FIR OBSC TS='
    message = FakeMessage(heading=None, text=body, category='SIGMET')

    assert AFTNChannel(conf).buildParams(message)['text'] == body
    assert FileChannel(conf).buildParams(message)['text'] == body


def test_file_channel_ftp_params():
    channel = FileChannel(makeConf())

    valids = (datetime.datetime(2026, 8, 23, 0), datetime.datetime(2026, 8, 23, 12))
    ftp = channel.ftpParams(valids)

    assert ftp['url'] == 'ftp://example.com/upload'
    assert re.match(r'^9_OTHE_C_YUSO_\d{14}_STUB', ftp['filename'])
    assert '_STUB-WTMG-MULT-20260823000000-20260823120000-XXX-1,00009.txt' in ftp['filename']


def test_file_channel_ftp_params_fallback_to_now():
    channel = FileChannel(makeConf())

    ftp = channel.ftpParams()

    match = re.search(r'MULT-(\d{14})-(\d{14})-', ftp['filename'])
    assert match
    assert match.group(1) == match.group(2)


def test_file_channel_ftp_params_wraps_sequence_to_match_telegram_heading():
    conf = makeConf()
    conf.values['fileSequenceNumber'] = '1005'
    channel = FileChannel(conf)

    ftp = channel.ftpParams()
    telegram = channel.generate(FakeMessage())

    assert ftp['filename'].endswith(',00005.txt')
    assert telegram.toString().startswith('ZCZC 005')

    conf.values['fileSequenceNumber'] = '1000'
    assert channel.ftpParams()['filename'].endswith(',00000.txt')
    assert channel.generate(FakeMessage()).toString().startswith('ZCZC 000')


def test_can_resend_window():
    now = datetime.datetime.utcnow()
    fresh = FakeMessage(created=now - datetime.timedelta(hours=1))
    stale = FakeMessage(created=now - datetime.timedelta(hours=3))
    confirmed = FakeMessage(created=now - datetime.timedelta(hours=1), confirmed=True)

    assert isResendable(fresh, now) is True
    assert isResendable(stale, now) is False
    assert isResendable(confirmed, now) is False


def test_line_resolves_protocol_and_generates():
    conf = makeConf()
    conf.values['communicationProtocol'] = 'FTP'

    ftpLine = Line(conf)
    assert ftpLine.protocol == 'ftp'
    assert isinstance(ftpLine.channel, FileChannel)
    assert 'NNNN' in ftpLine.generate(FakeMessage()).toString()

    pinnedLine = Line(conf, pinned='aftn')
    assert pinnedLine.protocol == 'aftn'
    assert isinstance(pinnedLine.channel, AFTNChannel)

    custom = Other(text='SOME TEXT')
    custom.priority = 'FF'
    custom.address = 'YUSO YUSI'
    assert 'FF YUSO YUSI' in pinnedLine.generate(custom).toString()


class StubTransmission:

    def __init__(self, generateError=False):
        self.jobs = []
        self.generateError = generateError

    def submit(self, job):
        self.jobs.append(job)
        job.protocol = job.line.protocol
        if self.generateError:
            job.telegraph = None
            job.settle(job, 'bad telegram')
            return
        job.telegraph = job.line.generate(job.message)

    def finish(self, error=''):
        job = self.jobs.pop(0)
        job.settle(job, error)


class TestTransmissionService:

    @pytest.fixture(autouse=True)
    def reset(self, conf):
        protocol = conf.communicationProtocol
        conf.set('channelSequenceNumber', 1)
        conf.set('fileSequenceNumber', 1)
        conf.set('sequenceDate', '')
        yield
        conf.set('communicationProtocol', protocol)
        conf.set('channelSequenceNumber', 1)
        conf.set('fileSequenceNumber', 1)
        conf.set('sequenceDate', '')

    def test_submit_requires_license(self, conf, context, database, monkeypatch):
        monkeypatch.setattr(context.license, 'hasPermission', lambda category: False)
        service = TransmissionService(conf, context, MessageRepository(database), StubTransmission())
        taf = Taf(type='FT', heading='FTZJ41 ZJHK 211400', text='TAF YUSO=')

        with pytest.raises(PermissionError):
            service.submit(taf, service.createLine())

    def test_success_saves_advances_sequence_and_syncs_sigmet_reminder(
            self, conf, context, database, monkeypatch):
        monkeypatch.setattr(context.license, 'hasPermission', lambda category: True)
        tx = StubTransmission()
        service = TransmissionService(conf, context, MessageRepository(database), tx)
        outcomes = []

        sigmet = Sigmet(
            type='WS',
            heading='WSZJ31 ZJHK 300900',
            text='ZJSA SIGMET 1 VALID 300855/301255 ZJHK-\nZJSA SANYA FIR OBSC TS=',
        )
        service.submit(sigmet, service.createLine(), onSettled=lambda j, e, s: outcomes.append((e, s)))
        tx.finish('')

        assert outcomes == [('', True)]
        assert sigmet.id is not None
        assert conf.get('channelSequenceNumber') == 2
        assert sigmet.uuid in context.sigmet.entries

    def test_wire_failure_archives_without_advancing_sequence(
            self, conf, context, database, monkeypatch):
        monkeypatch.setattr(context.license, 'hasPermission', lambda category: True)
        tx = StubTransmission()
        service = TransmissionService(conf, context, MessageRepository(database), tx)
        taf = Taf(type='FT', heading='FTZJ41 ZJHK 211400', text='TAF YUSO=')

        service.submit(taf, service.createLine())
        tx.finish('serial port offline')

        assert taf.id is not None
        assert conf.get('channelSequenceNumber') == 1

    def test_generation_failure_does_not_save(self, conf, context, database, monkeypatch):
        monkeypatch.setattr(context.license, 'hasPermission', lambda category: True)
        tx = StubTransmission(generateError=True)
        service = TransmissionService(conf, context, MessageRepository(database), tx)
        outcomes = []
        taf = Taf(type='FT', heading='FTZJ41 ZJHK 211400', text='TAF YUSO=')

        service.submit(taf, service.createLine(), onSettled=lambda j, e, s: outcomes.append((e, s)))

        assert outcomes == [('bad telegram', False)]
        assert taf.id is None
        assert conf.get('channelSequenceNumber') == 1

    def test_midnight_rollover_skips_advancing_new_day_counter(
            self, frozen_time, conf, context, database, time_machine, monkeypatch):
        monkeypatch.setattr(context.license, 'hasPermission', lambda category: True)
        tx = StubTransmission()
        service = TransmissionService(conf, context, MessageRepository(database), tx)
        taf = Taf(type='FT', heading='FTZJ41 ZJHK 211400', text='TAF YUSO=')

        service.submit(taf, service.createLine())
        time_machine.move_to(frozen_time + datetime.timedelta(days=1))
        context.sequence.rollover()
        tx.finish('')

        assert taf.id is not None
        assert conf.get('channelSequenceNumber') == 1
