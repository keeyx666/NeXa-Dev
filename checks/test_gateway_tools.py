"""Discovery catalog cannot execute tools or expose secrets (Batch 16 foundation)."""
import unittest

from gateway.tools import (TOOL_VERSION, TOOLS, ToolRegistryError, ToolSpec,
                           UnifiedToolRegistry)


class ToolsTest(unittest.TestCase):
    def test_known_metadata_is_sorted_and_advertises_disabled_execution(self):
        registry = UnifiedToolRegistry(reversed(TOOLS))
        names = [s.name for s in registry.specs()]
        self.assertEqual(sorted(names), names)
        self.assertEqual('disabled', registry.stats()['execution'])
        self.assertEqual(TOOL_VERSION, registry.schema(names[0])['version'])
        self.assertFalse(registry.schema(names[0])['executable'])
        self.assertEqual({}, registry.schema(names[0], actor='guest') or {})
        self.assertEqual([], registry.specs(actor='developer'))

    def test_denied_names_duplicate_and_invalid_specs_fail_closed(self):
        for name in ('shell_exec', 'read_secret', 'bad/name', ''):
            with self.subTest(name=name), self.assertRaises(ToolRegistryError):
                UnifiedToolRegistry([ToolSpec(name, 'bad', {'type': 'object'})])
        with self.assertRaises(ToolRegistryError):
            UnifiedToolRegistry([TOOLS[0], TOOLS[0]])
        with self.assertRaises(ToolRegistryError):
            UnifiedToolRegistry([ToolSpec('new_tool', 'bad', {'type': 'array'})])

    def test_any_execution_attempt_is_denied_without_side_effects(self):
        registry = UnifiedToolRegistry(TOOLS)
        for name in (TOOLS[0].name, TOOLS[1].name, 'shell_exec', 'missing'):
            with self.subTest(name=name), self.assertRaises(ToolRegistryError):
                registry.call(name, {}, actor='owner', scope='owner')
        self.assertFalse(hasattr(registry, 'broker'))
        self.assertEqual('disabled', registry.stats()['execution'])

    def test_registry_fingerprint_is_order_independent(self):
        self.assertEqual(UnifiedToolRegistry(TOOLS).fingerprint(),
                         UnifiedToolRegistry(reversed(TOOLS)).fingerprint())


if __name__ == '__main__':
    unittest.main()

class ScopedReadsTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from gateway.jobs import Jobs
        from gateway.permissions import PermissionCenter
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.root.joinpath('docs').mkdir()
        self.root.joinpath('docs', 'note.txt').write_text('untrusted repo content', encoding='utf-8')
        self.perms = PermissionCenter(Jobs(str(self.root / 'jobs.db')))
        self.registry = UnifiedToolRegistry(TOOLS, allowlist=['workspace_file_read'],
                                            workspace_root=str(self.root), permissions=self.perms)

    def call(self, path):
        return self.registry.call('workspace_file_read', {'path': path},
                                  actor='owner', scope='workspace:dev')

    def test_reads_require_exact_grant_and_revoke_instantly(self):
        with self.assertRaises(ToolRegistryError):
            self.call('docs/note.txt')
        grant = self.perms.grant('owner', 'read', 'workspace:dev', granted_by='owner')
        result = self.call('docs/note.txt')
        self.assertEqual('untrusted repo content', result['content'])
        self.assertTrue(result['untrusted'])
        self.perms.revoke(grant['grant_id'], revoked_by='owner')
        with self.assertRaises(ToolRegistryError):
            self.call('docs/note.txt')

    def test_secret_and_path_escape_fail_closed(self):
        self.perms.grant('owner', 'read', 'workspace:dev', granted_by='owner')
        (self.root / 'docs' / 'jump').symlink_to('/etc')
        (self.root / 'docs' / 'link.txt').symlink_to('note.txt')
        (self.root / 'docs' / 'secret.txt').write_text('sensitive')
        (self.root / 'docs' / 'large.txt').write_bytes(b'x' * 65537)
        for path in ('/etc/passwd', '../etc/passwd', 'docs/../../etc/passwd',
                     'docs/jump/passwd', 'docs/link.txt', 'docs/secret.txt',
                     'docs/large.txt', '.git/config', 'docs//note.txt'):
            with self.subTest(path=path), self.assertRaises(ToolRegistryError):
                self.call(path)
        with self.assertRaises(ToolRegistryError):
            self.registry.call('terminal_sandbox', {}, actor='owner', scope='workspace:dev')
        with self.assertRaises(ToolRegistryError):
            self.registry.call('workspace_file_read', {'path': 'docs/note.txt'},
                               actor='owner', scope='workspace:other')

    def test_allowlist_does_not_activate_unimplemented_tools(self):
        for names in (['terminal_sandbox'], ['github_file_write'], ['missing'], ['workspace_file_read']):
            with self.subTest(names=names), self.assertRaises(ToolRegistryError):
                UnifiedToolRegistry(TOOLS, allowlist=names)
