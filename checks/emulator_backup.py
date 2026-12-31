"""Run native chat/Studio archive regression and plaintext consent in fixture only."""
import argparse
import emulator_smoke as ui

APP = 'com.nexa.dev.fixture'


def run(api):
    assert ui.adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'Disposable emulator required'
    assert ui.adb('shell', 'getprop', 'ro.build.version.sdk') == str(api)
    try:
        for instrumentation, marker in (
            ('BackupInstrumentation', 'backup_fixture=PASS roundtrip rollback utf8 size pending additive cold-reopen'),
            ('StudioBackupInstrumentation', 'studio_backup_fixture=PASS roundtrip rollback isolation utf8 limits interrupted additive cold-reopen'),
        ):
            result = ui.adb('shell', 'am', 'instrument', '-w', APP + '/com.nexa.dev.' + instrumentation, timeout=120)
            print(result, flush=True)
            assert marker in result, result
            assert 'INSTRUMENTATION_CODE: -1' in result, result
        ui.APP, ui.ACTIVITY = APP, APP + '/com.nexa.dev.ChatActivity'
        ui.launch()
        ui.tap('Arsip')
        ui.expect('Arsip NeXa Dev')
        ui.tap('Ekspor riwayat', scroll=True)
        ui.expect('Ekspor teks chat?')
        ui.tap('Batal', clazz='android.widget.Button')
        ui.expect('Arsip NeXa Dev')
        ui.tap('Ekspor Studio', scroll=True)
        ui.expect('Ekspor teks Studio?')
        ui.tap('Batal', clazz='android.widget.Button')
        ui.expect('Arsip NeXa Dev')
        ui.tap('Kembali ke chat')
        ui.expect('NeXa Dev')
        print('PASS: chat and Studio backup screens, separate plaintext consent and safe cancellation', flush=True)
    except Exception:
        ui.capture_failure()
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('api', type=int)
    run(parser.parse_args().api)
