"""Opt-in owner tool registry. Untrusted model output can never authorize a tool.

Only read-only project files are executable. Mutating tools and host shell
remain reserved until a real isolated runner and secret broker exist.
"""
from dataclasses import dataclass
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import re
import stat
from typing import Dict, Iterable, List, Optional

TOOL_VERSION = 'tools-v3'
_TOOL_ID = re.compile(r'[a-z][a-z0-9_.-]{0,63}\Z', re.ASCII)
_SEGMENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z', re.ASCII)
_DENIED = re.compile(r'(?:secret|credential|token|password|passwd|private|keystore|\.env|\.pem|\.key|\.jks|\.p12|\.pfx|\.db|\.sqlite)', re.I)
DENYLISTED_TOOL_NAMES = frozenset({'shell_exec', 'run_command', 'execute_file', 'read_secret', 'delete_all'})
MAX_OUTPUT = 65536
# Tools that read only server-owned, fixed roots: no owner grant is needed
# because they cannot reach project files, secrets or the network.
SKILL_TOOLS = frozenset({'skill_list', 'skill_read'})


class ToolRegistryError(ValueError):
    """A tool definition, scope or invocation was rejected."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: Dict[str, object]
    destructive: bool = False
    requires_approval: bool = False

    def schema(self, *, executable=False) -> Dict[str, object]:
        return {'name': self.name, 'version': TOOL_VERSION,
                'description': self.description, 'parameters': self.parameters,
                'destructiveHint': self.destructive,
                'requiresApproval': self.requires_approval,
                'executable': executable}


_READ_SCHEMA = {'type': 'object', 'properties': {'path': {'type': 'string'}},
                'required': ['path'], 'additionalProperties': False}
_SKILL_LIST_SCHEMA = {'type': 'object', 'properties': {}, 'additionalProperties': False}
_SKILL_READ_SCHEMA = {'type': 'object', 'properties': {'name': {'type': 'string'}},
                      'required': ['name'], 'additionalProperties': False}


class UnifiedToolRegistry:
    """Explicit allowlist; read action requires an expiring exact-scope grant."""

    def __init__(self, tools: Iterable[ToolSpec], *, allowlist=(), workspace_root=None,
                 permissions=None, timeout=10, skills=None):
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
        if (not isinstance(allowlist, (tuple, list, frozenset, set))
                or any(not isinstance(item, str) or item not in catalog for item in allowlist)):
            raise ToolRegistryError('unknown tool in allowlist')
        if type(timeout) is not int or not 1 <= timeout <= 30:
            raise ToolRegistryError('invalid tool timeout')
        self._tools = catalog
        self._enabled = frozenset(allowlist)
        self._permissions = permissions
        self._timeout = timeout
        self._skills = skills
        if workspace_root is not None:
            root = Path(workspace_root)
            if not root.is_absolute() or root.is_symlink() or not root.is_dir():
                raise ToolRegistryError('workspace root must be an existing absolute directory')
            self._root = str(root)
        else:
            self._root = None
        if self._enabled - SKILL_TOOLS - {'workspace_file_read'}:
            raise ToolRegistryError('only scoped workspace reads and skill reads are supported')
        if 'workspace_file_read' in self._enabled and (self._root is None or permissions is None):
            raise ToolRegistryError('workspace reads require a root and a permission center')
        if self._enabled & SKILL_TOOLS and skills is None:
            raise ToolRegistryError('skill tools require a skill loader')

    def _executable(self, name):
        if name == 'workspace_file_read':
            return name in self._enabled
        return name in SKILL_TOOLS and name in self._enabled

    def specs(self, *, actor: str = 'owner') -> List[ToolSpec]:
        return [self._tools[name] for name in sorted(self._tools)] if actor == 'owner' else []

    def schema(self, name: str, *, actor: str = 'owner') -> Optional[Dict[str, object]]:
        spec = self._tools.get(name) if actor == 'owner' else None
        return spec.schema(executable=self._executable(name)) if spec else None

    def model_specs(self):
        """Only server-enabled tools can be advertised to an upstream model.

        The wire format is the OpenAI ``tools`` array; internal metadata such as
        version or approval flags never leaves the server.
        """
        return [{'type': 'function',
                 'function': {'name': spec.name, 'description': spec.description,
                              'parameters': spec.parameters}}
                for spec in (self._tools[name] for name in sorted(self._enabled))]

    def call(self, name, arguments, *, actor, scope):
        if actor != 'owner' or scope != 'workspace:dev':
            raise ToolRegistryError('tool execution is not enabled for this scope')
        if name in SKILL_TOOLS:
            if not self._executable(name):
                raise ToolRegistryError('tool execution is not enabled for this scope')
            return self._call_skill(name, arguments)
        if not self._executable(name):
            raise ToolRegistryError('tool execution is not enabled for this scope')
        if not isinstance(arguments, dict) or set(arguments) != {'path'}:
            raise ToolRegistryError('invalid tool arguments')
        path = arguments['path']
        if (not isinstance(path, str) or not 1 <= len(path) <= 512 or
                any(not _SEGMENT.fullmatch(part) or part.startswith('.') or
                    _DENIED.search(part) for part in path.split('/'))):
            raise ToolRegistryError('path is not permitted')
        # The model/user cannot create or widen a grant. Check on EVERY call.
        if not self._permissions.allows(actor, 'read', scope):
            raise ToolRegistryError('scoped read grant required')
        return {'path': path, 'content': self._read_file(path), 'untrusted': True}

    def _call_skill(self, name, arguments):
        from .skills import SkillError
        if not isinstance(arguments, dict):
            raise ToolRegistryError('invalid tool arguments')
        try:
            if name == 'skill_list':
                if arguments:
                    raise ToolRegistryError('invalid tool arguments')
                return {'skills': self._skills.list(), 'untrusted': True}
            if set(arguments) != {'name'} or not isinstance(arguments['name'], str):
                raise ToolRegistryError('invalid tool arguments')
            return self._skills.read(arguments['name'])
        except SkillError:
            raise ToolRegistryError('skill unavailable') from None

    def _read_file(self, path):
        # Use descriptor-relative, no-follow opens at every hop. This prevents
        # symlink traversal as well as a path-swap between checking and reading.
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
        try:
            with ExitStack() as stack:
                fd = stack.enter_context(_FileDescriptor(os.open(self._root, flags | os.O_DIRECTORY)))
                parts = path.split('/')
                for part in parts[:-1]:
                    fd = stack.enter_context(_FileDescriptor(os.open(part, flags | os.O_DIRECTORY, dir_fd=fd)))
                leaf = stack.enter_context(_FileDescriptor(os.open(parts[-1], flags, dir_fd=fd)))
                info = os.fstat(leaf)
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_OUTPUT:
                    raise ToolRegistryError('file type or size not permitted')
                data = os.read(leaf, MAX_OUTPUT + 1)
                if len(data) > MAX_OUTPUT:
                    raise ToolRegistryError('file exceeds output limit')
                return data.decode('utf-8')
        except (OSError, UnicodeError) as exc:
            raise ToolRegistryError('file unavailable or not UTF-8 text') from None

    def health_snapshot(self) -> Dict[str, Dict[str, object]]:
        return {name: {'status': 'ready' if self._executable(name) else 'not_configured'}
                for name in sorted(self._tools)}

    def stats(self) -> Dict[str, object]:
        return {'tools': sorted(self._tools),
                'execution': 'scoped_read_only' if self._enabled else 'disabled',
                'health': self.health_snapshot()}

    def fingerprint(self) -> str:
        manifest = '|'.join(f'{s.name}@{TOOL_VERSION}:{int(s.destructive)}:{int(self._executable(s.name))}'
                            for s in self.specs())
        return hashlib.sha256(manifest.encode('utf-8')).hexdigest()


class _FileDescriptor:
    def __init__(self, fd):
        self.fd = fd

    def __enter__(self):
        return self.fd

    def __exit__(self, *_):
        os.close(self.fd)


TOOLS = [
    ToolSpec('github_file_read', 'Reserved: scoped GitHub read requires broker.', {'type': 'object'}),
    ToolSpec('github_file_write', 'Reserved: GitHub write requires approval.', {'type': 'object'}, True, True),
    ToolSpec('terminal_sandbox', 'Reserved: no proven host sandbox.', {'type': 'object'}, True, True),
    ToolSpec('web_search', 'Reserved: untrusted web search.', {'type': 'object'}),
    ToolSpec('workspace_file_read', 'Read a scoped UTF-8 project file (untrusted data).', _READ_SCHEMA),
    ToolSpec('workspace_file_write', 'Reserved: workspace write requires approval.', {'type': 'object'}, True, True),
    ToolSpec('backend_health', 'Reserved: backend health query.', {'type': 'object'}),
    ToolSpec('mcp_discover', 'Reserved: approved MCP discovery.', {'type': 'object'}),
    ToolSpec('skill_list', 'List installed local skills (name and description).', _SKILL_LIST_SCHEMA),
    ToolSpec('skill_read', 'Read one installed SKILL.md (untrusted data).', _SKILL_READ_SCHEMA),
]
