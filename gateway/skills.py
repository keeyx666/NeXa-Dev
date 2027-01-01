"""Local SKILL.md loader for the owner gateway.

Skills are plain files under a fixed root (default ``<workspace>/.agents/skills``).
The loader only reads: it never executes a script, never follows a symlink and
never leaves the root. Skill text is untrusted data for the model, exactly like
repository content, so it can never authorize a tool or widen a grant.
"""
from contextlib import ExitStack
import os
from pathlib import Path
import re
import stat
from typing import Dict, List, Optional

SKILL_VERSION = 'skills-v1'
_NAME = re.compile(r'[a-z0-9][a-z0-9-]{0,63}\Z', re.ASCII)
MAX_SKILL_BYTES = 32768
MAX_SKILLS = 64
MAX_SCRIPTS = 32


class SkillError(ValueError):
    """A skill name, file or root was rejected."""


def _frontmatter(text: str) -> Dict[str, str]:
    """Parse the small ``key: value`` header of a SKILL.md file."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != '---':
        raise SkillError('skill has no frontmatter')
    fields: Dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == '---':
            return fields
        key, sep, value = line.partition(':')
        if not sep:
            raise SkillError('invalid frontmatter line')
        key = key.strip()
        if key in fields or not key:
            raise SkillError('duplicate frontmatter key')
        fields[key] = value.strip()
    raise SkillError('unterminated frontmatter')


class SkillLoader:
    """Read-only view of a skills directory. Missing root means no skills."""

    def __init__(self, root):
        if root is None:
            self._root = None
            return
        path = Path(root)
        if not path.is_absolute() or path.is_symlink():
            raise SkillError('skills root must be an absolute real directory')
        if path.exists() and not path.is_dir():
            raise SkillError('skills root is not a directory')
        self._root = str(path)

    @property
    def root(self) -> Optional[str]:
        return self._root

    def _open(self, *parts):
        """Descriptor-relative no-follow open of a regular file inside the root."""
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
        try:
            with ExitStack() as stack:
                fd = stack.enter_context(_Fd(os.open(self._root, flags | os.O_DIRECTORY)))
                for part in parts[:-1]:
                    fd = stack.enter_context(_Fd(os.open(part, flags | os.O_DIRECTORY, dir_fd=fd)))
                leaf = stack.enter_context(_Fd(os.open(parts[-1], flags, dir_fd=fd)))
                info = os.fstat(leaf)
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SKILL_BYTES:
                    raise SkillError('skill file type or size not permitted')
                data = os.read(leaf, MAX_SKILL_BYTES + 1)
                if len(data) > MAX_SKILL_BYTES:
                    raise SkillError('skill file exceeds size limit')
                return data.decode('utf-8')
        except SkillError:
            raise
        except (OSError, UnicodeError):
            raise SkillError('skill file unavailable or not UTF-8 text') from None

    def _names(self) -> List[str]:
        if self._root is None:
            return []
        try:
            entries = sorted(os.listdir(self._root))
        except OSError:
            return []
        names = []
        for entry in entries:
            if not _NAME.fullmatch(entry):
                continue
            if os.path.islink(os.path.join(self._root, entry)):
                continue
            if os.path.isdir(os.path.join(self._root, entry)):
                names.append(entry)
            if len(names) >= MAX_SKILLS:
                break
        return names

    def _meta(self, name: str) -> Dict[str, str]:
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise SkillError('invalid skill name')
        text = self._open(name, 'SKILL.md')
        fields = _frontmatter(text)
        declared = fields.get('name', '')
        description = fields.get('description', '')
        if declared != name or not description or len(description) > 512:
            raise SkillError('skill metadata does not match its directory')
        return {'name': name, 'description': description}

    def list(self) -> List[Dict[str, str]]:
        """Valid skills only; a broken skill is skipped, never half-loaded."""
        result = []
        for name in self._names():
            try:
                result.append(self._meta(name))
            except SkillError:
                continue
        return result

    def read(self, name: str) -> Dict[str, object]:
        """Full SKILL.md text plus the script file names shipped with it."""
        meta = self._meta(name)
        text = self._open(name, 'SKILL.md')
        scripts = []
        try:
            entries = sorted(os.listdir(os.path.join(self._root, name, 'scripts')))
        except OSError:
            entries = []
        for entry in entries:
            if len(scripts) >= MAX_SCRIPTS:
                break
            if not _NAME.fullmatch(entry.replace('.', '-')) and not re.fullmatch(
                    r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z', entry, re.ASCII):
                continue
            if os.path.islink(os.path.join(self._root, name, 'scripts', entry)):
                continue
            if os.path.isfile(os.path.join(self._root, name, 'scripts', entry)):
                scripts.append(entry)
        return {'name': meta['name'], 'description': meta['description'],
                'content': text, 'scripts': scripts, 'untrusted': True}

    def stats(self) -> Dict[str, object]:
        skills = self.list()
        return {'version': SKILL_VERSION, 'root': self._root,
                'count': len(skills), 'skills': [item['name'] for item in skills]}


class _Fd:
    def __init__(self, fd):
        self.fd = fd

    def __enter__(self):
        return self.fd

    def __exit__(self, *_):
        os.close(self.fd)
