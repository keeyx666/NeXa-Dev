#!/usr/bin/env python3
"""Black-box test for offline chat and Model Lab on an ephemeral CI emulator."""
import argparse
import re
import subprocess
import time
from pathlib import Path
from xml.etree import ElementTree as ET

APP = 'com.nexa.dev'
ACTIVITY = APP + '/.ChatActivity'
REMOTE_XML = '/sdcard/nexa-smoke.xml'
LAB_HEADER = 'NeXa Dev   /   SANDBOX'
CODE_PROMPT = 'Apa hasil pembagian 7 / 2 di Java jika kedua operan bertipe int?'
POLICY_NOTICE = 'Perbandingan membutuhkan dua model aktif.'
_BOUNDS = re.compile(r'\[(-?[0-9]+),(-?[0-9]+)\]\[(-?[0-9]+),(-?[0-9]+)\]')


def adb(*args, timeout=45, binary=False):
    result = subprocess.run(['adb', *args], check=True, capture_output=True, timeout=timeout)
    return result.stdout if binary else result.stdout.decode('utf-8', errors='replace').strip()


def snapshot():
    adb('shell', 'rm', '-f', REMOTE_XML)
    adb('shell', 'uiautomator', 'dump', REMOTE_XML, timeout=16)
    return ET.fromstring(adb('exec-out', 'cat', REMOTE_XML, binary=True))


def bounds(node):
    match = _BOUNDS.fullmatch(node.get('bounds', ''))
    return tuple(map(int, match.groups())) if match else ()


def app_nodes(root):
    return [node for node in root.iter('node') if node.get('package') == APP]


def expect(label=None, *, clazz=None, clickable=False, scroll=False, prefix=False, list_item=False, focused=False):
    visible, packages = [], []
    labels = (label,) if isinstance(label, str) else label
    wanted = tuple(value.casefold() for value in labels) if labels is not None else None
    last_error = None
    deadline = time.monotonic() + 45
    swipes = 0
    while time.monotonic() < deadline:
        try:
            root = snapshot()
            nodes = app_nodes(root)
            packages = sorted({n.get('package', '') for n in root.iter('node')})
            visible = [n.get('text', '')[:120] for n in nodes if n.get('text')][:20]
            candidates = nodes
            if list_item:
                candidates = [child for n in nodes if n.get('class') == 'android.widget.ListView'
                              for child in app_nodes(n)]
            for node in candidates:
                value = node.get('text', '').casefold()
                if wanted is not None:
                    if not (value.startswith(wanted) if prefix else value in wanted):
                        continue
                if clazz is not None and node.get('class') != clazz:
                    continue
                if clickable and (node.get('clickable') != 'true' or node.get('enabled') != 'true'):
                    continue
                if focused and node.get('focused') != 'true':
                    continue
                region = bounds(node)
                if len(region) == 4 and region[2] > region[0] and region[3] > region[1]:
                    return node
            if scroll and swipes < 5:
                viewport = next((n for n in nodes if n.get('class') == 'android.widget.ScrollView'), None)
                if viewport is not None and len(bounds(viewport)) == 4:
                    left, top, right, bottom = bounds(viewport)
                    height = bottom - top
                    if height > 40:
                        x = str((left + right) // 2)
                        adb('shell', 'input', 'swipe', x, str(top + height * 4 // 5), x, str(top + height // 4), '320')
                        swipes += 1
        except (ET.ParseError, subprocess.SubprocessError) as error:
            last_error = error
        time.sleep(0.35)
    raise AssertionError(f'UI element not found: {label!r}, {clazz!r}; packages: {packages!r}; '
                         f'visible: {visible!r}; dump error: {last_error!r}')


def tap(label=None, *, clickable=True, **kwargs):
    left, top, right, bottom = bounds(expect(label, clickable=clickable, **kwargs))
    adb('shell', 'input', 'tap', str((left + right) // 2), str((top + bottom) // 2))


def type_message(message):
    field = 'android.widget.EditText'
    tap(clazz=field)
    expect(clazz=field, focused=True)
    # Wait for focus and IME layout before injecting normal key events.
    adb('shell', 'input', 'keyevent', 'KEYCODE_MOVE_END')
    assert re.fullmatch(r'[a-z ]+', message), 'Only ASCII letter fixtures are supported here'
    keys = ['KEYCODE_SPACE' if char == ' ' else 'KEYCODE_' + char.upper() for char in message]
    adb('shell', 'input', 'keyevent', *keys)
    expect(message, clazz=field, focused=True)
    adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')


def pin_indonesian_locale():
    """Store the app language override so labels are deterministic on CI runners.

    Emulator boot is en-US and `settings put system system_locales` does not
    re-resolve resources for an already-installed app. AppLocale reads the
    persisted override from shared prefs, which we seed the same way the
    archive fixture does (run-as + shared_prefs).
    """
    adb('shell', 'am', 'force-stop', APP)
    xml = ("<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n"
           '<map>\n    <string name="locale">id</string>\n</map>\n')
    subprocess.run(['adb', 'shell', '-T',
                    f"run-as {APP} sh -c 'umask 077; mkdir -p shared_prefs && cat > shared_prefs/nexa_prefs.xml'"],
                   input=xml.encode('utf-8'), check=True, capture_output=True, timeout=20)


def launch():
    result = adb('shell', 'am', 'start', '-W', '-n', ACTIVITY)
    assert 'Status: ok' in result, result
    expect('NeXa Dev')


def run(api, apk, *, release=False):
    def localized(indonesian, english):
        # The non-debuggable APK follows the emulator locale. Do not change app data.
        return (indonesian, english) if release else indonesian

    controls = localized('Kontrol', 'Controls')
    history = localized('Riwayat', 'History')
    compare = localized('Bandingkan dua jawaban', 'Compare two answers')
    policy_notice = localized(POLICY_NOTICE, 'A comparison needs two active models.')
    actual_api = adb('shell', 'getprop', 'ro.build.version.sdk')
    assert actual_api == str(api), (api, actual_api)
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'Expected an ephemeral CI emulator'
    adb('shell', 'settings', 'put', 'secure', 'show_ime_with_hard_keyboard', '1')
    adb('shell', 'am', 'kill', APP)
    assert 'Success' in adb('install', '-r', apk, timeout=90)
    if not release:
        # Keep the existing deterministic Indonesian setup for debuggable fixtures.
        pin_indonesian_locale()
    launch()
    expect('Mulai dari draf lokal')
    tap('Simpan offline')
    expect('Tulis pesan terlebih dahulu.')
    type_message('offline smoke')
    tap('Simpan offline')
    expect('Pesan disimpan offline.', prefix=True)
    expect('offline smoke')
    tap('Sesi chat')
    tap('Chat baru', clazz='android.widget.Button')
    expect('Mulai dari draf lokal')
    type_message('draft second session')
    tap('Sesi chat')
    tap('offline smoke', clickable=False, list_item=True)
    expect('Anda')
    assert expect(clazz='android.widget.EditText').get('text') != 'draft second session'
    tap('Sesi chat')
    tap('Chat baru', clickable=False, list_item=True)
    expect('draft second session', clazz='android.widget.EditText')
    adb('shell', 'am', 'force-stop', APP)
    launch()
    expect('draft second session', clazz='android.widget.EditText')
    print(f'API {api}: independent drafts and force-stop recovery passed', flush=True)
    tap('Model Lab')
    expect(LAB_HEADER)
    tap(CODE_PROMPT, scroll=True)
    tap(compare, scroll=True)
    expect('Jawaban A', scroll=True)
    expect('Jawaban B', scroll=True)
    tap('A', scroll=True)
    expect('Pilihan: A', prefix=True)
    tap('Periksa hasil', scroll=True)
    expect('Detail simulasi')
    tap('Tutup')
    tap(controls)
    tap('Nonaktifkan ATLAS', scroll=True)
    tap('Terapkan')
    expect('ATLAS  ·  Nonaktif')
    tap('Model Lab')
    expect(policy_notice, scroll=True)
    adb('shell', 'am', 'force-stop', APP)
    launch()
    expect('draft second session', clazz='android.widget.EditText')
    tap('Model Lab')
    expect(policy_notice, scroll=True)
    tap(history)
    expect('Pilihan: A', prefix=True)
    tap(controls)
    tap('Aktifkan ATLAS', scroll=True)
    tap('Terapkan')
    tap('Model Lab')
    expect(compare, clickable=True, scroll=True)
    print(f'API {api}: offline composer, independent drafts, cold relaunch, Model Lab and local policy passed', flush=True)


def capture_failure():
    try:
        if adb('shell', 'getprop', 'ro.kernel.qemu', timeout=8) != '1':
            return
    except (OSError, subprocess.SubprocessError):
        return
    directory = Path('smoke-diagnostics')
    directory.mkdir(exist_ok=True)
    for filename, args in (
        ('screen.png', ('exec-out', 'screencap', '-p')),
        ('crash.log', ('logcat', '-d', '-b', 'crash', '-t', '200')),
    ):
        try:
            (directory / filename).write_bytes(adb(*args, timeout=12, binary=True))
        except (OSError, subprocess.SubprocessError) as error:
            print(f'Diagnostic {filename} unavailable: {error}', flush=True)
    try:
        window = adb('shell', 'dumpsys', 'window', 'windows', timeout=12)
        focus = [line.strip() for line in window.splitlines()
                 if line.lstrip().startswith(('mCurrentFocus=', 'mFocusedApp='))]
        (directory / 'focus.txt').write_text('\n'.join(focus) + '\n', encoding='utf-8')
        print(f'Emulator focus: {focus!r}', flush=True)
    except (OSError, subprocess.SubprocessError) as error:
        print(f'Diagnostic focus unavailable: {error}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('api', type=int)
    parser.add_argument('apk')
    parser.add_argument('--release', action='store_true',
                        help='Test a non-debuggable release without modifying app-private preferences.')
    options = parser.parse_args()
    try:
        run(options.api, options.apk, release=options.release)
    except Exception:
        capture_failure()
        raise
