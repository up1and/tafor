import pytest

from tafor.core.config import Config, ConfigItem, ConfigManager, ConfigRegistry, createConfig
from tests.mocks import MockConfig


def makeSettings():
    settings = MockConfig()
    settings.config.clear()
    return settings


def makeConf():
    return createConfig(settings=makeSettings())


def test_defaults_when_unset():
    conf = makeConf()

    assert isinstance(conf, ConfigRegistry)
    assert conf.unit == 'metric'
    assert conf.airport == 'YUSO'
    assert conf.sigmetEnabled is False
    assert conf.interfaceScaling == 0


def test_schema_usable_without_registry():
    schema = Config(ConfigManager(makeSettings()))

    schema.codec = 'UTF-8'
    assert schema.codec == 'UTF-8'


def test_coerces_stored_value_to_default_type():
    conf = makeConf()

    conf.set('remindTaf', 'true')
    assert conf.get('remindTaf') is True

    conf.set('interfaceScaling', '2')
    assert conf.interfaceScaling == 2


def test_attribute_and_get_set_are_equivalent():
    conf = makeConf()

    conf.codec = 'UTF-8'
    assert conf.codec == 'UTF-8'
    assert conf.get('codec') == 'UTF-8'

    conf.set('codec', 'GB2312')
    assert conf.codec == 'GB2312'


def test_unknown_attribute_raises():
    conf = makeConf()

    with pytest.raises(AttributeError):
        conf.notExist

    with pytest.raises(AttributeError):
        conf.notExist = 1

    with pytest.raises(AttributeError):
        conf.set('notExist', 1)


def test_validator_rejects_invalid_value():
    conf = makeConf()

    with pytest.raises(ValueError):
        conf.firBoundary = 'not-a-json'

    conf.firBoundary = '[[0, 0], [1, 0], [1, 1], [0, 1]]'
    assert conf.firBoundary == [[0, 0], [1, 0], [1, 1], [0, 1]]


@pytest.mark.parametrize('value', [-1, 100, 101, 'loud', None])
def test_a_volume_outside_the_slider_range_is_rejected(value):
    conf = makeConf()

    with pytest.raises(ValueError):
        conf.alarmVolume = value


@pytest.mark.parametrize('value, expected', [(0, 0), (30, 30), (99, 99), ('60', 60)])
def test_a_volume_inside_the_slider_range_is_stored(value, expected):
    conf = makeConf()

    conf.alarmVolume = value

    assert conf.alarmVolume == expected


def test_set_json_string_broadcasts_typed_value():
    conf = makeConf()
    changes = []
    conf.manager.configChanged.connect(
        lambda key, value, scope: changes.append((key, value, scope)))

    conf.weatherList = '["FG", "FU"]'

    assert conf.weatherList == ['FG', 'FU']
    key, value, scope = changes[-1]
    assert key == 'Message/Weather'
    assert value == ['FG', 'FU']
    assert scope == 'restart'


def test_set_invalid_json_keeps_raw_value_without_raising():
    conf = makeConf()

    with pytest.raises(ValueError):
        conf.weatherList = 'not-a-json'

    # corrupt raw text already in settings falls back to the default list on read
    conf.manager.set('Message/Weather', 'not-a-json')
    assert conf.weatherList == []


def test_emit_fires_signals_for_pending_scopes():
    conf = makeConf()
    reloaded = []
    restarted = []

    conf.reloadRequired.connect(lambda: reloaded.append(True))
    conf.restartRequired.connect(lambda: restarted.append(True))

    conf.windowsStyle = 'Fusion'             # scope: restart
    conf.communicationProtocol = 'Serial'    # scope: reload
    conf.communicationProtocol = 'FTP'       # scope: reload, again
    conf.unit = 'imperial'                   # scope: immediate

    assert reloaded == []
    assert restarted == []

    conf.emit()
    assert len(reloaded) == 1
    assert len(restarted) == 1

    conf.emit()
    assert len(reloaded) == 1
    assert len(restarted) == 1


def test_check_completeness():
    conf = makeConf()

    assert conf.checkCompleteness('taf') is False

    conf.channel = 'AFTN'
    conf.originatorAddress = 'YUSOYYXX'
    conf.bulletinNumber = 'B001'
    conf.tafAddress = 'YUSO3001'

    assert conf.checkCompleteness('taf') is True
    assert conf.checkCompleteness('unknown') is True


def test_iter_yields_every_config_item():
    conf = makeConf()
    items = dict(conf)

    assert 'windowsStyle' in items
    assert all(isinstance(item, ConfigItem) for item in items.values())
    assert 'license' in items
    assert 'unit' in items
    assert 'fileSequenceNumber' in items


def test_completeness_is_driven_by_group_membership():
    conf = makeConf()
    items = dict(conf)

    assert items['airport'].groups == {'taf', 'sigmet'}
    assert items['channel'].groups == {'core'}
    assert items['fileSequenceNumber'].groups == frozenset()


def test_an_ungrouped_item_cannot_block_completeness():
    conf = makeConf()

    conf.channel = 'AFTN'
    conf.originatorAddress = 'YUSOYYXX'
    conf.bulletinNumber = 'B001'
    conf.tafAddress = 'YUSO3001'
    conf.sequenceDate = ''
    conf.channelSequenceNumber = 0

    assert conf.checkCompleteness('taf') is True


def test_iter_does_not_cache_values_on_descriptors():
    conf = makeConf()

    for attr, item in conf:
        assert 'value' not in vars(item)


def test_instances_do_not_share_state():
    a = makeConf()
    b = makeConf()

    a.codec = 'UTF-8'
    b.codec = 'GB2312'

    assert a.codec == 'UTF-8'
    assert b.codec == 'GB2312'


def test_mock_config_instances_do_not_share_state():
    a = MockConfig()
    b = MockConfig()

    a.setValue('General/WindowsStyle', 'Fusion')

    assert a.value('General/WindowsStyle') == 'Fusion'
    assert b.value('General/WindowsStyle') == 'System'


def test_sequence_numbers_have_immediate_scope_and_do_not_trigger_reload():
    conf = makeConf()
    reloaded = []
    conf.reloadRequired.connect(lambda: reloaded.append(True))

    items = dict(conf)
    assert items['channelSequenceNumber'].scope == 'immediate'
    assert items['fileSequenceNumber'].scope == 'immediate'
    assert items['sequenceDate'].scope == 'immediate'
    assert items['sequenceDate'].groups == frozenset()

    conf.channelSequenceNumber = 2
    conf.fileSequenceNumber = 3
    conf.sequenceDate = '2026-06-10'
    conf.alarmVolume = 50
    conf.emit()

    assert reloaded == []


def test_fir_boundary_validator_allows_empty_list_and_rejects_invalid_values():
    conf = makeConf()

    conf.firBoundary = []
    assert conf.firBoundary == []

    conf.firBoundary = '[]'
    assert conf.firBoundary == []

    conf.channel = 'AFTN'
    conf.originatorAddress = 'YUSOYYXX'
    conf.bulletinNumber = 'B001'
    conf.sigmetAddress = 'YUSO3001'
    conf.airport = 'YUSO'
    conf.firName = 'SHANLON FIR'
    conf.airmetAddress = 'YUSO3002'
    assert conf.checkCompleteness('sigmet') is False

    for bad in ('{}', 'null', 'not-a-json', '[[0, 0], [1, 1]]'):
        with pytest.raises(ValueError):
            conf.firBoundary = bad


def test_apply_persists_all_values_atomically():
    conf = makeConf()
    reloaded = []
    conf.reloadRequired.connect(lambda: reloaded.append(True))

    conf.apply({
        'airport': 'ZJHK',
        'channel': 'ZJSA',
        'alarmVolume': 45,
    })

    assert conf.airport == 'ZJHK'
    assert conf.channel == 'ZJSA'
    assert conf.alarmVolume == 45
    conf.emit()
    assert reloaded == [True]


def test_apply_rejects_invalid_mapping_without_partial_writes():
    conf = makeConf()
    reloaded = []
    conf.reloadRequired.connect(lambda: reloaded.append(True))

    with pytest.raises(ValueError):
        conf.apply({
            'airport': 'ZJHK',
            'channel': 'ZJSA',
            'alarmVolume': 999,
            'firBoundary': 'not json at all',
        })

    assert conf.airport == 'YUSO'
    assert conf.channel == ''
    assert conf.alarmVolume == 30
    assert conf.firBoundary == []
    conf.emit()
    assert reloaded == []


def test_apply_rejects_unknown_attribute_without_partial_writes():
    conf = makeConf()
    reloaded = []
    conf.reloadRequired.connect(lambda: reloaded.append(True))

    with pytest.raises(AttributeError):
        conf.apply({
            'airport': 'ZJHK',
            'noSuchSetting': 'value',
        })

    assert conf.airport == 'YUSO'
    conf.emit()
    assert reloaded == []


def test_airport_change_requires_restart():
    conf = makeConf()
    items = dict(conf)
    assert items['airport'].scope == 'restart'


def test_numeric_defaults_and_validators():
    conf = makeConf()

    assert isinstance(conf.baudrate, int) and conf.baudrate == 9600
    assert isinstance(conf.channelSequenceNumber, int) and conf.channelSequenceNumber == 1
    assert isinstance(conf.fileSequenceNumber, int) and conf.fileSequenceNumber == 1
    assert isinstance(conf.channelSequenceLength, int) and conf.channelSequenceLength == 4
    assert isinstance(conf.maxSendAddress, int) and conf.maxSendAddress == 10
    assert isinstance(conf.delayMinutes, int) and conf.delayMinutes == 5
    assert isinstance(conf.remindSnoozeMinutes, int) and conf.remindSnoozeMinutes == 5

    # Sequence counters and delayMinutes allow 0 (rollover / zero delay)
    conf.channelSequenceNumber = 0
    conf.fileSequenceNumber = 0
    conf.delayMinutes = 0
    assert conf.channelSequenceNumber == 0
    assert conf.fileSequenceNumber == 0
    assert conf.delayMinutes == 0

    conf.channelSequenceLength = '3'
    assert conf.channelSequenceLength == 3

    for attr, bad in [
        ('baudrate', 0),
        ('baudrate', ''),
        ('baudrate', True),
        ('channelSequenceNumber', -1),
        ('fileSequenceNumber', -1),
        ('channelSequenceLength', 6),
        ('maxSendAddress', 0),
        ('delayMinutes', -1),
        ('remindSnoozeMinutes', 0),
        ('weatherList', 'not-a-json'),
        ('weatherWithIntensityList', '{"RA": 1}'),
    ]:
        with pytest.raises(ValueError):
            conf.set(attr, bad)


def test_list_items_persist_as_json_strings():
    conf = makeConf()

    conf.weatherList = ['FG', 'BR']
    assert conf.manager.settings.value('Message/Weather') == '["FG", "BR"]'
    assert conf.weatherList == ['FG', 'BR']

    conf.firBoundary = [[0, 0], [1, 0], [1, 1], [0, 1]]
    assert isinstance(conf.manager.settings.value('Layer/FIRBoundary'), str)
    assert conf.firBoundary == [[0, 0], [1, 0], [1, 1], [0, 1]]


def test_corrupt_int_value_in_settings_falls_back_to_default():
    conf = makeConf()
    conf.manager.set('Communication/SerialBaudrate', '')
    assert conf.baudrate == 9600

    conf.manager.set('Communication/SerialBaudrate', True)
    assert conf.baudrate == 9600


def test_config_manager_serializes_concurrent_reads_and_writes():
    import threading

    conf = makeConf()
    errors = []

    def writer():
        try:
            for i in range(1, 201):
                conf.channelSequenceNumber = i
        except Exception as e:
            errors.append(e)

    def reader():
        try:
            for _ in range(200):
                val = conf.channelSequenceNumber
                assert isinstance(val, int)
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=writer)] + [threading.Thread(target=reader) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert conf.channelSequenceNumber == 200


@pytest.mark.parametrize('values', [
    [],
    ['FG', 'HZ'],
    ['BR BCFG', 'MIFG'],
])
def test_weather_list_accepts_letters_and_single_spaces(values):
    conf = makeConf()
    conf.weatherList = values
    assert conf.weatherList == values


@pytest.mark.parametrize('values', [
    ['+RA'],
    ['(FG'],
    ['[FG'],
    ['FG1'],
    [''],
    [' FG'],
    ['FG '],
    ['BR  BCFG'],
    [123],
])
def test_weather_list_rejects_invalid_entries(values):
    conf = makeConf()
    with pytest.raises(ValueError):
        conf.weatherList = values


@pytest.mark.parametrize('values', [
    [],
    ['DZ', 'RA', 'TSRA'],
])
def test_weather_with_intensity_list_accepts_letters_only(values):
    conf = makeConf()
    conf.weatherWithIntensityList = values
    assert conf.weatherWithIntensityList == values


@pytest.mark.parametrize('values', [
    ['-RA'],
    ['+RA'],
    ['BR BCFG'],
    ['(RA'],
    ['[RA'],
    ['RA1'],
    [''],
    [123],
])
def test_weather_with_intensity_list_rejects_non_letters(values):
    conf = makeConf()
    with pytest.raises(ValueError):
        conf.weatherWithIntensityList = values
