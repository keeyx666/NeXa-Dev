"""Check the actual Android SQLite migration; only touches the disposable fixture APK."""
import argparse
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4
from xml.etree import ElementTree as ET

import emulator_smoke as ui

APP = 'com.nexa.dev.fixture'
PREFS = 'shared_prefs/nexa_chat.xml'
DB = 'databases/nexa_chat.db'
TITLE = 'Arsip uji'
DRAFT = 'legacy archive draft'
EDIT = 'android.widget.EditText'


def stop():
    ui.adb('shell', 'am', 'force-stop', APP)
    assert not ui.adb('shell', 'pidof ' + APP + ' || true'), 'Fixture must be stopped'


def seed(value):
    stop()
    snapshot = json.dumps(value, separators=(',', ':'))
    root = ET.Element('map')
    ET.SubElement(root, 'string', name='snapshot').text = snapshot
    subprocess.run(['adb', 'shell', '-T', f"run-as {APP} sh -c 'umask 077; mkdir -p shared_prefs && cat > {PREFS}'"],
                   input=ET.tostring(root, encoding='utf-8', xml_declaration=True),
                   check=True, capture_output=True, timeout=20)
    assert old_snapshot() == snapshot
    return snapshot


def old_snapshot():
    data = ui.adb('exec-out', 'run-as', APP, 'cat', PREFS, binary=True)
    return ET.fromstring(data).findtext("./string[@name='snapshot']")


@contextmanager
def stopped_archive():
    stop()
    with TemporaryDirectory(prefix='nexa-archive-fixture-') as folder:
        path = Path(folder) / 'archive.db'
        # Android 26 has no standalone `test` executable for run-as. Run the
        # shell builtin as the fixture UID, and never skip an advertised file
        # when its actual read fails. Stop the app before copying any siblings.
        for suffix in ('', '-wal', '-shm'):
            remote = DB + suffix
            if suffix:
                present = ui.adb('shell', f"run-as {APP} sh -c 'if [ -f {remote} ]; then echo yes; else echo no; fi'")
                assert present in ('yes', 'no'), 'Cannot determine SQLite sidecar presence'
                if present == 'no':
                    continue
            data = ui.adb('exec-out', 'run-as', APP, 'cat', remote, binary=True)
            Path(str(path) + suffix).write_bytes(data)
        with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)) as db:
            assert db.execute('PRAGMA quick_check(1)').fetchall() == [('ok',)]
            yield db


def exercise():
    sessions = [{'id': str(uuid4()), 'title': f'Legacy session {i:02}', 'draft': '', 'messages': []}
                for i in range(40)]
    chosen, stream, durable = sessions[9], sessions[13], sessions[24]
    chosen.update(title=TITLE, draft=DRAFT, messages=[
        {'role': 'user', 'text': f'legacy message {i:03}', 'status': 'complete'} for i in range(1, 201)])
    pending_stream = {'role': 'assistant', 'text': 'partial stream fixture', 'status': 'pending'}
    stream['messages'] = [pending_stream]
    job_id = str(uuid4())
    durable['messages'] = [{'role': 'assistant', 'text': '', 'status': 'pending', 'jobId': job_id}]
    snapshot = {'version': 1, 'selected': chosen['id'], 'sessions': sessions}

    # Legacy parser accepts this input; the second pending row fails inside the SQLite transaction.
    stream['messages'].append({**pending_stream, 'text': 'duplicate pending fixture'})
    invalid = seed(snapshot)
    ui.launch()
    ui.expect('Riwayat belum bisa dibuka atau disimpan.', prefix=True)
    with stopped_archive() as db:
        for table in ('sessions', 'messages', 'selection'):
            assert db.execute(f'SELECT COUNT(*) FROM {table}').fetchone() == (0,), table
    assert old_snapshot() == invalid, 'Failed migration changed legacy input'

    stream['messages'].pop()
    original = seed(snapshot)
    ui.launch()
    ui.expect('Streaming sebelumnya terputus.', prefix=True)
    ui.expect(TITLE)
    ui.expect(DRAFT, clazz=EDIT)
    ui.expect('legacy message 200')
    ui.tap('Pesan lebih lama')
    ui.expect('legacy message 160')
    ui.tap('Pesan lebih baru')
    ui.expect('legacy message 200')
    ui.tap('Simpan offline')
    ui.expect('Pesan disimpan offline.', prefix=True)
    ui.expect(DRAFT, clazz='android.widget.TextView')

    ui.tap('Sesi chat')
    ui.tap('Chat baru', clazz='android.widget.Button')
    ui.expect('Mulai dari draf lokal')
    ui.tap('Sesi chat')
    ui.tap('Sesi lebih lama', clazz='android.widget.Button')
    ui.expect(TITLE, list_item=True)
    ui.tap('Sesi terbaru', clickable=False, list_item=True)
    ui.expect('Legacy session 39', list_item=True)
    ui.tap('Sesi lebih lama', clazz='android.widget.Button')
    ui.tap(TITLE, clickable=False, list_item=True)
    ui.expect(DRAFT, clazz='android.widget.TextView')
    stop()
    ui.launch()
    ui.expect(DRAFT, clazz='android.widget.TextView')
    with stopped_archive() as db:
        assert db.execute('SELECT COUNT(*) FROM sessions').fetchone() == (41,)
        assert db.execute('SELECT sid FROM selection').fetchone() == (chosen['id'],)
        rows = db.execute('SELECT text FROM messages WHERE sid=? ORDER BY id', (chosen['id'],)).fetchall()
        assert rows == [(m['text'],) for m in chosen['messages']] + [(DRAFT,)]
        assert db.execute('SELECT draft FROM sessions WHERE id=?', (chosen['id'],)).fetchone() == ('',)
        assert db.execute('SELECT text, status, job_id FROM messages WHERE sid=?', (stream['id'],)).fetchall() == [
            (pending_stream['text'], 'interrupted', None)]
        assert db.execute('SELECT status, job_id FROM messages WHERE sid=?', (durable['id'],)).fetchall() == [
            ('pending', job_id)]
    assert old_snapshot() == original, 'Successful migration changed legacy input'
    print('PASS: atomic legacy import, intact old snapshot, cold restart, two-way page navigation, 41 sessions and 201 messages')


def run(api):
    assert ui.adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'Use a disposable CI emulator'
    assert ui.adb('shell', 'getprop', 'ro.build.version.sdk') == str(api)
    ui.APP, ui.ACTIVITY = APP, APP + '/com.nexa.dev.ChatActivity'
    assert 'Success' in ui.adb('shell', 'pm', 'clear', APP)
    try:
        exercise()
    except Exception:
        ui.capture_failure()
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('api', type=int)
    run(parser.parse_args().api)
