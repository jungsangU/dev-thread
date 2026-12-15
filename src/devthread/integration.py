"""Confirm publication and integration as distinct from development completion."""
from .core import Error, Store, git_source, owned, run_checks, snapshot, text, uuid7


def branch_tip(store, branch):
    branch = text(branch, 'branch')
    if not branch.startswith('refs/heads/') or store.command('check-ref-format', branch, check=False).returncode:
        raise Error('INVALID', 'Provide a full refs/heads/ branch')
    ref = 'refs/devthread/verification/' + uuid7()
    try:
        store.command('fetch', '--no-tags', store.remote, branch + ':' + ref)
        return store.command('rev-parse', '--verify', ref).stdout.decode().strip()
    finally:
        store.command('update-ref', '-d', ref, check=False)


def record(project, work_id, revision, branch, *, integrate=False):
    store = project.store()
    if not isinstance(store, Store):
        raise Error('LOCAL_ONLY', 'Publication and integration require shared Git storage')
    preview = store.read(store.sync(), work_id)
    owned(project, preview)
    if preview['revision'] != revision:
        raise Error('CONFLICT', 'Work revision changed; review latest work')
    if preview['status'] != 'completed':
        raise Error('STATE', 'Complete development before recording publication')
    source = preview['result']['verification'].get('source_commit')
    if not source:
        raise Error('QUALITY', 'The completed work has no verified clean source commit')
    tip = branch_tip(store, branch)
    if store.command('merge-base', '--is-ancestor', source, tip, check=False).returncode:
        raise Error('UNSHARED_CODE', 'The verified work commit is not in that remote branch')
    evidence = None
    if integrate:
        configured = project.config().get('integration_branch')
        if not isinstance(configured, str) or branch != 'refs/heads/' + configured.removeprefix('refs/heads/'):
            raise Error('CONFIG', 'Set integration_branch to the target branch before running integration')
        clean, head = git_source(project)
        if not clean or head != tip:
            raise Error('QUALITY', 'Integration requires a clean checkout of the current remote target tip')
        evidence = run_checks(project, project.config().get('integration_checks') or project.config().get('checks'),
                              'integration-' + work_id)
        if (evidence['exit_code'] != 0 or evidence['source_commit'] != tip
                or evidence['after'] != snapshot(project)):
            raise Error('QUALITY', 'Integration checks failed or the target changed')
    def update(work):
        owned(project, work)
        if branch_tip(store, branch) != tip:
            raise Error('CONFLICT', 'Remote branch advanced; repeat verification')
        result = work['result']
        result['code_published'] = True
        result['publication'] = {'commit': source, 'branch': branch, 'remote_tip': tip}
        if integrate:
            result['integrated'] = True
            result['integration'] = {'branch': branch, 'commit': tip, 'verification': evidence}
        return work

    return store.mutate(work_id, revision, update)
