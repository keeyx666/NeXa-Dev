"""Owner-only tool capability catalog (Batch 16 foundation).

Metadata is not a tool executor. No backend tool is connected in this batch;
execution always fails closed. This avoids presenting a planned capability as
permission to run commands, read files or access secrets.
"""

from dataclasses import dataclass
import hashlib
import re
from typing import Dict, Iterable, List, Optional

TOOL_VERSION = 'tools-v1'
_TOOL_ID = re.compile(r'[a-z][a-z0-9_.-]{0,63}\Z', re.ASCII)
DENYLISTED_TOOL_NAMES = frozenset({'shell_exec', 'run_command', 'execute_file', 'read_secret', 'delete_all'})


class ToolRegistryError(ValueError):
    """A tool definition or invocation was rejected."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: Dict[str, object]
    destructive: bool = False
    requires_approval: bool = False

    def schema(self) -> Dict[str, object]:
        return {'name': self.name, 'version': TOOL_VERSION,
                'description': self.description, 'parameters': self.parameters,
                'destructiveHint': self.destructive,
                'requiresApproval': self.requires_approval,
                'executable': False}


class UnifiedToolRegistry:
    """Immutable discovery catalog; no dispatch or credential resolution."""

    def __init__(self, tools: Iterable[ToolSpec]):
        catalog = {}
        for tool in tools:
            if (not isinstance(tool, ToolSpec) or not isinstance(tool.name, str)
                    or not _TOOL_ID.fullmatch(tool.name)
                    or tool.name in DENYLISTED_TOOL_NAMES or tool.name in catalog
                    or not isinstance(tool.parameters, dict)
                    or tool.parameters.get('type') != 'object'
                    or not isinstance(tool.description, str) or not tool.description):
                raise ToolRegistryError('invalid or duplicate tool definition')
            catalog[tool.name] = tool
        self._tools = catalog

    def specs(self, *, actor: str = 'owner') -> List[ToolSpec]:
        # Discovery is owner-only. Future agent allowlists must be explicit;
        # an unknown agent does not inherit owner capabilities.
        return [self._tools[name] for name in sorted(self._tools)] if actor == 'owner' else []

    def schema(self, name: str, *, actor: str = 'owner') -> Optional[Dict[str, object]]:
        spec = self._tools.get(name) if actor == 'owner' else None
        return spec.schema() if spec else None

    def call(self, *args, **kwargs):
        raise ToolRegistryError('tool execution is not enabled')

    def health_snapshot(self) -> Dict[str, Dict[str, object]]:
        return {name: {'status': 'not_configured'} for name in sorted(self._tools)}

    def stats(self) -> Dict[str, object]:
        return {'tools': sorted(self._tools), 'execution': 'disabled',
                'health': self.health_snapshot()}

    def fingerprint(self) -> str:
        manifest = '|'.join(f'{s.name}@{TOOL_VERSION}:{int(s.destructive)}'
                            for s in self.specs())
        return hashlib.sha256(manifest.encode('utf-8')).hexdigest()


# These are reserved capability identifiers, not available/executable tools.
TOOLS = [
    ToolSpec('github_file_read', 'Planned scoped GitHub file read.', {'type': 'object'}),
    ToolSpec('github_file_write', 'Planned scoped GitHub file write.', {'type': 'object'}, True, True),
    ToolSpec('terminal_sandbox', 'Planned disposable sandbox command.', {'type': 'object'}, True, True),
    ToolSpec('web_search', 'Planned untrusted web search.', {'type': 'object'}),
    ToolSpec('workspace_file_read', 'Planned scoped workspace read.', {'type': 'object'}),
    ToolSpec('workspace_file_write', 'Planned scoped workspace write.', {'type': 'object'}, True, True),
    ToolSpec('backend_health', 'Planned backend health query.', {'type': 'object'}),
    ToolSpec('mcp_discover', 'Planned approved MCP discovery.', {'type': 'object'}),
]
