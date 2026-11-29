from dataclasses import dataclass, field, replace

from tafor.core.taf.spec import SpecFC


@dataclass
class TemperatureState:
    mode: str = 'max'
    value: str = ''
    time: str = ''
    schema: object = field(default=None, repr=False, compare=False)

    def accepted(self, name):
        value = getattr(self, name)
        if self.schema is None:
            return value
        return value if self.schema.isAcceptable(name, value, self) else ""

    def isFieldAcceptable(self, name, value=None):
        val = getattr(self, name) if value is None else value
        if self.schema is None:
            return bool(val)
        return self.schema.isAcceptable(name, val, self)

    def isAcceptable(self):
        return bool(self.accepted("value") and self.accepted("time"))

    def composeMessage(self):
        if not self.isAcceptable():
            return ""
        prefix = "TX" if self.mode == "max" else "TN"
        return f"{prefix}{self.accepted('value')}/{self.accepted('time')}Z"

    def clear(self):
        self.value = ""
        self.time = ""

    def snapshot(self):
        return replace(self)


@dataclass
class SegmentState:
    unit: str
    wind: str = ''
    gust: str = ''
    visibility: str = ''
    weather: str = ''
    weatherWithIntensity: str = ''
    cloud1: str = ''
    cloud2: str = ''
    cloud3: str = ''
    cb: str = ''
    isCavok: bool = False
    isNsc: bool = False
    schema: object = field(default=None, repr=False, compare=False)

    def accepted(self, name):
        value = getattr(self, name)
        if self.schema is None:
            return value
        return value if self.schema.isAcceptable(name, value, self) else ""

    def isFieldAcceptable(self, name, value=None):
        val = getattr(self, name) if value is None else value
        if self.schema is None:
            return bool(val)
        return self.schema.isAcceptable(name, val, self)

    @property
    def clouds(self):
        # Every layer, the CB one included. A CB layer is an independent
        # phenomena layer, marked by its 'CB' suffix: ["FEW030", "BKN040CB"]
        layers = [self.accepted(name) for name in ("cloud1", "cloud2", "cloud3")]
        layers = [cloud for cloud in layers if cloud]
        cb = self.accepted("cb")
        if cb:
            layers.append(cb + "CB")
        return layers

    @clouds.setter
    def clouds(self, value):
        layers = [cloud for cloud in value if cloud and not cloud.endswith("CB")]
        cb = next((cloud[:-2] for cloud in value if cloud and cloud.endswith("CB")), "")
        self.cloud1 = layers[0] if len(layers) > 0 else ""
        self.cloud2 = layers[1] if len(layers) > 1 else ""
        self.cloud3 = layers[2] if len(layers) > 2 else ""
        self.cb = cb

    def composeWeather(self):
        wind = self.accepted("wind")
        gust = self.accepted("gust")
        visibility = self.accepted("visibility")
        weather = self.accepted("weather")
        weatherWithIntensity = self.accepted("weatherWithIntensity")

        if wind:
            winds = f"{wind}G{gust}{self.unit}" if gust else f"{wind}{self.unit}"
        else:
            winds = None

        sortedClouds = sorted(self.clouds, key=lambda c: int(c[3:6]) if len(c) >= 6 and c[3:6].isdigit() else 0)

        if self.isCavok:
            elements = [winds, "CAVOK"]
        elif self.isNsc:
            if any([weather, weatherWithIntensity]) or (visibility and visibility != '9999'):
                elements = [winds, visibility, weatherWithIntensity, weather, "NSC"]
            else:
                elements = [winds, "CAVOK"]
        else:
            elements = [winds, visibility, weatherWithIntensity, weather] + sortedClouds

        return " ".join(filter(None, elements))

    def clear(self):
        self.wind = ""
        self.gust = ""
        self.visibility = ""
        self.weather = ""
        self.weatherWithIntensity = ""
        self.cloud1 = ""
        self.cloud2 = ""
        self.cloud3 = ""
        self.cb = ""
        self.isCavok = False
        self.isNsc = False

    def snapshot(self):
        return replace(self)


@dataclass
class PrimaryState(SegmentState):
    icao: str = ''
    spec: object = SpecFC
    date: str = ''
    period: str = ''
    durations: object = None  # (start, end) datetime tuple, derived from period
    modifier: object = None  # None (normal report), 'AMD', 'COR' or 'CNL'
    sequence: str = ''
    temperatures: list = field(default_factory=list)  # List of TemperatureState, in reporting order

    def addTemperature(self, state):
        """Register a temperature group's state.

        A group registers itself as it is built, so the message composes from
        this list without the primary report knowing how many groups there are
        or what they look like.
        """
        self.temperatures.append(state)

    def snapshot(self):
        return replace(self, temperatures=[t.snapshot() for t in self.temperatures])

    def isAcceptable(self):
        date = self.accepted("date")
        sequence = self.accepted("sequence")
        if self.modifier == "CNL":
            return bool(self.icao and date and self.period and sequence)

        headerOk = bool(self.icao and date and self.period)

        hasWind = bool(self.accepted("wind"))
        hasClouds = bool(self.clouds)
        weatherOk = hasWind and (self.isCavok or self.isNsc or (bool(self.accepted("visibility")) and hasClouds))

        tempsOk = all(t.isAcceptable() for t in self.temperatures)

        sequenceOk = bool(sequence) if self.modifier in ("AMD", "COR") else True

        return headerOk and weatherOk and sequenceOk and tempsOk

    def composeMessage(self):
        date = self.accepted("date")
        if self.modifier == "CNL":
            amd = "AMD"
            messages = ["TAF", amd, self.icao, date + "Z" if date else "", self.period, "CNL"]
            return " ".join(filter(None, messages))

        weatherPart = self.composeWeather()

        amd = "AMD" if self.modifier == "AMD" else ""
        cor = "COR" if self.modifier == "COR" else ""
        timez = date + "Z" if date else ""

        validTemps = [t for t in self.temperatures if t.isAcceptable()]
        sortedTemps = sorted(validTemps, key=lambda t: (0 if t.mode == "max" else 1, t.accepted("time")))
        tempTexts = [t.composeMessage() for t in sortedTemps]

        messages = ["TAF", amd, cor, self.icao, timez, self.period, weatherPart] + tempTexts
        return " ".join(filter(None, messages))

    def clear(self):
        super().clear()
        self.date = ""
        self.period = ""
        self.durations = None
        self.modifier = None
        self.sequence = ""
        for t in self.temperatures:
            t.clear()


@dataclass
class GroupState(SegmentState):
    indicator: str = 'TEMPO'  # FM, BECMG, TEMPO
    period: str = ''
    durations: object = None  # (start, end) datetime tuple

    def isAcceptable(self):
        return bool(self.accepted("period")) and bool(self.composeWeather())

    def composeMessage(self):
        weatherPart = self.composeWeather()
        period = self.accepted("period")

        if self.indicator == "FM":
            return " ".join(filter(None, [f"FM{period}", weatherPart]))
        else:
            return " ".join(filter(None, [self.indicator, period, weatherPart]))

    def clear(self):
        super().clear()
        self.period = ""
        # A derived window outliving the period it came from is a stale value
        # nobody can see; the primary resets its own, so this one does too.
        self.durations = None


@dataclass
class TrendState(SegmentState):
    isNosig: bool = False
    indicator: str = 'BECMG'  # BECMG or TEMPO, as in GroupState
    atChecked: bool = False
    fmChecked: bool = False
    tlChecked: bool = False
    period: str = ''

    @classmethod
    def fromTokens(cls, tokens, unit, intensityWeather, schema=None):
        """Read a parsed trend group's tokens into a state.

        The token vocabulary is the parser's and the state is the editor's;
        this is the one place a message becomes form state, so a load goes
        through here and populate() instead of through the widgets.

        ``intensityWeather`` is the configured phenomena that belong in the
        intensity box; the box is the one whose validator will keep them.
        """
        state = cls(unit, schema=schema)
        state.isNosig = 'nosig' in tokens

        if 'sign' in tokens:
            state.indicator = 'BECMG' if tokens['sign']['text'] == 'BECMG' else 'TEMPO'

        if 'fmtl' in tokens:
            groups = tokens['fmtl']['text'].split()
            if len(groups) == 2:
                state.fmChecked = state.tlChecked = True
                state.period = '{}/{}'.format(groups[0][2:], groups[1][2:])
            else:
                prefix, period = groups[0][:2], groups[0][2:]
                state.atChecked = prefix == 'AT'
                state.fmChecked = prefix == 'FM'
                state.tlChecked = prefix == 'TL'
                state.period = period

        if 'wind' in tokens:
            # The widget holds the digits; the unit comes from the settings.
            wind = tokens['wind']['text'].replace('MPS', '').replace('KT', '')
            if 'G' in wind:
                state.wind, state.gust = wind.split('G')
            else:
                state.wind = wind

        if 'vis' in tokens:
            state.visibility = tokens['vis']['text']

        if 'weather' in tokens:
            # Which box a phenomenon belongs in is the settings' call, not
            # the sign's: only the box that lists it will keep it on the
            # next collect(). One phenomenon per box, so a later group
            # replaces an earlier one.
            for weather in tokens['weather']['text'].split():
                if weather.lstrip('+-') in intensityWeather:
                    state.weatherWithIntensity = weather
                else:
                    state.weather = weather

        if 'cloud' in tokens:
            clouds = tokens['cloud']['text'].split()
            state.isNsc = 'NSC' in clouds
            # The CB layer is a `clouds` entry marked by its suffix; TCU
            # stays a layer, because the CB box re-suffixes with 'CB'. SKC
            # stays one too: only NSC has a box of its own.
            cloudLayers = [cloud for cloud in clouds
                           if cloud != 'NSC' and not cloud.endswith('CB')]
            cb = next((cloud for cloud in clouds if cloud.endswith('CB')), None)
            if cb:
                cloudLayers.append(cb)
            state.clouds = cloudLayers

        state.isCavok = 'cavok' in tokens
        return state

    def isAcceptable(self):
        if self.isNosig:
            return True

        weatherOk = bool(self.composeWeather())

        if any([self.atChecked, self.fmChecked, self.tlChecked]):
            return bool(self.accepted("period")) and weatherOk

        return weatherOk

    def composeMessage(self):
        if self.isNosig:
            return "NOSIG"

        weatherPart = self.composeWeather()
        period = self.accepted("period")

        messages = [self.indicator]
        if self.atChecked or self.fmChecked or self.tlChecked:
            if self.fmChecked and self.tlChecked:
                parts = period.split('/')
                if len(parts) == 2:
                    messages.append(f"FM{parts[0]} TL{parts[1]}")
            else:
                prefix = ""
                if self.atChecked: prefix = "AT"
                elif self.fmChecked: prefix = "FM"
                elif self.tlChecked: prefix = "TL"
                messages.append(f"{prefix}{period}")

        messages.append(weatherPart)
        return " ".join(filter(None, messages))

    def clear(self):
        super().clear()
        self.isNosig = False
        self.atChecked = False
        self.fmChecked = False
        self.tlChecked = False
        self.period = ""
