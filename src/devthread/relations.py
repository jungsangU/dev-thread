"""Work relationships and dependency graph validation."""
from .core import Error, identifier

KINDS = frozenset(('depends_on', 'fixes', 'extends', 'supersedes', 'related_to'))


def parse(value):
    if not isinstance(value, dict) or set(value) - KINDS:
        raise Error('RELATION', 'Unknown work relationship')
    result = {}
    for kind, ids in value.items():
        if not isinstance(ids, list):
            raise Error('RELATION', 'Relationships require lists of UUIDs')
        result[kind] = list(dict.fromkeys(identifier(work_id) for work_id in ids))
    return result


def verify(record, records):
    if 'relations' not in record:
        return
    relations = parse(record['relations'])
    work_id = record['id']
    graph = {row['id']: row for row in records}
    graph[work_id] = record
    for ids in relations.values():
        if work_id in ids or any(target not in graph for target in ids):
            raise Error('RELATION', 'Work relationship target is missing or refers to itself')
    visiting, done = set(), set()
    def visit(node):
        if node in visiting:
            raise Error('RELATION', 'Circular work dependency')
        if node in done:
            return
        visiting.add(node)
        for dependency in graph[node].get('relations', {}).get('depends_on', []):
            if dependency not in graph:
                raise Error('RELATION', 'Missing dependency')
            visit(dependency)
        visiting.remove(node)
        done.add(node)
    visit(work_id)
