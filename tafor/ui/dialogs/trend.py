from PyQt5.QtCore import QCoreApplication
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QLayout

from tafor.core.taf import TrendDraft
from tafor.ui.dialogs.base import BaseEditor
from tafor.ui.forms import TrendSegment
from tafor.ui.styles import mutedStyle


class TrendPresenter:
    def __init__(self, view, context, conf):
        self.view = view
        self.context = context
        self.conf = conf
        self.draft = TrendDraft(
            unit=conf.units.tafSpeed if conf else 'MPS',
            weathers=conf.weatherList if conf else (),
            intensityWeathers=conf.weatherWithIntensityList if conf else (),
        )

    def initialize(self):
        self.bindSignal()

    def bindSignal(self):
        self.view.closed.connect(self.clear)
        self.view.submitted.connect(self.commit)
        self.view.trend.contentChanged.connect(self.updateNextButton)
        self.view.trend.notified.connect(lambda message: self.view.showNotification(message))

    def hasAcceptableInput(self):
        return self.draft.isAcceptable()

    def updateNextButton(self):
        self.view.setNextEnabled(self.hasAcceptableInput())

    def commit(self):
        self.view.trend.collect()
        self.view.trend.validate()

        if self.hasAcceptableInput():
            self.view.finished.emit(self.compose())

    def compose(self):
        message = self.draft.compose()
        self.view.text = message.text
        return message

    def loadFromMetar(self):
        """Seed the form from the live METAR's trend group."""
        parser = self.context.notification.metar.parser()
        if parser is None or not parser.trends:
            return

        self.view.trend.load(self.draft.load(parser.trends[0].tokens))

    def clear(self):
        self.draft.clear()
        self.view.trend.populate()
        self.updateNextButton()


class TrendEditor(BaseEditor):

    editorName = 'trend'

    def __init__(self, parent=None, sender=None, conf=None, context=None):
        super().__init__(parent, sender, conf, context)
        self.presenter = TrendPresenter(self, context, conf)
        self.initUI(self.presenter.draft.state)
        self.presenter.initialize()
        self.setWindowTitle(QCoreApplication.translate('Editor', 'Encoding Trend Forecast'))

    def initUI(self, state):
        window = QWidget(self)
        layout = QVBoxLayout(window)
        layout.setSizeConstraint(QLayout.SetFixedSize)
        layout.setSpacing(18)
        self.trend = TrendSegment(state=state, conf=self.conf, context=self.context)
        layout.addWidget(self.trend)
        self.addBottomBox(layout)
        self.setLayout(layout)

        self.trend.metar.setStyleSheet(mutedStyle)

    def edit(self):
        self.presenter.loadFromMetar()
        self.show()

    def isPeriodActive(self):
        return self.trend.isPeriodActive()
