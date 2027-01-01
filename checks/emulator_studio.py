"""Verify Studio core on Android, then navigate real UI and check explicit draft consent."""
import argparse
import emulator_smoke as ui

APP = 'com.nexa.dev.fixture'
EDIT = 'android.widget.EditText'
DRAFT = 'studio draft original'


def run(api):
    assert ui.adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'Disposable emulator required'
    assert ui.adb('shell', 'getprop', 'ro.build.version.sdk') == str(api)
    try:
        result = ui.adb('shell', 'am', 'instrument', '-w',
                        APP + '/com.nexa.dev.StudioInstrumentation', timeout=120)
        print(result, flush=True)
        assert 'studio_fixture=PASS pagination isolation utf8 limits draft pending cold-reopen' in result, result
        assert 'INSTRUMENTATION_CODE: -1' in result, result
        ui.APP, ui.ACTIVITY = APP, APP + '/com.nexa.dev.ChatActivity'
        ui.launch()
        # API 26 exposes an empty EditText's hint as accessibility `text`.
        # Seed actual content in a fresh fixture session; never use the hint as data.
        ui.tap('Sesi chat')
        ui.tap('Chat baru', clazz='android.widget.Button')
        ui.type_message(DRAFT)
        ui.expect(DRAFT, clazz=EDIT)
        ui.tap('Arsip')
        ui.tap('Studio lokal', scroll=True)
        ui.expect('Workspace · Pribadi', scroll=True)
        ui.type_message('studio prompt')
        ui.tap('Simpan prompt dan memory', scroll=True)
        ui.expect('Prompt dan memory tersimpan lokal.', prefix=True)
        ui.tap('Tambahkan konteks ke draf', scroll=True)
        ui.expect('Tambahkan ke draf chat?')
        ui.tap('Batal', clazz='android.widget.Button')
        ui.tap('Kembali ke Arsip')
        ui.tap('Kembali ke chat', scroll=True)
        ui.expect(DRAFT, clazz=EDIT)
        ui.tap('Arsip')
        ui.tap('Studio lokal', scroll=True)
        ui.expect('studio prompt', clazz=EDIT, scroll=True)
        ui.tap('Tambahkan konteks ke draf', scroll=True)
        ui.tap('Tambahkan ke draf', clazz='android.widget.Button')
        ui.expect('Konteks ditambahkan ke draf.', prefix=True)
        ui.tap('Kembali ke Arsip')
        ui.tap('Kembali ke chat', scroll=True)
        expected = DRAFT + '\n\n[Instruksi pilihan pengguna]\nstudio prompt'
        ui.expect(expected, clazz=EDIT)
        ui.adb('shell', 'am', 'force-stop', APP)
        ui.launch()
        ui.expect(expected, clazz=EDIT)
        print('PASS: Studio reachable, explicit saved draft, cancel preserves draft, confirm appends without send, cold reopen', flush=True)
    except Exception:
        ui.capture_failure()
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('api', type=int)
    run(parser.parse_args().api)
