import re
import datetime

from tafor.core import translate
from tafor.core.utils.time import parseTime, parseTimez
from tafor.core.parsers.base import MetarGrammar
from tafor.core.parsers.taf import TafLexer, TafParser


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


class MetarParser(TafParser):

    lexerClass = MetarLexer
    splitPattern = re.compile(r'(BECMG|TEMPO)')

    pipeline = ['_parsePeriod', '_regroup', '_createRefs', '_validateTrendTimes', '_validatePrimary', '_validateGroups']

    def __init__(self, message, lexer=None, validator=None, trendOnly=False, previous=None, **kwargs):
        super().__init__(message, lexer=lexer, validator=validator, **kwargs)
        self.trendOnly = trendOnly
        self.previous = previous

    def _analyse(self):
        super()._analyse()
        if self.becmgs or self.tempos:
            self.trends = self.elements[1:]
            if 'NOSIG' in self.message:
                self.mark(self.primary, 'nosig', translate('Core', 'NOSIG cannot coexist with BECMG or TEMPO'))
        elif 'NOSIG' in self.message:
            metar = self.primary.part.replace('NOSIG', '').strip()
            self.primary = self.lexer(metar)
            self.trends = [self.lexer('NOSIG')]
            self.elements = [self.primary] + self.trends
        else:
            self.trends = self.elements[1:]

    def _parsePeriod(self):
        """Parse the time order of the primary report and trend groups."""
        time = parseTimez(self.primary.tokens['timez']['text'])
        self.primary.periods = (time, time + datetime.timedelta(hours=2))
        self.valids = self.primary.periods
        basetime = self.primary.periods[0]

        for e in self.elements[1:]:
            if 'fmtl' in e.tokens:
                periods = e.tokens['fmtl']['text'].split()
                if len(periods) == 2:
                    start = parseTime(periods[0][2:], basetime)
                    end = parseTime(periods[1][2:], basetime)
                    if start > end:
                        end += datetime.timedelta(days=1)
                    e.periods = (start, end)
                else:
                    text = periods[0]
                    if text.startswith('FM'):
                        e.periods = (parseTime(text[2:], basetime), self.primary.periods[1])
                    if text.startswith('TL'):
                        e.periods = (basetime, parseTime(text[2:], basetime))
                    if text.startswith('AT'):
                        time = parseTime(text[2:], basetime)
                        e.periods = (time, time)
            else:
                e.periods = self.primary.periods

    def _validateTrendTimes(self):
        """Validate trend time groups: AT/FM/TL times must fall within the primary validity window in chronological order."""
        for e in self.elements[1:]:
            if 'fmtl' in e.tokens:
                text = e.tokens['fmtl']['text']
                periods = text.split()
                for period in periods:
                    conditions = [
                        period.startswith('AT') and not (self.primary.periods[0] < e.periods[0] < self.primary.periods[1]),
                        period.startswith('FM') and not (self.primary.periods[0] < e.periods[0] < self.primary.periods[1] and e.periods[0] < e.periods[1]),
                        period.startswith('TL') and not (self.primary.periods[0] < e.periods[1] < self.primary.periods[1] and e.periods[0] < e.periods[1])
                    ]

                    if any(conditions):
                        self.mark(e, 'fmtl', translate('Core', 'Trend valid time is not correct'))

    @property
    def tips(self):
        if self.trendOnly:
            # When publishing trends, highlight primary report violations without adding them to tips
            return self.collectTips(self.trends)
        return super().tips

    def hasTrend(self):
        return bool(self.trends)

    def isValid(self, trendOnly=None):
        if trendOnly is None:
            trendOnly = self.trendOnly

        if self.error:
            return False

        if trendOnly and self.trends:
            elements = self.trends
        else:
            elements = self.elements

        return all(e.isValid() for e in elements)

    def isSameObservation(self, other):
        """Whether the primary report matches another message's, ignoring
        trend groups, whitespace and unrecognized tokens.

        :param other: the other message as raw text
        """
        other = MetarParser(other)
        return self.primary.renderer() == other.primary.renderer()

    def renderer(self, style='plain', previous=None):
        """Render the parsed message back into a string.

        :param style:
            * plain plain string style
            * html HTML highlight style
        :param previous: the previous message; when given, words newly
            appearing in the primary report are marked in bold
        :return: the rendered message for the given style
        """
        previous = previous or self.previous
        outputs = [e.renderer(style, failed=self.error) for e in self.elements if e]

        if style == 'html':
            separator = '<br/>' if self.hasTrend() else ' '

            if self.trendOnly:
                metar = self.primary.part
                if previous:
                    metar = self._highlightChanges(metar, previous)
                outputs[0] = '<span style="color: grey">{}</span>'.format(metar)

            return separator.join(outputs) + '='

        separator = '\n' if self.hasTrend() else ' '
        return separator.join(outputs) + '='

    def _highlightChanges(self, metar, previous):
        previous, *_ = self.splitPattern.split(previous)
        words = previous.split()
        elements = []
        for e in metar.split():
            if e not in words:
                e = '<strong>{}</strong>'.format(e)
            elements.append(e)

        return ' '.join(elements)
