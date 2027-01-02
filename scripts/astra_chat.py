"""Text-only Astra Chat Completions, restricted to this device and one private worker."""
from contextlib import closing, contextmanager
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import select
import socket
import threading


DEFAULT = 'Astra'
FRESH = 'Astra-NoContext'
MODELS = (DEFAULT, FRESH)
# Transport and concurrent memory guards on the phone, not token or usage quotas.
MAX_BYTES = 8 * 1024 * 1024
SLOT_WAIT = 2.0
CHAT = '/v1/chat/completions'
OPTIONS = ('temperature', 'top_p', 'top_k', 'min_p', 'typical_p', 'seed', 'stop',
           'presence_penalty', 'frequency_penalty', 'repeat_penalty', 'repeat_last_n',
           'stream', 'stream_options', 'logit_bias', 'logprobs', 'top_logprobs')


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()


class TooLarge(ValueError):
    """The current request alone cannot fit. Never silently truncate it."""


def text_content(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value and all(isinstance(x, dict) and x.get('type') == 'text'
                                                and isinstance(x.get('text'), str) for x in value):
        return '\n'.join(x['text'] for x in value)
    raise ValueError('text only')


def prepare(body):
    """Construct a new payload; untrusted extensions cannot supply a second prompt."""
    if not isinstance(body, dict) or body.get('model') not in MODELS:
        raise ValueError('model')
    if not isinstance(body.get('stream', False), bool):
        raise ValueError('stream')
    rows = body.get('messages')
    if not isinstance(rows, list) or not rows or not isinstance(rows[-1], dict):
        raise ValueError('messages')
    result = {key: body[key] for key in OPTIONS if key in body and body[key] is not None}
    result['model'] = DEFAULT
    # Do not impose an output ceiling. A caller can still deliberately request e.g. a short title.
    for field in ('max_completion_tokens', 'max_tokens', 'n_predict'):
        limit = body.get(field)
        if limit is None:
            continue
        if type(limit) is not int or limit < -1:
            raise ValueError('token budget')
        if limit > 0:
            result['max_tokens'] = limit
        break
    if body['model'] == FRESH:
        if rows[-1].get('role') != 'user':
            raise ValueError('last message must be the current user')
        text = text_content(rows[-1].get('content'))
        if not text.strip():
            raise ValueError('empty prompt')
        result.update(messages=[{'role': 'user', 'content': text}], cache_prompt=False)
        return result
    messages = []
    for row in rows:
        if not isinstance(row, dict) or row.get('role') not in ('system', 'developer', 'user', 'assistant', 'tool'):
            raise ValueError('role')
        item = {k: row[k] for k in ('role', 'name', 'tool_calls', 'tool_call_id') if k in row}
        if row.get('content') is None and row.get('tool_calls') and row['role'] == 'assistant':
            item['content'] = ''
        else:
            item['content'] = text_content(row.get('content'))
        messages.append(item)
    for field in ('tools', 'tool_choice', 'parallel_tool_calls', 'response_format'):
        if body.get(field) is not None:
            result[field] = body[field]
    result['messages'] = messages
    return result


def fit_history(request, capacity, count_tokens):
    """After a verified pre-generation overflow, find the longest suffix of whole turns."""
    rows = request['messages']
    starts = [i for i, row in enumerate(rows) if row['role'] == 'user']
    if not starts:
        raise TooLarge()
    # Keep system/developer instructions, the last question and all its tool messages together.
    def candidate(i):
        start = starts[i]
        pinned = [row for row in rows[:start] if row['role'] in ('system', 'developer')]
        return dict(request, messages=pinned + rows[start:])

    best = candidate(len(starts) - 1)
    if len(best['messages']) >= len(rows) or count_tokens(best) >= capacity:
        raise TooLarge()
    left, right = 0, len(starts) - 2
    while left <= right:
        mid = (left + right) // 2
        trial = candidate(mid)
        if len(trial['messages']) < len(rows) and count_tokens(trial) < capacity:
            best = trial
            right = mid - 1
        else:
            left = mid + 1
    return best


@contextmanager
def cancel_on_disconnect(peer, upstream):
    """Interrupt a blocked native read even if Stop was pressed before the first token."""
    if peer is None:
        yield
        return
    poller = select.poll()
    poller.register(peer, select.POLLHUP | select.POLLERR | select.POLLRDHUP)
    stopped = threading.Event()
    # getresponse() detaches the original socket on 'Connection: close'. Keep a separate
    # descriptor for shutdown, never an fd number that might be reused by another chat.
    with upstream.dup() as control:
        def watch():
            while not stopped.wait(.1):
                if poller.poll(0):
                    try:
                        control.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    return

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            yield
        finally:
            stopped.set()
            watcher.join()


class LocalConnection(HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.host)


class Worker:
    def __init__(self, path, key):
        self.path = path
        self.authorization = b'Bearer ' + key
        self.context = 0

    @contextmanager
    def request(self, path, body=None, *, peer=None):
        # Never forward the client's host, path, credentials, or arbitrary headers.
        # Bound silence, not total response time. Native streaming sends periodic heartbeats.
        timeout = 120 if path == CHAT and not body.get('stream') else 30
        with closing(LocalConnection(self.path, timeout=timeout)) as client:
            headers = {'Host': 'localhost', 'Authorization': self.authorization,
                       'Content-Type': 'application/json', 'Connection': 'close'}
            client.request('GET' if body is None else 'POST', path,
                           None if body is None else encode(body), headers)
            with cancel_on_disconnect(peer, client.sock):
                with client.getresponse() as response:
                    yield response

    def data(self, path, body=None):
        with self.request(path, body) as response:
            if response.status != 200:
                raise OSError('Local worker unavailable')
            return json.load(response)

    def catalog(self):
        info = self.data('/v1/models')['data'][0]
        if info['id'] != DEFAULT or info['meta']['n_ctx'] != self.context:
            raise OSError('Unexpected worker configuration')
        return {'object': 'list', 'data': [dict(info, id=name, aliases=[]) for name in MODELS]}

    def count(self, request):
        prompt = self.data('/apply-template', request)['prompt']
        encoded = self.data('/tokenize', {'content': prompt, 'add_special': True, 'parse_special': True})
        if not encoded['tokens']:
            raise OSError('No tokenizer result')
        return len(encoded['tokens'])

    @contextmanager
    def chat(self, request, *, peer=None):
        # Short chats use exactly one native call. Never retry streamed data or other failures.
        with self.request(CHAT, request, peer=peer) as reply:
            if reply.status == 200:
                yield reply, 0
                return
            if reply.status != 400:
                raise OSError('Local inference failed')
            error = json.load(reply).get('error', {})
            if error.get('type') != 'exceed_context_size_error' or error.get('n_ctx') != self.context:
                raise ValueError('Unsupported chat request')
        shorter = fit_history(request, self.context, self.count)
        with self.request(CHAT, shorter, peer=peer) as reply:
            if reply.status == 400:
                raise TooLarge()
            if reply.status != 200:
                raise OSError('Local inference failed')
            yield reply, len(request['messages']) - len(shorter['messages'])


class LocalHandler(BaseHTTPRequestHandler):
    # SSE events are small. Deliver them immediately, even with a previous write unacknowledged.
    disable_nagle_algorithm = True
    wbufsize = 0
    # Close each connection. Do not log prompts, keys, request paths or errors.
    server_version = 'Astra'
    sys_version = ''

    def log_message(self, *args):
        pass

    def handle(self):
        self.connection.settimeout(30)
        self.started = False
        try:
            super().handle()
        except TooLarge:
            self.fail(400, 'Pesan terbaru dan instruksi melebihi konteks lokal. Bagi pesan menjadi beberapa bagian.',
                      'exceed_context_size_error')
        except (ValueError, TypeError, RecursionError, OverflowError):
            self.fail(400, 'Periksa ID model, pesan teks, dan parameter permintaan.')
        except TimeoutError:
            self.fail(504, 'Astra tidak merespons. Coba chat baru dengan Astra-NoContext.', 'timeout')
        except (OSError, HTTPException, KeyError, IndexError):
            self.fail(503, 'Astra lokal belum siap.')

    def begin(self, status, content_type, dropped=0):
        self.started = True
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.send_header('X-Astra-Dropped-Messages', str(dropped))
        if status == 503:
            self.send_header('Retry-After', '2')

    def send_json(self, status, data, dropped=0):
        raw = encode(data)
        self.begin(status, 'application/json; charset=utf-8', dropped)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def fail(self, status, message, kind='invalid_request_error'):
        data = {'error': {'code': status, 'type': kind, 'message': message}}
        if not self.started:
            self.send_json(status, data)
        elif getattr(self, 'streaming', False):
            # Report an interrupted stream as an error, never fabricate a successful completion.
            self.wfile.write(b'data: ' + encode(data) + b'\n\n')

    def authorized(self):
        auth = self.headers.get_all('Authorization', [])
        if len(auth) == 1 and hmac.compare_digest(auth[0].encode(), self.server.worker.authorization):
            return True
        self.fail(401, 'Kunci lokal diperlukan.', 'authentication_error')
        return False

    def do_GET(self):
        if self.path == '/health':
            # Liveness of the engine is not evidence that the generation slot is free.
            if self.server.worker.data('/health').get('status') != 'ok':
                raise OSError('Worker not ready')
            self.send_json(200, {'status': 'ok'})
        elif self.authorized():
            if self.path == '/v1/models':
                self.send_json(200, self.server.worker.catalog())
            else:
                self.fail(404, 'Rute tidak tersedia.')

    def do_POST(self):
        if not self.authorized():
            return
        if self.path != CHAT:
            self.fail(404, 'Gunakan Chat Completions.')
            return
        lengths = self.headers.get_all('Content-Length', [])
        if self.headers.get('Transfer-Encoding') or len(lengths) != 1 or not lengths[0].isdecimal():
            self.fail(411, 'Diperlukan Content-Length.')
            return
        size = int(lengths[0])
        if size > MAX_BYTES:
            self.fail(413, 'Permintaan melebihi kapasitas memori layanan lokal.')
            return
        if self.headers.get_content_type() != 'application/json':
            self.fail(415, 'Gunakan application/json.')
            return
        raw = self.rfile.read(size)
        if len(raw) != size:
            return
        body = json.loads(raw.decode('utf-8'))
        request = prepare(body)
        name = body['model']
        discarded = len(body['messages']) - len(request['messages'])
        del body, raw
        if not self.server.slot.acquire(timeout=SLOT_WAIT):
            self.fail(503, 'Astra sedang menjawab. Hentikan balasan aktif sebelum mengirim ulang.', 'server_busy')
            return
        try:
            self.respond(request, name, discarded)
        finally:
            self.server.slot.release()

    def respond(self, request, name, discarded):
        with self.server.worker.chat(request, peer=self.connection) as (reply, dropped):
            dropped += discarded
            if not request.get('stream'):
                data = json.load(reply)
                data['model'] = name
                self.send_json(200, data, dropped)
                return
            if reply.headers.get_content_type() != 'text/event-stream':
                raise OSError('Missing stream')
            self.begin(200, 'text/event-stream; charset=utf-8', dropped)
            self.end_headers()
            self.streaming = True
            for line in reply:
                if line.strip() == b'data: [DONE]':
                    self.wfile.write(b'data: [DONE]\n\n')
                    return
                if name == FRESH and line.startswith(b'data: '):
                    part = json.loads(line[6:])
                    part['model'] = name
                    line = b'data: ' + encode(part) + b'\n'
                self.wfile.write(line)
            raise HTTPException('Native stream ended without a completion marker')


class LocalServer(ThreadingHTTPServer):
    def __init__(self, worker, port=8792):
        self.worker = worker
        self.slot = threading.Lock()
        self.clients = threading.BoundedSemaphore(8)
        super().__init__(('127.0.0.1', port), LocalHandler)

    def process_request(self, request, address):
        if not self.clients.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.clients.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.clients.release()

    def handle_error(self, request, address):
        # Socket errors are expected when the user taps Stop. No request data to stderr.
        pass
