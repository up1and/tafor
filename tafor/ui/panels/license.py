"""The license key dialog.

It owns the license entry, verification, removal and configuration updates.
"""

from PyQt5.QtCore import QCoreApplication, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QSizePolicy,
    QVBoxLayout,
)


class LicenseEditor(QDialog):
    """Self-contained license key dialog: normalises, verifies, and persists the
    license key, emitting ``changed`` whenever registration state updates."""

    changed = pyqtSignal()

    def __init__(self, parent=None, conf=None, context=None):
        super().__init__(parent)
        self.conf = conf
        self.context = context
        self.setupUi()

    def setupUi(self):
        self.setWindowTitle(QCoreApplication.translate('MainWindow', 'Enter License'))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setFixedSize(520, 360)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        layout = QVBoxLayout(self)

        self.label = QLabel(self)
        self.label.setText(QCoreApplication.translate('MainWindow', 'Enter your license key below'))
        layout.addWidget(self.label)

        self.textarea = QPlainTextEdit(self)
        layout.addWidget(self.textarea)

        self.buttonBox = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Ok, self)
        self.buttonBox.accepted.connect(self.submit)
        self.buttonBox.rejected.connect(self.reject)
        layout.addWidget(self.buttonBox)

    def enter(self):
        if self.conf and not self.conf.airport:
            self.showAirportHint()
            return
        self.show()

    def submit(self):
        token = ''.join(self.textarea.toPlainText().strip().split())
        if self.context and self.context.license.license(token):
            if self.conf and self.conf.license != token:
                self.conf.license = token
            self.clear()
            self.accept()
            self.changed.emit()
        else:
            self.showInvalid()

    def remove(self):
        title = QCoreApplication.translate('MainWindow', 'Remove license key? ')
        text = QCoreApplication.translate(
            'MainWindow', 'Remove license key? This will revert tafor to an unregistered state.'
        )
        if QMessageBox.question(self.parentWidget() or self, title, text) == QMessageBox.Yes:
            if self.conf and self.conf.license:
                self.conf.license = ''
            self.changed.emit()

    def isRegistered(self):
        return bool(self.context and self.context.license.license())

    def clear(self):
        self.textarea.clear()

    def showInvalid(self):
        text = QCoreApplication.translate('MainWindow', 'That license key doesn\'t appear to be valid')
        QMessageBox.critical(self, 'Tafor', text)

    def showAirportHint(self):
        text = QCoreApplication.translate(
            'MainWindow',
            'Please fill in the airport information or flight information region in the settings first',
        )
        QMessageBox.information(self, 'Tafor', text)
