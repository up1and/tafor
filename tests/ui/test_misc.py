"""Tests for the window-frame parts in tafor/ui/panels/frame.py."""

import datetime
import re

import pytest

from PyQt5.QtCore import QSize
from PyQt5.QtGui import QFont, QImage
from PyQt5.QtWidgets import QMessageBox

from tafor.ui.map import OutlinedLabel
from tafor.ui.panels import Clock, LicenseEditor, RemindMessageBox, TafBoard


@pytest.fixture
def container(qtbot):
    from PyQt5.QtWidgets import QVBoxLayout, QWidget
    widget = QWidget()
    qtbot.addWidget(widget)
    layout = QVBoxLayout(widget)
    widget.setLayout(layout)
    return widget, layout


class TestOutlinedLabel:

    @pytest.fixture
    def label(self, qtbot):
        label = OutlinedLabel('SIGMET')
        qtbot.addWidget(label)
        return label

    def test_scaled_thickness_follows_point_size(self, label):
        font = QFont()
        font.setPointSize(50)
        label.setFont(font)

        assert label.outlineThickness() == pytest.approx(50 / 25)

    def test_fixed_thickness(self, label):
        label.setScaledOutlineMode(False)
        label.setOutlineThickness(3)

        assert label.outlineThickness() == 3

    def test_thickness_is_clamped_to_one(self, label):
        label.setScaledOutlineMode(False)
        label.setOutlineThickness(0.1)

        assert label.outlineThickness() == 1

    def test_size_hint_grows_with_outline(self, label):
        from PyQt5.QtWidgets import QLabel
        base = QLabel('SIGMET')
        base.setFont(label.font())

        thickness = label.outlineThickness()
        grow = QSize(2 * round(thickness), 2 * round(thickness))

        assert label.sizeHint() == base.sizeHint() + grow

    def test_paint_with_text_does_not_crash(self, label):
        label.resize(200, 40)
        image = QImage(200, 40, QImage.Format_ARGB32)
        label.render(image)

        assert not image.isNull()

    # Note: painting an EMPTY OutlinedLabel raises IndexError inside
    # paintEvent (self.text()[0], misc.py:74). Qt swallows the exception and
    # pytest-qt reports it at teardown, so it cannot be pinned with
    # pytest.raises here; see the design notes.


class TestTafBoard:
    """The board is a passive view: the text is computed by AerodromeFeature
    and pushed in through setText()."""

    @pytest.fixture
    def board(self, qtbot, container):
        widget, layout = container
        board = TafBoard(widget, layout)
        qtbot.addWidget(board)
        return board

    def test_set_text_renders_the_period_key(self, board):
        board.setText('FT1011')

        assert board.board.text() == 'FT1011'

    def test_set_text_to_empty_clears_the_board(self, board):
        board.setText('FT1011')
        board.setText('')

        assert board.board.text() == ''


class TestClock:

    def test_tick_formats_utc(self, qtbot, container):
        widget, layout = container
        clock = Clock(widget, layout)
        qtbot.addWidget(clock)
        try:
            clock.tick()
            assert re.match(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$', clock.label.text())
        finally:
            clock.timer.stop()

    def test_timer_is_parented_to_clock(self, qtbot, container):
        widget, layout = container
        clock = Clock(widget, layout)
        qtbot.addWidget(clock)
        try:
            assert clock.timer.parent() is clock
        finally:
            clock.timer.stop()


class TestLicenseEditor:
    """Self-contained license dialog: normalises, verifies, persists, and
    emits ``changed``."""

    @pytest.fixture
    def license_conf(self, conf):
        yield conf
        conf.license = ''
        conf.airport = 'YUSO'

    @pytest.fixture
    def editor(self, qtbot, license_conf, context):
        editor = LicenseEditor(conf=license_conf, context=context)
        qtbot.addWidget(editor)
        return editor

    def test_enter_without_airport_shows_hint(self, editor, license_conf, monkeypatch):
        hints = []
        license_conf.airport = ''
        monkeypatch.setattr(QMessageBox, 'information', lambda *args: hints.append(args))

        editor.enter()

        assert len(hints) == 1
        assert not editor.isVisible()

    def test_enter_with_airport_opens_dialog(self, editor, license_conf):
        editor.enter()

        assert editor.isVisible() is True

    def test_submit_valid_token_normalizes_stores_and_emits_changed(
            self, editor, license_conf, context, monkeypatch):
        changed = []
        editor.changed.connect(lambda: changed.append(True))
        monkeypatch.setattr(
            context.license, 'license',
            lambda token=None: {'airport': 'YUSO'} if token else ({'register': 'YUSO'} if license_conf.license else {}))
        editor.textarea.setPlainText('  my token\n')

        editor.submit()

        assert license_conf.license == 'mytoken'
        assert editor.textarea.toPlainText() == ''
        assert changed == [True]
        assert editor.isRegistered() is True

    def test_submit_invalid_token_reports_error_and_keeps_state(
            self, editor, license_conf, context, monkeypatch):
        criticals = []
        changed = []
        editor.changed.connect(lambda: changed.append(True))
        monkeypatch.setattr(context.license, 'license', lambda token=None: {})
        monkeypatch.setattr(QMessageBox, 'critical', lambda *args: criticals.append(args))
        editor.textarea.setPlainText('BAD')

        editor.submit()

        assert len(criticals) == 1
        assert license_conf.license == ''
        assert changed == []

    def test_remove_declined_keeps_license(self, editor, license_conf, monkeypatch):
        changed = []
        editor.changed.connect(lambda: changed.append(True))
        license_conf.license = 'TOKEN'
        monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.No)

        editor.remove()

        assert license_conf.license == 'TOKEN'
        assert changed == []

    def test_remove_confirmed_clears_license_and_emits_changed(
            self, editor, license_conf, monkeypatch):
        changed = []
        editor.changed.connect(lambda: changed.append(True))
        license_conf.license = 'TOKEN'
        monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.Yes)

        editor.remove()

        assert license_conf.license == ''
        assert changed == [True]


class TestRemindMessageBox:

    def test_offers_dismiss_and_snooze(self, qtbot):
        box = RemindMessageBox()
        qtbot.addWidget(box)

        texts = sorted(button.text() for button in box.buttons())

        assert texts == ['Dismiss', 'Snooze']

    def test_show_without_parent_does_not_raise(self, qtbot):
        box = RemindMessageBox()
        qtbot.addWidget(box)

        box.show()

        assert box.isVisible() is True


if __name__ == '__main__':
    pytest.main([__file__])
