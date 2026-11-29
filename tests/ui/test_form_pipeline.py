import ast
import dataclasses
from pathlib import Path

from PyQt5.QtWidgets import QCheckBox, QComboBox, QLineEdit, QRadioButton, QTextEdit

from tafor.ui.forms import (
    FormPipeline,
    setChecked,
    setComboOptions,
    setComboText,
    setLineText,
    setPlainText,
)


@dataclasses.dataclass
class _Header:
    sequence: str = ''

    def snapshot(self):
        return dataclasses.replace(self)


@dataclasses.dataclass
class _DummyState:
    wind: str = ''
    gust: str = ''
    period: str = ''
    header: _Header = dataclasses.field(default_factory=_Header)

    def snapshot(self):
        return dataclasses.replace(self, header=self.header.snapshot())


class TestFormPipeline:

    def test_pipeline_module_does_not_import_pyqt5(self):
        pipelinePath = Path(__file__).resolve().parents[2] / 'tafor' / 'ui' / 'forms' / 'pipeline.py'
        tree = ast.parse(pipelinePath.read_text(encoding='utf-8'))

        imported = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)

        assert not any(name.startswith('PyQt5') for name in imported)

    def test_edit_runs_stages_in_order_and_tracks_previous(self):
        calls = []
        state = _DummyState()

        def rules(current, previous, changed, source):
            calls.append(('rules', current.snapshot(), previous.snapshot(), set(changed), source))

        def render():
            calls.append(('render', state.wind, state.gust))

        def changed():
            calls.append(('changed',))

        def effect(changedFields, source):
            calls.append(('effect', set(changedFields), source))

        pipeline = FormPipeline(
            state,
            rules=rules,
            render=render,
            changed=changed,
            effect=effect,
        )

        applied = pipeline.edit({'wind': '24008'})

        assert applied is True
        assert pipeline.value('wind') == '24008'
        assert pipeline.previous == _DummyState()
        assert calls == [
            ('rules', _DummyState(wind='24008'), _DummyState(), {'wind'}, 'user'),
            ('render', '24008', ''),
            ('changed',),
            ('effect', {'wind'}, 'user'),
        ]

    def test_edit_skips_when_patch_matches_state_unless_forced(self):
        renders = 0
        changes = 0
        effects = []

        def render():
            nonlocal renders
            renders += 1

        def changed():
            nonlocal changes
            changes += 1

        def effect(changedFields, source):
            effects.append((set(changedFields), source))

        pipeline = FormPipeline(
            _DummyState(wind='24008'),
            render=render,
            changed=changed,
            effect=effect,
        )

        assert pipeline.edit({'wind': '24008'}) is False
        assert pipeline.edit({}) is False
        assert renders == 0
        assert changes == 0
        assert effects == []

        assert pipeline.edit({'wind': '24008'}, source='clock', force=True) is True
        assert renders == 1
        assert changes == 1
        assert effects == [({'wind'}, 'clock')]

    def test_rules_mutating_state_runs_once_and_keeps_previous_and_header_snapshot(self):
        ruleCalls = []
        state = _DummyState(period='101', wind='00000', gust='15', header=_Header(sequence='1'))

        def rules(current, previous, changed, source):
            ruleCalls.append((current.period, previous.period, previous.header.sequence))
            if 'period' in changed and len(current.period) > len(previous.period) and len(current.period) == 4:
                current.period = current.period + '/'
            if current.wind == '00000':
                current.gust = ''

        pipeline = FormPipeline(state, rules=rules)

        pipeline.edit({'period': '1012'})

        assert state.period == '1012/'
        assert state.gust == ''
        assert pipeline.value('period') == '1012/'
        assert pipeline.previous.period == '101'
        assert len(ruleCalls) == 1

        pipeline.edit({'period': '1012'})
        assert pipeline.previous.period == '1012/'
        assert pipeline.value('period') == '1012'

        state.header.sequence = '2'
        assert pipeline.previous.header.sequence == '1'

    def test_target_edit_value_validate_and_header_snapshot(self):
        state = _DummyState(header=_Header(sequence='1'))
        notifications = []

        def validator(scope):
            if scope == 'sequence' and state.header.sequence == '99':
                return ({'sequence': ''}, ['bad_sequence'])
            return ({}, [])

        pipeline = FormPipeline(state, validator=validator, notify=notifications.append)

        assert pipeline.value('sequence', target=state.header) == '1'
        assert pipeline.edit({'sequence': '2'}, target=state.header) is True
        assert state.header.sequence == '2'
        assert pipeline.value('sequence', target=state.header) == '2'
        assert pipeline.previous.header.sequence == '1'
        assert pipeline.previous.header is not state.header

        assert pipeline.edit({'sequence': '99'}, target=state.header) is True
        assert pipeline.validate('sequence', target=state.header) == ['bad_sequence']
        assert state.header.sequence == ''
        assert notifications == ['bad_sequence']

    def test_validate_scope_with_rejection_and_normalization(self):
        state = _DummyState(wind='24010', gust='12', period='2400')
        renders = 0
        changes = 0
        effects = []
        notifications = []

        def rules(current, previous, changed, source):
            effects.append(('rules', set(changed), source))

        def validator(scope):
            if scope in (None, 'gust') and state.gust == '12':
                return ({'gust': ''}, ['gust_too_low'])
            if scope == 'period' and state.period == '2400':
                return ({'period': '0000'}, [])
            return ({}, [])

        def render():
            nonlocal renders
            renders += 1

        def changed():
            nonlocal changes
            changes += 1

        def effect(changedFields, source):
            effects.append(('effect', set(changedFields), source))

        pipeline = FormPipeline(
            state,
            rules=rules,
            validator=validator,
            render=render,
            notify=notifications.append,
            changed=changed,
            effect=effect,
        )

        errors = pipeline.validate('gust')
        assert errors == ['gust_too_low']
        assert state.gust == ''
        assert renders == 1
        assert changes == 1
        assert notifications == ['gust_too_low']

        errors = pipeline.validate('period')
        assert errors == []
        assert state.period == '0000'
        assert renders == 2
        assert changes == 2
        assert notifications == ['gust_too_low']
        assert effects == [
            ('rules', {'gust'}, 'validate'),
            ('effect', {'gust'}, 'validate'),
            ('rules', {'period'}, 'validate'),
            ('effect', {'period'}, 'validate'),
        ]

    def test_validate_scope_noop_and_error_without_patch(self):
        renders = 0
        changes = 0
        notifications = []
        mode = 'ok'

        def validator(scope):
            if mode == 'ok':
                return ({}, [])
            return ({}, ['warn_only'])

        def render():
            nonlocal renders
            renders += 1

        def changed():
            nonlocal changes
            changes += 1

        pipeline = FormPipeline(
            _DummyState(wind='24008'),
            validator=validator,
            render=render,
            notify=notifications.append,
            changed=changed,
        )

        assert pipeline.validate('wind') == []
        assert renders == 0
        assert changes == 0
        assert notifications == []

        mode = 'warn'
        assert pipeline.validate('wind') == ['warn_only']
        assert renders == 0
        assert changes == 0
        assert notifications == ['warn_only']

    def test_validate_without_scope_passes_none_and_clears_rejected_fields(self):
        state = _DummyState(wind='24010', gust='12')
        scopes = []
        notifications = []

        def validator(scope):
            scopes.append(scope)
            return ({'gust': ''}, ['gust_too_low'])

        pipeline = FormPipeline(
            state,
            validator=validator,
            notify=notifications.append,
        )

        errors = pipeline.validate()

        assert scopes == [None]
        assert errors == ['gust_too_low']
        assert state.gust == ''
        assert notifications == ['gust_too_low']

    def test_sync_controls_patch_replacement_derive_and_changed_emission(self):
        ruleCalls = []
        renderCalls = 0
        changedCalls = 0

        def rules(current, previous, changed, source):
            ruleCalls.append((set(changed), source))

        def render():
            nonlocal renderCalls
            renderCalls += 1

        def changed():
            nonlocal changedCalls
            changedCalls += 1

        state = _DummyState(wind='18012')
        pipeline = FormPipeline(
            state,
            rules=rules,
            render=render,
            changed=changed,
        )

        pipeline.sync()
        assert pipeline.state is state
        assert pipeline.previous == state
        assert ruleCalls == []
        assert renderCalls == 1
        assert changedCalls == 0

        pipeline.sync(patch={'wind': '20010', 'gust': ''}, source='advisory', derive=True, changed=True)
        assert state.wind == '20010'
        assert ruleCalls == [({'wind', 'gust'}, 'advisory')]
        assert renderCalls == 2
        assert changedCalls == 1

        replacement = _DummyState(wind='27015')
        pipeline.sync(replacement, source='load', derive=False, changed=True)
        assert pipeline.state is replacement
        assert pipeline.value('wind') == '27015'
        assert renderCalls == 3
        assert changedCalls == 2

    def test_source_propagation_for_external_origins(self):
        seenSources = []

        def rules(current, previous, changed, source):
            seenSources.append(('rules', source))

        def effect(changed, source):
            seenSources.append(('effect', source))

        pipeline = FormPipeline(_DummyState(), rules=rules, effect=effect)

        for source in ('user', 'map', 'advisory', 'clock'):
            pipeline.edit({'wind': source}, source=source)

        assert seenSources == [
            ('rules', 'user'),
            ('effect', 'user'),
            ('rules', 'map'),
            ('effect', 'map'),
            ('rules', 'advisory'),
            ('effect', 'advisory'),
            ('rules', 'clock'),
            ('effect', 'clock'),
        ]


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
