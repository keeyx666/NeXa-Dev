"""Start the private OpenAI-compatible Astra endpoint in this Linux workspace."""
from hashlib import file_digest
import os
from pathlib import Path
import re
import secrets
import stat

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


def main():
    os.umask(0o077)
    if not RUNTIME.is_file() or not os.access(RUNTIME, os.X_OK):
        raise RuntimeError('Local llama.cpp runtime missing')
    with MODEL.open('rb') as source:
        if file_digest(source, 'sha256').hexdigest() != SHA:
            raise RuntimeError('Qwen3 model checksum mismatch')
    prepare_key()
    os.chdir(STATE)
    args = [str(RUNTIME), '--offline', '--host', '127.0.0.1', '--port', '8792',
            '--api-key-file', str(KEY), '--alias', 'Astra', '-m', str(MODEL),
            '--no-webui', '--no-slots', '--no-warmup', '--no-context-shift',
            '--parallel', '1', '-ngl', '0', '-t', '3', '-c', '16384', '--cache-ram', '0',
            '--reasoning', 'off', '--chat-template-kwargs', '{"enable_thinking":false}',
            '--sleep-idle-seconds', '180', '--log-disable']
    os.execve(RUNTIME, args, {'HOME': str(STATE), 'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'})


if __name__ == '__main__':
    main()
