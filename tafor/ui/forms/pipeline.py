class FormPipeline:
    """Minimal unidirectional state pipeline for form editors.

    Drives a state object directly so edits, blurs, and external updates
    flow in one direction without widget-to-widget loops or duplicate buffers.
    """

    def __init__(
        self,
        state,
        *,
        rules=None,
        validator=None,
        render=None,
        notify=None,
        changed=None,
        effect=None,
    ):
        self.state = state
        self.previous = state.snapshot()
        self.rules = rules
        self.validator = validator
        self.render = render
        self.notify = notify
        self.changed = changed
        self.effect = effect

    def value(self, field, default='', *, target=None):
        """Return the current value for ``field`` on ``target`` (or ``self.state``)."""
        return getattr(target or self.state, field, default)

    def edit(self, patch, *, target=None, source='user', force=False):
        """Apply a partial input patch, derive state, render, and notify."""
        if not patch:
            return False

        obj = target or self.state
        changed = {
            key for key, value in patch.items()
            if getattr(obj, key) != value
        }
        if not changed and not force:
            return False

        if force and not changed:
            changed = set(patch.keys())

        self.previous = self.state.snapshot()
        for key, value in patch.items():
            setattr(obj, key, value)
        self.derive(changed, source)
        self.finish(changed, source)
        return True

    def sync(self, state=None, *, patch=None, source='system', derive=False, changed=False):
        """Replace or patch the state snapshot and render."""
        self.previous = self.state.snapshot()
        if state is not None:
            self.state = state
        if patch:
            for key, value in patch.items():
                setattr(self.state, key, value)
        if derive:
            keys = set(patch.keys()) if patch else set()
            self.derive(keys, source)
        if self.render:
            self.render()
        if changed and self.changed:
            self.changed()

    def derive(self, changed, source):
        if self.rules:
            self.rules(self.state, self.previous, changed, source)

    def validate(self, scope=None, *, target=None):
        """Run validation for ``scope`` (or the full form when ``None``)."""
        if not self.validator:
            return []

        result = self.validator(scope)
        if not result:
            return []

        patch, errors = result
        patch = patch or {}
        errors = list(errors or ())
        obj = target or self.state
        changed = {
            key for key, value in patch.items()
            if getattr(obj, key) != value
        }
        if changed:
            self.previous = self.state.snapshot()
            for key, value in patch.items():
                setattr(obj, key, value)
            self.derive(changed, 'validate')
            self.finish(changed, 'validate')

        if self.notify:
            for error in errors:
                self.notify(error)

        return errors

    def finish(self, changed, source):
        if self.render:
            self.render()
        if self.changed:
            self.changed()
        if self.effect:
            self.effect(changed, source)
