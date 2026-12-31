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


def adb(*args, timeout=45, binary=False):
    result = subprocess.run(['adb', *args], check=True, capture_output=True, timeout=timeout)
    return result.stdout if binary else result.stdout.decode('utf-8', errors='replace').strip()


def foreground_app():
    """Return the focused package without trusting UI text as an authorization signal."""
    try:
        output = adb('shell', 'dumpsys', 'window', 'windows', timeout=12)
    except subprocess.SubprocessError:
        return ''
    for line in output.splitlines():
        if 'mCurrentFocus' not in line and 'mFocusedApp' not in line:
            continue
        match = re.search(r'\\bu0\\s+([A-Za-z0-9._]+)(?:/|\\s|})', line)
        if match:
            return match.group(1)
    return ''


def snapshot(binary=False):
    adb('shell', 'rm', '-f', REMOTE_XML)
    adb('shell', 'uiautomator', 'dump', REMOTE_XML, timeout=16)
    raw = adb('exec-out', 'cat', REMOTE_XML, binary=True)
    if not raw.strip():
        # Android 15 occasionally needs the compressed dumper after a first empty dump.
        adb('shell', 'uiautomator', 'dump', '--compressed', REMOTE_XML, timeout=16)
        raw = adb('exec-out', 'cat', REMOTE_XML, binary=True)
    if binary:
        return raw
    return ET.fromstring(raw)


def bounds(node):
    return tuple(map(int, re.findall(r'\\d+', node.get('bounds', ''))))


def expect(label=None, *, clazz=None, clickable=False, scroll=False, prefix=False, list_item=False, focused=False):
    visible = []
    last_error = None
    deadline = time.monotonic() + 45
    swipes = 0
    while time.monotonic() < deadline:
        try:
            root = snapshot()
            all_nodes = list(root.iter('node'))
            app_nodes = [n for n in all_nodes if n.get('package') == APP]
            # API 35 can emit a hierarchy whose nodes omit package attributes even
            # while the owner activity is focused. Only use that fallback when the
            # focused window is verified to be this app; never match arbitrary system UI.
            if app_nodes:
                nodes = app_nodes
            elif foreground_app() == APP:
                nodes = [n for n in all_nodes if not n.get('package')] or all_nodes
            else:
                nodes = []
            visible = [n.get('text', '') for n in nodes if n.get('text')]
            candidates = nodes
            if list_item:
                candidates = [child for n in nodes if n.get('class') == 'android.widget.ListView'
                              for child in n.iter('node') if child.get('package') in (APP, None)]
            for node in candidates:
                value = node.get('text', '').casefold()
                if label is not None:
                    wanted = label.casefold()
                    if not (value.startswith(wanted) if prefix else value == wanted):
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
    raise AssertionError(f'UI element not found: {label!r}, {clazz!r}; visible: {visible!r}; '
                         f'focused: {foreground_app()!r}; dump error: {last_error!r}')


def tap(label=None, *, clickable=True, **kwargs):
    left, top, right, bottom = bounds(expect(label, clickable=clickable, **kwargs))
    adb('shell', 'input', 'tap', str((left + right) // 2), str((top + bottom) // 2))


def type_message(message):
    field = 'android.widget.EditText'
    tap(clazz=field)
    expect(clazz=field, focused=True)
    # Wait for focus and IME layout before injecting normal key events. This avoids
    # moving the cursor during the first characters of `adb shell input text`.
    adb('shell', 'input', 'keyevent', 'KEYCODE_MOVE_END')
    assert re.fullmatch(r'[a-z ]+', message), 'Only ASCII letter fixtures are supported here'
    keys = ['KEYCODE_SPACE' if char == ' ' else 'KEYCODE_' + char.upper() for char in message]
    adb('shell', 'input', 'keyevent', *keys)
    expect(message, clazz=field, focused=True)
    adb('shell', 'input', 'keyevent', 'KEYCODE_BACK')


def launch():
    result = adb('shell', 'am', 'start', '-W', '-n', ACTIVITY)
    assert 'Status: ok' in result, result
    expect('NeXa Dev')


def run(api, apk):
    actual_api = adb('shell', 'getprop', 'ro.build.version.sdk')
    assert actual_api == str(api), (api, actual_api)
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'Expected an ephemeral CI emulator'
    adb('shell', 'settings', 'put', 'secure', 'show_ime_with_hard_keyboard', '1')
    assert 'Success' in adb('install', '-r', apk, timeout=90)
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
    tap('Bandingkan dua jawaban', scroll=True)
    expect('Jawaban A', scroll=True)
    expect('Jawaban B', scroll=True)
    tap('A', scroll=True)
    expect('Pilihan: A', prefix=True)
    tap('Periksa hasil', scroll=True)
    expect('Detail simulasi')
    tap('Tutup')
    tap('Kontrol')
    tap('Nonaktifkan ATLAS', scroll=True)
    tap('Terapkan')
    expect('ATLAS  ·  Nonaktif')
    tap('Model Lab')
    expect(POLICY_NOTICE, scroll=True)
    adb('shell', 'am', 'force-stop', APP)
    launch()
    expect('draft second session', clazz='android.widget.EditText')
    tap('Model Lab')
    expect(POLICY_NOTICE, scroll=True)
    tap('Riwayat')
    expect('Pilihan: A', prefix=True)
    tap('Kontrol')
    tap('Aktifkan ATLAS', scroll=True)
    tap('Terapkan')
    tap('Model Lab')
    expect('Bandingkan dua jawaban', clickable=True, scroll=True)
    print(f'API {api}: offline composer, independent drafts, cold relaunch, Model Lab and local policy passed', flush=True)


def capture_failure():
    directory = Path('smoke-diagnostics')
    directory.mkdir(exist_ok=True)
    captures = (
        ('screen.png', ('exec-out', 'screencap', '-p'), True),
        ('crash.log', ('logcat', '-d', '-b', 'crash', '-t', '300'), False),
        ('logcat-all.log', ('logcat', '-d', '-b', 'all', '-t', '600'), False),
        ('window.txt', ('shell', 'dumpsys', 'window', 'windows'), False),
        ('activity.txt', ('shell', 'dumpsys', 'activity', 'activities'), False),
        ('process.txt', ('shell', 'pidof', APP), False),
    )
    for filename, args, binary in captures:
        try:
            data = adb(*args, timeout=20, binary=binary)
            (directory / filename).write_bytes(data if isinstance(data, bytes) else data.encode())
        except (OSError, subprocess.SubprocessError) as error:
            print(f'Diagnostic {filename} unavailable: {error}', flush=True)
    try:
        (directory / 'ui.xml').write_bytes(snapshot(binary=True))
    except (OSError, subprocess.SubprocessError, ET.ParseError) as error:
        print(f'Diagnostic ui.xml unavailable: {error}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('api', type=int)
    parser.add_argument('apk')
    options = parser.parse_args()
    try:
        run(options.api, options.apk)
    except Exception:
        capture_failure()
        raise
