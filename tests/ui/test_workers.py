"""Tests for tafor/ui/workers.py.

Covers the thread manager lifecycle, the CSV export worker, the context
bridge, the transmission queue and the run() methods of the network workers
with a patched client. The RPC worker needs a bound port and is covered in
tests/core/test_rpc.py.
"""

import csv
import datetime
import logging
import os
import threading
import time

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from PyQt5 import sip
from PyQt5.QtCore import QObject, pyqtSignal

from tafor.core.states import SequenceService
from tafor.core.telegram.channels import counterKey, Job
from tafor.ui.workers import (
    CheckUpgradeWorker, ContextBridge, ExportRecordWorker, FtpTestWorker,
    LayerWorker, MessageWorker, ThreadManager, TransmissionQueue,
    TransmissionWorker)


METAR = 'METAR ZJHK 210900Z 14004MPS 4500 -RA BKN030='


class DummyWorker(QObject):
    """Minimal worker for exercising the thread manager lifecycle."""
    finished = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.ran = False

    def run(self):
        self.ran = True
        self.finished.emit()


class BlockingWorker(QObject):
    """A worker with no stop(): like MessageWorker, run() blocks in IO and
    quit() cannot interrupt it until that call returns."""
    finished = pyqtSignal()

    def run(self):
        time.sleep(1.5)
        self.finished.emit()


@pytest.fixture
def manager():
    manager = ThreadManager()
    yield manager
    manager.cleanup()


class TestExportRecordWorker:

    def test_run_writes_csv_with_headers(self, qtbot, tmp_path):
        filename = str(tmp_path / 'records.csv')
        worker = ExportRecordWorker(filename, [('FT', 'TAF YUSO='), ('SA', METAR)],
                                    headers=('type', 'text'))

        with qtbot.waitSignal(worker.finished):
            worker.run()

        with open(filename, newline='') as file:
            rows = list(csv.reader(file))

        assert rows == [['type', 'text'], ['FT', 'TAF YUSO='], ['SA', METAR]]

    def test_run_without_headers_skips_header_row(self, qtbot, tmp_path):
        filename = str(tmp_path / 'records.csv')
        worker = ExportRecordWorker(filename, [['a', 1]])

        with qtbot.waitSignal(worker.finished):
            worker.run()

        with open(filename, newline='') as file:
            rows = list(csv.reader(file))

        assert rows == [['a', '1']]

    def test_run_reports_a_write_failure_without_raising(self, qtbot, tmp_path, caplog):
        """Regression: an exception escaping run() reaches sys.excepthook,
        whose default aborts the process with no traceback. A path that cannot
        be written is the operator's mistake, not a reason to die."""
        filename = str(tmp_path / 'missing' / 'records.csv')
        worker = ExportRecordWorker(filename, [['a', 1]], headers=('a',))

        with caplog.at_level(logging.ERROR, logger='tafor.workers'):
            with qtbot.waitSignal(worker.finished):
                worker.run()       # must not raise

        assert 'Failed to export records' in caplog.text
        assert not os.path.exists(filename)


class TestThreadManager:

    def test_create_registers_worker(self, manager):
        worker, thread = manager.createWorker(DummyWorker, workerId='x', reusable=True)

        assert manager._workers['x'] is worker
        assert manager._threads['x'] is thread

    def test_same_id_returns_same_pair(self, manager):
        first = manager.createWorker(DummyWorker, workerId='x', reusable=True)
        second = manager.createWorker(DummyWorker, workerId='x', reusable=True)

        assert first == second

    def test_reusable_worker_survives_finish(self, manager, qtbot):
        worker, thread = manager.createWorker(DummyWorker, workerId='x', reusable=True)

        with qtbot.waitSignal(worker.finished):
            thread.start()

        assert worker.ran is True
        assert manager._workers['x'] is worker

    def test_non_reusable_worker_unregisters_on_finish(self, manager, qtbot):
        worker, thread = manager.createWorker(DummyWorker, workerId='x')

        thread.start()
        qtbot.waitUntil(lambda: 'x' not in manager._threads)

        replacement = manager.createWorker(DummyWorker, workerId='x')
        assert replacement[0] is not worker

    def test_unregisters_only_after_the_thread_is_destroyed(self, manager, qtbot):
        """Regression: popping the references on finished destroyed a QThread
        that was still finishing. ~QThread then waited for it while the GUI
        thread held the GIL, the worker blocked acquiring the GIL in its own
        teardown, and the UI remained frozen for good."""
        seen = []
        unregister = manager.unregister

        def spy(workerId):
            seen.append(sip.isdeleted(manager._threads[workerId]))
            unregister(workerId)

        manager.unregister = spy
        worker, thread = manager.createWorker(DummyWorker, workerId='x')

        thread.start()
        del worker, thread      # the manager must hold the last references

        qtbot.waitUntil(lambda: 'x' not in manager._threads)

        assert seen == [True]
        assert manager._workers == {}

    def test_remove_worker_stops_and_unregisters(self, manager, qtbot):
        worker, thread = manager.createWorker(DummyWorker, workerId='x', reusable=True)
        thread.start()
        qtbot.waitUntil(thread.isRunning)

        manager.removeWorker('x')

        assert 'x' not in manager._threads
        replacement = manager.createWorker(DummyWorker, workerId='x', reusable=True)
        assert replacement[0] is not worker

    def test_remove_unknown_worker_is_harmless(self, manager):
        manager.removeWorker('missing')

    def test_cleanup_removes_everything(self, manager, qtbot):
        manager.createWorker(DummyWorker, workerId='a', reusable=True)
        manager.createWorker(DummyWorker, workerId='b', reusable=True)

        manager.cleanup()

        assert manager._threads == {}
        assert manager._workers == {}

    def test_a_worker_that_will_not_stop_is_left_registered(self, qtbot):
        """Regression: wait()'s return value used to be ignored, so a thread
        that was still running was unregistered anyway. The last Python
        reference then went away, the live QThread was destroyed, and the
        process aborted with no traceback (exit 127)."""
        manager = ThreadManager()
        worker, thread = manager.createWorker(BlockingWorker, workerId='slow', reusable=True)
        thread.start()
        qtbot.waitUntil(thread.isRunning)

        manager.removeWorker('slow')

        # The manager still holds the pair, which is what keeps the QThread
        # alive; the thread itself keeps running to the end of the test.
        assert manager._threads.get('slow') is thread
        assert manager._workers.get('slow') is worker
        assert thread.isRunning()

        # Let the blocking call finish; the thread then quits normally
        thread.wait(3000)

class TestContextBridge:

    def test_metar_notification_updates_context(self, qtbot, context):
        bridge = ContextBridge(context)

        bridge.notification.metar.setState({'message': METAR, 'validation': True})

        assert context.notification.metar.message() == METAR

    def test_sigmet_notification_updates_context(self, qtbot, context):
        message = 'ZJSA SIGMET 2 VALID 100730/101430 ZJHK-\nZJSA SANYA FIR OBSC TS='
        bridge = ContextBridge(context)

        bridge.notification.sigmet.setState({'message': message, 'validation': False})

        assert context.notification.sigmet.message() == message

    def test_other_message_reaches_event_bus(self, qtbot, context):
        received = []
        context.event.otherMessageReceived.connect(received.append)
        bridge = ContextBridge(context)

        bridge.other.submit('transient message')

        assert received == ['transient message']

    def test_sequence_bridge_is_read_only(self, qtbot, context):
        bridge = ContextBridge(context)

        assert bridge.sequence.preview() == (
            context.sequence.conf.channelSequenceNumber,
            context.sequence.conf.fileSequenceNumber,
        )
        assert not hasattr(bridge.sequence, 'rollover')
        assert not hasattr(bridge.sequence, 'advance')
        assert not hasattr(bridge.sequence, 'reset')


class TestNetworkWorkers:
    """run() is called directly; the client functions are patched so no
    network is touched."""

    def test_message_worker_emits_fetched(self, qtbot, monkeypatch):
        seen = []
        monkeypatch.setattr('tafor.ui.workers.fetchMessage', lambda url: (seen.append(url), {'SA': METAR})[1])
        worker = MessageWorker('http://feed.local')

        with qtbot.waitSignal(worker.fetched) as blocker:
            worker.run()

        assert seen == ['http://feed.local']
        assert blocker.args == [{'SA': METAR}]

    def test_message_worker_falls_back_to_default_url_when_empty(self, qtbot, monkeypatch):
        seen = []
        monkeypatch.setattr('tafor.ui.workers.fetchMessage', lambda url: (seen.append(url), {'SA': METAR})[1])
        worker = MessageWorker()

        with qtbot.waitSignal(worker.fetched):
            worker.run()

        assert seen == ['http://127.0.0.1:6575']

    def test_message_worker_reports_a_dead_connection(self, qtbot, monkeypatch):
        monkeypatch.setattr('tafor.ui.workers.fetchMessage',
                            Mock(side_effect=requests.exceptions.ConnectionError()))
        worker = MessageWorker('http://feed.local')

        with qtbot.waitSignal(worker.failed):
            worker.run()

    def test_message_worker_swallows_a_broken_payload(self, qtbot, monkeypatch):
        # a payload the app cannot use is a server matter: logged, not
        # emitted, and the operator's cache is kept
        monkeypatch.setattr('tafor.ui.workers.fetchMessage',
                            Mock(side_effect=ValueError('bad payload')))
        worker = MessageWorker('http://feed.local')
        emitted = []
        worker.fetched.connect(emitted.append)

        worker.run()

        assert emitted == []

    def test_layer_worker_emits_fetched(self, qtbot, monkeypatch):
        layers = [{'image': b'bytes', 'name': 'cloud'}]
        seen = []
        monkeypatch.setattr('tafor.ui.workers.layerInfo', lambda url: (seen.append(url), layers)[1])
        worker = LayerWorker('http://layer.local')

        with qtbot.waitSignal(worker.fetched) as blocker:
            worker.run()

        assert seen == ['http://layer.local']
        assert blocker.args == [layers]

    def test_layer_worker_reports_a_dead_connection(self, qtbot, monkeypatch):
        monkeypatch.setattr('tafor.ui.workers.layerInfo',
                            Mock(side_effect=requests.exceptions.Timeout()))
        worker = LayerWorker('http://layer.local')

        with qtbot.waitSignal(worker.failed):
            worker.run()

    def test_layer_worker_swallows_a_broken_payload(self, qtbot, monkeypatch):
        monkeypatch.setattr('tafor.ui.workers.layerInfo',
                            Mock(side_effect=ValueError('bad payload')))
        worker = LayerWorker('http://layer.local')
        emitted = []
        worker.fetched.connect(emitted.append)

        worker.run()

        assert emitted == []

    def test_check_upgrade_worker_stays_silent_on_failure(self, qtbot, monkeypatch, caplog):
        # Nothing in the UI waits on a failed check, so the worker must not
        # deliver a payload -- an empty one would read as "up to date".
        monkeypatch.setattr('tafor.ui.workers.repoRelease',
                            Mock(side_effect=requests.exceptions.Timeout()))
        worker = CheckUpgradeWorker()
        emitted = []
        worker.fetched.connect(emitted.append)

        with caplog.at_level(logging.WARNING):
            worker.run()

        assert emitted == []
        assert 'Release check' in caplog.text

    def test_check_upgrade_worker_emits_release(self, qtbot, monkeypatch):
        release = {'tag_name': 'v3.0.1'}
        monkeypatch.setattr('tafor.ui.workers.repoRelease', lambda url: release)
        worker = CheckUpgradeWorker()

        with qtbot.waitSignal(worker.fetched) as blocker:
            worker.run()

        assert blocker.args == [release]


class TestTransmissionQueue:
    """The worker is stubbed: the queue generates and dispatches
    synchronously on submission, the test delivers results with finish()"""

    def makeQueue(self, conf):
        calls = []
        worker = SimpleNamespace(prepare=lambda: None, stop=lambda: None, error='')
        queue = TransmissionQueue(worker, SequenceService(conf))
        queue.dispatch.connect(lambda kind, text, params: calls.append(
            {'kind': kind, 'text': text, 'params': params}))
        return queue, calls

    def makeJob(self, message=None, conf=None, **kwargs):
        from tafor.core.telegram.channels import Line

        message = message or SimpleNamespace(
            text='TEST=', priority='FF', address='YUSO YUSI',
            category='CUSTOM', heading=None)
        line = Line(conf, pinned=kwargs.pop('pinned', 'aftn'))
        return Job(message, line, settle=kwargs.pop('settle', None), **kwargs)

    def test_submit_generates_and_dispatches_when_idle(self, qtbot, conf):
        queue, calls = self.makeQueue(conf)
        settled = []
        job = self.makeJob(conf=conf, settle=lambda j, e: settled.append((j, e)))

        queue.submit(job)

        assert job.telegraph is not None
        assert calls[0]['kind'] == 'aftn'
        assert calls[0]['params']['port'] == conf.port
        assert queue.isBusy

        queue.finish('')
        assert settled == [(job, '')]
        assert not queue.isBusy

    def test_is_busy_stays_true_while_generating_telegram(self, qtbot, conf):
        queue, calls = self.makeQueue(conf)
        busyDuringGenerate = []
        job = self.makeJob(conf=conf)
        origGenerate = job.line.generate

        def probeGenerate(message):
            busyDuringGenerate.append(queue.isBusy)
            return origGenerate(message)

        job.line.generate = probeGenerate
        queue.submit(job)

        assert busyDuringGenerate == [True]
        assert queue.isBusy

    def test_serializes_and_generates_at_dispatch_time(self, qtbot, conf):
        queue, calls = self.makeQueue(conf)
        conf.set('channelSequenceNumber', 1)

        # The settle callback mirrors the presenter: the sequence number is
        # written back before the queue generates the next telegraph
        first = self.makeJob(conf=conf, settle=lambda j, e: conf.set(
            'channelSequenceNumber', j.telegraph.number))
        second = self.makeJob(conf=conf, settle=lambda j, e: None)
        queue.submit(first)
        queue.submit(second)

        # The second job waits untouched while the first is on the wire
        assert queue.pending == 1
        assert second.telegraph is None
        assert len(calls) == 1

        queue.finish('')

        assert second.telegraph.number == first.telegraph.number + 1
        assert len(calls) == 2
        queue.finish('')

    def test_the_queue_rolls_over_before_it_allocates(self, qtbot, conf, frozen_time, time_machine):
        time_machine.move_to(frozen_time)
        conf.set('channelSequenceNumber', 1)
        conf.set('fileSequenceNumber', 1)
        conf.set('sequenceDate', '')
        queue, calls = self.makeQueue(conf)

        def advance(job, error):
            conf.set(counterKey(job.protocol), job.telegraph.number)

        try:
            first = self.makeJob(conf=conf, settle=advance)
            queue.submit(first)
            queue.finish('')
            assert conf.get('channelSequenceNumber') == 2

            # A new UTC day resets the counters before the next dispatch reads them
            time_machine.move_to(frozen_time + datetime.timedelta(days=1))
            second = self.makeJob(conf=conf, settle=advance)
            queue.submit(second)

            assert second.telegraph.number == 2
            assert 'ZCZC YMC0001' in calls[1]['text']
            queue.finish('')
            assert conf.get('channelSequenceNumber') == 2
        finally:
            conf.set('channelSequenceNumber', 1)
            conf.set('fileSequenceNumber', 1)
            conf.set('sequenceDate', '')

    def test_generation_failure_settles_and_continues(self, qtbot, conf):
        queue, calls = self.makeQueue(conf)
        settled = []

        broken = self.makeJob(conf=conf, settle=lambda j, e: settled.append((j, e)))
        broken.line.generate = lambda message: 1 / 0
        following = self.makeJob(conf=conf, settle=lambda j, e: settled.append((j, e)))

        queue.submit(broken)
        queue.submit(following)

        # The broken job settled with the error, the queue moved on by itself
        assert settled[0][0] is broken and settled[0][1]
        assert queue.current is following
        assert len(calls) == 1

        queue.finish('')
        assert settled[1] == (following, '')

    def test_is_busy_stays_true_while_settling_with_queued_jobs(self, qtbot, conf):
        queue, calls = self.makeQueue(conf)
        busyDuringSettle = []

        first = self.makeJob(conf=conf, settle=lambda j, e: busyDuringSettle.append(queue.isBusy))
        second = self.makeJob(conf=conf, settle=lambda j, e: busyDuringSettle.append(queue.isBusy))
        queue.submit(first)
        queue.submit(second)

        queue.finish('')
        assert busyDuringSettle == [True]

        queue.finish('')
        assert busyDuringSettle == [True, False]
        assert not queue.isBusy

    def test_start_starts_the_worker_thread_when_present(self, qtbot, conf):
        worker = SimpleNamespace(prepare=lambda: None, stop=lambda: None, error='')
        thread = SimpleNamespace(started=0, start=lambda: setattr(thread, 'started', thread.started + 1))

        TransmissionQueue(worker, SequenceService(conf)).start()
        queue = TransmissionQueue(worker, SequenceService(conf), thread=thread)
        queue.start()

        assert thread.started == 1

    def test_ftp_dispatch_carries_channel_params(self, qtbot, conf, monkeypatch):
        queue, calls = self.makeQueue(conf)
        monkeypatch.setattr(conf, 'communicationProtocol', 'ftp')
        conf.set('fileSequenceNumber', 1)

        message = SimpleNamespace(
            text='TAF YUSO=', category='TAF', heading='FTZJ41 ZJHK 211400',
            priority=None, address=None)
        job = self.makeJob(message=message, conf=conf, pinned=None, settle=lambda j, e: None)
        queue.submit(job)

        assert calls[0]['kind'] == 'ftp'
        assert 'url' in calls[0]['params'] and 'filename' in calls[0]['params']
        queue.finish('')

    def test_a_failing_settle_does_not_wedge_the_queue(self, qtbot, conf):
        """Regression: settle used to run bare inside finish(), a Qt slot —
        an exception there aborts the process with no traceback."""
        queue, calls = self.makeQueue(conf)

        def broken(job, error):
            raise RuntimeError('the presenter blew up')

        first = self.makeJob(conf=conf, settle=broken)
        following = self.makeJob(conf=conf)         # no settle callback at all
        queue.submit(first)
        queue.submit(following)

        assert len(calls) == 1
        queue.finish('')                            # must not raise

        assert len(calls) == 2                      # the queue moved on by itself
        queue.finish('')

    def test_a_failing_settle_does_not_stop_the_failure_path(self, qtbot, conf):
        queue, calls = self.makeQueue(conf)

        def broken(job, error):
            raise RuntimeError('the presenter blew up')

        bad = self.makeJob(conf=conf, settle=broken)
        bad.line.generate = lambda message: 1 / 0
        following = self.makeJob(conf=conf)
        queue.submit(bad)
        queue.submit(following)

        assert len(calls) == 1
        assert queue.isBusy
        queue.finish('')

    def test_stop_settles_with_the_outcome_of_the_real_worker(self, qtbot, conf):
        """The stub worker cannot catch a wrong outcome: stop() must not read
        error before the transmit still on the wire has written it."""
        worker = TransmissionWorker()
        queue = TransmissionQueue(worker, SequenceService(conf))
        settled = []

        job = self.makeJob(conf=conf, settle=lambda j, e: settled.append((j, e)))
        queue.submit(job)                           # prepare() ran, the worker is idle

        def wire():
            time.sleep(0.2)
            worker.error = 'serial port offline'
            worker.idle.set()

        threading.Thread(target=wire, daemon=True).start()
        queue.stop()

        assert settled == [(job, 'serial port offline')]
        assert not queue.isBusy

    def test_stop_after_timeout_settles_the_job_as_failed(self, qtbot, conf):
        """A dead wire: idle never sets, so worker.stop() runs out of
        time. The in-flight job must settle as a failure — an empty error
        would archive a telegram that may be half-written on the wire."""
        worker = TransmissionWorker()
        worker.idle.clear()                    # the transmit never returns
        queue = TransmissionQueue(worker, SequenceService(conf))
        settled = []

        job = self.makeJob(conf=conf, settle=lambda j, e: settled.append((j, e)))
        queue.submit(job)
        queue.current = job                     # pretend it is on the wire

        queue.stop(timeout=0.1)

        assert len(settled) == 1
        assert settled[0][0] is job
        assert 'abandoned' in settled[0][1]
        assert not queue.isBusy

    def test_worker_stop_returns_immediately_once_abandoned(self, qtbot):
        """Shutdown calls stop() twice (queue, then thread manager). The
        second call must not burn the timeout again."""
        worker = TransmissionWorker()
        worker.idle.clear()

        assert worker.stop(timeout=0.1) is False
        started = time.monotonic()
        assert worker.stop(timeout=30) is False
        assert time.monotonic() - started < 1


class TestTransmissionWorker:

    def test_transmit_serial_success(self, qtbot, monkeypatch):
        sent = []
        monkeypatch.setattr('tafor.ui.workers.serialComm', lambda text, **params: sent.append((text, params)))
        worker = TransmissionWorker()

        with qtbot.waitSignal(worker.done) as blocker:
            worker.transmit('aftn', 'TEST=', {'port': 'COM1', 'baudrate': 9600})

        assert blocker.args == ['']
        assert sent[0][0] == 'TEST='
        assert sent[0][1]['port'] == 'COM1'
        assert worker.idle.is_set() is True

    def test_transmit_ftp_dispatch(self, qtbot, monkeypatch):
        sent = []
        monkeypatch.setattr('tafor.ui.workers.ftpComm', lambda text, **params: sent.append((text, params)))
        worker = TransmissionWorker()

        with qtbot.waitSignal(worker.done):
            worker.transmit('ftp', 'TEST=', {'url': 'ftp://x', 'filename': 'f'})

        assert sent[0][1] == {'url': 'ftp://x', 'filename': 'f'}

    def test_transmit_failure_reports_error(self, qtbot, monkeypatch):
        def broken(text, **params):
            raise OSError('port busy')

        monkeypatch.setattr('tafor.ui.workers.serialComm', broken)
        worker = TransmissionWorker()

        with qtbot.waitSignal(worker.done) as blocker:
            worker.transmit('aftn', 'TEST=', {})

        assert blocker.args == ['port busy']
        assert worker.error == 'port busy'
        assert worker.idle.is_set() is True

    def test_stop_returns_immediately_when_idle(self, qtbot):
        worker = TransmissionWorker()
        start = time.time()
        worker.stop()
        assert time.time() - start < 1

    def test_stop_waits_for_the_transmission_in_flight(self, qtbot):
        """Regression: the wait broke out on its first pass, because error is
        '' both before and during a transmit — never None."""
        worker = TransmissionWorker()
        worker.prepare()

        def wire():
            time.sleep(0.2)
            worker.error = 'port busy'
            worker.idle.set()

        threading.Thread(target=wire, daemon=True).start()

        start = time.time()
        worker.stop()

        assert time.time() - start >= 0.2
        assert worker.idle.is_set() is True
        assert worker.error == 'port busy'


class TestFtpTestWorker:

    def test_ftp_test_worker_succeeds_via_ftp_connect(self, qtbot, monkeypatch):
        from contextlib import contextmanager

        seen = []

        @contextmanager
        def fakeConnect(url):
            seen.append(url)
            yield None

        monkeypatch.setattr('tafor.ui.workers.ftpConnect', fakeConnect)
        worker = FtpTestWorker('ftp://user:pass@example.com/drop')

        with qtbot.waitSignal(worker.done) as blocker:
            worker.run()

        assert seen == ['ftp://user:pass@example.com/drop']
        assert blocker.args == ['']

    def test_ftp_test_worker_reports_connection_error(self, qtbot, monkeypatch):
        from contextlib import contextmanager

        @contextmanager
        def brokenConnect(url):
            raise OSError('login failed')
            yield

        monkeypatch.setattr('tafor.ui.workers.ftpConnect', brokenConnect)
        worker = FtpTestWorker('ftp://example.com/drop')

        with qtbot.waitSignal(worker.done) as blocker:
            worker.run()

        assert blocker.args == ['login failed']


if __name__ == '__main__':
    pytest.main([__file__])
