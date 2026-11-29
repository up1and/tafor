from tafor.core.models import Sigmet
from tafor.core.sigmet.compose import category, composeHeading, validDuration
from tafor.core.sigmet.states import (
    SigmetAshState,
    SigmetCancelState,
    SigmetCustomState,
    SigmetGeneralState,
    SigmetHeaderState,
    SigmetTyphoonState,
)
from tafor.core.sigmet.validator import SigmetFieldSchema
from tafor.core.utils.time import utcnow


class SigmetDraft:
    """What the editor is drafting: which product, which form, and all states.

    Qt-free. Owns the shared document header and all six form body states
    (with their field schemas) so the full document state tree can be built and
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
        self.fir = fir
        self.airport = airport
        self.bulletinNumber = bulletinNumber
        self.now = now
        self.header = SigmetHeaderState(designator=self.products[form])

        schema = SigmetFieldSchema()
        self.bodies = {
            'general': SigmetGeneralState(unit=unit, header=self.header, schema=schema),
            'typhoon': SigmetTyphoonState(unit=unit, length=length, header=self.header, schema=schema),
            'ash': SigmetAshState(unit=unit, header=self.header, schema=SigmetFieldSchema(speedRange=(1, 200))),
            'airmet': SigmetGeneralState(
                unit=unit,
                header=self.header,
                schema=SigmetFieldSchema(baseRange=(1, 100), topRange=(1, 150)),
            ),
            'cancel': SigmetCancelState(header=self.header, schema=schema),
            'custom': SigmetCustomState(header=self.header, schema=schema),
        }

    @property
    def designator(self):
        return self.header.designator

    @property
    def body(self):
        return self.bodies[self.form]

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
            self.header.designator = self.products[form]
        return True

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
        """Empty the header and every form body."""
        self.header.clear()
        for body in self.bodies.values():
            body.clear()

    def span(self):
        return validDuration(self.designator)

    def category(self):
        return category(self.designator)

    def hasSketch(self):
        """Whether the sketch is part of this draft."""
        return self.form in self.products
