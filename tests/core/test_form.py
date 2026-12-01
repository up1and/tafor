import ast
import dataclasses
from pathlib import Path

from tafor.core.form import FormPipeline


@dataclasses.dataclass
class _DummyState:
    wind: str = ''
    gust: str = ''
    period: str = ''
    sequence: str = ''
    beginningTime: str = ''
    endingTime: str = ''
    cloud1: str = ''
    cloud2: str = ''

    def snapshot(self):
        return dataclasses.replace(self)


class TestFormPipeline:

    def test_pipeline_module_does_not_import_pyqt5(self):
        pipelinePath = Path(__file__).resolve().parents[2] / 'tafor' / 'core' / 'form.py'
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

        pipeline = FormPipeline(state, rules=rules)
        pipeline.updated.connect(lambda changed, source: calls.append(('updated', state.wind, set(changed), source)))
        pipeline.changed.connect(lambda: calls.append(('changed',)))

        applied = pipeline.edit({'wind': '24008'})

        assert applied is True
        assert pipeline.value('wind') == '24008'
        assert pipeline.previous == _DummyState()
        assert calls == [
            ('rules', _DummyState(wind='24008'), _DummyState(), {'wind'}, 'user'),
            ('updated', '24008', {'wind'}, 'user'),
            ('changed',),
        ]

    def test_edit_skips_when_patch_matches_state_unless_forced(self):
        updates = []
        changes = 0

        def onUpdated(changed, source):
            updates.append((set(changed), source))

        def onChanged():
            nonlocal changes
            changes += 1

        pipeline = FormPipeline(_DummyState(wind='24008'))
        pipeline.updated.connect(onUpdated)
        pipeline.changed.connect(onChanged)

        assert pipeline.edit({'wind': '24008'}) is False
        assert pipeline.edit({}) is False
        assert updates == []
        assert changes == 0

        assert pipeline.edit({'wind': '24008'}, source='clock', force=True) is True
        assert updates == [({'wind'}, 'clock')]
        assert changes == 1

    def test_rules_mutating_state_runs_once_and_keeps_previous_snapshot(self):
        ruleCalls = []
        state = _DummyState(period='101', wind='00000', gust='15', sequence='1')

        def rules(current, previous, changed, source):
            ruleCalls.append((current.period, previous.period, previous.sequence))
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

        state.sequence = '2'
        assert pipeline.previous.sequence == '1'

    def test_validate_scope_with_rejection_and_normalization(self):
        state = _DummyState(wind='24010', gust='12', period='2400')
        events = []
        notifications = []

        def rules(current, previous, changed, source):
            events.append(('rules', set(changed), source))

        def validator(current, scope):
            if scope in (None, 'gust') and current.gust == '12':
                return ({'gust': ''}, [('gust_too_low', {})])
            if scope == 'period' and current.period == '2400':
                return ({'period': '0000'}, [])
            return ({}, [])

        pipeline = FormPipeline(state, rules=rules, validator=validator)
        pipeline.updated.connect(lambda changed, source: events.append(('updated', set(changed), source)))
        pipeline.changed.connect(lambda: events.append(('changed',)))
        pipeline.notified.connect(lambda code, params: notifications.append((code, params)))

        issues = pipeline.validate('gust')
        assert issues == [('gust_too_low', {})]
        assert state.gust == ''
        assert notifications == [('gust_too_low', {})]

        issues = pipeline.validate('period')
        assert issues == []
        assert state.period == '0000'
        assert events == [
            ('rules', {'gust'}, 'validate'),
            ('updated', {'gust'}, 'validate'),
            ('changed',),
            ('rules', {'period'}, 'validate'),
            ('updated', {'period'}, 'validate'),
            ('changed',),
        ]

    def test_validate_scopes_run_in_declared_order_with_immediate_state_updates(self):
        state = _DummyState(cloud1='SCT020', cloud2='BKN020')
        seenScopes = []

        def validator(current, scope):
            seenScopes.append((scope, current.cloud1, current.cloud2))
            if scope == 'cloud2' and current.cloud2 == 'BKN020':
                return ({'cloud2': ''}, [('cloud_conflict', {})])
            return ({}, [])

        pipeline = FormPipeline(state, validator=validator, scopes=('cloud2', 'cloud1'))
        issues = pipeline.validate()

        assert issues == [('cloud_conflict', {})]
        assert state.cloud2 == ''
        assert state.cloud1 == 'SCT020'
        assert seenScopes == [
            ('cloud2', 'SCT020', 'BKN020'),
            ('cloud1', 'SCT020', ''),
        ]

    def test_validate_scope_noop_and_error_without_patch(self):
        updates = 0
        changes = 0
        notifications = []
        mode = 'ok'

        def validator(current, scope):
            if mode == 'ok':
                return ({}, [])
            return ({}, [('warn_only', {})])

        def onUpdated(*_):
            nonlocal updates
            updates += 1

        def onChanged():
            nonlocal changes
            changes += 1

        pipeline = FormPipeline(_DummyState(wind='24008'), validator=validator)
        pipeline.updated.connect(onUpdated)
        pipeline.changed.connect(onChanged)
        pipeline.notified.connect(lambda code, params: notifications.append((code, params)))

        assert pipeline.validate('wind') == []
        assert updates == 0
        assert changes == 0
        assert notifications == []

        mode = 'warn'
        assert pipeline.validate('wind') == [('warn_only', {})]
        assert updates == 0
        assert changes == 0
        assert notifications == [('warn_only', {})]

    def test_validate_without_scope_passes_none_when_no_scopes_declared(self):
        state = _DummyState(wind='24010', gust='12')
        scopes = []
        notifications = []

        def validator(current, scope):
            scopes.append(scope)
            return ({'gust': ''}, [('gust_too_low', {})])

        pipeline = FormPipeline(state, validator=validator)
        pipeline.notified.connect(lambda code, params: notifications.append((code, params)))

        issues = pipeline.validate()

        assert scopes == [None]
        assert issues == [('gust_too_low', {})]
        assert state.gust == ''
        assert notifications == [('gust_too_low', {})]

    def test_sync_controls_patch_replacement_derive_and_changed_emission(self):
        ruleCalls = []
        updateCalls = 0
        changedCalls = 0

        def rules(current, previous, changed, source):
            ruleCalls.append((set(changed), source))

        def onUpdated(*_):
            nonlocal updateCalls
            updateCalls += 1

        def onChanged():
            nonlocal changedCalls
            changedCalls += 1

        state = _DummyState(wind='18012')
        pipeline = FormPipeline(state, rules=rules)
        pipeline.updated.connect(onUpdated)
        pipeline.changed.connect(onChanged)

        pipeline.sync()
        assert pipeline.state is state
        assert pipeline.previous == state
        assert ruleCalls == []
        assert updateCalls == 1
        assert changedCalls == 0

        pipeline.sync(patch={'wind': '20010', 'gust': ''}, source='advisory', derive=True, changed=True)
        assert state.wind == '20010'
        assert ruleCalls == [({'wind', 'gust'}, 'advisory')]
        assert updateCalls == 2
        assert changedCalls == 1

        replacement = _DummyState(wind='27015')
        pipeline.sync(replacement, source='load', derive=False, changed=True)
        assert pipeline.state is replacement
        assert pipeline.value('wind') == '27015'
        assert updateCalls == 3
        assert changedCalls == 2

    def test_source_propagation_for_external_origins(self):
        seenSources = []

        def rules(current, previous, changed, source):
            seenSources.append(('rules', source))

        pipeline = FormPipeline(_DummyState(), rules=rules)
        pipeline.updated.connect(lambda changed, source: seenSources.append(('updated', source)))

        for source in ('user', 'map', 'advisory', 'clock'):
            pipeline.edit({'wind': source}, source=source)

        assert seenSources == [
            ('rules', 'user'),
            ('updated', 'user'),
            ('rules', 'map'),
            ('updated', 'map'),
            ('rules', 'advisory'),
            ('updated', 'advisory'),
            ('rules', 'clock'),
            ('updated', 'clock'),
        ]
