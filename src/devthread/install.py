"""Project-scoped, reversible instructions; never edits global agent settings."""
from pathlib import Path
import hashlib
import json
import sys
from .core import Project, LocalStore, Error, atomic, decode, dump

from . import __version__
from .native import sync_skills, remove_skills

START = '<!-- devthread:start -->'
END = '<!-- devthread:end -->'

def instruction(command):
    return f'''{START}
## DevThread
Use existing project rules and tests. Continue using this agent normally.
Direct coding requests do not require a Work Record. Never claim work for direct development.
Use the project dev-thread skill for initialization and managed work.
A request to register a task means register only; do not implement it.
For managed work read `.devthread/agent-guide.md` on demand.
Core command: `{command}`. It does not run an agent or call an LLM.
{END}'''

def connection(project, share):
    try:
        store = project.store()
        if isinstance(store, LocalStore):
            return {'ready': True, 'storage': 'local', 'shared': False, 'path': '.devthread/local/works'}
        tip = store.sync()
        return {'ready': True, 'storage': project.storage_mode(project.config()), 'shared': True,
                'tip': None if isinstance(tip, list) else tip}
    except Error as exc:
        return {'ready': False, 'error': exc.code, 'reason': exc.message}

def init(root, remote, agents, share, *, command=None):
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
        manifest = json.loads(marker.read_text())
        old_command = manifest.get('command', 'devthread')
        command = command or old_command
        manifest['command'] = command
        sync_skills(project, manifest, apply=False)
        if command != old_command:
            changes = []
            for entry in manifest['files']:
                path = project.root / entry['path']
                original = path.read_text()
                if path.is_symlink() or original.count(entry['inserted']) != 1:
                    raise Error('CONFIG', 'User-modified managed instructions were preserved')
                replacement = entry['inserted'].replace('Core command: `' + old_command + '`', 'Core command: `' + command + '`')
                changes.append((path, original.replace(entry['inserted'], replacement, 1), entry, replacement))
            guide = folder / 'agent-guide.md'
            if guide.is_symlink() or hashlib.sha256(guide.read_bytes()).hexdigest() != manifest['guide_hash']:
                raise Error('CONFIG', 'User-modified agent guide was preserved')
            guide.write_text(guide.read_text().replace(old_command, command))
            for path, contents, entry, replacement in changes:
                path.write_text(contents)
                entry['inserted'] = replacement
                entry['after_hash'] = hashlib.sha256(path.read_bytes()).hexdigest()
            manifest.update(command=command, guide_hash=hashlib.sha256(guide.read_bytes()).hexdigest())
        sync_skills(project, manifest)
        manifest['core_version'] = __version__
        atomic(marker, manifest)
        return {'initialized': True, 'existing': True, 'discovery': 'reused; no full reanalysis',
                'work_connection': connection(project, config.get('share_work') is True)}
    if project.config_path.exists() or (folder / 'agent-guide.md').exists():
        raise Error('CONFIG', 'Existing unmanaged DevThread files preserved; reconcile manually')
    command = command or 'devthread'
    config = {'schema_version': 1, 'remote': remote, 'share_work': share, 'checks': []}
    config['work_storage'] = project.storage_mode(config)
    project.owner(local=config['work_storage'] == 'local')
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
    manifest = {'schema_version': 1, 'core_version': __version__, 'command': command, 'files': [{'path': path.name} for path, _, _ in plan]}
    sync_skills(project, manifest, apply=False)
    project.config_path.write_text(dump(config))
    guide = folder / 'agent-guide.md'
    guide.write_text('''# Managed work (read only when needed)

Use `devthread --help` and `devthread work --help` for supported commands.
All JSON input is sent through stdin; UUIDs, revisions and sessions are explicit.
Natural-language registration: derive title, requirements.purpose, requirements.items,
and requirements.acceptance from the user request, then `work add --stdin`. Do not implement.
For registered work: list/show latest, inspect other active work and related code,
compare scope and dependencies, then claim one executable work. Put agreed relative file or directory paths in scope.paths. Pending work remains unreserved.
Use the actual native agent session identifier. If unavailable choose a unique per-session token
and preserve it for subsequent commands. Never reuse a token across concurrent sessions.
For Git shared storage do not begin implementation until claim is remotely confirmed. Another owner's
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
When work_connection.storage is local, add/claim/changes are automatically saved locally.
Local claims require durable local success instead of remote confirmation. Never describe them
as shared with teammates. A configured shared remote outage must not silently become local work.
Local records stay local if a remote is connected later; do not upload or discard them automatically.
'''.replace('devthread', command))
    records = []
    for path, before, inserted in plan:
        path.write_text(before + inserted)
        records.append({'path': path.name, 'before': before, 'inserted': inserted,
                        'after_hash': hashlib.sha256(path.read_bytes()).hexdigest()})
    manifest.update(files=records, guide_hash=hashlib.sha256(guide.read_bytes()).hexdigest())
    sync_skills(project, manifest)
    atomic(marker, manifest)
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
    preserved = remove_skills(project, manifest)
    launcher_record = folder / 'launcher.json'
    if launcher_record.exists():
        installed = json.loads(launcher_record.read_text())
        filename = installed.get('filename', 'devthread')
        if filename not in ('devthread', 'devthread.cmd'):
            raise Error('CONFIG', 'Invalid launcher record')
        launcher = project.root / filename
        expected = installed['launcher_hash']
        if launcher.is_file() and not launcher.is_symlink() and hashlib.sha256(launcher.read_bytes()).hexdigest() == expected:
            launcher.unlink()
            launcher_record.unlink()
        elif launcher.exists() or launcher.is_symlink():
            preserved.append(filename)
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
