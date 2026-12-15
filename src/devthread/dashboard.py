"""Optional loopback web UI. Work mutations use the same project Work Store as the CLI."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
from pathlib import Path
import secrets
import sys
import webbrowser

from .core import Error, add, transition
from .views import work_view
from .activity import Presence

WEB = Path(__file__).with_name('web')
CONTENT_TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
                 '.js': 'text/javascript; charset=utf-8', '.webp': 'image/webp', '.png': 'image/png'}


def create_server(project, *, team=False, port=0):
    token = secrets.token_urlsafe(32)
    presence = Presence()
    publishers = json.loads(os.environ.get('DEVTHREAD_TEAM_PUBLISHERS', '{}')) if team else {}
    if not isinstance(publishers, dict) or len(publishers) > 100 or any(
            not name or len(name) > 80 or not isinstance(key, str) or len(key) < 24 or not key.isascii()
            for name, key in publishers.items()):
        raise Error('ACTIVITY', 'Expected DEVTHREAD_TEAM_PUBLISHERS as a JSON member-to-token map')
    if len(set(publishers.values())) != len(publishers):
        raise Error('ACTIVITY', 'Team publishers require distinct tokens')

    # Only the packaged page files are served; request paths never reach the file system.
    page = 'team' if team else 'monitor'
    files = {'/' + path.name: path for path in WEB.iterdir()
             if path.suffix in CONTENT_TYPES and path.suffix != '.html'}
    files['/'] = WEB / (page + '.html')

    class Handler(BaseHTTPRequestHandler):
        def publisher(self):
            provided = self.headers.get('Authorization', '').encode()
            return next((name for name, key in publishers.items()
                         if hmac.compare_digest(provided, ('Bearer ' + key).encode())), None)

        def read_data(self):
            if self.headers.get_content_type() != 'application/json':
                raise ValueError()
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 65536:
                raise ValueError()
            return json.loads(self.rfile.read(size))

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, *_):
            pass

        def output(self, status, payload, *, content_type='application/json'):
            body = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'private, max-age=3600' if content_type.startswith('image/') else 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy',
                             "default-src 'none'; connect-src 'self'; img-src 'self'; script-src 'self'; "
                             "style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def authorized(self):
            host = '127.0.0.1:' + str(self.server.server_port)
            if self.headers.get('Host') != host or self.headers.get('Origin', 'http://' + host) != 'http://' + host:
                self.output(403, {'error': 'Invalid origin'})
                return False
            return True

        def authenticated(self):
            provided = self.headers.get('Authorization', '').encode()
            if not hmac.compare_digest(provided, ('Bearer ' + token).encode()):
                self.output(401, {'error': 'Open the authenticated URL printed by DevThread'})
                return False
            return True

        def do_GET(self):
            if not self.authorized():
                return
            if self.path in files:
                path = files[self.path]
                self.output(200, path.read_bytes(), content_type=CONTENT_TYPES[path.suffix])
            elif self.path == '/api/view' and self.authenticated():
                try:
                    view = work_view(project, team=team)
                    if team:
                        view['sessions'].extend(presence.list(view['recorded_work']))
                        if view['sessions']:
                            view['agent_activity'] = 'observed'
                            view['token_usage'] = 'observed' if any(row['usage'] for row in view['sessions']) else 'unknown'
                    self.output(200, view)
                except Error as exc:
                    self.output(409, {'error': exc.message})
            elif self.path != '/api/view':
                self.output(404, {'error': 'Unknown endpoint'})

        def do_POST(self):
            if not self.authorized():
                return
            if team and self.path == '/api/activity':
                member = self.publisher()
                if member is None:
                    self.output(401, {'error': 'Team publisher token required'})
                    return
                try:
                    presence.update(member, self.read_data())
                    self.output(200, {'received': True})
                except (Error, ValueError, TimeoutError):
                    self.output(400, {'error': 'Invalid activity report'})
                return
            if not self.authenticated():
                return
            if not team or self.path != '/api/work':
                self.output(405, {'error': 'Work changes require Team'})
                return
            try:
                value = self.read_data()
                if not isinstance(value, dict):
                    raise ValueError()
                work_id = value.get('id')
                if work_id:
                    revision = value.get('revision')
                    if type(revision) is not int or revision < 1:
                        raise ValueError()
                    work = transition(project, work_id, revision, 'edit',
                                      {'title': value.get('title'), 'requirements': value.get('requirements')})
                else:
                    work = add(project, value)
                self.output(200, {'id': work['id'], 'revision': work['revision']})
            except Error as exc:
                self.output(409, {'error': exc.message})
            except (ValueError, TypeError, TimeoutError):
                self.output(400, {'error': 'Invalid work data'})

    # Browsers hold idle preconnections open; one of them must not stall every other request.
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.daemon_threads = False  # let an accepted Work write finish on shutdown
    return server, token


def has_browser():
    """Whether opening a page would reach the person who ran the command."""
    if os.environ.get('SSH_CONNECTION'):
        return False
    return sys.platform in ('darwin', 'win32') or bool(os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'))


def serve(project, *, team=False, port=0, open_browser=True):
    work_view(project, team=team, cached=True)
    server, token = create_server(project, team=team, port=port)
    with server:
        url = f'http://127.0.0.1:{server.server_port}/#{token}'
        print(url, flush=True)
        if open_browser and has_browser():
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return
