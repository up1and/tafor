import os
import sys
import json
import secrets
import logging

from PyQt5.QtGui import QIcon, QIntValidator, QRegExpValidator, QTextCursor
from PyQt5.QtCore import QCoreApplication, QRegExp, QStandardPaths, QSettings, QSignalBlocker, Qt, pyqtSignal
from PyQt5.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QMessageBox, QApplication, QCheckBox, 
                             QLineEdit, QComboBox, QPlainTextEdit, QSlider, QListWidget, QGroupBox)

from tafor.core.config import isValidWeather
from tafor.core.utils.common import iconPath, ipAddress
from tafor.ui.qt import Ui_setting
from tafor.ui.workers import FtpTestWorker

logger = logging.getLogger('tafor.setting')


class AutoStart:
    """Default no-op startup integration for platforms without auto-start support."""

    supported = False

    def isEnabled(self):
        return False

    def setEnabled(self, enabled):
        pass


class WindowsAutoStart(AutoStart):
    """Manage the per-user Windows Run registry entry for auto-start."""

    supported = True
    path = 'HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run'

    def __init__(self, settings=None):
        self.settings = settings if settings is not None else QSettings(self.path, QSettings.NativeFormat)

    def command(self):
        if getattr(sys, 'frozen', False):
            return '"{}"'.format(sys.executable)

        return '"{}" "{}"'.format(sys.executable, os.path.abspath(sys.argv[0]))

    def isEnabled(self):
        return self.settings.contains('Tafor')

    def setEnabled(self, enabled):
        if enabled:
            self.settings.setValue('Tafor', self.command())
        else:
            self.settings.remove('Tafor')


class SettingDialog(QDialog, Ui_setting.Ui_Settings):

    statusMessage = pyqtSignal(str, int)
    volumePreviewRequested = pyqtSignal(str, int)

    def __init__(self, parent, conf, sequence, workers):
        super().__init__(parent)
        self.conf = conf
        self.sequence = sequence
        # Required, not defaulted: the pool that owns the threads is the pool
        # that cleans them up, so a dialog that quietly built its own would
        # leave a manager nobody shuts down. One place decides, and passes it.
        self.workers = workers
        self.setupUi(self)
        self.setWindowIcon(QIcon(iconPath('setting.png')))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)

        # Auto-start on system boot
        self.autoStart = WindowsAutoStart() if sys.platform == 'win32' else AutoStart()
        self.runOnStart.setEnabled(self.autoStart.supported)

        # Disabled items
        self.closeToMinimize.setEnabled(False)
        self.closeToMinimize.setChecked(True)

        self.buttonBox.button(QDialogButtonBox.Ok).setText(QCoreApplication.translate('Settings', 'OK'))
        self.buttonBox.button(QDialogButtonBox.Apply).setText(QCoreApplication.translate('Settings', 'Apply'))
        self.buttonBox.button(QDialogButtonBox.Cancel).setText(QCoreApplication.translate('Settings', 'Cancel'))

        if not self.conf.sigmetEnabled:
            self.firName.hide()
            self.firNameLabel.hide()
            self.layerURL.hide()
            self.layerURLLabel.hide()
            self.remindSigmet.hide()
            self.sigmetVolume.hide()

            # Remove by widget identity
            for page in (self.sigmetTab, self.airmetTab):
                index = self.addressTab.indexOf(page)
                if index != -1:
                    self.addressTab.removeTab(index)

            index = self.settingTab.indexOf(self.layerPage)
            if index != -1:
                self.settingTab.removeTab(index)

        self.connectSignals()
        self.setupValidators()
        self.load()

    def connectSignals(self):
        self.addWeatherButton.clicked.connect(lambda: self.addWeather('weather'))
        self.addWeatherWithIntensityButton.clicked.connect(lambda: self.addWeather('weatherWithIntensity'))

        self.delWeatherButton.clicked.connect(lambda: self.delWeather('weather'))
        self.delWeatherWithIntensityButton.clicked.connect(lambda: self.delWeather('weatherWithIntensity'))

        self.resetNumberButton.clicked.connect(self.resetChannelNumber)
        self.testLoginButton.clicked.connect(self.testFtpLogin)
        self.regenerateTokenButton.clicked.connect(self.regenerateAuthToken)
        self.copyTokenButton.clicked.connect(self.copyAuthToken)
        self.ftpHost.textEdited.connect(self.resetFtpLoginButton)

        self.importBrowseButton.clicked.connect(self.openFile)
        self.exportBrowseButton.clicked.connect(self.openDirectory)
        self.importButton.clicked.connect(self.importConf)
        self.exportButton.clicked.connect(self.exportConf)

        self.buttonBox.button(QDialogButtonBox.Apply).clicked.connect(self.save)

        for name in ('alarm', 'taf', 'trend', 'sigmet'):
            slider = getattr(self, name + 'Volume')
            slider.valueChanged.connect(
                lambda value, channel=name: self.volumePreviewRequested.emit(channel, value)
            )

    def setupValidators(self):
        for widget, bottom in (
            (self.baudrate, 1),
            (self.channelSequenceNumber, 0),
            (self.maxSendAddress, 1),
            (self.delayMinutes, 0),
        ):
            validator = QIntValidator(widget)
            validator.setBottom(bottom)
            widget.setValidator(validator)

        self.weather.setValidator(QRegExpValidator(QRegExp(r'[A-Za-z]+( [A-Za-z]+)*'), self.weather))
        self.weatherWithIntensity.setValidator(QRegExpValidator(QRegExp(r'[A-Za-z]+'), self.weatherWithIntensity))

    def resetChannelNumber(self):
        """Reset the sequence numbers to one"""
        self.sequence.reset()
        self.channelSequenceNumber.setText('1')
        logger.info('Reset sequence number to one')

    def regenerateAuthToken(self):
        title = QCoreApplication.translate('Settings', 'Regenerate Auth Token')
        text = QCoreApplication.translate('Settings', 
        'Regenerating the token will cause the existing service to be unavailable due to authentication failure, are you sure you want to do this?')
        ret = QMessageBox.information(self, title, text, QMessageBox.Yes | QMessageBox.No)
        if ret == QMessageBox.Yes:
            self.conf.authToken = secrets.token_urlsafe(24)
            self.bindValue(self.conf.authToken, self.token)

    def copyAuthToken(self):
        QApplication.clipboard().setText(self.conf.authToken)

    def addWeather(self, weather):
        """Add a weather phenomenon"""
        line = getattr(self, weather)
        text = line.text().strip().upper()
        if isValidWeather(text, allowSpace=(weather == 'weather')):
            getattr(self, weather + 'List').addItem(text)
            line.clear()

    def delWeather(self, weather):
        """Remove a weather phenomenon"""
        option = getattr(self, weather + 'List')
        option.takeItem(option.currentRow())

    def showEvent(self, event):
        # Opening the dialog is a read of the runtime counters: roll them
        # over first, so it shows what the next dispatch will use. setText()
        # also clears the line edit's modified flag.
        self.sequence.rollover()
        self.bindValue(self.conf.channelSequenceNumber, self.channelSequenceNumber)
        super().showEvent(event)

    def testFtpLogin(self):
        self.testLoginButton.setEnabled(False)
        worker, thread = self.workers.create(FtpTestWorker, self.ftpHost.text())
        worker.done.connect(self.handleFtpLoginResult)
        thread.start()

    def handleFtpLoginResult(self, error):
        if error:
            text = QCoreApplication.translate('Settings', 'Retry')
            self.testLoginButton.setText(text)
            self.testLoginButton.setEnabled(True)
        else:
            text = QCoreApplication.translate('Settings', 'Done')
            self.testLoginButton.setText(text)

    def resetFtpLoginButton(self):
        text = QCoreApplication.translate('Settings', 'Login')
        self.testLoginButton.setText(text)
        self.testLoginButton.setEnabled(True)

    def bindings(self):
        return {
            'windowsStyle': self.windowsStyle,
            'communicationProtocol': self.communicationProtocol,
            'interfaceScaling': self.interfaceScaling,
            'tafSpec': self.tafSpecification,
            'closeToMinimize': self.closeToMinimize,
            'debugMode': self.debugMode,
            'autoCompletionGroupTime': self.autoCompletionGroupTime,

            'visHas5000': self.visHas5000,
            'cloudHeightHas450': self.cloudHeightHas450,
            'weakPrecipitationVerification': self.weakPrecipitationVerification,

            'airport': self.airport,
            'bulletinNumber': self.bulletinNumber,
            'trendIdentifier': self.trendIdentifier,
            'weatherList': self.weatherList,
            'weatherWithIntensityList': self.weatherWithIntensityList,
            'firName': self.firName,

            'port': self.port,
            'baudrate': self.baudrate,
            'parity': self.parity,
            'bytesize': self.bytesize,
            'stopbits': self.stopbits,

            'channel': self.channel,
            'channelSequenceNumber': self.channelSequenceNumber,
            'channelSequenceLength': self.channelSequenceLength,
            'maxSendAddress': self.maxSendAddress,
            'originatorAddress': self.originatorAddress,
            'tafAddress': self.tafAddress,
            'trendAddress': self.trendAddress,
            'airmetAddress': self.airmetAddress,
            'sigmetAddress': self.sigmetAddress,

            'ftpHost': self.ftpHost,

            'rpc': self.serviceGroup,
            'messageUrl': self.messageURL,
            'layerUrl': self.layerURL,
            'authToken': self.token,

            'delayMinutes': self.delayMinutes,
            'alarmVolume': self.alarmVolume,
            'remindTaf': self.remindTaf,
            'tafVolume': self.tafVolume,
            'remindTrend': self.remindTrend,
            'trendVolume': self.trendVolume,
            'remindSigmet': self.remindSigmet,
            'sigmetVolume': self.sigmetVolume,

            'projection': self.projection,
            'firBoundary': self.firBoundary,
        }

    def transferableKeys(self):
        excluded = {'authToken', 'channelSequenceNumber'}
        return [attr for attr in self.bindings() if attr not in excluded]

    def accept(self):
        if self.save():
            super().accept()

    def save(self):
        values = {}
        for attr, control in self.bindings().items():
            # The sequence belongs to the transmission runtime. It is only
            # part of this save when the operator typed a new value; loading
            # the dialog and the reset button clear QLineEdit's modified flag.
            if attr == 'channelSequenceNumber' and not control.isModified():
                continue
            if attr == 'authToken':
                continue

            values[attr] = self.getValue(control)

        invalid = self.conf.validate(values)
        if invalid:
            errors = []
            for attr, e in invalid.items():
                logger.warning('Failed to save setting: %s', e)
                if attr == 'firBoundary':
                    text = QCoreApplication.translate(
                        'Settings',
                        'FIR boundary format is invalid. Please enter JSON coordinates like [[lon, lat], [lon, lat], ...], and make sure they form a valid polygon.'
                    )
                else:
                    text = str(e)

                if text not in errors:
                    errors.append(text)

            title = QCoreApplication.translate('Settings', 'Format Error')
            QMessageBox.warning(self, title, '\n\n'.join(errors))
            return False

        self.conf.apply(values)
        self.autoStart.setEnabled(self.runOnStart.isChecked())
        self.channelSequenceNumber.setModified(False)
        self.conf.emit()
        return True

    def load(self):
        self.runOnStart.setChecked(self.autoStart.isEnabled())

        self.serviceHost.setText('http://{}:9407'.format(ipAddress()))

        for attr, control in self.bindings().items():
            self.bindValue(self.conf.get(attr), control)

    def reopen(self):
        """Reload saved values every time the dialog is opened.

        The dialog is constructed once and reused by the main window; without
        this, the controls keep the last uncommitted draft after OK/Cancel,
        leaving the UI showing a value that config never stored.
        """
        self.load()
        self.exec()

    def bindValue(self, value, control):
        if isinstance(control, QLineEdit):
            control.setText('' if value is None else str(value))

        if isinstance(control, (QCheckBox, QGroupBox)):
            control.setChecked(value)

        if isinstance(control, QPlainTextEdit):
            if not isinstance(value, str):
                value = json.dumps(value)
            control.setPlainText(value)
            control.moveCursor(QTextCursor.End)

        if isinstance(control, QListWidget):
            control.clear()
            control.addItems(value)

        if isinstance(control, QComboBox):
            if control in (self.interfaceScaling, self.tafSpecification):
                index = value if 0 <= value < control.count() else 0
            else:
                index = control.findText(str(value), Qt.MatchFixedString)
            control.setCurrentIndex(index)

        if isinstance(control, QSlider):
            with QSignalBlocker(control):
                control.setValue(value)

    def getValue(self, control):
        if isinstance(control, QLineEdit):
            return control.text()

        if isinstance(control, (QCheckBox, QGroupBox)):
            return control.isChecked()

        if isinstance(control, QPlainTextEdit):
            return control.toPlainText()

        if isinstance(control, QListWidget):
            return [control.item(i).text() for i in range(control.count())]

        if isinstance(control, QComboBox):
            if control in (self.interfaceScaling, self.tafSpecification):
                return control.currentIndex()
            return control.currentText()

        if isinstance(control, QSlider):
            return control.value()

    def exportConf(self):
        filename = self.exportPath.text().strip()
        if not filename:
            return

        try:
            data = {attr: self.conf.get(attr) for attr in self.transferableKeys()}
            with open(filename, 'w', encoding='utf-8') as file:
                json.dump(data, file)

            self.statusMessage.emit(QCoreApplication.translate('Settings', 'Configuration has been exported'), 5000)
        except Exception as e:
            logger.error('Export configuration file failed, %s', e)

    def importConf(self):
        filename = self.importPath.text().strip()
        if not filename:
            return

        try:
            with open(filename, encoding='utf-8') as file:
                data = json.load(file)

            if not isinstance(data, dict):
                raise ValueError('Configuration file must contain a JSON object')

            allowed = set(self.transferableKeys())
            filtered = {attr: value for attr, value in data.items() if attr in allowed}
            if not filtered:
                raise ValueError('No valid configuration items found in file')

            self.conf.apply(filtered)
            self.conf.emit()
            self.load()
            self.statusMessage.emit(QCoreApplication.translate('Settings', 'Configuration has been imported'), 5000)
        except Exception as e:
            logger.error('Import configuration file failed, %s', e, exc_info=True)

    def openFile(self):
        title = QCoreApplication.translate('Settings', 'Open Configuration File')
        path = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        filename, _ = QFileDialog.getOpenFileName(self, title, path, '(*.json)')
        self.importPath.setText(filename)

    def openDirectory(self):
        title = QCoreApplication.translate('Settings', 'Save Configuration File')
        path = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        filename, _ = QFileDialog.getSaveFileName(self, title, os.path.join(path, 'tafor.json'), '(*.json)')
        self.exportPath.setText(filename)
