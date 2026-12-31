"""Run native archive-format regression only in the disposable fixture package."""
import argparse
import emulator_smoke as ui


def run(api):
    assert ui.adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'Disposable emulator required'
    assert ui.adb('shell', 'getprop', 'ro.build.version.sdk') == str(api)
    result = ui.adb('shell', 'am', 'instrument', '-w',
                    'com.nexa.dev.fixture/com.nexa.dev.BackupInstrumentation', timeout=120)
    print(result, flush=True)
    assert 'backup_fixture=PASS roundtrip rollback utf8 size pending additive cold-reopen' in result, result
    assert 'INSTRUMENTATION_CODE: -1' in result, result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('api', type=int)
    run(parser.parse_args().api)
