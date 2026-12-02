"""The license key dialog.

It is a form, not a panel: the operator types a key, the dialog reports
whether it was accepted, and the presenter behind it does the verifying.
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
    """A passive dialog: it normalises the typed key and reports it through
    ``submitted``; the verification and the conf write live in the
    LicensePresenter."""

    submitted = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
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

    def submit(self):
        license = self.textarea.toPlainText().strip()
        license = ''.join(license.split())
        self.submitted.emit(license)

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
