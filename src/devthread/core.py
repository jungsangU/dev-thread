"""Work contracts and isolated Git storage. Independently written for DevThread."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID
import hashlib
import getpass
import json
import os
import secrets
import subprocess
import time
import yaml

BRANCH = 'refs/heads/devthread/work'
LIMIT = 1024 * 1024

class Error(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(message)

class Loader(yaml.SafeLoader):
    pass

def pairs(loader, node):
    result = {}
    for key, value in node.value:
        key = loader.construct_object(key)
        if not isinstance(key, str) or key in result:
            raise Error('INVALID', 'Duplicate or non-string key')
        result[key] = loader.construct_object(value)
    return result
Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, pairs)

def decode(raw):
    if len(raw.encode()) > LIMIT:
        raise Error('INVALID', 'Input exceeds 1 MiB')
    try:
        value = yaml.load(raw, Loader=Loader)
    except (yaml.YAMLError, RecursionError) as exc:
        raise Error('INVALID', 'Invalid YAML/JSON') from exc
    if not isinstance(value, dict):
        raise Error('INVALID', 'An object is required')
    return value

def now():
    return datetime.now(timezone.utc).isoformat()

def uuid7():
    return str(UUID(int=(time.time_ns() // 1_000_000 << 80) | (7 << 76) |
                    (secrets.randbits(12) << 64) | (2 << 62) | secrets.randbits(62)))

def identifier(value):
    try:
        parsed = UUID(value)
        if str(parsed) != value or parsed.version != 7:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise Error('INVALID', 'Canonical UUIDv7 required')
    return value

def text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise Error('INVALID', name + ' must be nonempty text')
    return value

def dump(value):
    return yaml.safe_dump(value, allow_unicode=True, sort_keys=False)

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()

def atomic(path, value, *, as_yaml=False, raw=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.' + secrets.token_hex(6))
    try:
        with temp.open('x') as stream:
            os.chmod(temp, 0o600)
            if raw:
                stream.write(value)
            elif as_yaml:
                stream.write(dump(value))
            else:
                json.dump(value, stream, ensure_ascii=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)

@contextmanager
def lock(path):
    import sys
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == 'win32':
        import msvcrt
        with path.open('a+b') as stream:
            stream.seek(0, os.SEEK_END)
            if stream.tell() == 0:
                stream.write(b'\0')
                stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        with path.open('a') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

def git(cwd, *args, input=None, check=True, env=None):
    try:
        result = subprocess.run(['git', '-C', str(cwd), *args], input=input,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=30, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Error('GIT_UNAVAILABLE', 'Git unavailable or timed out') from exc
    if check and result.returncode:
        # Credentials/remote paths can occur in Git stderr; never return it as shared data.
        raise Error('GIT_FAILED', 'Git operation failed: ' + args[0])
    return result

def validate(work):
    identifier(work.get('id'))
    if work.get('schema_version') != 1 or type(work.get('revision')) is not int or work['revision'] < 1:
        raise Error('INVALID', 'Unsupported schema or revision')
    for name in ('title', 'created_by', 'created_at'):
        text(work.get(name), name)
    requirements = work.get('requirements', {})
    if not isinstance(requirements, dict):
        raise Error('INVALID', 'requirements must be an object')
    text(requirements.get('purpose'), 'purpose')
    for field in ('items', 'acceptance'):
        values = requirements.get(field)
        if not isinstance(values, list) or not values:
            raise Error('INVALID', field + ' must be a nonempty list')
        for value in values:
            text(value, field)
    if work.get('status') not in ('pending', 'in_progress', 'suspended', 'completed', 'cancelled'):
        raise Error('INVALID', 'Unknown work state')
    if work['status'] in ('in_progress', 'suspended', 'completed'):
        text(work.get('ownership', {}).get('owner'), 'owner')
    return work

class Project:
    def __init__(self, root):
        probe = git(root, 'rev-parse', '--show-toplevel', check=False)
        self.has_git = probe.returncode == 0
        self.root = Path(probe.stdout.decode().strip() if self.has_git else root).resolve()
        if not self.root.is_dir() or (not self.has_git and (self.root / '.git').exists()):
            raise Error('PROJECT', 'Project directory or Git metadata is invalid')
        if (self.root / '.devthread').is_symlink():
            raise Error('PATH', 'Symlink management directory is not supported')
        self.local = self.root / '.devthread/local'
        if self.local.is_symlink():
            raise Error('PATH', 'Symlink local storage is not supported')
        if self.has_git:
            common = Path(git(self.root, 'rev-parse', '--git-common-dir').stdout.decode().strip())
            self.runtime = (self.root / common).resolve() / 'devthread'
        else:
            self.runtime = self.local / 'runtime'
        self.runtime.mkdir(parents=True, exist_ok=True)
        if not self.has_git:
            self.prepare_local()
        self.config_path = self.root / '.devthread/config.yaml'

    def prepare_local(self):
        self.local.mkdir(parents=True, exist_ok=True)
        ignore = self.local / '.gitignore'
        if not ignore.exists():
            ignore.write_text('*\n')

    def remote_url(self, name):
        if not self.has_git:
            return None
        result = git(self.root, 'remote', 'get-url', name, check=False)
        return result.stdout.decode().strip() if result.returncode == 0 else None

    def storage_mode(self, config):
        selected = config.get('work_storage')
        if selected not in (None, 'local', 'git', 'team'):
            raise Error('CONFIG', 'Unknown work storage')
        if selected:
            return selected
        if config.get('share_work') is True and (self.remote_url(config.get('remote', 'origin')) or (self.runtime / 'store.git').exists()):
            return 'git'
        return 'local'

    def config(self):
        if not self.config_path.is_file():
            raise Error('NOT_INITIALIZED', 'Run devthread init first')
        value = decode(self.config_path.read_text())
        if value.get('schema_version') != 1:
            raise Error('CONFIG', 'Unsupported config schema')
        return value

    def owner(self, *, local=False):
        if self.config_path.is_file():
            config = self.config()
            if self.storage_mode(config) == 'team':
                return text(config.get('team_username'), 'Team Git Username')
        name = git(self.root, 'config', 'user.name', check=False).stdout.decode().strip()
        if name:
            return name
        config = self.config() if self.config_path.is_file() else {'share_work': True, 'remote': 'origin'}
        if local or self.storage_mode(config) == 'local':
            return text(getpass.getuser(), 'local OS username')
        raise Error('OWNER', 'Shared work requires git user.name')

    def store(self):
        config = self.config()
        mode = self.storage_mode(config)
        if mode == 'team':
            from .team_store import RemoteStore
            return RemoteStore(self, config)
        if mode == 'local':
            self.prepare_local()
            if config.get('work_storage') is None:
                with lock(self.local / 'storage.lock'):
                    fresh = self.config()
                    if fresh.get('work_storage') is None:
                        fresh['work_storage'] = 'local'
                        atomic(self.config_path, fresh, as_yaml=True)
                    elif fresh['work_storage'] != 'local':
                        raise Error('CONFLICT', 'Work storage changed; retry after reviewing config')
            return LocalStore(self)
        if config.get('share_work') is not True:
            raise Error('CONFIG', 'Work sharing is not authorized')
        if (self.local / 'works').is_dir() and any((self.local / 'works').glob('*.yaml')):
            archived = LocalStore(self).list()['works']
            if config.get('migrated_local_digest') != digest(archived):
                raise Error('LOCAL_RECORDS', 'Local records must be migrated before switching to shared storage')
        return self.git_store(config['remote'])

    def git_store(self, remote_name):
        remote = self.remote_url(remote_name)
        if not remote:
            raise Error('REMOTE', 'A configured remote is required for Managed Development')
        if not (':' in remote or remote.startswith('/')):
            remote = str((self.root / remote).resolve())
        path = self.runtime / 'store.git'
        if not path.exists():
            git(self.root, 'init', '--bare', str(path))
        return Store(self, path, remote)

class LocalStore:
    """Durable per-project records; uses the same state, revision and quality contracts."""
    remote = None
    storage, shared = 'local', False

    def __init__(self, project):
        self.project = project
        self.path = project.local / 'works'
        if self.path.is_symlink():
            raise Error('PATH', 'Symlink work storage is not supported')
        self.path.mkdir(parents=True, exist_ok=True)

    def sync(self):
        return 'local'

    def read(self, tip, work_id):
        identifier(work_id)
        path = self.path / (work_id + '.yaml')
        if not path.exists():
            raise Error('NOT_FOUND', 'Work not found')
        if path.is_symlink():
            raise Error('PATH', 'Symlink work record is not supported')
        return validate(decode(path.read_text()))

    def list(self, cached=False):
        return {'storage': self.storage, 'shared': self.shared, 'cached': False, 'tip': self.storage,
                'works': [self.read('local', path.stem) for path in sorted(self.path.glob('*.yaml'))]}

    def mutate(self, work_id, expected, update):
        identifier(work_id)
        with lock(self.project.local / 'works.lock'):
            if (self.project.local / 'migration-pending.json').exists():
                raise Error('MIGRATION_PENDING', 'Recheck or resume the migration before changing local work')
            if self.project.storage_mode(self.project.config()) != self.storage:
                raise Error('CONFLICT', 'Work storage changed; retry the command')
            path = self.path / (work_id + '.yaml')
            if path.is_symlink():
                raise Error('PATH', 'Symlink work record is not supported')
            if expected is None:
                if path.exists():
                    raise Error('CONFLICT', 'Work ID exists')
                old = None
            else:
                old = self.read('local', work_id)
                if old['revision'] != expected:
                    raise Error('CONFLICT', 'Work revision changed; review latest work')
            new = update(json.loads(json.dumps(old)))
            new.update(revision=1 if expected is None else expected + 1, storage=self.storage, shared=self.shared,
                       last_operation=uuid7())
            validate(new)
            from .relations import verify
            verify(new, self.list()['works'])
            if old is not None:
                revision_file = self.history_directory(work_id) / f"{old['revision']}.yaml"
                atomic(revision_file, old, as_yaml=True)
            atomic(path, new, as_yaml=True)
            return new

    def history_directory(self, work_id):
        directory = self.project.local / 'history' / identifier(work_id)
        if directory.is_symlink() or directory.parent.is_symlink():
            raise Error('PATH', 'Symlink work history is not supported')
        return directory

    def history(self, work_id, limit):
        head = self.read('local', work_id)
        directory = self.history_directory(work_id)
        previous = sorted((path for path in directory.glob('*.yaml') if path.stem.isdecimal() and not path.is_symlink()),
                          key=lambda path: int(path.stem), reverse=True)
        return [head] + [validate(decode(path.read_text())) for path in previous[:limit - 1]]

    def resolve(self, work_id):
        self.read('local', work_id)
        return {'state': 'local_saved', 'shared': False, 'id': work_id}

class Store:
    def __init__(self, project, path, remote):
        self.project, self.path, self.remote = project, path, remote

    def command(self, *args, **kwargs):
        return git(self.path, *args, **kwargs)

    def sync(self):
        with lock(self.project.runtime / 'fetch.lock'):
            return self._sync()

    def _sync(self):
        result = self.command('ls-remote', '--exit-code', self.remote, BRANCH, check=False)
        if result.returncode == 2:
            if self.command('rev-parse', '--verify', 'refs/devthread/remote', check=False).returncode == 0:
                raise Error('HISTORY_CHANGED', 'Shared work branch was deleted')
            return None
        if result.returncode:
            raise Error('OFFLINE', 'Cannot sync shared work branch')
        previous = self.command('rev-parse', '--verify', 'refs/devthread/remote', check=False)
        try:
            self.command('fetch', '--no-tags', self.remote, BRANCH + ':refs/devthread/incoming')
        except Error as exc:
            raise Error('OFFLINE', 'Cannot fetch shared work branch') from exc
        tip = self.command('rev-parse', 'refs/devthread/incoming').stdout.decode().strip()
        if previous.returncode == 0 and self.command('merge-base', '--is-ancestor', previous.stdout.decode().strip(), tip, check=False).returncode:
            raise Error('HISTORY_CHANGED', 'Shared work history was rewritten')
        self.command('update-ref', 'refs/devthread/remote', tip)
        atomic(self.project.runtime / 'last-sync.json', {'tip': tip, 'at': now()})
        return tip

    def read(self, tip, work_id):
        identifier(work_id)
        if not tip:
            raise Error('NOT_FOUND', 'Work not found')
        result = self.command('show', tip + ':works/' + work_id + '.yaml', check=False)
        if result.returncode:
            raise Error('NOT_FOUND', 'Work not found')
        return validate(decode(result.stdout.decode()))

    def list(self, cached=False):
        if cached:
            result = self.command('rev-parse', '--verify', 'refs/devthread/remote', check=False)
            tip = result.stdout.decode().strip() if result.returncode == 0 else None
        else:
            tip = self.sync()
        if not tip:
            return {'cached': cached, 'tip': tip, 'works': []}
        paths = self.command('ls-tree', '-r', '--name-only', tip).stdout.decode().splitlines()
        works = [self.read(tip, Path(p).stem) for p in paths if p.startswith('works/') and p.endswith('.yaml')]
        return {'cached': cached, 'tip': tip, 'works': works}

    def work_commit(self, tip, records, message, operation, *, metadata=None):
        environment = os.environ.copy()
        index = self.project.runtime / ('index-' + operation)
        environment['GIT_INDEX_FILE'] = str(index)
        try:
            self.command('read-tree', tip if tip else '--empty', env=environment)
            for work_id, record in records.items():
                blob = self.command('hash-object', '-w', '--stdin',
                                    input=dump(record).encode()).stdout.decode().strip()
                self.command('update-index', '--add', '--cacheinfo', '100644', blob,
                             'works/' + work_id + '.yaml', env=environment)
            for name, value in (metadata or {}).items():
                blob = self.command('hash-object', '-w', '--stdin', input=dump(value).encode()).stdout.decode().strip()
                self.command('update-index', '--add', '--cacheinfo', '100644', blob, name, env=environment)
            tree = self.command('write-tree', env=environment).stdout.decode().strip()
            email = git(self.project.root, 'config', 'user.email', check=False).stdout.decode().strip() or 'devthread@localhost'
            args = ['-c', 'user.name=' + self.project.owner(), '-c', 'user.email=' + email, 'commit-tree', tree]
            if tip:
                args += ['-p', tip]
            return self.command(*args, input=(message + '\n').encode()).stdout.decode().strip()
        finally:
            index.unlink(missing_ok=True)

    def authority(self, tip):
        result = self.command('show', tip + ':authority.yaml', check=False) if tip else None
        return decode(result.stdout.decode()) if result is not None and result.returncode == 0 else None

    def require_writable(self, tip):
        authority = self.authority(tip)
        if authority and authority.get('storage') != 'git':
            raise Error('MIGRATION_PENDING', 'Git Work Store moved; reconnect to the official store')

    def mutate(self, work_id, expected, update):
        identifier(work_id)
        with lock(self.project.runtime / 'store.lock'):
            journal_path = self.project.runtime / 'operations' / (work_id + '.json')
            if journal_path.exists():
                journal = json.loads(journal_path.read_text())
                if journal.get('state') == 'unresolved':
                    raise Error('UNRESOLVED', 'Resolve the prior push before another mutation')
            for _ in range(4):
                tip = self.sync()
                self.require_writable(tip)
                old = self.read(tip, work_id) if expected is not None else None
                if old is not None and old['revision'] != expected:
                    raise Error('CONFLICT', 'Work revision changed; review latest work')
                if old is None and tip:
                    probe = self.command('cat-file', '-e', tip + ':works/' + work_id + '.yaml', check=False)
                    if probe.returncode == 0:
                        raise Error('CONFLICT', 'Work ID exists')
                new = update(json.loads(json.dumps(old)))
                new['revision'] = expected + 1 if expected is not None else 1
                validate(new)
                if 'relations' in new:
                    from .relations import verify
                    paths = self.command('ls-tree', '-r', '--name-only', tip).stdout.decode().splitlines() if tip else []
                    verify(new, [self.read(tip, Path(path).stem) for path in paths
                                 if path.startswith('works/') and path.endswith('.yaml')])
                op = uuid7()
                new['last_operation'] = op
                commit = self.work_commit(tip, {work_id: new}, 'DevThread work ' + op, op)
                atomic(journal_path, {'state': 'unresolved', 'commit': commit, 'work': new, 'base': tip})
                pushed = self.command('push', self.remote, commit + ':' + BRANCH, check=False)
                try:
                    latest = self.sync()
                    if latest and self.command('merge-base', '--is-ancestor', commit, latest, check=False).returncode == 0:
                        atomic(journal_path, {'state': 'accepted', 'commit': commit})
                        return new
                except Error:
                    raise Error('UNRESOLVED', 'Push outcome unknown; use work resolve')
                if pushed.returncode == 0:
                    raise Error('UNRESOLVED', 'Push acknowledgement could not be confirmed')
                atomic(journal_path, {'state': 'rejected', 'commit': commit})
            raise Error('CONFLICT', 'Concurrent updates; retry after reviewing shared work')

    def history(self, work_id, limit):
        tip = self.sync()
        self.read(tip, work_id)
        refs = self.command('log', '--format=%H', '-n', str(limit), tip, '--',
                            'works/' + work_id + '.yaml').stdout.decode().splitlines()
        history = [dict(self.read(ref, work_id), work_ref=ref) for ref in refs]
        if len(history) < limit:
            archived = self.command('ls-tree', '--name-only', tip + ':history/' + work_id, check=False)
            names = sorted((name for name in archived.stdout.decode().splitlines() if name.endswith('.yaml') and name[:-5].isdecimal()), key=lambda name: int(name[:-5]), reverse=True)
            for name in names:
                if len(history) >= limit:
                    break
                previous = validate(decode(self.command('show', tip + ':history/' + work_id + '/' + name).stdout.decode()))
                if previous['revision'] < history[-1]['revision']:
                    history.append(previous)
        if self.project.config().get('migrated_local_digest') and len(history) < limit:
            archive = LocalStore(self.project).history_directory(work_id)
            older = sorted((path for path in archive.glob('*.yaml') if path.stem.isdecimal() and not path.is_symlink()),
                           key=lambda path: int(path.stem), reverse=True)
            for path in older:
                if len(history) >= limit:
                    break
                revision = validate(decode(path.read_text()))
                if revision['revision'] < history[-1]['revision']:
                    history.append(dict(revision, archived_local=True))
        return history

    def resolve(self, work_id):
        identifier(work_id)
        with lock(self.project.runtime / 'store.lock'):
            path = self.project.runtime / 'operations' / (work_id + '.json')
            if not path.exists():
                raise Error('NOT_FOUND', 'No pending operation')
            journal = json.loads(path.read_text())
            if journal['state'] != 'unresolved':
                return journal
            tip = self.sync()
            accepted = tip and self.command('merge-base', '--is-ancestor', journal['commit'], tip, check=False).returncode == 0
            journal['state'] = 'accepted' if accepted else 'not_observed'
            atomic(path, journal)
            return journal

def snapshot(project):
    if project.has_git:
        names = git(project.root, 'ls-files', '-z', '--cached', '--others', '--exclude-standard').stdout.split(b'\0')
    else:
        names = []
        for directory, folders, files in os.walk(project.root, followlinks=False):
            base = Path(directory)
            names.extend(os.fsencode(str((base / name).relative_to(project.root))) for name in folders
                         if (base / name).is_symlink() and base / name != project.local)
            folders[:] = [name for name in folders if name not in ('.git', '.venv', 'node_modules', '__pycache__')
                          and base / name != project.local]
            names.extend(os.fsencode(str((base / name).relative_to(project.root))) for name in files)
    rows = []
    for name in sorted(set(names)):
        if not name:
            continue
        relative = os.fsdecode(name)
        if relative == '.devthread/local' or relative.startswith('.devthread/local/'):
            continue
        path = project.root / relative
        if path.is_symlink():
            value = ['symlink', os.readlink(path)]
        elif path.is_file():
            value = ['file', path.stat().st_mode & 0o777, hashlib.sha256(path.read_bytes()).hexdigest()]
        elif not path.exists():
            value = ['deleted']
        else:
            raise Error('UNKNOWN_INPUT', 'Submodule/directory input needs separate validation')
        rows.append([relative, value])
    head = git(project.root, 'rev-parse', '--verify', 'HEAD', check=False).stdout.decode().strip() if project.has_git else ''
    return digest({'files': rows, 'head': head})

def owned(project, work, session=None):
    if work.get('ownership', {}).get('owner') != project.owner():
        raise Error('OWNER', 'Work belongs to another Git Username')
    if session is not None and work.get('execution', {}).get('session') != session:
        raise Error('SESSION', 'Work belongs to another execution session')

def add(project, payload):
    work_id = uuid7()
    def update(_):
        result = {'schema_version': 1, 'id': work_id, 'title': payload.get('title'),
                  'created_by': project.owner(), 'created_at': now(), 'requirements': payload.get('requirements'), 'status': 'pending'}
        if 'scope' in payload:
            result['scope'] = payload['scope']
        if 'relations' in payload:
            from .relations import parse
            result['relations'] = parse(payload['relations'])
        return result
    return project.store().mutate(work_id, None, update)

def transition(project, work_id, revision, action, payload, *, queue_offline=True):
    def update(work):
        state = work['status']
        if action == 'claim':
            if state != 'pending':
                raise Error('STATE', 'Only pending work may be claimed')
            work['ownership'] = {'owner': project.owner(), 'claimed_at': now()}
            work['execution'] = {'id': uuid7(), 'session': text(payload.get('session'), 'session'), 'active': True,
                                 'initial_snapshot': snapshot(project),
                                 'base_commit': git(project.root, 'rev-parse', '--verify', 'HEAD', check=False).stdout.decode().strip() or None,
                                 'branch': git(project.root, 'branch', '--show-current', check=False).stdout.decode().strip() or ('DETACHED' if project.has_git else 'LOCAL')}
            work['status'] = 'in_progress'
        elif action == 'resume':
            owned(project, work)
            if state not in ('in_progress', 'suspended'):
                raise Error('STATE', 'Work is not resumable')
            if work.get('execution', {}).get('active') and payload.get('previous_stopped') is not True:
                raise Error('SESSION', 'Confirm prior execution has stopped before resuming')
            work['execution'] = {'id': uuid7(), 'session': text(payload.get('session'), 'session'), 'active': True,
                                 'initial_snapshot': work.get('execution', {}).get('initial_snapshot'),
                                 'base_commit': work.get('execution', {}).get('base_commit')}
            work['status'] = 'in_progress'
        elif action == 'suspend':
            owned(project, work, text(payload.get('session'), 'session'))
            if state != 'in_progress':
                raise Error('STATE', 'Work is not in progress')
            work['status'] = 'suspended'
            work['reason'] = text(payload.get('reason'), 'reason')
            work['execution']['active'] = False
        elif action == 'complete':
            owned(project, work, text(payload.get('session'), 'session'))
            if state != 'in_progress':
                raise Error('STATE', 'Work is not in progress')
            result_path = project.runtime / 'quality' / (work_id + '.json')
            if not result_path.is_file():
                raise Error('QUALITY', 'Required checks have not run')
            result = json.loads(result_path.read_text())
            if result['exit_code'] != 0 or result['before'] != result['after'] or result['after'] != snapshot(project):
                raise Error('QUALITY', 'Failed or stale verification')
            if result['execution'] != work['execution']['id'] or result['requirements'] != digest(work['requirements']):
                raise Error('QUALITY', 'Execution or requirements changed after verification')
            if result['definition'] != digest(project.config().get('checks')):
                raise Error('QUALITY', 'Required check definitions changed')
            evidence = payload.get('acceptance_evidence')
            if not isinstance(evidence, list) or len(evidence) != len(work['requirements']['acceptance']):
                raise Error('QUALITY', 'Evidence for every acceptance criterion is required')
            for value in evidence:
                text(value, 'acceptance evidence')
            work['status'] = 'completed'
            work.pop('needs_review', None)
            work['execution']['active'] = False
            work['result'] = {'summary': text(payload.get('summary'), 'summary'), 'verification': result,
                              'acceptance_evidence': evidence, 'code_published': False, 'integrated': False}
        elif action in ('return', 'handoff'):
            owned(project, work)
            if state not in ('in_progress', 'suspended') or payload.get('previous_stopped') is not True:
                raise Error('STATE', 'Stop the execution before returning or handing off')
            if action == 'return' and payload.get('no_code') is True:
                if work['execution'].get('initial_snapshot') != snapshot(project):
                    raise Error('UNSHARED_CODE', 'Checkout changed since claim; publish implementation first')
                work['execution']['active'] = False
                work.pop('ownership', None)
                work['status'] = 'pending'
                return work
            if project.storage_mode(project.config()) == 'team':
                if payload.get('code_delivered') is not True:
                    raise Error('UNSHARED_CODE', 'Confirm how code is delivered outside DevThread')
                work['execution']['active'] = False
                info = {'storage': 'team', 'remaining': text(payload.get('remaining'), 'remaining requirements'),
                        'delivery': text(payload.get('delivery'), 'code delivery reference')}
                if action == 'handoff':
                    work['handoff'] = dict(info, to=text(payload.get('to'), 'recipient Git Username'))
                    work['status'] = 'suspended'
                else:
                    work['previous_implementation'] = info
                    work.pop('ownership', None)
                    work['status'] = 'pending'
                return work
            if isinstance(project.store(), LocalStore):
                if action == 'handoff':
                    raise Error('LOCAL_ONLY', 'Cross-developer handoff requires shared Git storage')
                work['previous_implementation'] = {'storage': 'local', 'snapshot': snapshot(project),
                                                    'remaining': text(payload.get('remaining'), 'remaining requirements')}
                work['execution']['active'] = False
                work.pop('ownership', None)
                work['status'] = 'pending'
                return work
            clean = not git(project.root, 'status', '--porcelain').stdout.strip()
            if not clean:
                raise Error('UNSHARED_CODE', 'Uncommitted files must be preserved and shared by the user first')
            commit = text(payload.get('commit'), 'published commit')
            ref = text(payload.get('ref'), 'published ref')
            if not ref.startswith('refs/heads/'):
                raise Error('INVALID', 'Full published branch ref required')
            remote = project.store().remote
            observed = git(project.root, 'ls-remote', remote, ref).stdout.decode().split()
            if not observed or observed[0] != commit or git(project.root, 'rev-parse', 'HEAD').stdout.decode().strip() != commit:
                raise Error('UNSHARED_CODE', 'Local HEAD and remote branch must match the published commit')
            info = {'commit': commit, 'ref': ref, 'remaining': text(payload.get('remaining'), 'remaining requirements')}
            work['execution']['active'] = False
            if action == 'handoff':
                info['to'] = text(payload.get('to'), 'recipient Git Username')
                work['handoff'] = info
                work['status'] = 'suspended'
            else:
                work['previous_implementation'] = info
                work.pop('ownership', None)
                work['status'] = 'pending'
        elif action == 'accept':
            info = work.get('handoff', {})
            if state != 'suspended' or info.get('to') != project.owner():
                raise Error('OWNER', 'No handoff addressed to this Git Username')
            if info.get('storage') == 'team':
                if payload.get('code_delivered') is not True:
                    raise Error('UNSHARED_CODE', 'Confirm delivery of the implementation')
            else:
                if git(project.root, 'status', '--porcelain').stdout.strip():
                    raise Error('UNSHARED_CODE', 'Use a clean checkout of the handoff commit')
                if git(project.root, 'rev-parse', 'HEAD').stdout.decode().strip() != info['commit']:
                    raise Error('UNSHARED_CODE', 'Check out the published handoff commit first')
            work['ownership'] = {'owner': project.owner(), 'claimed_at': now()}
            work['execution'] = {'id': uuid7(), 'session': text(payload.get('session'), 'session'), 'active': True,
                                 'base_commit': work.get('execution', {}).get('base_commit')}
            work['status'] = 'in_progress'
            work['accepted_handoff'] = work.pop('handoff')
        elif action == 'cancel':
            if state in ('completed', 'cancelled'):
                raise Error('STATE', 'Terminal work is immutable')
            if state != 'pending':
                owned(project, work)
                if payload.get('previous_stopped') is not True:
                    raise Error('SESSION', 'Stop prior execution before cancellation')
                work['execution']['active'] = False
            work['reason'] = text(payload.get('reason'), 'reason')
            work['status'] = 'cancelled'
        elif action == 'edit':
            if state in ('completed', 'cancelled'):
                raise Error('STATE', 'Terminal work is immutable')
            if state != 'pending':
                owned(project, work)
            for key in ('title', 'requirements', 'scope', 'relations'):
                if key in payload:
                    work[key] = payload[key]
            work['needs_review'] = state != 'pending'
        else:
            raise Error('INVALID', 'Unknown transition')
        return work
    store = project.store()
    try:
        return store.mutate(work_id, revision, update)
    except Error as exc:
        if exc.code not in ('OFFLINE', 'UNRESOLVED') or action != 'complete' or not queue_offline:
            raise
        tip = store.list(cached=True).get('works') if getattr(store, 'storage', None) == 'team' else store.command('rev-parse', '--verify', 'refs/devthread/remote').stdout.decode().strip()
        cached = store.read(tip, work_id)
        if cached['revision'] != revision:
            raise Error('CONFLICT', 'Cached revision differs')
        update(cached)
        atomic(project.runtime / 'outbox' / (work_id + '.json'), {'revision': revision, 'payload': payload})
        return {'shared': False, 'queued': True, 'id': work_id, 'status': 'completion_pending_sync'}

def quality(project, work_id, session):
    store = project.store()
    try:
        work = store.read(store.sync(), work_id)
    except Error as exc:
        if exc.code != 'OFFLINE':
            raise
        tip = store.list(cached=True).get('works') if getattr(store, 'storage', None) == 'team' else store.command('rev-parse', 'refs/devthread/remote').stdout.decode().strip()
        work = store.read(tip, work_id)
    owned(project, work, session)
    if work['status'] != 'in_progress':
        raise Error('STATE', 'Work must be in progress')
    checks = project.config().get('checks')
    result = run_checks(project, checks, work_id)
    result.update(execution=work['execution']['id'], requirements=digest(work['requirements']))
    atomic(project.runtime / 'quality' / (work_id + '.json'), result)
    return result


def run_checks(project, checks, log_name):
    if not isinstance(checks, list) or not checks:
        raise Error('QUALITY', 'Configure at least one required check in .devthread/config.yaml')
    if any(not isinstance(argv, list) or not argv or any(not isinstance(x, str) for x in argv) for argv in checks):
        raise Error('CONFIG', 'Each check must be an argv list')
    clean, commit = git_source(project)
    before = snapshot(project)
    results = []
    for index, argv in enumerate(checks):
        try:
            run = subprocess.run(argv, cwd=project.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
            code, stdout, stderr = run.returncode, run.stdout, run.stderr
        except (OSError, subprocess.TimeoutExpired):
            code, stdout, stderr = -1, b'', b'Check unavailable or timed out'
        folder = project.runtime / 'quality'
        folder.mkdir(parents=True, exist_ok=True)
        for name, data in [('stdout', stdout), ('stderr', stderr)]:
            path = folder / (log_name + '-' + str(index) + '.' + name)
            path.write_bytes(data)
            os.chmod(path, 0o600)
        # Shared record deliberately excludes stdout, stderr, argv and absolute paths.
        results.append({'check': index, 'definition': digest(argv), 'exit_code': code})
    after = snapshot(project)
    return {'at': now(), 'checks': results, 'exit_code': 0 if all(r['exit_code'] == 0 for r in results) else 1,
            'before': before, 'after': after, 'source_commit': commit if clean and before == after else None,
            'definition': digest(checks), 'source': 'core_execution'}


def git_source(project):
    if not project.has_git:
        return False, None
    head = git(project.root, 'rev-parse', '--verify', 'HEAD', check=False)
    status = git(project.root, '--no-optional-locks', 'status', '--porcelain', '--untracked-files=normal', check=False)
    return head.returncode == 0 and status.returncode == 0 and not status.stdout, head.stdout.decode().strip() or None
