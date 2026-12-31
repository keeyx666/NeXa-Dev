"""Persist sanitized fixed-host probe evidence BEFORE reporting an unhealthy exit.

No token is read or forwarded. This runner is for public CI, not owner acceptance.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re

from scripts.gateway_probe import HOST, probe


def write_evidence(result, directory, *, commit, checked_at, summary=None):
    if not re.fullmatch('[0-9a-f]{40}(?:[0-9a-f]{24})?', commit, re.ASCII):
        raise ValueError('Expected the exact checked-out commit')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    # probe() returns check labels, booleans, HTTP codes and sanitized categories,
    # never bodies, sessions or remote exception strings.
    report = json.dumps(result, indent=2, ensure_ascii=True) + '\n'
    (directory / 'probe.json').write_text(report, encoding='ascii')
    (directory / 'commit.txt').write_text(commit + '\n', encoding='ascii')
    (directory / 'checked-at.txt').write_text(checked_at + '\n', encoding='ascii')
    if summary is not None:
        with open(summary, 'a', encoding='utf-8') as output:
            output.write('## Production read-only evidence — not a deployment\n\n')
            output.write('Host: ' + HOST + '. Fixed HTTPS GET requests; no credentials, redirects, jobs, DNS changes or inference.\n\n')
            output.write('Commit: `' + commit + '`\n\n')
            output.write('Read-only gate passed.\n' if result['ok'] else
                         '**Production gate FAILED. Inspect sanitized probe.json.**\n')
            output.write('This does not establish owner login, required worker configuration, live inference or production recovery.\n')
    print(report, end='', flush=True)
    return 0 if result['ok'] else 1


def main():
    result = probe()  # Deliberately no optional owner token or secret environment.
    return write_evidence(result, 'production-evidence', commit=os.environ['GITHUB_SHA'],
        checked_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
        summary=os.environ.get('GITHUB_STEP_SUMMARY'))


if __name__ == '__main__':
    raise SystemExit(main())
