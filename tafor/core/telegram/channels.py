import datetime
import logging

from tafor.core.telegram.generator import (
    AFTNMessageGenerator, FileMessageGenerator, aftnPriority, fileMessageName
)
from tafor.core.utils.time import utcnow

logger = logging.getLogger('tafor.send')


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


def isResendable(message, now):
    return (
        not message.confirmed and
        now - message.created < datetime.timedelta(hours=2)
    )


class Line:
    """The current communication line: protocol and telegraph generation.

    Transmission itself is the TransmissionQueue's job.
    """

    def __init__(self, conf, pinned=None):
        self.conf = conf
        self.pinned = pinned

    @property
    def protocol(self):
        if self.pinned:
            return self.pinned

        text = self.conf.communicationProtocol
        return text.lower() if text else 'aftn'

    @property
    def channel(self):
        return createChannel(self.protocol, self.conf)

    def generate(self, message):
        """Build the telegraph; custom messages carry their own transient
        addressing."""
        return self.channel.generate(
            message,
            priority=getattr(message, 'priority', None),
            address=getattr(message, 'address', None),
        )


class Job:
    """One queued transmission. Created and settled on the GUI thread; the
    worker thread never sees it, only the plain payload derived from it."""

    def __init__(self, message, line, parser=None, settle=None):
        self.message = message      # transient message instance, GUI thread only
        self.line = line            # live line; protocol is frozen below at dispatch
        self.parser = parser        # composed.parser, only feeds the ftp filename's valids
        self.settle = settle        # callable(job, error), runs on the GUI thread
        self.telegraph = None       # filled in by the queue at dispatch
        self.protocol = None        # frozen at dispatch; normalized wire protocol


class TransmissionService:
    """Core sending use case: permission checks, submission, archival,
    sequence advancement and SIGMET reminder sync."""

    def __init__(self, conf, context, repository, transmission=None):
        self.conf = conf
        self.context = context
        self.repository = repository
        self.transmission = transmission

    def createLine(self, pinned=None):
        return Line(self.conf, pinned=pinned)

    def isLicensed(self, message):
        return self.context.license.hasPermission(message.category)

    def submit(self, message, line, parser=None, onSettled=None):
        if not self.isLicensed(message):
            raise PermissionError('License permission denied')

        def finalize(job, error=''):
            saved = self.settle(job, error)
            if onSettled is not None:
                onSettled(job, error, saved)

        job = Job(message, line, parser=parser, settle=finalize)
        self.transmission.submit(job)
        return job

    def settle(self, job, error=''):
        saved = self.save(job)
        if not error:
            self.context.sequence.advance(
                job.protocol, job.telegraph.number, job.telegraph.generated
            )
            if job.message.category in ('SIGMET', 'AIRMET'):
                self.context.sigmet.updateReminders(job.message)
        return saved

    def save(self, job):
        if job.telegraph is None:
            return False

        message = job.message
        resent = bool(message.raw)
        if resent or message.created is None:
            message.created = utcnow()

        message.raw = job.telegraph.toJson()
        message.protocol = job.protocol
        self.repository.add(message)

        logger.debug('{} {}'.format('Resend' if resent else 'Send', message.text))
        return True
