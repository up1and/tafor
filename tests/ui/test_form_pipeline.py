from PyQt5.QtWidgets import QCheckBox, QComboBox, QLineEdit, QRadioButton, QTextEdit

from tafor.ui.forms import (
    setChecked,
    setComboOptions,
    setComboText,
    setLineText,
    setPlainText,
)


class TestWidgetDiffHelpers:

    def test_set_line_text_noop_cursor_and_signals(self, qtbot):
        line = QLineEdit()
        qtbot.addWidget(line)
        line.setText('abcde')
        line.setCursorPosition(2)

        textChangedCount = 0
        textEditedCount = 0

        def onTextChanged(_):
            nonlocal textChangedCount
            textChangedCount += 1

        def onTextEdited(_):
            nonlocal textEditedCount
            textEditedCount += 1

        line.textChanged.connect(onTextChanged)
        line.textEdited.connect(onTextEdited)

        assert setLineText(line, 'abcde') is False
        assert textChangedCount == 0
        assert line.cursorPosition() == 2

        assert setLineText(line, 'ABCDE') is True
        assert line.text() == 'ABCDE'
        assert line.cursorPosition() == 2
        assert textChangedCount == 1
        assert textEditedCount == 0

        line.setCursorPosition(4)
        assert setLineText(line, 'AB/CDE') is True
        assert line.text() == 'AB/CDE'
        assert line.cursorPosition() == 5
        assert textEditedCount == 0

    def test_set_plain_text_preserves_cursor_without_text_changed(self, qtbot):
        edit = QTextEdit()
        qtbot.addWidget(edit)
        edit.setPlainText('hello')
        cursor = edit.textCursor()
        cursor.setPosition(2)
        edit.setTextCursor(cursor)

        textChangedCount = 0

        def onTextChanged():
            nonlocal textChangedCount
            textChangedCount += 1

        edit.textChanged.connect(onTextChanged)

        assert setPlainText(edit, 'hello') is False
        assert textChangedCount == 0
        assert edit.textCursor().position() == 2

        assert setPlainText(edit, 'HELLO!') is True
        assert edit.toPlainText() == 'HELLO!'
        assert edit.textCursor().position() == 3
        assert textChangedCount == 0

    def test_set_combo_options_diff_and_signals(self, qtbot):
        combo = QComboBox()
        qtbot.addWidget(combo)

        activatedCount = 0

        def onActivated(_):
            nonlocal activatedCount
            activatedCount += 1

        combo.activated.connect(onActivated)

        assert setComboOptions(combo, ['TS', 'TSGR']) is True
        assert [combo.itemText(i) for i in range(combo.count())] == ['TS', 'TSGR']
        assert setComboOptions(combo, ['TS', 'TSGR']) is False

        assert setComboOptions(combo, [('1', '100800/101200'), ('1', '101200/101600')]) is True
        assert setComboOptions(combo, [('1', '100800/101200'), ('1', '101200/101600')]) is False
        assert setComboOptions(combo, [('1', '100800/101200'), ('1', '101400/101800')]) is True
        assert combo.itemData(1) == '101400/101800'
        assert activatedCount == 0

    def test_set_combo_text_non_editable_editable_and_indexed(self, qtbot):
        combo = QComboBox()
        qtbot.addWidget(combo)
        setComboOptions(combo, [('1', 'first'), ('1', 'second'), ('2', 'third')])

        activatedCount = 0

        def onActivated(_):
            nonlocal activatedCount
            activatedCount += 1

        combo.activated.connect(onActivated)

        assert setComboText(combo, '2') is True
        assert combo.currentText() == '2'
        assert setComboText(combo, '2') is False

        assert setComboText(combo, 'missing') is True
        assert combo.currentIndex() == -1
        assert setComboText(combo, 'missing') is False

        assert setComboText(combo, '', index=1) is True
        assert combo.currentIndex() == 1
        assert combo.currentData() == 'second'
        assert setComboText(combo, '', index=1) is False
        assert activatedCount == 0

        editable = QComboBox()
        editable.setEditable(True)
        qtbot.addWidget(editable)
        editable.lineEdit().setText('ra')
        editable.lineEdit().setCursorPosition(1)

        editableActivated = 0
        editableEdited = 0

        def onEditableActivated(_):
            nonlocal editableActivated
            editableActivated += 1

        def onEditableEdited(_):
            nonlocal editableEdited
            editableEdited += 1

        editable.activated.connect(onEditableActivated)
        editable.lineEdit().textEdited.connect(onEditableEdited)

        assert setComboText(editable, 'RA') is True
        assert editable.currentText() == 'RA'
        assert editable.lineEdit().cursorPosition() == 1
        assert setComboText(editable, 'RA') is False
        assert editableActivated == 0
        assert editableEdited == 0

    def test_set_checked_diff_and_signals(self, qtbot):
        checkbox = QCheckBox()
        radio = QRadioButton()
        qtbot.addWidget(checkbox)
        qtbot.addWidget(radio)

        checkboxClicks = 0
        radioClicks = 0

        def onCheckboxClick():
            nonlocal checkboxClicks
            checkboxClicks += 1

        def onRadioClick():
            nonlocal radioClicks
            radioClicks += 1

        checkbox.clicked.connect(onCheckboxClick)
        radio.clicked.connect(onRadioClick)

        assert setChecked(checkbox, False) is False
        assert setChecked(checkbox, True) is True
        assert checkbox.isChecked() is True
        assert setChecked(checkbox, True) is False

        assert setChecked(radio, False) is False
        assert setChecked(radio, True) is True
        assert radio.isChecked() is True
        assert checkboxClicks == 0
        assert radioClicks == 0
