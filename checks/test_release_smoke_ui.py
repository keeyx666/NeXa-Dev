import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from checks import emulator_smoke as smoke


class SmokeHierarchyTests(unittest.TestCase):
    def test_parses_android_bounds_and_rejects_malformed_values(self):
        self.assertEqual((16, 24, 320, 640), smoke.bounds(ET.Element('node', bounds='[16,24][320,640]')))
        self.assertEqual((-4, 0, 70, 99), smoke.bounds(ET.Element('node', bounds='[-4,0][70,99]')))
        for invalid in ('', '16 24 320 640', '[16,24][320,640]extra', '[16,24][320]'):
            with self.subTest(invalid=invalid):
                self.assertEqual((), smoke.bounds(ET.Element('node', bounds=invalid)))

    def test_selects_valid_owner_view_not_other_or_missing_packages(self):
        root = ET.fromstring('''<hierarchy>
            <node package="com.android.launcher3" text="NeXa Dev" bounds="[0,0][300,80]" />
            <node text="NeXa Dev" bounds="[0,80][300,160]" />
            <node package="com.nexa.dev" text="NeXa Dev" bounds="[10,20][10,80]" />
            <node package="com.nexa.dev" text="NeXa Dev" bounds="[20,40][200,80]" />
        </hierarchy>''')
        with patch.object(smoke, 'snapshot', return_value=root):
            self.assertIs(smoke.expect('NeXa Dev'), root[3])

    def test_pins_indonesian_override_after_install(self):
        with patch.object(smoke, 'adb') as adb, \
                patch.object(smoke.subprocess, 'run') as run:
            smoke.pin_indonesian_locale()
        adb.assert_any_call('shell', 'am', 'force-stop', smoke.APP)
        run.assert_called_once()
        args, kwargs = run.call_args
        self.assertIn('shared_prefs/nexa_prefs.xml', args[0][-1])
        self.assertEqual(kwargs['input'], b'<?xml version=\'1.0\' encoding=\'utf-8\' standalone=\'yes\' ?>\n'
                         b'<map>\n    <string name="locale">id</string>\n</map>\n')

    def test_selects_localized_labels_with_same_package_and_clickability_guards(self):
        root = ET.fromstring('''<hierarchy>
            <node package="com.android.settings" text="Compare two answers" clickable="true"
                enabled="true" bounds="[0,0][200,40]" />
            <node package="com.nexa.dev" text="Bandingkan dua jawaban" clickable="true"
                enabled="false" bounds="[0,0][200,40]" />
            <node package="com.nexa.dev" text="Compare two answers" clickable="true"
                enabled="true" bounds="[0,0][200,40]" />
        </hierarchy>''')
        with patch.object(smoke, 'snapshot', return_value=root):
            self.assertIs(smoke.expect(('bandingkan dua jawaban', 'COMPARE TWO ANSWERS'),
                                       clickable=True), root[2])
            self.assertIs(smoke.expect(('Bandingkan', 'COMPARE'), clickable=True, prefix=True), root[2])

    def test_release_exercises_full_flow_without_accessing_private_preferences(self):
        self._test_flow(release=True)

    def test_debug_keeps_deterministic_indonesian_fixture(self):
        self._test_flow(release=False)

    def _test_flow(self, *, release):
        replies = {('shell', 'getprop', 'ro.build.version.sdk'): '35',
                   ('shell', 'getprop', 'ro.kernel.qemu'): '1',
                   ('install', '-r', 'under-test.apk'): 'Success'}
        with (
            patch.object(smoke, 'adb', side_effect=lambda *args, **kwargs: replies.get(args, '')) as adb,
            patch.object(smoke, 'launch') as launch,
            patch.object(smoke, 'expect') as expect,
            patch.object(smoke, 'tap') as tap,
            patch.object(smoke, 'type_message') as type_message,
            patch.object(smoke, 'pin_indonesian_locale') as pin,
        ):
            smoke.run(35, 'under-test.apk', release=release)
        adb.assert_any_call('install', '-r', 'under-test.apk', timeout=90)
        self.assertEqual(3, launch.call_count)
        self.assertEqual(2, type_message.call_count)
        tap.assert_any_call('Nonaktifkan ATLAS', scroll=True)
        tap.assert_any_call('Aktifkan ATLAS', scroll=True)
        if release:
            pin.assert_not_called()
            tap.assert_any_call(('Kontrol', 'Controls'))
            tap.assert_any_call(('Riwayat', 'History'))
            expect.assert_any_call(('Bandingkan dua jawaban', 'Compare two answers'),
                                   clickable=True, scroll=True)
            expect.assert_any_call((smoke.POLICY_NOTICE, 'A comparison needs two active models.'),
                                   scroll=True)
        else:
            pin.assert_called_once_with()
            tap.assert_any_call('Kontrol')
            expect.assert_any_call(smoke.POLICY_NOTICE, scroll=True)
