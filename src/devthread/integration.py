"""Confirm publication and integration as distinct from development completion."""
from .core import Error, Store, git_source, owned, run_checks, snapshot, text, uuid7
import re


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


def equivalent_change(store, project, work_id, source, tip, candidate=None, base=None):
    """Conservative comparison of exact patch text, allowing hunk offsets to move."""
    if not candidate:
        history = store.command('log', '-n', '1000', '--format=%H%x00%B%x00', tip).stdout.decode(errors='replace')
        parts = history.split('\0')
        matches = [parts[index].strip() for index in range(0, len(parts) - 1, 2)
                   if re.search(r'^DevThread-Work:\s*' + re.escape(work_id) + r'\s*$', parts[index + 1], re.M)]
        if len(matches) == 1:
            candidate = matches[0]
    if not candidate or not re.fullmatch(r'[0-9a-f]{40,64}', candidate):
        raise Error('UNSHARED_CODE', 'No unique candidate commit; supply its full SHA')
    if store.command('merge-base', '--is-ancestor', candidate, tip, check=False).returncode:
        raise Error('UNSHARED_CODE', 'Candidate commit is not on the remote branch')
    if store.command('cat-file', '-e', source + '^{commit}', check=False).returncode:
        ref = 'refs/devthread/source/' + uuid7()
        try:
            store.command('fetch', '--no-tags', str(project.root), source + ':' + ref)
        finally:
            store.command('update-ref', '-d', ref, check=False)
    if not base or store.command('merge-base', '--is-ancestor', base, source, check=False).returncode:
        raise Error('UNSHARED_CODE', 'Original execution base is unavailable; change equivalence is unknown')
    names = store.command('diff', '--no-renames', '--name-only', '-z', base, source).stdout.split(b'\0')
    paths = [name.decode('utf-8') for name in names if name]
    if not paths:
        raise Error('UNSHARED_CODE', 'No verifiable change in the original commit')
    def patch(parent, commit):
        raw = store.command('diff', '--no-renames', '--no-ext-diff', '--binary',
                            parent, commit, '--', *paths).stdout
        normalized = re.sub(rb'^index [0-9a-f]+\.\.[0-9a-f]+(?: [0-7]+)?\n', b'', raw, flags=re.M)
        return re.sub(rb'^@@ -[0-9]+(?:,[0-9]+)? \+[0-9]+(?:,[0-9]+)? @@', b'@@', normalized, flags=re.M)
    if patch(base, source) != patch(candidate + '^', candidate):
        raise Error('UNSHARED_CODE', 'Candidate change cannot be confirmed as identical')
    return {'method': 'exact_patch', 'candidate': candidate, 'paths': paths}


def record(project, work_id, revision, branch, *, integrate=False, candidate=None):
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
    linkage = {'method': 'ancestry', 'candidate': source}
    if store.command('merge-base', '--is-ancestor', source, tip, check=False).returncode:
        linkage = equivalent_change(store, project, work_id, source, tip, candidate, preview.get('execution', {}).get('base_commit'))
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
        result['publication'] = {'commit': source, 'branch': branch, 'remote_tip': tip, 'linkage': linkage}
        if integrate:
            result['integrated'] = True
            result['integration'] = {'branch': branch, 'commit': tip, 'verification': evidence}
        return work

    return store.mutate(work_id, revision, update)
