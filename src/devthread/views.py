"""Read-only Monitor and Team views over the authoritative Work Store."""
from collections import Counter
from pathlib import PurePosixPath

from .core import Error, git
from .observation import sessions

MODES = {'managed': '관리 개발', 'direct': '직접 개발', 'mixed': '관리·직접 혼합', 'unknown': '개발 방식 미확인'}


def work_view(project, *, team=False, cached=False):
    storage = project.storage_mode(project.config())
    local = storage == 'local'
    store = None
    unavailable = False
    try:
        store = project.store()
        storage = getattr(store, 'storage', 'git')
        data = store.list(cached=cached)
    except Error as exc:
        if team or exc.code not in ('OFFLINE', 'REMOTE', 'GIT_FAILED', 'GIT_UNAVAILABLE', 'AUTH'):
            raise
        unavailable = True
        try:
            data = store.list(cached=True) if store is not None else {'works': [], 'tip': None, 'cached': True}
        except Error:
            data = {'works': [], 'tip': None, 'cached': True}
    local = storage == 'local'
    records, associations = [], []
    for work in data['works']:
        execution = work.get('execution', {})
        result = work.get('result', {})
        entry = {
            'id': work['id'], 'title': work['title'], 'status': work['status'],
            'created_by': work['created_by'], 'created_at': work['created_at'],
            'revision': work['revision'], 'owner': work.get('ownership', {}).get('owner'),
            'branch': execution.get('branch'), 'scope': work.get('scope'),
            'requirements': work.get('requirements'),
            'relations': work.get('relations', {}),
            'result_summary': result.get('summary'),
            'verification': result.get('verification', {}).get('exit_code'),
            'code_published': result.get('code_published'), 'integrated': result.get('integrated'),
            'implementation': work.get('previous_implementation'),
            'handoff': work.get('handoff'),
        }
        associations.append(dict(entry, recorded_session=execution.get('session')))
        if not team:
            # A recorded claim is not evidence that a process is still connected.
            entry['recorded_session'] = execution.get('session')
        records.append(entry)
    active = [row for row in records if row['status'] in ('in_progress', 'suspended')]
    overlaps = []
    for index, left in enumerate(active):
        for right in active[index + 1:]:
            matches = sorted({(a, b) for a in scope_paths(left) for b in scope_paths(right)
                              if a == b or a.startswith(b + '/') or b.startswith(a + '/')})
            if matches:
                overlaps.append({'work_ids': [left['id'], right['id']], 'declared_paths': matches})
    overview = None
    if team:
        from .context import context_document
        areas = context_document(project)['areas']
        overview = {'context': {key: {'summary': area['summary'], 'refs': area['refs'], 'base': area['base'], 'related_features': area.get('related_features', [])}
                                for key, area in areas.items()},
                    'development_branch': None, 'integration': None}
    if team and storage == 'git' and project.has_git:
        config = project.config()
        remote = config.get('remote', 'origin')
        target = config.get('integration_branch')
        if target is None:
            default = git(project.root, 'symbolic-ref', '--quiet', 'refs/remotes/' + remote + '/HEAD', check=False)
            if default.returncode == 0:
                target = default.stdout.decode().strip().removeprefix('refs/remotes/' + remote + '/')
        tracked = None
        if isinstance(target, str) and target and not target.startswith('-'):
            refname = 'refs/remotes/' + remote + '/' + target
            probe = git(project.root, 'rev-parse', '--verify', refname, check=False)
            if probe.returncode == 0:
                commit = probe.stdout.decode().strip()
                listed = git(project.root, 'ls-tree', '-r', '--name-only', commit, check=False)
                documents = set(listed.stdout.decode(errors='replace').splitlines())
                tracked = {'ref': refname, 'commit': commit, 'freshness': 'last_fetched',
                           'project_documents': sorted(documents & {'README.md', 'docs/architecture.md', '.devthread/context.yaml'})}
        checkout = git(project.root, 'branch', '--show-current', check=False)
        overview.update(development_branch=checkout.stdout.decode().strip() or None, integration=tracked)
    if team and hasattr(project, 'overview'):
        overview = project.overview()
    observed = sessions(project.root, associations) if not team or local else []
    if team:
        # What a session is working on stays in the Monitor of its own computer.
        private = ('steps', 'plan', 'edited_files', 'edited_count')
        observed = [{key: value for key, value in row.items() if key not in private} for row in observed]
    status = None
    if not team and project.has_git:
        status = git(project.root, 'status', '--porcelain=v1', '-z', check=False)
    return {'view': 'team' if team else 'monitor', 'project_name': project.root.name, 'member': project.owner(), 'storage': storage,
            'shared': not local, 'freshness': 'unavailable' if unavailable else ('cached' if data['cached'] else 'current'), 'ref': data['tip'],
            'counts': dict(Counter(row['status'] for row in records)),
            'recorded_work': records, 'declared_scope_overlaps': overlaps,
            'agent_activity': 'observed' if observed else 'unknown',
            'token_usage': 'observed' if any(row['usage'] for row in observed) else 'unknown',
            'sessions': observed, 'project': overview,
            'worktree_status': status.stdout.decode(errors='replace').split('\0')[:-1]
            if status is not None and status.returncode == 0 else None}


def scope_paths(row):
    scope = row['scope']
    paths = scope.get('paths', []) if isinstance(scope, dict) else []
    if not isinstance(paths, list):
        return set()
    return {str(PurePosixPath(path)) for path in paths if isinstance(path, str) and path.strip()}


def render(view):
    lines = [f"DevThread {view['view'].title()} | {view['storage']} | {view['freshness']}"]
    if view['view'] == 'team' and not view['shared']:
        lines.append('이 프로젝트에만 저장되는 작업입니다.')
    lines.append('  '.join(f'{state} {count}' for state, count in sorted(view['counts'].items())) or '등록된 작업이 없습니다.')
    for row in view['recorded_work']:
        owner = row['owner'] or '미할당'
        lines.append(f"[{row['status']}] {row['title']} · {owner} · {row['id']}")
    for overlap in view['declared_scope_overlaps']:
        paths = ', '.join(f'{left} ↔ {right}' for left, right in overlap['declared_paths'])
        lines.append('등록 범위 중복: ' + paths)
    for session in view['sessions']:
        tokens = ', '.join(f'{key} {value}' for key, value in (session['usage'] or {}).items())
        lines.append(f"{session['agent']} · {MODES[session['mode']]} · {session['activity']} · {tokens or '사용량 미확인'}")
    if not view['sessions']:
        lines.append('관측된 Agent 세션 없음 또는 확인 불가')
    return '\n'.join(lines)
