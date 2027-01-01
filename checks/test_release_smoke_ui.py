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
