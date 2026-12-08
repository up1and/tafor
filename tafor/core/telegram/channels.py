import datetime

from tafor.core.telegram.generator import (
    AFTNMessageGenerator, FileMessageGenerator, aftnPriority, fileMessageName
)
from tafor.core.utils.time import utcnow


class BaseChannel:
    protocol = None
    specs = {
        'aftn': (AFTNMessageGenerator, 'channelSequenceNumber'),
        'ftp': (FileMessageGenerator, 'fileSequenceNumber'),
    }

    def __init__(self, conf):
        self.conf = conf
        self.generator, self.counterKey = self.specs[self.protocol]

    def buildText(self, message, category):
        heading = self.conf.trendIdentifier if category == 'TREND' else message.heading
        spacer = ' ' if category == 'TREND' else '\n'
        return spacer.join(filter(None, [heading, message.text]))

    def buildParams(self, message, priority=None, address=None):
        raise NotImplementedError

    def generate(self, message, *, priority=None, address=None):
        """Build the telegram generator for a report message.

        message is a Taf/Trend/Sigmet/Other instance; its category
        property selects the telegram category. Standard reports derive
        priority and address from the config, custom messages (Other)
        require both explicitly. The result carries its generation time;
        settlement dates the counter series by it.
        """
        telegram = self.generator(**self.buildParams(message, priority, address))
        telegram.generated = utcnow()
        return telegram


class AFTNChannel(BaseChannel):
    protocol = 'aftn'

    def buildParams(self, message, priority=None, address=None):
        category = message.category

        if category == 'CUSTOM':
            # Custom addressing is user-provided, not derived from config
            text = message.text
        else:
            text = self.buildText(message, category)
            priority = aftnPriority(category, message.text)
            address = self.conf.get(f'{category.lower()}Address')

        return {
            'text': text,
            'channel': self.conf.channel,
            'number': self.conf.get(self.counterKey),
            'priority': priority,
            'address': address,
            'originator': self.conf.originatorAddress,
            'sequenceLength': self.conf.channelSequenceLength or 4,
            'maxSendAddress': self.conf.maxSendAddress or 21,
        }


class FileChannel(BaseChannel):
    protocol = 'ftp'

    def buildParams(self, message, priority=None, address=None):
        return {
            'text': self.buildText(message, message.category),
            'number': self.conf.get(self.counterKey),
        }

    def ftpParams(self, valids=None):
        valids = valids or (utcnow(), utcnow())
        number = int(self.conf.get(self.counterKey)) % 1000
        return {
            'url': self.conf.ftpHost,
            'filename': fileMessageName(self.conf.airport, valids, number),
        }


def counterKey(protocol):
    """The config field that stores the next sequence number for a protocol."""
    return BaseChannel.specs[protocol][1]


def createChannel(protocol, conf):
    if protocol == 'ftp':
        return FileChannel(conf)
    return AFTNChannel(conf)


def canResend(message, now):
    return (
        not message.confirmed and
        now - message.created < datetime.timedelta(hours=2)
    )
