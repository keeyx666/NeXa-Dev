"""Run gradle with retries for transient network failures."""
import subprocess
import sys
import time


def main():
    attempts = 3
    last = None
    for attempt in range(attempts):
        last = subprocess.run(sys.argv[1:])
        if last.returncode == 0:
            return 0
        time.sleep(5 * (attempt + 1))
    return last.returncode if last else 1


if __name__ == '__main__':
    raise SystemExit(main())
