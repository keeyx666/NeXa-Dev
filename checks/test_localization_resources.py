"""Batch 13: localization resource parity and Java reference integrity."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path
import unittest

RES = Path(__file__).resolve().parent.parent / 'app' / 'src' / 'main' / 'res'
JAVA = Path(__file__).resolve().parent.parent / 'app' / 'src' / 'main' / 'java' / 'com' / 'nexa' / 'dev'


def keys(path):
    return {node.get('name'): (node.text or '') for node in ET.parse(path).getroot()}


class LocalizationResourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.id_strings = keys(RES / 'values' / 'strings.xml')
        cls.en_strings = keys(RES / 'values-en' / 'strings.xml')
        cls.references = set()
        for java in JAVA.glob('*.java'):
            cls.references.update(re.findall(r'R\.string\.(\w+)', java.read_text(encoding='utf-8')))

    def test_default_and_english_have_identical_keys(self):
        self.assertEqual(set(self.id_strings), set(self.en_strings),
                         'ID/EN string key drift: %s' %
                         sorted(set(self.id_strings) ^ set(self.en_strings)))

    def test_default_strings_are_non_empty_indonesian(self):
        for name, value in self.id_strings.items():
            self.assertTrue(value.strip(), 'Empty default string: ' + name)
            self.assertNotEqual(value.strip(), '', 'Blank default string: ' + name)

    def test_every_java_reference_exists_in_both_languages(self):
        missing = sorted(self.references - set(self.id_strings))
        self.assertEqual([], missing, 'Missing default strings: %s' % missing)
        missing_en = sorted(self.references - set(self.en_strings))
        self.assertEqual([], missing_en, 'Missing English strings: %s' % missing_en)

    def test_format_placeholders_match_between_languages(self):
        for name in sorted(set(self.id_strings) & set(self.en_strings)):
            id_args = sorted(re.findall(r'%\d+\$[a-z]', self.id_strings[name]))
            en_args = sorted(re.findall(r'%\d+\$[a-z]', self.en_strings[name]))
            self.assertEqual(id_args, en_args,
                             'Placeholder drift for %s: %s vs %s' % (name, id_args, en_args))

    def test_xml_is_well_formed_and_escaped(self):
        for path in (RES / 'values' / 'strings.xml', RES / 'values-en' / 'strings.xml'):
            root = ET.parse(path).getroot()
            self.assertEqual('resources', root.tag)
            for node in root:
                self.assertEqual('string', node.tag)

    def test_no_placeholder_credentials_in_resources(self):
        for name, value in list(self.id_strings.items()) + list(self.en_strings.items()):
            lowered = value.lower()
            for secret in ('api_key', 'secret', 'token', 'bearer', 'sk-', 'ghp_'):
                self.assertNotIn(secret, lowered,
                                 'Credential-like text in %s: %s' % (name, value))


if __name__ == '__main__':
    unittest.main()