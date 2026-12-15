"""Project-scoped, reversible instructions; never edits global agent settings."""
from pathlib import Path
import hashlib
import json
import sys
from .core import Project, Error, atomic, decode, dump

START = '<!-- devthread:start -->'
END = '<!-- devthread:end -->'

def instruction(command):
    return f'''{START}
## DevThread
Use existing project rules and tests. Continue using this agent normally.
Direct coding requests do not require a Work Record. Never claim work for direct development.
A request to register a task means register only; do not implement it.
For managed work read `.devthread/agent-guide.md` on demand.
Core command: `{command}`. It does not run an agent or call an LLM.
{END}'''

def connection(project, share):
    if not share:
        return {'ready': False, 'reason': 'Work sharing not enabled; Direct Development available'}
    try:
        tip = project.store().sync()
        return {'ready': True, 'tip': tip}
    except Error as exc:
        return {'ready': False, 'error': exc.code, 'reason': exc.message}

def init(root, remote, agents, share):
    project = Project(root)
    folder = project.root / '.devthread'
    if folder.is_symlink():
        raise Error('PATH', 'Symlink management directory is not supported')
    folder.mkdir(exist_ok=True)
    marker = folder / 'installation.json'
    if marker.exists():
        config = decode(project.config_path.read_text())
        if config.get('schema_version') != 1:
            raise Error('CONFIG', 'Unsupported project schema')
        return {'initialized': True, 'existing': True, 'discovery': 'reused; no full reanalysis',
                'work_connection': connection(project, config.get('share_work') is True)}
    if project.config_path.exists() or (folder / 'agent-guide.md').exists():
        raise Error('CONFIG', 'Existing unmanaged DevThread files preserved; reconcile manually')
    project.owner()
    command = 'devthread'
    config = {'schema_version': 1, 'remote': remote, 'share_work': share, 'checks': []}
    plan = []
    for agent in agents:
        name = 'AGENTS.md' if agent == 'codex' else 'CLAUDE.md'
        path = project.root / name
        if path.is_symlink():
            raise Error('PATH', 'Agent instruction symlink is not supported')
        before = path.read_text() if path.exists() else ''
        if START in before or END in before:
            raise Error('CONFIG', 'Existing managed block requires manual reconciliation')
        prefix = '\n\n' if before and not before.endswith('\n\n') else ''
        inserted = prefix + instruction(command) + '\n'
        plan.append((path, before, inserted))
    project.config_path.write_text(dump(config))
    guide = folder / 'agent-guide.md'
    guide.write_text('''# Managed work (read only when needed)

Use `devthread --help` and `devthread work --help` for supported commands.
All JSON input is sent through stdin; UUIDs, revisions and sessions are explicit.
Natural-language registration: derive title, requirements.purpose, requirements.items,
and requirements.acceptance from the user request, then `work add --stdin`. Do not implement.
For registered work: list/show latest, inspect other active work and related code,
compare scope and dependencies, then claim one executable work. Pending work remains unreserved.
Use the actual native agent session identifier. If unavailable choose a unique per-session token
and preserve it for subsequent commands. Never reuse a token across concurrent sessions.
Do not begin managed implementation until claim is remotely confirmed. Another owner's
in-progress/suspended work cannot be claimed. Core never launches agents.
Implement autonomously. Run the project's required checks through `quality run`.
On failures fix and rerun. Complete only with evidence for every acceptance criterion.
A successful local development result does not imply source publication or integration.
Source commits, pushes, merges and rebases remain user controlled.
Never invent test success, agent events, token usage or costs.
Use explicit resume with previous_stopped only after verifying previous execution stopped.
Offline existing owners can code and verify. Completion can be queued locally; do not call it shared.
`work flush` retries a queued completion after checking current ownership, revision and quality.
Returns/handoffs require the user to publish a clean source commit. An unimplemented return
requires an explicit no_code assertion and an unchanged checkout fingerprint.
No automatic expiry, heartbeat, queue, background agent, or fixed SDD stages.
Unknown agent hooks mean UNKNOWN observation; no monitor is required.
''')
    records = []
    for path, before, inserted in plan:
        path.write_text(before + inserted)
        records.append({'path': path.name, 'before': before, 'inserted': inserted,
                        'after_hash': hashlib.sha256(path.read_bytes()).hexdigest()})
    atomic(marker, {'schema_version': 1, 'files': records, 'guide_hash': hashlib.sha256(guide.read_bytes()).hexdigest()})
    return {'initialized': True, 'existing': False, 'share_work': share,
            'notice': 'Only shared Work Records are automatically committed/pushed. Source and project documents are never automatically committed.',
            'agents': agents, 'discovery': 'minimal references only; scoped discovery is Phase 2',
            'work_connection': connection(project, share)}

def uninstall(root):
    project = Project(root)
    folder = project.root / '.devthread'
    if folder.is_symlink():
        raise Error('PATH', 'Symlink management directory is not supported')
    marker = folder / 'installation.json'
    if not marker.exists():
        raise Error('NOT_INITIALIZED', 'Installation manifest missing')
    manifest = json.loads(marker.read_text())
    preserved = []
    for entry in manifest['files']:
        path = project.root / entry['path']
        if path.is_symlink() or not path.exists():
            preserved.append(entry['path'])
            continue
        current = path.read_text()
        inserted = entry['inserted']
        if current.count(inserted) != 1:
            preserved.append(entry['path'])
            continue
        restored = current.replace(inserted, '', 1)
        if not restored and not entry['before']:
            path.unlink()
        else:
            path.write_text(restored)
    guide = folder / 'agent-guide.md'
    if guide.exists() and not guide.is_symlink() and hashlib.sha256(guide.read_bytes()).hexdigest() == manifest['guide_hash']:
        guide.unlink()
    # Config, work history and unsynchronized local data are intentionally preserved.
    if not preserved:
        marker.unlink()
    return {'uninstalled': not preserved, 'preserved_instructions': preserved,
            'preserved_data': 'config, shared work history and local runtime'}
