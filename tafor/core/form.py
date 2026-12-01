from tafor.core.events import Signal


class FormPipeline:
    """Minimal unidirectional state pipeline for form editors.

    Drives a flat state object directly so edits, validations, and external
    updates flow in one direction and notify subscribers via pure-Python Signals.
    """

    def __init__(self, state, *, rules=None, validator=None, scopes=()):
        self.state = state
        self.previous = state.snapshot()
        self.rules = rules
        self.validator = validator
        self.scopes = tuple(scopes)

        self.updated = Signal()
        self.changed = Signal()
        self.notified = Signal()

    def value(self, field, default=''):
        """Return the current value for ``field`` on ``self.state``."""
        return getattr(self.state, field, default)

    def edit(self, patch, *, source='user', force=False):
        """Apply a partial input patch, derive state, and emit update signals."""
        if not patch:
            return False

        changed = {
            key for key, value in patch.items()
            if getattr(self.state, key) != value
        }
        if not changed and not force:
            return False

        if force and not changed:
            changed = set(patch.keys())

        self.previous = self.state.snapshot()
        for key, value in patch.items():
            setattr(self.state, key, value)
        self.derive(changed, source)
        self.updated.emit(changed, source)
        self.changed.emit()
        return True

    def sync(self, state=None, *, patch=None, source='system', derive=False, changed=False):
        """Replace or patch the state snapshot and notify view subscribers."""
        self.previous = self.state.snapshot()
        if state is not None:
            self.state = state

        if patch:
            for key, value in patch.items():
                setattr(self.state, key, value)

        keys = set(patch.keys()) if patch else set()
        if derive:
            self.derive(keys, source)
        self.updated.emit(keys, source)
        if changed:
            self.changed.emit()

    def derive(self, changed, source):
        if self.rules:
            self.rules(self.state, self.previous, changed, source)

    def validate(self, scope=None):
        """Run validation for ``scope`` (or ``self.scopes`` / full form when ``None``)."""
        if not self.validator:
            return []

        if scope is None and self.scopes:
            messages = []
            for item in self.scopes:
                messages.extend(self.validate(item))
            return messages

        result = self.validator(self.state, scope)
        if not result:
            return []

        patch, messages = result
        patch = patch or {}
        messages = list(messages or ())

        changed = {
            key for key, value in patch.items()
            if getattr(self.state, key) != value
        }
        if changed:
            self.previous = self.state.snapshot()
            for key, value in patch.items():
                setattr(self.state, key, value)
            self.derive(changed, 'validate')
            self.updated.emit(changed, 'validate')
            self.changed.emit()

        for message in messages:
            self.notified.emit(message)

        return messages
