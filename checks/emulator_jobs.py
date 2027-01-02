"""Exercise durable chat via the isolated fixture APK on a disposable emulator."""
import argparse

import emulator_smoke as ui
from job_fixture import COLLECTION, EXPIRED, MODEL, OTHER, OWNER, PORT, eventually, serve

APP = 'com.nexa.dev.fixture'
EDIT = 'android.widget.EditText'
MODE = 'Simpan job di server (tanpa streaming langsung)'
OFFLINE = 'Offline · Hanya di perangkat'
ONLINE = 'Gateway · Job tersimpan'


def configure(token, first=False):
    ui.tap('Gateway')
    ui.expect('Gateway NeXa')
    inputs = [n for n in ui.snapshot().iter('node') if n.get('package') == APP and n.get('class') == EDIT]
    assert len(inputs) == 2, 'Expected model and session fields'
    if first:
        ui.tap(clazz=EDIT)
        ui.expect(clazz=EDIT, focused=True)
        # Field model sudah berisi model tersimpan (mis. local/qwen2.5-coder-14b-instruct);
        # kosongkan dulu sebelum mengetik MODEL uji agar teks tidak tersisip di tengah.
        filled = next(n for n in ui.snapshot().iter('node')
                      if n.get('package') == APP and n.get('class') == EDIT
                      and n.get('focused') == 'true').get('text', '')
        ui.adb('shell', 'input', 'keyevent', 'KEYCODE_MOVE_END')
        if filled:
            ui.adb('shell', 'input', 'keyevent', *(['KEYCODE_DEL'] * len(filled)))
        ui.adb('shell', 'input', 'text', MODEL)
        ui.expect(MODEL, clazz=EDIT, focused=True)
        ui.adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
    else:
        ui.expect(MODEL, clazz=EDIT)
    mode = ui.expect(MODE)
    if first:
        assert mode.get('checked') == 'false'
        ui.tap(MODE)
    assert ui.expect(MODE).get('checked') == 'true'
    fields = [n for n in ui.snapshot().iter('node') if n.get('package') == APP and n.get('class') == EDIT]
    left, top, right, bottom = ui.bounds(fields[1])
    ui.adb('shell', 'input', 'tap', str((left + right) // 2), str((top + bottom) // 2))
    eventually(lambda: any(n.get('focused') == 'true' and n.get('password') == 'true'
                           for n in ui.snapshot().iter('node') if n.get('package') == APP))
    ui.adb('shell', 'input', 'text', token)
    ui.adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')
    ui.tap('Terapkan', clazz='android.widget.Button')
    ui.expect(ONLINE)


def stop():
    ui.adb('shell', 'am', 'force-stop', APP)
    assert not ui.adb('shell', 'pidof ' + APP + ' || true'), 'Fixture process is still running'


def cold_start():
    ui.launch()
    ui.expect(OFFLINE)


def submit(server, ordinal, prompt):
    ui.type_message(prompt)
    ui.tap('Kirim ke gateway')
    job_id = server.job_id(ordinal)
    server.assert_creates(ordinal)
    return job_id


def finish(server, future, job_id, result):
    server.release.set()
    assert future.result(timeout=12)
    row = server.row(job_id)
    assert (row['status'], row['result']) == ('succeeded', result), row


def check(server, job_id, status):
    start = len(server.audit())
    ui.tap('Cek status')
    event = ('GET', COLLECTION + '/' + job_id, status)
    eventually(lambda: event in server.audit()[start:])


def new_chat():
    ui.tap('Sesi chat')
    ui.tap('Chat baru', clazz='android.widget.Button')
    ui.expect('Mulai percakapan')


def exercise(server):
    configure(OWNER, first=True)
    prompt = 'recover once'
    job_id = submit(server, 1, prompt)
    future, result = server.work(job_id, prompt)
    ui.expect('Server sedang menyiapkan balasan.')
    stop()
    assert server.row(job_id)['status'] == 'running'
    prefs = ui.adb('exec-out', 'run-as', APP, 'cat', 'shared_prefs/nexa_chat.xml')
    assert job_id not in prefs and OWNER not in prefs  # The UUID now resides in SQLite.
    finish(server, future, job_id, result)
    start = len(server.audit())
    cold_start()
    ui.expect('Cek status', clickable=True)
    ui.expect('NeXa · menerima')
    assert server.audit()[start:] == [], 'Cold start must not send a request'
    configure(EXPIRED)
    check(server, job_id, 401)
    ui.expect('Sesi gateway ditolak.', prefix=True)
    ui.expect(OFFLINE)
    configure(OTHER)
    check(server, job_id, 404)
    ui.expect('Job belum ditemukan', prefix=True)
    assert not any(n.get('text') == result for n in ui.snapshot().iter('node'))
    configure(OWNER)
    check(server, job_id, 200)
    ui.expect(result)
    ui.expect('Balasan tersimpan.')
    stop()
    cold_start()
    ui.expect(result)
    server.assert_creates(1)
    print('PASS: force-stop during running, 401, cross-account 404, same UUID and persisted reply; one create POST')

    configure(OWNER)
    new_chat()
    server.drop_next_ack.set()
    prompt = 'missing ack'
    job_id = submit(server, 2, prompt)
    ui.expect('Konfirmasi kirim belum diterima.', prefix=True)
    future, result = server.work(job_id, prompt)
    finish(server, future, job_id, result)
    check(server, job_id, 200)
    ui.expect(result)
    server.assert_creates(2)
    print('PASS: lost acknowledgement recovered by GET, no replay')

    new_chat()
    prompt = 'cancel once'
    job_id = submit(server, 3, prompt)
    future, _ = server.work(job_id, prompt)
    ui.expect('Server sedang menyiapkan balasan.')
    ui.tap('Jeda cek')
    ui.expect('Pengecekan dijeda.', prefix=True)
    assert server.row(job_id)['status'] == 'running'
    ui.tap('Batalkan job')
    ui.expect('Batalkan job?')
    ui.tap('Batalkan job', clazz='android.widget.Button')
    ui.expect('Job dibatalkan di NeXa.', prefix=True)
    server.release.set()
    assert future.result(timeout=12)
    row = server.row(job_id)
    assert (row['status'], row['result']) == ('cancelled', None), row
    server.assert_creates(3)
    assert [r for r in server.audit() if r[0] == 'POST' and r[1] != COLLECTION] == [
        ('POST', COLLECTION + '/' + job_id + '/cancel', 200)]
    assert len(set(server.ids)) == 3
    print('PASS: local pause, explicit cancel and discarded late result; three distinct jobs')


def run(api, apk):
    assert ui.adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
    assert ui.adb('shell', 'getprop', 'ro.build.version.sdk') == str(api)
    ui.APP = APP
    ui.ACTIVITY = APP + '/com.nexa.dev.ChatActivity'
    ui.adb('shell', 'settings', 'put', 'secure', 'show_ime_with_hard_keyboard', '1')
    assert 'Success' in ui.adb('install', '-r', apk, timeout=90)
    assert 'Success' in ui.adb('shell', 'pm', 'clear', APP)
    endpoint = f'tcp:{PORT}'
    with serve() as server:
        ui.adb('reverse', '--no-rebind', endpoint, endpoint)
        try:
            cold_start()
            exercise(server)
        except Exception:
            print('Fixture HTTP audit:', server.audit(), flush=True)
            ui.capture_failure()
            raise
        finally:
            ui.adb('reverse', '--remove', endpoint)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('api', type=int)
    parser.add_argument('apk')
    args = parser.parse_args()
    run(args.api, args.apk)
