import re
import copy
import logging

from collections import OrderedDict

from tafor.core import translate
from tafor.core.utils.time import parsePeriod, parseTime, parseTimez
from tafor.core.parsers.base import ParseError, MetarGrammar, TafGrammar, joinRendered, renderTokens

logger = logging.getLogger('tafor.parser.taf')


class TafValidator:
    """Validate TAF element transitions and multi-element combinations.

    :param kwargs: options
                    * `visHas5000=True` enable 5000 m visibility threshold check
                    * `cloudHeightHas450=True` enable 450 m cloud height threshold check

    """
    grammarClass = TafGrammar

    combinationKeys = ['wind', 'vis', 'weather', 'cloud']

    def __init__(self, **kwargs):

        self.visThresholds = [150, 350, 600, 800, 1500, 3000]
        self.cloudHeightThresholds = [1, 2, 5, 10]
        self.weakPrecipitationVerification = False

        if kwargs.get('visHas5000', True):
            self.visThresholds.append(5000)

        if kwargs.get('cloudHeightHas450', True):
            self.cloudHeightThresholds.append(15)

        if kwargs.get('weakPrecipitationVerification', False):
            self.weakPrecipitationVerification = True

    def wind(self, refWind, wind):
        """Validate significant wind transitions.

        1. Forecast mean surface wind direction changes by >= 60 deg with mean speed >= 5 m/s before and/or after the change
        2. Forecast mean surface wind speed changes by >= 5 m/s
        3. Forecast gust speed changes by >= 5 m/s with mean speed >= 8 m/s before and/or after the change
        """
        pattern = self.grammarClass.wind
        refWindMatch = pattern.match(refWind)
        windMatch = pattern.match(wind)

        def splitWind(m):
            # Handle calm winds encoded as 00000MPS or 00000KT
            if m.group().startswith('00000'):
                return 360, 0, None

            direction = m.group(1)
            speed = 50 if m.group(2) == 'P49' else int(m.group(2))
            gust = m.group(3)

            if gust == 'P49':
                gust = 50
            elif gust:
                gust = int(gust)
            else:
                gust = None

            return direction, speed, gust

        refDirection, refSpeed, refGust = splitWind(refWindMatch)
        direction, speed, gust = splitWind(windMatch)

        def angle(refDirection, direction):
            # Return True if either wind direction is VRB
            if 'VRB' in (refDirection, direction):
                return True

            refDirection = int(refDirection)
            direction = int(direction)

            # Calculate the angular difference, handling wrap-around > 180 deg
            if abs(refDirection - direction) > 180:
                degree = min(refDirection, direction) + 360 - max(refDirection, direction)
            else:
                degree = abs(refDirection - direction)

            if degree < 60:
                return False

            return True

        # 1. Direction change >= 60 deg with mean speed >= 5 m/s before and/or after
        if angle(refDirection, direction) and max(refSpeed, speed) >= 5:
            return True

        # 2. Mean wind speed change >= 5 m/s
        if abs(refSpeed - speed) >= 5:
            return True

        # 3. Gust change >= 5 m/s with mean speed >= 8 m/s before and/or after
        if refGust and gust and abs(refGust - gust) >= 5 and max(refSpeed, speed) >= 8:
            return True

        if any([refGust, gust]) and None in [refGust, gust] and max(refSpeed, speed) >= 8:
            return True

        return False

    def vis(self, refVis, vis):
        """Validate significant visibility transitions.

        1. Prevailing visibility increases and reaches or passes, or decreases and passes, one or more of:
            * 150 m, 350 m, 600 m, 800 m, 1500 m, or 3000 m
            * 5000 m (when there are significant numbers of flights under VFR)
        """
        thresholds = self.visThresholds
        return self.compare(refVis, vis, thresholds)

    def compare(self, refValue, value, thresholds):
        refValue = int(refValue)
        value = int(value)
        trend = 'down' if refValue > value else 'up'

        for threshold in thresholds:
            if trend == 'up':
                if refValue < threshold <= value:
                    return True
            if trend == 'down':
                if value < threshold <= refValue:
                    return True

        return False

    def weather(self, refWeather, weather):
        """Validate significant weather phenomena transitions.

        1. Forecast onset, cessation, or change in intensity of:
            * Freezing precipitation
            * Moderate or heavy precipitation (including showers thereof)
            * Duststorm
            * Sandstorm

        2. Forecast onset or cessation of:
            * Freezing fog
            * Low drifting dust, sand, or snow
            * Blowing dust, sand, or snow
            * Thunderstorm
            * Squall
            * Funnel cloud (tornado or waterspout)
        """
        weatherWithIntensityPattern = re.compile(r'([+-])?(DZ|RA|SN|SG|PL|DS|SS|SHRA|SHSN|SHGR|SHGS|FZRA|FZDZ|TSRA|TSSN|TSPL|TSGR|TSGS|TSSH)')
        weatherPattern = re.compile(r'(SQ|PO|FC|TS|FZFG|BLSN|BLSA|BLDU|DRSN|DRSA|DRDU)')
        weakPrecipitationPattern = re.compile(r'-(DZ|RA|SN|SG|PL|SHRA|SHSN|SHGR|SHGS)')

        def condition(weather):
            # Check transition criteria based on whether light precipitation is verified
            if self.weakPrecipitationVerification:
                precipitation = weatherWithIntensityPattern.search(weather)
            else:
                precipitation = weatherWithIntensityPattern.search(weather) and not weakPrecipitationPattern.search(weather)

            return precipitation or weatherPattern.search(weather)

        if condition(weather) or condition(refWeather):

            if condition(weather) and condition(refWeather):
                refWeathers = refWeather.split()
                weathers = weather.split()
                common = set(weathers) & set(refWeathers)
                if condition(' '.join(common)):
                    return False

            return True

        return False

    def cloud(self, refCloud, cloud):
        """Validate significant cloud and vertical visibility transitions.

        1. Height of base of lowest cloud layer of BKN or OVC lifts to or passes, or lowers to or passes:
            * 30 m, 60 m, 150 m, or 300 m
            * 450 m (when there are significant numbers of flights under VFR)

        2. Amount of cloud layer or mass below 450 m changes:
            * From SCT or less to BKN or OVC
            * From BKN or OVC to SCT or less

        3. Cumulonimbus (CB) clouds are forecast to develop or dissipate

        Vertical visibility (treated as a special form of cloud):

        1. Vertical visibility increases and reaches or passes, or decreases and passes:
            * 30 m, 60 m, 150 m, or 300 m (VV001, VV002, VV005, VV010)
        """
        pattern = self.grammarClass.cloud
        thresholds = self.cloudHeightThresholds
        cloudCover = {'SKC': 0, 'FEW': 1, 'SCT': 2, 'BKN': 3, 'OVC': 4, 'VV': 4}

        refClouds = refCloud.split()
        clouds = cloud.split()

        # No change in cloud group
        if refCloud == cloud:
            return False

        # Check cumulonimbus (CB) or towering cumulus (TCU)
        cbPattern = re.compile(r'(FEW|SCT|BKN|OVC)(\d{3})(CB|TCU)')
        matches = [cbPattern.search(refCloud), cbPattern.search(cloud)]

        if any(matches):
            if all(matches):
                # CB/TCU develops, dissipates, or changes
                if matches[0].group() != matches[1].group():
                    return True
            return True

        def analyze(clouds):
            minHeight = 999
            maxCover = 0
            for c in clouds:
                m = pattern.match(c)
                if m and m.group() not in ['NSC', 'SKC']:
                    if 'VV' in m.group():
                        cov, height = m.group(4), int(m.group(5))
                    else:
                        cov, height = m.group(1), int(m.group(2))

                    if cloudCover[cov] > 2:
                        minHeight = min(minHeight, height)

                    if height < 15:
                        maxCover = max(maxCover, cloudCover[cov])

            minHeight = minHeight if minHeight < 15 else 0
            return minHeight, maxCover

        minHeight, maxCover = analyze(clouds)
        refMinHeight, refMaxCover = analyze(refClouds)

        # Height of lowest BKN or OVC cloud base passes threshold
        if any([refMinHeight, minHeight]):
            return self.compare(refMinHeight, minHeight, thresholds)

        # Amount of cloud layer below 450 m changes between <= SCT and >= BKN
        if refMaxCover > 2 and maxCover < 3 or refMaxCover < 3 and maxCover > 2:
            return True

        return False

    def cavok(self, vis, weather, cloud):
        """Validate transition to CAVOK (vis 9999, NSW, NSC)."""
        validations = [
            self.vis(vis, 9999),
            self.weather(weather, 'NSW'),
            self.cloud(cloud, 'NSC')
        ]

        return all(validations)

    def skipTurnover(self, key, ref, tokens):
        """Exempt transition check when weather change accompanies a valid visibility change."""
        return (key == 'weather'
            and tokens[key]['text'] != ref[key]['text']
            and 'vis' in tokens
            and not tokens['vis']['error'])

    def combination(self, ref, tokens):
        """Validate element-combination rules between the reference group and current tokens.

        1. Visibility and weather
            * Weather phenomena must be present when visibility <= 5000 m
            * BR and -DZ must not appear when visibility < 1000 m
            * FG and +DZ must not appear when 1000 m <= visibility <= 5000 m
            * FG, FU, BR, HZ, SA, and DU must not appear when visibility > 5000 m

        2. Weather
            * Showery precipitation (SH/TS) requires CB or TCU
            * NSW cannot coexist with other weather phenomena
            * BR, HZ, FG, and FU cannot coexist

        3. Cloud
            * Second non-CB/TCU cloud layer cannot be FEW
            * Third non-CB/TCU cloud layer cannot be FEW or SCT
        """
        mixture = copy.deepcopy(ref)
        for key in tokens:
            if key in self.combinationKeys:
                mixture[key]['text'] = tokens[key]['text']

        violations = []

        def validateVisWeather(vis, weathers):
            key = 'weather' if 'weather' in tokens else 'vis'

            if 'NSW' in weathers:
                if vis <= 5000:
                    violations.append((
                        key,
                        translate('Core', 'Weather phenomena should be present when visibility is 5000 m or less')
                    ))

            else:
                if vis < 1000 and set(weathers) & set(['BR', '-DZ']):
                    violations.append((
                        key,
                        translate('Core', 'BR and -DZ are not allowed when visibility is less than 1000 m')
                    ))

                if 1000 <= vis <= 5000 and set(weathers) & set(['FG', '+DZ']):
                    violations.append((
                        key,
                        translate('Core', 'FG and +DZ are not allowed when visibility is between 1000 m and 5000 m')
                    ))

                if vis > 5000 and set(weathers) & set(['FG', 'FU', 'BR', 'HZ', 'SA', 'DU']):
                    violations.append((
                        key,
                        translate('Core', 'FG, FU, BR, HZ, SA, and DU are not allowed when visibility is greater than 5000 m')
                    ))

        # Validate visibility and weather combinations
        if 'vis' in tokens:
            vis = int(tokens['vis']['text'])
            weathers = mixture['weather']['text'].split()

            validateVisWeather(vis, weathers)

        if 'weather' in tokens:
            weather = tokens['weather']['text']
            weathers = weather.split()
            vis = int(mixture['vis']['text'])

            validateVisWeather(vis, weathers)

            # Validate showery precipitation against convective clouds
            cloud = mixture['cloud']['text']
            if ('TS' in weather or ('SH' in weather and '-' not in weather)) and not ('CB' in cloud or 'TCU' in cloud):
                violations.append((
                    'weather',
                    translate('Core', 'Showery precipitation should include convective clouds')
                ))

            if 'NSW' in weathers and len(weathers) > 1:
                violations.append((
                    'weather',
                    translate('Core', 'NSW cannot coexist with other weather phenomena')
                ))

            incompatible = set(weathers) & set(['BR', 'HZ', 'FG', 'FU'])
            if len(incompatible) > 1:
                violations.append((
                    'weather',
                    translate('Core', 'BR, HZ, FG, and FU cannot coexist')
                ))

        if 'cloud' in tokens:
            # Validate convective cloud presence when weather is showery
            weather = mixture['weather']['text']
            cloud = tokens['cloud']['text']
            if ('TS' in weather or ('SH' in weather and '-' not in weather)) and not ('CB' in cloud or 'TCU' in cloud):
                violations.append((
                    'cloud',
                    translate('Core', 'Showery precipitation should include convective clouds')
                ))

            # Validate cloud amounts across layers
            clouds = [c for c in cloud.split() if not ('CB' in c or 'TCU' in c)]

            for i, cloud in enumerate(clouds):
                if i == 1 and 'FEW' in cloud:
                    violations.append((
                        'cloud',
                        translate('Core', 'The second cloud layer cannot be FEW')
                    ))

                if i == 2 and ('FEW' in cloud or 'SCT' in cloud):
                    violations.append((
                        'cloud',
                        translate('Core', 'The third cloud layer cannot be FEW or SCT')
                    ))

        return list(dict.fromkeys(violations))


class TafLexer:
    """Lexer for a single group of a TAF message."""
    grammarClass = TafGrammar

    defaultRules = [
        'prob', 'sign', 'amend', 'icao', 'timez', 'period', 'cnl',
        'wind', 'vis', 'cavok', 'weather', 'cloud', 'temperature'
    ]

    def __init__(self, part, grammar=None, **kwargs):
        if not grammar:
            grammar = self.grammarClass()
        self.grammar = grammar
        self.part = part.strip()
        self.tokens = OrderedDict()
        self.periods = None
        self.order = 0

        self.parse(part)

    def __repr__(self):
        return '<{} {!r}>'.format(self.__class__.__name__, self.part)

    def __bool__(self):
        return bool(self.part)

    @property
    def sign(self):
        return self.tokens['sign']['text']

    def parse(self, part, rules=None):
        if not rules:
            rules = self.defaultRules

        for key in rules:
            if (self.part.startswith('FM') and key == 'period') or (not self.part.startswith(('TAF', 'METAR', 'SPECI')) and key == 'icao'):
                continue

            pattern = getattr(self.grammar, key)
            m = pattern.search(part)
            if not m:
                continue

            if key in ('weather', 'cloud', 'temperature', 'fmtl', 'rvr'):
                items = [m.group() for m in pattern.finditer(part)]
                self.tokens[key] = {
                    'text': ' '.join(items),
                    'error': False,
                    'tips': []
                }
            else:
                self.tokens[key] = {
                    'text': m.group(),
                    'error': False,
                    'tips': []
                }

    def isValid(self):
        """Return whether the group has no token errors."""
        for k, e in self.tokens.items():
                if e['error']:
                    return False
        
        return True

    def renderer(self, style='plain', failed=False):
        """Render the group as plain text or error-highlighted HTML."""
        return renderTokens(self.tokens.values(), style, failed)


class TafParser:
    """Parse and validate a TAF message.

    :param message: raw TAF message
    :param created: issue timestamp; parsed from the report time group by default
    :param lexer: lexer class for groups, defaults to :class:`TafLexer`
    :param validator: validator instance, defaults to :class:`TafValidator`
    :param kwargs: extra options forwarded to the default validator (ignored when `validator` is provided)

    Usage::

        p = TafParser('TAF ZJHK 150726Z 150918 03003G10MPS 1600 BR OVC040 BECMG 1112 4000 BR=')
        p.validate()

        # Check whether the message passes validation
        p.isValid()

        # Render the message as HTML with errors highlighted
        p.renderer(style='html')

        # Swap the validation rules, combination checks, and tip messages
        p = TafParser(message, validator=IcaoTafValidator())

    """

    validatorClass = TafValidator
    
    lexerClass = TafLexer

    splitPattern = re.compile(r'(BECMG|(?:FM(?:\d{4}|\d{6}))|TEMPO|PROB[34]0\sTEMPO)')

    pipeline = ['_parsePeriod', '_regroup', '_createRefs', '_validatePrimary', '_validateGroups']

    def __init__(self, message, created=None, lexer=None, validator=None, **kwargs):
        message = message.strip()
        if not message.endswith('='):
            message = message + '='
        self.message = message
        self.becmgs = []
        self.tempos = []
        self.error = None

        self.reference = None

        self.valids = None
        self.created = created

        self.lexer = lexer or self.lexerClass
        self.validator = validator or self.validatorClass(**kwargs)

        self._analyse()

    def __eq__(self, other):
        """Return whether two parsed messages render to the same plain text."""
        if isinstance(other, self.__class__):
            return self.renderer() == other.renderer()
        return False

    def __repr__(self):
        return '<{} {!r}>'.format(self.__class__.__name__, self.renderer())

    def _analyse(self):
        """Split the message into the primary report and change groups."""
        message = self.message.replace('=', '')
        elements = self.splitPattern.split(message)
        self.primary = self.lexer(elements[0])

        if len(elements) > 1:
            becmgIndex = [i for i, item in enumerate(elements) if item == 'BECMG']
            fmIndex = [i for i, item in enumerate(elements) if item.startswith('FM')]
            tempoIndex = [i for i, item in enumerate(elements) if 'TEMPO' in item]

            for index in becmgIndex:
                e = elements[index] + elements[index+1]
                becmg = self.lexer(e)
                becmg.order = index
                self.becmgs.append(becmg)

            for index in fmIndex:
                e = elements[index] + elements[index+1]
                fm = self.lexer(e)
                fm.order = index
                self.becmgs.append(fm)

            for index in tempoIndex:
                e = elements[index] + elements[index+1]
                tempo = self.lexer(e)
                tempo.order = index
                self.tempos.append(tempo)

        self.elements = [self.primary] + sorted(self.becmgs + self.tempos, key=lambda x: x.order)

    def _parsePeriod(self):
        """Parse validity periods for the primary report and each change group."""
        period = self.primary.tokens['period']['text']
        if len(period) not in [6, 9]:
            raise ParseError('Malformed TAF period group: {!r}'.format(period))

        if self.created is None:
            self.created = parseTimez(self.primary.tokens['timez']['text'])

        self.primary.periods = parsePeriod(self.primary.tokens['period']['text'], self.created)
        self.valids = self.primary.periods
        basetime = self.primary.periods[0]

        for e in self.elements[1:]:
            if e.tokens['sign']['text'].startswith('FM'):
                time = parseTime(e.tokens['sign']['text'][2:], basetime)
                e.periods = (time, time)
            else:
                e.periods = parsePeriod(e.tokens['period']['text'], basetime)

    def _regroup(self):
        """Order TEMPO and BECMG groups chronologically."""
        self.becmgs.sort(key=lambda x: x.periods[1])
        self.tempos.sort(key=lambda x: x.periods[0])

        def nextBecmg(groups, tempo):
            index = groups.index(tempo)
            items = []
            for group in groups[index:]:
                if group.sign != 'TEMPO':
                    items.append(group)

            return items

        def group(becmgs, tempos):
            groups = becmgs + tempos
            groups.sort(key=lambda x: x.periods[0] if x.sign == 'TEMPO' else x.periods[1])

            for tempo in tempos:
                items = nextBecmg(groups, tempo)
                for becmg in items:
                    if becmg.periods[1] < tempo.periods[1]:
                        index = groups.index(becmg)
                        groups.insert(index + 1, tempo)

            return groups

        self.groups = group(self.becmgs, self.tempos)

    def _createRefs(self):
        """Initialize the reference state from the primary report."""
        self.reference = copy.deepcopy(self.primary.tokens)
        if 'weather' not in self.reference:
            self.reference['weather'] = {
                'text': 'NSW',
                'error': False,
                'tips': []
            }

        if 'cavok' in self.reference:
            self.reference['vis'] = {
                'text': '9999',
                'error': False,
                'tips': []
            }
            self.reference['cloud'] = {
                'text': 'NSC',
                'error': False,
                'tips': []
            }

    def validate(self):
        """Run the validation pipeline on the parsed message."""
        if self.hasMessageChanged():
            self.error = translate('Core', 'The validated message differs slightly from the original')

        try:
            for step in self.pipeline:
                getattr(self, step)()
        except ParseError as e:
            self.error = translate('Core', 'Message cannot be parsed correctly')
            logger.error('message cannot be parsed correctly, {}, {}'.format(self.message, e))

    def _validatePrimary(self):
        """Validate the primary report against the reference"""
        for key, tip in self.validator.combination(self.reference, self.primary.tokens):
            self.mark(self.primary, key, tip)

    def _validateGroups(self):
        """Validate the trend groups: single-element turnover, reference
        evolution and combination consistency"""
        for e in self.groups:
            for key in e.tokens:
                # Validate each single-element transition in order
                verify = getattr(self.validator, key, None)
                if verify:
                    if key == 'cavok':
                        legal = verify(self.reference['vis']['text'], self.reference['weather']['text'], self.reference['cloud']['text'])
                    else:
                        legal = verify(self.reference[key]['text'], e.tokens[key]['text'])

                    # Mark a transition error if invalid, unmarked, and not exempted
                    if not legal and not e.tokens[key]['error'] and not self.validator.skipTurnover(key, self.reference, e.tokens):
                        self.mark(e, key)

                    if e.sign == 'BECMG' or e.sign.startswith('FM'):
                        if key == 'cavok':
                            self.reference['vis']['text'] = '9999'
                            self.reference['weather']['text'] = 'NSW'
                            self.reference['cloud']['text'] = 'NSC'
                        else:
                            self.reference[key]['text'] = e.tokens[key]['text']

            # Validate multi-element combination rules against the current reference
            for key, tip in self.validator.combination(self.reference, e.tokens):
                self.mark(e, key, tip)

    def mark(self, element, key, tip=None):
        if key in element.tokens:
            element.tokens[key]['error'] = True
            if tip:
                element.tokens[key]['tips'].append(tip)
        else:
            self.error = tip or True

    @property
    def tips(self):
        return self.collectTips(self.elements)

    def collectTips(self, elements):
        tips = [self.error] if isinstance(self.error, str) and self.error else []
        for e in elements:
            for t in e.tokens.values():
                if t.get('tips'):
                    tips.extend(t['tips'])

        return list(dict.fromkeys(tips))

    def isValid(self):
        """Return whether the message passes validation."""
        if self.error:
            return False

        valids = [e.isValid() for e in self.elements]
        return all(valids)

    def isAmended(self):
        """Return whether the message is an amended or corrected report."""
        items = self.message.split()
        return 'COR' in items or 'AMD' in items

    def hasMessageChanged(self):
        """Return whether the rendered text differs from the normalized original message."""
        origin = ' '.join(self.message.split())
        output = self.renderer().replace('\n', ' ')
        return origin != output

    def renderer(self, style='plain'):
        """Render the group as plain text or error-highlighted HTML."""
        outputs = [e.renderer(style, failed=self.error) for e in self.elements if e]
        return joinRendered(outputs, style)


class MetarLexer(TafLexer):

    grammarClass = MetarGrammar

    defaultRules = [
        'sign', 'amend', 'icao', 'timez', 'fmtl', 'auto',
        'wind', 'windrange', 'vis', 'cavok', 'rvr', 'weather', 'cloud',
        'tempdew', 'pressure', 'reweather', 'windshear', 'nosig'
    ]

    def degToCompass(self, direction):
        val = int((direction / 22.5) + 0.5)
        directions = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW']
        return directions[(val % 16)]

    def degToArrow(self, direction):
        val = int((direction / 45) + 0.5)
        directions = ['↓', '↙', '←', '↖', '↑', '↗', '→', '↘']
        return directions[(val % 8)]

    def windDirection(self, style='degree'):
        if 'wind' not in self.tokens:
            return None

        text = self.tokens['wind']['text']
        m = self.grammar.wind.match(text)
        direction = m.group(1)

        if direction == 'VRB' and style == 'arrow':
            return '⊙'

        if direction == 'VRB':
            return direction

        if direction is None:
            return ''

        if style == 'arrow':
            direction = self.degToArrow(int(direction))

        if style == 'compass':
            direction = self.degToCompass(int(direction))

        if style == 'degree':
            direction = int(direction)

        return direction

    def windSpeed(self):
        if 'wind' not in self.tokens:
            return None

        text = self.tokens['wind']['text']
        m = self.grammar.wind.match(text)
        speed = m.group(2)

        if speed is None:
            speed = 0

        if speed == 'P49':
            speed = 50

        return int(speed)

    def gust(self):
        if 'wind' not in self.tokens:
            return None

        text = self.tokens['wind']['text']
        m = self.grammar.wind.match(text)
        speed = m.group(3)

        if speed == 'P49':
            speed = 50

        if speed:
            speed = int(speed)
        
        return speed

    def vis(self):
        if 'cavok' in self.tokens:
            return 9999

        if 'vis' not in self.tokens:
            return None

        return int(self.tokens['vis']['text'])

    def rvr(self):
        if 'rvr' in self.tokens:
            text = self.tokens['rvr']['text']
            rvrs = []
            for t in text.split():
                _, rvr = t.split('/')
                rvrs += re.findall(r'\d+', rvr)

            return min(map(int, rvrs))

    def weathers(self):
        if 'weather' in self.tokens:
            text = self.tokens['weather']['text']
            return text.split()

        return []

    def clouds(self):
        if 'cavok' in self.tokens or 'cloud' not in self.tokens:
            return []

        clouds = [c for c in self.tokens['cloud']['text'].split() if not c.startswith(('SKC', 'NSC'))]
        return sorted(clouds, key=lambda cloud: int(cloud[3:6]))

    def ceiling(self):
        if 'cavok' in self.tokens:
            return 1500

        if 'cloud' not in self.tokens:
            return None

        clouds = [c for c in self.tokens['cloud']['text'].split() if not c.startswith(('SKC', 'NSC'))]
        clouds.sort(key=lambda cloud: int(cloud[3:6]))

        ceiling = 1500
        for cloud in clouds:
            if cloud.startswith(('BKN', 'OVC', 'VV')):
                height = ''.join([c for c in cloud if c.isdigit()])
                ceiling = int(height) * 30
                break

        return ceiling

    def temperature(self):
        if 'tempdew' not in self.tokens:
            return None

        temp, _ = self.tokens['tempdew']['text'].split('/')
        temp = - int(temp[1:]) if 'M' in temp else int(temp)
        return temp

    def dewpoint(self):
        if 'tempdew' not in self.tokens:
            return None

        _, dew = self.tokens['tempdew']['text'].split('/')
        dew = - int(dew[1:]) if 'M' in dew else int(dew)
        return dew

    def pressure(self):
        if 'pressure' not in self.tokens:
            return None

        return int(self.tokens['pressure']['text'][1:])
