"""
Main window, feed/alert foundations, and composable business features.

``MessageFeed`` broadcasts remote polling facts (``stored``, ``ticked``,
``notified``). ``AlertHost`` is a passive command-and-callback host for
sound channels and non-modal reminder dialogs. ``AerodromeFeature`` and the
optional ``SigmetFeature`` encapsulate each domain's widgets, monitors,
reminders, and recent entries, composed by ``MainWindow``.
"""
import os
import re
import sys
import json
import datetime
import logging

from PyQt5.QtCore import (QBuffer, QByteArray, QCoreApplication, QIODevice,
    QObject, QEvent, QProcess, QTimer, Qt, QUrl, pyqtSignal)
from PyQt5.QtGui import QDesktopServices, QIcon, QImage, QPainter, QPalette, QPixmap
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import QMainWindow, QMenu, QMessageBox, QSizePolicy, QSpacerItem, QSystemTrayIcon

from tafor import __version__, root
from tafor.core.parsers import SigmetParser, formatReport
from tafor.core.taf import CurrentTaf
from tafor.core.utils.time import utcnow
from tafor.core.utils.common import iconPath, revision, checkVersion
from tafor.core.repositories import subscribedTypes
from tafor.core.states import SigmetFilter
from tafor.ui.dialogs import (ChartViewer, CustomSender, SettingDialog, SigmetEditor,
    SigmetSender, TafEditor, TafSender, TrendEditor, TrendSender)
from tafor.ui.panels import (AirmetTable, Clock, LicenseEditor, LogPanel, MetarTable,
    NotificationModel, RecentBoard, RemindMessageBox, ReviewModel, SigmetTable, Sound,
    TafBoard, TafTable)
from tafor.ui.qt import Ui_main
from tafor.ui.workers import CheckUpgradeWorker, LayerWorker, MessageWorker

logger = logging.getLogger('tafor.main')


def restartArgs():
    """The argv this process was started with, replayed to the child.

    Read, never popped. Mutating the environment of a running process to talk
    to its replacement is a side effect waiting to surprise someone, and it
    also means a second restart has nothing left to replay.
    """
    raw = os.environ.get('TAFOR_ARGS') or '[]'
    try:
        return json.loads(raw)
    except ValueError:
        logger.warning('Ignoring malformed TAFOR_ARGS, %r', raw)
        return []


def renderSvg(path, size, dpr=1.0):
    """Render an SVG at exact physical pixels and return an HTML data URI."""
    px = max(1, round(size * dpr))
    image = QImage(px, px, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    QSvgRenderer(path).render(painter)
    painter.end()

    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    image.save(buf, 'PNG')
    return 'data:image/png;base64,' + bytes(buf.data().toBase64()).decode('ascii')


def monoIcon(path, color=None, padding=0, sizes=(16, 20, 22, 24, 32, 40, 44, 48, 64)):
    """Render one monochrome SVG into an icon, optionally recolored or padded."""
    with open(path, encoding='utf-8') as handle:
        data = handle.read()

    if padding:
        match = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)"', data)
        minx, miny, width, height = (float(v) for v in match.groups())
        pad = width * padding / 100
        box = ' '.join('{:.4g}'.format(v) for v in (
            minx - pad, miny - pad, width + 2 * pad, height + 2 * pad))
        data = data.replace(match.group(0), 'viewBox="{}"'.format(box))

    if color:
        data = re.sub(r'fill="#[0-9a-fA-F]{3,8}"', 'fill="{}"'.format(color), data, count=1)

    renderer = QSvgRenderer(QByteArray(data.encode('utf-8')))
    icon = QIcon()
    for size in sizes:
        image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing, True)
        renderer.render(painter)
        painter.end()
        icon.addPixmap(QPixmap.fromImage(image))
    return icon


def isWindowsLightTaskbar():
    """Whether Windows uses a light taskbar theme (dark tray icon needed)."""
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize',
        ) as key:
            value, _ = winreg.QueryValueEx(key, 'SystemUsesLightTheme')
            return value == 1
    except (ImportError, OSError):
        return False


def trayIcon():
    """Build the platform-appropriate system tray icon."""
    if sys.platform == 'darwin':
        icon = monoIcon(iconPath('logo-mono.svg'), padding=10)
        icon.setIsMask(True)
        return icon
    if sys.platform == 'win32':
        color = '#000000' if isWindowsLightTaskbar() else '#ffffff'
        return monoIcon(iconPath('logo-mono.svg'), color)
    if sys.platform.startswith('linux'):
        return monoIcon(iconPath('logo-mono.svg'), '#ffffff')
    return QIcon(iconPath('logo.svg'))


class Feature(QObject):
    """Base contract for a business slice mounted into the main window."""

    notified = pyqtSignal(str, str, str)
    sent = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.senders = ()
        self.tables = ()
        self.dialogs = ()

    def mount(self, window):
        pass

    def start(self):
        pass

    def stop(self):
        pass

    def sync(self):
        return False

    def handleStored(self, saved):
        pass

    def recentEntries(self):
        return []

    def refreshTables(self):
        for table in self.tables:
            table.refresh()

    def refreshBoard(self):
        pass

    def review(self, model):
        return False

    def check(self):
        pass

    def closeSenders(self):
        for sender in self.senders:
            sender.close()

    def close(self):
        for dialog in self.dialogs:
            dialog.close()


class MessageFeed(QObject):
    """Shared remote polling and single-transaction persistence."""

    stored = pyqtSignal(list)
    ticked = pyqtSignal()
    notified = pyqtSignal(str, str, str)

    def __init__(self, context, conf, repositories, workers, parent=None):
        super().__init__(parent)
        self.context = context
        self.conf = conf
        self.repositories = repositories
        self.workers = workers

        self.messageWorker, self.messageThread = self.workers.create(
            MessageWorker, workerId='message', reusable=True
        )
        self.messageWorker.fetched.connect(self.store)
        self.messageWorker.failed.connect(self.handleConnectionLost)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    def start(self):
        self.timer.start(60 * 1000)
        self.fetch()

    def stop(self):
        self.timer.stop()

    def fetch(self):
        if not self.messageThread.isRunning():
            self.messageWorker.url = self.conf.messageUrl
            self.messageThread.start()

    def tick(self):
        self.fetch()
        self.ticked.emit()

    def store(self, messages):
        """Persist a new remote batch, settle message state, and broadcast."""
        if messages == self.context.message.message():
            return

        try:
            saved = self.repositories.message.save(
                messages,
                types=subscribedTypes(self.conf.tafSpec, self.conf.sigmetEnabled),
            )
        except Exception:
            logger.exception('Remote messages could not be stored')
            return

        self.context.message.setState(messages)
        self.stored.emit(saved)

    def handleConnectionLost(self):
        self.notified.emit(
            QCoreApplication.translate('MainWindow', 'Connection Error'),
            QCoreApplication.translate(
                'MainWindow',
                'Unable to connect remote message data source, please check the settings or network status.',
            ),
            'warning',
        )


class AlertHost(QObject):
    """Passive command-and-callback host for non-modal reminders and sound channels."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sounds = {
            'notification': Sound('notification.wav', loop=False),
            'incoming': Sound('notification-incoming.wav', loop=False),
        }
        self.reminders = {}
        self.handlers = {}

    def registerSound(self, name, sound):
        self.sounds[name] = sound

    def playOnce(self, name):
        sound = self.sounds.get(name)
        if sound is not None:
            sound.play()

    def stopSound(self, name):
        sound = self.sounds.get(name)
        if sound is not None:
            sound.stop()

    def setSound(self, name, playing):
        """Turn one channel on or off.

        The alarms and the reminder dialogs loop until something stops them;
        the notification and incoming alerts play once. Which is which is a
        property of the channel, so this only has to say play or stop.
        """
        if playing:
            self.playOnce(name)
        else:
            self.stopSound(name)

    def preview(self, name, volume):
        sound = self.sounds.get(name)
        if sound is not None:
            sound.preview(volume)

    def remind(self, key, text, onAccept=None, onReject=None):
        """Show a non-modal alarm dialog for ``key`` and route its outcome by callback."""
        self.handlers[key] = (onAccept, onReject)
        box = self.reminders.get(key)
        if box is None:
            box = RemindMessageBox()
            box.setModal(False)
            box.accepted.connect(lambda k=key: self.finishReminder(k, True))
            box.rejected.connect(lambda k=key: self.finishReminder(k, False))
            self.reminders[key] = box

        self.playOnce(key)
        box.setText(text)
        box.show()
        box.raise_()
        box.activateWindow()

    def cancel(self, key):
        box = self.reminders.get(key)
        if box is not None:
            box.hide()
        self.handlers.pop(key, None)
        self.stopSound(key)

    def finishReminder(self, key, accepted):
        self.stopSound(key)
        callbacks = self.handlers.pop(key, None)
        if callbacks is None:
            return
        onAccept, onReject = callbacks
        callback = onAccept if accepted else onReject
        if callback is not None:
            callback()

    def close(self):
        self.handlers.clear()
        for box in self.reminders.values():
            box.close()


class AerodromeFeature(Feature):
    """Owns TAF/METAR/Trend views, monitor sync, notifications, reminders, and audio."""

    notificationChanged = pyqtSignal()

    def __init__(self, context, conf, repositories, alerts, parent=None):
        super().__init__(parent)
        self.context = context
        self.conf = conf
        self.repositories = repositories
        self.alerts = alerts

        self.started = False
        self.alarmArmed = False
        self.dismissed = None
        self.activePeriod = None

        self.snoozeTimer = QTimer(self)
        self.snoozeTimer.setSingleShot(True)
        self.snoozeTimer.timeout.connect(self.check)

        self.soundTimer = QTimer(self)
        self.soundTimer.timeout.connect(self.tickSounds)

        alerts.registerSound('alarm', Sound('alarm.wav', volume=lambda: conf.alarmVolume))
        alerts.registerSound('taf', Sound('taf.wav', volume=lambda: conf.tafVolume))
        alerts.registerSound('trend', Sound('trend.wav', volume=lambda: conf.trendVolume))

        self.tafSender = None
        self.trendSender = None
        self.tafEditor = None
        self.trendEditor = None
        self.chartViewer = None
        self.tafBoard = None
        self.tafTable = None
        self.metarTable = None

    def mount(self, window):
        repository = self.repositories.message
        self.tafSender = TafSender(window, self.context, self.conf, repository=repository, transmission=window.transmission)
        self.trendSender = TrendSender(window, self.context, self.conf, repository=repository, transmission=window.transmission)
        self.tafEditor = TafEditor(window, self.tafSender, self.conf, self.context, repository=self.repositories.taf)
        self.trendEditor = TrendEditor(window, self.trendSender, self.conf, self.context)
        self.chartViewer = ChartViewer(window, repository=self.repositories.metar)

        self.tafBoard = TafBoard(window, window.tipsLayout)
        self.tafTable = TafTable(window, window.tafLayout, window.workers,
                                 reviewer=self.tafSender, repository=self.repositories.taf)
        self.metarTable = MetarTable(window, window.metarLayout, window.workers,
                                     repository=self.repositories.metar)

        self.senders = (self.tafSender, self.trendSender)
        self.tables = (self.tafTable, self.metarTable)
        self.dialogs = (
            self.tafSender, self.trendSender,
            self.tafEditor, self.trendEditor, self.chartViewer,
        )

        window.tafAction.triggered.connect(self.tafEditor.show)
        window.trendAction.triggered.connect(self.trendEditor.show)
        window.warnTafAction.toggled.connect(self.setAlarmArmed)
        self.setAlarmArmed(window.warnTafAction.isChecked())

        self.metarTable.chartClicked.connect(self.chartViewer.show)
        for table in self.tables:
            table.statusMessage.connect(window.status)
        for sender in self.senders:
            sender.saved.connect(self.sent)

        window.recentBoard.expired.connect(lambda _: self.clearNotification())
        window.recentBoard.replyRequested.connect(self.trendEditor.edit)

    def start(self):
        self.soundTimer.start(1000)
        if self.started:
            return
        self.started = True
        self.context.event.notificationChanged.connect(self.handleNotification)

    def stop(self):
        self.soundTimer.stop()
        self.snoozeTimer.stop()
        if self.started:
            self.context.event.notificationChanged.disconnect(self.handleNotification)
            self.started = False

    def sync(self):
        return self.context.taf.setState(
            self.repositories.taf.status(self.context.taf.spec)
        )

    def handleStored(self, saved):
        if any(m.type in ('SA', 'SP') for m in saved) and self.context.notification.metar.message():
            self.context.notification.metar.clear()
            self.context.event.trendReloadRequested.emit()

    def clearNotification(self):
        if not self.context.notification.metar.message():
            return

        self.context.notification.metar.clear()
        self.notificationChanged.emit()

    def handleNotification(self, category):
        if category not in ('METAR', 'SPECI'):
            return

        notification = self.context.notification.metar
        parser = notification.parser()
        metar = self.repositories.metar.latest()

        # An observation already in the database needs no notification
        if parser and metar and parser.isSameObservation(metar.text):
            self.clearNotification()
            return

        if parser and notification.validation():
            parser.validate()
            if parser.hasTrend() and not parser.isValid():
                self.notified.emit(
                    QCoreApplication.translate('MainWindow', 'Trend Validation Failed'),
                    QCoreApplication.translate('MainWindow', 'The trend has been cleared, please resend'),
                    'warning',
                )

        self.context.event.trendReloadRequested.emit()
        self.notificationChanged.emit()

    def currentTaf(self):
        """What the board shows: empty once the period's report has arrived,
        otherwise the designator and the period key it is waiting for."""
        taf = CurrentTaf(self.context.taf.spec)
        if self.context.taf.message:
            return ''
        return taf.spec.designator + taf.key()

    def recentEntries(self):
        parser = self.context.notification.metar.parser()
        entries = []

        if parser:
            parser.validate()
            entries.append(NotificationModel(
                created=self.context.notification.metar.created(),
                validations={
                    'html': parser.renderer(style='html'),
                    'tips': parser.tips,
                    'pass': parser.isValid(),
                    'validation': self.context.notification.metar.validation(),
                },
            ))

        recent = utcnow() - datetime.timedelta(hours=24)
        spec = self.context.taf.spec.designator
        messages = self.repositories.message.recent(spec, recent)
        # The stored metar only shows while no live notification replaces it
        stored = [] if parser else [messages['metar']]
        for message in stored + [messages['trend'], messages['taf']]:
            if message:
                entries.append(ReviewModel(
                    uuid=message.uuid,
                    type=message.type,
                    created=message.created,
                    message=message,
                    text=formatReport(message),
                ))

        return entries

    def refreshBoard(self):
        if self.tafBoard is not None:
            self.tafBoard.setText(self.currentTaf())

    def review(self, model):
        if model.type in ('FC', 'FT') and self.tafSender is not None:
            self.tafSender.receive(model.message)
            self.tafSender.show()
            return True
        return False

    def setAlarmArmed(self, armed):
        self.alarmArmed = bool(armed)

    def tickSounds(self):
        trend = bool(
            self.conf.remindTrend
            and (self.context.notification.metar.message() or utcnow().minute in (57, 58, 59))
        )
        alarm = self.alarmArmed and self.context.taf.isExpired()
        self.alerts.setSound('trend', trend)
        self.alerts.setSound('alarm', alarm)

    def check(self):
        if not self.conf.remindTaf or not self.context.taf.shouldRemind():
            if self.activePeriod is not None:
                self.activePeriod = None
                self.alerts.cancel('taf')
            return

        if self.snoozeTimer.isActive() or self.activePeriod is not None:
            return

        period = self.context.taf.period()
        # Dismissing keeps shouldRemind true until a report arrives, so without
        # this the periodic check would ask again on every tick.
        if period == self.dismissed:
            return

        spec = self.context.taf.spec.designator
        mark = spec + period[2:4] + period[7:]
        text = QCoreApplication.translate('MainWindow', 'Time to issue {}').format(mark)

        self.activePeriod = period
        self.alerts.remind('taf', text, onAccept=self.dismiss, onReject=self.snooze)

    def dismiss(self):
        if self.activePeriod is not None:
            self.dismissed = self.activePeriod
            self.activePeriod = None

    def snooze(self):
        if self.activePeriod is not None:
            self.activePeriod = None
            self.snoozeTimer.start(self.conf.remindSnoozeMinutes * 60 * 1000)


class SigmetFeature(Feature):
    """Optional SIGMET/AIRMET slice: views, map layers, notifications, and reminders."""

    bellChanged = pyqtSignal(object, bool)

    def __init__(self, context, conf, repositories, workers, alerts, parent=None):
        super().__init__(parent)
        self.context = context
        self.conf = conf
        self.repositories = repositories
        self.workers = workers
        self.alerts = alerts

        self.started = False
        self.activeReminder = None

        alerts.registerSound('sigmet', Sound('sigmet.wav', volume=lambda: conf.sigmetVolume))

        self.layerWorker, self.layerThread = self.workers.create(
            LayerWorker, workerId='layer', reusable=True
        )
        self.layerWorker.fetched.connect(self.handleLayers)
        self.layerWorker.failed.connect(self.handleConnectionLost)

        self.layerTimer = QTimer(self)
        self.layerTimer.timeout.connect(self.fetchLayers)

        self.sigmetSender = None
        self.sigmetEditor = None
        self.sigmetTable = None
        self.airmetTable = None

    def mount(self, window):
        repository = self.repositories.message
        self.sigmetSender = SigmetSender(window, self.context, self.conf, repository=repository, transmission=window.transmission)
        self.sigmetEditor = SigmetEditor(window, self.sigmetSender, self.conf, self.context,
                                         repository=self.repositories.sigmet)
        self.sigmetTable = SigmetTable(window, window.sigmetLayout, window.workers,
                                       reviewer=self.sigmetSender, repository=self.repositories.sigmet)
        self.airmetTable = AirmetTable(window, window.airmetLayout, window.workers,
                                       reviewer=self.sigmetSender, repository=self.repositories.sigmet)

        self.senders = (self.sigmetSender,)
        self.tables = (self.sigmetTable, self.airmetTable)
        self.dialogs = (self.sigmetSender, self.sigmetEditor)

        window.sigmetAction.triggered.connect(self.sigmetEditor.show)
        for table in self.tables:
            table.statusMessage.connect(window.status)
        self.sigmetSender.saved.connect(self.sent)

        window.recentBoard.reminderToggled.connect(self.setReminder)
        self.bellChanged.connect(window.recentBoard.setReminderEnabled)

    def start(self):
        if self.started:
            return
        self.started = True

        self.context.event.notificationChanged.connect(self.handleNotification)
        self.context.event.layerRefreshRequested.connect(self.fetchLayers)

        self.layerTimer.start(2 * 60 * 1000)
        self.fetchLayers()

    def stop(self):
        self.layerTimer.stop()

        if self.started:
            self.context.event.notificationChanged.disconnect(self.handleNotification)
            self.context.event.layerRefreshRequested.disconnect(self.fetchLayers)
            self.started = False

    def fetchLayers(self):
        if self.conf.layerUrl and not self.layerThread.isRunning():
            self.layerWorker.url = self.conf.layerUrl
            self.layerThread.start()

    def handleLayers(self, data):
        self.context.layer.setLayer(data)

    def handleConnectionLost(self):
        self.notified.emit(
            QCoreApplication.translate('MainWindow', 'Connection Error'),
            QCoreApplication.translate(
                'MainWindow',
                'Unable to connect FIR information data source, please check the settings or network status.',
            ),
            'warning',
        )

    def handleNotification(self, category):
        if category not in ('SIGMET', 'AIRMET'):
            return

        if not self.context.notification.sigmet.message():
            return

        self.alerts.playOnce('incoming')
        self.notified.emit(
            QCoreApplication.translate('MainWindow', 'Message Received'),
            QCoreApplication.translate('MainWindow', 'Received a {} message').format(
                self.context.notification.sigmet.category()
            ),
            'information',
        )

    def sync(self):
        try:
            sigmets = self.repositories.sigmet.current()
            return self.context.current.setState(sigmets)
        except Exception as e:
            logger.error('Sigmet cannot be updated, {}'.format(e))
            return False

    def geometry(self, message):
        """Pre-render the SIGMET area features for the recent-board card."""
        if message.category not in ('SIGMET', 'AIRMET') or message.isCnl():
            return None

        try:
            parser = SigmetParser(message.text, created=message.created)
            geos = parser.geo(self.context.layer.boundaries(), trim=True)
            return geos if geos['features'] else None
        except Exception as e:
            logger.error('Failed to draw SIGMET area, {}, {}'.format(message.text, e))
            return None

    def recentEntries(self):
        entries = []
        for message in self.context.current.filterSigmets(SigmetFilter(includeCancelled=True)):
            entries.append(ReviewModel(
                uuid=message.uuid,
                type=message.type,
                created=message.created,
                message=message,
                text=formatReport(message),
                geo=self.geometry(message),
                reminded=message.uuid in self.context.sigmet.entries,
            ))
        return entries

    def review(self, model):
        if model.type in ('WS', 'WC', 'WV', 'WA') and self.sigmetSender is not None:
            self.sigmetSender.receive(model.message)
            self.sigmetSender.show()
            return True
        return False

    def check(self):
        if self.activeReminder is not None:
            if not self.conf.remindSigmet or self.activeReminder['uuid'] not in self.context.sigmet.entries:
                self.activeReminder = None
                self.alerts.cancel('sigmet')
            else:
                return

        if not self.conf.remindSigmet:
            return

        outdates = self.context.sigmet.outdate()
        if not outdates:
            return

        due = outdates[0]
        parser = due['text']
        mark = '{} {}'.format(parser.category(), parser.sequence())
        text = QCoreApplication.translate('MainWindow', 'Time to update {}').format(mark)

        self.activeReminder = due
        self.alerts.remind('sigmet', text, onAccept=self.dismiss, onReject=self.snooze)

    def dismiss(self):
        if self.activeReminder is not None:
            uuid = self.activeReminder['uuid']
            self.activeReminder = None
            self.context.sigmet.remove(uuid)
            self.bellChanged.emit(uuid, False)
            self.check()

    def snooze(self):
        if self.activeReminder is not None:
            due = self.activeReminder
            self.activeReminder = None
            ahead = datetime.timedelta(minutes=self.context.sigmet.state.aheadMinutes)
            base = max(due['time'], utcnow() + ahead)
            self.context.sigmet.update(
                due['uuid'],
                base + datetime.timedelta(minutes=self.conf.remindSnoozeMinutes),
            )
            self.check()

    def setReminder(self, message, enabled):
        if enabled:
            parser = SigmetParser(message.text, created=message.created)
            expired = parser.expired()
            if expired is None:
                return
            self.context.sigmet.add(message.uuid, parser, expired)
        else:
            self.context.sigmet.remove(message.uuid)
            if self.activeReminder is not None and self.activeReminder['uuid'] == message.uuid:
                self.activeReminder = None
                self.alerts.cancel('sigmet')

        self.bellChanged.emit(message.uuid, enabled)


class MainWindow(QMainWindow, Ui_main.Ui_MainWindow):
    """Application main window: builds the shell and composes foundations and features."""

    def __init__(self, conf, context, repositories, workers, transmission=None, parent=None):
        super().__init__(parent)
        self.conf = conf
        self.context = context
        # Required: the window hands this to the widgets that start a worker of
        # their own (the setting dialog, the export dialog, the upgrade check).
        self.workers = workers
        self.transmission = transmission
        self.setupUi(self)

        self.repositories = repositories

        self.alerts = AlertHost(parent=self)
        self.aerodrome = AerodromeFeature(context, conf, repositories, self.alerts, parent=self)
        self.sigmet = (
            SigmetFeature(context, conf, repositories, workers, self.alerts, parent=self)
            if conf.sigmetEnabled else None
        )
        self.features = [f for f in (self.aerodrome, self.sigmet) if f is not None]
        self.feed = MessageFeed(context, conf, repositories, workers, parent=self)

        self.setupFrame()
        self.setupDialogs()
        self.setupRecent()
        self.setupTray()
        self.setupLogs()
        self.setupUpgrade()
        self.setupFeatures()
        self.connectSignals()
        self.updateLicenseMenu()

    def start(self):
        """Seed state and paint the initial frame before showing and polling."""
        self.sync()
        self.refreshTables()
        self.refreshBoard()
        self.updateLicenseMenu()
        self.show()

        self.feed.start()
        for feature in self.features:
            feature.start()

    def stop(self):
        self.feed.stop()
        for feature in self.features:
            feature.stop()

    def setupFrame(self):
        self.setWindowIcon(QIcon(iconPath('logo.svg')))

        # Give the recent page the same surface as the table pages. A
        # QTableWidget draws QPalette.Base, while a bare QWidget inherits
        # Window -- two greys that differ in every theme, not only a dark
        # one. Naming the role rather than a colour is what keeps this
        # following a theme switch at runtime; setPalette() would be a
        # one-off copy, pinning the page for the life of the window.
        self.scrollContents.setAutoFillBackground(True)
        self.scrollContents.setBackgroundRole(QPalette.Base)

        if self.sigmet is None:
            self.sigmetAction.setVisible(False)
            # Remove by widget identity: a literal index silently deletes the
            # wrong tab when the page order changes in Designer
            for page in (self.sigmetTab, self.airmetTab):
                index = self.mainTab.indexOf(page)
                if index != -1:
                    self.mainTab.removeTab(index)

    def setupDialogs(self):
        self.settingDialog = SettingDialog(self, self.conf, self.context.sequence, self.workers)
        self.customSender = CustomSender(
            self, self.context, self.conf,
            repository=self.repositories.message, transmission=self.transmission,
        )
        self.licenseEditor = LicenseEditor(self, conf=self.conf, context=self.context)

    def setupRecent(self):
        self.clock = Clock(self, self.tipsLayout)
        self.tipsLayout.addSpacerItem(
            QSpacerItem(10, 10, QSizePolicy.Expanding, QSizePolicy.Minimum))

        self.recentBoard = RecentBoard(self, conf=self.conf)
        self.scrollLayout.insertWidget(1, self.recentBoard)
        self.scrollLayout.setAlignment(Qt.AlignTop)

    def setupTray(self):
        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(trayIcon())
        self.tray.show()

        self.trayMenu = QMenu(self)
        self.trayMenu.addAction(self.settingAction)
        self.trayMenu.addAction(self.aboutAction)
        self.trayMenu.addSeparator()
        self.trayMenu.addAction(self.quitAction)
        self.tray.setContextMenu(self.trayMenu)
        self.tray.setToolTip('Tafor {}'.format(__version__))

    def setupLogs(self):
        """One log window for the life of the application.

        Built here rather than when the menu entry is first used: the window
        has to belong to something that outlives the signal handler that
        would otherwise create it, and a window parented to itself is a
        reference cycle waiting for a garbage collector that may never run.
        Closing hides it, so its filters and scroll position survive.
        """
        self.logPanel = LogPanel(self)
        self.viewLogsAction.triggered.connect(self.showLogs)

    def setupUpgrade(self):
        self.upgradeWorker, self.upgradeThread = self.workers.create(
            CheckUpgradeWorker, workerId='upgrade', reusable=True
        )
        self.upgradeWorker.fetched.connect(self.handleUpgrade)

    def setupFeatures(self):
        for feature in self.features:
            feature.notified.connect(self.notify)
            feature.sent.connect(self.handleMessageSent)
            feature.mount(self)
        self.aerodrome.notificationChanged.connect(self.refreshBoard)

    def showLogs(self):
        """Raise the window; it starts reading the ring on its own show."""
        self.logPanel.show()
        self.logPanel.raise_()
        self.logPanel.activateWindow()

    def connectSignals(self):
        self.enterLicenseAction.triggered.connect(self.licenseEditor.enter)
        self.removeLicenseAction.triggered.connect(self.licenseEditor.remove)
        self.licenseEditor.changed.connect(self.updateLicenseMenu)

        self.checkUpgradeAction.triggered.connect(self.checkUpgrade)
        self.settingAction.triggered.connect(self.openSetting)
        self.settingAction.setIcon(QIcon(iconPath('setting.png')))
        self.openDocsAction.triggered.connect(self.openDocs)
        self.reportIssueAction.triggered.connect(self.openIssueTracker)
        self.aboutAction.triggered.connect(self.showAbout)
        self.quitAction.triggered.connect(QCoreApplication.quit)

        self.tray.activated.connect(self.showNormal)
        self.tray.messageClicked.connect(self.showNormal)

        self.recentBoard.reviewRequested.connect(self.review)

        self.conf.restartRequired.connect(self.restart)
        self.conf.reloadRequired.connect(self.closeSenders)
        self.conf.reloadRequired.connect(self.updateLicenseMenu)
        self.settingDialog.statusMessage.connect(self.status)
        # A slider previews its own sound at the volume it is being dragged to,
        # which is why the preview takes the control's value and not the one
        # the channel falls back on.
        self.settingDialog.volumePreviewRequested.connect(self.alerts.preview)

        self.context.event.otherMessageReceived.connect(self.handleOtherMessage)

        self.feed.stored.connect(self.handleStored)
        self.feed.ticked.connect(self.handleTick)
        self.feed.notified.connect(self.notify)

    def sync(self):
        changed = False
        for feature in self.features:
            if feature.sync():
                changed = True
        return changed

    def checkReminders(self):
        for feature in self.features:
            feature.check()

    def handleStored(self, saved):
        self.sync()
        for feature in self.features:
            feature.handleStored(saved)
        self.refreshTables()
        self.refreshBoard()
        if any(m.type not in ('SA', 'SP') for m in saved):
            self.alerts.playOnce('notification')
        self.checkReminders()

    def handleTick(self):
        if self.sync():
            self.refreshBoard()
        self.checkReminders()

    def handleMessageSent(self):
        self.sync()
        self.refreshTables()
        self.refreshBoard()
        self.checkReminders()

    def refreshTables(self):
        for feature in self.features:
            feature.refreshTables()

    def refreshBoard(self):
        entries = []
        for feature in self.features:
            feature.refreshBoard()
            entries.extend(feature.recentEntries())
        self.recentBoard.sync(entries)

    def notify(self, title, text, level='information'):
        """Show a tray notification at the given level.

        An unrecognised level falls back to information rather than raising
        from inside a signal handler.
        """
        icons = {
            'noicon': QSystemTrayIcon.NoIcon,
            'information': QSystemTrayIcon.Information,
            'warning': QSystemTrayIcon.Warning,
            'critical': QSystemTrayIcon.Critical,
        }
        if level not in icons:
            logger.warning('Unknown notification level %r, using information', level)
            level = 'information'

        self.tray.showMessage(title, text, icons[level])

    def status(self, text, timeout=5000):
        self.statusBar.showMessage(text, timeout)

    def handleOtherMessage(self, message):
        self.alerts.playOnce('incoming')
        self.customSender.receive(message)
        self.customSender.show()
        self.notify(
            QCoreApplication.translate('MainWindow', 'Message Received'),
            QCoreApplication.translate('MainWindow', 'Received a custom message.'),
        )

    def updateLicenseMenu(self):
        registered = self.licenseEditor.isRegistered()
        self.enterLicenseAction.setVisible(not registered)
        self.removeLicenseAction.setVisible(registered)

    def checkUpgrade(self):
        if not self.upgradeThread.isRunning():
            self.upgradeThread.start()

    def handleUpgrade(self, data):
        title = QCoreApplication.translate('MainWindow', 'Check for Updates')
        release = data.get('tag_name')

        if not release:
            self.notify(title, QCoreApplication.translate('MainWindow', 'Unable to get the latest version information.'))
            return

        try:
            outdated = checkVersion(release, __version__)
        except ValueError:
            # A tag that is not "x.y[.z]" (a beta suffix, say) cannot be
            # compared. Offering the download is the safe answer: it is what
            # a newer release would do, and a ValueError escaping this slot
            # would abort the process.
            logger.warning('Cannot compare the release tag %r', release)
            outdated = True

        if not outdated:
            self.notify(title, QCoreApplication.translate('MainWindow', 'The current version is already the latest version.'))
            return

        text = QCoreApplication.translate('MainWindow', 'New version found {}, do you want to download now?').format(release)
        if QMessageBox.question(self, title, text) == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl('https://github.com/up1and/tafor/releases'))

    def openSetting(self):
        self.settingDialog.reopen()

    def showAbout(self):
        title = QCoreApplication.translate('MainWindow', 'About')
        license = self.context.license.license()
        if license:
            register = QCoreApplication.translate('MainWindow', '{} days remaining').format(
                license.remaining if license.remaining is not None else 0)
        else:
            register = QCoreApplication.translate('MainWindow', 'Unregistered')

        box = QMessageBox()
        palette = box.palette()
        muted = palette.color(QPalette.PlaceholderText).name()
        link = palette.color(QPalette.Highlight).name()

        logo = renderSvg(iconPath('logo.svg'), 96, self.devicePixelRatioF())

        html = """
        <div style="text-align:center">
        <img src="{logo}" width="96" height="96">
        <h2 style="margin:5px 0">Tafor</h2>
        <p style="margin:0;color:{muted};font-size:13px">A Terminal Aerodrome Forecast Encoding Software</p>
        <p style="margin:5px 0"><a href="https://github.com/up1and/tafor" style="text-decoration:none;color:{link}">{} {} {}</a></p>
        <p style="margin:5px 0;color:{muted}">{}</p>
        <p style="margin-top:25px;color:{muted}">Copyright © 2022 <a href="mailto:piratecb@gmail.com" style="text-decoration:none;color:{muted}">up1and</a></p>
        </div>
        """.format(QCoreApplication.translate('MainWindow', 'Version'), __version__, revision(), register,
            logo=logo, muted=muted, link=link)

        box.setWindowTitle(title)
        box.setTextFormat(Qt.RichText)
        box.setText(html)
        layout = box.layout()
        if layout.itemAt(0).spacerItem():
            layout.takeAt(0)
        box.addButton(QMessageBox.Ok)
        box.exec()

    def openDocs(self):
        devDocs = os.path.join(root, '../docs/_build/html/index.html')
        releaseDocs = os.path.join(root, 'docs/_build/html/index.html')

        if os.path.exists(devDocs):
            url = QUrl.fromLocalFile(devDocs)
        elif os.path.exists(releaseDocs):
            url = QUrl.fromLocalFile(releaseDocs)
        else:
            url = QUrl('https://tafor.readthedocs.io')

        QDesktopServices.openUrl(url)

    def openIssueTracker(self):
        QDesktopServices.openUrl(QUrl('https://github.com/up1and/tafor/issues'))

    def restart(self):
        """Start the replacement, then leave.

        The child cannot take the single-instance lock while this process is
        alive, so TAFOR_RESTARTED tells it to wait rather than count itself a
        second copy -- and this process must actually quit once it is up.
        """
        title = QCoreApplication.translate('Settings', 'Restart Required')
        text = QCoreApplication.translate(
            'Settings', 'Program need to restart to apply the configuration, do you wish to restart now?')
        if QMessageBox.information(self, title, text, QMessageBox.Yes | QMessageBox.No) == QMessageBox.No:
            return

        program = sys.executable
        args = [] if hasattr(sys, '_MEIPASS') else [os.path.join(root, '__main__.py')]
        args.extend(restartArgs())

        # startDetached() has no overload that takes an environment block, so
        # the flag goes into this process's environment and the child inherits
        # it. This process is on its way out, so there is nothing to undo.
        os.environ['TAFOR_RESTARTED'] = '1'

        if not QProcess.startDetached(program, args):
            os.environ.pop('TAFOR_RESTARTED', None)
            self.notify(title, QCoreApplication.translate(
                'Settings', 'Could not restart automatically, please start tafor again.'), 'warning')
            return

        self.close()
        QCoreApplication.quit()

    def closeSenders(self):
        self.customSender.close()
        for feature in self.features:
            feature.closeSenders()

    def closeDialogs(self):
        """Close every dialog the app owns, in one pass.

        Nothing gets Qt.WA_DeleteOnClose: the reminder boxes and the custom
        sender are closed and then handed back to the user, so deleting them
        on close would leave a dangling C++ object behind. Shutdown runs once
        the event loop has returned, on the way out of the process, so there
        is nothing to gain by destroying them early either.
        """
        for dialog in (self.customSender, self.licenseEditor, self.settingDialog, self.logPanel):
            dialog.close()
        self.alerts.close()
        for feature in self.features:
            feature.close()

    def hideTray(self):
        self.tray.hide()

    def review(self, model):
        """Open the right sender for a card the user asked to review."""
        for feature in self.features:
            if feature.review(model):
                return

    def event(self, event):
        if event.type() == QEvent.WindowStateChange and self.isMinimized():
            self.hide()
            self.tray.show()
            return True
        return super().event(event)

    def closeEvent(self, event):
        """Closing the window hides it; only a real quit tears things down."""
        if event.spontaneous():
            event.ignore()
            self.hide()
        else:
            event.accept()
