"""Explicit Team activity publishing, using a bounded allowlist and expiring in-memory observations."""
from datetime import datetime
from hashlib import sha256
import json
import os
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .core import Error
from .observation import numbers

EVENTS = frozenset({'started', 'completed', 'aborted', 'tool_started', 'tool_finished',
                    'patch_applied', 'check_run', 'error', 'responded', 'input_observed', 'unknown'})
COUNTERS = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'total_tokens',
            'cache_read_input_tokens', 'cache_creation_input_tokens')


def sanitize(rows):
    if not isinstance(rows, list) or len(rows) > 48:
        raise Error('ACTIVITY', 'Expected up to 48 observed sessions')
    sessions = {}
    for row in rows:
        if not isinstance(row, dict):
            raise Error('ACTIVITY', 'Invalid session')
        agent, sid, activity = (row.get(field) for field in ('agent', 'session', 'activity'))
        observed_at = row.get('last_log_write')
        if (not all(isinstance(value, str) for value in (agent, sid, activity, observed_at))
                or agent not in ('codex', 'claude') or not 1 <= len(sid) <= 128
                or activity not in EVENTS or len(observed_at) > 40):
            raise Error('ACTIVITY', 'Invalid session metadata')
        try:
            stamp = datetime.fromisoformat(observed_at)
            if stamp.utcoffset() is None:
                raise ValueError()
        except ValueError as exc:
            raise Error('ACTIVITY', 'Invalid event time') from exc
        # Work identifiers may be correlated with the authorized shared board; no raw paths or logs.
        work_id = row.get('work_id')
        from .core import identifier
        if work_id is not None:
            work_id = identifier(work_id)
        mode = row.get('mode')
        if work_id is None:
            mode = 'direct' if mode == 'direct' else 'unknown'
        elif mode != 'mixed':
            mode = 'managed'
        key = sha256(sid.encode()).hexdigest()[:24]
        sessions[agent, key] = {
            'agent': agent, 'session': key, 'activity': activity, 'last_log_write': observed_at,
            'work_id': work_id, 'mode': mode,
            'usage': numbers(row.get('usage'), COUNTERS) or None,
            'usage_basis': 'session_total' if agent == 'codex' else 'last_observed_message',
        }
    return list(sessions.values())


class Presence:
    def __init__(self):
        self.members = {}
        self.observed = {}
        self.lock = threading.Lock()

    def update(self, member, rows):
        rows = sanitize(rows)
        with self.lock:
            self.members[member] = (time.monotonic(), rows)
            self.observed[member] = datetime.now().astimezone().isoformat()

    def last_observed(self):
        with self.lock:
            return dict(self.observed)

    def list(self, work):
        owners = {row['id']: row['owner'] for row in work}
        now = time.monotonic()
        with self.lock:
            self.members = {name: value for name, value in self.members.items() if now - value[0] <= 90}
            members = dict(self.members)
        return [dict(row, member=name, connection='reporting', owner=owners.get(row['work_id']))
                for name, (_, rows) in members.items() for row in rows]


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def publish(project, url, *, watch=False):
    from .views import work_view
    endpoint = urlsplit(url)
    local = endpoint.scheme == 'http' and endpoint.hostname == '127.0.0.1'
    if (not local and endpoint.scheme != 'https') or not endpoint.hostname or endpoint.username is not None or (
            endpoint.path not in ('', '/') or endpoint.query or endpoint.fragment):
        raise Error('ACTIVITY', 'Use a Team HTTPS base URL or the local loopback URL without its token fragment')
    token = os.environ.get('DEVTHREAD_TEAM_PUBLISH_TOKEN')
    if not token:
        raise Error('ACTIVITY', 'Set DEVTHREAD_TEAM_PUBLISH_TOKEN to your Team publisher token')
    opener = build_opener(NoRedirects())
    project_id = project.config().get('team_project')
    suffix = '?' + urlencode({'project': project_id}) if project_id else ''
    while True:
        observed = work_view(project, cached=True)
        payload = sanitize(sorted(observed['sessions'], key=lambda row: row['last_log_write'], reverse=True)[:48])
        request = Request(url.rstrip('/') + '/api/activity' + suffix, data=json.dumps(payload).encode(),
                          headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        try:
            with opener.open(request, timeout=10) as response:
                if response.status != 200:
                    raise Error('ACTIVITY', 'Team did not accept the activity report')
        except (HTTPError, URLError, TimeoutError) as exc:
            if not watch:
                raise Error('ACTIVITY', 'Unable to publish activity to Team') from exc
        if not watch:
            return {'published_sessions': len(payload)}
        time.sleep(15)
