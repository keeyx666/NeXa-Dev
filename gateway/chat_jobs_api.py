"""WSGI transport for durable chat jobs. Mount behind the NeXa gateway, not as a public dev server."""

from http import HTTPStatus
import json
import re
import sqlite3

from .jobs import Conflict, QueueFull

_COLLECTION = '/v1/chat/jobs'
_ITEM = re.compile(r'/v1/chat/jobs/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})(/cancel)?\Z')
_BEARER = re.compile(r'Bearer ([A-Za-z0-9._~+/=-]{1,4096})\Z', re.IGNORECASE | re.ASCII)
_LIMIT = 256 * 1024


class RequestError(Exception):
    def __init__(self, status, code):
        self.status = status
        self.code = code


def read_submission(environ):
    if environ.get('CONTENT_TYPE', '').split(';', 1)[0].strip().lower() != 'application/json':
        raise RequestError(415, 'expected_json')
    length = environ.get('CONTENT_LENGTH', '')
    if not re.fullmatch(r'[0-9]{1,10}', length):
        raise RequestError(400, 'invalid_body_length')
    length = int(length)
    if length > _LIMIT:
        raise RequestError(413, 'body_too_large')
    raw = environ['wsgi.input'].read(length)
    if len(raw) != length:
        raise RequestError(400, 'incomplete_body')
    try:
        submission = json.loads(raw.decode('utf-8'))
    except (ValueError, RecursionError) as invalid:
        raise RequestError(400, 'invalid_json') from invalid
    if not isinstance(submission, dict) or set(submission) != {'id', 'model', 'messages'}:
        raise RequestError(400, 'invalid_submission')
    return submission


def make_app(jobs, *, authenticate, allows):
    """authenticate(bearer) returns a verified stable account subject or None.

    All access is scoped to this subject, not any identity supplied in JSON.
    Execution is independent: run Jobs.run_one in a separate worker.
    """
    if not callable(authenticate) or not callable(allows):
        raise TypeError('Authentication and model policy are required')

    def dispatch(environ):
        path = environ.get('PATH_INFO', '')
        item = _ITEM.fullmatch(path)
        if path != _COLLECTION and item is None:
            return 404, {'error': 'not_found'}, []
        match = _BEARER.fullmatch(environ.get('HTTP_AUTHORIZATION', ''))
        subject = authenticate(match[1]) if match else None
        if not isinstance(subject, str) or not subject.strip() or len(subject) > 256:
            return 401, {'error': 'authentication_required'}, [('WWW-Authenticate', 'Bearer')]
        method = environ.get('REQUEST_METHOD')
        expected = 'POST' if item is None or item[2] else 'GET'
        if method != expected:
            return 405, {'error': 'method_not_allowed'}, [('Allow', expected)]
        if item is None:
            data = read_submission(environ)
            result = jobs.create(subject, data['id'], data['model'], data['messages'], allows=allows)
            return 202, result, []
        result = jobs.cancel(subject, item[1]) if item[2] else jobs.get(subject, item[1])
        return (404, {'error': 'not_found'}, []) if result is None else (200, result, [])

    def application(environ, start_response):
        try:
            status, payload, extras = dispatch(environ)
        except RequestError as error:
            status, payload, extras = error.status, {'error': error.code}, []
        except Conflict:
            status, payload, extras = 409, {'error': 'job_id_conflict'}, []
        except QueueFull:
            status, payload, extras = 429, {'error': 'queue_full'}, [('Retry-After', '3')]
        except PermissionError:
            status, payload, extras = 403, {'error': 'model_not_allowed'}, []
        except ValueError:
            status, payload, extras = 400, {'error': 'invalid_submission'}, []
        except sqlite3.OperationalError:
            status, payload, extras = 503, {'error': 'jobs_unavailable'}, [('Retry-After', '3')]
        except Exception:
            status, payload, extras = 500, {'error': 'internal_error'}, []
        # Avoid leaking prompt/result through intermediary caches or internal exception text.
        body = json.dumps(payload, ensure_ascii=True, separators=(',', ':')).encode('ascii')
        start_response(f'{status} {HTTPStatus(status).phrase}', [
            ('Content-Type', 'application/json; charset=utf-8'), ('Cache-Control', 'no-store'),
            ('Content-Length', str(len(body))), *extras,
        ])
        return [body]

    return application
