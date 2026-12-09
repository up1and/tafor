import base64
import datetime
import inspect
import threading
import time
import urllib.request

import pytest

import falcon
import falcon.testing

from tafor.core.models import Metar, Other, Sigmet, Taf, createDatabase
from tafor.core.repositories import Repositories
from tafor.core.rpc.api import authorize, create_app
from tafor.core.states import createContext
from tafor.ui.workers import ContextBridge, RpcWorker


class FakeConf:

    channel = 'YMC'
    channelSequenceNumber = 1
    channelSequenceLength = 4
    fileSequenceNumber = 1
    sequenceDate = ''
    maxSendAddress = 21
    originatorAddress = 'YUSOYMYX'
    tafAddress = 'YUSOYMYX'
    trendAddress = 'YUSOYMYX'
    sigmetAddress = 'YUSOYMYX'
    airmetAddress = 'YUSOYMYX'
    license = 'test-license'
    authToken = 'test-token'
    visHas5000 = False
    cloudHeightHas450 = True
    weakPrecipitationVerification = False

    def get(self, name):
        return getattr(self, name)


class FakeTransmission:
    """A stand-in for TransmissionQueue."""

    isBusy = False


def makeContext():
    """The real AppContext, not a hand-built one.

    A stand-in used to be passed here, and it quietly provided context.other
    long after that attribute was deleted from AppContext -- so the custom
    message endpoint kept "passing" while raising AttributeError in production.
    What create_app receives is the ContextBridge wrapped around it, exactly
    like the production assembly: ``other.submit`` exists only on the bridge,
    the single door the RPC server shares with the workers.
    """
    return createContext(FakeConf())


def makeApp(repositories, conf, transmission=None):
    """create_app over the real context behind the ContextBridge."""
    return create_app(
        context=ContextBridge(makeContext()),
        repositories=repositories,
        conf=conf,
        transmission=transmission if transmission is not None else FakeTransmission(),
    )


@pytest.fixture
def repositories(database):
    return Repositories(database)


@pytest.fixture
def client(repositories):
    app = makeApp(repositories, FakeConf())
    return falcon.testing.TestClient(app)


def _auth(token='test-token'):
    return {'Authorization': 'Bearer ' + token}


def test_create_app_exposes_routes(client):
    assert client.simulate_get('/').status == falcon.HTTP_200


def test_state_resource(client):
    resp = client.simulate_get('/api/state', headers=_auth())
    assert resp.status == falcon.HTTP_200
    data = resp.json
    assert data['busy'] is False
    assert data['aftn']['channel'] == 'YMC'
    assert data['address']['taf'] == 'YUSOYMYX'


def test_state_read_previews_rolled_counters_without_mutating_conf(repositories, frozen_time, time_machine):
    conf = FakeConf()
    conf.channelSequenceNumber = 9
    conf.fileSequenceNumber = 8
    context = createContext(conf)
    app = create_app(context=ContextBridge(context), repositories=repositories, conf=conf)
    client = falcon.testing.TestClient(app)

    # Same UTC day: the report is the stored series
    time_machine.move_to(frozen_time + datetime.timedelta(hours=1))
    data = client.simulate_get('/api/state', headers=_auth()).json
    assert data['aftn']['number'] == 9
    assert data['file']['number'] == 8

    # A new UTC day: the read reports what the next dispatch will allocate
    # without mutating stored counters or sequenceDate.
    time_machine.move_to(frozen_time + datetime.timedelta(days=1))
    data = client.simulate_get('/api/state', headers=_auth()).json
    assert data['aftn']['number'] == 1
    assert data['file']['number'] == 1
    assert conf.channelSequenceNumber == 9
    assert conf.fileSequenceNumber == 8
    assert conf.sequenceDate == frozen_time.date().isoformat()


def test_state_busy_while_transmitting(repositories):
    transmission = FakeTransmission()
    transmission.isBusy = True
    app = makeApp(repositories, FakeConf(), transmission=transmission)
    resp = falcon.testing.TestClient(app).simulate_get('/api/state', headers=_auth())
    assert resp.json['busy'] is True


def test_state_busy_without_transmission(repositories):
    app = create_app(
        context=ContextBridge(makeContext()),
        repositories=repositories,
        conf=FakeConf(),
    )
    resp = falcon.testing.TestClient(app).simulate_get('/api/state', headers=_auth())
    assert resp.json['busy'] is False


def test_authorize_required(client):
    resp = client.simulate_get('/api/state')
    assert resp.status == falcon.HTTP_401


def test_authorize_invalid_token(client):
    resp = client.simulate_get('/api/state', headers=_auth('wrong-token'))
    assert resp.status == falcon.HTTP_401


def test_metars_resource(client):
    resp = client.simulate_get('/api/metars', headers=_auth())
    assert resp.status == falcon.HTTP_200
    assert resp.json['metars'] == []


def test_metars_resource_returns_descending_items_and_pagination_links(client, database):
    base = datetime.datetime(2026, 6, 10, 8, 0)
    with database.session() as session:
        for i in range(5):
            session.add(Metar(
                type='SA',
                text='METAR ZJHK 100{}00Z 14004MPS 9999 FEW030='.format(i),
                created=base + datetime.timedelta(minutes=i),
            ))

    resp = client.simulate_get('/api/metars', headers=_auth(), params={'page': '2', 'limit': '2'})
    assert resp.status == falcon.HTTP_200
    assert [m['message'] for m in resp.json['metars']] == [
        'METAR ZJHK 100200Z 14004MPS 9999 FEW030=',
        'METAR ZJHK 100100Z 14004MPS 9999 FEW030=',
    ]
    assert 'page=1' in resp.json['links']['prev']
    assert 'limit=2' in resp.json['links']['prev']
    assert 'page=3' in resp.json['links']['next']
    assert 'limit=2' in resp.json['links']['next']


def test_tafs_resource(client, database):
    created = datetime.datetime(2026, 6, 10, 8, 0)
    with database.session() as session:
        session.add(Taf(
            type='FC',
            text='TAF ZJHK 100800Z 1009/1018 14004MPS 9999 FEW030=',
            created=created,
        ))

    resp = client.simulate_get('/api/tafs', headers=_auth())
    assert resp.status == falcon.HTTP_200
    assert len(resp.json['tafs']) == 1
    assert resp.json['tafs'][0]['type'] == 'FC'
    assert resp.json['tafs'][0]['message'] == 'TAF ZJHK 100800Z 1009/1018 14004MPS 9999 FEW030='


def test_sigmets_resource_filters_by_since(client, database):
    older = datetime.datetime(2026, 6, 10, 7, 0)
    boundary = datetime.datetime(2026, 6, 10, 8, 0)
    newer = datetime.datetime(2026, 6, 10, 9, 0)
    with database.session() as session:
        session.add(Sigmet(type='WS', text='OLDER SIGMET=', created=older))
        session.add(Sigmet(type='WS', text='BOUNDARY SIGMET=', created=boundary))
        session.add(Sigmet(type='WS', text='NEWER SIGMET=', created=newer))

    all_resp = client.simulate_get('/api/sigmets', headers=_auth())
    assert all_resp.status == falcon.HTTP_200
    assert [s['message'] for s in all_resp.json['sigmets']] == [
        'NEWER SIGMET=',
        'BOUNDARY SIGMET=',
        'OLDER SIGMET=',
    ]

    since_resp = client.simulate_get(
        '/api/sigmets',
        headers=_auth(),
        params={'since': falcon.dt_to_http(boundary)},
    )
    assert since_resp.status == falcon.HTTP_200
    assert [s['message'] for s in since_resp.json['sigmets']] == ['NEWER SIGMET=']


def test_sigmets_resource_invalid_since_is_400(client):
    resp = client.simulate_get('/api/sigmets', headers=_auth(), params={'since': 'not-a-date'})
    assert resp.status == falcon.HTTP_400


@pytest.mark.parametrize('endpoint,params', [
    ('/api/metars', {'page': 'abc'}),
    ('/api/tafs', {'limit': 'xx'}),
    ('/api/metars', {'page': '0'}),
    ('/api/metars', {'page': '-1'}),
    ('/api/metars', {'limit': '0'}),
    ('/api/metars', {'limit': '-5'}),
    ('/api/tafs', {'limit': '201'}),
    ('/api/tafs', {'limit': '99999999'}),
])
def test_collection_invalid_query_pagination_is_400(client, endpoint, params):
    resp = client.simulate_get(endpoint, headers=_auth(), params=params)
    assert resp.status == falcon.HTTP_400


def test_collection_limit_max_boundary_is_allowed(client):
    resp = client.simulate_get('/api/metars', headers=_auth(), params={'limit': '200'})
    assert resp.status == falcon.HTTP_200


@pytest.mark.parametrize('body', [
    {'page': 2, 'limit': 2},
    {'page': '2', 'limit': '2'},
])
def test_collection_accepts_int_and_str_pagination_in_json_body(client, database, body):
    base = datetime.datetime(2026, 6, 10, 8, 0)
    with database.session() as session:
        for i in range(5):
            session.add(Metar(
                type='SA',
                text='METAR ZJHK 100{}00Z 14004MPS 9999 FEW030='.format(i),
                created=base + datetime.timedelta(minutes=i),
            ))

    resp = client.simulate_get('/api/metars', headers=_auth(), json=body)
    assert resp.status == falcon.HTTP_200
    assert [m['message'] for m in resp.json['metars']] == [
        'METAR ZJHK 100200Z 14004MPS 9999 FEW030=',
        'METAR ZJHK 100100Z 14004MPS 9999 FEW030=',
    ]


@pytest.mark.parametrize('body', [
    {'page': 'abc'},
    {'page': 0},
    {'page': True},
    {'limit': 99999999},
    {'limit': 1.5},
])
def test_collection_invalid_json_body_pagination_is_400(client, body):
    resp = client.simulate_get('/api/metars', headers=_auth(), json=body)
    assert resp.status == falcon.HTTP_400


def test_others_resource(client, database):
    with database.session() as session:
        session.add(Other(text='STORED CUSTOM=', source='api'))

    body = {
        'priority': 'UR',
        'address': 'YUSOYMYX',
        'message': 'TEST MESSAGE',
    }
    resp = client.simulate_post('/api/others', headers=_auth(), json=body)
    assert resp.status == falcon.HTTP_ACCEPTED
    assert set(resp.json.keys()) == {'uuid', 'created'}
    assert resp.json['uuid']
    assert resp.json['created']

    get_resp = client.simulate_get('/api/others', headers=_auth())
    assert get_resp.status == falcon.HTTP_200
    assert [o['message'] for o in get_resp.json['others']] == ['STORED CUSTOM=']


def test_others_resource_missing_fields_is_400_not_500(client):
    # production trace: a caller that omits address (or priority) used to be
    # answered with a 500 -- a None .strip() in the handler
    bodies = [
        {},
        {'priority': 'FF'},
        {'priority': 'FF', 'message': 'TEST MESSAGE'},
        {'address': 'YUSOYMYX', 'message': 'TEST MESSAGE'},
    ]
    for body in bodies:
        resp = client.simulate_post('/api/others', headers=_auth(), json=body)
        assert resp.status == falcon.HTTP_400, body

    # the same request shape that hit the log, as a query string
    resp = client.simulate_post(
        '/api/others',
        headers=_auth(),
        params={'message': 'TEST MESSAGE', 'priority': 'FF'},
    )
    assert resp.status == falcon.HTTP_400


def test_others_resource_hands_the_message_to_the_sender(repositories):
    """The endpoint's job is to hand the custom message over, not just to
    answer 202 -- a 202 with nothing emitted is the bug this covers."""
    context = createContext(FakeConf())
    received = []
    context.event.otherMessageReceived.connect(received.append)
    app = create_app(
        context=ContextBridge(context),
        repositories=repositories,
        conf=FakeConf(),
    )

    resp = falcon.testing.TestClient(app).simulate_post(
        '/api/others',
        headers=_auth(),
        json={'priority': 'UR', 'address': 'YUSOYMYX', 'message': 'TEST MESSAGE'},
    )

    assert resp.status == falcon.HTTP_ACCEPTED
    assert len(received) == 1
    custom = received[0]
    assert custom.text == 'TEST MESSAGE'
    assert custom.priority == 'UR'
    assert custom.address == 'YUSOYMYX'
    assert custom.source == 'api'
    assert custom.uuid == resp.json['uuid']


def test_notification_metar(client):
    resp = client.simulate_post(
        '/api/notifications',
        headers=_auth(),
        json={'message': 'METAR ZJHK 210900Z 14004MPS 4500 -RA BKN030=', 'validation': True},
    )
    assert resp.status == falcon.HTTP_CREATED
    assert 'validations' in resp.json


SIGMET_MESSAGE = (
    'ZJSA SIGMET 1 VALID 300855/301255 ZJHK-\n'
    'ZJSA SANYA FIR TC YAGI OBS AT 1400Z N2300 E11304 CB TOP FL420 WI 300KM OF CENTER MOV NE 30KMH INTSF\n'
    'FCST 1925Z TC CENTER N2401 E11411='
)


def test_notification_sigmet(client):
    resp = client.simulate_post(
        '/api/notifications',
        headers=_auth(),
        json={'message': SIGMET_MESSAGE},
    )
    assert resp.status == falcon.HTTP_CREATED


def test_notification_requires_message(client):
    resp = client.simulate_post('/api/notifications', headers=_auth(), json={})
    assert resp.status == falcon.HTTP_400


def test_parse_taf():
    from tafor.core.rpc.api import parse_taf

    data = parse_taf('TAF ZJHK 211338Z 211524 14004MPS 4500 -RA BKN030=', {})
    assert data['pass'] is True
    assert data['html']


def test_parse_metar():
    from tafor.core.rpc.api import parse_metar

    data = parse_metar('METAR ZJHK 210900Z 14004MPS 4500 -RA BKN030=', {})
    assert data['pass'] is True
    assert data['html']


def test_parse_sigmet():
    from tafor.core.rpc.api import parse_sigmet

    data = parse_sigmet(SIGMET_MESSAGE, {})
    assert data['pass'] is True
    assert data['html']


DEFAULT_TOKEN = 'VGhlIFZveWFnZSBvZiB0aGUgTW9vbg=='  # "The Voyage of the Moon"


class PingResource:

    def __init__(self, conf=None):
        self.conf = conf or FakeConf()

    @falcon.before(authorize)
    def on_get(self, req, resp):
        resp.media = {'ok': True}


@pytest.fixture
def ping_client():
    app = falcon.App()
    app.add_route('/ping', PingResource())
    return falcon.testing.TestClient(app)


def _bearer(ping_client, token):
    headers = {} if token is None else {'Authorization': token}
    return ping_client.simulate_get('/ping', headers=headers)


def test_authorize_valid_token_passes(ping_client):
    response = _bearer(ping_client, 'Bearer test-token')
    assert response.status == falcon.HTTP_200
    assert response.json == {'ok': True}


def test_authorize_case_insensitive_bearer_scheme(ping_client):
    assert _bearer(ping_client, 'bearer test-token').status == falcon.HTTP_200
    assert _bearer(ping_client, 'BEARER test-token').status == falcon.HTTP_200


def test_authorize_license_string_no_longer_works(ping_client):
    assert _bearer(ping_client, 'Bearer test-license').status == falcon.HTTP_401


def test_authorize_default_easter_egg_token_when_unset():
    class UnsetConf(FakeConf):
        authToken = DEFAULT_TOKEN

    app = falcon.App()
    app.add_route('/ping', PingResource(conf=UnsetConf()))
    response = falcon.testing.TestClient(app).simulate_get(
        '/ping', headers={'Authorization': 'Bearer {}'.format(DEFAULT_TOKEN)})
    assert response.status == falcon.HTTP_200

    # the easter egg decodes to the song title
    assert b'The Voyage of the Moon' in base64.b64decode(DEFAULT_TOKEN)


def test_authorize_malformed_header_is_401_not_500(ping_client):
    assert _bearer(ping_client, 'Bearer').status == falcon.HTTP_401
    assert _bearer(ping_client, 'Basic dXNlcjpwYXNz').status == falcon.HTTP_401
    assert _bearer(ping_client, '').status == falcon.HTTP_401
    assert _bearer(ping_client, 'Bearer   ').status == falcon.HTTP_401


def test_authorize_uses_constant_time_comparison():
    source = inspect.getsource(authorize)
    assert 'compare_digest' in source
    assert '== conf.license' not in source


RPC_TEST_PORT = 9407


def test_rpc_worker_stops_cleanly():
    database = createDatabase(uri='sqlite:///:memory:')
    app = makeApp(Repositories(database), FakeConf())
    worker = RpcWorker(app, port=RPC_TEST_PORT)

    # run() blocks; drive it on a plain thread like the QThread would
    thread = threading.Thread(target=worker.run, daemon=True)
    thread.start()

    try:
        deadline = time.time() + 5
        while time.time() < deadline:
            try:
                request = urllib.request.Request(
                    'http://127.0.0.1:{}/api/state'.format(RPC_TEST_PORT),
                    headers=_auth())
                response = urllib.request.urlopen(request)
                assert response.status == 200
                break
            except Exception:
                time.sleep(0.1)
        else:
            pytest.fail('RPC server never came up')
    finally:
        worker.stop()
        thread.join(timeout=5)
        database.engine.dispose()

    assert not thread.is_alive(), 'waitress run() did not return after close()'


def test_malformed_json_is_400(client):
    response = client.simulate_post(
        '/api/notifications',
        headers={**_auth(), 'Content-Type': 'application/json'},
        body='{not json')
    assert response.status == falcon.HTTP_400


@pytest.mark.parametrize('payload', ['[]', '"hello"', '123', 'null', 'true'])
def test_non_object_json_is_400(client, payload):
    response = client.simulate_post(
        '/api/notifications',
        headers={**_auth(), 'Content-Type': 'application/json'},
        body=payload)
    assert response.status == falcon.HTTP_400


def test_non_object_json_on_get_collection_is_400(client):
    response = client.simulate_get(
        '/api/metars',
        headers={**_auth(), 'Content-Type': 'application/json'},
        body='[]')
    assert response.status == falcon.HTTP_400


def test_json_body_exceeding_max_size_is_413(client):
    response = client.simulate_post(
        '/api/notifications',
        headers={**_auth(), 'Content-Type': 'application/json'},
        body=b' ' * (10 * 1024 * 1024 + 1))
    assert response.status == falcon.HTTP_413
