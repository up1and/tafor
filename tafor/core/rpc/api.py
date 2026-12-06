import os
import json
import hmac
import logging

import falcon

from uuid import uuid4

from tafor.core import root
from tafor.core.models import Metar, Other, Sigmet, Taf
from tafor.core.parsers.metar import MetarParser
from tafor.core.parsers.sigmet import SigmetParser
from tafor.core.parsers.taf import TafParser
from tafor.core.telegram.channels import createChannel

logger = logging.getLogger('tafor.rpc')


def as_bool(body, name):
    val = body.get(name)

    if isinstance(val, bool):
        return val

    if val is not None:
        msg = 'The value of the parameter must be "true" or "false".'
        raise falcon.errors.HTTPInvalidParam(msg, name)


def as_int(body, name, min_value=None, max_value=None):
    val = body.get(name)
    if val is None:
        return None

    if isinstance(val, bool):
        raise falcon.errors.HTTPInvalidParam('The value must be an integer.', name)

    if isinstance(val, int):
        parsed = val
    elif isinstance(val, str):
        try:
            parsed = int(val.strip())
        except ValueError:
            raise falcon.errors.HTTPInvalidParam('The value must be an integer.', name)
    else:
        raise falcon.errors.HTTPInvalidParam('The value must be an integer.', name)

    if min_value is not None and parsed < min_value:
        raise falcon.errors.HTTPInvalidParam(
            'The value must be at least {}.'.format(min_value), name
        )

    if max_value is not None and parsed > max_value:
        raise falcon.errors.HTTPInvalidParam(
            'The value must be at most {}.'.format(max_value), name
        )

    return parsed


def param_as_int(req, name, min_value=None, max_value=None, default=None):
    val = req.get_param_as_int(name, min_value=min_value, max_value=max_value)
    if val is None:
        val = as_int(req.context.body, name, min_value=min_value, max_value=max_value)
    return default if val is None else val

def flatten_tokens(parser, elements=None):
    tokens = []
    elements = parser.elements if elements is None else elements
    for e in elements:
        for token in (e.tokens.values() if isinstance(e.tokens, dict) else e.tokens):
            tokens.append((token['text'], not token['error']))

    return tokens

def validations(parser, elements=None):
    data = {
        'html': parser.renderer(style='html'),
        'tokens': flatten_tokens(parser, elements),
        'tips': parser.tips,
        'pass': parser.isValid()
    }
    return data

def parse_taf(message, kwargs):
    parser = TafParser(message, **kwargs)
    parser.validate()

    return validations(parser)

def parse_metar(message, kwargs):
    parser = MetarParser(message, trendOnly=True, **kwargs)
    parser.validate()

    # Trend publishing validates the trend groups only; the primary
    # report is context.
    return validations(parser, elements=parser.trends)

def parse_sigmet(message, kwargs):
    parser = SigmetParser(message, **kwargs)

    return validations(parser)

def webui():
    directory = ''
    paths = [os.path.join(root, '..', 'webui'), os.path.join(root, 'webui')]
    for path in paths:
        if os.path.exists(path):
            directory = os.path.abspath(path)
    return directory

def authorize(req, resp, resource, params):
    challenges = ['Bearer']
    conf = resource.conf

    if req.auth is None:
        description = ('Please provide an auth token as part of the request.')
        raise falcon.HTTPUnauthorized(title='Bearer Token Required', description=description, challenges=challenges)

    parts = req.auth.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != 'bearer':
        description = ('The Authorization header must use the Bearer scheme.')
        raise falcon.HTTPUnauthorized(title='Authentication Required', description=description, challenges=challenges)

    token = parts[1].strip()
    expected = (conf.authToken or '').encode('utf-8')
    if not hmac.compare_digest(token.encode('utf-8'), expected):
        description = ('The provided auth token is not valid. Please request a new token and try again.')
        raise falcon.HTTPUnauthorized(title='Authentication Required', description=description, challenges=challenges)

    req.context.user = 'webapi'


class LoggerComponent:

    def process_response(self, req, resp, resource, req_succeeded):
        logger.info('Request {} - "{} {}" {}'.format(req.remote_addr, req.method, req.relative_uri, resp.status))
        logger.debug('Response {}'.format(resp.media))


class JSONComponent:

    def process_request(self, req, resp):
        req.context.body = {}

        if req.content_length in (None, 0):
            return

        max_body_size = 10 * 1024 * 1024
        body = req.bounded_stream.read(max_body_size + 1) if req.content_length <= max_body_size else None
        if body is None or len(body) > max_body_size:
            raise falcon.HTTPContentTooLarge(
                title='Content Too Large',
                description='The request body exceeds the maximum allowed size.'
            )

        try:
            data = json.loads(body.decode('utf-8'))

        except (ValueError, UnicodeDecodeError):
            raise falcon.HTTPBadRequest(title='Malformed JSON',
                                   description='Could not decode the request body. The JSON was incorrect or not encoded as UTF-8.')

        if not isinstance(data, dict):
            raise falcon.HTTPBadRequest(
                title='Invalid JSON',
                description='The JSON request body must be an object.',
            )

        req.context.body = data


class MainResource:

    def on_get(self, req, resp):
        resp.text = ('\nAll in the Sea of Sky, my love\n'
                     'The moonships sail and fly, my love\n'
                     'Though many are their kind, my love\n'
                     'Though all need but one wind\n'
                     'To make their starry way, to make their starry way.\n'
                     '\n'
                     '    ~ The Voyage of the Moon\n')


class StateResource:

    def __init__(self, context, conf, transmission=None):
        self.context = context
        self.conf = conf
        self.transmission = transmission

    @falcon.before(authorize)
    def on_get(self, req, resp):
        # The counters are reconciled lazily: report the values the next
        # dispatch will use, not yesterday's series.
        self.context.sequence.rollover()

        data = {
            'aftn': {
                'channel': self.conf.channel,
                'number': self.conf.channelSequenceNumber,
                'length': self.conf.channelSequenceLength,
            },
            'address': {
                'taf': self.conf.tafAddress,
                'trend': self.conf.trendAddress,
                'sigmet': self.conf.sigmetAddress,
                'airmet': self.conf.airmetAddress,
            },
            'originator': self.conf.originatorAddress,
            'file': {
                'number': self.conf.fileSequenceNumber,
            },
            'busy': bool(self.transmission and self.transmission.isBusy),
            'time': falcon.http_now()
        }
        resp.media = data


class NotificationResource:

    def __init__(self, context, conf):
        self.context = context
        self.conf = conf

    @falcon.before(authorize)
    def on_post(self, req, resp):
        message = req.get_param('message') or req.context.body.get('message')
        if message:
            message = message.strip()

        if not message:
            raise falcon.HTTPBadRequest(title='Message Required', description='Please provide a notification message.')

        if not (message.startswith(('METAR', 'SPECI')) or 'SIGMET' in message or 'AIRMET' in message):
            raise falcon.HTTPBadRequest(title='Invalid Message', description='Only METAR/SPECI, SIGMET or AIRMET message can be supported.')

        media = {
            'message': message,
            'created': falcon.http_now()
        }

        if message.startswith(('METAR', 'SPECI')):
            validation = req.get_param_as_bool('validation', blank_as_true=False, default=False) or as_bool(req.context.body, 'validation')

            self.context.notification.metar.setState({
                'message': message,
                'validation': validation
            })

            if validation:
                kwargs = {
                    'visHas5000': self.conf.visHas5000,
                    'cloudHeightHas450': self.conf.cloudHeightHas450,
                    'weakPrecipitationVerification': self.conf.weakPrecipitationVerification,
                }
                media['validations'] = parse_metar(message, kwargs)

        if 'SIGMET' in message or 'AIRMET' in message:
            self.context.notification.sigmet.setState({
                'message': message
            })

        resp.status = falcon.HTTP_CREATED
        resp.media = media


class ResourceCollection:

    def __init__(self, repository, conf):
        self.repository = repository
        self.conf = conf

    def args(self, req):
        page = param_as_int(req, 'page', min_value=1, default=1)
        limit = param_as_int(req, 'limit', min_value=1, max_value=200, default=20)
        return page, limit

    def dump(self, items):
        data = []
        for item in items:
            data.append({
                'uuid': item.uuid,
                'type': item.type,
                'message': item.text,
                'created': falcon.dt_to_http(item.created)
            })
        return data

    def links(self, req, pagination, endpoint):
        info = {}
        params = req.params.copy()
        route = req.prefix + endpoint
        if pagination.hasPrev:
            params['page'] = pagination.prevNum
            url = route + falcon.to_query_str(params)
            info['prev'] = url
        if pagination.hasNext:
            params['page'] = pagination.nextNum
            url = route + falcon.to_query_str(params)
            info['next'] = url

        return info


class MetarsResource(ResourceCollection):

    @falcon.before(authorize)
    def on_get(self, req, resp):
        page, limit = self.args(req)
        pagination = self.repository.paginated(Metar, page=page, perPage=limit)

        metars = self.dump(pagination.items)
        links = self.links(req, pagination, '/api/metars')

        resp.media = {
            'metars': metars,
            'links': links
        }


class TafsResource(ResourceCollection):

    @falcon.before(authorize)
    def on_get(self, req, resp):
        page, limit = self.args(req)
        pagination = self.repository.paginated(Taf, page=page, perPage=limit)

        tafs = self.dump(pagination.items)
        links = self.links(req, pagination, '/api/tafs')

        resp.media = {
            'tafs': tafs,
            'links': links
        }


class SigmetsResource(ResourceCollection):

    @falcon.before(authorize)
    def on_get(self, req, resp):
        page, limit = self.args(req)
        since = req.get_param('since') or req.context.body.get('since')

        if since:
            try:
                since = falcon.http_date_to_dt(since)
            except Exception:
                raise falcon.HTTPBadRequest(title='Invalid Parameter', description='Require RFC 1123 date string.')

        pagination = self.repository.paginated(Sigmet, since=since, page=page, perPage=limit)

        sigmets = self.dump(pagination.items)
        links = self.links(req, pagination, '/api/sigmets')

        resp.media = {
            'sigmets': sigmets,
            'links': links
        }


class OthersResource(ResourceCollection):

    def __init__(self, context, repository, conf):
        super().__init__(repository, conf)
        self.context = context

    @falcon.before(authorize)
    def on_get(self, req, resp):
        page, limit = self.args(req)

        pagination = self.repository.paginated(Other, page=page, perPage=limit)

        others = self.dump(pagination.items)
        links = self.links(req, pagination, '/api/others')

        resp.media = {
            'others': others,
            'links': links
        }

    @falcon.before(authorize)
    def on_post(self, req, resp):
        priority = req.get_param('priority') or req.context.body.get('priority')
        address = req.get_param('address') or req.context.body.get('address')
        message = req.get_param('message') or req.context.body.get('message')

        if isinstance(address, list):
            address = ' '.join(address)

        priority = priority.strip() if priority else ''
        address = address.strip() if address else ''
        message = message.strip() if message else ''

        if not all([priority, address, message]):
            raise falcon.HTTPBadRequest(title='Message Required', description='Please provide priority indicator, addresses and message text.')

        uuid = str(uuid4())
        custom = Other(uuid=uuid, text=message, source='api')
        custom.priority = priority
        custom.address = address
        self.context.other.submit(custom)

        generator = createChannel('aftn', self.conf).generate(custom, priority=priority, address=address)

        resp.status = falcon.HTTP_CREATED
        resp.media = {
            'uuid': uuid,
            'message': generator.toString(),
            'type': 'other',
            'created': falcon.http_now()
        }


def create_app(context, repositories, conf, transmission=None):
    """Build the falcon application with injectable dependencies.
    """
    middleware = [JSONComponent(), LoggerComponent()]
    app = falcon.App(middleware=middleware, cors_enable=True)

    app.add_route('/api/state', StateResource(context, conf, transmission))
    app.add_route('/api/metars', MetarsResource(repositories.metar, conf))
    app.add_route('/api/tafs', TafsResource(repositories.taf, conf))
    app.add_route('/api/sigmets', SigmetsResource(repositories.sigmet, conf))
    app.add_route('/api/others', OthersResource(context, repositories.message, conf))
    app.add_route('/api/notifications', NotificationResource(context, conf))

    static = webui()
    if static:
        app.add_static_route('/', static, fallback_filename=os.path.join(static, 'index.html'))
        app.add_static_route('/static', os.path.join(static, 'static'))
    else:
        app.add_route('/', MainResource())

    return app
