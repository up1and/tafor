import datetime

from PyQt5.QtGui import QIcon, QRegExpValidator
from PyQt5.QtCore import Qt, QRegExp, QCoreApplication, QTimer, pyqtSignal
from PyQt5.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QToolButton, QVBoxLayout, QWidget

from tafor.core.parsers.base import Pattern
from tafor.core.taf import TafFormValidator, TrendFormValidator
from tafor.core.utils.time import utcnow
from tafor.core.utils.common import iconPath
from tafor.ui.fonts import fixedFont
from tafor.ui.forms.base import (
    coloredText,
    setChecked,
    setComboText,
    setLineText,
    setupFont,
)
from tafor.ui.qt import Ui_taf_group, Ui_taf_primary, Ui_trend


def translateError(code, **kwargs):
    # The table is built per call on purpose: installTranslations() runs in
    # main(), after this module is imported, so a module-level dict would freeze
    # the untranslated strings.
    messages = {
        TafFormValidator.WEATHER_CONFLICT: QCoreApplication.translate(
            'Editor', 'Weather phenomena conflict'),
        TafFormValidator.GUST_SPEED_INSUFFICIENT: QCoreApplication.translate(
            'Editor', 'Gust speed must be greater than wind speed by at least 5'),
        TafFormValidator.CLOUD_HEIGHT_CONFLICT: QCoreApplication.translate(
            'Editor', 'Cloud cover with different oktas should not at the same height'),
        TafFormValidator.CLOUD_OKTAS_EXCEED: QCoreApplication.translate(
            'Editor', 'Cloud cover cannot be more than 8 oktas at the same height'),
        TafFormValidator.CLOUD_ABOVE_OVC: QCoreApplication.translate(
            'Editor', 'No clouds should above overcast clouds'),
        TafFormValidator.GROUP_PERIOD_EXCEED: QCoreApplication.translate(
            'Editor', 'Change group time more than {span} hours').format(span=kwargs.get('span', '')),
        TafFormValidator.GROUP_START_INVALID: QCoreApplication.translate(
            'Editor', 'Start time of change group is not correct'),
        TafFormValidator.GROUP_END_INVALID: QCoreApplication.translate(
            'Editor', 'End time of change group is not correct'),
        TafFormValidator.GROUP_OVERLAP: QCoreApplication.translate(
            'Editor', 'Change group time is overlap'),
        TafFormValidator.FM_TIME_INVALID: QCoreApplication.translate(
            'Editor', 'Time of change group is not correct'),
        TafFormValidator.TEMP_TIME_INVALID: QCoreApplication.translate(
            'Editor', 'The time of temperature is not correct'),
        TafFormValidator.TEMP_MAX_LESS_MIN: QCoreApplication.translate(
            'Editor', 'The maximum temperature needs to be greater than the minimum temperature'),
        TafFormValidator.TEMP_MIN_GREATER_MAX: QCoreApplication.translate(
            'Editor', 'The minimum temperature needs to be less than the maximum temperature'),
        TrendFormValidator.TREND_TIME_INVALID: QCoreApplication.translate(
            'Editor', 'Trend valid time is not correct'),
    }
    return messages.get(code, code)


class BaseSegment(QWidget):

    def __init__(self, name=None, pipeline=None, conf=None, context=None):
        super().__init__()
        if pipeline is None:
            raise ValueError('pipeline is required')
        self.patterns = Pattern()
        self.conf = conf
        self.context = context
        self.indicator = name
        self.pipeline = pipeline

    @property
    def state(self):
        return self.pipeline.state

    def bindings(self):
        return [
            (self.wind, 'wind'),
            (self.gust, 'gust'),
            (self.vis, 'visibility'),
            (self.weather, 'weather'),
            (self.weatherWithIntensity, 'weatherWithIntensity'),
            (self.cloud1, 'cloud1'),
            (self.cloud2, 'cloud2'),
            (self.cloud3, 'cloud3'),
            (self.cb, 'cb'),
        ]

    def toggles(self):
        if not hasattr(self, 'cavok'):
            return []
        return [
            (self.cavok, lambda checked: {'isCavok': checked}),
            (self.nsc, lambda checked: {'isNsc': checked}),
        ]

    def editText(self, field, line, text):
        upper = text.upper()
        if upper != text:
            setLineText(line, upper)
        self.pipeline.edit({field: upper})

    def finishText(self, field, line):
        if not line.isEnabled():
            return
        self.editText(field, line, line.text())
        self.pipeline.validate(field)

    def bindSignal(self):
        self.pipeline.updated.connect(lambda *_: self.populate(self.state))

        for widget, field in self.bindings():
            if isinstance(widget, QComboBox):
                line = widget.lineEdit()
                line.textEdited.connect(lambda text, f=field, w=line: self.editText(f, w, text))
                widget.activated[str].connect(lambda text, f=field, w=line: self.editText(f, w, text))
            else:
                widget.textEdited.connect(lambda text, f=field, w=widget: self.editText(f, w, text))

        for toggle, makePatch in self.toggles():
            toggle.clicked.connect(lambda checked, fn=makePatch: self.pipeline.edit(fn(checked)))

        self.gust.editingFinished.connect(lambda: self.finishText('gust', self.gust))
        self.weather.lineEdit().editingFinished.connect(
            lambda: self.finishText('weather', self.weather.lineEdit())
        )
        self.weatherWithIntensity.lineEdit().editingFinished.connect(
            lambda: self.finishText('weatherWithIntensity', self.weatherWithIntensity.lineEdit())
        )
        for field, line in (
            ('cloud1', self.cloud1),
            ('cloud2', self.cloud2),
            ('cloud3', self.cloud3),
            ('cb', self.cb),
        ):
            line.editingFinished.connect(lambda f=field, w=line: self.finishText(f, w))

    def populate(self, state=None, active=True):
        """Render ``state`` (or current state when omitted) back into the widgets."""
        if state is None:
            state = self.state

        hasCavok = hasattr(self, 'cavok')
        cavok = bool(state.isCavok) if hasCavok else False
        nsc = bool(state.isNsc) if hasCavok else False
        calm = state.wind == '00000'
        nsw = state.weather.upper() == 'NSW'
        vv = state.cloud1.upper().startswith('V')
        cloudsActive = active and not cavok and not nsc

        setLineText(self.wind, state.wind)
        setLineText(self.gust, state.gust)
        setLineText(self.vis, state.visibility)
        setComboText(self.weather, state.weather)
        setComboText(self.weatherWithIntensity, state.weatherWithIntensity)
        setLineText(self.cloud1, state.cloud1)
        setLineText(self.cloud2, state.cloud2)
        setLineText(self.cloud3, state.cloud3)
        setLineText(self.cb, state.cb)

        if hasCavok:
            setChecked(self.cavok, cavok)
            setChecked(self.nsc, nsc)
            self.cavok.setEnabled(active)
            self.nsc.setEnabled(active)

        self.wind.setEnabled(active)
        self.gust.setEnabled(active and not calm)
        self.vis.setEnabled(active and not cavok)
        self.weather.setEnabled(active and not cavok)
        self.weatherWithIntensity.setEnabled(active and not cavok and not nsw)
        self.cloud1.setEnabled(cloudsActive)
        self.cloud2.setEnabled(cloudsActive and not vv)
        self.cloud3.setEnabled(cloudsActive and not vv)
        self.cb.setEnabled(cloudsActive and not vv)

        label = (
            QCoreApplication.translate('Editor', 'Vertical Visibility')
            if vv
            else QCoreApplication.translate('Editor', 'Cloud')
        )
        if self.cloud1Label.text() != label:
            self.cloud1Label.setText(label)

        for widget, _ in BaseSegment.bindings(self):
            coloredText(widget)

    def setupPeriodPlaceholder(self):
        raise NotImplementedError

    def setupValidator(self):
        wind = QRegExpValidator(QRegExp(self.patterns.wind, Qt.CaseInsensitive))
        self.wind.setValidator(wind)

        gust = QRegExpValidator(QRegExp(self.patterns.gust, Qt.CaseInsensitive))
        self.gust.setValidator(gust)

        vis = QRegExpValidator(QRegExp(self.patterns.vis))
        self.vis.setValidator(vis)

        cloud = QRegExpValidator(QRegExp(self.patterns.cloud, Qt.CaseInsensitive))
        vvCloud = QRegExpValidator(QRegExp(r'({})|({})'.format(self.patterns.cloud, self.patterns.vv), Qt.CaseInsensitive))
        self.cloud1.setValidator(vvCloud)
        self.cloud2.setValidator(cloud)
        self.cloud3.setValidator(cloud)
        self.cb.setValidator(cloud)

        weathers = self.conf.weatherList
        if self.indicator == 'PRIMARY':
            weathers = [w for w in weathers if w != 'NSW']
        self.weather.addItems([''] + weathers)
        weather = QRegExpValidator(QRegExp(r'{}'.format('|'.join(weathers)), Qt.CaseInsensitive))
        self.weather.setValidator(weather)

        weathers = self.conf.weatherWithIntensityList
        intensityWeathers = ['']
        if weathers:
            for w in weathers:
                intensityWeathers.append('-{}'.format(w))
            for w in weathers:
                intensityWeathers.append(w)
            for w in weathers:
                intensityWeathers.append('+{}'.format(w))
        self.weatherWithIntensity.addItems(intensityWeathers)
        intensityWeather = QRegExpValidator(QRegExp(r'[-+]?({})'.format('|'.join(weathers)), Qt.CaseInsensitive))
        self.weatherWithIntensity.setValidator(intensityWeather)

    def validate(self):
        self.pipeline.validate()

    def message(self):
        return self.state.composeMessage()

    def hasAcceptableInput(self):
        return self.state.isAcceptable()

    def clear(self):
        """Empty the state, then render that emptiness."""
        self.state.clear()
        self.pipeline.sync(source='clear', derive=False, changed=True)


class TemperatureGroup(QWidget):
    """One temperature group: a value, the time it happened at, and the rules
    that tie them to the rest of the report.

    The pipeline is injected from the document draft -- this class knows neither
    the primary segment nor the editor.
    """

    def __init__(self, pipeline, canSwitch=False, parent=None):
        super().__init__(parent)
        if pipeline is None:
            raise ValueError('pipeline is required')
        self.pipeline = pipeline
        self.canSwitch = canSwitch
        self.patterns = Pattern()

        self.setupUi()
        self.setupValidator()
        self.bindSignal()
        self.populate(self.state)

    @property
    def state(self):
        return self.pipeline.state

    def setupUi(self):
        layout = QVBoxLayout()
        labelLayout = QHBoxLayout()
        lineLayout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.temp = QLineEdit()
        self.tempTime = QLineEdit()
        lineLayout.addWidget(self.temp)
        lineLayout.addWidget(self.tempTime)

        self.label = QLabel()
        self.switchButton = QToolButton()
        self.switchButton.setAutoRaise(True)
        labelLayout.addWidget(self.label)
        labelLayout.addWidget(self.switchButton)
        self.setLabel()

        if not self.canSwitch:
            self.switchButton.hide()

        layout.addLayout(labelLayout)
        layout.addLayout(lineLayout)
        self.setLayout(layout)
        self.setMaximumWidth(77)

    def editText(self, field, line, text):
        upper = text.upper()
        if upper != text:
            setLineText(line, upper)
        self.pipeline.edit({field: upper})

    def finishText(self, field, line):
        self.editText(field, line, line.text())
        self.pipeline.validate(field)

    def bindSignal(self):
        self.pipeline.updated.connect(lambda *_: self.populate(self.state))

        if self.canSwitch:
            self.switchButton.clicked.connect(self.switchMode)

        for line, field in ((self.temp, 'value'), (self.tempTime, 'time')):
            line.textEdited.connect(lambda text, f=field, w=line: self.editText(f, w, text))
            line.editingFinished.connect(lambda f=field, w=line: self.finishText(f, w))

    def setupValidator(self):
        temperature = QRegExpValidator(QRegExp(self.patterns.temperature, Qt.CaseInsensitive))
        self.temp.setValidator(temperature)

        dayHour = QRegExpValidator(QRegExp(self.patterns.dayHour))
        self.tempTime.setValidator(dayHour)

    def setLabel(self, mode=None):
        if mode is None:
            mode = self.state.mode
        if mode == 'max':
            text = QCoreApplication.translate('Editor', 'Max Temperature')
            icon = 'warm'
        else:
            text = QCoreApplication.translate('Editor', 'Min Temperature')
            icon = 'cold'

        if self.label.text() != text:
            self.label.setText(text)
            self.switchButton.setIcon(QIcon(iconPath('{}.png'.format(icon))))

    def validate(self):
        self.pipeline.validate()

    def switchMode(self):
        mode = 'min' if self.state.mode == 'max' else 'max'
        self.pipeline.edit({'mode': mode})
        self.pipeline.validate('value')
        self.pipeline.validate('time')

    def widgets(self):
        if self.canSwitch:
            return [self.switchButton, self.temp, self.tempTime]

        return [self.temp, self.tempTime]

    def populate(self, state=None):
        """Render ``state`` (or current state when omitted) back into the widgets."""
        if state is None:
            state = self.state

        self.setLabel(state.mode)
        setLineText(self.temp, state.value)
        setLineText(self.tempTime, state.time)
        coloredText(self.temp)
        coloredText(self.tempTime)

    def clear(self):
        """Empty the state, then populate it again."""
        self.state.clear()
        self.pipeline.sync(source='clear', derive=False, changed=True)


class TafPrimarySegment(BaseSegment, Ui_taf_primary.Ui_Editor):

    modifierChanged = pyqtSignal(object)
    periodShiftRequested = pyqtSignal(str)

    def __init__(self, name='PRIMARY', pipeline=None, temperaturePipelines=(), conf=None, context=None):
        super().__init__(name, pipeline=pipeline, conf=conf, context=context)
        self.setupUi(self)

        self.setupValidator()
        self.period.setEnabled(False)

        self.groupCheckboxs = [
            self.fmCheckbox,
            self.becmg1Checkbox, self.becmg2Checkbox, self.becmg3Checkbox,
            self.tempo1Checkbox, self.tempo2Checkbox, self.tempo3Checkbox,
        ]

        # Temperature states live on self.state.temperatures (created by TafDraft);
        # this list is only for layout, tab order and populating/clearing.
        self.tmax = TemperatureGroup(temperaturePipelines[0], parent=self)
        self.tmin = TemperatureGroup(temperaturePipelines[1], parent=self)
        self.temperatureLayout.addWidget(self.tmax)
        self.temperatureLayout.addWidget(self.tmin)
        self.temperatures = [self.tmax, self.tmin]

        if len(temperaturePipelines) > 2:
            self.temp = TemperatureGroup(temperaturePipelines[2], canSwitch=True, parent=self)
            self.temperatureLayout.addWidget(self.temp)
            self.temperatures.append(self.temp)
            self.becmg3Checkbox.setStyleSheet('QCheckBox {margin-top: 4px;}')
            self.tempo3Checkbox.setStyleSheet('QCheckBox {margin-top: 4px;}')

        self.prevButton.setIcon(QIcon(iconPath('back.png')))
        self.resetButton.setIcon(QIcon(iconPath('reset.png')))

        setupFont(self)
        self.bindSignal()
        self.initMessageSpec()
        self.setOrder()
        self.populate(self.state)

    @property
    def modifier(self):
        """The modifier the radios are on: None, 'AMD', 'COR' or 'CNL'.

        The four radios share one exclusive group, so at most one is on. NORMAL is
        absent from the mapping on purpose -- it is not a marker but the lack of
        one, so it comes out as None, the same value the state spells it with.
        """
        for radio, modifier in ((self.cor, 'COR'), (self.amd, 'AMD'), (self.cnl, 'CNL')):
            if radio.isChecked():
                return modifier

    def populate(self, state=None):
        """Draw the whole header from the draft or render ``state`` into widgets."""
        if state is None:
            state = self.state
            for t in self.temperatures:
                t.populate()

        super().populate(state)
        modifier = state.modifier
        self.setSequenceValidator(modifier)
        self.setGroupCheckboxes(modifier != 'CNL')
        setLineText(self.date, state.date)
        setLineText(self.period, state.period)
        setLineText(self.sequence, state.sequence)
        radios = {'AMD': self.amd, 'COR': self.cor, 'CNL': self.cnl}
        setChecked(radios.get(modifier, self.normal), True)
        coloredText(self.date)
        coloredText(self.sequence)

    def setOrder(self):
        orders = [self.nsc]
        for t in self.temperatures:
            orders += t.widgets()

        for p, n in zip(orders, orders[1:]):
            self.setTabOrder(p, n)

    def setupValidator(self):
        super().setupValidator()

        date = QRegExpValidator(QRegExp(self.patterns.date))
        self.date.setValidator(date)

    def bindings(self):
        return super().bindings() + [
            (self.date, 'date'),
            (self.sequence, 'sequence'),
        ]

    def bindSignal(self):
        super().bindSignal()

        self.normal.clicked.connect(lambda: self.modifierChanged.emit(self.modifier))
        self.cor.clicked.connect(lambda: self.modifierChanged.emit(self.modifier))
        self.amd.clicked.connect(lambda: self.modifierChanged.emit(self.modifier))
        self.cnl.clicked.connect(lambda: self.modifierChanged.emit(self.modifier))
        self.prevButton.clicked.connect(lambda: self.requestPeriodShift('prev'))
        self.resetButton.clicked.connect(lambda: self.requestPeriodShift('current'))

        # Parented to the widget: an unparented timer is not in the widget tree,
        # and only runs while the segment is visible.
        self.timer = QTimer(self)
        self.timer.setInterval(1 * 1000)
        self.timer.timeout.connect(self.setDate)

    def validate(self):
        super().validate()
        for t in self.temperatures:
            t.validate()

    def initMessageSpec(self):
        if self.context.taf.spec.designator == 'FT':
            self.tempo3Checkbox.show()
        else:
            self.tempo3Checkbox.hide()
            self.tempo3Checkbox.setChecked(False)

    def setSequenceValidator(self, modifier):
        """The sequence field's part of the change: enabled for a marked report,
        with the validator that matches the marker."""
        if modifier is None:
            self.sequence.setEnabled(False)
            return

        pattern = self.patterns.ccc if modifier == 'COR' else self.patterns.aaa
        validator = self.sequence.validator()
        if validator is None or validator.regExp().pattern() != pattern:
            self.sequence.setValidator(QRegExpValidator(QRegExp(pattern, Qt.CaseInsensitive)))
        self.sequence.setEnabled(True)

    def setGroupCheckboxes(self, enabled):
        """A cancellation carries no change groups; every other report may."""
        for checkbox in self.groupCheckboxs:
            checkbox.setEnabled(enabled)

    def requestPeriodShift(self, action):
        if action == 'prev':
            title = QCoreApplication.translate('Editor', 'Tips')
            text = QCoreApplication.translate('Editor', 'Do you want to change the message valid period to previous?')
            ret = QMessageBox.question(self, title, text)
            if ret != QMessageBox.Yes:
                return

        self.periodShiftRequested.emit(action)

    def setDate(self):
        time = utcnow()
        self.pipeline.edit({'date': time.strftime('%d%H%M')}, source='clock')

    def showEvent(self, event):
        super().showEvent(event)
        self.setDate()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event):
        self.timer.stop()
        super().closeEvent(event)

    def isCancelMode(self):
        return self.modifier == 'CNL'


class TafGroupSegment(BaseSegment, Ui_taf_group.Ui_Editor):
    """A change group: its own weather fields, and a period that only makes
    sense against the primary report's validity window.

    `primary` is the primary report's *state*, not its widget: the period
    placeholder reads the base day from it.
    """

    def __init__(self, name='TEMPO', pipeline=None, conf=None, context=None, primary=None):
        super().__init__(name, pipeline=pipeline, conf=conf, context=context)
        self.primary = primary
        self.setupUi(self)
        self.name.setText(name)
        setupFont(self)
        self.name.setFont(fixedFont())
        self.setupValidator()
        self.bindSignal()
        self.populate(self.state)

    def bindings(self):
        return super().bindings() + [(self.period, 'period')]

    def populate(self, state=None):
        if state is None:
            state = self.state

        super().populate(state)
        setLineText(self.period, state.period)
        coloredText(self.period)

    def bindSignal(self):
        super().bindSignal()
        self.period.editingFinished.connect(lambda: self.finishText('period', self.period))

    def setupValidator(self):
        super().setupValidator()
        period = QRegExpValidator(QRegExp(self.patterns.period))
        self.period.setValidator(period)

    def setupPeriodPlaceholder(self):
        if self.primary.durations is None:
            self.period.setPlaceholderText('')
            return

        time = self.primary.durations[0]
        self.period.setPlaceholderText('{:02d}'.format(time.day))

    def showEvent(self, event):
        super().showEvent(event)
        self.setupPeriodPlaceholder()


class TafFmSegment(TafGroupSegment):

    def __init__(self, name='FM', pipeline=None, conf=None, context=None, primary=None):
        super().__init__(name, pipeline=pipeline, conf=conf, context=context, primary=primary)

    def setupValidator(self):
        super().setupValidator()
        period = QRegExpValidator(QRegExp(self.patterns.fmPeriod))
        self.period.setValidator(period)


class TafBecmgSegment(TafGroupSegment):

    def __init__(self, name='BECMG', pipeline=None, conf=None, context=None, primary=None):
        super().__init__(name, pipeline=pipeline, conf=conf, context=context, primary=primary)


class TafTempoSegment(TafGroupSegment):

    def __init__(self, name='TEMPO', pipeline=None, conf=None, context=None, primary=None):
        super().__init__(name, pipeline=pipeline, conf=conf, context=context, primary=primary)
        self.cavok.hide()
        self.nsc.hide()


class TrendSegment(BaseSegment, Ui_trend.Ui_Editor):

    def __init__(self, name='TREND', pipeline=None, conf=None, context=None):
        super().__init__(name, pipeline=pipeline, conf=conf, context=context)
        self.setupUi(self)
        setupFont(self)
        font = fixedFont()
        self.becmg.setFont(font)
        self.tempo.setFont(font)
        self.setupValidator()
        self.bindSignal()
        self.populate(self.state)

    def bindings(self):
        return super().bindings() + [(self.period, 'period')]

    def toggles(self):
        return super().toggles() + [
            (self.nosig, lambda checked: {'isNosig': checked}),
            (self.becmg, lambda _: {'indicator': 'BECMG'}),
            (self.tempo, lambda _: {'indicator': 'TEMPO'}),
            (self.at, lambda checked: {'atChecked': checked}),
            (self.fm, lambda checked: {'fmChecked': checked}),
            (self.tl, lambda checked: {'tlChecked': checked}),
        ]

    def bindSignal(self):
        super().bindSignal()
        self.period.editingFinished.connect(lambda: self.finishText('period', self.period))

    def setupValidator(self):
        super().setupValidator()
        self.setPeriodValidator(False)

    def setPeriodValidator(self, isRange):
        pattern = self.patterns.trendFmTlPeriod if isRange else self.patterns.trendPeriod
        validator = self.period.validator()
        if validator is None or validator.regExp().pattern() != pattern:
            self.period.setValidator(QRegExpValidator(QRegExp(pattern)))

    def setupPeriodPlaceholder(self):
        time = utcnow() + datetime.timedelta(hours=1)
        self.period.setPlaceholderText('{:02d}'.format(time.hour))

    def populate(self, state=None):
        if state is None:
            state = self.state

        isNosig = bool(state.isNosig)
        active = not isNosig
        super().populate(state, active=active)

        indicator = state.indicator
        atChecked = bool(state.atChecked)
        fmChecked = bool(state.fmChecked)
        tlChecked = bool(state.tlChecked)
        period = state.period

        setChecked(self.nosig, isNosig)
        setChecked(self.becmg, indicator == 'BECMG')
        setChecked(self.tempo, indicator != 'BECMG')
        setChecked(self.at, atChecked)
        setChecked(self.fm, fmChecked)
        setChecked(self.tl, tlChecked)

        self.typeGroup.setEnabled(active)
        self.prefixGroup.setEnabled(active)
        self.at.setEnabled(active and indicator != 'TEMPO')

        self.setPeriodValidator(fmChecked and tlChecked)
        setLineText(self.period, period)

        periodActive = active and (atChecked or fmChecked or tlChecked)
        self.period.setEnabled(periodActive)
        if periodActive:
            if not self.period.placeholderText():
                self.setupPeriodPlaceholder()
        elif self.period.placeholderText():
            self.period.setPlaceholderText('')

        coloredText(self.period)

    def isPeriodActive(self):
        return (not self.state.isNosig) and any((self.state.atChecked, self.state.fmChecked, self.state.tlChecked))
