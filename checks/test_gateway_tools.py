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
