import logging

import pytest

from tafor.core.events import Signal


def test_emit_forwards_arguments_and_supports_disconnect():
    signal = Signal()
    received = []

    def first(*args):
        received.append(('first', args))

    def second(*args):
        received.append(('second', args))

    signal.connect(first)
    signal.connect(second)
    signal.emit('a', 1)
    assert received == [('first', ('a', 1)), ('second', ('a', 1))]

    received.clear()
    signal.disconnect(first)
    signal.emit('b', 2)
    assert received == [('second', ('b', 2))]


def test_disconnect_during_emit_still_notifies_remaining_handlers():
    signal = Signal()
    received = []

    def first():
        received.append('first')
        signal.disconnect(first)

    def second():
        received.append('second')

    signal.connect(first)
    signal.connect(second)
    signal.emit()

    assert received == ['first', 'second']


def test_emit_isolates_handler_exception_and_logs_traceback(caplog):
    signal = Signal()
    received = []

    def broken(value):
        raise RuntimeError('subscriber blew up')

    def healthy(value):
        received.append(value)

    signal.connect(broken)
    signal.connect(healthy)

    with caplog.at_level(logging.ERROR, logger='tafor.events'):
        signal.emit('payload')

    assert received == ['payload']
    assert len(caplog.records) == 1
    record = caplog.records[0]
    assert 'Error in signal handler' in record.message
    assert record.exc_info is not None
    assert record.exc_info[0] is RuntimeError


def test_emit_does_not_swallow_base_exception():
    signal = Signal()
    received = []

    def interrupt():
        raise KeyboardInterrupt()

    def healthy():
        received.append('should not run')

    signal.connect(interrupt)
    signal.connect(healthy)

    with pytest.raises(KeyboardInterrupt):
        signal.emit()

    assert received == []
