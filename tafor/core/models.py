import os
import json

from uuid import uuid4
from contextlib import contextmanager

from sqlalchemy import Column, Index, Integer, String, Text, DateTime, create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from tafor.core import root
from tafor.core.utils.time import utcnow


uniqueid = lambda: str(uuid4())

Base = declarative_base()


class MessageMixin:
    """Shared accessors for the stored message models.

    ``raw`` holds the wire payload: an AFTN message is stored as a JSON list
    of parts that are re-joined on read, anything else is already the text.
    """

    def rawText(self):
        if not self.raw:
            return ''

        if self.protocol == 'aftn':
            messages = json.loads(self.raw)
            return '\r\n\r\n\r\n\r\n'.join(messages)

        return self.raw

    def isCnl(self):
        # The terminator rides on the last token when CNL ends the message,
        # as it does for TAF: '... 1009/1018 CNL=' must read as CNL.
        items = (item.rstrip('=') for item in self.text.split())
        return 'CNL' in items

class Taf(MessageMixin, Base):
    __tablename__ = 'tafs'
    __table_args__ = (
        Index('ix_tafs_type_created', 'type', 'created'),
        Index('ix_tafs_created', 'created'),
    )

    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), default=uniqueid)
    type = Column(String(2), nullable=False)
    heading = Column(String(36))
    text = Column(Text, nullable=False)
    raw = Column(Text)
    protocol = Column(Text)
    source = Column(String(16), default='self')
    created = Column(DateTime, default=utcnow)
    confirmed = Column(DateTime)

    def __repr__(self):
        return '<TAF %r %r>' % (self.type, self.text)

    @property
    def category(self):
        return 'TAF'

    def flattenedText(self):
        return self.text.replace('\n', ' ')

class Metar(MessageMixin, Base):
    __tablename__ = 'metars'
    __table_args__ = (
        Index('ix_metars_created', 'created'),
    )

    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), default=uniqueid)
    type = Column(String(2), nullable=False)
    text = Column(Text, nullable=False)
    created = Column(DateTime, default=utcnow)

    def __repr__(self):
        return '<METAR %r %r>' % (self.type, self.text)

    @property
    def category(self):
        return 'METAR'

class Trend(MessageMixin, Base):
    __tablename__ = 'trends'

    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), default=uniqueid)
    text = Column(Text, nullable=False)
    raw = Column(Text)
    protocol = Column(Text)
    source = Column(String(16), default='self')
    created = Column(DateTime, default=utcnow)

    def __repr__(self):
        return '<Trend %r>' % (self.text)

    @property
    def type(self):
        return 'TREND'

    @property
    def category(self):
        return 'TREND'


    def isNosig(self):
        return self.text == 'NOSIG='

class Sigmet(MessageMixin, Base):
    __tablename__ = 'sigmets'
    __table_args__ = (
        Index('ix_sigmets_type_created', 'type', 'created'),
    )

    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), default=uniqueid)
    type = Column(String(2), nullable=False)
    heading = Column(String(36))
    text = Column(Text, nullable=False)
    raw = Column(Text)
    protocol = Column(Text)
    source = Column(String(16), default='self')
    created = Column(DateTime, default=utcnow)
    confirmed = Column(DateTime, nullable=True)

    def __repr__(self):
        return '<SIGMET %r %r>' % (self.type, self.text)

    @property
    def category(self):
        if (self.heading and self.heading[0:2] == 'WA') or 'AIRMET' in self.text.split():
            return 'AIRMET'
        return 'SIGMET'

class Other(MessageMixin, Base):
    __tablename__ = 'others'

    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), default=uniqueid)
    text = Column(Text, nullable=False)
    raw = Column(Text)
    protocol = Column(Text)
    source = Column(String(16), default='self')
    created = Column(DateTime, default=utcnow)

    # Transient AFTN addressing supplied by the API for custom messages;
    # not mapped columns.
    priority = None
    address = None

    def __repr__(self):
        return '<Other %r>' % (self.raw)

    @property
    def category(self):
        return 'CUSTOM'

    @property
    def type(self):
        return ''

class Database:

    def __init__(self, engine):
        self.engine = engine
        # allow attribute access after session close
        self.sessionFactory = sessionmaker(bind=self.engine, expire_on_commit=False)
    
    @contextmanager
    def session(self):
        session = self.sessionFactory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

def createDatabase(uri=None, engine=None):
    """Build a Database with a fresh engine or an injected one."""
    if engine is None:
        engine = create_engine(uri or 'sqlite:///' + os.path.join(root, 'db.sqlite3'), echo=False)
        Base.metadata.create_all(engine)

    return Database(engine)
