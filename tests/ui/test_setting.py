import os
import json
import datetime

import pytest

from PyQt5.QtGui import QValidator
from PyQt5.QtWidgets import QDialog, QMessageBox, QFileDialog

from tafor.core.config import createConfig
from tafor.core.states import SequenceService
from tafor.ui.dialogs import SettingDialog
from tafor.ui.dialogs.setting import AutoStart, WindowsAutoStart
from tafor.ui.workers import WorkerPool

from tests.mocks import MockConfig


class FakeAutoStart:

    supported = True

    def __init__(self, enabled=False):
        self.enabled = enabled
        self.calls = []

    def isEnabled(self):
        return self.enabled

    def setEnabled(self, enabled):
        self.enabled = enabled
        self.calls.append(enabled)


class FakeRegistrySettings:

    def __init__(self, store=None):
        self.store = dict(store or {})
        self.removed = []

    def contains(self, key):
        return key in self.store

    def setValue(self, key, value):
        self.store[key] = value

    def remove(self, key):
        self.removed.append(key)
        self.store.pop(key, None)


class TestSetting:

    @pytest.fixture
    def conf(self):
        # Fresh config: these tests mutate configuration values
        return createConfig(settings=MockConfig())

    @pytest.fixture
    def sequence(self, conf):
        return SequenceService(conf)

    @pytest.fixture
    def pool(self):
        """A pool whose manager is shut down with the test."""
        pool = WorkerPool()
        yield pool
        pool.cleanup()

    @pytest.fixture
    def setting(self, qtbot, conf, sequence, pool, monkeypatch):
        monkeypatch.setattr('tafor.ui.dialogs.setting.WindowsAutoStart', FakeAutoStart)
        dialog = SettingDialog(None, conf, sequence, pool)
        qtbot.addWidget(dialog)
        return dialog

    def test_bindings_reference_config_items(self, setting, conf):
        items = dict(conf)
        bindings = setting.bindings()

        assert set(bindings) <= set(items)
        assert all(control is not None for control in bindings.values())
        assert bindings['tafSpec'] is setting.tafSpecification
        assert bindings['rpc'] is setting.serviceGroup
        assert bindings['messageUrl'] is setting.messageURL
        assert bindings['layerUrl'] is setting.layerURL
        assert bindings['authToken'] is setting.token

    def test_every_editable_item_has_a_binding(self, setting, conf):
        unbound = {
            'sigmetEnabled', 'license', 'unit', 'codec',
            'remindSnoozeMinutes', 'fileSequenceNumber', 'sequenceDate',
        }

        assert set(dict(conf)) - set(setting.bindings()) == unbound

    def test_reset_channel_number(self, setting, conf):
        setting.channelSequenceNumber.setText('5')
        setting.resetNumberButton.click()

        assert setting.channelSequenceNumber.text() == '1'
        assert conf.channelSequenceNumber == 1

    def test_saving_settings_does_not_rewind_an_advanced_sequence(self, setting, conf):
        # The dialog loaded 1; a transmission settled while it was open and
        # advanced the runtime counter. Saving another setting must not put
        # the stale control value back.
        conf.set('channelSequenceNumber', 9)

        setting.save()

        assert conf.channelSequenceNumber == 9

    def test_an_explicitly_edited_sequence_is_saved(self, setting, conf, qtbot):
        setting.channelSequenceNumber.clear()
        qtbot.keyClicks(setting.channelSequenceNumber, '7')

        setting.save()

        assert conf.channelSequenceNumber == 7

    def test_showing_after_midnight_rolls_the_counters(
            self, qtbot, conf, frozen_time, time_machine):
        sequence = SequenceService(conf)
        dialog = SettingDialog(None, conf, sequence, WorkerPool())
        qtbot.addWidget(dialog)
        conf.set('channelSequenceNumber', 9)

        time_machine.move_to(frozen_time + datetime.timedelta(days=1))
        dialog.show()

        assert conf.channelSequenceNumber == 1
        assert dialog.channelSequenceNumber.text() == '1'

    def test_weather(self, setting):
        # The lists start pre-filled from config (load())
        weatherCount = setting.weatherList.count()
        intensityCount = setting.weatherWithIntensityList.count()

        setting.weather.setText('BR')
        setting.addWeather('weather')
        assert setting.weatherList.item(setting.weatherList.count() - 1).text() == 'BR'

        setting.weatherWithIntensity.setText('SHRA')
        setting.addWeather('weatherWithIntensity')
        assert setting.weatherWithIntensityList.item(setting.weatherWithIntensityList.count() - 1).text() == 'SHRA'

        setting.weatherList.setCurrentRow(setting.weatherList.count() - 1)
        setting.delWeather('weather')
        assert setting.weatherList.count() == weatherCount

        setting.weatherWithIntensityList.setCurrentRow(setting.weatherWithIntensityList.count() - 1)
        setting.delWeather('weatherWithIntensity')
        assert setting.weatherWithIntensityList.count() == intensityCount

    def test_weather_inputs_restrict_to_letters_and_normalize_on_add(self, setting):
        weatherValidator = setting.weather.validator()
        intensityValidator = setting.weatherWithIntensity.validator()

        assert weatherValidator.validate('fg', 2)[0] == QValidator.Acceptable
        assert weatherValidator.validate('BR BCFG', 7)[0] == QValidator.Acceptable
        assert weatherValidator.validate('BR ', 3)[0] == QValidator.Intermediate
        assert weatherValidator.validate('+RA', 3)[0] == QValidator.Invalid
        assert weatherValidator.validate('(FG', 3)[0] == QValidator.Invalid

        assert intensityValidator.validate('ra', 2)[0] == QValidator.Acceptable
        assert intensityValidator.validate('BR BCFG', 7)[0] == QValidator.Invalid
        assert intensityValidator.validate('-RA', 3)[0] == QValidator.Invalid
        assert intensityValidator.validate('[RA', 3)[0] == QValidator.Invalid

        weatherCount = setting.weatherList.count()
        intensityCount = setting.weatherWithIntensityList.count()

        setting.weather.setText(' +RA ')
        setting.addWeather('weather')
        assert setting.weatherList.count() == weatherCount

        setting.weather.setText(' br bcfg ')
        setting.addWeather('weather')
        assert setting.weatherList.count() == weatherCount + 1
        assert setting.weatherList.item(setting.weatherList.count() - 1).text() == 'BR BCFG'

        setting.weatherWithIntensity.setText('-RA')
        setting.addWeather('weatherWithIntensity')
        assert setting.weatherWithIntensityList.count() == intensityCount

        setting.weatherWithIntensity.setText(' shra ')
        setting.addWeather('weatherWithIntensity')
        assert setting.weatherWithIntensityList.count() == intensityCount + 1
        assert setting.weatherWithIntensityList.item(setting.weatherWithIntensityList.count() - 1).text() == 'SHRA'

    def test_save_and_import_reject_invalid_weather_lists(self, setting, conf, tmpdir, monkeypatch):
        warnings = []
        monkeypatch.setattr(QMessageBox, 'warning', lambda *args, **kwargs: warnings.append(args))
        originalWeather = list(conf.weatherList)

        setting.weatherList.addItem('+RA')
        assert setting.save() is False
        assert len(warnings) == 1
        assert conf.weatherList == originalWeather

        file = tmpdir.join('bad_weather.json')
        file.write(json.dumps({'weatherWithIntensityList': ['(RA']}))
        setting.importPath.setText(str(file))
        setting.importConf()
        assert conf.weatherWithIntensityList != ['(RA']

    def test_regenerate_auth_token(self, setting, conf, monkeypatch):
        monkeypatch.setattr(QMessageBox, 'information', lambda *args, **kwargs: QMessageBox.Yes)
        old = conf.authToken

        setting.regenerateAuthToken()

        assert conf.authToken != old
        assert setting.token.text() == conf.authToken

    def test_regenerate_auth_token_declined(self, setting, conf, monkeypatch):
        monkeypatch.setattr(QMessageBox, 'information', lambda *args, **kwargs: QMessageBox.No)
        old = conf.authToken

        setting.regenerateAuthToken()

        assert conf.authToken == old

    def test_export(self, setting, tmpdir):
        file = tmpdir.join('export.json')
        setting.exportPath.setText(str(file))

        setting.exportConf()

        data = json.loads(file.read())
        assert data['airport'] == 'YUSO'
        assert data['bulletinNumber'] == 'NT36'
        assert 'authToken' not in data
        assert 'channelSequenceNumber' not in data

    def test_import(self, setting, conf, tmpdir):
        file = tmpdir.join('import.json')
        file.write(json.dumps({'airport': 'YUDD', 'debugMode': 'true'}))
        setting.importPath.setText(str(file))

        setting.importConf()

        assert conf.airport == 'YUDD'
        assert setting.airport.text() == 'YUDD'
        assert conf.debugMode is True

    def test_numeric_and_combo_bindings_save_and_reject_invalid_values(self, setting, conf, monkeypatch):
        warnings = []
        monkeypatch.setattr(QMessageBox, 'warning', lambda *args, **kwargs: warnings.append(args))

        setting.channelSequenceLength.setCurrentText('3')
        setting.tafSpecification.setCurrentIndex(2)
        setting.baudrate.setText('115200')
        assert setting.save() is True
        assert conf.channelSequenceLength == 3
        assert conf.tafSpec == 2
        assert conf.baudrate == 115200
        assert warnings == []

        setting.baudrate.setText('')
        setting.maxSendAddress.setText('0')
        assert setting.save() is False
        assert len(warnings) == 1
        assert conf.baudrate == 115200
        assert conf.maxSendAddress == 21

    def test_list_settings_persist_as_json_via_save_and_import(self, setting, conf, tmpdir):
        setting.weather.setText('SQ')
        setting.addWeather('weather')
        assert setting.save() is True

        raw_weather = conf.manager.settings.value('Message/Weather')
        assert isinstance(raw_weather, str)
        assert 'SQ' in conf.weatherList

        file = tmpdir.join('lists.json')
        file.write(json.dumps({
            'weatherList': ['FG', 'HZ'],
            'firBoundary': [[0, 0], [1, 0], [1, 1], [0, 1]],
        }))
        setting.importPath.setText(str(file))
        setting.importConf()

        assert isinstance(conf.manager.settings.value('Message/Weather'), str)
        assert isinstance(conf.manager.settings.value('Layer/FIRBoundary'), str)
        assert conf.weatherList == ['FG', 'HZ']
        assert conf.firBoundary == [[0, 0], [1, 0], [1, 1], [0, 1]]

    def test_filedialog(self, setting, monkeypatch, tmpdir):
        export = tmpdir.join('export.json')
        monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args, **kwargs: (str(export), None))
        setting.exportBrowseButton.click()
        assert setting.exportPath.text() == str(export)

        imported = tmpdir.join('import.json')
        monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args, **kwargs: (str(imported), None))
        setting.importBrowseButton.click()
        assert setting.importPath.text() == str(imported)

    def test_load_save_roundtrip(self, setting, conf, monkeypatch):
        warnings = []
        monkeypatch.setattr(QMessageBox, 'warning', lambda *args, **kwargs: warnings.append(args))

        setting.load()
        setting.save()
        setting.copyAuthToken()
        setting.resetFtpLoginButton()

        assert not warnings
        assert conf.airport == 'YUSO'
        assert conf.bulletinNumber == 'NT36'

    def test_reopen_reloads_unsaved_controls(self, setting, conf, monkeypatch):
        # The dialog is constructed once and reused: reopening must show the
        # saved config, not the last uncommitted draft. Patch the instance
        # (not the QDialog class) to bypass the modal loop.
        modal = []
        monkeypatch.setattr(setting, 'exec', lambda: modal.append(1))
        conf.airport = 'YUDD'
        setting.airport.setText('ZZZZ')

        setting.reopen()

        assert modal == [1]
        assert setting.airport.text() == 'YUDD'

    def test_non_windows_disables_run_on_start_without_registry(
            self, qtbot, conf, sequence, pool, monkeypatch):
        def failQSettings(*args, **kwargs):
            raise AssertionError('QSettings should not be created on non-Windows platforms')

        monkeypatch.setattr('tafor.ui.dialogs.setting.sys.platform', 'linux')
        monkeypatch.setattr('tafor.ui.dialogs.setting.QSettings', failQSettings)

        dialog = SettingDialog(None, conf, sequence, pool)
        qtbot.addWidget(dialog)

        assert type(dialog.autoStart) is AutoStart
        assert not dialog.runOnStart.isEnabled()
        assert not dialog.runOnStart.isChecked()

        dialog.airport.setText('YUDD')
        dialog.save()
        assert conf.airport == 'YUDD'

        dialog.load()
        assert not dialog.runOnStart.isChecked()

    def test_windows_syncs_auto_start_with_dialog(
            self, qtbot, conf, sequence, pool, monkeypatch):
        autoStart = FakeAutoStart(enabled=True)
        monkeypatch.setattr('tafor.ui.dialogs.setting.sys.platform', 'win32')
        monkeypatch.setattr('tafor.ui.dialogs.setting.WindowsAutoStart', lambda: autoStart)

        dialog = SettingDialog(None, conf, sequence, pool)
        qtbot.addWidget(dialog)

        assert dialog.runOnStart.isEnabled()
        assert dialog.runOnStart.isChecked()

        dialog.runOnStart.setChecked(False)
        dialog.save()
        assert autoStart.calls == [False]
        assert not autoStart.isEnabled()

        dialog.runOnStart.setChecked(True)
        dialog.save()
        assert autoStart.calls == [False, True]
        assert autoStart.isEnabled()

    def test_windows_auto_start_reads_writes_and_quotes_commands(self, monkeypatch):
        registry = FakeRegistrySettings({'Tafor': '"C:/old.exe"'})
        adapter = WindowsAutoStart(settings=registry)
        assert adapter.supported
        assert adapter.isEnabled()

        adapter.setEnabled(False)
        assert registry.removed == ['Tafor']
        assert not adapter.isEnabled()

        monkeypatch.setattr('tafor.ui.dialogs.setting.sys.executable', 'C:/Program Files/Tafor/tafor.exe')
        monkeypatch.setattr('tafor.ui.dialogs.setting.sys.frozen', True, raising=False)
        adapter.setEnabled(True)
        assert registry.store['Tafor'] == '"C:/Program Files/Tafor/tafor.exe"'

        monkeypatch.delattr('tafor.ui.dialogs.setting.sys.frozen', raising=False)
        monkeypatch.setattr('tafor.ui.dialogs.setting.sys.executable', 'C:/Python 311/python.exe')
        monkeypatch.setattr('tafor.ui.dialogs.setting.sys.argv', ['main.py'])
        adapter.setEnabled(True)
        assert registry.store['Tafor'] == '"C:/Python 311/python.exe" "{}"'.format(os.path.abspath('main.py'))

    def test_saving_only_volume_after_sequence_advance_does_not_emit_reload(self, setting, conf):
        reloaded = []
        conf.reloadRequired.connect(lambda: reloaded.append(True))

        conf.set('channelSequenceNumber', 2)
        conf.set('fileSequenceNumber', 2)
        setting.alarmVolume.setValue(45)

        assert setting.save() is True
        assert conf.alarmVolume == 45
        assert reloaded == []

    def test_save_is_atomic_when_validation_fails(self, setting, conf, qtbot, monkeypatch):
        reloaded = []
        restarted = []
        warnings = []
        conf.reloadRequired.connect(lambda: reloaded.append(True))
        conf.restartRequired.connect(lambda: restarted.append(True))
        monkeypatch.setattr(QMessageBox, 'warning', lambda *args, **kwargs: warnings.append(args))

        autoStart = FakeAutoStart(enabled=False)
        monkeypatch.setattr(setting, 'autoStart', autoStart)

        setting.airport.setText('ZJHK')
        setting.channel.setText('ZJSA')
        setting.baudrate.setText('4800')
        setting.runOnStart.setChecked(True)
        setting.channelSequenceNumber.clear()
        qtbot.keyClicks(setting.channelSequenceNumber, '7')
        setting.firBoundary.setPlainText('not json at all')

        assert setting.save() is False
        assert len(warnings) == 1
        assert conf.airport == 'YUSO'
        assert conf.channel == 'YMC'
        assert conf.baudrate == 2400
        assert conf.channelSequenceNumber == 1
        assert autoStart.calls == []
        assert setting.channelSequenceNumber.isModified() is True
        assert reloaded == []
        assert restarted == []

    def test_accept_keeps_dialog_open_when_validation_fails(self, setting, conf, monkeypatch):
        warnings = []
        monkeypatch.setattr(QMessageBox, 'warning', lambda *args, **kwargs: warnings.append(args))

        setting.airport.setText('ZJHK')
        setting.firBoundary.setPlainText('not json at all')

        setting.accept()
        assert len(warnings) == 1
        assert setting.result() != QDialog.Accepted
        assert conf.airport == 'YUSO'

        setting.firBoundary.setPlainText('[[0, 0], [1, 0], [1, 1], [0, 1]]')
        setting.accept()
        assert setting.result() == QDialog.Accepted
        assert conf.airport == 'ZJHK'

    def test_fresh_install_without_fir_boundary_can_save_settings(self, qtbot, pool, monkeypatch):
        warnings = []
        monkeypatch.setattr(QMessageBox, 'warning', lambda *args, **kwargs: warnings.append(args))
        monkeypatch.setattr('tafor.ui.dialogs.setting.WindowsAutoStart', FakeAutoStart)

        settings = MockConfig()
        settings.config.clear()
        freshConf = createConfig(settings=settings)
        dialog = SettingDialog(None, freshConf, SequenceService(freshConf), pool)
        qtbot.addWidget(dialog)

        dialog.airport.setText('ZJHK')
        assert dialog.save() is True
        assert warnings == []
        assert freshConf.airport == 'ZJHK'

    def test_import_is_atomic_when_validation_fails(self, setting, conf, tmpdir):
        reloaded = []
        restarted = []
        messages = []
        conf.reloadRequired.connect(lambda: reloaded.append(True))
        conf.restartRequired.connect(lambda: restarted.append(True))
        setting.statusMessage.connect(lambda text, timeout: messages.append(text))

        file = tmpdir.join('bad_import.json')
        file.write(json.dumps({
            'airport': 'ZJHK',
            'firBoundary': 'not json at all',
        }))
        setting.importPath.setText(str(file))

        setting.importConf()

        assert messages == []
        assert conf.airport == 'YUSO'
        assert setting.airport.text() == 'YUSO'
        conf.emit()
        assert reloaded == []
        assert restarted == []

    def test_import_filters_disallowed_keys_and_ignores_bad_input(self, setting, conf, tmpdir):
        messages = []
        setting.statusMessage.connect(lambda text, timeout: messages.append(text))

        # Disallowed runtime / license fields are ignored when mixed with valid settings
        file = tmpdir.join('mixed.json')
        file.write(json.dumps({
            'airport': 'ZJHK',
            'license': 'hijacked',
            'sigmetEnabled': False,
            'fileSequenceNumber': 999,
            'sequenceDate': '1999-01-01',
            'authToken': 'hijacked-token',
            'channelSequenceNumber': 999,
            'unknownKey': 'ignored',
        }))
        setting.importPath.setText(str(file))
        setting.importConf()

        assert len(messages) == 1
        assert conf.airport == 'ZJHK'
        assert conf.license != 'hijacked'
        assert conf.sigmetEnabled is True
        assert conf.fileSequenceNumber == 1
        assert conf.authToken != 'hijacked-token'
        assert conf.channelSequenceNumber == 1

        # Non-dict JSON, disallowed-only JSON, missing file, and empty path do not apply or emit status
        list_file = tmpdir.join('list.json')
        list_file.write(json.dumps(['not', 'a', 'dict']))
        only_bad = tmpdir.join('only_bad.json')
        only_bad.write(json.dumps({'license': 'x', 'authToken': 'y'}))

        for path in ('', str(list_file), str(only_bad), str(tmpdir.join('missing.json'))):
            setting.importPath.setText(path)
            setting.importConf()

        assert len(messages) == 1
        assert conf.airport == 'ZJHK'

    def test_export_ignores_empty_or_unwritable_path(self, setting, tmpdir):
        messages = []
        setting.statusMessage.connect(lambda text, timeout: messages.append(text))

        setting.exportPath.setText('')
        setting.exportConf()

        setting.exportPath.setText(str(tmpdir))
        setting.exportConf()

        assert messages == []


class TestSettingWorkers:
    """The FTP test borrows a pool instead of the shared thread manager."""

    class RecordingPool:

        def __init__(self):
            self.created = []

        def create(self, workerClass, *args, **kwargs):
            self.created.append((workerClass, args, kwargs))
            return InertWorker(), InertThread()

    @pytest.fixture
    def conf(self):
        return createConfig(settings=MockConfig())

    def build(self, qtbot, conf, workers):
        dialog = SettingDialog(None, conf, SequenceService(conf), workers)
        qtbot.addWidget(dialog)
        return dialog

    def test_the_dialog_uses_the_injected_pool(self, qtbot, conf):
        pool = self.RecordingPool()
        dialog = self.build(qtbot, conf, pool)

        dialog.testFtpLogin()

        assert len(pool.created) == 1
        workerClass, args, kwargs = pool.created[0]
        assert workerClass.__name__ == 'FtpTestWorker'

    def test_the_login_button_is_disabled_while_the_test_runs(self, qtbot, conf):
        dialog = self.build(qtbot, conf, self.RecordingPool())

        dialog.testFtpLogin()

        assert not dialog.testLoginButton.isEnabled()

    def test_the_pool_is_not_optional(self, qtbot, conf):
        # a dialog that quietly built its own pool would leave a manager
        # nobody ever cleans up, so omitting it has to fail loudly
        with pytest.raises(TypeError):
            SettingDialog(None, conf, SequenceService(conf))

    def test_volume_slider_emits_preview_without_firing_on_load(self, qtbot, conf):
        dialog = self.build(qtbot, conf, self.RecordingPool())
        previews = []
        dialog.volumePreviewRequested.connect(lambda name, value: previews.append((name, value)))

        dialog.load()
        assert previews == []

        dialog.tafVolume.setValue(42)
        assert previews == [('taf', 42)]


class InertWorker:

    def __init__(self, *args, **kwargs):
        self.done = FakeSignal()


class InertThread:

    def __init__(self):
        self.started = 0

    def start(self):
        self.started += 1


class FakeSignal:

    def __init__(self):
        self.targets = []

    def connect(self, target):
        self.targets.append(target)

if __name__ == '__main__':
    pytest.main()
