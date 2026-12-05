import datetime

from tafor.core.events import Signal
from tafor.core.models import Taf, Trend
from tafor.core.form import FormPipeline
from tafor.core.taf.compose import composeBody, composeHeading
from tafor.core.taf.rules import groupPeriodRules, segmentRules, trendRules
from tafor.core.taf.spec import CurrentTaf
from tafor.core.taf.states import GroupState, PrimaryState, TemperatureState, TrendState
from tafor.core.taf.validator import (
    SegmentFieldSchema,
    TemperatureFieldSchema,
    validateGroup,
    validateSegment,
    validateTemperature,
    validateTrend,
)
from tafor.core.utils.time import parsePeriod, parseTime, utcnow


class TrendDraft:
    """What the trend editor is drafting: a TrendState, its schema, pipeline,
    and the Trend message it composes.

    Qt-free. Mirrors TafDraft / SigmetDraft so the trend editor does not
    build schemas, parse METAR tokens, or assemble Trend models in UI code.
    """

    def __init__(self, unit='MPS', weathers=(), intensityWeathers=(), now=None):
        self.unit = unit
        self.intensityWeathers = tuple(intensityWeathers)
        self.now = now
        self.schema = SegmentFieldSchema(
            weathers=weathers,
            intensityWeathers=intensityWeathers,
            indicator='TREND',
        )
        self.state = TrendState(unit=unit, schema=self.schema)
        self.changed = Signal()
        self.notified = Signal()
        self.pipeline = FormPipeline(
            self.state,
            rules=trendRules,
            validator=lambda state, scope: validateTrend(
                state,
                scope,
                now=self.now() if self.now else None,
            ),
            scopes=('gust', 'weather', 'cloud3', 'cloud2', 'cloud1', 'cb', 'period'),
        )
        self.pipeline.changed.connect(self.changed.emit)
        self.pipeline.notified.connect(self.notified.emit)

    def load(self, tokens):
        """Replace the state with one parsed from a METAR trend group's tokens."""
        self.state = TrendState.fromTokens(
            tokens,
            self.unit,
            self.intensityWeathers,
            schema=self.schema,
        )
        self.pipeline.sync(self.state, source='load', derive=False, changed=True)
        return self.state

    def validate(self):
        return self.pipeline.validate()

    def compose(self):
        """The Trend model this draft composes, closed with '='."""
        return Trend(text=self.state.composeMessage() + '=')

    def isAcceptable(self):
        return self.state.isAcceptable()

    def clear(self):
        self.state.clear()
        self.pipeline.sync(source='clear', derive=False, changed=True)


class TemperaturePipeline(FormPipeline):
    """Pipeline for one temperature group that coordinates mode switches and sibling checks."""

    def __init__(self, state, *, draft, index):
        super().__init__(
            state,
            validator=lambda current, scope: validateTemperature(current, draft.primary, scope),
            scopes=('time', 'value'),
        )
        self.draft = draft
        self.index = index

    def switch(self):
        """Flip a switchable temperature group's mode and revalidate all temperatures."""
        if not self.state.switchable:
            return []

        mode = 'min' if self.state.mode == 'max' else 'max'
        self.edit({'mode': mode})
        return self.validate()

    def validate(self, scope=None, *, cascade=True):
        """Validate this group, then optionally revalidate sibling temperature groups."""
        if scope is None and self.scopes:
            messages = []
            for item in self.scopes:
                messages.extend(self.validate(item, cascade=False))
        else:
            messages = super().validate(scope)

        if cascade:
            for other in range(len(self.draft.primary.temperatures)):
                if other != self.index:
                    messages.extend(
                        self.draft.pipelines[('temp', other)].validate(scope, cascade=False)
                    )
        return messages


class TafDraft:
    """What the editor is drafting: which report, which change groups, and the
    states and pipelines behind them.

    Qt-free. Owns the entire document state tree (the primary report, its
    temperature groups, and every change group) along with the period offset
    behind the prev/reset buttons and the change-group selection. A group reads
    the primary's window and its siblings' windows directly through the draft
    rather than walking up through widgets.

    The vocabulary is the one the reports use: `primary` and `groups` are the
    states, `selected`/`selectedKeys()` are which of them are in this report.
    """

    # The three change-group families in reporting order, mapped to slot counts.
    families = {'FM': 1, 'BECMG': 3, 'TEMPO': 3}

    def __init__(
        self,
        spec,
        unit='MPS',
        icao='',
        bulletinNumber='',
        weathers=(),
        intensityWeathers=(),
        autoComplete=False,
        now=utcnow,
    ):
        self.spec = spec
        self.now = now
        self.bulletinNumber = bulletinNumber
        self.autoComplete = autoComplete
        self.offset = 0
        self.selected = set()

        primarySchema = SegmentFieldSchema(
            weathers=weathers,
            intensityWeathers=intensityWeathers,
            indicator='PRIMARY',
        )
        groupSchema = SegmentFieldSchema(
            weathers=weathers,
            intensityWeathers=intensityWeathers,
        )
        tempSchema = TemperatureFieldSchema()

        tempSlots = (
            (('max', False), ('min', False), ('max', True))
            if spec.duration == datetime.timedelta(hours=30)
            else (('max', False), ('min', False))
        )
        temperatures = [
            TemperatureState(mode, switchable=switchable, schema=tempSchema)
            for mode, switchable in tempSlots
        ]

        self.primary = PrimaryState(
            unit=unit,
            icao=icao,
            spec=spec,
            temperatures=temperatures,
            schema=primarySchema,
        )
        self.groups = {
            (family, number): GroupState(unit=unit, indicator=family, schema=groupSchema)
            for family, count in self.families.items()
            for number in range(1, count + 1)
        }

        segmentScopes = ('gust', 'weather', 'cloud3', 'cloud2', 'cloud1', 'cb')
        self.changed = Signal()
        self.notified = Signal()
        self.pipelines = {
            'primary': FormPipeline(
                self.primary,
                rules=segmentRules,
                validator=validateSegment,
                scopes=segmentScopes,
            ),
            **{
                ('temp', index): TemperaturePipeline(temp, draft=self, index=index)
                for index, temp in enumerate(self.primary.temperatures)
            },
            **{
                key: FormPipeline(
                    state,
                    rules=self.rules,
                    validator=lambda state, scope: validateGroup(state, self, scope),
                    scopes=segmentScopes + ('period',),
                )
                for key, state in self.groups.items()
            },
        }

        for pipeline in self.pipelines.values():
            pipeline.changed.connect(self.changed.emit)
            pipeline.notified.connect(self.notified.emit)

    def groupDurations(self, state, text):
        if not (
            state.isFieldAcceptable('period', text)
            and self.primary.period
            and self.primary.durations is not None
        ):
            return None

        if state.indicator == 'FM':
            time = parseTime(text, self.primary.durations[0])
            return (time, time)

        return parsePeriod(text, self.primary.durations[0])

    def rules(self, state, previous, changed, source):
        segmentRules(state, previous, changed, source)
        if state.indicator != 'FM' and source == 'user' and 'period' in changed:
            primaryDurations = self.primary.durations if self.primary.period else None
            autoComplete = self.autoComplete() if callable(self.autoComplete) else bool(self.autoComplete)
            state.period = groupPeriodRules(
                state.period,
                previous.period,
                window=self.groupDurations(state, state.period),
                primaryDurations=primaryDurations,
                indicator=state.indicator,
                spec=self.spec,
                autoComplete=autoComplete,
                parseWindow=lambda text: self.groupDurations(state, text),
            )
        if 'period' in changed:
            state.durations = self.groupDurations(state, state.period)

    def taf(self):
        """The report the current offset points at."""
        return CurrentTaf(self.spec, time=self.now(), offset=self.offset)

    def prev(self):
        """Step one report back, no further than -2."""
        self.offset = max(self.offset - 1, -2)

    def hasPrevious(self):
        return self.offset > -2

    def toCurrent(self):
        """Back to the window the clock is in now."""
        self.offset = 0

    def isBackdated(self):
        return self.offset != 0

    def toggle(self, family, number):
        """Select or deselect one change group, returning an error code or None.

        Three rules, in this order: at most 5 groups selected; a family selected
        from the front and contiguously; deselecting a group also drops the
        later groups of its family. The caller turns the code into wording.

        """
        if (family, number) in self.selected:
            # The cascade: dropping BECMG2 drops BECMG3 with it.
            self.selected = {group for group in self.selected
                             if group[0] != family or group[1] < number}
            return

        if len(self.selected) >= 5:
            return 'too_many_groups'

        if number > 1 and (family, number - 1) not in self.selected:
            return 'group_not_contiguous'

        self.selected.add((family, number))

    def selectedKeys(self):
        """The (family, number) pairs in this report, ordered FM / BECMG / TEMPO.

        Keys, not groups: `groups` is the map from a key to the state behind it,
        so this is the "which ones" half and `selectedStates()` is the other.
        """
        order = tuple(self.families)
        return tuple(sorted(self.selected,
                            key=lambda group: (order.index(group[0]), group[1])))

    def selectedStates(self, family=None):
        """The states of the selected groups, in reporting order."""
        return [self.groups[key] for key in self.selectedKeys()
                if family is None or key[0] == family]

    def validate(self):
        """Validate the primary segment, temperatures, and all selected groups."""
        if self.primary.modifier == 'CNL':
            return []

        messages = []
        messages.extend(self.pipelines['primary'].validate())
        for index in range(len(self.primary.temperatures)):
            messages.extend(self.pipelines[('temp', index)].validate(cascade=False))

        selected = self.selectedKeys()
        for key in selected:
            for scope in ('gust', 'weather', 'cloud3', 'cloud2', 'cloud1', 'cb'):
                messages.extend(self.pipelines[key].validate(scope))
        for key in selected:
            messages.extend(self.pipelines[key].validate('period'))
        return messages

    def compose(self):
        """The message this draft is: its own heading and body, no widgets.

        This is the draft answering the third criterion -- delete every control
        and the report is still here. Where the composed message goes stays
        with the caller.
        """
        primary = self.primary
        heading = composeHeading(self.spec, self.bulletinNumber,
                                 primary.icao, primary.accepted('date'), primary.accepted('sequence'))

        return Taf(type=heading[0:2], heading=heading,
                   text=composeBody(primary, self.selectedStates()))

    def isAcceptable(self):
        """Whether this report could be sent as it stands."""
        return (self.primary.isAcceptable()
                and all(state.isAcceptable() for state in self.selectedStates()))

    def clear(self):
        """Empty the whole draft: back to the current window, nothing kept.

        The data is cleared here rather than in the widgets so that drawing can
        be a plain render -- there is no half-cleared state left for a widget
        write to collect back over.
        """
        self.offset = 0
        self.discard()
        self.primary.period = ''
        self.primary.durations = None
        self.primary.modifier = None
        self.primary.sequence = ''
        for pipeline in self.pipelines.values():
            pipeline.sync(source='clear')
        self.changed.emit()

    def begin(self, period='', modifier=None, sequence=''):
        """Start the report this header belongs to.

        One header, written as one fact: a report at this period has one answer
        for period, durations, modifier and sequence. What has been typed
        survives unless the window moved -- switching the marker on the same
        window re-labels the report, it does not start another one. The caller
        does not pick between the two: the period decides.

        `offset` is left alone on purpose: stepping back one window and then
        beginning a report must not also step the window forward again.
        """
        discarded = period != self.primary.period
        if discarded:
            self.discard()

        self.primary.period = period
        self.primary.durations = self.taf().durations() if period else None
        self.primary.modifier = modifier
        self.primary.sequence = sequence

        if modifier == 'CNL':
            # A cancellation carries no change groups.
            self.selected.clear()

        if discarded:
            for pipeline in self.pipelines.values():
                pipeline.sync(source='header')
        else:
            self.pipelines['primary'].sync(source='header')
        self.changed.emit()

        return discarded

    def discard(self):
        """Throw away the report's body -- the primary and every group -- and
        which groups were selected, leaving the clock date and header for the caller."""
        date = self.primary.date
        self.selected.clear()
        self.primary.clear()
        self.primary.date = date
        for state in self.groups.values():
            state.clear()
