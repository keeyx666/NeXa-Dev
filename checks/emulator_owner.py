"""Exercise Owner Console against the real policy adapter on the job fixture APK."""
import argparse

import emulator_smoke as ui
from job_fixture import MODEL, OTHER, OWNER, PORT, SUBJECT, serve
from gateway.dev_access import DevGateway
from gateway.public_policy import ROOT, PublicPolicy, with_public_policy

APP = 'com.nexa.dev.fixture'
EDIT = 'android.widget.EditText'


def enter(value, hint=None):
    ui.tap(hint, clazz=EDIT, scroll=hint is not None)
    ui.expect(clazz=EDIT, focused=True)
    ui.adb('shell', 'input', 'text', value)
    if hint is not None:
        ui.expect(value, clazz=EDIT, focused=True)
    ui.adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')


def top():
    left, y0, right, y1 = ui.bounds(ui.expect(clazz='android.widget.ScrollView'))
    x = str(left + max(2, (right - left) // 25))
    height = y1 - y0
    for _ in range(2):
        ui.adb('shell', 'input', 'swipe', x, str(y0 + height // 5), x, str(y1 - height // 6), '280')


def save():
    ui.tap('Simpan kebijakan', scroll=True)
    ui.expect('Simpan perubahan di server?')
    ui.tap('Terapkan kebijakan')


def exercise(fixture):
    store = PublicPolicy(fixture.jobs, [MODEL])
    authorize = {OWNER: SUBJECT}.get
    gateway = DevGateway(fixture.jobs, owner_subject=SUBJECT, authenticate=authorize,
                         active_models=lambda: [MODEL], public_allows=lambda *_: False,
                         stream=lambda *_: (_ for _ in () ))
    fixture.app = with_public_policy(gateway, store, authorize=authorize)
    ui.adb('shell', 'am', 'force-stop', APP)
    ui.launch()
    ui.tap('Model Lab')
    ui.tap('Owner Console')
    ui.tap('Kelola kebijakan server', scroll=True)
    ui.expect('Kebijakan Nexa publik')
    enter(OTHER)
    ui.tap('Muat kebijakan')
    ui.expect('Gateway menolak sesi owner.', prefix=True)
    assert store.current()['revision'] == 0

    enter(OWNER)
    ui.tap('Muat kebijakan')
    ui.expect('Revisi aktif: 0')
    enter(MODEL, 'ID model (satu per baris)')
    enter('guestfixture', 'ID akun (satu per baris)')
    ui.tap('chat', clazz='android.widget.CheckBox', scroll=True)
    save()
    top()
    ui.expect('Kebijakan tersimpan. Revisi aktif: 1')
    expected = {'models': [MODEL], 'subjects': ['guestfixture'],
                'features': {'chat': True, 'attachments': False, 'workspaces': False}}
    assert store.current() == {'revision': 1, 'policy': expected}, store.current()

    # Model a second, authorized editor changing the policy between load and save.
    second = store.save(SUBJECT, 1, policy={**expected, 'subjects': []})
    save()
    top()
    ui.expect('Revisi berubah.', prefix=True)
    assert store.current() == second, store.current()
    ui.tap('Muat kebijakan')
    ui.expect('Revisi aktif: 2')
    ui.tap('Kembalikan revisi', scroll=True)
    ui.expect('Rollback kebijakan?')
    enter('0')
    ui.tap('Terapkan rollback')
    top()
    ui.expect('Kebijakan tersimpan. Revisi aktif: 3')
    assert store.current() == {'revision': 3, 'policy': {'models': [], 'subjects': [],
                               'features': dict.fromkeys(expected['features'], False)}}, store.current()
    ui.tap('Audit server', scroll=True)
    ui.expect('Revisi 3 · rollback ke 0', prefix=True, scroll=True)
    ui.tap('Tutup', clazz='android.widget.Button')

    ui.tap('Catalog', clazz='android.widget.Button')
    ui.tap('Ambil katalog gateway', scroll=True)
    ui.expect('Katalog gateway NeXa')
    enter(OWNER)
    ui.tap('Ambil katalog', clazz='android.widget.Button')
    ui.expect('Model aktif: 1')
    ui.expect(MODEL)
    assert fixture.audit() == [
        ('GET', ROOT, 401), ('GET', ROOT, 200), ('PUT', ROOT, 200),
        ('PUT', ROOT, 409), ('GET', ROOT, 200), ('POST', ROOT + '/rollback', 200),
        ('GET', ROOT + '/audit', 200), ('GET', '/v1/models', 200),
    ], fixture.audit()
    print('PASS: owner denial, confirmed update, stale revision, rollback, audit, and read-only catalog')


def run(api):
    assert ui.adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
    assert ui.adb('shell', 'getprop', 'ro.build.version.sdk') == str(api)
    ui.APP, ui.ACTIVITY = APP, APP + '/com.nexa.dev.ChatActivity'
    endpoint = f'tcp:{PORT}'
    with serve() as fixture:
        ui.adb('reverse', '--no-rebind', endpoint, endpoint)
        try:
            exercise(fixture)
        except Exception:
            print('Owner fixture HTTP audit:', fixture.audit(), flush=True)
            ui.capture_failure()
            raise
        finally:
            ui.adb('shell', 'am', 'force-stop', APP)
            ui.adb('reverse', '--remove', endpoint)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('api', type=int)
    run(parser.parse_args().api)
