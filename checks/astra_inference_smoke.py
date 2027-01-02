"""Offline Linux ARM64 smoke. Only a private Unix socket; no gateway/provider credentials."""
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT.parent / 'models/Qwen3-0.6B-Q8_0.gguf'


class UnixHTTP(HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(90)
        self.sock.connect(self.host)


def run():
    with MODEL.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != '9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031':
            raise ValueError('Model mismatch')
    with TemporaryDirectory(dir='/tmp') as folder:
        path = folder + '/astra.sock'
        command = [str(ROOT / 'local-runtime/run-qwen-coder.sh'), '--offline', '--no-webui', '--no-warmup',
                   '--host', path, '-m', str(MODEL), '-t', '3', '-c', '3072', '--parallel', '1', '-ngl', '0']
        proc = subprocess.Popen(command, cwd=folder, env={'HOME': folder, 'PATH': '/usr/bin:/bin'},
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(240):
                if proc.poll() is not None: raise RuntimeError('Model process exited: %s' % proc.returncode)
                if os.path.exists(path):
                    with socket.socket(socket.AF_UNIX) as probe:
                        probe.settimeout(2)
                        try:
                            probe.connect(path)
                            probe.sendall(b'GET /health HTTP/1.0\r\nHost: localhost\r\n\r\n')
                            if b' 200 ' in probe.recv(100): break
                        except OSError: pass
                time.sleep(.25)
            else: raise RuntimeError('Local runtime did not become ready')
            client = UnixHTTP(path)
            try:
                raw = ('<|im_start|>system\nKamu Astra, asisten lokal NeXa Dev. Jawab singkat dan akurat dalam bahasa pengguna. '
                       'Jangan mengaku telah membuka internet, mengubah berkas, atau menjalankan perintah.<|im_end|>\n'
                       '<|im_start|>user\nSelesaikan 7 + 5. Format jawaban: 7 + 5 = hasil.<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n')
                start = time.monotonic()
                client.request('POST', '/completion', json.dumps(dict(prompt=raw, n_predict=24, temperature=0,
                               stream=True, stop=['<|im_end|>','<|im_start|>'])), {'Content-Type':'application/json','Host':'localhost'})
                resp = client.getresponse()
                if resp.status != 200: raise RuntimeError('Failed response: %d' % resp.status)
                text = ''; first = None; stop = False
                for line in resp:
                    if not line.startswith(b'data: '): continue
                    event = json.loads(line[6:]); text += event.get('content','')
                    if first is None and text: first = time.monotonic()-start
                    if event.get('stop'):
                        stop = True
                        break
                print('Offline ARM64:', repr(text.strip()[:32]), 'stop:', stop, 'TTFT:', first, 'seconds')
                if not stop or text.strip() not in ('7 + 5 = 12', '7 + 5 = 12.'):
                    raise AssertionError('Expected the completed equation')
            finally: client.close()
        finally:
            proc.terminate()
            try: proc.wait(6)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()


if __name__ == '__main__': run()
