import datetime
import logging

from tafor.core.events import Event
from tafor.core.geometry.projection import UnsupportedProjection, WebMercator, proj
from tafor.core.license import LicenseService
from tafor.core.parsers import MetarParser, SigmetParser
from tafor.core.taf.spec import CurrentTaf, SpecFC, SpecFT24, SpecFT30
from tafor.core.telegram.channels import counterKey
from tafor.core.utils.time import utcnow


logger = logging.getLogger('tafor.states')


class Layer:
    """One map overlay fetched from the layer source.

    Lives here rather than in utils: it is the element LayerState holds and
    LayerService reads, so the data class sits with its state and service.
    """

    def __init__(self, layers=None):
        if layers is None:
            layers = {}

        self.image = layers.get('image', None)
        self.name = layers.get('name', 'Untitled')
        extent = layers.get('extent', [])
        if isinstance(extent, (list, tuple)) and len(extent) == 4 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in extent
        ):
            self.extent = list(extent)
        else:
            self.extent = []
        self.proj = layers.get('proj', '')
        self.overlay = layers.get('overlay', 'standalone')
        self._updated = layers.get('updated', None)

    def __bool__(self):
        return self.image is not None

    def __repr__(self):
        return '<Layer {} ({}) {}>'.format(self.name, self.overlay, self._updated)

    def updatedTime(self):
        fmt = '%a, %d %b %Y %H:%M:%S GMT'
        try:
            return datetime.datetime.strptime(self._updated, fmt)
        except Exception:
            return None


class RemoteMessageState:
    def __init__(self):
        self.messages = {}


class CurrentSigmetState:
    def __init__(self):
        self.sigmets = []


class LayerState:
    def __init__(self):
        self.layers = []
        self.layerExtend = []
        self.selected = []


class TafMonitorState:
    """The database facts the TAF monitor was last refreshed with.

    Only facts live here. ``isExpired`` and ``shouldRemind`` depend on the
    clock, so they are computed when read; caching them made the monitor
    advance only when the remote feed happened to change.
    """

    def __init__(self):
        self.period = ''
        self.message = None
        self.confirmed = False
        self.cancelled = False


class SigmetMonitorState:
    def __init__(self):
        self.entries = {}
        self.aheadMinutes = 20


class NotificationState:
    def __init__(self):
        self.message = None
        self.validation = False
        self.created = utcnow()
        self.previous = ''


class RemoteMessageService:
    def __init__(self, state, event):
        self.state = state
        self.event = event

    def message(self):
        return dict(self.state.messages)

    def setState(self, values):
        """Publish a batch the repository has already committed.

        Callers establish that the batch is new and store it first, so this
        state always describes what is in the database -- never a payload
        that failed to save.
        """
        self.state.messages = dict(values)
        self.event.messagesStored.emit()


class SigmetFilter:

    def __init__(self, category=None, designator=None, includeCancelled=False):
        self.category = category
        self.designator = designator
        self.includeCancelled = includeCancelled

    def designators(self):
        if self.designator:
            return [self.designator]

        if self.category == 'SIGMET':
            return ['WS', 'WC', 'WV']

        if self.category == 'AIRMET':
            return ['WA']

        return []


class CurrentSigmetService:
    def __init__(self, state, event):
        self.state = state
        self.event = event

    def setState(self, values):
        oldTexts = [s.text for s in self.state.sigmets]
        newTexts = [s.text for s in values]
        self.state.sigmets = list(values)

        if set(oldTexts) == set(newTexts):
            return False

        self.event.currentSigmetChanged.emit()
        return True

    def filterSigmets(self, sigmetFilter=None):
        sigmetFilter = sigmetFilter or SigmetFilter()

        if sigmetFilter.includeCancelled:
            candidates = self.state.sigmets
        else:
            candidates = [s for s in self.state.sigmets if not s.isCnl()]

        designators = sigmetFilter.designators()
        if designators:
            candidates = [s for s in candidates if s.type in designators]

        return list(candidates)


class LayerService:
    def __init__(self, state, event, conf):
        self.state = state
        self.event = event
        self.conf = conf

    @property
    def selected(self):
        return self.state.selected

    def setLayer(self, layerData):
        # A fetch that brings the same pictures changes nothing on screen.
        # Keep the fresh instances, but compare the drawn content -- name,
        # overlay, projection, extent and image -- to decide what to announce.
        def contentKey(layer):
            return (layer.name, layer.overlay, layer.proj, tuple(layer.extent), layer.image)

        layers = [Layer(data) for data in layerData]
        names = {layer.name for layer in layers}

        # The selection is an invariant of this service, not something the
        # menu repairs while rendering: a fetch that drops the selected layer
        # also picks the replacement, before anyone is notified.
        selected = [name for name in self.state.selected if name in names]
        if layers and not selected:
            selected = [self.defaultLayerName(layers)]

        contentChanged = [contentKey(layer) for layer in layers] != [
            contentKey(layer) for layer in self.state.layers
        ]
        selectionChanged = selected != self.state.selected

        self.state.layers = layers
        self.state.selected = selected

        # The pictures and the selection they normalise travel together: the
        # handler rebuilds the menu from the new names and reads the new
        # selection, so one notification covers both.
        if contentChanged or selectionChanged:
            self.event.layersChanged.emit()

    def defaultLayerName(self, layers):
        for layer in layers:
            if layer.overlay == 'standalone':
                return layer.name

        return layers[0].name

    def setState(self, values):
        # The display switches are view state; only the selection is a service
        # field, and a write that changes it redraws the backgrounds.
        if 'selected' not in values:
            return

        selected = list(values['selected'])
        if selected == self.state.selected:
            return

        self.state.selected = selected
        self.event.layersChanged.emit()

    def getLayers(self):
        return list(self.state.layers)

    def findLayer(self, layerName):
        for layer in self.state.layers:
            if layer.name == layerName:
                return layer

    def currentLayers(self):
        layers = []
        for layer in self.state.layers:
            if layer.name in self.state.selected:
                layers.append(layer)

        layers.sort(key=lambda x: x.overlay == 'mixed')
        return layers

    def currentStandaloneLayer(self):
        for layer in self.state.layers:
            if layer.name in self.state.selected and layer.overlay == 'standalone':
                return layer

    def groupLayers(self):
        layers = {}
        for layer in self.state.layers:
            if layer.overlay not in layers:
                layers[layer.overlay] = []

            layers[layer.overlay].append(layer)

        return layers

    def canStack(self, layerName):
        layer = self.findLayer(layerName)
        if not layer:
            return False

        standalone = self.currentStandaloneLayer()
        return not standalone or layer.proj == standalone.proj

    def filterSelected(self, selected):
        layers = [layer for name in selected if (layer := self.findLayer(name))]
        standalone = next((layer for layer in layers if layer.overlay == 'standalone'), None)
        return [
            layer.name for layer in layers
            if layer.overlay == 'standalone' or not standalone or layer.proj == standalone.proj
        ]

    def maxExtent(self):
        extents = [
            layer.extent for layer in self.state.layers
            if isinstance(layer.extent, (list, tuple)) and len(layer.extent) == 4
        ]
        if not extents:
            return []

        return [
            min(e[0] for e in extents),
            min(e[1] for e in extents),
            max(e[2] for e in extents),
            max(e[3] for e in extents)
        ]

    def boundaries(self):
        boundary = self.conf.firBoundary
        if not isinstance(boundary, list):
            return []

        return boundary

    def projection(self):
        """The projection the canvas draws with.

        A setting the geometry layer cannot serve falls back to Web Mercator
        rather than leaving the canvas without a plane. The setting itself is
        left untouched: writing the fallback back would replace what the user
        typed with something they did not, and the next version may well be
        able to serve it.
        """
        try:
            return proj(self.conf.projection)

        except UnsupportedProjection as e:
            logger.warning('Cannot serve the projection %r (%s), using Web Mercator',
                           self.conf.projection, e)
            return WebMercator()

    def refreshLayers(self):
        self.event.layerRefreshRequested.emit()


class TafMonitorService:
    """The TAF monitor's rules, read against the current clock.

    ``setState`` stores what the repository found; every predicate below
    combines that snapshot with the wall clock, so no data event is needed for
    an overdue report to become overdue.
    """

    def __init__(self, state, conf):
        self.state = state
        self.conf = conf

    def setState(self, values):
        before = self.snapshotKey()
        for key, value in values.items():
            if hasattr(self.state, key):
                setattr(self.state, key, value)
        return before != self.snapshotKey()

    def snapshotKey(self):
        message = self.state.message
        return (
            self.state.period,
            self.state.confirmed,
            self.state.cancelled,
            None if message is None else (message.id, message.text),
        )

    def isCurrent(self, window):
        """Whether the snapshot was read for the window the clock is in now."""
        return self.state.period == window.period()

    @property
    def spec(self):
        index = self.conf.tafSpec or 0
        if int(index) == 1:
            return SpecFT24
        if int(index) == 2:
            return SpecFT30
        return SpecFC

    @property
    def message(self):
        window = CurrentTaf(self.spec)
        return self.state.message if self.isCurrent(window) else None

    def shouldRemind(self):
        window = CurrentTaf(self.spec)
        if not self.isCurrent(window):
            return False
        return (
            window.isExpired(5)
            and self.state.message is None
            and not self.state.cancelled
        )

    def isExpired(self):
        window = CurrentTaf(self.spec)
        if not self.isCurrent(window):
            return False
        return (
            window.isExpired(self.conf.delayMinutes)
            and not self.state.confirmed
            and not self.state.cancelled
        )

    def period(self):
        return CurrentTaf(self.spec).period()


class SigmetMonitorService:
    def __init__(self, state, event):
        self.state = state
        self.event = event

    @property
    def entries(self):
        return self.state.entries

    def add(self, uuid, text, time):
        # Without a validity window there is no moment to remind about;
        # outdate() subtracts from time and would choke on None.
        if time is None:
            return
        self.state.entries[uuid] = {'text': text, 'time': time}

    def update(self, uuid, time):
        if uuid in self.state.entries:
            self.state.entries[uuid]['time'] = time

    def remove(self, uuid):
        self.state.entries.pop(uuid, None)

    def outdate(self):
        now = utcnow()
        outdates = []
        for uuid, value in self.state.entries.items():
            if (
                value['time'] - datetime.timedelta(minutes=self.state.aheadMinutes)
                < now
            ):
                outdates.append(
                    {'uuid': uuid, 'text': value['text'], 'time': value['time']}
                )
        return outdates

    def updateReminders(self, message):
        """Align reminders with a sent message: a cancel drops the matching
        reminder, anything else adds one expiring when the message expires.

        The target is matched by the parser's identity key, the same one the
        repository uses to decide what is still current -- one rule for what
        "the report this cancels" means, not a second copy that drifts.
        """
        sig = SigmetParser(message.text, created=message.created)
        if message.isCnl():
            target = sig.cancelledIdentity()
            for uuid, value in list(self.state.entries.items()):
                if target is not None and value['text'].identity() == target:
                    self.remove(uuid=uuid)
        else:
            self.add(uuid=message.uuid, text=sig, time=sig.expired())


class NotificationService:
    def __init__(self, state, event, conf):
        self.state = state
        self.event = event
        self.conf = conf

    def setState(self, values):
        oldMessage = self.state.message
        oldValidation = self.state.validation

        for key, value in values.items():
            if hasattr(self.state, key):
                setattr(self.state, key, value)

        if oldMessage != self.state.message or oldValidation != self.state.validation:
            self.state.created = utcnow()
            self.event.notificationChanged.emit(self.category())

    def clear(self):
        self.setState({'message': None})

    def category(self):
        message = self.state.message

        if not message:
            return 'CUSTOM'

        if message.startswith('METAR'):
            return 'METAR'
        elif message.startswith('SPECI'):
            return 'SPECI'
        elif 'AIRMET' in message:
            return 'AIRMET'
        elif 'SIGMET' in message:
            return 'SIGMET'

        return 'CUSTOM'

    def parser(self):
        message = self.state.message

        if not message:
            return None

        category = self.category()

        if category in ['SIGMET', 'AIRMET']:
            return SigmetParser(message)

        if category in ['METAR', 'SPECI']:
            return MetarParser(
                message,
                trendOnly=True,
                previous=self.state.previous,
                visHas5000=self.conf.visHas5000,
                cloudHeightHas450=self.conf.cloudHeightHas450,
                weakPrecipitationVerification=self.conf.weakPrecipitationVerification,
            )

        return None

    def created(self):
        return self.state.created

    def validation(self):
        return self.state.validation

    def message(self):
        return self.state.message


class NotificationManager:
    def __init__(self, states, event, conf):
        self.event = event
        self.metar = NotificationService(states.get('metar'), event, conf)
        self.sigmet = NotificationService(states.get('sigmet'), event, conf)


class SequenceService:
    """Runtime policy for the transmission counters.

    The counters and their UTC date live in config because they outlive the
    process, so a restart on a new UTC day still rolls them over before the
    first dispatch. Owns preview(), rollover(), advance(), and reset(), keeping
    day-boundary checks in one place.
    """

    def __init__(self, conf):
        self.conf = conf
        if self.checkpoint() is None:
            self.conf.sequenceDate = utcnow().date().isoformat()

    def checkpoint(self):
        raw = self.conf.sequenceDate
        if not raw or not isinstance(raw, str):
            return None
        try:
            return datetime.date.fromisoformat(raw)
        except ValueError:
            return None

    def preview(self):
        last = self.checkpoint()
        if last is None or utcnow().date() > last:
            return 1, 1
        return self.conf.channelSequenceNumber, self.conf.fileSequenceNumber

    def rollover(self):
        today = utcnow().date()
        last = self.checkpoint()
        if last is not None and today <= last:
            return False

        self.reset()
        return True

    def reset(self):
        self.conf.channelSequenceNumber = 1
        self.conf.fileSequenceNumber = 1
        self.conf.sequenceDate = utcnow().date().isoformat()

    def advance(self, protocol, number, generated):
        """Advance the counter for ``protocol`` when the dispatch belongs to today.

        A read (settings, RPC state) may have rolled the counters over while
        this job was on the wire. Its number belongs to its dispatch day,
        which the telegraph has carried since generation; settling it must
        not advance the new day's series.
        """
        if generated.date() != utcnow().date():
            return False

        self.conf.set(counterKey(protocol), number)
        return True


class AppContext:

    def __init__(self, conf):
        # Shared event bus
        self.event = Event()

        # Create states
        remoteMessageState = RemoteMessageState()
        currentSigmetState = CurrentSigmetState()
        layerState = LayerState()
        tafMonitorState = TafMonitorState()
        sigmetMonitorState = SigmetMonitorState()
        notificationStates = {
            'metar': NotificationState(),
            'sigmet': NotificationState(),
        }

        # Create services with injected state, event and config
        self.message = RemoteMessageService(remoteMessageState, self.event)
        self.current = CurrentSigmetService(currentSigmetState, self.event)
        self.layer = LayerService(layerState, self.event, conf)
        self.taf = TafMonitorService(tafMonitorState, conf)
        self.sigmet = SigmetMonitorService(sigmetMonitorState, self.event)
        self.notification = NotificationManager(notificationStates, self.event, conf)
        self.sequence = SequenceService(conf)

        # Utilities
        self.license = LicenseService(conf)


def createContext(conf):
    """Build an AppContext over the given config."""
    return AppContext(conf)
