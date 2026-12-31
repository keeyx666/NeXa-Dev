import contextlib
from io import StringIO
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.gateway_probe import probe
from scripts.gateway_probe_report import main, write_evidence


class ProbeEvidenceTests(unittest.TestCase):
    def test_failed_dns_writes_all_evidence_and_returns_failure(self):
        def unavailable(*_):
            raise socket.gaierror('private diagnostic not for CI')
        result = probe(unavailable)
        with TemporaryDirectory() as folder, contextlib.redirect_stdout(StringIO()) as console:
            root = Path(folder)
            summary = root / 'summary.md'
            code = write_evidence(result, root / 'evidence', commit='ab' * 20,
                                  checked_at='2026-12-31T00:00:00+00:00', summary=summary)
            self.assertEqual(1, code)
            self.assertEqual(result, json.loads((root / 'evidence/probe.json').read_text()))
            self.assertEqual('ab' * 20 + '\n', (root / 'evidence/commit.txt').read_text())
            self.assertEqual('2026-12-31T00:00:00+00:00\n', (root / 'evidence/checked-at.txt').read_text())
            self.assertIn('gate FAILED', summary.read_text())
            self.assertIn('dns_resolution_failed', console.getvalue())
            self.assertNotIn('private diagnostic', console.getvalue())

    def test_success_also_records_limitations(self):
        with TemporaryDirectory() as folder, contextlib.redirect_stdout(StringIO()):
            summary = Path(folder) / 'summary.md'
            self.assertEqual(0, write_evidence({'ok': True}, Path(folder) / 'out',
                commit='12' * 20, checked_at='2026-12-31T00:00:00+00:00', summary=summary))
            self.assertIn('does not establish owner login', summary.read_text())

    def test_ci_entrypoint_never_reads_optional_owner_token(self):
        with patch.dict(os.environ, {'GITHUB_SHA': 'ab' * 20, 'NEXA_OWNER_PROBE_TOKEN': 'must-not-be-used'}), \
             patch('scripts.gateway_probe_report.probe', return_value={'ok': False}) as fetch, \
             patch('scripts.gateway_probe_report.write_evidence', return_value=1) as write:
            self.assertEqual(1, main())
            fetch.assert_called_once_with()
            self.assertNotIn('must-not-be-used', str(write.call_args))

    def test_real_failed_exit_does_not_prevent_report_writes_under_bash_errexit(self):
        # Reproduces the runner's `bash -e` semantics without accessing the network.
        with TemporaryDirectory() as folder:
            root = Path(folder) / 'out'
            source = ('from scripts.gateway_probe_report import write_evidence; '
                      'raise SystemExit(write_evidence({"ok":False}, ' + repr(str(root)) +
                      ', commit="' + 'ab' * 20 + '", checked_at="fixture-time"))')
            process = subprocess.run([sys.executable, '-c', source], capture_output=True, text=True)
            self.assertEqual(1, process.returncode)
            self.assertTrue((root / 'probe.json').is_file())
            self.assertTrue((root / 'commit.txt').is_file())
            self.assertTrue((root / 'checked-at.txt').is_file())

    def test_invalid_commit_does_not_publish_misattributed_evidence(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / 'out'
            with self.assertRaises(ValueError):
                write_evidence({'ok': True}, root, commit='main', checked_at='fixture-time')
            self.assertFalse(root.exists())
