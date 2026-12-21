"""Versioned, authenticated multi-project Team service."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import json
import ssl
import threading

from .activity import Presence
from .core import Error, add, decode, identifier, transition, validate
from .dashboard import WEB, CONTENT_TYPES
from .relations import verify
from .team_registry import API_VERSION, Registry
from .views import work_view


def changed(old, new):
    return {key for key in old.keys() | new.keys() if old.get(key) != new.get(key)}


def check_candidate(old, new, member):
    """Enforce the server-side subset of Core's deterministic ownership contract."""
    validate(dict(new, revision=new.get('revision', 1)))
    username = member['username']
    status = new['status']
    ownership = new.get('ownership', {})
    if not isinstance(ownership, dict):
        raise Error('OWNER', 'Invalid ownership')
    owner = ownership.get('owner')
    if old is None:
        if status != 'pending' or owner is not None or new.get('created_by') != username or (
                set(new) - {'schema_version', 'id', 'title', 'created_by', 'created_at', 'requirements', 'status', 'scope', 'relations'}):
            raise Error('STATE', 'New work must be pending and attributed to the authenticated member')
        return
    immutable = {'id', 'schema_version', 'created_by', 'created_at', 'revision', 'last_operation', 'team_operation', 'storage', 'shared'}
    modified = changed(old, new)
    if immutable & modified:
        raise Error('STATE', 'Immutable metadata cannot be modified')
    state = old['status']
    if state in ('completed', 'cancelled'):
        raise Error('STATE', 'Terminal work is immutable')
    old_owner = old.get('ownership', {}).get('owner')
    allowed = set()
    if state == 'pending':
        if status == 'pending':
            allowed = {'title', 'requirements', 'scope', 'relations', 'needs_review'}
        elif status == 'in_progress' and owner == username:
            allowed = {'status', 'ownership', 'execution'}
            if not new.get('execution', {}).get('active'):
                raise Error('STATE', 'Active execution required')
        elif status == 'cancelled':
            allowed = {'status', 'reason'}
    else:
        handoff = old.get('handoff', {})
        accepting = state == 'suspended' and handoff.get('to') == username and owner == username and status == 'in_progress'
        if old_owner != username and not accepting:
            raise Error('OWNER', 'Work belongs to another member')
        if accepting:
            allowed = {'status', 'execution', 'ownership', 'handoff', 'accepted_handoff'}
            if new.get('accepted_handoff') != handoff:
                raise Error('OWNER', 'Handoff evidence required')
        elif status == 'pending' and owner is None:
            allowed = {'status', 'ownership', 'execution', 'previous_implementation'}
        elif status == 'completed' and state == 'in_progress':
            allowed = {'status', 'execution', 'needs_review', 'result'}
            result = new.get('result', {})
            quality = result.get('verification', {})
            evidence = result.get('acceptance_evidence')
            from .core import digest
            if (quality.get('exit_code') != 0 or not quality.get('before') or quality.get('before') != quality.get('after')
                    or quality.get('execution') != old.get('execution', {}).get('id')
                    or quality.get('requirements') != digest(old['requirements'])
                    or not isinstance(evidence, list) or len(evidence) != len(old['requirements']['acceptance'])
                    or result.get('code_published') is not False or result.get('integrated') is not False):
                raise Error('QUALITY', 'Required completion evidence is missing')
        elif status in ('in_progress', 'suspended', 'cancelled') and owner == old_owner:
            allowed = {'status', 'execution', 'reason', 'handoff', 'title', 'requirements', 'scope', 'relations', 'needs_review'}
    if not allowed or modified - allowed:
        raise Error('STATE', 'Work mutation violates the state or ownership contract')
    if status in ('completed', 'cancelled', 'suspended', 'pending') and new.get('execution', {}).get('active'):
        raise Error('STATE', 'Non-running work cannot retain active execution')


def mutate(project, member, payload):
    store = project.store()
    work_id, expected = identifier(payload['id']), payload.get('expected')
    operation = identifier(payload['operation'])
    new = payload['record']
    if not isinstance(new, dict) or new.get('id') != work_id or expected is not None and type(expected) is not int:
        raise Error('INVALID', 'Invalid mutation identity')
    with project.registry.project_mutex(project.entry['id']):
        if project.registry.project(member, project.entry['id']).entry['storage'] != 'team':
            raise Error('CONFIG', 'Project Work Store changed; reconnect')
        tip = store.sync()
        try:
            existing = store.read(tip, work_id)
        except Error as exc:
            if exc.code != 'NOT_FOUND':
                raise
            existing = None
        if existing and existing.get('team_operation') == operation:
            return existing
        def update(old):
            check_candidate(old, new, member)
            verify(new, store.list()['works'])
            return dict(new, team_operation=operation)
        return store.mutate(work_id, expected, update)


def create_server(registry, host='127.0.0.1', port=0, *, cert=None, key=None, origin=None):
    tls = bool(cert and key)
    if not tls and host != '127.0.0.1':
        raise Error('CONFIG', 'Remote Team requires a TLS certificate and key')
    if tls and (not origin or not origin.startswith('https://') or urlsplit(origin).path):
        raise Error('CONFIG', 'Set the exact HTTPS Team origin')
    presence = {}
    guard = threading.Lock()
    files = {'/' + path.name: path for path in WEB.iterdir()
             if path.suffix in CONTENT_TYPES and path.suffix != '.html'}
    files['/'] = WEB / 'team.html'

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send(self, status, data, mime='application/json'):
            payload = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('X-DevThread-API', str(API_VERSION))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'none'; connect-src 'self'; img-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(payload)

        def dispatch(self, post=False):
            try:
                allowed = origin or 'http://127.0.0.1:' + str(self.server.server_port)
                if self.headers.get('Host') != urlsplit(allowed).netloc or self.headers.get('Origin', allowed) != allowed:
                    raise Error('FORBIDDEN', 'Invalid origin')
                route = urlsplit(self.path)
                if not post and route.path in files:
                    path = files[route.path]
                    return self.send(200, path.read_bytes(), CONTENT_TYPES[path.suffix])
                activity = route.path == '/api/activity'
                if route.path.startswith('/api/v1/') and self.headers.get('X-DevThread-API') != str(API_VERSION):
                    raise Error('COMPATIBILITY', 'Unsupported Team API')
                authorization = self.headers.get('Authorization', '')
                member = registry.authenticate(authorization.removeprefix('Bearer ') if authorization.startswith('Bearer ') else '', publisher=activity)
                body = {}
                if post:
                    size = int(self.headers.get('Content-Length', '0'))
                    if self.headers.get_content_type() != 'application/json' or not 0 < size <= 1024 * 1024:
                        raise Error('INVALID', 'Invalid request body')
                    body = json.loads(self.rfile.read(size))
                if route.path == '/api/projects' and not post:
                    projects = registry.projects(member)
                    from collections import Counter
                    for item in projects:
                        try:
                            work = registry.project(member, item['id']).store().list(cached=True)['works']
                            item['counts'] = dict(Counter(row['status'] for row in work)) if item['storage'] == 'team' or work else None
                        except Error:
                            item['counts'] = None
                    return self.send(200, {'projects': projects, 'role': member['role'], 'username': member['username']})
                if route.path == '/api/admin/members' and not post:
                    return self.send(200, registry.public_members(member))
                if route.path.startswith('/api/admin/') and post:
                    if member['role'] != 'admin':
                        raise Error('FORBIDDEN', 'Administrator required')
                    action = route.path.split('/')[-1]
                    if action == 'project':
                        result = registry.add_project(body['name'], body['storage'], body.get('repository'), body.get('base_branch', 'main'))
                        result = {key: value for key, value in result.items() if key != 'repository'}
                    elif action == 'disconnect':
                        result = registry.disconnect_project(body['id'])
                    elif action == 'member':
                        result = registry.add_member(body['name'], body['username'], body.get('role', 'developer'), body.get('projects', []))
                    elif action == 'assign':
                        result = registry.assign(body['id'], body['projects'])
                    elif action == 'rotate':
                        result = registry.rotate(body['id'], body.get('revoke') is True)
                    else:
                        raise Error('NOT_FOUND', 'Unknown admin operation')
                    if 'web_key' in result:
                        # Save issued keys locally, never send them to the browser.
                        result = registry.save_keys(result)
                    return self.send(200, result)
                path = route.path.split('/')
                if route.path.startswith('/api/v1/projects/') and len(path) >= 6:
                    project = registry.project(member, path[4])
                    action = path[5]
                    if action == 'identity' and not post:
                        return self.send(200, {'username': member['username'], 'storage': project.entry['storage'],
                                               'repository': project.entry['repository']})
                    if project.entry['storage'] != 'team':
                        raise Error('CONFIG', 'Git stores are accessed through Git')
                    store = project.store()
                    if action == 'works' and not post:
                        return self.send(200, store.list())
                    if action == 'history' and not post and len(path) == 7:
                        limit = int(parse_qs(route.query).get('limit', ['20'])[0])
                        return self.send(200, store.history(path[6], max(1, min(100, limit))))
                    if action == 'mutate' and post:
                        return self.send(200, mutate(project, member, body))
                    if action == 'context' and post:
                        from .core import atomic
                        if not isinstance(body, dict):
                            raise Error('INVALID', 'Invalid Project Context')
                        areas = {}
                        from .context import valid_area, relative_path
                        for area, entry in body.items():
                            if not valid_area(area) or not isinstance(entry, dict) or not isinstance(entry.get('summary'), str) or not isinstance(entry.get('refs'), list):
                                raise Error('INVALID', 'Invalid Project Context area')
                            related = entry.get('related_features', [])
                            if not isinstance(related, list) or any(not isinstance(name, str) or not name.startswith('features/') or name == area or name not in body for name in related):
                                raise Error('INVALID', 'Invalid related features')
                            areas[area] = {'summary': entry['summary'], 'refs': [relative_path(ref) for ref in entry['refs']],
                                           'base': None, 'related_features': sorted(set(related))}
                        with registry.project_mutex(project_id=project.entry['id']):
                            atomic(project.root / 'context.json', areas)
                        return self.send(200, {'saved': len(areas)})
                    if action == 'import' and post:
                        return self.send(200, registry.import_records(project, member, body))
                    raise Error('NOT_FOUND', 'Unknown Team Store operation')
                query = parse_qs(route.query)
                project_id = query.get('project', [''])[0]
                project = registry.project(member, project_id)
                with guard:
                    activity_state = presence.setdefault(project_id, Presence())
                if activity and post:
                    activity_state.update(member['name'] + ' (' + member['username'] + ')', body)
                    return self.send(200, {'received': True})
                if route.path == '/api/view' and not post:
                    view = work_view(project, team=True)
                    view['sessions'] = activity_state.list(view['recorded_work'])
                    members = registry.read()['members'].values()
                    allowed = {row['name'] + ' (' + row['username'] + ')': row['username'] for row in members
                               if row['enabled'] and (row['role'] == 'admin' or project_id in row['projects'])}
                    view['sessions'] = [dict(row, member_username=allowed[row['member']]) for row in view['sessions'] if row['member'] in allowed]
                    view['last_observed'] = {allowed[name]: stamp for name, stamp in activity_state.last_observed().items() if name in allowed}
                    view['member_role'] = member['role']
                    view['member_username'] = member['username']
                    view['project_name'] = project.entry['name']
                    return self.send(200, view)
                if route.path == '/api/work' and post:
                    with registry.project_mutex(project_id):
                        project = registry.project(member, project_id)
                        if body.get('id'):
                            store = project.store()
                            work = store.read(store.sync(), body['id'])
                            if work['status'] != 'pending':
                                raise Error('STATE', 'Team can only edit pending work')
                            work = transition(project, work['id'], body['revision'], 'edit',
                                              {key: body[key] for key in ('title', 'requirements', 'scope', 'relations') if key in body})
                        else:
                            work = add(project, body)
                        return self.send(200, {'id': work['id'], 'revision': work['revision']})
                raise Error('NOT_FOUND', 'Unknown endpoint')
            except Error as exc:
                status = {'AUTH': 401, 'FORBIDDEN': 403, 'NOT_FOUND': 404}.get(exc.code, 409)
                self.send(status, {'code': exc.code, 'error': exc.message})
            except (KeyError, TypeError, ValueError, OSError):
                self.send(400, {'code': 'INVALID', 'error': 'Invalid Team request'})

        def do_GET(self):
            self.dispatch()

        def do_POST(self):
            self.dispatch(post=True)

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = False
    if tls:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert, key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    return server
