from dataclasses import dataclass, field, replace

from tafor.core.geometry.coordinate import calcPosition, directionDegrees
from tafor.core.sigmet.compose import composeBody
from tafor.core.utils.time import parseTime


@dataclass
class MessageState:
    designator: str = 'WS'
    area: str = ''
    sign: str = ''
    sequence: str = ''
    beginningTime: str = ''
    endingTime: str = ''
    icao: str = ''
    durations: object = None
    schema: object = field(default=None, repr=False, compare=False)

    def snapshot(self):
        return replace(self)

    def accepted(self, name):
        value = getattr(self, name)
        if self.schema is None:
            return value
        return value if self.schema.isAcceptable(name, value, self) else ''

    def isFieldAcceptable(self, name, value=None):
        val = getattr(self, name) if value is None else value
        if self.schema is None:
            return bool(val)
        return self.schema.isAcceptable(name, val, self)

    def composeHeader(self):
        return '{} {} {} VALID {}/{} {}-'.format(
            self.area, self.sign, self.sequence,
            self.beginningTime, self.endingTime, self.icao,
        )

    def hasAcceptableHeader(self):
        return bool(
            self.area
            and self.sign
            and self.accepted('sequence')
            and self.accepted('beginningTime')
            and self.accepted('endingTime')
            and self.icao
        )

    def clear(self):
        """Empty the header and derived durations while preserving ``designator``."""
        self.area = ''
        self.sign = ''
        self.sequence = ''
        self.beginningTime = ''
        self.endingTime = ''
        self.icao = ''
        self.durations = None


@dataclass
class SigmetState(MessageState):
    unit: str = 'KMH'
    comeFrom: str = ''
    observedTime: str = ''
    flightLevelFormat: str = ''
    flightLevelBase: str = ''
    flightLevelTop: str = ''
    direction: str = ''
    speed: str = ''
    intensityChange: str = ''
    forecastTime: str = ''
    hasForecast: bool = False
    mode: str = 'polygon'

    def observation(self):
        observedTime = self.accepted('observedTime')
        if self.comeFrom == 'OBS':
            return 'OBS AT {}Z'.format(observedTime) if observedTime else ''
        else:
            return '{} AT {}Z'.format(self.comeFrom, observedTime) if observedTime else self.comeFrom

    def movement(self):
        if self.direction == 'STNR':
            return self.direction

        speed = self.accepted('speed')
        if not speed:
            return None

        return 'MOV {movement} {speed}{unit}'.format(
            movement=self.direction,
            speed=int(speed),
            unit=self.unit,
        )

    def flightLevel(self):
        format = self.flightLevelFormat
        base = self.accepted('flightLevelBase')
        top = self.accepted('flightLevelTop')

        if base:
            base = str(int(base)).zfill(3)

        if top:
            top = str(int(top)).zfill(3)

        text = ''
        if not format:
            if base and top:
                text = 'FL{}/{}'.format(base, top) if all([top, base]) else ''
            else:
                text = base if base else top
                text = 'FL{}'.format(text) if text else ''

        if format in ['TOP', 'TOP ABV', 'BLW']:
            text = '{} FL{}'.format(format, top) if top else ''

        if format == 'ABV':
            text = 'ABV FL{}'.format(base) if base else ''

        if format == 'SFC':
            text = 'SFC/FL{}'.format(top) if top else ''

        return text

    def forecast(self):
        forecastTime = self.accepted('forecastTime')
        return 'FCST AT {}Z'.format(forecastTime) if forecastTime else ''

    def clear(self):
        super().clear()
        self.comeFrom = ''
        self.observedTime = ''
        self.flightLevelFormat = ''
        self.flightLevelBase = ''
        self.flightLevelTop = ''
        self.direction = ''
        self.speed = ''
        self.intensityChange = ''
        self.forecastTime = ''
        self.hasForecast = False
        self.mode = 'polygon'


@dataclass
class SigmetGeneralState(SigmetState):
    description: str = ''
    phenomenon: str = ''

    def hazard(self):
        items = [self.description, self.phenomenon]
        return ' '.join(filter(None, items))

    def composeMessage(self, fir, locations):
        hazard = self.hazard()
        observation = self.observation()
        flightLevel = self.flightLevel()
        moveState = self.movement()
        intensityChange = self.intensityChange

        items = [fir, hazard, observation, locations.get('location', ''), flightLevel]

        if self.hasForecast:
            forecast = self.forecast()
            items += [intensityChange, forecast, locations.get('forecastLocation', '')]
        else:
            items += [moveState, intensityChange]

        content = ' '.join(filter(None, items))
        return composeBody(self.composeHeader(), content)

    def isAcceptable(self):
        if not self.hasAcceptableHeader():
            return False
        if self.comeFrom == 'OBS' and not self.accepted('observedTime'):
            return False
        if self.hasForecast:
            return bool(self.hazard() and self.flightLevel() and self.forecast())
        return bool(self.hazard() and self.flightLevel() and self.movement())

    def clear(self):
        super().clear()
        self.description = ''
        self.phenomenon = ''


@dataclass
class SigmetTyphoonState(SigmetState):
    length: str = 'KM'
    phenomenon: str = ''
    name: str = ''
    currentLatitude: str = ''
    currentLongitude: str = ''
    forecastLatitude: str = ''
    forecastLongitude: str = ''
    radius: str = ''
    top: str = ''

    def hazard(self):
        items = [self.phenomenon, self.name]
        return ' '.join(filter(None, items))

    def flightLevel(self):
        top = self.accepted('top')
        return 'TOP FL{}'.format(top) if top else ''

    def forecastPosition(self):
        forecastTime = self.accepted('forecastTime')
        forecastLatitude = self.accepted('forecastLatitude')
        forecastLongitude = self.accepted('forecastLongitude')
        if not (forecastTime and forecastLatitude and forecastLongitude):
            return None

        return 'FCST AT {}Z TC CENTRE PSN {} {}'.format(
            forecastTime, forecastLatitude, forecastLongitude,
        )

    def composeMessage(self, fir, locations):
        hazard = self.hazard()
        observation = self.observation()
        position = 'PSN {latitude} {Longitude} CB {observation}'.format(
            latitude=self.accepted('currentLatitude'),
            Longitude=self.accepted('currentLongitude'),
            observation=observation,
        )
        flightLevel = self.flightLevel()
        moveState = self.movement()
        intensityChange = self.intensityChange
        forecastPosition = self.forecastPosition()

        if self.mode == 'circle':
            radius = self.accepted('radius')
            location = 'WI {radius}{unit} OF TC CENTRE'.format(
                radius=int(radius) if radius else '',
                unit=self.length,
            )
        else:
            location = locations.get('location', '')

        items = [fir, hazard, position, location, flightLevel]

        if forecastPosition:
            items += [intensityChange, forecastPosition]
        else:
            items += [moveState, intensityChange]

        content = ' '.join(filter(None, items))
        return composeBody(self.composeHeader(), content)

    def isAcceptable(self):
        if not self.hasAcceptableHeader():
            return False
        if self.comeFrom == 'OBS' and not self.accepted('observedTime'):
            return False
        if not (self.phenomenon and self.name and self.accepted('currentLatitude')
                and self.accepted('currentLongitude') and self.accepted('top')):
            return False
        if self.mode == 'circle' and not self.accepted('radius'):
            return False
        if self.hasForecast:
            return bool(self.accepted('forecastTime')
                        and self.accepted('forecastLatitude')
                        and self.accepted('forecastLongitude'))
        return bool(self.movement())

    def calcForecastPosition(self):
        currentLatitude = self.accepted('currentLatitude')
        currentLongitude = self.accepted('currentLongitude')
        speed = self.accepted('speed')
        forecastTime = self.accepted('forecastTime')
        observedTime = self.accepted('observedTime')
        beginningTime = self.accepted('beginningTime')[2:]

        if not (currentLatitude and currentLongitude and speed and forecastTime):
            return None

        if not (observedTime or beginningTime):
            return None

        if self.direction == 'STNR':
            return None

        time = parseTime(forecastTime) - parseTime(observedTime or beginningTime)
        degree = directionDegrees(self.direction)

        return calcPosition(currentLatitude, currentLongitude,
                           speed, time.seconds, degree)

    def clear(self):
        super().clear()
        self.phenomenon = ''
        self.name = ''
        self.currentLatitude = ''
        self.currentLongitude = ''
        self.forecastLatitude = ''
        self.forecastLongitude = ''
        self.radius = ''
        self.top = ''


@dataclass
class SigmetAshState(SigmetState):
    phenomenon: str = ''
    name: str = ''
    currentLatitude: str = ''
    currentLongitude: str = ''
    isEruption: bool = True

    def hazard(self):
        items = ['VA', self.phenomenon]
        if self.isEruption and self.name:
            items += ['MT', self.name]
        return ' '.join(filter(None, items))

    def composeMessage(self, fir, locations):
        hazard = self.hazard()
        observation = self.observation()
        flightLevel = self.flightLevel()
        moveState = self.movement()
        intensityChange = self.intensityChange

        if self.isEruption:
            position = 'PSN {latitude} {Longitude} VA CLD {observation}'.format(
                latitude=self.accepted('currentLatitude'),
                Longitude=self.accepted('currentLongitude'),
                observation=observation,
            )
        else:
            position = observation

        items = [fir, hazard, position, locations.get('location', ''), flightLevel]
        if self.hasForecast:
            forecast = self.forecast()
            items += [intensityChange, forecast, locations.get('forecastLocation', '')]
        else:
            items += [moveState, intensityChange]

        content = ' '.join(filter(None, items))
        return composeBody(self.composeHeader(), content)

    def isAcceptable(self):
        if not self.hasAcceptableHeader():
            return False
        if self.comeFrom == 'OBS' and not self.accepted('observedTime'):
            return False
        if self.isEruption and not (self.accepted('currentLatitude') and self.accepted('currentLongitude')):
            return False
        if self.hasForecast:
            return bool(self.flightLevel() and self.forecast())
        return bool(self.flightLevel() and self.movement())

    def clear(self):
        super().clear()
        self.phenomenon = ''
        self.name = ''
        self.currentLatitude = ''
        self.currentLongitude = ''
        self.isEruption = True


@dataclass
class SigmetCancelState(MessageState):
    cancelIndex: object = None
    cancelSequence: str = ''
    cancelBeginningTime: str = ''
    cancelEndingTime: str = ''
    candidates: list = field(default_factory=list)

    def snapshot(self):
        return replace(self, candidates=list(self.candidates))

    def resolveValid(self, key):
        """Return the valid period for a candidate row index or sequence text."""
        if isinstance(key, int):
            if 0 <= key < len(self.candidates):
                return self.candidates[key][1]
            return None

        for sequence, valid in self.candidates:
            if sequence == key:
                return valid
        return None

    def accepted(self, name):
        value = getattr(self, name)
        if name == 'cancelSequence':
            value = value.strip()
        if self.schema is None:
            return value
        return value if self.schema.isAcceptable(name, value, self) else ''

    def composeMessage(self, fir):
        cancel = 'CNL {} {} {}/{}'.format(
            self.sign,
            self.accepted('cancelSequence'),
            self.accepted('cancelBeginningTime'),
            self.accepted('cancelEndingTime'),
        )
        items = [fir, cancel]
        content = ' '.join(filter(None, items))
        return composeBody(self.composeHeader(), content)

    def isAcceptable(self):
        return (self.hasAcceptableHeader()
                and bool(self.accepted('cancelSequence')
                         and self.accepted('cancelBeginningTime')
                         and self.accepted('cancelEndingTime')))

    def clear(self):
        super().clear()
        self.cancelIndex = None
        self.cancelSequence = ''
        self.cancelBeginningTime = ''
        self.cancelEndingTime = ''
        self.candidates = []


@dataclass
class SigmetCustomState(MessageState):
    text: str = ''

    def accepted(self, name):
        if name == 'text':
            return self.text.strip()
        return super().accepted(name)

    def composeMessage(self, fir):
        items = [fir, self.accepted('text')]
        content = ' '.join(filter(None, items))
        return composeBody(self.composeHeader(), content)

    def isAcceptable(self):
        return self.hasAcceptableHeader() and bool(self.accepted('text'))

    def clear(self):
        super().clear()
        self.text = ''
