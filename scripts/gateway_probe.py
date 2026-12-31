"""Read-only TLS/HTTP checks against a fixed NeXa host; no inference or mutations."""
from http.client import HTTPSConnection
import json
import os
import socket
import ssl

HOST = 'api.hainexa.com'
LIMIT = 16384


def request(path, token=None):
    connection = HTTPSConnection(HOST, timeout=15, context=ssl.create_default_context())
    try:
        headers = {'Accept': 'application/json', 'Accept-Encoding': 'identity'}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        connection.request('GET', path, headers=headers)
        response = connection.getresponse()
        raw = response.read(LIMIT + 1)
        media = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
        if len(raw) > LIMIT or media != 'application/json':
            raise ValueError('Invalid response envelope')
        return response.status, json.loads(raw.decode('utf-8'))
    finally:
        connection.close()


def category(error):
    if isinstance(error, socket.gaierror):
        return 'dns_resolution_failed'
    if isinstance(error, ssl.SSLCertVerificationError):
        return 'tls_certificate_failed'
    if isinstance(error, ssl.SSLError):
        return 'tls_handshake_failed'
    if isinstance(error, TimeoutError):
        return 'connection_timed_out'
    if isinstance(error, (ValueError, UnicodeError)):
        return 'invalid_response_envelope'
    return 'http_connection_failed'


def probe(fetch=request, *, owner_token=None):
    checks = []
    for name, path, token, status, predicate in (
        ('https_health', '/healthz', None, 200, lambda value: value == {'status': 'ok'}),
        ('database_readiness', '/readyz', None, 200, lambda value: value == {'status': 'ok'}),
        ('anonymous_owner_denied', '/v1/models', None, 401, lambda value: isinstance(value, dict) and 'error' in value),
        ('invalid_owner_denied', '/v1/models', 'invalid-readonly-probe', 401, lambda value: isinstance(value, dict) and 'error' in value),
    ):
        try:
            code, value = fetch(path, token)
            checks.append({'check': name, 'ok': code == status and predicate(value), 'http_status': code})
        except Exception as error:
            checks.append({'check': name, 'ok': False, 'error': category(error)})
    if owner_token:
        try:
            code, value = fetch('/v1/models', owner_token)
            data = value.get('data') if isinstance(value, dict) else None
            valid = (code == 200 and isinstance(data, list) and bool(data)
                     and all(isinstance(row, dict) and isinstance(row.get('id'), str) and row['id'] for row in data))
            checks.append({'check': 'owner_live_catalog', 'ok': valid, 'http_status': code})
        except Exception as error:
            checks.append({'check': 'owner_live_catalog', 'ok': False, 'error': category(error)})
    return {'host': HOST, 'checks': checks, 'ok': all(item['ok'] for item in checks),
            'owner_catalog_checked': bool(owner_token), 'live_inference_checked': False}


def main():
    result = probe(owner_token=os.environ.get('NEXA_OWNER_PROBE_TOKEN') or None)
    print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
