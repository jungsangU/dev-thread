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
            # Network recovery can prove that a proposed push did not take effect.
            if pending and (not tip or store.command('merge-base', '--is-ancestor',
                                                     pending['commit'], tip, check=False).returncode):
                journal.unlink()
            additions, identical, conflicts = {}, [], []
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
            if additions:
                operation = uuid7()
                commit = store.work_commit(tip, additions, 'DevThread local migration ' + operation, operation)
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
