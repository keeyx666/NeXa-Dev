"""Run native archive regression and UI consent/cancellation in the fixture package."""
import argparse
import emulator_smoke as ui

APP = 'com.nexa.dev.fixture'


def run(api):
    assert ui.adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'Disposable emulator required'
    assert ui.adb('shell', 'getprop', 'ro.build.version.sdk') == str(api)
    result = ui.adb('shell', 'am', 'instrument', '-w',
                    APP + '/com.nexa.dev.BackupInstrumentation', timeout=120)
    print(result, flush=True)
    assert 'backup_fixture=PASS roundtrip rollback utf8 size pending additive cold-reopen' in result, result
    assert 'INSTRUMENTATION_CODE: -1' in result, result
    ui.APP, ui.ACTIVITY = APP, APP + '/com.nexa.dev.ChatActivity'
    ui.launch()
    ui.tap('Arsip')
    ui.expect('Arsip NeXa Dev')
    ui.tap('Ekspor riwayat')
    ui.expect('Ekspor teks chat?')
    ui.tap('Batal', clazz='android.widget.Button')
    ui.expect('Arsip NeXa Dev')
    ui.tap('Kembali ke chat')
    ui.expect('NeXa Dev')
    print('PASS: backup screen, plaintext consent and safe cancellation', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('api', type=int)
    run(parser.parse_args().api)
