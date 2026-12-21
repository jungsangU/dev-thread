"""Project context on the development branch, with per-area evidence baselines."""
from pathlib import Path, PurePosixPath
import hashlib
import os
import re

from .core import Error, atomic, decode, git, lock

AREAS = ('project', 'features', 'architecture', 'rules')
COMMON = ('pyproject.toml', 'package.json', 'package-lock.json', 'AGENTS.md', 'CLAUDE.md',
          'go.mod', 'Cargo.toml', 'requirements.txt', 'uv.lock', '.devthread/config.yaml')


def relative_path(value):
    if not isinstance(value, str) or not value or '\\' in value or '\0' in value:
        raise Error('CONTEXT', 'Use a project-relative path')
    path = PurePosixPath(value)
    if path.is_absolute() or '..' in path.parts or str(path) == '.':
        raise Error('CONTEXT', 'Use a project-relative path')
    return str(path)


def inventory(project):
    if project.has_git:
        raw = git(project.root, 'ls-files', '-z', '--cached', '--others', '--exclude-standard').stdout
        names = {os.fsdecode(name) for name in raw.split(b'\0') if name}
    else:
        names = set()
        for directory, folders, files in os.walk(project.root):
            folders[:] = [name for name in folders
                          if not name.startswith('.') and name not in ('node_modules', '__pycache__')]
            names.update((Path(directory) / name).relative_to(project.root).as_posix() for name in files)
    return sorted(name for name in names if not name.startswith('.devthread/'))


def evidence(project, paths, available=None):
    if available is None:
        available = inventory(project)
    selected = {name for name in available if any(name == path or name.startswith(path + '/') for path in paths)}
    values = {}
    for name in sorted(selected | set(COMMON)):
        path = project.root / name
        if path.is_symlink() or not path.resolve().is_relative_to(project.root) or not path.is_file():
            values[name] = None
        else:
            with path.open('rb') as source:
                values[name] = hashlib.file_digest(source, 'sha256').hexdigest()
    return values


def head(project):
    if not project.has_git:
        return None
    result = git(project.root, 'rev-parse', '--verify', 'HEAD', check=False)
    return result.stdout.decode().strip() if result.returncode == 0 else None


def context_path(project):
    folder = project.root / '.devthread'
    path = folder / 'context.yaml'
    if folder.is_symlink() or path.is_symlink():
        raise Error('PATH', 'Symlink context paths are unsupported')
    return path


def context_document(project):
    path = context_path(project)
    if not path.exists():
        return {'schema_version': 1, 'areas': {}}
    document = decode(path.read_text(encoding='utf-8'))
    if document.get('schema_version') != 1 or not isinstance(document.get('areas'), dict):
        raise Error('CONTEXT', 'Unexpected project context schema')
    return document


def candidates(project):
    names = inventory(project)
    user_files = [name for name in names if name != 'devthread' and not name.startswith(
        ('.agents/skills/dev-thread/', '.claude/skills/dev-thread/'))]
    docs = [name for name in user_files if PurePosixPath(name).name.lower().startswith(
        ('readme', 'architecture', 'contributing', 'agents.md', 'claude.md')) or name.startswith('docs/')]
    return {'project_type': 'brownfield' if user_files else 'greenfield',
            'reusable_context': context_path(project).exists(), 'candidate_documents': docs[:50],
            'manifest_candidates': [name for name in COMMON if name in names],
            'top_level': sorted({name.split('/')[0] for name in user_files})[:50]}


def valid_area(area):
    return area in AREAS or isinstance(area, str) and re.fullmatch(r'features/[A-Za-z0-9_-]{1,80}', area) is not None


def save(project, area, payload):
    if not valid_area(area):
        raise Error('CONTEXT', 'Unknown context area')
    summary = payload.get('summary', '')
    refs = payload.get('refs', [])
    paths = payload.get('paths', [])
    if not isinstance(summary, str) or not isinstance(refs, list) or not isinstance(paths, list):
        raise Error('CONTEXT', 'Expected summary text and ref/path lists')
    refs = sorted({relative_path(ref) for ref in refs})
    paths = sorted({relative_path(path) for path in paths} | set(refs))
    if not paths or not any((project.root / item).exists() for item in paths):
        raise Error('CONTEXT', 'Record at least one existing source or document reference')
    with lock(project.runtime / 'context.lock'):
        state = context_document(project)
        related = payload.get('related_features', state['areas'].get(area, {}).get('related_features', []))
        if not isinstance(related, list) or any(not isinstance(name, str) or not name.startswith('features/') or name == area or name not in state['areas'] for name in related):
            raise Error('CONTEXT', 'Related features must identify existing distinct feature areas')
        state['areas'][area] = {'summary': summary, 'refs': refs, 'paths': paths,
                                'base': head(project), 'evidence': evidence(project, paths),
                                'related_features': sorted(set(related))}
        atomic(context_path(project), state, as_yaml=True)
    return {'saved': area, 'path': '.devthread/context.yaml'}


def inspect(project, area=None):
    state = context_document(project)
    names = inventory(project)
    current = head(project)
    result = {}
    if area and not valid_area(area):
        raise Error('CONTEXT', 'Unknown context area')
    for key in (area,) if area else (*AREAS, *sorted(set(state['areas']) - set(AREAS))):
        entry = state['areas'].get(key)
        if entry is None:
            result[key] = {'freshness': 'unknown'}
            continue
        base = entry['base']
        paths = [relative_path(path) for path in entry['paths']]
        new = evidence(project, paths, names)
        old = entry['evidence']
        changed = sorted(path for path in set(old) | set(new) if old.get(path) != new.get(path))
        diverged = bool(base and current and base != current and
                        git(project.root, 'merge-base', '--is-ancestor', base, current, check=False).returncode)
        result[key] = {'freshness': 'needs_review' if changed else 'verified',
                       'head_changed': base != current,
                       'base': base, 'changed_paths': changed, 'diverged': diverged,
                       'refs': entry['refs'], 'related_features': entry.get('related_features', [])}
        if area:
            result[key]['summary'] = entry['summary']
    return {'head': current, 'areas': result}
