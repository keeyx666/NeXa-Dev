"""SKILL.md loader: bounded, no-follow, fail-closed."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from gateway.skills import SkillError, SkillLoader
from gateway.tool_calls import ToolCallAccumulator, ToolCallError


def _skill(root, name, description='Skill uji.', body='# isi\n'):
    folder = root / name
    folder.mkdir(parents=True)
    (folder / 'SKILL.md').write_text(
        f'---\nname: {name}\ndescription: {description}\n---\n\n{body}', encoding='utf-8')
    return folder


class SkillLoaderTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.skills = self.root / 'skills'
        self.skills.mkdir()
        _skill(self.skills, 'contoh')
        self.loader = SkillLoader(str(self.skills))

    def test_lists_and_reads_valid_skills(self):
        self.assertEqual([{'name': 'contoh', 'description': 'Skill uji.'}], self.loader.list())
        item = self.loader.read('contoh')
        self.assertIn('# isi', item['content'])
        self.assertTrue(item['untrusted'])
        self.assertEqual([], item['scripts'])
        self.assertEqual(1, self.loader.stats()['count'])

    def test_broken_metadata_is_skipped_not_half_loaded(self):
        _skill(self.skills, 'salah', description='')
        folder = self.skills / 'tanpa-header'
        folder.mkdir()
        (folder / 'SKILL.md').write_text('tanpa frontmatter', encoding='utf-8')
        self.assertEqual(['contoh'], [s['name'] for s in self.loader.list()])
        with self.assertRaises(SkillError):
            self.loader.read('salah')
        with self.assertRaises(SkillError):
            self.loader.read('tanpa-header')

    def test_name_and_path_escape_fail_closed(self):
        for name in ('../etc', 'contoh/../contoh', 'CONTOH', '', 'a b', 'contoh\n'):
            with self.subTest(name=name), self.assertRaises(SkillError):
                self.loader.read(name)

    def test_symlinked_skill_is_ignored(self):
        outside = self.root / 'luar'
        outside.mkdir()
        (outside / 'SKILL.md').write_text(
            '---\nname: tautan\ndescription: Dari luar.\n---\n', encoding='utf-8')
        (self.skills / 'tautan').symlink_to(outside)
        self.assertEqual(['contoh'], [s['name'] for s in self.loader.list()])
        with self.assertRaises(SkillError):
            self.loader.read('tautan')

    def test_oversized_skill_is_rejected(self):
        folder = _skill(self.skills, 'besar')
        (folder / 'SKILL.md').write_text(
            '---\nname: besar\ndescription: Besar.\n---\n' + 'x' * 40000, encoding='utf-8')
        with self.assertRaises(SkillError):
            self.loader.read('besar')

    def test_scripts_are_listed_but_never_executed(self):
        folder = _skill(self.skills, 'skrip')
        (folder / 'scripts').mkdir()
        (folder / 'scripts' / 'banding.py').write_text('print(1)\n', encoding='utf-8')
        self.assertEqual(['banding.py'], self.loader.read('skrip')['scripts'])

    def test_missing_root_means_no_skills(self):
        loader = SkillLoader(str(self.root / 'tidak-ada'))
        self.assertEqual([], loader.list())
        with self.assertRaises(SkillError):
            loader.read('contoh')

    def test_relative_root_is_rejected(self):
        with self.assertRaises(SkillError):
            SkillLoader('skills')


class ToolCallAccumulatorTests(unittest.TestCase):
    def test_fragments_are_joined_and_validated(self):
        acc = ToolCallAccumulator()
        acc.add([{'index': 0, 'id': 'c1', 'function': {'name': 'skill_', 'arguments': '{"na'}}])
        acc.add([{'index': 0, 'function': {'name': 'read', 'arguments': 'me":"contoh"}'}}])
        self.assertEqual([{'id': 'c1', 'name': 'skill_read', 'arguments': {'name': 'contoh'}}],
                         acc.finish())

    def test_invalid_fragments_fail_closed(self):
        for delta in ([{'index': 0, 'function': {'name': 'Bad Name', 'arguments': '{}'}}],
                      [{'index': 0, 'function': {'name': 'skill_read', 'arguments': 'not json'}}],
                      [{'index': 0, 'function': {'name': 'skill_read', 'arguments': '[1]'}}],
                      [{'index': 99, 'function': {'name': 'skill_read', 'arguments': '{}'}}],
                      'not-a-list'):
            with self.subTest(delta=delta):
                acc = ToolCallAccumulator()
                with self.assertRaises(ToolCallError):
                    acc.add(delta)
                    acc.finish()

    def test_oversized_arguments_are_rejected(self):
        acc = ToolCallAccumulator()
        with self.assertRaises(ToolCallError):
            acc.add([{'index': 0, 'function': {'name': 'skill_read',
                                               'arguments': '{"x":"' + 'a' * 9000 + '"}'}}])


if __name__ == '__main__':
    unittest.main()
