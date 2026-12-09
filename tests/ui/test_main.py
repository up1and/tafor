"""Tests for the main window, MessageFeed, AlertHost, Features, and RecentBoard."""
import base64
import os
import sys
import logging
import datetime

from types import SimpleNamespace

import pytest

from PyQt5.QtCore import QEvent, QObject, QUrl, Qt, pyqtSignal
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import QMessageBox, QSizePolicy, QSystemTrayIcon

from tafor import __version__
from tafor.core.config import createConfig
from tafor.core.license import License
from tafor.core.models import Metar, Sigmet, Taf, createDatabase
from tafor.core.parsers import SigmetParser
from tafor.core.repositories import Repositories
from tafor.core.states import createContext
from tafor.core.utils.common import iconPath
from tafor.ui import main as main_module
from tafor.ui.main import (
    AerodromeFeature,
    AlertHost,
    MainWindow,
    MessageFeed,
    SigmetFeature,
    renderSvg,
    restartArgs,
    trayIcon,
)
from tafor.ui.panels import (
    NotificationCard, NotificationModel, RecentBoard, ReviewCard, ReviewModel,
)
from tafor.ui.workers import CheckUpgradeWorker, LayerWorker, MessageWorker, WorkerPool
from tests.mocks import MockConfig


TAF_TEXT = 'TAF ZPPP 100800Z 1009/1018 32008G15MPS 9999 SCT020='
METAR_TEXT = 'METAR ZJHK 210900Z 14004MPS 4500 -RA BKN030='
SIGMET_ACTIVE = ('ZJSA SIGMET 2 VALID 100730/101430 ZJHK-\n'
                 'ZJSA SANYA FIR OBSC TS FCST WI E11223 N1829 - E11142 N1916 TOP FL030 MOV N 300KMH NC=')

MOMENT = datetime.datetime(2026, 6, 10, 8, 0)


class FakeWorker(QObject):
    """Carries the signals the real workers emit, and nothing else."""

    fetched = pyqtSignal(object)
    finished = pyqtSignal()
    done = pyqtSignal(object)
    failed = pyqtSignal()


class FakeThread(QObject):
    finished = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.running = False
        self.starts = 0

    def isRunning(self):
        return self.running

    def start(self):
        self.starts += 1
        self.running = True


class FakePool:
    """A WorkerPool handing back inert workers instead of real threads."""

    def __init__(self):
        self.created = []
        self.threads = []
        self.workers = []

    def create(self, workerClass, *args, workerId=None, reusable=False, **kwargs):
        worker, thread = FakeWorker(), FakeThread()
        self.created.append(workerClass)
        self.threads.append(thread)
        self.workers.append(worker)
        return worker, thread


def cardModel(uuid, type='FT', created=None, **kwargs):
    message = SimpleNamespace(uuid=uuid, confirmed=False, type=type)
    return ReviewModel(
        uuid=uuid,
        type=type,
        created=created or datetime.datetime.utcnow(),
        message=message,
        text=kwargs.pop('text', 'TAF YUSO 231200Z 2312/2412='),
        **kwargs)


def notificationModel(expired=False, html='<p>METAR</p>', tips=None, passed=True, validation=False):
    delta = datetime.timedelta(minutes=20) if expired else datetime.timedelta(minutes=1)
    validations = {
        'html': html,
        'tips': [] if tips is None else list(tips),
        'pass': passed,
        'validation': validation,
    }
    return NotificationModel(
        created=datetime.datetime.utcnow() - delta,
        validations=validations)


def polygonGeo(lat=0.0, hazard='ts'):
    return {'features': [{'geometry': {'type': 'Polygon',
           'coordinates': [[0, lat], [2, lat], [2, 1 + lat], [0, 1 + lat], [0, lat]]},
           'properties': {'hazard': hazard, 'location': 'initial'}}]}


def titles(board):
    return [board.cardLayout.itemAt(i).widget().model.type
            for i in range(board.cardLayout.count())]


def addStoredMetar(repositories):
    metar = Metar(type='SA', text=METAR_TEXT)
    repositories.message.add(metar)
    return metar


class StubMetarParser:
    """A metar parser with the answers handleNotification asks for."""

    def __init__(self, same=False, hasTrend=False, valid=True):
        self.same = same
        self.trend = hasTrend
        self.valid = valid
        self.validated = 0

    def isSameObservation(self, text):
        return self.same

    def validate(self):
        self.validated += 1

    def hasTrend(self):
        return self.trend

    def isValid(self):
        return self.valid


class FakeSound:
    def __init__(self):
        self.plays = 0
        self.stops = 0
        self.previews = []

    def play(self):
        self.plays += 1

    def stop(self):
        self.stops += 1

    def preview(self, volume):
        self.previews.append(volume)


class FakeAlerts:
    """Minimal AlertHost double for testing Features without Qt dialogs or audio."""

    def __init__(self):
        self.sounds = {}
        self.soundStates = {}
        self.played = []
        self.previews = []
        self.reminders = {}
        self.cancelled = []
        self.closed = 0

    def registerSound(self, name, sound):
        self.sounds[name] = sound

    def playOnce(self, name):
        self.played.append(name)

    def setSound(self, name, playing):
        self.soundStates[name] = playing

    def preview(self, name, volume):
        self.previews.append((name, volume))

    def remind(self, key, text, onAccept=None, onReject=None):
        self.reminders[key] = (text, onAccept, onReject)

    def cancel(self, key):
        self.reminders.pop(key, None)
        self.cancelled.append(key)

    def close(self):
        self.closed += 1


def installFakeSounds(alerts):
    sounds = {name: FakeSound() for name in alerts.sounds}
    alerts.sounds = sounds
    return sounds


@pytest.fixture
def repositories(database):
    return Repositories(database)


@pytest.fixture
def board(qtbot, conf):
    board = RecentBoard(None, conf=conf, expiryMinutes=10)
    qtbot.addWidget(board)
    return board


@pytest.fixture
def remind_conf(conf):
    yield conf
    conf.remindTaf = True
    conf.remindSigmet = True


@pytest.fixture
def sound_conf(conf):
    yield conf
    conf.remindTrend = True


class TestRecentBoard:
    """The board the window renders into."""

    def test_sync_creates_cards_in_order(self, board):
        board.sync([cardModel('a', 'FT'), cardModel('b', 'TREND'), cardModel('c', 'WS')])

        assert titles(board) == ['FT', 'TREND', 'WS']

    def test_sync_removes_stale_cards(self, board):
        board.sync([cardModel('a', 'FT'), cardModel('b', 'TREND'), cardModel('c', 'WS')])
        board.sync([cardModel('a', 'FT'), cardModel('c', 'WS')])

        assert titles(board) == ['FT', 'WS']

    def test_sync_reorders_existing_cards(self, board):
        board.sync([cardModel('a', 'FT'), cardModel('b', 'TREND')])
        board.sync([cardModel('b', 'TREND'), cardModel('a', 'FT')])

        assert titles(board) == ['TREND', 'FT']

    def test_sync_refreshes_incrementally(self, board):
        board.sync([cardModel('a', text='OLD')])
        board.sync([cardModel('a', text='NEW')])

        card = board.cards['a']
        assert card.model.text == 'NEW'
        assert card.text.text() == 'NEW'

    def test_sync_updates_sigmet_reminder_from_model(self, board):
        board.sync([cardModel('s', 'WS', reminded=False)])
        assert board.cards['s'].remind is False

        board.sync([cardModel('s', 'WS', reminded=True)])
        assert board.cards['s'].remind is True

    def test_review_card_renders_report(self, board):
        board.sync([cardModel('a', 'FT', text='TAF YUSO 231200Z 2312/2412=')])

        card = board.cards['a']
        assert card.group.title() == 'FT'
        assert card.text.text() == 'TAF YUSO 231200Z 2312/2412='
        assert card.timeLabel.text() == card.model.created.strftime('%Y-%m-%d %H:%M:%S')

    def test_metar_review_card_hides_action_buttons(self, board):
        board.sync([cardModel('m', 'SA', text=METAR_TEXT)])

        card = board.cards['m']
        assert card.group.title() == 'SA'
        assert card.text.text() == METAR_TEXT
        assert card.markButton.isHidden()
        assert card.replyButton.isHidden()
        assert card.reminderButton.isHidden()
        assert card.signLabel.isHidden()

    def test_notification_card_renders_html(self, board):
        board.sync([notificationModel()])

        card = board.cards[None]
        assert isinstance(card, NotificationCard)
        assert card.text.text() == '<p>METAR</p>'
        assert card.timeLabel.text()

    def test_notification_refreshes_in_place(self, board):
        board.sync([notificationModel(expired=False)])
        board.sync([notificationModel(expired=True)])

        assert board.cardLayout.count() == 1
        card = board.cards[None]
        assert card.expired is False

    def test_notification_reuse_updates_sign_label(self, board):
        def expectedImage(name):
            return QPixmap(iconPath(name)).scaled(24, 24, Qt.KeepAspectRatio, Qt.SmoothTransformation).toImage()

        board.sync([notificationModel(validation=False)])
        card = board.cards[None]
        assert card.signLabel.isHidden()
        assert card.signLabel.pixmap() is None or card.signLabel.pixmap().isNull()

        board.sync([notificationModel(validation=True, passed=True)])
        assert board.cards[None] is card
        assert not card.signLabel.isHidden()
        assert card.signLabel.pixmap().toImage() == expectedImage('protect.png')

        board.sync([notificationModel(validation=True, passed=False)])
        assert board.cards[None] is card
        assert not card.signLabel.isHidden()
        assert card.signLabel.pixmap().toImage() == expectedImage('warning-shield.png')

        board.sync([notificationModel(validation=False)])
        assert board.cards[None] is card
        assert card.signLabel.isHidden()
        assert card.signLabel.pixmap() is None or card.signLabel.pixmap().isNull()

    def test_notification_reuse_clears_and_hides_stale_tips(self, board):
        board.sync([notificationModel(tips=['Check visibility'])])
        card = board.cards[None]
        assert not card.tip.isHidden()
        assert 'Check visibility' in card.tip.text()

        board.sync([notificationModel(tips=[])])
        assert board.cards[None] is card
        assert card.tip.isHidden()
        assert card.tip.text() == ''

    def test_set_reminder_enabled(self, board):
        board.sync([cardModel('s', 'WS')])

        board.setReminderEnabled('s', True)

        assert board.cards['s'].remind is True

    def test_expired_notification_emits_once(self, board):
        expired = []
        board.expired.connect(expired.append)
        board.sync([notificationModel(expired=True)])

        board.tick()
        assert expired == [None]

        board.tick()
        assert expired == [None]

    def test_fresh_notification_does_not_expire(self, board):
        expired = []
        board.expired.connect(expired.append)
        board.sync([notificationModel(expired=False)])

        board.tick()

        assert expired == []

    def test_expired_state_resets_on_model_refresh(self, board):
        board.sync([notificationModel(expired=True)])
        board.tick()

        board.sync([notificationModel(expired=False)])
        board.tick()

        card = board.cards[None]
        assert card.expired is False

    def test_sigmet_card_embeds_map(self, board):
        board.sync([cardModel('s', 'WS', geo=polygonGeo())])

        card = board.cards['s']
        assert card.map is not None
        assert card.map.parent() is card.group
        assert card.map.width() == 200
        assert card.group.title() == 'WS'

    def test_sigmet_map_overlays_full_height(self, board, qtbot):
        board.sync([cardModel('s', 'WS', geo=polygonGeo())])
        board.resize(800, board.heightForWidth(800))
        board.show()
        qtbot.waitExposed(board)

        card = board.cards['s']
        inner = card.group.contentsRect()
        assert card.map.height() == inner.height() > 50
        assert card.map.y() == inner.y()
        assert card.map.x() + card.map.width() == inner.x() + inner.width()

    def test_sigmet_map_sits_below_tools_buttons(self, board):
        board.sync([cardModel('s', 'WS', geo=polygonGeo())])

        card = board.cards['s']
        children = card.group.children()
        assert children.index(card.toolsWidget) > children.index(card.map)

    def test_sigmet_card_replaces_map_on_geo_change(self, board):
        board.sync([cardModel('s', 'WS', geo=polygonGeo())])
        card = board.cards['s']
        original = card.map

        board.sync([cardModel('s', 'WS', geo=polygonGeo(lat=1.0))])

        assert card.map is not original
        assert card.map.parent() is card.group

    def test_sigmet_card_removes_map_when_geo_cleared(self, board):
        board.sync([cardModel('s', 'WS', geo=polygonGeo())])
        card = board.cards['s']
        assert card.map is not None

        board.sync([cardModel('s', 'WS', geo=None)])

        assert card.map is None

    def test_card_without_geo_has_no_map(self, board):
        board.sync([cardModel('a', 'FT')])

        assert board.cards['a'].map is None

    def test_card_grows_with_long_text(self, board):
        board.sync([
            cardModel('short', text='TAF YUSO 231200Z 2312/2412='),
            cardModel('long', text='TAF YUSO ' + ' '.join(['11111'] * 120) + '='),
        ])

        short = board.cards['short']
        long = board.cards['long']
        assert short.sizePolicy().verticalPolicy() == QSizePolicy.Minimum
        assert long.heightForWidth(800) > short.heightForWidth(800)


class TestMessageFeed:

    @pytest.fixture
    def pool(self):
        return FakePool()

    @pytest.fixture
    def feed(self, qtbot, conf, context, repositories, pool):
        controller = MessageFeed(context, conf, repositories, pool)
        yield controller
        controller.stop()

    def test_store_filters_by_configured_subscribed_types(
            self, feed, conf, database):
        original = conf.sigmetEnabled
        try:
            conf.sigmetEnabled = False
            feed.store({'FT': TAF_TEXT, 'WS': SIGMET_ACTIVE})
            with database.session() as session:
                assert session.query(Taf).count() == 1
                assert session.query(Sigmet).count() == 0
        finally:
            conf.sigmetEnabled = original

    def test_start_arms_timer_creates_worker_and_polls(self, feed, pool, conf):
        conf.messageUrl = 'http://feed.local'
        feed.start()

        assert MessageWorker in pool.created
        assert feed.messageWorker.url == 'http://feed.local'
        assert feed.timer.isActive() is True
        assert feed.timer.interval() == 60 * 1000
        assert feed.messageThread.isRunning() is True

    def test_stop_stops_timer(self, feed):
        feed.start()
        feed.stop()

        assert feed.timer.isActive() is False

    def test_tick_polls_messages_and_emits_ticked(self, feed):
        ticks = []
        feed.ticked.connect(lambda: ticks.append(True))
        feed.start()
        feed.messageThread.running = False

        feed.tick()

        assert feed.messageThread.isRunning() is True
        assert ticks == [True]

    def test_store_saves_new_messages_and_emits_stored(self, feed, database):
        batches = []
        feed.stored.connect(batches.append)

        feed.store({'FT': TAF_TEXT})

        assert len(batches) == 1
        assert len(batches[0]) == 1
        assert batches[0][0].text == TAF_TEXT
        with database.session() as session:
            stored = session.query(Taf).filter(Taf.type == 'FT').first()
            assert stored is not None
            assert stored.text == TAF_TEXT

    def test_store_confirms_known_messages(self, feed, database):
        created = datetime.datetime.utcnow() - datetime.timedelta(hours=1)
        with database.session() as session:
            session.add(Taf(type='FT', text=TAF_TEXT, created=created))

        feed.store({'FT': TAF_TEXT})

        with database.session() as session:
            stored = session.query(Taf).filter(Taf.type == 'FT').first()
            assert stored.confirmed is not None

    def test_store_ignores_unchanged_payload(self, feed):
        batches = []
        feed.stored.connect(batches.append)

        feed.store({'FT': TAF_TEXT})
        feed.store({'FT': TAF_TEXT})

        assert len(batches) == 1

    def test_the_feed_event_fires_after_the_commit(self, feed, context, database):
        seen = []

        def probe():
            with database.session() as session:
                seen.append(session.query(Taf).filter(Taf.type == 'FT').count())

        context.event.messagesStored.connect(probe)

        feed.store({'FT': TAF_TEXT})

        assert seen == [1]

    def test_a_failed_store_leaves_the_payload_for_a_retry(
            self, feed, context, database, monkeypatch):
        attempts = []
        save = feed.repositories.message.save

        def fail_once(messages, types=None):
            attempts.append(messages)
            if len(attempts) == 1:
                raise RuntimeError('database is gone')
            return save(messages, types=types)

        monkeypatch.setattr(feed.repositories.message, 'save', fail_once)

        feed.store({'FT': TAF_TEXT})
        assert context.message.message() == {}

        feed.store({'FT': TAF_TEXT})
        assert context.message.message() == {'FT': TAF_TEXT}
        assert len(attempts) == 2

        with database.session() as session:
            assert session.query(Taf).filter(Taf.type == 'FT').first() is not None

    def test_worker_signals_route_to_store_and_connection_lost(self, feed, context):
        batches, notices = [], []
        feed.stored.connect(batches.append)
        feed.notified.connect(lambda *args: notices.append(args))
        feed.start()

        feed.messageWorker.fetched.emit({})
        assert notices == []
        assert context.message.message() == {}

        feed.messageWorker.fetched.emit({'FT': TAF_TEXT})
        assert len(batches) == 1

        feed.messageWorker.failed.emit()
        assert notices == [
            ('Connection Error',
             'Unable to connect remote message data source, please check the settings or network status.',
             'warning')
        ]


class TestAlertHost:

    @pytest.fixture
    def alerts(self, qtbot):
        host = AlertHost()
        installFakeSounds(host)
        yield host
        host.close()

    def test_sound_channels_play_stop_set_preview_and_ignore_unknown(self, alerts):
        alerts.registerSound('trend', FakeSound())
        alerts.registerSound('alarm', FakeSound())

        alerts.setSound('trend', True)
        alerts.setSound('trend', False)
        alerts.playOnce('notification')
        alerts.preview('alarm', 75)
        alerts.playOnce('missing')
        alerts.stopSound('missing')
        alerts.setSound('missing', True)
        alerts.preview('missing', 50)

        assert alerts.sounds['trend'].plays == 1
        assert alerts.sounds['trend'].stops == 1
        assert alerts.sounds['notification'].plays == 1
        assert alerts.sounds['alarm'].previews == [75]

    def test_remind_cancel_accept_and_reject_callbacks(self, alerts):
        dismissed, snoozed = [], []
        alerts.registerSound('taf', FakeSound())

        alerts.remind(
            'taf', 'Time to issue FT1012',
            onAccept=lambda: dismissed.append(True),
            onReject=lambda: snoozed.append(True),
        )
        box = alerts.reminders['taf']
        dismissButton = next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.AcceptRole)
        snoozeButton = next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.RejectRole)
        assert box.parent() is None
        assert box.isModal() is False
        assert box.isVisible() is True
        assert box.text() == 'Time to issue FT1012'
        assert alerts.sounds['taf'].plays == 1

        # Programmatic cancel hides the box and stops sound without calling onAccept
        alerts.cancel('taf')
        assert box.isVisible() is False
        assert alerts.sounds['taf'].stops == 1
        assert dismissed == []

        # Clicking Dismiss stops sound and runs onAccept
        alerts.remind(
            'taf', 'Time to issue FT1012',
            onAccept=lambda: dismissed.append(True),
            onReject=lambda: snoozed.append(True),
        )
        dismissButton.click()
        assert box.isVisible() is False
        assert alerts.sounds['taf'].stops == 2
        assert dismissed == [True]

        # Clicking Snooze stops sound and runs onReject
        alerts.remind(
            'taf', 'Time to issue FT1012',
            onAccept=lambda: dismissed.append(True),
            onReject=lambda: snoozed.append(True),
        )
        snoozeButton.click()
        assert box.isVisible() is False
        assert alerts.sounds['taf'].stops == 3
        assert snoozed == [True]

        # Cancelling an unknown key is safely ignored
        alerts.cancel('unknown')

    def test_reentrant_remind_inside_accept_callback_stays_active(self, alerts):
        secondOutcome = []
        alerts.registerSound('sigmet', FakeSound())

        def onFirstAccept():
            alerts.remind(
                'sigmet', 'Time to update SIGMET 2',
                onAccept=lambda: secondOutcome.append('accepted'),
            )

        alerts.remind('sigmet', 'Time to update SIGMET 1', onAccept=onFirstAccept)
        box = alerts.reminders['sigmet']
        dismissButton = next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.AcceptRole)

        dismissButton.click()

        assert box.isVisible() is True
        assert box.text() == 'Time to update SIGMET 2'
        assert 'sigmet' in alerts.handlers

        dismissButton.click()
        assert secondOutcome == ['accepted']
        assert box.isVisible() is False

    def test_close_closes_all_boxes_and_clears_handlers(self, alerts):
        alerts.remind('taf', 'TAF due')
        alerts.remind('sigmet', 'SIGMET due')

        alerts.close()

        assert alerts.handlers == {}
        assert alerts.reminders['taf'].isVisible() is False
        assert alerts.reminders['sigmet'].isVisible() is False


class TestAerodromeFeature:

    @pytest.fixture
    def alerts(self):
        return FakeAlerts()

    @pytest.fixture
    def aerodrome(self, qtbot, remind_conf, sound_conf, context, repositories, alerts, frozen_time):
        feature = AerodromeFeature(context, remind_conf, repositories, alerts)
        yield feature
        feature.stop()

    def seed_due_taf(self, context):
        context.taf.setState({
            'period': context.taf.period(),
            'message': None,
            'confirmed': False,
            'cancelled': False,
        })

    def seed_confirmed_taf(self, context):
        context.taf.setState({
            'period': context.taf.period(),
            'message': Taf(type='FT', text='TAF YUSO='),
            'confirmed': True,
            'cancelled': False,
        })

    def test_registers_sounds_and_start_arms_sound_timer(self, aerodrome, alerts, context):
        assert {'alarm', 'taf', 'trend'} <= set(alerts.sounds)

        aerodrome.start()
        assert aerodrome.soundTimer.isActive() is True
        assert aerodrome.soundTimer.interval() == 1000

        aerodrome.stop()
        assert aerodrome.soundTimer.isActive() is False
        assert context.event.notificationChanged.handlers == []

    def test_recent_entries_is_empty_without_messages(self, aerodrome):
        assert aerodrome.recentEntries() == []

    def test_stored_metar_shows_without_notification(self, aerodrome, board, repositories):
        metar = addStoredMetar(repositories)

        board.sync(aerodrome.recentEntries())

        assert titles(board) == ['SA']
        card = board.cards[metar.uuid]
        assert isinstance(card, ReviewCard)
        assert card.text.text() == METAR_TEXT

    def test_notification_replaces_stored_metar(self, aerodrome, board, repositories, context):
        metar = addStoredMetar(repositories)
        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})

        board.sync(aerodrome.recentEntries())

        assert titles(board) == [None]
        assert isinstance(board.cards[None], NotificationCard)
        assert metar.uuid not in board.cards

    def test_stored_metar_returns_after_notification_clears(self, aerodrome, board, repositories, context):
        metar = addStoredMetar(repositories)
        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})
        board.sync(aerodrome.recentEntries())
        assert titles(board) == [None]

        context.notification.metar.clear()
        board.sync(aerodrome.recentEntries())

        assert titles(board) == ['SA']
        assert board.cards[metar.uuid].text.text() == METAR_TEXT

    def test_current_taf_names_due_period_and_empties_once_arrived(
            self, aerodrome, context, frozen_time):
        text = aerodrome.currentTaf()
        assert text.startswith('FT')
        assert len(text) == 6
        assert text[2:].isdigit()

        context.taf.setState({
            'period': context.taf.period(),
            'message': Taf(type='FT', text='TAF YUSO='),
            'confirmed': False,
        })
        assert aerodrome.currentTaf() == ''

    def test_sync_populates_taf_monitor_state(self, aerodrome, context, frozen_time):
        aerodrome.sync()

        assert context.taf.period() == '1006/1106'
        assert context.taf.message is None
        assert context.taf.isExpired() is True
        assert context.taf.shouldRemind() is True

    def test_handle_stored_clears_metar_notification_and_reloads_trend(self, aerodrome, context):
        reloads, notificationChanged = [], []
        aerodrome.notificationChanged.connect(lambda: notificationChanged.append(True))
        context.event.trendReloadRequested.connect(lambda: reloads.append(True))
        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})
        reloads.clear()
        notificationChanged.clear()

        aerodrome.handleStored([Metar(type='SA', text=METAR_TEXT)])

        assert context.notification.metar.message() is None
        assert reloads == [True]
        assert notificationChanged == []

    def test_metar_and_speci_notifications_reload_trend_and_board_only(self, aerodrome, context):
        notificationChanged, reloads = [], []
        aerodrome.notificationChanged.connect(lambda: notificationChanged.append(True))
        context.event.trendReloadRequested.connect(lambda: reloads.append(True))
        aerodrome.start()

        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})
        context.notification.metar.setState({
            'message': 'SPECI ZJHK 210900Z 14004MPS 4500 -RA BKN030=',
            'validation': True,
        })

        assert notificationChanged == [True, True]
        assert reloads == [True, True]

    def test_custom_notification_is_ignored(self, aerodrome, context):
        reloads, notificationChanged = [], []
        aerodrome.notificationChanged.connect(lambda: notificationChanged.append(True))
        context.event.trendReloadRequested.connect(lambda: reloads.append(True))
        aerodrome.start()

        context.notification.metar.setState({'message': 'NOT A WEATHER REPORT', 'validation': True})

        assert reloads == []
        assert notificationChanged == []

    def test_stored_observation_clears_notification_with_single_board_refresh(
            self, aerodrome, context, repositories):
        repositories.message.add(Metar(type='SA', text=METAR_TEXT))
        reloads, notificationChanged = [], []
        aerodrome.notificationChanged.connect(
            lambda: notificationChanged.append(context.notification.metar.message()))
        context.event.trendReloadRequested.connect(lambda: reloads.append(True))
        aerodrome.start()

        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})

        assert context.notification.metar.message() is None
        assert reloads == []
        assert notificationChanged == [None]

    def test_failed_trend_validation_emits_notified_warning(self, aerodrome, context, monkeypatch):
        parser = StubMetarParser(hasTrend=True, valid=False)
        monkeypatch.setattr(context.notification.metar, 'parser', lambda: parser)
        notices = []
        aerodrome.notified.connect(lambda *args: notices.append(args))
        aerodrome.start()

        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})

        assert parser.validated == 1
        assert notices == [
            ('Trend Validation Failed', 'The trend has been cleared, please resend', 'warning')]

    def test_valid_trend_does_not_warn(self, aerodrome, context, monkeypatch):
        parser = StubMetarParser(hasTrend=True, valid=True)
        monkeypatch.setattr(context.notification.metar, 'parser', lambda: parser)
        notices, reloads = [], []
        aerodrome.notified.connect(lambda *args: notices.append(args))
        context.event.trendReloadRequested.connect(lambda: reloads.append(True))
        aerodrome.start()

        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})

        assert parser.validated == 1
        assert notices == []
        assert reloads == [True]

    def test_clear_notification_clears_once_and_emits_notification_changed(self, aerodrome, context):
        notificationChanged = []
        aerodrome.notificationChanged.connect(lambda: notificationChanged.append(True))
        aerodrome.start()
        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})
        notificationChanged.clear()

        aerodrome.clearNotification()
        aerodrome.clearNotification()

        assert context.notification.metar.message() is None
        assert notificationChanged == [True]

    def test_check_returns_when_switch_is_off(self, aerodrome, alerts, remind_conf, context):
        self.seed_due_taf(context)
        remind_conf.remindTaf = False

        aerodrome.check()

        assert 'taf' not in alerts.reminders

    def test_check_reminds_once_while_active(self, aerodrome, alerts, context):
        self.seed_due_taf(context)

        aerodrome.check()
        first = alerts.reminders['taf']
        alerts.reminders.clear()
        aerodrome.check()

        assert 'FT' in first[0]
        assert first[1] == aerodrome.dismiss
        assert first[2] == aerodrome.snooze
        assert 'taf' not in alerts.reminders

    def test_dismiss_suppresses_current_period_only(self, aerodrome, alerts, context):
        self.seed_due_taf(context)

        aerodrome.check()
        aerodrome.dismiss()
        alerts.reminders.clear()
        aerodrome.check()

        assert 'taf' not in alerts.reminders
        assert aerodrome.snoozeTimer.isActive() is False

    def test_snooze_arms_snooze_timer(self, aerodrome, alerts, remind_conf, context):
        self.seed_due_taf(context)

        aerodrome.check()
        aerodrome.snooze()
        alerts.reminders.clear()
        aerodrome.check()

        assert aerodrome.snoozeTimer.isActive() is True
        assert aerodrome.snoozeTimer.interval() == remind_conf.remindSnoozeMinutes * 60 * 1000
        assert 'taf' not in alerts.reminders

    def test_closing_taf_reminder_when_satisfied_cancels_without_dismissing(
            self, aerodrome, alerts, context):
        self.seed_due_taf(context)
        aerodrome.check()

        self.seed_confirmed_taf(context)
        aerodrome.check()

        assert alerts.cancelled == ['taf']
        assert aerodrome.activePeriod is None
        assert aerodrome.dismissed is None

    def test_tick_sounds_for_trend_and_alarm(self, aerodrome, alerts, sound_conf, context, time_machine):
        sound_conf.remindTrend = False
        aerodrome.tickSounds()
        assert alerts.soundStates == {'trend': False, 'alarm': False}

        sound_conf.remindTrend = True
        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})
        aerodrome.tickSounds()
        assert alerts.soundStates == {'trend': True, 'alarm': False}
        context.notification.metar.clear()

        time_machine.move_to(datetime.datetime(2026, 6, 10, 8, 57), tick=False)
        aerodrome.tickSounds()
        assert alerts.soundStates == {'trend': True, 'alarm': False}

        time_machine.move_to(datetime.datetime(2026, 6, 10, 8, 56), tick=False)
        aerodrome.tickSounds()
        assert alerts.soundStates == {'trend': False, 'alarm': False}

        self.seed_due_taf(context)
        aerodrome.tickSounds()
        assert alerts.soundStates == {'trend': False, 'alarm': False}

        aerodrome.setAlarmArmed(True)
        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})
        aerodrome.tickSounds()
        assert alerts.soundStates == {'trend': True, 'alarm': True}


class TestSigmetFeature:

    @pytest.fixture
    def pool(self):
        return FakePool()

    @pytest.fixture
    def alerts(self):
        return FakeAlerts()

    @pytest.fixture
    def layer_conf(self, remind_conf):
        yield remind_conf
        remind_conf.layerUrl = MockConfig.defaults['Interface/LayerURL']

    @pytest.fixture
    def sigmet(self, qtbot, layer_conf, context, repositories, pool, alerts):
        feature = SigmetFeature(context, layer_conf, repositories, pool, alerts)
        yield feature
        feature.stop()

    def test_registers_sigmet_sound(self, sigmet, alerts):
        assert 'sigmet' in alerts.sounds

    def test_geometry_skips_cnl(self, sigmet):
        cnl = Sigmet(type='WS', heading='WSCI35 ZJHK 100930',
                     text='ZJSA SIGMET 1 VALID 100930/101430 ZJHK-\nZJSA SANYA FIR CNL SIGMET 2 100730/101430=')

        assert sigmet.geometry(cnl) is None

    def test_a_failed_area_render_is_swallowed(self, sigmet, caplog, monkeypatch):
        def explode(*args, **kwargs):
            raise RuntimeError('bad geometry')

        monkeypatch.setattr(main_module, 'SigmetParser', explode)
        message = Sigmet(type='WS', text=SIGMET_ACTIVE, created=MOMENT)

        with caplog.at_level(logging.ERROR, logger='tafor.main'):
            assert sigmet.geometry(message) is None

        assert 'Failed to draw SIGMET area' in caplog.text

    def test_recent_entries_carries_reminded_state_from_context(
            self, sigmet, board, context, database, frozen_time):
        entry = Sigmet(type='WS', heading='WSCI35 ZJHK 100730',
                       text=SIGMET_ACTIVE, created=MOMENT)
        with database.session() as session:
            session.add(entry)
        context.current.setState([entry])
        context.sigmet.add(entry.uuid, SigmetParser(entry.text, created=entry.created), MOMENT)

        entries = sigmet.recentEntries()
        board.sync(entries)

        assert entries[0].reminded is True
        assert board.cards[entry.uuid].remind is True

    def test_sync_populates_current_sigmets_and_isolates_read_error(
            self, sigmet, context, database, frozen_time, monkeypatch):
        with database.session() as session:
            session.add(Sigmet(type='WS', text=SIGMET_ACTIVE, created=MOMENT))

        assert sigmet.sync() is True
        assert [s.text for s in context.current.state.sigmets] == [SIGMET_ACTIVE]

        def explode():
            raise RuntimeError('database is gone')

        monkeypatch.setattr(sigmet.repositories.sigmet, 'current', explode)
        assert sigmet.sync() is False

    def test_start_arms_layer_timer_and_stop_disconnects_event_bus(self, sigmet, pool, context, layer_conf):
        sigmet.start()

        assert pool.created == [LayerWorker]
        assert sigmet.layerWorker.url == layer_conf.layerUrl
        assert sigmet.layerTimer.isActive() is True
        assert sigmet.layerTimer.interval() == 2 * 60 * 1000
        assert sigmet.layerThread.isRunning() is True

        sigmet.stop()

        assert sigmet.layerTimer.isActive() is False
        assert context.event.notificationChanged.handlers == []
        assert context.event.layerRefreshRequested.handlers == []

    def test_layer_fetch_updates_context_and_reports_errors(self, sigmet, layer_conf, context):
        notices = []
        layers_changed = []
        sigmet.notified.connect(lambda *args: notices.append(args))
        context.event.layersChanged.connect(lambda: layers_changed.append(True))
        sigmet.start()

        sigmet.layerThread.running = False
        context.event.layerRefreshRequested.emit()
        assert sigmet.layerThread.isRunning() is True

        sigmet.layerWorker.fetched.emit([{'name': 'Satellite', 'extent': [0, 0, 1, 1], 'proj': 'EPSG:3857'}])
        assert len(context.layer.getLayers()) == 1
        assert layers_changed == [True]

        sigmet.layerWorker.failed.emit()
        assert notices[0][2] == 'warning'
        assert 'Connection Error' in notices[0][0]

    def test_without_layer_url_nothing_is_fetched(self, sigmet, layer_conf):
        layer_conf.layerUrl = ''
        sigmet.start()

        assert sigmet.layerThread.isRunning() is False

    def test_sigmet_and_airmet_notifications_play_incoming_and_notify(self, sigmet, alerts, context):
        notices = []
        sigmet.notified.connect(lambda *args: notices.append(args))
        sigmet.start()

        context.notification.sigmet.setState({'message': SIGMET_ACTIVE})
        airmet = ('ZJSA AIRMET 1 VALID 100730/101430 ZJHK-\n'
                  'ZJSA SANYA FIR MOD TURB FCST WI E11223 N1829 - E11142 N1916=')
        context.notification.sigmet.setState({'message': airmet})

        assert alerts.played == ['incoming', 'incoming']
        assert notices == [
            ('Message Received', 'Received a SIGMET message', 'information'),
            ('Message Received', 'Received a AIRMET message', 'information'),
        ]

    def test_empty_sigmet_notification_stays_silent(self, sigmet, alerts):
        notices = []
        sigmet.notified.connect(lambda *args: notices.append(args))

        sigmet.handleNotification('SIGMET')

        assert notices == []
        assert alerts.played == []

    def test_set_reminder_adds_removes_and_cancels_active(self, sigmet, alerts, context):
        bells = []
        sigmet.bellChanged.connect(lambda u, e: bells.append((u, e)))
        entry = Sigmet(uuid='sig-1', type='WS',
                       heading='WSCI35 ZJHK 100930',
                       text='ZJSA SIGMET 2 VALID 100930/101430 ZJHK-\nZJSA SANYA FIR OBSC TS=')

        sigmet.setReminder(entry, True)
        assert entry.uuid in context.sigmet.entries

        sigmet.activeReminder = {'uuid': entry.uuid, 'text': SigmetParser(entry.text, created=entry.created), 'time': MOMENT}
        sigmet.setReminder(entry, False)

        assert entry.uuid not in context.sigmet.entries
        assert bells == [(entry.uuid, True), (entry.uuid, False)]
        assert alerts.cancelled == ['sigmet']

    def test_set_reminder_without_expiry_does_not_light_bell(self, sigmet, context):
        bells = []
        sigmet.bellChanged.connect(lambda u, e: bells.append((u, e)))
        entry = Sigmet(uuid='sig-no-expiry', type='WS',
                       heading='WSCI35 ZJHK 100930',
                       text='ZJSA SANYA FIR OBSC TS=')

        sigmet.setReminder(entry, True)

        assert entry.uuid not in context.sigmet.entries
        assert bells == []

    def test_sigmet_reminder_dismiss_and_snooze(
            self, sigmet, alerts, remind_conf, context, frozen_time, time_machine):
        bells = []
        sigmet.bellChanged.connect(lambda u, e: bells.append((u, e)))

        expiry = frozen_time - datetime.timedelta(minutes=10)
        due1 = Sigmet(uuid='sig-1', type='WS',
                      heading='WSCI35 ZJHK 100730',
                      text='ZJSA SIGMET 1 VALID 100730/100750 ZJHK-\nZJSA SANYA FIR OBSC TS=',
                      created=frozen_time)
        due2 = Sigmet(uuid='sig-2', type='WS',
                      heading='WSCI35 ZJHK 100730',
                      text='ZJSA SIGMET 2 VALID 100730/100750 ZJHK-\nZJSA SANYA FIR EMBD TS=',
                      created=frozen_time)
        context.sigmet.add(due1.uuid, SigmetParser(due1.text, created=due1.created), expiry)
        context.sigmet.add(due2.uuid, SigmetParser(due2.text, created=due2.created), expiry)

        sigmet.check()
        assert 'SIGMET 1' in alerts.reminders['sigmet'][0]

        sigmet.dismiss()
        assert due1.uuid not in context.sigmet.entries
        assert bells == [(due1.uuid, False)]
        # Next overdue SIGMET surfaces right away
        assert 'SIGMET 2' in alerts.reminders['sigmet'][0]

        alerts.reminders.clear()
        sigmet.snooze()
        assert sigmet.activeReminder is None
        assert 'sigmet' not in alerts.reminders
        assert context.sigmet.entries[due2.uuid]['time'] == (
            frozen_time + datetime.timedelta(
                minutes=context.sigmet.state.aheadMinutes + remind_conf.remindSnoozeMinutes
            )
        )

        time_machine.move_to(
            frozen_time + datetime.timedelta(minutes=remind_conf.remindSnoozeMinutes, seconds=1),
            tick=False,
        )
        sigmet.check()
        assert 'SIGMET 2' in alerts.reminders['sigmet'][0]

    def test_snooze_surfaces_next_overdue_sigmet_without_retriggering_late_entry(
            self, sigmet, alerts, remind_conf, context, frozen_time):
        expiry = frozen_time - datetime.timedelta(minutes=10)
        due1 = Sigmet(uuid='sig-1', type='WS',
                      heading='WSCI35 ZJHK 100730',
                      text='ZJSA SIGMET 1 VALID 100730/100750 ZJHK-\nZJSA SANYA FIR OBSC TS=',
                      created=frozen_time)
        due2 = Sigmet(uuid='sig-2', type='WS',
                      heading='WSCI35 ZJHK 100730',
                      text='ZJSA SIGMET 2 VALID 100730/100750 ZJHK-\nZJSA SANYA FIR EMBD TS=',
                      created=frozen_time)
        context.sigmet.add(due1.uuid, SigmetParser(due1.text, created=due1.created), expiry)
        context.sigmet.add(due2.uuid, SigmetParser(due2.text, created=due2.created), expiry)

        sigmet.check()
        assert 'SIGMET 1' in alerts.reminders['sigmet'][0]

        alerts.reminders.clear()
        sigmet.snooze()
        assert 'SIGMET 2' in alerts.reminders['sigmet'][0]

        alerts.reminders.clear()
        sigmet.snooze()
        assert sigmet.activeReminder is None
        assert 'sigmet' not in alerts.reminders

    def test_sigmet_reminder_returns_when_switch_is_off(self, sigmet, alerts, remind_conf, context):
        due = Sigmet(type='WS', heading='WSCI35 ZJHK 100930',
                     text='ZJSA SIGMET 2 VALID 100930/101430 ZJHK-\nZJSA SANYA FIR OBSC TS=')
        context.sigmet.add(due.uuid, SigmetParser(due.text, created=due.created), MOMENT)
        remind_conf.remindSigmet = False

        sigmet.check()

        assert 'sigmet' not in alerts.reminders


class TestFeedAndAlertFlow:
    """Integration over real Context + SQLite verifying the fixed state flows."""

    @pytest.fixture
    def wired(self, qtbot, remind_conf, context, repositories):
        pool = FakePool()
        alerts = AlertHost()
        aerodrome = AerodromeFeature(context, remind_conf, repositories, alerts)
        sigmet = SigmetFeature(context, remind_conf, repositories, pool, alerts)
        features = (aerodrome, sigmet)
        feed = MessageFeed(context, remind_conf, repositories, pool)
        installFakeSounds(alerts)

        events = []

        def sync():
            for f in features:
                f.sync()

        def check():
            for f in features:
                f.check()

        def onStored(saved):
            sync()
            for f in features:
                f.handleStored(saved)
            events.append(('board', context.notification.metar.message()))
            if any(m.type not in ('SA', 'SP') for m in saved):
                alerts.playOnce('notification')
            check()

        def onSent():
            sync()
            check()

        feed.stored.connect(onStored)
        feed.ticked.connect(lambda: (sync(), check()))
        for f in features:
            f.sent.connect(onSent)

        yield feed, alerts, aerodrome, sigmet, sync, check, events
        feed.stop()
        alerts.close()
        aerodrome.stop()
        sigmet.stop()

    def test_sigmet_arrival_does_not_close_or_dismiss_taf_reminder(
            self, wired, context, frozen_time):
        feed, alerts, aerodrome, _, sync, check, _ = wired

        sync()
        check()
        assert aerodrome.activePeriod == context.taf.period()
        assert alerts.reminders['taf'].isVisible() is True

        feed.store({'WS': SIGMET_ACTIVE})

        assert aerodrome.activePeriod == context.taf.period()
        assert aerodrome.dismissed is None
        assert alerts.reminders['taf'].isVisible() is True
        assert alerts.sounds['notification'].plays == 1

    def test_taf_arrival_closes_taf_reminder_without_dismissing(
            self, wired, context, frozen_time):
        feed, alerts, aerodrome, _, sync, check, _ = wired

        sync()
        check()
        assert aerodrome.activePeriod == context.taf.period()
        assert alerts.reminders['taf'].isVisible() is True

        ft_text = 'TAF ZPPP 100500Z 1006/1106 32008G15MPS 9999 SCT020='
        feed.store({'FT': ft_text})

        assert aerodrome.activePeriod is None
        assert aerodrome.dismissed is None
        assert alerts.reminders['taf'].isVisible() is False

    def test_local_sent_taf_closes_taf_reminder(
            self, wired, context, database, frozen_time):
        _, alerts, aerodrome, _, sync, check, _ = wired

        sync()
        check()
        assert aerodrome.activePeriod == context.taf.period()
        assert alerts.reminders['taf'].isVisible() is True

        ft_text = 'TAF ZPPP 100500Z 1006/1106 32008G15MPS 9999 SCT020='
        with database.session() as session:
            session.add(Taf(type='FT', text=ft_text, created=MOMENT))
        aerodrome.sent.emit()

        assert aerodrome.activePeriod is None
        assert alerts.reminders['taf'].isVisible() is False

    def test_store_clears_metar_notification_once_without_reentrant_render(
            self, wired, database, context):
        feed, alerts, aerodrome, _, _, _, events = wired
        reloads = []
        context.event.trendReloadRequested.connect(lambda: reloads.append(True))
        aerodrome.start()
        context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})
        events.clear()
        reloads.clear()

        feed.store({'SA': METAR_TEXT})

        assert context.notification.metar.message() is None
        assert events == [('board', None)]
        assert reloads == [True]
        assert alerts.sounds['notification'].plays == 0
        with database.session() as session:
            assert session.query(Metar).filter(Metar.text == METAR_TEXT).first() is not None


class TestRestartArgs:
    """The argv this process was started with, replayed to its replacement."""

    def test_nothing_recorded(self, monkeypatch):
        monkeypatch.delenv('TAFOR_ARGS', raising=False)

        assert restartArgs() == []

    def test_the_recorded_arguments_are_replayed(self, monkeypatch):
        monkeypatch.setenv('TAFOR_ARGS', '["--debug", "--port", "1"]')

        assert restartArgs() == ['--debug', '--port', '1']

    def test_malformed_arguments_are_ignored(self, monkeypatch, caplog):
        monkeypatch.setenv('TAFOR_ARGS', 'not json')

        with caplog.at_level(logging.WARNING, logger='tafor.main'):
            assert restartArgs() == []

        assert 'Ignoring malformed TAFOR_ARGS' in caplog.text


class FakeWidget:
    """A child widget reduced to a recorder: every call is captured."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def record(*args, **kwargs):
            self.calls.append((name, args, kwargs))
        return record


class FakeTray:

    def __init__(self):
        self.messages = []
        self.hidden = 0
        self.shown = 0
        self.icon = None

    def showMessage(self, title, text, icon):
        self.messages.append((title, text, icon))

    def setIcon(self, icon):
        self.icon = icon

    def hide(self):
        self.hidden += 1

    def show(self):
        self.shown += 1


class FakeCloseEvent:

    def __init__(self, spontaneous):
        self._spontaneous = spontaneous
        self.ignored = 0
        self.accepted = 0

    def spontaneous(self):
        return self._spontaneous

    def ignore(self):
        self.ignored += 1

    def accept(self):
        self.accepted += 1


def buildMainWindow(database, workers=None, **settings):
    conf = createConfig(settings=MockConfig())
    for name, value in settings.items():
        setattr(conf, name, value)

    return MainWindow(conf, createContext(conf), Repositories(database), workers)


@pytest.fixture(scope='class')
def windowDatabase():
    database = createDatabase(uri='sqlite:///:memory:')
    yield database
    database.engine.dispose()


@pytest.fixture(scope='class')
def windowPool():
    pool = WorkerPool()
    yield pool
    pool.cleanup()


@pytest.fixture(scope='class')
def sharedWindow(windowDatabase, windowPool, qapp):
    window = buildMainWindow(windowDatabase, workers=windowPool)
    yield window
    window.stop()
    window.hideTray()
    window.closeDialogs()


@pytest.fixture
def buildWindow(qtbot, database):
    built = []
    pools = []

    def build(**settings):
        pool = WorkerPool()
        pools.append(pool)
        window = buildMainWindow(database, workers=pool, **settings)
        qtbot.addWidget(window)
        built.append(window)
        return window

    yield build

    for window in built:
        window.stop()
        window.hideTray()
        window.closeDialogs()

    for pool in pools:
        pool.cleanup()


class TestMainWindow:

    @pytest.fixture(autouse=True)
    def window(self, sharedWindow):
        yield sharedWindow
        sharedWindow.stop()
        sharedWindow.hide()

    def test_the_widgets_are_given_the_windows_own_collaborators(self, window):
        assert window.aerodrome.tafTable.repository is window.repositories.taf
        assert window.aerodrome.metarTable.repository is window.repositories.metar
        assert window.sigmet.sigmetTable.repository is window.repositories.sigmet
        assert window.sigmet.airmetTable.repository is window.repositories.sigmet
        assert window.aerodrome.chartViewer.repository is window.repositories.metar
        assert window.licenseEditor.conf is window.conf
        assert window.licenseEditor.context is window.context
        assert window.aerodrome.tafBoard.board.text() == ''

    def test_start_and_stop_drive_foundations_features_and_initial_render(self, buildWindow, monkeypatch):
        window = buildWindow()
        order = []
        monkeypatch.setattr(window, 'sync', lambda: order.append('sync'))
        monkeypatch.setattr(window, 'refreshTables', lambda: order.append('refreshTables'))
        monkeypatch.setattr(window, 'refreshBoard', lambda: order.append('refreshBoard'))
        monkeypatch.setattr(window, 'updateLicenseMenu', lambda: order.append('updateLicenseMenu'))
        monkeypatch.setattr(window, 'show', lambda: order.append('show'))
        monkeypatch.setattr(window.feed, 'start', lambda: order.append('feed.start'))
        monkeypatch.setattr(window.aerodrome, 'start', lambda: order.append('aerodrome.start'))
        monkeypatch.setattr(window.sigmet, 'start', lambda: order.append('sigmet.start'))

        window.start()

        assert order == [
            'sync', 'refreshTables', 'refreshBoard',
            'updateLicenseMenu', 'show', 'feed.start',
            'aerodrome.start', 'sigmet.start',
        ]

        stopped = []
        monkeypatch.setattr(window.feed, 'stop', lambda: stopped.append('feed'))
        monkeypatch.setattr(window.aerodrome, 'stop', lambda: stopped.append('aerodrome'))
        monkeypatch.setattr(window.sigmet, 'stop', lambda: stopped.append('sigmet'))
        window.stop()
        assert stopped == ['feed', 'aerodrome', 'sigmet']

    def test_the_tray_carries_the_standard_menu(self, window):
        actions = window.trayMenu.actions()

        assert window.settingAction in actions
        assert window.aboutAction in actions
        assert window.quitAction in actions

    def test_the_tray_tooltip_names_the_version(self, window):
        assert window.tray.toolTip() == 'Tafor {}'.format(__version__)

    def test_the_frame_paints_a_white_content_area(self, window):
        assert window.scrollContents.autoFillBackground() is True

    @staticmethod
    def _opaqueColors(icon, size=32):
        image = icon.pixmap(size, size).toImage()
        return {
            (c.red(), c.green(), c.blue())
            for y in range(image.height())
            for x in range(image.width())
            for c in (image.pixelColor(x, y),)
            if c.alpha() == 255
        }

    def test_darwin_tray_icon_is_template_mask(self, monkeypatch):
        monkeypatch.setattr(main_module.sys, 'platform', 'darwin')

        icon = trayIcon()

        assert icon.isNull() is False
        assert icon.isMask() is True
        assert self._opaqueColors(icon) == {(0, 0, 0)}

    @pytest.mark.parametrize('lightTaskbar, expectedColor', [
        (True, (0, 0, 0)),
        (False, (255, 255, 255)),
    ])
    def test_windows_tray_icon_follows_system_uses_light_theme(self, monkeypatch, lightTaskbar, expectedColor):
        monkeypatch.setattr(main_module.sys, 'platform', 'win32')
        monkeypatch.setattr(main_module, 'isWindowsLightTaskbar', lambda: lightTaskbar)

        icon = trayIcon()

        assert icon.isNull() is False
        assert icon.isMask() is False
        assert self._opaqueColors(icon) == {expectedColor}

    def test_linux_tray_icon_is_white_vector(self, monkeypatch):
        monkeypatch.setattr(main_module.sys, 'platform', 'linux')

        icon = trayIcon()

        assert icon.isNull() is False
        assert icon.isMask() is False
        assert self._opaqueColors(icon) == {(255, 255, 255)}

    def test_other_platform_tray_icon_falls_back_to_color_logo(self, monkeypatch):
        monkeypatch.setattr(main_module.sys, 'platform', 'freebsd14')

        icon = trayIcon()

        assert icon.isNull() is False
        assert icon.isMask() is False
        assert len(self._opaqueColors(icon)) > 1

    @pytest.mark.parametrize('dpr, expectedPx', [
        (1.0, 96),
        (2.0, 192),
    ])
    def test_render_svg_renders_at_physical_pixels(self, dpr, expectedPx):
        uri = renderSvg(iconPath('logo.svg'), 96, dpr)
        assert uri.startswith('data:image/png;base64,')

        payload = base64.b64decode(uri.split(',', 1)[1])
        image = QImage.fromData(payload, 'PNG')
        assert image.width() == expectedPx
        assert image.height() == expectedPx

    def test_hide_tray_hides_the_icon(self, window, monkeypatch):
        tray = FakeTray()
        monkeypatch.setattr(window, 'tray', tray)

        window.hideTray()

        assert tray.hidden == 1

    def test_the_macos_tray_menu_keeps_the_mask_icon(self, buildWindow, monkeypatch):
        monkeypatch.setattr(main_module.sys, 'platform', 'darwin')
        window = buildWindow()
        assert window.tray.icon().isMask() is True

        window.trayMenu.aboutToShow.emit()
        assert window.tray.icon().isMask() is True

        window.trayMenu.aboutToHide.emit()
        assert window.tray.icon().isMask() is True

    @pytest.mark.parametrize('level, expected', [
        ('noicon', QSystemTrayIcon.NoIcon),
        ('information', QSystemTrayIcon.Information),
        ('warning', QSystemTrayIcon.Warning),
        ('critical', QSystemTrayIcon.Critical),
    ])
    def test_notify_uses_the_matching_tray_icon(self, window, monkeypatch, level, expected):
        tray = FakeTray()
        monkeypatch.setattr(window, 'tray', tray)

        window.notify('Title', 'Text', level)

        assert tray.messages == [('Title', 'Text', expected)]

    def test_feed_connection_lost_reaches_the_tray(self, window, monkeypatch):
        tray = FakeTray()
        monkeypatch.setattr(window, 'tray', tray)

        window.feed.handleConnectionLost()

        assert tray.messages == [
            ('Connection Error',
             'Unable to connect remote message data source, please check the settings or network status.',
             QSystemTrayIcon.Warning)
        ]

    def test_the_log_window_starts_hidden(self, window):
        assert not window.logPanel.isVisible()

    def test_the_log_menu_entry_shows_the_window(self, window):
        window.viewLogsAction.trigger()

        assert window.logPanel.isVisible() is True

        window.logPanel.close()

    def test_shutdown_closes_the_log_window(self, window):
        window.viewLogsAction.trigger()

        window.closeDialogs()

        assert not window.logPanel.isVisible()

    @pytest.fixture
    def sounds(self, window, monkeypatch):
        sounds = {name: FakeSound() for name in (
            'notification', 'incoming', 'alarm', 'taf', 'trend', 'sigmet')}
        monkeypatch.setattr(window.alerts, 'sounds', sounds)
        return sounds

    def test_stopping_a_channel_stops_it(self, window, sounds):
        window.alerts.setSound('trend', False)

        assert sounds['trend'].stops == 1
        assert sounds['trend'].plays == 0

    @pytest.mark.parametrize('name', [
        'notification', 'incoming', 'alarm', 'taf', 'trend', 'sigmet'])
    def test_starting_a_channel_plays_it(self, window, sounds, name):
        window.alerts.setSound(name, True)

        assert sounds[name].plays == 1
        assert sounds[name].stops == 0

    def test_warn_taf_action_updates_aerodrome_alarm_flag(self, window):
        window.warnTafAction.setChecked(True)
        assert window.aerodrome.alarmArmed is True

        window.warnTafAction.setChecked(False)
        assert window.aerodrome.alarmArmed is False

    def test_refresh_tables_updates_every_table(self, window, monkeypatch):
        aeroTables = (FakeWidget(), FakeWidget())
        sigmetTables = (FakeWidget(), FakeWidget())
        monkeypatch.setattr(window.aerodrome, 'tables', aeroTables)
        monkeypatch.setattr(window.sigmet, 'tables', sigmetTables)

        window.refreshTables()

        assert [table.calls for table in aeroTables + sigmetTables] == [[('refresh', (), {})]] * 4

    def test_refresh_board_updates_taf_board_and_recent_board(self, window, monkeypatch):
        tafBoard = FakeWidget()
        recentBoard = FakeWidget()
        monkeypatch.setattr(window.aerodrome, 'tafBoard', tafBoard)
        monkeypatch.setattr(window, 'recentBoard', recentBoard)
        monkeypatch.setattr(window.aerodrome, 'currentTaf', lambda: 'FT1011')
        aeroEntry, sigmetEntry = object(), object()
        monkeypatch.setattr(window.aerodrome, 'recentEntries', lambda: [aeroEntry])
        monkeypatch.setattr(window.sigmet, 'recentEntries', lambda: [sigmetEntry])

        window.refreshBoard()

        assert tafBoard.calls == [('setText', ('FT1011',), {})]
        assert recentBoard.calls == [('sync', ([aeroEntry, sigmetEntry],), {})]

    def test_volume_preview_signal_previews_matching_sound_channel(self, window, sounds):
        window.settingDialog.volumePreviewRequested.emit('taf', 60)

        assert sounds['taf'].previews == [60]
        assert sounds['alarm'].previews == []

    def test_expired_recent_board_clears_metar_notification_and_refreshes_board(
            self, buildWindow, monkeypatch):
        window = buildWindow()
        window.context.notification.metar.setState({'message': METAR_TEXT, 'validation': True})
        synced = []
        monkeypatch.setattr(window.recentBoard, 'sync', synced.append)

        window.recentBoard.expired.emit(None)

        assert window.context.notification.metar.message() is None
        assert len(synced) == 1

    def test_non_modal_reminder_show_close_and_buttons(self, buildWindow, monkeypatch):
        window = buildWindow()
        sounds = installFakeSounds(window.alerts)
        window.hide()
        window.aerodrome.activePeriod = '1006/1106'

        window.alerts.remind(
            'taf', 'Time to issue FT1012',
            onAccept=window.aerodrome.dismiss,
            onReject=window.aerodrome.snooze,
        )
        box = window.alerts.reminders['taf']
        dismissButton = next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.AcceptRole)
        snoozeButton = next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.RejectRole)
        assert window.isVisible() is False
        assert box.isModal() is False
        assert box.isVisible() is True
        assert box.text() == 'Time to issue FT1012'
        assert sounds['taf'].plays == 1

        # Programmatic cancel hides the box and stops sound without dismissing
        window.alerts.cancel('taf')
        assert box.isVisible() is False
        assert sounds['taf'].stops == 1
        assert window.aerodrome.dismissed is None

        # Clicking Dismiss stops sound and marks dismissed
        window.aerodrome.activePeriod = '1006/1106'
        window.alerts.remind(
            'taf', 'Time to issue FT1012',
            onAccept=window.aerodrome.dismiss,
            onReject=window.aerodrome.snooze,
        )
        dismissButton.click()
        assert box.isVisible() is False
        assert sounds['taf'].stops == 2
        assert window.aerodrome.dismissed == '1006/1106'

        # Clicking Snooze stops sound and arms snoozeTimer
        window.aerodrome.dismissed = None
        window.aerodrome.activePeriod = '1006/1106'
        window.alerts.remind(
            'taf', 'Time to issue FT1012',
            onAccept=window.aerodrome.dismiss,
            onReject=window.aerodrome.snooze,
        )
        snoozeButton.click()
        assert box.isVisible() is False
        assert sounds['taf'].stops == 3
        assert window.aerodrome.snoozeTimer.isActive() is True

    def test_status_goes_to_the_status_bar(self, window):
        window.status('Saved', 1000)

        assert window.statusBar.currentMessage() == 'Saved'

    def test_sigmet_notification_reaches_tray_and_incoming_sound(self, window, sounds, monkeypatch):
        tray = FakeTray()
        monkeypatch.setattr(window, 'tray', tray)
        window.sigmet.start()
        try:
            window.context.notification.sigmet.setState({'message': SIGMET_ACTIVE})
        finally:
            window.sigmet.stop()

        assert sounds['incoming'].plays == 1
        assert tray.messages[0][1] == 'Received a SIGMET message'

    def test_a_custom_message_opens_the_sender_and_plays_incoming(self, window, sounds, monkeypatch):
        sender = FakeWidget()
        tray = FakeTray()
        monkeypatch.setattr(window, 'customSender', sender)
        monkeypatch.setattr(window, 'tray', tray)
        message = object()

        window.context.event.otherMessageReceived.emit(message)

        assert sender.calls == [('receive', (message,), {}), ('show', (), {})]
        assert sounds['incoming'].plays == 1
        assert tray.messages[0][0] == 'Message Received'

    def test_the_license_menu_tracks_the_registration(self, window, monkeypatch):
        monkeypatch.setattr(window.licenseEditor, 'isRegistered', lambda: True)
        window.updateLicenseMenu()

        assert window.removeLicenseAction.isVisible() is True
        assert window.enterLicenseAction.isVisible() is False

        monkeypatch.setattr(window.licenseEditor, 'isRegistered', lambda: False)
        window.updateLicenseMenu()

        assert window.removeLicenseAction.isVisible() is False
        assert window.enterLicenseAction.isVisible() is True

    def test_reload_required_updates_license_menu(self, window, monkeypatch):
        monkeypatch.setattr(window.licenseEditor, 'isRegistered', lambda: True)
        window.conf.reloadRequired.emit()

        assert window.removeLicenseAction.isVisible() is True
        assert window.enterLicenseAction.isVisible() is False

        monkeypatch.setattr(window.licenseEditor, 'isRegistered', lambda: False)
        window.conf.reloadRequired.emit()

        assert window.removeLicenseAction.isVisible() is False
        assert window.enterLicenseAction.isVisible() is True

    def test_upgrade_check_starts_once_when_triggered(self, monkeypatch):
        pool = FakePool()
        window = MainWindow(
            createConfig(settings=MockConfig()),
            createContext(createConfig(settings=MockConfig())),
            Repositories(createDatabase(uri='sqlite:///:memory:')),
            pool,
        )
        try:
            assert CheckUpgradeWorker in pool.created
            assert window.upgradeThread.starts == 0

            window.checkUpgradeAction.trigger()
            assert window.upgradeThread.starts == 1

            window.checkUpgrade()
            assert window.upgradeThread.starts == 1
        finally:
            window.stop()
            window.hideTray()
            window.closeDialogs()

    def test_upgrade_without_tag_is_reported(self, window, monkeypatch):
        tray = FakeTray()
        monkeypatch.setattr(window, 'tray', tray)

        window.handleUpgrade({})

        assert tray.messages == [
            ('Check for Updates', 'Unable to get the latest version information.',
             QSystemTrayIcon.Information)]

    def test_upgrade_current_version_is_reported_as_latest(self, window, monkeypatch):
        tray = FakeTray()
        monkeypatch.setattr(window, 'tray', tray)

        window.handleUpgrade({'tag_name': __version__})

        assert tray.messages == [
            ('Check for Updates', 'The current version is already the latest version.',
             QSystemTrayIcon.Information)]

    def test_upgrade_newer_release_is_offered(self, window, monkeypatch):
        opened = []
        prompts = []
        monkeypatch.setattr(main_module, 'QDesktopServices', SimpleNamespace(openUrl=opened.append))
        monkeypatch.setattr(main_module.QMessageBox, 'question',
                            lambda p, t, text: prompts.append((t, text)) or QMessageBox.Yes)

        window.handleUpgrade({'tag_name': 'v3.1'})

        assert prompts == [('Check for Updates', 'New version found v3.1, do you want to download now?')]
        assert opened == [QUrl('https://github.com/up1and/tafor/releases')]

    def test_upgrade_declined_opens_nothing(self, window, monkeypatch):
        opened = []
        monkeypatch.setattr(main_module, 'QDesktopServices', SimpleNamespace(openUrl=opened.append))
        monkeypatch.setattr(main_module.QMessageBox, 'question',
                            lambda *args: QMessageBox.No)

        window.handleUpgrade({'tag_name': 'v3.1'})

        assert opened == []

    def test_upgrade_uncomparable_tag_is_offered_instead_of_crashing(self, window, monkeypatch, caplog):
        opened = []
        prompts = []
        monkeypatch.setattr(main_module, 'QDesktopServices', SimpleNamespace(openUrl=opened.append))
        monkeypatch.setattr(main_module.QMessageBox, 'question',
                            lambda p, t, text: prompts.append((t, text)) or QMessageBox.Yes)

        with caplog.at_level(logging.WARNING, logger='tafor.main'):
            window.handleUpgrade({'tag_name': 'v3.0.0-beta'})

        assert 'Cannot compare the release tag' in caplog.text
        assert prompts == [('Check for Updates', 'New version found v3.0.0-beta, do you want to download now?')]
        assert opened == [QUrl('https://github.com/up1and/tafor/releases')]

    def test_open_setting_reopens_the_dialog(self, window, monkeypatch):
        dialog = FakeWidget()
        monkeypatch.setattr(window, 'settingDialog', dialog)

        window.openSetting()

        assert dialog.calls == [('reopen', (), {})]

    def test_quit_action_quits_application(self, buildWindow, monkeypatch):
        quits = []
        monkeypatch.setattr(main_module.QCoreApplication, 'quit', lambda: quits.append(True))
        window = buildWindow()

        window.quitAction.trigger()

        assert quits == [True]

    def test_review_routes_a_taf_card_to_the_taf_sender(self, window, monkeypatch):
        taf, sigmet = FakeWidget(), FakeWidget()
        monkeypatch.setattr(window.aerodrome, 'tafSender', taf)
        monkeypatch.setattr(window.sigmet, 'sigmetSender', sigmet)
        message = object()

        window.review(SimpleNamespace(type='FT', message=message))

        assert taf.calls == [('receive', (message,), {}), ('show', (), {})]
        assert sigmet.calls == []

    def test_review_routes_a_sigmet_card_to_the_sigmet_sender(self, window, monkeypatch):
        taf, sigmet = FakeWidget(), FakeWidget()
        monkeypatch.setattr(window.aerodrome, 'tafSender', taf)
        monkeypatch.setattr(window.sigmet, 'sigmetSender', sigmet)
        message = object()

        window.review(SimpleNamespace(type='WS', message=message))

        assert sigmet.calls == [('receive', (message,), {}), ('show', (), {})]
        assert taf.calls == []

    def test_review_ignores_other_card_types(self, window, monkeypatch):
        taf, sigmet = FakeWidget(), FakeWidget()
        monkeypatch.setattr(window.aerodrome, 'tafSender', taf)
        monkeypatch.setattr(window.sigmet, 'sigmetSender', sigmet)

        window.review(SimpleNamespace(type='SA', message=object()))

        assert taf.calls == []
        assert sigmet.calls == []

    def test_open_issue_tracker_opens_github(self, window, monkeypatch):
        opened = []
        monkeypatch.setattr(main_module, 'QDesktopServices', SimpleNamespace(openUrl=opened.append))

        window.openIssueTracker()

        assert opened == [QUrl('https://github.com/up1and/tafor/issues')]

    def test_open_docs_prefers_the_development_build(self, window, monkeypatch):
        opened = []
        monkeypatch.setattr(main_module, 'QDesktopServices', SimpleNamespace(openUrl=opened.append))
        monkeypatch.setattr(main_module, 'os', SimpleNamespace(
            path=SimpleNamespace(join=os.path.join, exists=lambda path: os.pardir in path)))

        window.openDocs()

        assert opened == [QUrl.fromLocalFile(os.path.join(
            main_module.root, os.pardir, 'docs', '_build', 'html', 'index.html'))]

    def test_open_docs_falls_back_to_the_release_build(self, window, monkeypatch):
        opened = []
        monkeypatch.setattr(main_module, 'QDesktopServices', SimpleNamespace(openUrl=opened.append))
        monkeypatch.setattr(main_module, 'os', SimpleNamespace(
            path=SimpleNamespace(join=os.path.join, exists=lambda path: os.pardir not in path)))

        window.openDocs()

        assert opened == [QUrl.fromLocalFile(os.path.join(
            main_module.root, 'docs', '_build', 'html', 'index.html'))]

    def test_open_docs_falls_back_to_readthedocs(self, window, monkeypatch):
        opened = []
        monkeypatch.setattr(main_module, 'QDesktopServices', SimpleNamespace(openUrl=opened.append))
        monkeypatch.setattr(main_module, 'os', SimpleNamespace(
            path=SimpleNamespace(join=os.path.join, exists=lambda path: False)))

        window.openDocs()

        assert opened == [QUrl('https://tafor.readthedocs.io')]

    def test_close_senders_closes_all_senders(self, window, monkeypatch):
        tafSender, trendSender, sigmetSender, customSender = FakeWidget(), FakeWidget(), FakeWidget(), FakeWidget()
        monkeypatch.setattr(window.aerodrome, 'senders', (tafSender, trendSender))
        monkeypatch.setattr(window.sigmet, 'senders', (sigmetSender,))
        monkeypatch.setattr(window, 'customSender', customSender)

        window.closeSenders()

        assert [s.calls for s in (tafSender, trendSender, sigmetSender, customSender)] == [[('close', (), {})]] * 4

        window.conf.reloadRequired.emit()
        assert customSender.calls == [('close', (), {}), ('close', (), {})]

    def test_sender_saved_refreshes_main_window(self, window, monkeypatch):
        calls = []
        monkeypatch.setattr(window, 'sync', lambda: calls.append('sync') or False)
        monkeypatch.setattr(window, 'refreshTables', lambda: calls.append('tables'))
        monkeypatch.setattr(window, 'refreshBoard', lambda: calls.append('board'))
        monkeypatch.setattr(window, 'checkReminders', lambda: calls.append('reminders'))

        for sender in (
            window.aerodrome.tafSender,
            window.aerodrome.trendSender,
            window.sigmet.sigmetSender,
        ):
            calls.clear()
            sender.saved.emit()
            assert calls == ['sync', 'tables', 'board', 'reminders']

    def test_close_dialogs_closes_everything_the_app_owns(self, window, monkeypatch):
        shellNames = ['customSender', 'licenseEditor', 'settingDialog', 'logPanel']
        shellDialogs = [FakeWidget() for _ in shellNames]
        for name, dialog in zip(shellNames, shellDialogs):
            monkeypatch.setattr(window, name, dialog)

        aeroDialogs = [FakeWidget() for _ in range(5)]
        sigmetDialogs = [FakeWidget() for _ in range(2)]
        monkeypatch.setattr(window.aerodrome, 'dialogs', tuple(aeroDialogs))
        monkeypatch.setattr(window.sigmet, 'dialogs', tuple(sigmetDialogs))

        reminders = {'taf': FakeWidget(), 'sigmet': FakeWidget()}
        monkeypatch.setattr(window.alerts, 'reminders', reminders)

        window.closeDialogs()

        allDialogs = shellDialogs + aeroDialogs + sigmetDialogs + list(reminders.values())
        for dialog in allDialogs:
            assert dialog.calls == [('close', (), {})]

    def test_a_user_close_hides_the_window(self, window):
        window.show()
        event = FakeCloseEvent(spontaneous=True)

        window.closeEvent(event)

        assert event.ignored == 1
        assert event.accepted == 0
        assert window.isVisible() is False

    def test_a_programmatic_close_is_accepted(self, window):
        event = FakeCloseEvent(spontaneous=False)

        window.closeEvent(event)

        assert event.accepted == 1
        assert event.ignored == 0

    def test_a_minimised_window_hides_to_tray(self, buildWindow, monkeypatch):
        window = buildWindow()
        window.show()
        beforeFlags = window.windowFlags()
        tray = FakeTray()
        monkeypatch.setattr(window, 'tray', tray)
        monkeypatch.setattr(window, 'isMinimized', lambda: True)

        handled = window.event(QEvent(QEvent.WindowStateChange))

        assert handled is True
        assert window.isVisible() is False
        assert window.windowFlags() == beforeFlags
        assert tray.shown == 1

    def test_an_ordinary_state_change_is_left_to_qt(self, window, monkeypatch):
        tray = FakeTray()
        monkeypatch.setattr(window, 'tray', tray)
        monkeypatch.setattr(window, 'isMinimized', lambda: False)

        window.event(QEvent(QEvent.WindowStateChange))

        assert tray.shown == 0

    def test_restart_requires_the_users_consent(self, window, monkeypatch):
        starts = []
        quits = []
        monkeypatch.setattr(main_module.QMessageBox, 'information',
                            lambda *args, **kwargs: QMessageBox.No)
        monkeypatch.setattr(main_module.QProcess, 'startDetached',
                            lambda *args, **kwargs: starts.append((args, kwargs)) or True)
        monkeypatch.setattr(main_module.QCoreApplication, 'quit', lambda: quits.append(True))

        window.restart()

        assert starts == []
        assert quits == []

    def test_a_confirmed_restart_relaunches_with_the_saved_arguments(self, window, monkeypatch):
        starts = []
        quits = []
        monkeypatch.setattr(main_module.QMessageBox, 'information',
                            lambda *args, **kwargs: QMessageBox.Yes)
        monkeypatch.setenv('TAFOR_ARGS', '["--debug"]')
        monkeypatch.setattr(main_module.QProcess, 'startDetached',
                            lambda program, args: starts.append((program, args)) or True)
        monkeypatch.setattr(window, 'close', lambda: None)
        monkeypatch.setattr(main_module.QCoreApplication, 'quit', lambda: quits.append(True))

        window.restart()

        program, args = starts[0]
        assert program == sys.executable
        assert args[0] == os.path.join(main_module.root, '__main__.py')
        assert args[1:] == ['--debug']

    def test_a_confirmed_restart_quits_once_the_child_is_started(self, window, monkeypatch):
        order = []

        def start(program, args):
            order.append('start')
            return True

        monkeypatch.setattr(main_module.QMessageBox, 'information',
                            lambda *args, **kwargs: QMessageBox.Yes)
        monkeypatch.setattr(main_module.QProcess, 'startDetached', start)
        monkeypatch.setattr(window, 'close', lambda: order.append('close'))
        monkeypatch.setattr(main_module.QCoreApplication, 'quit',
                            lambda: order.append('quit'))

        window.restart()

        assert order == ['start', 'close', 'quit']

    def test_the_child_is_marked_as_a_restart_in_the_environment(self, window, monkeypatch):
        seen = []
        monkeypatch.delenv('TAFOR_RESTARTED', raising=False)
        monkeypatch.setattr(main_module.QMessageBox, 'information',
                            lambda *args, **kwargs: QMessageBox.Yes)
        monkeypatch.setattr(main_module.QProcess, 'startDetached',
                            lambda program, args: seen.append(
                                (list(args), os.environ.get('TAFOR_RESTARTED'))) or True)
        monkeypatch.setattr(window, 'close', lambda: None)
        monkeypatch.setattr(main_module.QCoreApplication, 'quit', lambda: None)

        window.restart()

        args, marked = seen[0]
        assert 'TAFOR_RESTARTED' not in ' '.join(args)
        assert marked == '1'

    def test_a_failed_restart_is_reported(self, window, monkeypatch):
        tray = FakeTray()
        quits = []
        monkeypatch.setattr(window, 'tray', tray)
        monkeypatch.setattr(main_module.QMessageBox, 'information',
                            lambda *args, **kwargs: QMessageBox.Yes)
        monkeypatch.setattr(main_module.QProcess, 'startDetached', lambda *args, **kwargs: False)
        monkeypatch.setattr(main_module.QCoreApplication, 'quit', lambda: quits.append(True))

        window.restart()

        assert tray.messages == [
            ('Restart Required',
             'Could not restart automatically, please start tafor again.',
             QSystemTrayIcon.Warning)]
        assert quits == []

    def test_a_failed_restart_leaves_the_environment_alone(self, window, monkeypatch):
        monkeypatch.delenv('TAFOR_RESTARTED', raising=False)
        monkeypatch.setattr(main_module.QMessageBox, 'information',
                            lambda *args, **kwargs: QMessageBox.Yes)
        monkeypatch.setattr(main_module.QProcess, 'startDetached', lambda *args, **kwargs: False)
        monkeypatch.setattr(window, 'notify', lambda *args, **kwargs: None)
        monkeypatch.setattr(main_module.QCoreApplication, 'quit', lambda: None)
        monkeypatch.setattr(window, 'close', lambda: None)

        window.restart()

        assert 'TAFOR_RESTARTED' not in os.environ

    def test_a_frozen_build_relaunches_the_executable_itself(self, window, monkeypatch):
        starts = []
        monkeypatch.setattr(main_module, 'root', 'C:\\no\\such\\build')
        monkeypatch.setattr(sys, '_MEIPASS', 'C:\\no\\such\\build', raising=False)
        monkeypatch.setattr(main_module.QMessageBox, 'information',
                            lambda *args, **kwargs: QMessageBox.Yes)
        monkeypatch.setattr(main_module.QProcess, 'startDetached',
                            lambda program, args: starts.append((program, args)) or True)
        monkeypatch.setattr(window, 'close', lambda: None)
        monkeypatch.setattr(main_module.QCoreApplication, 'quit', lambda: None)

        window.restart()

        program, args = starts[0]
        assert program == sys.executable
        assert args == restartArgs()

    def test_about_reports_the_unregistered_state(self, window, monkeypatch):
        boxes = installAboutBox(monkeypatch)

        window.showAbout()

        assert boxes[0].title == 'About'
        assert 'Unregistered' in boxes[0].text
        assert __version__ in boxes[0].text
        assert 'data:image/png;base64,' in boxes[0].text
        assert 'width="96" height="96"' in boxes[0].text
        assert boxes[0].executed == 1

    def test_about_reports_the_days_remaining_when_registered(self, window, monkeypatch):
        boxes = installAboutBox(monkeypatch)
        monkeypatch.setattr(window.context.license, 'license',
                            lambda: License({'airport': 'YUSO'}, 12))

        window.showAbout()

        assert '12 days remaining' in boxes[0].text


class FakeAboutBox:

    def __init__(self, parent=None):
        self.parent = parent
        self.title = None
        self.text = None
        self.format = None
        self.executed = 0

    def setWindowTitle(self, title):
        self.title = title

    def setTextFormat(self, format):
        self.format = format

    def setText(self, text):
        self.text = text

    def layout(self):
        return SimpleNamespace(itemAt=lambda index: SimpleNamespace(spacerItem=lambda: None))

    def palette(self):
        return QMessageBox().palette()

    def addButton(self, button):
        pass

    def exec(self):
        self.executed += 1
        return 0


def installAboutBox(monkeypatch):
    boxes = []

    def build(parent=None):
        boxes.append(FakeAboutBox(parent))
        return boxes[-1]

    build.Ok = QMessageBox.Ok
    monkeypatch.setattr(main_module, 'QMessageBox', build)
    return boxes


class TestMainWindowWithoutSigmet:
    """A copy built with SIGMET turned off omits SigmetFeature, drops the
    action and the two tabs, and leaves the rest of the window alone."""

    @pytest.fixture(scope='class')
    @classmethod
    def pool(cls):
        return FakePool()

    @pytest.fixture(scope='class')
    @classmethod
    def window(cls, windowDatabase, pool, qapp):
        window = buildMainWindow(windowDatabase, workers=pool, sigmetEnabled=False)
        yield window
        window.stop()
        window.hideTray()
        window.closeDialogs()

    def test_the_sigmet_action_is_hidden(self, window):
        assert window.sigmetAction.isVisible() is False

    def test_the_sigmet_tabs_are_removed(self, window):
        pages = [window.mainTab.widget(i) for i in range(window.mainTab.count())]
        assert window.sigmetTab not in pages
        assert window.airmetTab not in pages

    def test_the_sigmet_feature_and_its_resources_are_omitted(self, window, pool):
        assert window.sigmet is None
        assert window.features == [window.aerodrome]
        assert LayerWorker not in pool.created
        assert 'sigmet' not in window.alerts.reminders
        assert 'sigmet' not in window.alerts.sounds
