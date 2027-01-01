"""Batch 9: the public landing page must stay credential-free and accessible."""
import re
from html.parser import HTMLParser
from pathlib import Path
import unittest

SITE = Path(__file__).resolve().parent.parent / 'site'
INDEX = SITE / 'index.html'


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.ids = []
        self.headings = []
        self.labels = []
        self.tables = 0
        self.captioned = False
        self.buttons = []
        self.links = []
        self.imgs_without_alt = 0
        self._in_heading = False
        self._heading_text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'table':
            self.tables += 1
        if tag == 'caption':
            self.captioned = True
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        if tag in ('h1', 'h2', 'h3'):
            self._in_heading = True
            self._heading_text = []
        if tag == 'label':
            self.labels.append(attrs.get('for'))
        if tag == 'button':
            self.buttons.append(attrs)
        if tag == 'a':
            self.links.append(attrs)
        if tag == 'img' and 'alt' not in attrs:
            self.imgs_without_alt += 1
        if tag not in ('meta', 'link', 'br', 'img', 'input', 'hr'):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in ('h1', 'h2', 'h3'):
            self._in_heading = False
            self.headings.append(''.join(self._heading_text).strip())
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()

    def handle_data(self, data):
        if self._in_heading:
            self._heading_text.append(data)


class SiteAccessibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = INDEX.read_text(encoding='utf-8')

    def parse(self):
        parser = _Collector()
        parser.feed(self.html)
        parser.close()
        return parser

    def test_single_h1_and_anchored_sections_with_matching_ids(self):
        parser = self.parse()
        self.assertEqual(1, self.html.lower().count('<h1'))
        self.assertTrue(parser.headings, 'Expected semantic headings')
        for anchor in ('produk', 'model', 'unduh', 'status', 'bantuan'):
            self.assertIn(anchor, parser.ids, 'Missing section id: ' + anchor)

    def test_every_internal_link_targets_an_existing_id(self):
        parser = self.parse()
        for link in parser.links:
            href = link.get('href', '')
            if href.startswith('#') and len(href) > 1:
                self.assertIn(href[1:], parser.ids, 'Broken anchor: ' + href)

    def test_no_credentials_or_secrets_are_embedded(self):
        lowered = self.html.lower()
        for secret in ('api_key', 'apikey', 'secret', 'token', 'bearer', 'password',
                       'xemarux', 'sk-', 'ghp_'):
            self.assertNotIn(secret, lowered, 'Credential-like string found: ' + secret)

    def test_no_insecure_or_untrusted_resources(self):
        stripped = self.html.replace('data:image/svg+xml,', 'DATA_URI_SKIP')
        stripped = re.sub(r'DATA_URI_SKIP[^"]*"', '', stripped)
        self.assertNotIn('http://', stripped)
        self.assertNotIn('javascript:', stripped.lower())
        parser = self.parse()
        self.assertEqual(0, parser.imgs_without_alt)

    def test_tables_are_captioned_and_interactive_controls_are_typed(self):
        parser = self.parse()
        self.assertGreaterEqual(parser.tables, 2)
        self.assertTrue(parser.captioned, 'Data tables must have a caption')
        for attrs in parser.buttons:
            self.assertEqual('button', attrs.get('type', 'button'))

    def test_declares_dark_theme_and_viewport(self):
        self.assertIn('name="viewport"', self.html)
        self.assertIn('name="theme-color"', self.html)
        self.assertIn('lang="id"', self.html)

    def test_cname_points_to_the_public_domain(self):
        cname = (SITE / 'CNAME').read_text(encoding='utf-8').strip()
        self.assertEqual('hainexa.com', cname)
        self.assertIn('https://hainexa.com', self.html)


class SiteBuildTests(unittest.TestCase):
    """The deploy workflow only verifies the static entry point."""

    @classmethod
    def setUpClass(cls):
        cls.html = INDEX.read_text(encoding='utf-8')

    def test_entry_point_exists_and_is_served_verbatim(self):
        self.assertTrue(INDEX.is_file())
        self.assertTrue(INDEX.stat().st_size > 500)
        self.assertIn('<title>NeXa', self.html)

    def test_no_build_tooling_or_node_modules_leak_into_site(self):
        allowed = {'index.html', 'CNAME'}
        entries = {path.name for path in SITE.iterdir()}
        self.assertTrue(entries <= allowed | {'404.html'},
                        'Unexpected site content: %s' % sorted(entries - allowed))


if __name__ == '__main__':
    unittest.main()