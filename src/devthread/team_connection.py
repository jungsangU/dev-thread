"""Explicit local-to-Team migration and project connection."""
import os
from .core import Error, LocalStore, atomic, digest, git, lock
from .team_store import Client, endpoint


def connect(project, url, project_id, *, apply=False):
    from .core import identifier
    client = Client(url, os.environ.get('DEVTHREAD_TEAM_KEY'))
    prefix = '/api/v1/projects/' + identifier(project_id)
    identity = client.request(prefix + '/identity')
    if identity['storage'] == 'git':
        config = project.config()
        from .team_registry import remote_url
        if project.storage_mode(config) not in ('git', 'team') or remote_url(project.remote_url(config.get('remote', 'origin'))) != identity['repository']:
            raise Error('CONFIG', 'Team Git project must match the selected shared Git remote')
        if git(project.root, 'config', 'user.name', check=False).stdout.decode().strip() != identity['username']:
            raise Error('OWNER', 'Team Git Username does not match the local Git user.name')
        if apply:
            store = project.git_store(config.get('remote', 'origin'))
            store.require_writable(store.sync())
            config.update(work_storage='git', share_work=True, team_url=endpoint(url), team_project=project_id)
            atomic(project.config_path, config, as_yaml=True)
        return {'storage': 'git', 'applied': apply}
    with lock(project.local / 'works.lock'):
        config = project.config()
        mode = project.storage_mode(config)
        if mode == 'git':
            from .team_registry import remote_url
            if remote_url(project.remote_url(config.get('remote', 'origin'))) != identity['repository']:
                raise Error('CONFIG', 'Git source must match the migrated project')
            if project.owner() != identity['username']:
                raise Error('OWNER', 'Team Git Username does not match the local Git user.name')
            store = project.store()
            marker = store.authority(store.sync())
            if not marker or marker.get('project') != project_id or marker.get('storage') != 'team':
                raise Error('CONFIG', 'Git source has not been fenced for Team migration')
            client.request(prefix + '/works')
            if apply:
                config.update(work_storage='team', share_work=True, team_url=endpoint(url),
                              team_project=project_id, team_username=identity['username'])
                atomic(project.config_path, config, as_yaml=True)
            return {'storage': 'team', 'applied': apply}
        if mode != 'local':
            raise Error('CONFIG', 'Project already uses Team storage')
        local_store = LocalStore(project)
        local = local_store.list()['works']
        history = {row['id']: local_store.history(row['id'], row['revision'])[1:] for row in local}
        transfer = {'records': local, 'history': history}
        if local:
            result = client.request(prefix + '/import', dict(transfer, apply=False))
        else:
            client.request(prefix + '/works')
            result = {'count': 0, 'applied': False}
        if not apply:
            return dict(result, storage='team')
        journal = project.local / 'migration-pending.json'
        pending = {'backend': 'team', 'url': endpoint(url), 'project': project_id, 'source_digest': digest(local)}
        if journal.exists():
            import json
            if json.loads(journal.read_text()) != pending:
                raise Error('MIGRATION_PENDING', 'Resolve the existing migration before switching stores')
        atomic(journal, pending)
        if local:
            client.request(prefix + '/import', dict(transfer, apply=True))
        rows = {row['id']: row for row in client.request(prefix + '/works')['works']}
        for work in local:
            if rows.get(work['id']) != dict(work, storage='team', shared=True):
                raise Error('CONFLICT', 'Team record mismatch; local data retained')
        config.update(work_storage='team', share_work=True, team_url=endpoint(url),
                      team_project=project_id, team_username=identity['username'], migrated_local_digest=digest(local))
        atomic(project.config_path, config, as_yaml=True)
        journal.unlink(missing_ok=True)
        return {'storage': 'team', 'applied': True, 'source_count': len(local)}
