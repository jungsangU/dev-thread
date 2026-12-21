"""Explicit server-admin cutover between Git and Team file authorities."""
from .core import BRANCH, Error, atomic, decode, lock, uuid7
from .team_registry import ServerProject, remote_url
from .relations import verify


def canonical(row):
    return {key: value for key, value in row.items()
            if key not in ('storage', 'shared', 'work_ref', 'archived_local')}


def switch(registry, project_id, target, repository=None, *, apply=False):
    member = {'role': 'admin', 'username': 'DevThread migration'}
    if target not in ('git', 'team'):
        raise Error('CONFIG', 'Target must be Git or Team Store')
    with registry.project_mutex(project_id):
        source = registry.project(member, project_id)
        if source.entry['storage'] == target:
            if target == 'git':
                store = source.store()
                with lock(source.runtime / 'store.lock'):
                    tip = store.sync()
                    marker = store.authority(tip)
                    if marker and marker.get('storage') == 'migrating' and marker.get('project') == project_id:
                        if apply:
                            activate_git(store, tip, project_id)
                        return {'storage': target, 'applied': apply, 'recovering': True}
            return {'storage': target, 'applied': False, 'already_connected': True}
        destination = ServerProject(registry, dict(source.entry, storage=target,
                                    repository=remote_url(repository or source.entry['repository'])), member['username'])
        git_project = source if source.entry['storage'] == 'git' else destination
        file_project = source if source.entry['storage'] == 'team' else destination
        git_store, file_store = git_project.store(), file_project.store()
        with lock(git_project.runtime / 'store.lock'), lock(file_project.local / 'works.lock'):
            tip = git_store.sync()
            marker = git_store.authority(tip)
            if marker and marker.get('project') != project_id:
                raise Error('CONFLICT', 'Git branch is assigned to another project')
            git_rows = {row['id']: canonical(row) for row in git_store.list(cached=True)['works']}
            file_rows = {row['id']: canonical(row) for row in file_store.list()['works']}
            rows, other = (git_rows, file_rows) if target == 'team' else (file_rows, git_rows)
            # Require an exact matching target or a new UUID. Archived divergent data requires explicit reconciliation.
            conflicts = sorted(work_id for work_id in other if rows.get(work_id) != other[work_id])
            if conflicts:
                raise Error('CONFLICT', 'Target contains differing UUIDs: ' + ', '.join(conflicts))
            for row in rows.values():
                verify(row, rows.values())
            info = {'project': project_id, 'storage': target, 'records': len(rows), 'applied': False}
            if not apply:
                return info
            source_store = git_store if target == 'team' else file_store
            archives = {}
            for work_id, row in rows.items():
                for old in source_store.history(work_id, row['revision'])[1:]:
                    archives[(work_id, old['revision'])] = canonical(old)
            if target == 'git':
                metadata = {'authority.yaml': {'project': project_id, 'storage': 'migrating'}}
                for (work_id, revision), row in archives.items():
                    metadata['history/' + work_id + '/' + str(revision) + '.yaml'] = row
                additions = {key: row for key, row in rows.items() if key not in git_rows}
            else:
                metadata = {'authority.yaml': {'project': project_id, 'storage': 'team'}}
                additions = {}
                for (work_id, revision), row in archives.items():
                    path = file_store.history_directory(work_id) / (str(revision) + '.yaml')
                    if path.exists() and canonical(decode(path.read_text())) != row:
                        raise Error('CONFLICT', 'Target archived revision differs')
            # The management branch is fast-forward only. A concurrent push forces a new preview.
            operation = uuid7()
            commit = git_store.work_commit(tip, additions, 'DevThread store migration ' + operation, operation, metadata=metadata)
            git_store.command('push', git_store.remote, commit + ':' + BRANCH, check=False)
            latest = git_store.sync()
            if latest != commit:
                raise Error('CONFLICT', 'Work branch changed; recheck migration before retrying')
            if target == 'team':
                for (work_id, revision), row in archives.items():
                    atomic(file_store.history_directory(work_id) / (str(revision) + '.yaml'), row, as_yaml=True)
                for work_id, row in rows.items():
                    atomic(file_store.path / (work_id + '.yaml'), dict(row, storage='team', shared=True), as_yaml=True)
            def activate(state):
                current = state['projects'][project_id]
                current.update(storage=target, repository=destination.entry['repository'])
                return dict(info, applied=True)
            result = registry.edit(activate)
            if target == 'git':
                activate_git(git_store, latest, project_id)
            return result


def activate_git(store, tip, project_id):
    operation = uuid7()
    commit = store.work_commit(tip, {}, 'DevThread activate Git Work Store ' + operation,
                               operation, metadata={'authority.yaml': {'project': project_id, 'storage': 'git'}})
    store.command('push', store.remote, commit + ':' + BRANCH, check=False)
    if store.sync() != commit:
        raise Error('MIGRATION_PENDING', 'Git activation unconfirmed; retry the same migration')
