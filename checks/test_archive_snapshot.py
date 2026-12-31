"""Host regression tests for the emulator's stopped SQLite snapshot reader."""
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import emulator_archive as archive


class ArchiveSnapshotTests(unittest.TestCase):
    @contextmanager
    def database(self, wal=False):
        with TemporaryDirectory(prefix='nexa-source-') as folder:
            path = Path(folder) / 'source.db'
            with closing(sqlite3.connect(path)) as db:
                if wal:
                    self.assertEqual(db.execute('PRAGMA journal_mode=WAL').fetchone(), ('wal',))
                    db.execute('PRAGMA wal_autocheckpoint=0')
                db.execute('CREATE TABLE marker(value TEXT NOT NULL)')
                db.execute('INSERT INTO marker VALUES(?)', ('preserved archive',))
                db.commit()
                files = {archive.DB + suffix: Path(str(path) + suffix).read_bytes()
                         for suffix in ('', '-wal', '-shm') if Path(str(path) + suffix).is_file()}
                yield files

    @contextmanager
    def reader(self, files, *, fail=None, bad_presence=False):
        def adb(*args, **kwargs):
            if args[0] == 'shell':
                for suffix in ('-wal', '-shm'):
                    remote = archive.DB + suffix
                    expected = ('shell', f"run-as {archive.APP} sh -c 'if [ -f {remote} ]; then echo yes; else echo no; fi'")
                    if args == expected:
                        return 'unexpected output' if bad_presence else 'yes' if remote in files else 'no'
                self.fail('Sidecar presence must run inside the fixture shell: ' + repr(args))
            self.assertEqual(args[:4], ('exec-out', 'run-as', archive.APP, 'cat'))
            self.assertEqual(len(args), 5)
            self.assertTrue(kwargs.get('binary'))
            if args[4] == fail:
                raise subprocess.CalledProcessError(1, ['adb'], stderr=b'fixture read failed')
            self.assertIn(args[4], files, 'Absent sidecars must not be read')
            return files[args[4]]

        with patch.object(archive, 'stop') as stop, patch.object(archive.ui, 'adb', side_effect=adb) as mock_adb:
            with archive.stopped_archive() as db:
                yield db, mock_adb
            stop.assert_called_once_with()

    def test_uncheckpointed_wal_schema_and_rows_are_preserved(self):
        with self.database(wal=True) as files:
            self.assertGreater(len(files[archive.DB + '-wal']), 32)
            self.assertIn(archive.DB + '-shm', files)
            # The main file alone passes quick_check but does not contain the
            # schema yet. This reproduces the original misleading CI failure.
            with TemporaryDirectory(prefix='nexa-main-only-') as folder:
                path = Path(folder) / 'main.db'
                path.write_bytes(files[archive.DB])
                with closing(sqlite3.connect(path)) as main:
                    self.assertEqual(main.execute('PRAGMA quick_check(1)').fetchall(), [('ok',)])
                    with self.assertRaises(sqlite3.OperationalError):
                        main.execute('SELECT value FROM marker').fetchall()
            with self.reader(files) as (db, calls):
                self.assertEqual(db.execute('SELECT value FROM marker').fetchall(), [('preserved archive',)])
                reads = [call.args[4] for call in calls.call_args_list if call.args[0] == 'exec-out']
                self.assertEqual(reads, [archive.DB, archive.DB + '-wal', archive.DB + '-shm'])

    def test_database_without_sidecars(self):
        with self.database() as files:
            self.assertEqual(set(files), {archive.DB})
            with self.reader(files) as (db, calls):
                self.assertEqual(db.execute('SELECT value FROM marker').fetchall(), [('preserved archive',)])
                reads = [call.args[4] for call in calls.call_args_list if call.args[0] == 'exec-out']
                self.assertEqual(reads, [archive.DB])

    def test_advertised_wal_read_failure_is_not_ignored(self):
        with self.database(wal=True) as files:
            with self.assertRaises(subprocess.CalledProcessError):
                with self.reader(files, fail=archive.DB + '-wal'):
                    self.fail('An incomplete WAL snapshot must never be opened')

    def test_main_read_failure_does_not_create_an_empty_database(self):
        with self.database() as files:
            with self.assertRaises(subprocess.CalledProcessError):
                with self.reader(files, fail=archive.DB):
                    self.fail('Missing main file must be fatal')

    def test_invalid_presence_response_is_fatal(self):
        with self.database() as files:
            with self.assertRaisesRegex(AssertionError, 'Cannot determine SQLite sidecar presence'):
                with self.reader(files, bad_presence=True):
                    self.fail('Unknown sidecar presence must be fatal')


if __name__ == '__main__':
    unittest.main()
