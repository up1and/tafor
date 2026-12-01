import ast
from pathlib import Path

from tafor import core
from tafor.core import setTranslator, translate


def test_i18n_module_does_not_import_pyqt5():
    path = Path(__file__).resolve().parents[2] / 'tafor' / 'core' / '__init__.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))

    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.append(node.module)

    assert not any(name.startswith('PyQt5') for name in imported)


def test_translate_defaults_to_passthrough_and_can_be_configured(monkeypatch):
    monkeypatch.setattr(core, 'translator', None)

    assert translate('Core', 'Just now') == 'Just now'

    calls = []

    def fakeTranslator(context, text):
        calls.append((context, text))
        return f'{context}:{text}'

    setTranslator(fakeTranslator)
    assert translate('Core', 'Weather phenomena conflict') == 'Core:Weather phenomena conflict'
    assert calls == [('Core', 'Weather phenomena conflict')]

    setTranslator(None)
    assert translate('Core', 'Just now') == 'Just now'
