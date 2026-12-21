"""Team connection metadata, project isolation and hashed personal keys."""
from pathlib import Path
from urllib.parse import urlsplit
import hashlib
import hmac
import json
import secrets
import re

from .core import Error, LocalStore, Store, atomic, git, identifier, lock, text, uuid7

API_VERSION = 1


def key_hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


def remote_url(value):
    value = text(value, 'repository')
    shorthand = re.fullmatch(r'([A-Za-z0-9_.-]+)@([A-Za-z0-9_.-]+):([^\s]+)', value)
    if shorthand:
        user, host, path = shorthand.groups()
        value = 'ssh://' + user + '@' + host + '/' + path.lstrip('/')
    uri = urlsplit(value)
    if uri.scheme in ('https', 'ssh') and uri.hostname and not uri.password and not uri.query and not uri.fragment:
        if uri.scheme == 'https' and uri.username:
            raise Error('CONFIG', 'Use server Git credentials, not URL credentials')
        return value
    # A locally administered bare repository can also serve as the Work Store.
    path = Path(value)
    if path.is_absolute() and path.exists():
        return str(path.resolve())
    raise Error('CONFIG', 'Use an HTTPS/SSH repository URL or an existing absolute repository path')


class TeamFileStore(LocalStore):
    storage, shared = 'team', True


class ServerProject:
    """Metadata-only project adapter. No checkout or source operations."""
    def __init__(self, registry, entry, owner):
        self.registry, self.entry, self.username = registry, entry, owner
        self.root = registry.root / 'projects' / identifier(entry['id'])
        self.root.mkdir(parents=True, exist_ok=True)
        self.local = self.root / 'data'
        self.runtime = self.root / 'runtime'
        self.runtime.mkdir(exist_ok=True)
        self.has_git = False

    def owner(self):
        return self.username

    def storage_mode(self, config):
        return self.entry['storage']

    def config(self):
        return {'work_storage': self.entry['storage'], 'share_work': True,
                'integration_branch': self.entry['base_branch']}

    def store(self):
        if self.entry['storage'] == 'team':
            return TeamFileStore(self)
        path = self.runtime / 'store.git'
        with lock(self.runtime / 'initialize.lock'):
            if not path.exists():
                git(self.root, 'init', '--bare', str(path))
        return Store(self, path, self.entry['repository'])

    def overview(self):
        from .core import decode
        if self.entry['storage'] == 'git':
            store = self.store()
            ref = 'refs/devthread/team-context'
            with lock(self.runtime / 'context-fetch.lock'):
                result = store.command('fetch', '--no-tags', self.entry['repository'],
                                       '+refs/heads/' + self.entry['base_branch'] + ':' + ref, check=False)
                if result.returncode:
                    return {'context': {}, 'integration': None, 'freshness': 'unknown'}
                commit = store.command('rev-parse', ref).stdout.decode().strip()
                read = store.command('show', ref + ':.devthread/context.yaml', check=False)
                raw = decode(read.stdout.decode()).get('areas', {}) if read.returncode == 0 else {}
                areas = {area: {key: value.get(key) for key in ('summary', 'refs', 'base', 'related_features')} for area, value in raw.items()}
                documents = store.command('ls-tree', '-r', '--name-only', commit).stdout.decode().splitlines()
            return {'context': areas, 'development_branch': None,
                    'integration': {'ref': self.entry['base_branch'], 'commit': commit, 'freshness': 'current', 'project_documents': sorted(set(documents) & {'README.md', 'docs/architecture.md', '.devthread/context.yaml'})}}
        path = self.root / 'context.json'
        areas = json.loads(path.read_text()) if path.exists() else {}
        return {'context': areas, 'development_branch': None, 'integration': None}


class Registry:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.root / 'registry.json'

    def read(self):
        return json.loads(self.path.read_text()) if self.path.exists() else {
            'schema_version': 1, 'projects': {}, 'members': {}}

    def edit(self, callback):
        with lock(self.root / 'registry.lock'):
            state = self.read()
            result = callback(state)
            atomic(self.path, state)
            return result

    def add_project(self, name, storage, repository=None, base_branch='main'):
        if storage not in ('git', 'team'):
            raise Error('CONFIG', 'Team projects use Git or Team Store')
        repository = remote_url(repository) if storage == 'git' else None
        if git(self.root, 'check-ref-format', 'refs/heads/' + base_branch, check=False).returncode:
            raise Error('CONFIG', 'Invalid base branch')
        def change(state):
            if repository and any(p['repository'] == repository and p['enabled'] for p in state['projects'].values()):
                raise Error('CONFLICT', 'This repository is already registered')
            project_id = uuid7()
            entry = {'id': project_id, 'name': text(name, 'project name'), 'storage': storage,
                     'repository': repository, 'base_branch': base_branch, 'work_branch': 'devthread/work',
                     'enabled': True}
            state['projects'][project_id] = entry
            for member in state['members'].values():
                if member['enabled']:
                    self.check_assignments(state, member)
            return entry
        return self.edit(change)

    def disconnect_project(self, project_id):
        def change(state):
            state['projects'][identifier(project_id)]['enabled'] = False
            return {'disconnected': project_id}
        return self.edit(change)

    def add_member(self, name, username, role='developer', projects=()):
        if role not in ('admin', 'developer'):
            raise Error('CONFIG', 'Unknown Team role')
        def change(state):
            member_id = uuid7()
            entry = {'id': member_id, 'name': text(name, 'name'), 'username': text(username, 'git user.name'),
                     'role': role, 'projects': list(dict.fromkeys(projects)), 'enabled': True}
            self.check_assignments(state, entry)
            state['members'][member_id] = entry
            return {'member': member_id, **self.issue(entry)}
        return self.edit(change)

    @staticmethod
    def issue(entry):
        web, publisher = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        entry.update(web_hash=key_hash(web), publisher_hash=key_hash(publisher))
        return {'web_key': web, 'publisher_key': publisher}

    @staticmethod
    def check_assignments(state, entry):
        if any(identifier(p) not in state['projects'] for p in entry['projects']):
            raise Error('NOT_FOUND', 'Team project not found')
        allowed = set(state['projects']) if entry['role'] == 'admin' else set(entry['projects'])
        for member in state['members'].values():
            if member['id'] == entry['id'] or not member['enabled']:
                continue
            other = set(state['projects']) if member['role'] == 'admin' else set(member['projects'])
            if member['username'] == entry['username'] and allowed & other:
                raise Error('CONFLICT', 'Git user.name already identifies another member in this project')

    def assign(self, member_id, projects):
        def change(state):
            entry = state['members'][identifier(member_id)]
            entry['projects'] = list(dict.fromkeys(projects))
            self.check_assignments(state, entry)
            return {'member': member_id, 'projects': entry['projects']}
        return self.edit(change)

    def rotate(self, member_id, revoke=False):
        def change(state):
            entry = state['members'][identifier(member_id)]
            if revoke:
                entry['enabled'] = False
                entry.pop('web_hash', None)
                entry.pop('publisher_hash', None)
                return {'revoked': member_id}
            entry['enabled'] = True
            self.check_assignments(state, entry)
            return {'member': member_id, **self.issue(entry)}
        result = self.edit(change)
        if revoke:
            (self.root / 'issued' / (member_id + '.json')).unlink(missing_ok=True)
        return result

    def authenticate(self, token, *, publisher=False):
        if not token:
            raise Error('AUTH', 'Team key required')
        field = 'publisher_hash' if publisher else 'web_hash'
        digest = key_hash(token)
        for member in self.read()['members'].values():
            if member['enabled'] and hmac.compare_digest(member.get(field, ''), digest):
                return member
        raise Error('AUTH', 'Invalid or revoked Team key')

    def projects(self, member):
        return [{key: value for key, value in entry.items() if key != 'repository'}
                for entry in self.read()['projects'].values() if entry['enabled'] and
                (member['role'] == 'admin' or entry['id'] in member['projects'])]

    def project(self, member, project_id):
        identifier(project_id)
        entry = self.read()['projects'].get(project_id)
        if not entry or not entry['enabled'] or (member['role'] != 'admin' and project_id not in member['projects']):
            raise Error('FORBIDDEN', 'Project is not assigned to this member')
        return ServerProject(self, entry, member['username'])

    def public_members(self, member):
        if member['role'] != 'admin':
            raise Error('FORBIDDEN', 'Administrator required')
        return [{key: value for key, value in row.items() if not key.endswith('_hash')}
                for row in self.read()['members'].values()]

    def project_mutex(self, project_id):
        return lock(self.root / 'projects' / identifier(project_id) / 'project.lock')

    def save_keys(self, result):
        path = self.root / 'issued' / (identifier(result['member']) + '.json')
        atomic(path, result)
        return {'member': result['member'], 'issued_file': path.name}

    def import_records(self, project, member, body):
        """Explicit import; never overwrite different UUID contents."""
        from .core import validate, decode
        from .relations import verify
        if member['role'] != 'admin':
            raise Error('FORBIDDEN', 'Administrator required for store migration')
        if project.entry['storage'] != 'team':
            raise Error('CONFIG', 'Import requires a Team Store')
        raw = body.get('records')
        if not isinstance(raw, list):
            raise Error('INVALID', 'Expected work records')
        records = [validate(dict(row, storage='team', shared=True)) for row in raw]
        if len({row['id'] for row in records}) != len(records):
            raise Error('CONFLICT', 'Duplicate UUID in import')
        history = body.get('history', {})
        if not isinstance(history, dict) or set(history) - {row['id'] for row in records}:
            raise Error('INVALID', 'Invalid imported history')
        store = project.store()
        with self.project_mutex(project.entry['id']), lock(project.local / 'works.lock'):
            current = self.project(member, project.entry['id'])
            if current.entry['storage'] != 'team':
                raise Error('CONFIG', 'Project Work Store changed')
            existing = {row['id']: row for row in store.list()['works']}
            conflicts = [row['id'] for row in records if row['id'] in existing and existing[row['id']] != row]
            if conflicts:
                raise Error('CONFLICT', 'Different records exist: ' + ', '.join(conflicts))
            combined = {**existing, **{row['id']: row for row in records}}
            for row in records:
                verify(row, combined.values())
            archives = []
            for row in records:
                revisions = history.get(row['id'], [])
                if not isinstance(revisions, list):
                    raise Error('INVALID', 'Invalid revisions')
                for previous in revisions:
                    validate(previous)
                    if previous['id'] != row['id'] or not 0 < previous['revision'] < row['revision']:
                        raise Error('INVALID', 'Invalid archived revision')
                    path = store.history_directory(row['id']) / (str(previous['revision']) + '.yaml')
                    if path.exists() and decode(path.read_text()) != previous:
                        raise Error('CONFLICT', 'Archived revision differs')
                    archives.append((path, previous))
            if body.get('apply') is True:
                for path, previous in archives:
                    atomic(path, previous, as_yaml=True)
                # Safe retry after partial I/O failure: every successful UUID is identical on retry.
                for row in records:
                    if row['id'] not in existing:
                        atomic(store.path / (row['id'] + '.yaml'), row, as_yaml=True)
            return {'count': len(records), 'applied': body.get('apply') is True}

    def backup(self, project_id, destination, *, detach=False):
        """Export a consistent Team file store snapshot, including archived revisions."""
        from .core import digest
        project = self.project({'role': 'admin', 'username': 'backup'}, project_id)
        if project.entry['storage'] != 'team':
            raise Error('CONFIG', 'Git projects use repository backups')
        path = Path(destination).expanduser().resolve()
        if path.exists():
            raise Error('CONFLICT', 'Backup destination is already occupied')
        store = project.store()
        with self.project_mutex(project_id), lock(project.local / 'works.lock'):
            records = store.list()['works']
            history = {row['id']: store.history(row['id'], row['revision'])[1:] for row in records}
            document = {'schema_version': 1, 'id': project_id, 'records': records, 'history': history,
                        'context': project.overview()['context'], 'detached': False}
            atomic(path, dict(document, checksum=digest(document)))
            if detach:
                self.disconnect_project(project_id)
                document['detached'] = True
                atomic(path, dict(document, checksum=digest(document)))
        return {'project': project_id, 'count': len(records), 'backup': str(path)}

    def restore(self, project_id, source, *, apply=False):
        from .core import digest
        document = json.loads(Path(source).expanduser().read_text())
        checksum = document.pop('checksum', None)
        if document.get('schema_version') != 1 or checksum != digest(document):
            raise Error('CONFIG', 'Invalid backup checksum or schema')
        member = {'role': 'admin', 'username': 'restore'}
        project = self.project(member, project_id)
        if project.entry['storage'] != 'team':
            raise Error('CONFIG', 'Restore requires a Team Store')
        path = project.root / 'context.json'
        if document.get('context') and path.exists() and json.loads(path.read_text()) != document['context']:
            raise Error('CONFLICT', 'Context differs; original context retained')
        result = self.import_records(project, member, dict(document, apply=apply))
        if apply and document.get('context'):
            with self.project_mutex(project_id):
                if path.exists() and json.loads(path.read_text()) != document['context']:
                    raise Error('CONFLICT', 'Context differs; original context retained')
                atomic(path, document['context'])
        return result
