"""Live smoke for the separate private loopback service, never api.hainexa.com."""
from argparse import ArgumentParser
from http.client import HTTPConnection
from pathlib import Path
import json
from statistics import median
from time import monotonic

NAMES = ['Astra', 'Astra-NoContext']


def request(path, key=None, payload=None, *, dropped=None, samples=None):
    headers = {'Content-Type': 'application/json'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    client = HTTPConnection('127.0.0.1', 8792, timeout=90)
    try:
        started = monotonic()
        client.request('GET' if payload is None else 'POST', path,
                       body=json.dumps(payload).encode() if payload else None, headers=headers)
        reply = client.getresponse()
        if dropped is not None:
            assert reply.getheader('X-Astra-Dropped-Messages') == str(dropped), 'history not isolated'
        if reply.status != 200 or not payload or not payload.get('stream'):
            return reply.status, reply.read(256 * 1024)
        assert reply.getheader('Content-Type').startswith('text/event-stream')
        text, first, end = '', None, False
        usage = timings = None
        for raw in reply:
            if not raw.startswith(b'data: '):
                continue
            if raw.strip() == b'data: [DONE]':
                end = True
                break
            chunk = json.loads(raw[6:])
            assert chunk.get('model') == payload['model'] and 'error' not in chunk
            usage = chunk.get('usage') or usage
            timings = chunk.get('timings') or timings
            if chunk.get('choices'):
                text += chunk['choices'][0]['delta'].get('content') or ''
                if text and first is None:
                    first = monotonic() - started
        assert end and first is not None and text.strip(), 'incomplete stream'
        if samples is not None:
            elapsed = monotonic() - started
            assert usage and timings and usage['prompt_tokens_details']['cached_tokens'] == 0
            assert usage['completion_tokens'] == payload['max_tokens']
            assert timings['predicted_per_second'] > 0 and timings['prompt_per_second'] > 0
            samples.append({'ttft_s': first, 'total_s': elapsed, 'decode_tps': timings['predicted_per_second'],
                            'prefill_tps': timings['prompt_per_second'], 'prompt_tokens': usage['prompt_tokens'],
                            'completion_tokens': usage['completion_tokens']})
        print(f'TTFT {first:.2f}s, [DONE], visible {len(text)} chars')
        return reply.status, text.strip()
    finally:
        client.close()


def speed_test(key):
    # Fixed synthetic input; count model tokens, not characters, frames or heartbeats.
    payload = {'model': NAMES[1], 'messages': [{'role': 'user', 'content': (
        'Tulis 15 kalimat berbeda tentang pantai saat matahari terbenam. '
        'Beri nomor dan rincian pada tiap kalimat.')}], 'temperature': 0, 'seed': 10,
        'max_tokens': 48, 'stream': True, 'stream_options': {'include_usage': True}}
    samples = []
    for _ in range(3):
        status, _ = request('/v1/chat/completions', key, payload, dropped=0, samples=samples)
        assert status == 200, f'Benchmark interrupted, HTTP {status}'
    assert len(samples) == 3 and len({s['prompt_tokens'] for s in samples}) == 1
    print('Median, 3 completed streams:', json.dumps({
        field: round(median(s[field] for s in samples), 3) for field in samples[0]}))


def main(speed=False):
    path_key = Path(__file__).resolve().parents[2] / '.nexa-astra/rikka-lokal.txt'
    if path_key.is_symlink() or not path_key.is_file() or path_key.stat().st_mode & 0o077:
        raise PermissionError('Expected a private local key file')
    key = path_key.read_text().strip()
    path = '/v1/chat/completions'
    prompt = {'model':'Astra', 'temperature':0, 'max_tokens':48, 'stream':True, 'messages':[
        {'role':'system','content':'Kamu Astra, asisten lokal NeXa Dev. Jawab singkat dalam bahasa Indonesia.'},
        {'role':'user','content':'Selesaikan 7 + 5. Format jawaban: 7 + 5 = hasil.'}]}
    for bad in (None, 'invalid-local-test'):
        assert request('/v1/models', bad)[0] == 401
        assert request(path, bad, prompt)[0] == 401
    status, data = request('/v1/models', key)
    models = json.loads(data)['data']
    assert status == 200 and [m['id'] for m in models] == NAMES
    ctx = models[0]['meta']['n_ctx']
    assert ctx == models[0]['meta']['n_ctx_train'] == 40960
    assert request('/completion', key, prompt)[0] == 404
    print('Chat models:', NAMES, 'native window:', ctx)
    status, text = request(path, key, prompt)
    assert status == 200 and '12' in text and '<think>' not in text
    prompt['messages'].extend([{'role':'assistant', 'content':text},
                               {'role':'user', 'content':'Hasil tadi ditambah 3 berapa? Jawab dengan angka.'}])
    prompt['stream'] = False
    status, data = request(path, key, prompt)
    assert status == 200
    follow = json.loads(data)['choices'][0]['message']['content'].strip()
    print('Astra loopback; auth rejected 4/4; catalog OK; streamed answer:', repr(text[:48]), 'follow-up:', repr(follow[:48]))
    assert '15' in follow and '<think>' not in follow
    # Identical prompt-token counts with/without a long history prove what the model actually saw.
    question = {'role': 'user', 'content': '7 + 5 = ? Jawab dengan angka saja.'}
    single = {'model': NAMES[1], 'messages': [question], 'temperature': 0}
    status, raw = request(path, key, single, dropped=0)
    baseline = json.loads(raw)
    assert status == 200 and baseline['model'] == NAMES[1]
    assert baseline['choices'][0]['finish_reason'] == 'stop'
    long_history = [{'role': 'user', 'content': 'a ' * (ctx + 100)},
                    {'role': 'assistant', 'content': 'OK'}, question]
    status, raw = request(path, key, dict(single, messages=long_history), dropped=2)
    reply = json.loads(raw)
    assert status == 200 and reply['usage']['prompt_tokens'] == baseline['usage']['prompt_tokens']
    assert reply['usage']['prompt_tokens_details']['cached_tokens'] == 0
    status, out = request(path, key, dict(single, stream=True, messages=long_history), dropped=2)
    assert status == 200 and out
    status, out = request(path, key, dict(single, model=NAMES[0], stream=True, messages=long_history), dropped=2)
    assert status == 200 and out
    status, raw = request(path, key, dict(single, messages=long_history[:1]))
    assert status == 400 and json.loads(raw)['error']['type'] == 'exceed_context_size_error'
    print('Long chat: oldest turn removed; fresh: prompt tokens', baseline['usage']['prompt_tokens'],
          'with/without history, no prefix cache. Oversized last message not truncated.')
    if speed:
        speed_test(key)


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--speed', action='store_true', help='Also time three fixed, uncached streaming answers')
    main(parser.parse_args().speed)
