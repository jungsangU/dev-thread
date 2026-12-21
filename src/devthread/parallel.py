"""Preview work overlap without assigning ownership or starting processes."""
from .core import Error
from .views import scope_paths


def plan(project, ids, *, all_pending=False):
    entries = project.store().list()['works']
    by_id = {row['id']: row for row in entries}
    if all_pending:
        ids = [row['id'] for row in entries if row['status'] == 'pending']
    missing = sorted(set(ids) - by_id.keys())
    if missing:
        raise Error('NOT_FOUND', 'Unknown work IDs: ' + ', '.join(missing))
    selected = [by_id[work_id] for work_id in dict.fromkeys(ids)]
    active = [row for row in entries if row['status'] in ('in_progress', 'suspended')]
    rows = {}
    for work in selected:
        paths = scope_paths(work)
        scope = work.get('scope')
        declared_dependencies = scope.get('dependencies', []) if isinstance(scope, dict) else []
        dependencies = [item for item in declared_dependencies if isinstance(item, str)] if isinstance(declared_dependencies, list) else []
        dependencies = list(dict.fromkeys(dependencies + work.get('relations', {}).get('depends_on', [])))
        pending_dependencies = [item for item in dependencies if by_id.get(item, {}).get('status') != 'completed']
        conflicts = []
        for other in {row['id']: row for row in selected + active}.values():
            if other['id'] == work['id']:
                continue
            matching = sorted({path for path in paths for candidate in scope_paths(other)
                               if path == candidate or path.startswith(candidate + '/') or candidate.startswith(path + '/')})
            if matching:
                conflicts.append({'id': other['id'], 'owner': other.get('ownership', {}).get('owner'), 'paths': matching})
        rows[work['id']] = {'title': work['title'], 'status': work['status'], 'revision': work['revision'],
                            'scope': 'declared' if paths else 'unknown', 'overlaps': conflicts,
                            'unresolved_dependencies': pending_dependencies}
    return {'work': rows, 'requires_agent_review': True}
