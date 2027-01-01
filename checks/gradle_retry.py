"""Bounded retry ONLY for known dependency-repository transport failures, not tests."""
import re
import subprocess
import sys
import time

TRANSIENT = re.compile(r'(?:Received status code (?:429|502|503|504) from server|'
                       r'(?:Could not GET|Could not HEAD).*?(?:timed out|Connection reset))', re.I)


def build(command, *, execute=None, sleep=time.sleep):
    execute = execute or subprocess.run
    for attempt, delay in enumerate((20, 60, None), start=1):
        result = execute(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(result.stdout or '', end='', flush=True)
        if result.returncode == 0:
            return 0
        if delay is None or not TRANSIENT.search(result.stdout or ''):
            return result.returncode
        print(f'::warning::Dependency transport failed (attempt {attempt}/3); waiting {delay}s. No test/emulator retry.', flush=True)
        sleep(delay)
    raise AssertionError('Unreachable')


if __name__ == '__main__':
    command = sys.argv[1:]
    if command[:1] == ['--']:
        command = command[1:]
    if not command or command[0] != 'gradle' or any('test' in arg.casefold() or 'connected' in arg.casefold() for arg in command[1:]):
        raise SystemExit('Only explicit Gradle build/lint commands are supported')
    raise SystemExit(build(command))
