"""Start the private OpenAI-compatible Astra endpoint in this Linux workspace."""
from hashlib import file_digest
import os
from pathlib import Path
import re
import secrets
import stat
import signal
import subprocess
import tempfile
import time
from http.client import HTTPException

if __package__:
    from .astra_chat import LocalServer, Worker
else:
    from astra_chat import LocalServer, Worker

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT.parent / 'models' / 'Qwen3-0.6B-Q8_0.gguf'
SHA = '9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031'
STATE = ROOT.parent / '.nexa-astra'
RUNTIME = ROOT / 'local-runtime' / 'run-qwen-coder.sh'
KEY = STATE / 'rikka-lokal.txt'


def prepare_key():
    STATE.mkdir(mode=0o700, exist_ok=True)
    if STATE.is_symlink() or STATE.stat().st_mode & 0o077:
        raise PermissionError('Private state directory required')
    try:
        fd = os.open(KEY, os.O_CREAT | os.O_WRONLY | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        meta = KEY.lstat()
        if (not stat.S_ISREG(meta.st_mode) or meta.st_mode & 0o077 or meta.st_size > 128
                or not re.fullmatch(rb'astra-[A-Za-z0-9_-]{43}\n?', KEY.read_bytes())):
            raise PermissionError('Invalid or non-private local key; not replacing it')
    else:
        with os.fdopen(fd, 'w', encoding='ascii') as handle:
            handle.write('astra-' + secrets.token_urlsafe(32) + '\n')


def cpu_args(allowed, capacities):
    """Use two performance cores for decode only on a known heterogeneous CPU."""
    count = len(allowed)
    batch = min(6, count)
    if count >= 4 and all(capacities.get(i, 0) > 0 for i in allowed):
        ranked = sorted(allowed, key=capacities.get, reverse=True)
        if capacities[ranked[1]] * 4 >= capacities[ranked[2]] * 5:
            # Explicitly reset the batch mask; otherwise it inherits the two decode cores.
            return ['-t', '2', '-tb', str(batch),
                    '--cpu-mask', format(sum(1 << i for i in ranked[:2]), 'x'),
                    '--cpu-mask-batch', format(sum(1 << i for i in allowed), 'x')]
    return ['-t', str(min(3, count)), '-tb', str(batch)]


def performance_args():
    try:
        allowed = sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        allowed = list(range(os.cpu_count() or 1))
    try:
        capacities = {i: int(Path(f'/sys/devices/system/cpu/cpu{i}/cpu_capacity').read_text())
                      for i in allowed}
    except (OSError, ValueError):
        capacities = {}
    try:
        info = Path('/proc/meminfo').read_text()
        available = int(re.search(r'^MemAvailable:\s+(\d+) kB', info, re.M)[1])
    except (OSError, TypeError, ValueError):
        available = 0
    # Full-context repacked worker measured ~2.6 GiB RSS. Keep headroom for Android.
    weights = ['--repack', '--load-mode', 'none'] if available >= 3328 * 1024 else ['--no-repack']
    return cpu_args(allowed, capacities) + weights


def launch_args(path, context=0):
    # 0 reads the GGUF context length. Compact KV tensors and a single slot fit this phone.
    return [str(RUNTIME), '--offline', '--host', path, '--alias', 'Astra',
            '--api-key-file', str(KEY), '-m', str(MODEL), '--no-webui', '--no-slots',
            '--no-warmup', '--context-shift', '--predict', '-1',
            '--parallel', '1', '-ngl', '0', *performance_args(), '-c', str(context),
            '--flash-attn', 'on', '-ctk', 'q8_0', '-ctv', 'q4_0', '-b', '64', '-ub', '64',
            '--sse-ping-interval', '2',
            '--cache-ram', '0', '--reasoning', 'off', '--chat-template-kwargs', '{"enable_thinking":false}',
            '--sleep-idle-seconds', '180', '--log-disable']


def wait_ready(process, worker, context):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('Astra engine stopped during startup')
        try:
            if worker.data('/health').get('status') == 'ok':
                break
        except (OSError, HTTPException):
            pass
        time.sleep(.2)
    else:
        raise TimeoutError('Local model not ready')
    meta = worker.data('/v1/models')['data'][0]['meta']
    worker.context = meta['n_ctx']
    if worker.context != (context or meta['n_ctx_train']):
        raise RuntimeError('Unexpected context length')
    config = worker.data('/props')['default_generation_settings']['params']
    if config.get('n_predict') != -1:
        raise RuntimeError('Unexpected generation cap')


def serve(port=8792, context=0):
    os.umask(0o077)
    if not RUNTIME.is_file() or not os.access(RUNTIME, os.X_OK):
        raise RuntimeError('Local llama.cpp runtime missing')
    with MODEL.open('rb') as source:
        if file_digest(source, 'sha256').hexdigest() != SHA:
            raise RuntimeError('Qwen3 model checksum mismatch')
    prepare_key()
    # The native routes are private; clients cannot call raw /completion or override the policy.
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='astra-') as directory:
        path = directory + '/worker.sock'
        worker = Worker(path, KEY.read_bytes().strip())
        with LocalServer(worker, port) as server:
            args = launch_args(path, context)
            process = subprocess.Popen(args, cwd=directory,
                                       env={'HOME': directory, 'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'},
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                wait_ready(process, worker, context)
                print('Astra ready: loopback', server.server_port, 'context', worker.context,
                      'n_predict=-1; context-shift enabled; decode/batch',
                      args[args.index('-t') + 1], args[args.index('-tb') + 1],
                      'repack', '--repack' in args, flush=True)
                server.timeout = 2
                while process.poll() is None:
                    server.handle_request()
                raise RuntimeError('Astra worker exited')
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def stop(*_):
    raise SystemExit(0)


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, stop)
    serve()
