import datetime
import json

from types import SimpleNamespace

import pytest

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QMessageBox, QStackedWidget

from tafor.core.models import Other, Sigmet, Taf, Trend
from tafor.core.repositories import MessageRepository
from tafor.ui.dialogs import CustomSender, SigmetSender, TafSender, TrendSender
from tafor.ui.workers import TransmissionQueue


def makeTaf(read_fixture):
    return Taf(type='FT', heading='FTZJ41 ZJHK 211400', text=read_fixture('taf', 'pass1'))


def makeSigmet(read_fixture, name='va_pass'):
    return Sigmet(type='WS', heading='WSZJ31 ZJHK 300900', text=read_fixture('sigmet', name))


def spySignals(sender):
    received = []
    sender.backed.connect(lambda: received.append('backed'))
    sender.closed.connect(lambda: received.append('closed'))
    sender.saved.connect(lambda: received.append('saved'))
    return received


@pytest.fixture(autouse=True)
def resetSequence(conf):
    """conf is session-scoped: restore the transport settings after each test."""
    protocol = conf.communicationProtocol
    conf.set('channelSequenceNumber', 1)
    conf.set('fileSequenceNumber', 1)
    conf.set('sequenceDate', '')

    yield

    conf.set('communicationProtocol', protocol)
    conf.set('channelSequenceNumber', 1)
    conf.set('fileSequenceNumber', 1)
    conf.set('sequenceDate', '')


@pytest.fixture
def transmission(context):
    """A real TransmissionQueue with the worker stubbed out: submissions are
    generated and dispatched synchronously, the test delivers results with
    queue.finish(error)"""
    calls = []
    worker = SimpleNamespace(prepare=lambda: None, stop=lambda: None, error='')
    queue = TransmissionQueue(worker, context.sequence)
    queue.dispatch.connect(lambda kind, text, params: calls.append(
        {'kind': kind, 'text': text, 'params': params}))
    queue.calls = calls
    return queue


@pytest.fixture
def answers(monkeypatch):
    """Auto-answer the popups and record their texts"""
    record = {'questions': [], 'errors': []}

    def question(parent, title, text, *args, **kwargs):
        record['questions'].append(text)
        return QMessageBox.Yes

    def critical(parent, title, text, *args, **kwargs):
        record['errors'].append(text)

    monkeypatch.setattr('tafor.ui.dialogs.send.QMessageBox.question', question)
    monkeypatch.setattr('tafor.ui.dialogs.send.QMessageBox.critical', critical)
    return record


@pytest.fixture
def sender(qtbot, context, conf, database, transmission, monkeypatch):
    monkeypatch.setattr(context.license, 'hasPermission', lambda category: True)
    sender = TafSender(None, context, conf, repository=MessageRepository(database), transmission=transmission)
    qtbot.addWidget(sender)
    return sender


@pytest.fixture
def sigmetSender(qtbot, context, conf, database, transmission, monkeypatch):
    monkeypatch.setattr(context.license, 'hasPermission', lambda category: True)
    sender = SigmetSender(None, context, conf, repository=MessageRepository(database), transmission=transmission)
    qtbot.addWidget(sender)
    return sender


@pytest.fixture
def customSender(qtbot, context, conf, database, transmission, monkeypatch):
    monkeypatch.setattr(context.license, 'hasPermission', lambda category: True)
    sender = CustomSender(None, context, conf, repository=MessageRepository(database), transmission=transmission)
    qtbot.addWidget(sender)
    return sender


class TestNewMessageSend:

    def test_badge_renders_protocol_icon(self, sender, read_fixture, qtbot):
        """Regression: the badge once loaded its pixmap through a path with a
        format placeholder resolved after the existence check, so the icon
        silently loaded empty and the label painted nothing"""
        message = makeTaf(read_fixture)
        sender.receive(message)
        sender.show()
        qtbot.waitExposed(sender)

        assert sender.badge.isVisible()
        assert not sender.badge.pixmap().isNull()
        assert sender.badge.geometry().right() < sender.width()

    def test_badge_reanchors_after_dialog_resize(self, sender, read_fixture, qtbot):
        """Regression: render pins the badge with the width of the moment, but
        the SetFixedSize dialog resizes later, so a reused dialog kept the
        badge at the previous session's width (review close shrinks it, the
        next receive grows it back)"""
        message = makeTaf(read_fixture)
        sender.receive(message)
        sender.show()
        qtbot.waitExposed(sender)

        sender.clear()
        qtbot.wait(10)              # let the cleared layout shrink land
        sender.receive(message)
        qtbot.wait(10)              # let the layout grow back and re-pin

        assert sender.badge.isVisible()

    def test_send_success(self, sender, transmission, answers, read_fixture, qtbot):
        message = makeTaf(read_fixture)
        sender.receive(message)

        assert sender.windowTitle() == 'Send Message'
        assert sender.sendButton.isVisibleTo(sender)
        assert not sender.resendButton.isVisibleTo(sender)
        assert not sender.rawGroup.isVisibleTo(sender)
        assert not sender.printButton.isVisibleTo(sender)
        assert sender.badge.isVisibleTo(sender)

        with qtbot.waitSignal(sender.saved):
            sender.presenter.send()
            transmission.finish('')

        assert sender.rawGroup.isVisibleTo(sender)
        assert sender.rawGroup.title() == 'Data has been sent to the serial port'
        assert not sender.sendButton.isVisibleTo(sender)
        assert not sender.resendButton.isVisibleTo(sender)
        assert sender.printButton.isVisibleTo(sender)
        assert not sender.badge.isVisibleTo(sender)
        assert 'ZCZC' in sender.raw.toPlainText()

        # Persisted message + sequence number advanced
        assert message.raw and message.protocol == 'aftn'
        assert message.id is not None
        assert sender.conf.get('channelSequenceNumber') == 2

    def test_settlement_uses_the_dispatched_protocol(self, sender, transmission, answers, read_fixture, conf):
        message = makeTaf(read_fixture)
        sender.receive(message)
        sender.presenter.send()                 # dispatched as AFTN

        # The line is switched while the telegram is on the wire
        conf.set('communicationProtocol', 'ftp')
        transmission.finish('')

        assert message.protocol == 'aftn'
        assert conf.get('channelSequenceNumber') == 2
        assert conf.get('fileSequenceNumber') == 1
        assert sender.rawGroup.title() == 'Data has been sent to the serial port'

    def test_settlement_uses_the_dispatched_file_channel(self, sender, transmission, answers, read_fixture, conf):
        conf.set('communicationProtocol', 'ftp')
        message = makeTaf(read_fixture)
        sender.receive(message)
        sender.presenter.send()

        assert transmission.calls[0]['kind'] == 'ftp'

        # Switching back to AFTN while the upload is in flight
        conf.set('communicationProtocol', 'AFTN')
        transmission.finish('')

        assert message.protocol == 'ftp'
        assert conf.get('fileSequenceNumber') == 2
        assert conf.get('channelSequenceNumber') == 1
        assert sender.rawGroup.title() == 'File has been uploaded to the host'

    def test_settlement_across_midnight_does_not_advance_the_new_days_counter(
            self, frozen_time, sender, transmission, answers, read_fixture, time_machine, conf):
        message = makeTaf(read_fixture)
        sender.receive(message)
        sender.presenter.send()                 # number 1 of the frozen day

        # A state read (settings or RPC) rolls the counters while the telegram
        # is still on the wire
        time_machine.move_to(frozen_time + datetime.timedelta(days=1))
        sender.context.sequence.rollover()

        transmission.finish('')

        # Archived, but its number belongs to the previous day's series
        assert message.id is not None
        assert conf.get('channelSequenceNumber') == 1
        assert conf.get('fileSequenceNumber') == 1

    def test_send_failure_then_resend(self, sender, transmission, answers, read_fixture):
        received = spySignals(sender)
        message = makeTaf(read_fixture)
        sender.receive(message)

        sender.presenter.send()
        transmission.finish('serial port offline')

        # One error popup, 'Send Failed' title, Resend appears, failed record triggers saved
        assert answers['errors'] == ['serial port offline']
        assert received == ['saved']
        assert sender.rawGroup.isVisibleTo(sender)
        assert sender.rawGroup.title() == 'Send Failed'
        assert not sender.sendButton.isVisibleTo(sender)
        assert sender.resendButton.isVisibleTo(sender)
        assert message.raw and message.id is not None
        assert sender.conf.get('channelSequenceNumber') == 1

        # Resending is the same entry point; success returns to the sent display
        message.created = datetime.datetime.utcnow() - datetime.timedelta(minutes=5)
        sender.presenter.send()
        transmission.finish('')

        assert received == ['saved', 'saved']
        assert sender.rawGroup.title() == 'Data has been sent to the serial port'
        assert not sender.resendButton.isVisibleTo(sender)
        assert sender.conf.get('channelSequenceNumber') == 2
        assert message.created > datetime.datetime.utcnow() - datetime.timedelta(seconds=10)

        sender.cancel()
        assert received == ['saved', 'saved', 'closed']

    def test_cancel_before_send_backs_to_editor(self, sender, read_fixture):
        sender.receive(makeTaf(read_fixture))

        received = spySignals(sender)
        sender.cancel()
        assert received == ['backed']

    def test_validator_confirmation(self, sender, transmission, answers, read_fixture):
        text = read_fixture('taf', 'vis_under_1000_weather_error')
        sender.receive(Taf(type='FT', heading='FTZJ41 ZJHK 211400', text=text))

        sender.presenter.send()

        assert answers['questions'] == ['The message did not pass the validator, do you still want to send?']
        assert len(transmission.calls) == 1

    def test_send_without_permission(self, sender, transmission, answers, read_fixture, conf, monkeypatch):
        monkeypatch.setattr(sender.context.license, 'hasPermission', lambda category: False)
        conf.set('communicationProtocol', 'ftp')
        text = read_fixture('taf', 'vis_under_1000_weather_error')
        message = Taf(type='FT', heading='FTZJ41 ZJHK 211400', text=text)
        sender.receive(message)

        sender.presenter.send()

        assert transmission.calls == []
        assert answers['questions'] == []
        assert answers['errors'] == ['Limited functionality, please check the license information']
        assert sender.rawGroup.title() == 'Send Failed'
        assert not sender.sendButton.isVisibleTo(sender)
        assert not sender.resendButton.isVisibleTo(sender)
        # License before submit: a refused message is never archived
        assert message.id is None
        assert sender.conf.get('channelSequenceNumber') == 1
        assert sender.conf.get('fileSequenceNumber') == 1

    def test_receive_twice_without_clear(self, sender, transmission, answers, read_fixture):
        sender.receive(makeTaf(read_fixture))
        sender.presenter.send()
        transmission.finish('')
        assert sender.rawGroup.isVisibleTo(sender)

        second = makeTaf(read_fixture)
        second.heading = 'FTZJ41 ZJHK 220400'
        sender.receive(second)

        # The second load carries no residue of the first one
        assert sender.sendButton.isVisibleTo(sender)
        assert not sender.rawGroup.isVisibleTo(sender)
        assert not sender.printButton.isVisibleTo(sender)
        assert sender.windowTitle() == 'Send Message'

    def test_stale_result_discarded(self, sender, transmission, answers, read_fixture):
        received = spySignals(sender)
        first = makeTaf(read_fixture)
        sender.receive(first)
        sender.presenter.send()

        sender.receive(makeTaf(read_fixture))
        transmission.finish('boom')

        # The result belongs to the replaced session: the transmission is
        # still archived and announced (it happened), while the display stays put
        assert first.id is not None
        assert received == ['saved']
        assert answers['errors'] == []
        assert sender.sendButton.isVisibleTo(sender)

    def test_generation_failure_does_not_emit_saved(self, sender, answers, read_fixture, monkeypatch):
        received = spySignals(sender)
        message = makeTaf(read_fixture)
        sender.receive(message)

        def failGenerate(msg):
            raise RuntimeError('bad telegram')

        monkeypatch.setattr(sender.presenter.session.line, 'generate', failGenerate)
        sender.presenter.send()

        assert answers['errors'] == ['bad telegram']
        assert message.id is None
        assert received == []

    def test_submission_marks_session_sending(self, sender, transmission, answers, read_fixture):
        sender.receive(makeTaf(read_fixture))
        sender.presenter.send()

        assert sender.presenter.session.phase == 'sending'
        assert not sender.sendButton.isEnabled()
        assert not sender.cancelButton.isEnabled()
        assert transmission.calls[0]['kind'] == 'aftn'

    def test_closing_while_sending_closes_without_backing_to_editor(
            self, sender, transmission, answers, read_fixture):
        received = spySignals(sender)
        message = makeTaf(read_fixture)
        sender.receive(message)
        sender.presenter.send()

        assert not sender.cancelButton.isEnabled()
        sender.cancel()

        assert received == ['closed']
        assert sender.cancelButton.isEnabled()

        transmission.finish('')
        assert message.id is not None
        assert received == ['closed', 'saved']

    def test_result_after_window_closed_is_still_archived(self, sender, transmission, answers, read_fixture, conf):
        message = makeTaf(read_fixture)
        sender.receive(message)
        sender.presenter.send()

        sender.clear()      # the window closed while the transmission runs
        transmission.finish('')

        assert message.id is not None
        assert conf.get('channelSequenceNumber') == 2


class TestReviewMessage:

    def reviewMessage(self, read_fixture, minutes=30):
        message = makeTaf(read_fixture)
        message.id = 1
        message.created = datetime.datetime.utcnow() - datetime.timedelta(minutes=minutes)
        message.raw = json.dumps(['ZCZC YMC0001\r\nGG YUSOYMYX\r\n011200 YUSOYMYX\r\nTAF\r\nNNNN'])
        return message

    def test_view_mode_display(self, sender, read_fixture):
        sender.receive(self.reviewMessage(read_fixture))

        assert sender.windowTitle() == 'View Message'
        assert sender.rawGroup.isVisibleTo(sender)
        assert sender.rawGroup.title() == 'Raw Data'
        assert not sender.sendButton.isVisibleTo(sender)
        assert sender.resendButton.isVisibleTo(sender)
        assert sender.printButton.isVisibleTo(sender)

    def test_resend_refreshes_created_and_sequence(self, sender, transmission, answers, read_fixture):
        message = self.reviewMessage(read_fixture)
        sender.receive(message)

        sender.presenter.send()
        assert answers['questions'] == [
            'Some part of the AFTN message may be updated, do you still want to resend?']

        created = message.created
        transmission.finish('')

        assert message.created > created
        assert sender.conf.get('channelSequenceNumber') == 2
        assert sender.rawGroup.title() == 'Data has been sent to the serial port'

    def test_cancel_without_resend_is_silent(self, sender, read_fixture):
        sender.receive(self.reviewMessage(read_fixture))

        received = spySignals(sender)
        sender.cancel()
        assert received == []

    def test_cancel_after_resend_closes(self, sender, transmission, answers, read_fixture):
        sender.receive(self.reviewMessage(read_fixture))
        sender.presenter.send()
        transmission.finish('')

        received = spySignals(sender)
        sender.cancel()
        assert received == ['closed']


class TestSigmet:

    def test_canvas_flow(self, sigmetSender, transmission, answers, read_fixture):
        message = makeSigmet(read_fixture)
        sigmetSender.receive(message)

        assert sigmetSender.canvasGroup.isVisibleTo(sigmetSender)
        assert not sigmetSender.rawGroup.isVisibleTo(sigmetSender)
        assert not sigmetSender.switchButton.isVisibleTo(sigmetSender)
        assert sigmetSender.sendButton.isVisibleTo(sigmetSender)

        sigmetSender.presenter.send()
        transmission.finish('')

        # Auto switch to the telegraph view, toggle button appears
        assert sigmetSender.rawGroup.isVisibleTo(sigmetSender)
        assert not sigmetSender.canvasGroup.isVisibleTo(sigmetSender)
        assert sigmetSender.switchButton.isVisibleTo(sigmetSender)
        assert sigmetSender.printButton.isVisibleTo(sigmetSender)

        # Print stays visible in the canvas view too
        sigmetSender.presenter.toggle()
        assert sigmetSender.canvasGroup.isVisibleTo(sigmetSender)
        assert not sigmetSender.rawGroup.isVisibleTo(sigmetSender)
        assert sigmetSender.printButton.isVisibleTo(sigmetSender)

        sigmetSender.presenter.toggle()
        assert sigmetSender.rawGroup.isVisibleTo(sigmetSender)

    def test_cnl_has_no_canvas(self, sigmetSender, transmission, answers, read_fixture):
        message = makeSigmet(read_fixture, name='cnl_pass')
        sigmetSender.receive(message)

        # A CNL never shows the canvas; with no telegraph both groups stay hidden
        assert not sigmetSender.canvasGroup.isVisibleTo(sigmetSender)
        assert not sigmetSender.rawGroup.isVisibleTo(sigmetSender)
        assert sigmetSender.sendButton.isVisibleTo(sigmetSender)

        sigmetSender.presenter.send()
        transmission.finish('')

        assert not sigmetSender.canvasGroup.isVisibleTo(sigmetSender)
        assert sigmetSender.rawGroup.isVisibleTo(sigmetSender)
        assert not sigmetSender.switchButton.isVisibleTo(sigmetSender)

    def test_graphic_receives_composed_shape(self, sigmetSender, read_fixture, monkeypatch):
        pushed = []
        cleared = []
        monkeypatch.setattr(sigmetSender.graphic, 'setSigmet', lambda geo: pushed.append(geo))
        monkeypatch.setattr(sigmetSender.graphic, 'clear', lambda: cleared.append(True))

        # A fresh session pushes the composed shape onto the canvas
        sigmetSender.receive(makeSigmet(read_fixture))
        assert pushed and pushed[-1] is not None

        # A review (historical message) pushes it as well
        review = makeSigmet(read_fixture)
        review.id = 1
        review.created = datetime.datetime.utcnow()
        sigmetSender.receive(review)
        assert len(pushed) == 2 and pushed[-1] is not None

        # A CNL has no shape: the canvas is cleared instead
        sigmetSender.receive(makeSigmet(read_fixture, name='cnl_pass'))
        assert cleared

    def test_broken_sigmet_degrades_gracefully(self, sigmetSender, transmission, answers, read_fixture, monkeypatch):
        def brokenParser(*args, **kwargs):
            raise ValueError('broken')

        monkeypatch.setattr('tafor.ui.dialogs.send.SigmetParser', brokenParser)
        message = makeSigmet(read_fixture)
        sigmetSender.receive(message)

        # The preview degrades to empty instead of crashing the load
        assert not sigmetSender.canvasGroup.isVisibleTo(sigmetSender)
        assert not sigmetSender.rawGroup.isVisibleTo(sigmetSender)
        assert sigmetSender.sendButton.isVisibleTo(sigmetSender)

        sigmetSender.presenter.send()
        transmission.finish('')

        assert sigmetSender.rawGroup.isVisibleTo(sigmetSender)
        assert message.raw and message.id is not None


class TestCustomMessage:

    def test_load_and_send(self, customSender, transmission, answers):
        message = Other(text='TEST CUSTOM MESSAGE=', priority='FF', address='YUSO YUSI')

        customSender.presenter.load(message)

        # Fixed title, 'Received Messages' telegraph, Send visible, no Print
        assert customSender.windowTitle() == 'Send Custom Message'
        assert customSender.rawGroup.isVisibleTo(customSender)
        assert customSender.rawGroup.title() == 'Received Messages'
        assert not customSender.textGroup.isVisibleTo(customSender)
        assert customSender.sendButton.isVisibleTo(customSender)
        assert not customSender.printButton.isVisibleTo(customSender)
        assert 'ZCZC' in customSender.raw.toPlainText()
        assert 'FF YUSO YUSI' in customSender.raw.toPlainText()

        # No load or clear ever overwrites the window title
        customSender.clear()
        assert customSender.windowTitle() == 'Send Custom Message'

        customSender.receive(message)
        assert customSender.windowTitle() == 'Send Custom Message'
        assert customSender.rawGroup.title() == 'Received Messages'

        customSender.presenter.send()
        transmission.finish('')
        assert customSender.rawGroup.title() == 'Data has been sent to the serial port'


class TestTrendSender:

    def test_reload(self, qtbot, context, conf, database):
        sender = TrendSender(None, context, conf, repository=MessageRepository(database))
        qtbot.addWidget(sender)

        sender.receive(Trend(text='BECMG AT1200 CAVOK='))
        assert sender.sendButton.isVisibleTo(sender)

        sender.presenter.reload()
        assert sender.sendButton.isVisibleTo(sender)


class TestSenderPanes:
    """The canvas and the telegram are two pages of one stack.

    They were two independent group boxes, and refresh() showed one before
    hiding the other. With SetFixedSize on the dialog layout that left both
    on the column for a frame, so switching panes grew the window and then
    shrank it back.
    """

    @pytest.fixture
    def shown(self, qtbot, sigmetSender):
        sigmetSender.show()
        qtbot.waitExposed(sigmetSender)
        return sigmetSender

    def visiblePanes(self, sender):
        return [name for name, group in (('canvas', sender.canvasGroup),
                                         ('telegraph', sender.rawGroup))
                if group.isVisibleTo(sender)]

    def test_both_panes_are_pages_of_one_stack(self, sigmetSender):
        assert isinstance(sigmetSender.paneContent, QStackedWidget)
        assert sigmetSender.paneContent.indexOf(sigmetSender.canvasGroup) != -1
        assert sigmetSender.paneContent.indexOf(sigmetSender.rawGroup) != -1

    def test_the_message_preview_is_not_a_page(self, sigmetSender):
        # the preview can show together with either pane, so it must not be
        # switched away by the stack
        assert sigmetSender.paneContent.indexOf(sigmetSender.textGroup) == -1

    def test_at_most_one_pane_is_visible(self, shown, read_fixture, transmission, answers):
        shown.receive(makeSigmet(read_fixture))
        assert len(self.visiblePanes(shown)) <= 1

        shown.presenter.send()
        transmission.finish('')
        assert self.visiblePanes(shown) == ['telegraph']

    def test_switching_panes_keeps_the_window_width(self, shown, read_fixture, transmission, answers):
        # the height may change between panes (the telegram is taller), but a
        # width that jumps is the frame-by-frame flash this replaces
        shown.receive(makeSigmet(read_fixture))
        widths = [shown.width()]

        shown.presenter.send()
        transmission.finish('')
        widths.append(shown.width())

        shown.presenter.toggle()
        widths.append(shown.width())

        assert len(set(widths)) == 1, widths

    def test_no_pane_hides_the_whole_stack(self, shown):
        # a TAF has neither a canvas nor a telegram: the stack itself goes
        # away rather than leaving an empty group box behind
        shown.receive(Taf(text='TAF YUSO 100800Z 1009/1115 18005MPS CAVOK='))

        assert not shown.paneContent.isVisibleTo(shown)
        assert self.visiblePanes(shown) == []


class TestPrintMessage:

    @pytest.fixture
    def printSpy(self, monkeypatch):
        printed = []

        class FakePrintDialog:
            def __init__(self, printer, parent=None):
                self.printer = printer

            def exec(self):
                return QDialog.Accepted

        class FakeDocument:
            def setDefaultFont(self, font):
                self.font = font

        class FakeTextEdit:
            def __init__(self):
                self._doc = FakeDocument()
                self._html = ''

            def document(self):
                return self._doc

            def setHtml(self, html):
                self._html = html

            def print(self, printer):
                printed.append({'html': self._html, 'printer': printer})

        monkeypatch.setattr('tafor.ui.dialogs.send.QPrinter', lambda: object())
        monkeypatch.setattr('tafor.ui.dialogs.send.QPrintDialog', FakePrintDialog)
        monkeypatch.setattr('tafor.ui.dialogs.send.QTextEdit', FakeTextEdit)
        return printed

    def test_print_ftp_message_skips_aftn_decoder(self, sender, transmission, answers, read_fixture, conf, monkeypatch, printSpy):
        conf.set('communicationProtocol', 'ftp')
        message = makeTaf(read_fixture)
        sender.receive(message)
        sender.presenter.send()
        transmission.finish('')

        assert message.protocol == 'ftp'

        def failDecoder(*args, **kwargs):
            raise AssertionError('AFTNDecoder should not be called for non-AFTN messages')

        monkeypatch.setattr('tafor.ui.dialogs.send.AFTNDecoder', failDecoder)
        sender.print()

        assert len(printSpy) == 1
        html = printSpy[0]['html']
        assert 'Message Content' in html
        assert 'Raw Data' in html
        assert 'Sent Time' in html
        assert 'NNNN' in html
        assert '{} UTC'.format(message.created) in html
        assert 'Priority Indicator' not in html
        assert 'Send Address' not in html
        assert 'Originator Address' not in html

    def test_print_aftn_message_includes_aftn_headers(self, sender, transmission, answers, read_fixture, printSpy):
        message = makeTaf(read_fixture)
        sender.receive(message)
        sender.presenter.send()
        transmission.finish('')

        assert message.protocol == 'aftn'

        sender.print()

        assert len(printSpy) == 1
        html = printSpy[0]['html']
        assert 'Priority Indicator' in html
        assert 'Send Address' in html
        assert 'Originator Address' in html
        assert 'Message Content' in html
        assert 'Raw Data' in html
        assert 'Sent Time' in html
        assert 'ZCZC' in html
        assert '{} UTC'.format(message.created) in html

    def test_print_escapes_special_html_characters(self, sender, read_fixture, printSpy):
        message = makeTaf(read_fixture)
        message.raw = json.dumps(['ZCZC YMC0001\r\nGG YUSOYMYX\r\n011200 YUSOYMYX\r\nTAF <TEST> &\r\nNNNN'])
        message.protocol = 'aftn'
        message.created = datetime.datetime(2026, 6, 10, 8, 0)
        sender.receive(message)
        sender.print()

        assert len(printSpy) == 1
        html = printSpy[0]['html']
        assert '&lt;TEST&gt; &amp;' in html
        assert '<TEST>' not in html


class TestSenderEscapeAndCancel:

    def test_escape_before_send_backs_to_editor(self, sender, read_fixture, qtbot):
        received = spySignals(sender)
        sender.receive(makeTaf(read_fixture))
        sender.show()
        qtbot.waitExposed(sender)

        qtbot.keyClick(sender, Qt.Key_Escape)

        assert not sender.isVisible()
        assert sender.presenter.session is None
        assert received == ['backed']

    def test_escape_while_sending_closes_without_backing(
            self, sender, transmission, answers, read_fixture, qtbot):
        received = spySignals(sender)
        message = makeTaf(read_fixture)
        sender.receive(message)
        sender.show()
        qtbot.waitExposed(sender)
        sender.presenter.send()
        assert not sender.cancelButton.isEnabled()

        qtbot.keyClick(sender, Qt.Key_Escape)

        assert not sender.isVisible()
        assert sender.presenter.session is None
        assert sender.cancelButton.isEnabled()
        assert received == ['closed']

        transmission.finish('')
        assert message.id is not None
        assert received == ['closed', 'saved']

    def test_escape_after_sent_closes(self, sender, transmission, answers, read_fixture, qtbot):
        received = spySignals(sender)
        sender.receive(makeTaf(read_fixture))
        sender.show()
        qtbot.waitExposed(sender)
        sender.presenter.send()
        transmission.finish('')

        qtbot.keyClick(sender, Qt.Key_Escape)

        assert not sender.isVisible()
        assert sender.presenter.session is None
        assert received == ['saved', 'closed']

    def test_escape_in_review_mode_is_silent(self, sender, read_fixture, qtbot):
        received = spySignals(sender)
        message = makeTaf(read_fixture)
        message.id = 1
        message.created = datetime.datetime.utcnow() - datetime.timedelta(minutes=30)
        message.raw = json.dumps(['ZCZC YMC0001\r\nGG YUSOYMYX\r\n011200 YUSOYMYX\r\nTAF\r\nNNNN'])
        sender.receive(message)
        sender.show()
        qtbot.waitExposed(sender)

        qtbot.keyClick(sender, Qt.Key_Escape)

        assert not sender.isVisible()
        assert sender.presenter.session is None
        assert received == []

    def test_cancel_button_click_calls_cancel_once(self, sender, read_fixture, qtbot):
        received = spySignals(sender)
        calls = []
        originalCancel = sender.presenter.cancel

        def trackedCancel():
            calls.append(True)
            originalCancel()

        sender.presenter.cancel = trackedCancel
        sender.receive(makeTaf(read_fixture))
        sender.show()
        qtbot.waitExposed(sender)

        sender.cancelButton.click()

        assert len(calls) == 1
        assert not sender.isVisible()
        assert sender.presenter.session is None
        assert received == ['backed']
