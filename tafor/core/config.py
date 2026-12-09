import json
import logging
import threading

from tafor.core.events import Signal
from tafor.core.utils.units import UnitSystem

logger = logging.getLogger('tafor.config')


def coerce(value, default):
    """Coerce ``value`` to the type of ``default``."""
    if default is None or type(value) is type(default):
        return value
    if value is None:
        raise ValueError('None is not a valid value')
    if isinstance(default, bool):
        return str(value).lower() in ('true', 't', 'yes', 'y', '1', 'on')
    if isinstance(default, int):
        if isinstance(value, (bool, float)):
            raise ValueError(f'Invalid integer value: {value!r}')
        return int(value)
    if isinstance(default, str):
        return str(value)
    if isinstance(default, (list, dict)):
        if isinstance(value, str):
            value = json.loads(value)
        if not isinstance(value, type(default)):
            raise ValueError(f'Expected {type(default).__name__}, got {type(value).__name__}')
        return value
    return value


def validateFirBoundary(boundaries):
    if not boundaries:
        return True
    from shapely.geometry import Polygon
    try:
        boundary = Polygon(boundaries)
        return boundary.is_valid and not boundary.is_empty
    except (ValueError, TypeError):
        return False


def validateVolume(value):
    """A volume is one of the slider's 100 steps, 0 to 99."""
    return 0 <= value <= 99


def isValidWeather(value, allowSpace=False):
    """Return whether ``value`` is a valid configured weather code."""
    if not isinstance(value, str):
        return False
    parts = value.split(' ') if allowSpace else (value,)
    return all(part.isascii() and part.isalpha() for part in parts)


def filterWeathers(values, allowSpace=False):
    """Return valid weather codes from ``values`` preserving order."""
    return [value for value in (values or ()) if isValidWeather(value, allowSpace=allowSpace)]


class ConfigItem:
    """Descriptor for configuration items"""
    
    def __init__(self, key, default='', scope='immediate', groups=(), validator=None):
        self.key = key
        self.default = default
        self.scope = scope
        self.validator = validator
        self.groups = frozenset(groups)
        
    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return instance.manager.get(self.key, self.default)
    
    def validate(self, value):
        try:
            typed = coerce(value, self.default)
        except (TypeError, ValueError, json.JSONDecodeError) as e:
            raise ValueError(f'Invalid value for {self.key}: {value}') from e
        if self.validator and not self.validator(typed):
            raise ValueError(f'Invalid value for {self.key}: {value}')
        return typed

    def __set__(self, instance, value):
        typed = self.validate(value)
        currentValue = instance.manager.get(self.key, self.default)
        stored = json.dumps(typed) if isinstance(self.default, (list, dict)) else typed

        instance.manager.set(self.key, stored)

        if currentValue != typed:
            instance.manager.forwardChange(self.key, typed, self.scope)
            logger.debug(f'{self.key} changed: {currentValue!r} -> {typed!r}')

    def __repr__(self):
        return f'Config<{self.key}>'


class Config:
    """
    Application configuration
    Includes general settings, validation options, message configuration, 
    communication configuration, interface configuration, monitoring configuration, and layer configuration
    """
    
    __slots__ = ('manager',)

    def __init__(self, manager):
        self.manager = manager
    
    # General settings
    windowsStyle = ConfigItem(
        'General/WindowsStyle',
        default='System',
        scope='restart'
    )
    communicationProtocol = ConfigItem(
        'General/CommunicationProtocol',
        default='AFTN',
        scope='reload'
    )
    interfaceScaling = ConfigItem(
        'General/InterfaceScaling',
        default=0,
        scope='restart'
    )
    tafSpec = ConfigItem(
        'General/TAFSpec',
        default=0,
        scope='restart'
    )
    closeToMinimize = ConfigItem(
        'General/CloseToMinimize',
        default=True
    )
    debugMode = ConfigItem(
        'General/Debug',
        default=False,
        scope='restart'
    )
    autoCompletionGroupTime = ConfigItem(
        'General/AutoCompletionGroupTime',
        default=True
    )
    
    # Validation options
    visHas5000 = ConfigItem(
        'Validation/VisHas5000',
        default=False
    )
    cloudHeightHas450 = ConfigItem(
        'Validation/CloudHeightHas450',
        default=False
    )
    weakPrecipitationVerification = ConfigItem(
        'Validation/WeakPrecipitationVerification',
        default=False
    )
    
    # Message configuration
    airport = ConfigItem(
        'Message/Airport',
        default='YUSO',
        scope='restart',
        groups=['taf', 'sigmet']
    )
    bulletinNumber = ConfigItem(
        'Message/BulletinNumber',
        scope='reload',
        groups=['taf', 'sigmet']
    )
    trendIdentifier = ConfigItem(
        'Message/TrendIdentifier',
        default='TRENDING',
        scope='reload',
        groups=['trend']
    )
    weatherList = ConfigItem(
        'Message/Weather',
        default=[],
        scope='restart',
        validator=lambda values: all(isValidWeather(v, allowSpace=True) for v in values)
    )
    weatherWithIntensityList = ConfigItem(
        'Message/WeatherWithIntensity',
        default=[],
        scope='restart',
        validator=lambda values: all(isValidWeather(v) for v in values)
    )
    firName = ConfigItem(
        'Message/FIRName',
        default='SHANLON FIR',
        scope='reload',
        groups=['sigmet']
    )
    
    # Communication configuration - Serial port settings
    port = ConfigItem(
        'Communication/SerialPort',
        default='COM1',
        groups=['core']
    )
    baudrate = ConfigItem(
        'Communication/SerialBaudrate',
        default=9600,
        groups=['core'],
        validator=lambda v: v >= 1
    )
    parity = ConfigItem(
        'Communication/SerialParity',
        default='NONE',
        groups=['core']
    )
    bytesize = ConfigItem(
        'Communication/SerialBytesize',
        default='8',
        groups=['core']
    )
    stopbits = ConfigItem(
        'Communication/SerialStopbits',
        default='1',
        groups=['core']
    )
    
    # Communication configuration - AFTN settings
    channel = ConfigItem(
        'Communication/Channel',
        scope='reload',
        groups=['core']
    )
    channelSequenceNumber = ConfigItem(
        'Communication/ChannelSequenceNumber',
        default=1,
        groups=['core'],
        validator=lambda v: v >= 0
    )
    channelSequenceLength = ConfigItem(
        'Communication/ChannelSequenceLength',
        default=4,
        scope='reload',
        groups=['core'],
        validator=lambda v: v in (3, 4, 5)
    )
    fileSequenceNumber = ConfigItem(
        'Communication/FileSequenceNumber',
        default=1,
        validator=lambda v: v >= 0
    )
    sequenceDate = ConfigItem(
        'Communication/SequenceDate',
        default=''
    )
    maxSendAddress = ConfigItem(
        'Communication/MaxSendAddress',
        default=10,
        scope='reload',
        groups=['core'],
        validator=lambda v: v >= 1
    )
    originatorAddress = ConfigItem(
        'Communication/OriginatorAddress',
        scope='reload',
        groups=['core']
    )
    tafAddress = ConfigItem(
        'Communication/TAFAddress',
        scope='reload',
        groups=['taf']
    )
    trendAddress = ConfigItem(
        'Communication/TrendAddress',
        scope='reload',
        groups=['trend']
    )
    airmetAddress = ConfigItem(
        'Communication/AIRMETAddress',
        scope='reload',
        groups=['sigmet']
    )
    sigmetAddress = ConfigItem(
        'Communication/SIGMETAddress',
        scope='reload',
        groups=['sigmet']
    )
    
    # Communication configuration - FTP settings
    ftpHost = ConfigItem(
        'Communication/FTPHost'
    )

    # Interface configuration
    rpc = ConfigItem(
        'Interface/RPC',
        default=False,
        scope='restart'
    )
    messageUrl = ConfigItem(
        'Interface/MessageURL'
    )
    layerUrl = ConfigItem(
        'Interface/LayerURL'
    )
    authToken = ConfigItem(
        'Interface/AuthToken',
        default='VGhlIFZveWFnZSBvZiB0aGUgTW9vbg=='
    )
    
    # Monitoring configuration
    delayMinutes = ConfigItem(
        'Monitor/DelayMinutes',
        default=5,
        validator=lambda v: v >= 0
    )
    alarmVolume = ConfigItem(
        'Monitor/AlarmVolume',
        default=30,
        validator=validateVolume
    )
    remindTaf = ConfigItem(
        'Monitor/RemindTAF',
        default=True
    )
    tafVolume = ConfigItem(
        'Monitor/TAFVolume',
        default=99,
        validator=validateVolume
    )
    remindTrend = ConfigItem(
        'Monitor/RemindTrend',
        default=True
    )
    trendVolume = ConfigItem(
        'Monitor/TrendVolume',
        default=99,
        validator=validateVolume
    )
    remindSigmet = ConfigItem(
        'Monitor/RemindSIGMET',
        default=True
    )
    sigmetVolume = ConfigItem(
        'Monitor/SIGMETVolume',
        default=99,
        validator=validateVolume
    )
    # Layer configuration
    projection = ConfigItem(
        'Layer/Projection',
        default='+proj=webmerc +datum=WGS84',
        scope='restart'
    )
    firBoundary = ConfigItem(
        'Layer/FIRBoundary',
        default=[],
        scope='restart',
        validator=validateFirBoundary,
        groups=['sigmet']
    )

    sigmetEnabled = ConfigItem('General/Sigmet', default=False)
    license = ConfigItem('License')
    unit = ConfigItem('General/Unit', default='metric', scope='restart')
    codec = ConfigItem('Communication/Codec', default='ASCII')
    remindSnoozeMinutes = ConfigItem('Monitor/RemindSnoozeMinutes', default=5, validator=lambda v: v >= 1)

    @property
    def units(self):
        return UnitSystem.fromConfig(self.unit)


class ConfigManager:
    """Configuration manager"""

    def __init__(self, settings):
        self.configChanged = Signal()  # emits (key, value, scope)
        self.settings = settings
        self.lock = threading.RLock()
        
    def get(self, key, default=None):
        """Get configuration value"""
        with self.lock:
            value = self.settings.value(key)
        if value is None:
            return default
        try:
            return coerce(value, default)
        except (TypeError, ValueError, json.JSONDecodeError):
            return default
    
    def set(self, key, value):
        """Set configuration value"""
        with self.lock:
            self.settings.setValue(key, value)

    def forwardChange(self, key, value, scope):
        """Receive notification from ConfigItem and forward via signal"""
        self.configChanged.emit(key, value, scope)


class ConfigRegistry(Config):
    """Runtime behavior over the config schema: change signals and completeness checks"""

    __slots__ = ('reloadRequired', 'restartRequired', '_pending')

    def __init__(self, manager):
        super().__init__(manager)
        self.reloadRequired = Signal()
        self.restartRequired = Signal()
        # List to store pending changes as (key, value, scope) tuples
        self._pending = []

        manager.configChanged.connect(self.handleChange)

    def get(self, name):
        return getattr(self, name)

    def set(self, name, value):
        setattr(self, name, value)

    def validate(self, values):
        """Validate a mapping of attribute names to values without persisting."""
        errors = {}
        for attr, value in values.items():
            item = getattr(type(self), attr, None)
            if not isinstance(item, ConfigItem):
                raise AttributeError(f'{type(self).__name__!r} object has no attribute {attr!r}')
            try:
                item.validate(value)
            except ValueError as e:
                errors[attr] = e
        return errors

    def apply(self, values):
        """Validate every item before persisting any of them."""
        errors = self.validate(values)
        if errors:
            raise ValueError('\n'.join(str(e) for e in errors.values()))

        for attr, value in values.items():
            self.set(attr, value)

    def __iter__(self):
        for attr in dir(type(self)):
            item = getattr(type(self), attr)
            if isinstance(item, ConfigItem):
                yield attr, item

    def handleChange(self, key, value, scope):
        """Store configuration changes"""
        if scope in ('reload', 'restart'):
            self._pending.append((key, value, scope))

    def emit(self):
        """Emit signals for all pending changes and clear the list"""
        hasReload = any(scope == 'reload' for _, _, scope in self._pending)
        hasRestart = any(scope == 'restart' for _, _, scope in self._pending)

        # Emit signals if needed
        if hasReload:
            self.reloadRequired.emit()

        if hasRestart:
            self.restartRequired.emit()

        self._pending.clear()

    def checkCompleteness(self, name):
        """Check if required configuration items are set"""
        groupsToCheck = {name}
        if name in ['taf', 'sigmet', 'trend']:
            groupsToCheck = {'core', name}

        for attr, item in self:
            if groupsToCheck & item.groups:
                value = getattr(self, attr)
                if value is None or (isinstance(value, (str, list, dict)) and not value):
                    return False
        return True


def createConfig(settings=None):
    """Build a ConfigRegistry with default or injected settings."""
    if settings is None:
        from PyQt5.QtCore import QSettings
        settings = QSettings('Up1and', 'Tafor')
    manager = ConfigManager(settings)
    return ConfigRegistry(manager)
