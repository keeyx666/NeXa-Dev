"""Live smoke for the separate private loopback service, never api.hainexa.com."""
from http.client import HTTPConnection
from pathlib import Path
import json
from time import monotonic


def request(path, key=None, payload=None):
    headers = {'Content-Type': 'application/json'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    client = HTTPConnection('127.0.0.1', 8792, timeout=90)
    try:
        started = monotonic()
        client.request('GET' if payload is None else 'POST', path,
                       body=json.dumps(payload).encode() if payload else None, headers=headers)
        reply = client.getresponse()
        if reply.status != 200 or not payload or not payload.get('stream'):
            return reply.status, reply.read(256 * 1024)
        assert reply.getheader('Content-Type').startswith('text/event-stream')
        text, first, end = '', None, False
        for raw in reply:
            if not raw.startswith(b'data: '):
                continue
            if raw.strip() == b'data: [DONE]':
                end = True
                break
            chunk = json.loads(raw[6:])
            if chunk.get('choices'):
                text += chunk['choices'][0]['delta'].get('content') or ''
                if text and first is None:
                    first = monotonic() - started
        assert end and first is not None and text.strip(), 'incomplete stream'
        print(f'TTFT {first:.2f}s, [DONE], visible {len(text)} chars')
        return reply.status, text.strip()
    finally:
        client.close()


def main():
    key = (Path(__file__).resolve().parents[2] / '.nexa-astra/rikka-lokal.txt').read_text().strip()
    path = '/v1/chat/completions'
    prompt = {'model':'Astra', 'temperature':0, 'max_tokens':48, 'stream':True, 'messages':[
        {'role':'system','content':'Kamu Astra, asisten lokal NeXa Dev. Jawab singkat dalam bahasa Indonesia.'},
        {'role':'user','content':'Selesaikan 7 + 5. Format jawaban: 7 + 5 = hasil.'}]}
    for bad in (None, 'invalid-local-test'):
        assert request('/v1/models', bad)[0] == 401
        assert request(path, bad, prompt)[0] == 401
    status, data = request('/v1/models', key)
    assert status == 200 and [m['id'] for m in json.loads(data)['data']] == ['Astra']
    status, text = request(path, key, prompt)
    assert status == 200 and '12' in text and '<think>' not in text
    prompt['messages'].extend([{'role':'assistant', 'content':text},
                               {'role':'user', 'content':'Hasil tadi ditambah 3 berapa? Jawab dengan angka.'}])
    prompt['stream'] = False
    status, data = request(path, key, prompt)
    assert status == 200
    follow = json.loads(data)['choices'][0]['message']['content'].strip()
    print('Astra loopback; auth rejected 4/4; catalog OK; streamed answer:', repr(text[:48]), 'follow-up:', repr(follow[:48]))
    assert follow and '<think>' not in follow


if __name__ == '__main__':
    main()
