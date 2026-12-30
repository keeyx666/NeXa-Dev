#!/usr/bin/env python3
"""Black-box smoke test for synthetic offline data on an ephemeral CI emulator."""
import argparse
import re
import subprocess
import time
from pathlib import Path
from xml.etree import ElementTree as ET

APP = 'com.nexa.dev'
ACTIVITY = APP + '/.MainActivity'
REMOTE_XML = '/sdcard/nexa-smoke.xml'
CODE_PROMPT = 'Apa hasil pembagian 7 / 2 di Java jika kedua operan bertipe int?'
POLICY_NOTICE = 'Perbandingan membutuhkan dua model aktif.'


def adb(*args, timeout=45, binary=False):
    result = subprocess.run(['adb', *args], check=True, capture_output=True, timeout=timeout)
    return result.stdout if binary else result.stdout.decode('utf-8', errors='replace').strip()


def snapshot():
    adb('shell', 'rm', '-f', REMOTE_XML)
    adb('shell', 'uiautomator', 'dump', REMOTE_XML, timeout=16)
    return ET.fromstring(adb('exec-out', 'cat', REMOTE_XML, binary=True))


def bounds(node):
    return tuple(map(int, re.findall(r'\d+', node.get('bounds', ''))))


def matches(value, wanted, prefix):
    value = value.casefold()
    wanted = wanted.casefold()
    return value.startswith(wanted) if prefix else value == wanted


def expect(label, *, clickable=False, scroll=False, prefix=False):
    last_error = None
    visible = []
    deadline = time.monotonic() + 40
    swipes = 0
    while time.monotonic() < deadline:
        try:
            nodes = list(snapshot().iter('node'))
            visible = [n.get('text', '') for n in nodes if n.get('text')]
            for node in nodes:
                value = node.get('text', '')
                if (node.get('package') == APP and matches(value, label, prefix) and
                        (not clickable or (node.get('clickable') == 'true' and node.get('enabled') == 'true'))):
                    return node
            if scroll and swipes < 4:
                viewport = next((n for n in nodes if n.get('class') == 'android.widget.ScrollView' and n.get('package') == APP), None)
                if viewport is not None and len(bounds(viewport)) == 4:
                    left, top, right, bottom = bounds(viewport)
                    x = str((left + right) // 2)
                    height = bottom - top
                    if height > 40:
                        adb('shell', 'input', 'swipe', x, str(top + height * 4 // 5), x, str(top + height // 4), '320')
                        swipes += 1
        except (ET.ParseError, subprocess.SubprocessError) as error:
            last_error = error
        time.sleep(0.35)
    raise AssertionError(f'UI element not found: {label!r}; visible text: {visible!r}; last dump error: {last_error!r}')


def tap(label, *, scroll=False):
    left, top, right, bottom = bounds(expect(label, clickable=True, scroll=scroll))
    assert right > left and bottom > top, f'Invalid touch bounds for {label!r}'
    adb('shell', 'input', 'tap', str((left + right) // 2), str((top + bottom) // 2))


def launch():
    result = adb('shell', 'am', 'start', '-W', '-n', ACTIVITY)
    assert 'Status: ok' in result, f'Launch failed: {result}'
    expect('NeXa Dev   /   SANDBOX')


def run(api, apk):
    actual_api = adb('shell', 'getprop', 'ro.build.version.sdk')
    assert actual_api == str(api), f'Expected Android API {api}; got {actual_api!r}'
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1', 'This check requires a CI emulator'
    print(f'API {api}: installing APK', flush=True)
    assert 'Success' in adb('install', '-r', apk, timeout=90)
    launch()
    tap(CODE_PROMPT, scroll=True)
    tap('Bandingkan dua jawaban', scroll=True)
    expect(CODE_PROMPT)
    expect('Jawaban A')
    expect('Jawaban B', scroll=True)
    tap('A', scroll=True)
    expect('Pilihan: A', prefix=True)
    tap('Periksa hasil', scroll=True)
    expect('Detail simulasi')
    tap('Tutup')
    print('Blind comparison, vote and history detail passed', flush=True)
    tap('Kontrol')
    tap('Nonaktifkan ATLAS', scroll=True)
    tap('Terapkan')
    expect('ATLAS  ·  Nonaktif')
    tap('Model Lab')
    expect(POLICY_NOTICE, scroll=True)
    adb('shell', 'am', 'force-stop', APP)
    launch()
    expect(POLICY_NOTICE, scroll=True)
    tap('Riwayat')
    expect('Pilihan: A', prefix=True)
    tap('Kontrol')
    tap('Aktifkan ATLAS', scroll=True)
    tap('Terapkan')
    tap('Model Lab')
    expect('Bandingkan dua jawaban', clickable=True, scroll=True)
    print(f'API {api}: model policy, cold relaunch, persisted history and restoration passed', flush=True)


def capture_failure():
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
