"""Explicit local-to-Git cutover with a single fast-forward batch and durable backup."""
import json

from .core import BRANCH, Error, LocalStore, atomic, digest, git, lock, uuid7


def migrate(project, remote, *, apply=False):
    project.prepare_local()
    with lock(project.local / 'works.lock'):
        config = project.config()
        if project.storage_mode(config) != 'local':
            raise Error('CONFIG', 'This project already uses shared work storage')
        remote = remote or config.get('remote', 'origin')
        if not git(project.root, 'config', 'user.name', check=False).stdout.strip():
            raise Error('OWNER', 'Set git user.name before switching to shared work')
        local = LocalStore(project).list()['works']
        source_digest = digest(local)
        journal = project.local / 'migration-pending.json'
        pending = json.loads(journal.read_text()) if journal.exists() else None
        if pending and (pending['remote'] != remote or pending['source_digest'] != source_digest):
            raise Error('MIGRATION_PENDING', 'Resolve the original migration before changing its source or remote')
        store = project.git_store(remote)
        with lock(project.runtime / 'store.lock'):
            tip = store.sync()
            store.require_writable(tip)
            # Network recovery can prove that a proposed push did not take effect.
            if pending and (not tip or store.command('merge-base', '--is-ancestor',
                                                     pending['commit'], tip, check=False).returncode):
                journal.unlink()
            additions, identical, conflicts = {}, [], []
            archives = {}
            from .core import decode
            for record in local:
                for old in LocalStore(project).history(record['id'], record['revision'])[1:]:
                    path = 'history/' + record['id'] + '/' + str(old['revision']) + '.yaml'
                    previous = store.command('show', tip + ':' + path, check=False) if tip else None
                    if previous is not None and previous.returncode == 0:
                        if decode(previous.stdout.decode()) != old:
                            raise Error('CONFLICT', 'Remote archived revision differs: ' + path)
                    else:
                        archives[path] = old
            existing_ids = set()
            if tip:
                entries = store.command('ls-tree', '--name-only', tip + ':works', check=False)
                existing_ids = set(entries.stdout.decode().splitlines())
            for record in local:
                work_id = record['id']
                # Only backend metadata changes. Keep identity, revision, status, owner and results.
                migrated = {key: value for key, value in record.items() if key not in ('storage', 'shared')}
                filename = work_id + '.yaml'
                if filename not in existing_ids:
                    additions[work_id] = migrated
                elif store.read(tip, work_id) == migrated:
                    identical.append(work_id)
                else:
                    conflicts.append(work_id)
            result = {'remote': remote, 'source_count': len(local), 'additions': sorted(additions),
                      'already_present': identical, 'conflicts': conflicts, 'applied': False}
            if not apply:
                return result
            if conflicts:
                raise Error('CONFLICT', 'Remote Work Records differ for UUIDs: ' + ', '.join(conflicts))
            if additions or archives:
                operation = uuid7()
                commit = store.work_commit(tip, additions, 'DevThread local migration ' + operation, operation, metadata=archives)
                atomic(journal, {'remote': remote, 'source_digest': source_digest, 'commit': commit})
                store.command('push', store.remote, commit + ':' + BRANCH, check=False)
                latest = store.sync()
                if not latest or store.command('merge-base', '--is-ancestor', commit, latest, check=False).returncode:
                    journal.unlink(missing_ok=True)
                    raise Error('MIGRATION_PUSH', 'Migration push not confirmed; local data retained. Retry the preview.')
            else:
                latest = tip
            # Recheck exact content before cutover. A lost response is safe to retry.
            for record in local:
                work_id = record['id']
                expected = {key: value for key, value in record.items() if key not in ('storage', 'shared')}
                if store.read(latest, work_id) != expected:
                    raise Error('CONFLICT', 'Remote work changed during migration: ' + work_id)
            config.update(work_storage='git', share_work=True, remote=remote, migrated_local_digest=source_digest)
            atomic(project.config_path, config, as_yaml=True)
            journal.unlink(missing_ok=True)
            return dict(result, applied=True, tip=latest)


def migrate_local(project, *, backup=None, apply=False):
    """Stop a shared authority before switching a single selected project to local storage."""
    from pathlib import Path
    from .core import decode, validate
    from .team_migration import canonical
    from .relations import verify
    project.prepare_local()
    with lock(project.local / 'works.lock'):
        config = project.config()
        mode = project.storage_mode(config)
        if mode == 'local':
            raise Error('CONFIG', 'Project already uses local storage')
        local = LocalStore(project)
        git_store = None
        if mode == 'team':
            if not backup:
                raise Error('CONFIG', 'Use the administrator detached Team backup')
            document = json.loads(Path(backup).expanduser().read_text())
            checksum = document.pop('checksum', None)
            if checksum != digest(document) or document.get('schema_version') != 1 or document.get('detached') is not True or document.get('id') != config.get('team_project'):
                raise Error('CONFIG', 'A verified detached-project backup is required')
            rows = document['records']
            history = document['history']
        else:
            git_store = project.store()
            tip = git_store.sync()
            authority = git_store.authority(tip)
            if authority and authority.get('storage') not in ('git', 'local'):
                raise Error('CONFIG', 'Git already moved to a different authority')
            if authority and authority.get('storage') == 'local' and authority.get('migration') != config.get('local_migration_id'):
                raise Error('CONFLICT', 'Git was detached by another project')
            rows = git_store.list(cached=True)['works']
            history = {row['id']: git_store.history(row['id'], row['revision'])[1:] for row in rows}
        rows = [canonical(validate(row)) for row in rows]
        source = {row['id']: row for row in rows}
        for row in rows:
            verify(row, rows)
        for row in local.list()['works']:
            original = canonical(row)
            if original != source.get(row['id']) and not any(canonical(old) == original for old in history.get(row['id'], [])):
                raise Error('CONFLICT', 'Local record differs: ' + row['id'])
        for work_id, revisions in history.items():
            for old in revisions:
                validate(old)
                path = local.history_directory(work_id) / (str(old['revision']) + '.yaml')
                if path.exists() and canonical(decode(path.read_text())) != canonical(old):
                    raise Error('CONFLICT', 'Local revision differs')
        result = {'storage': 'local', 'count': len(rows), 'applied': False}
        if not apply:
            return result
        if git_store:
            migration = config.get('local_migration_id') or uuid7()
            config['local_migration_id'] = migration
            atomic(project.config_path, config, as_yaml=True)
            with lock(project.runtime / 'store.lock'):
                if git_store.sync() != tip:
                    raise Error('CONFLICT', 'Git Work Store changed; preview again')
                marker = {'storage': 'local', 'migration': migration, 'project': config.get('team_project')}
                operation = uuid7()
                commit = git_store.work_commit(tip, {}, 'DevThread local cutover ' + operation, operation,
                                               metadata={'authority.yaml': marker})
                git_store.command('push', git_store.remote, commit + ':' + BRANCH, check=False)
                if git_store.sync() != commit:
                    raise Error('MIGRATION_PENDING', 'Git cutoff not confirmed; retry migration')
        for work_id, revisions in history.items():
            for old in revisions:
                atomic(local.history_directory(work_id) / (str(old['revision']) + '.yaml'), canonical(old), as_yaml=True)
        for row in rows:
            atomic(local.path / (row['id'] + '.yaml'), dict(row, storage='local', shared=False), as_yaml=True)
        config.update(work_storage='local', share_work=False)
        for name in ('team_url', 'team_project', 'team_username'):
            config.pop(name, None)
        atomic(project.config_path, config, as_yaml=True)
        return dict(result, applied=True)
