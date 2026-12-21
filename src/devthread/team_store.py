"""Remote Team Work Store. Core still performs local source and quality checks."""
import json
import os
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from urllib.error import URLError, HTTPError

from .activity import NoRedirects
from .core import Error, atomic, identifier, lock, validate, uuid7


def endpoint(url):
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname == '127.0.0.1')) or (
            not parsed.hostname or parsed.username is not None or parsed.path not in ('', '/') or
            parsed.query or parsed.fragment):
        raise Error('CONFIG', 'Team requires an HTTPS origin or local loopback HTTP')
    return url.rstrip('/')


class Client:
    def __init__(self, url, key):
        self.url = endpoint(url)
        self.key = key
        if not key:
            raise Error('AUTH', 'Set DEVTHREAD_TEAM_KEY to your personal web key')
        self.opener = build_opener(NoRedirects())

    def request(self, path, payload=None):
        body = None if payload is None else json.dumps(payload).encode()
        req = Request(self.url + path, data=body, headers={
            'Authorization': 'Bearer ' + self.key, 'Content-Type': 'application/json', 'X-DevThread-API': '1'})
        try:
            with self.opener.open(req, timeout=20) as response:
                if response.headers.get('X-DevThread-API') != '1':
                    raise Error('COMPATIBILITY', 'Unsupported Team API version')
                return json.loads(response.read(8 * 1024 * 1024))
        except HTTPError as exc:
            try:
                result = json.loads(exc.read(65536))
            except (ValueError, OSError):
                result = {}
            raise Error(result.get('code', 'TEAM'), result.get('error', 'Team rejected the request')) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise Error('OFFLINE', 'Team connection unavailable') from exc


class RemoteStore:
    storage, shared = 'team', True

    def __init__(self, project, config):
        self.project = project
        self.prefix = '/api/v1/projects/' + identifier(config['team_project'])
        self.client = Client(config['team_url'], os.environ.get('DEVTHREAD_TEAM_KEY'))
        self.cache = project.runtime / 'team-cache.json'
        self.journal = project.runtime / 'team-operations'

    def list(self, cached=False):
        if cached:
            if not self.cache.exists():
                raise Error('OFFLINE', 'No cached Team work')
            value = json.loads(self.cache.read_text())
            return dict(value, cached=True)
        value = self.client.request(self.prefix + '/works')
        atomic(self.cache, value)
        return value

    def sync(self):
        return self.list()['works']

    def read(self, tip, work_id):
        identifier(work_id)
        records = tip if isinstance(tip, list) else self.list(cached=True)['works']
        for record in records:
            if record['id'] == work_id:
                return validate(record)
        raise Error('NOT_FOUND', 'Work not found')

    def history(self, work_id, limit):
        return self.client.request(self.prefix + '/history/' + identifier(work_id) + '?limit=' + str(limit))

    def mutate(self, work_id, expected, update):
        with lock(self.project.runtime / 'team-mutation.lock'):
            path = self.journal / (identifier(work_id) + '.json')
            if path.exists():
                raise Error('UNRESOLVED', 'Resolve the previous Team operation')
            tip = self.sync()
            old = None if expected is None else self.read(tip, work_id)
            if old and old['revision'] != expected:
                raise Error('CONFLICT', 'Work revision changed')
            new = update(json.loads(json.dumps(old)))
            operation = uuid7()
            payload = {'id': work_id, 'expected': expected, 'record': new, 'operation': operation}
            atomic(path, payload)
            try:
                result = self.client.request(self.prefix + '/mutate', payload)
            except Error as exc:
                if exc.code != 'OFFLINE':
                    path.unlink(missing_ok=True)
                raise
            path.unlink()
            return result

    def resolve(self, work_id):
        with lock(self.project.runtime / 'team-mutation.lock'):
            path = self.journal / (identifier(work_id) + '.json')
            if not path.exists():
                raise Error('NOT_FOUND', 'No pending Team operation')
            payload = json.loads(path.read_text())
            rows = self.sync()
            work = next((row for row in rows if row['id'] == work_id), None)
            operation = payload['operation']
            accepted = work and work.get('team_operation') == operation
            if work and not accepted:
                accepted = any(row.get('team_operation') == operation for row in self.history(work_id, 100))
            if not accepted and ((work and work['revision'] != payload['expected']) or
                                 (not work and payload['expected'] is not None)):
                raise Error('CONFLICT', 'Team work changed; inspect its history before retrying')
            if not accepted:
                self.client.request(self.prefix + '/mutate', payload)
                accepted = True
            path.unlink()
            return {'state': 'accepted' if accepted else 'not_observed', 'id': work_id}
