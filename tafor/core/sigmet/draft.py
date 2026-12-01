from tafor.core.events import Signal
from tafor.core.models import Sigmet
from tafor.core.form import FormPipeline
from tafor.core.sigmet.compose import (
    adjustCancelBeginning,
    category,
    composeHeading,
    validDuration,
    validPeriod,
)
from tafor.core.sigmet.rules import (
    ashRules,
    cancelRules,
    customRules,
    generalRules,
    typhoonRules,
)
from tafor.core.sigmet.states import (
    SigmetAshState,
    SigmetCancelState,
    SigmetCustomState,
    SigmetGeneralState,
    SigmetTyphoonState,
)
from tafor.core.sigmet.validator import SigmetFieldSchema, validateSigmet
from tafor.core.utils.time import parseTime, utcnow


class SigmetDraft:
    """What the editor is drafting: which product, which form, and all states
    and pipelines.

    Qt-free. Owns the active product designator and all six form body states
    (each carrying its own flat header fields, schema, and pipeline) so the
    full document state tree can be built, edited, derived, validated, and
    tested without widgets.
    """

    # The form each hazard radio issues, mapped to its designator. Cancel
    # and custom keep whichever product the hazard radios are on -- they
    # are a different axis, not a different product.
    products = {'general': 'WS', 'typhoon': 'WC', 'ash': 'WV', 'airmet': 'WA'}
    forms = ('general', 'typhoon', 'ash', 'airmet', 'cancel', 'custom')

    def __init__(
        self,
        form='general',
        fir='',
        airport='',
        bulletinNumber='',
        unit='KMH',
        length='KM',
        now=utcnow,
    ):
        if form not in self.products:
            raise ValueError('Initial form must be a product form: {!r}'.format(form))

        self.form = form
        self.designator = self.products[form]
        self.fir = fir
        self.airport = airport
        self.bulletinNumber = bulletinNumber
        self.now = now

        schema = SigmetFieldSchema()
        self.bodies = {
            'general': SigmetGeneralState(designator=self.products['general'], unit=unit, schema=schema),
            'typhoon': SigmetTyphoonState(designator=self.products['typhoon'], unit=unit, length=length, schema=schema),
            'ash': SigmetAshState(designator=self.products['ash'], unit=unit, schema=SigmetFieldSchema(speedRange=(1, 200))),
            'airmet': SigmetGeneralState(
                designator=self.products['airmet'],
                unit=unit,
                schema=SigmetFieldSchema(baseRange=(1, 100), topRange=(1, 150)),
            ),
            'cancel': SigmetCancelState(designator=self.designator, schema=schema),
            'custom': SigmetCustomState(designator=self.designator, schema=schema),
        }

        self.changed = Signal()
        self.notified = Signal()
        self.pipelines = {
            name: FormPipeline(
                body,
                rules=self.formRules(name),
                validator=lambda state, scope: validateSigmet(
                    state,
                    validDuration(state.designator),
                    scope,
                    now=self.now(),
                ),
                scopes=('period', 'flightLevelTop') if name in ('general', 'airmet', 'ash') else ('period',),
            )
            for name, body in self.bodies.items()
        }

        for pipeline in self.pipelines.values():
            pipeline.changed.connect(self.changed.emit)
            pipeline.notified.connect(self.notified.emit)

    def applyHeaderRules(self, state):
        state.area = self.fir.split()[0] if self.fir else ''
        state.sign = category(state.designator)
        state.icao = self.airport

        if (
            state.isFieldAcceptable('beginningTime', state.beginningTime)
            and state.isFieldAcceptable('endingTime', state.endingTime)
        ):
            state.durations = (
                parseTime(state.beginningTime),
                parseTime(state.endingTime),
            )
        else:
            state.durations = None

    def adjustCancelTimes(self, state, cancelBegin, cancelEnd):
        if state.isFieldAcceptable('cancelEndingTime', cancelEnd):
            state.endingTime = cancelEnd

        if state.isFieldAcceptable('cancelBeginningTime', cancelBegin):
            now = self.now()
            start, _ = validPeriod(state.designator, validDuration(state.designator), now)
            beginning = adjustCancelBeginning(
                cancelBegin,
                start,
                state.endingTime,
                now,
            )
            state.beginningTime = beginning.strftime('%d%H%M')

    def formRules(self, name):
        if name in ('general', 'airmet'):
            def rules(state, previous, changed, source):
                self.applyHeaderRules(state)
                generalRules(
                    state,
                    previous,
                    changed,
                    source,
                    hasDurations=state.durations is not None,
                )

            return rules

        if name == 'ash':
            def rules(state, previous, changed, source):
                self.applyHeaderRules(state)
                ashRules(
                    state,
                    previous,
                    changed,
                    source,
                    hasDurations=state.durations is not None,
                )

            return rules

        if name == 'typhoon':
            def rules(state, previous, changed, source):
                self.applyHeaderRules(state)
                typhoonRules(
                    state,
                    previous,
                    changed,
                    source,
                    hasDurations=state.durations is not None,
                    calcForecast=state.calcForecastPosition,
                )

            return rules

        if name == 'cancel':
            def rules(state, previous, changed, source):
                cancelRules(
                    state,
                    previous,
                    changed,
                    source,
                    resolveValid=state.resolveValid,
                    adjustBeginning=self.adjustCancelTimes,
                )
                self.applyHeaderRules(state)

            return rules

        def rules(state, previous, changed, source):
            self.applyHeaderRules(state)
            customRules(state, previous, changed, source)

        return rules

    @property
    def body(self):
        return self.bodies[self.form]

    @property
    def pipeline(self):
        return self.pipelines[self.form]

    def select(self, form):
        """Switch to form; returns whether anything changed.

        Radio clicks fire even on the already-checked radio, and the
        caller's rendering resets the span and clears the sketch, so the
        caller renders only when this returns True.
        """
        if form not in self.bodies:
            raise ValueError('Unknown form: {!r}'.format(form))

        if form == self.form:
            return False

        self.form = form
        if form in self.products:
            self.designator = self.products[form]
        self.body.designator = self.designator
        return True

    def validate(self):
        """Validate the currently active form."""
        return self.pipeline.validate()

    def compose(self, locations=None):
        """The message this draft is: heading, body, and nothing else.

        `locations` is the sketch's answer, not the draft's: the canvas owns
        the geometry, so the caller hands its result in.
        """
        heading = composeHeading(self.designator, self.bulletinNumber,
                                 self.airport, self.now())

        if self.hasSketch():
            text = self.body.composeMessage(self.fir, locations or {})
        else:
            text = self.body.composeMessage(self.fir)

        return Sigmet(type=self.designator, heading=heading, text=text)

    def isAcceptable(self):
        """Whether the report could be sent as it stands.

        The canvas is not part of this answer: the draft owns the text, the
        canvas owns the shape, and the editor asks both.
        """
        return self.body.isAcceptable()

    def clear(self):
        """Empty every form body."""
        for body in self.bodies.values():
            body.clear()

    def span(self):
        return validDuration(self.designator)

    def category(self):
        return category(self.designator)

    def hasSketch(self):
        """Whether the sketch is part of this draft."""
        return self.form in self.products
