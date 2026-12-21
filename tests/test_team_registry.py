import json
from pathlib import Path
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

from devthread.core import Error, Project, add, transition, quality
from devthread.install import init
from devthread.team_connection import connect
from devthread.team_registry import Registry
from devthread.team_server import create_server
from devthread.team_store import Client

REQUEST = {'title': 'Shared task', 'requirements': {'purpose': 'Coordinate', 'items': ['Implement'],
                                                    'acceptance': ['Verify']}}


class TeamRegistryTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.registry = Registry(self.base / 'server')
        self.one = self.registry.add_project('One', 'team')['id']
        self.two = self.registry.add_project('Two', 'team')['id']
        self.alice = self.registry.add_member('Alice', 'Alice', 'developer', [self.one])
        self.bob = self.registry.add_member('Bob', 'Bob', 'developer', [self.one, self.two])
        self.admin = self.registry.add_member('Admin', 'Admin', 'admin')
        try:
            self.server = create_server(self.registry)
        except PermissionError:
            self.skipTest('Local network sandbox prevents socket listener')
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def client(self, user, field='web_key'):
        return Client(self.url, user[field])

    def fixture(self, name):
        folder = self.base / name
        folder.mkdir()
        init(folder, 'origin', ['codex'], False)
        return Project(folder)

    def test_access_isolation_and_publisher_key_rotation(self):
        alice = self.client(self.alice)
        self.assertEqual([p['id'] for p in alice.request('/api/projects')['projects']], [self.one])
        with self.assertRaises(Error) as denied:
            alice.request('/api/v1/projects/' + self.two + '/works')
        self.assertEqual(denied.exception.code, 'FORBIDDEN')
        with self.assertRaises(Error):
            self.registry.add_member('Other Alice', 'Alice', projects=[self.one])
        with self.assertRaises(Error):
            self.client(self.alice, 'publisher_key').request('/api/projects')
        self.client(self.alice, 'publisher_key').request('/api/activity?project=' + self.one, [
            {'agent':'codex','session':'session','activity':'started','last_log_write':'2026-12-21T11:00:00Z'}])
        self.assertEqual(alice.request('/api/view?project=' + self.one)['sessions'][0]['member'], 'Alice (Alice)')
        self.assertEqual(self.client(self.bob).request('/api/view?project=' + self.two)['sessions'], [])
        self.registry.rotate(self.alice['member'], revoke=True)
        with self.assertRaises(Error):
            alice.request('/api/projects')
        rotated = self.registry.rotate(self.alice['member'])
        self.assertEqual(self.client(rotated).request('/api/projects')['username'], 'Alice')
        with self.assertRaises(Error):
            alice.request('/api/projects')

    def test_team_store_agent_and_web_use_same_authority(self):
        one, two = self.fixture('alice'), self.fixture('bob')
        with patch.dict(os.environ, {'DEVTHREAD_TEAM_KEY': self.alice['web_key']}):
            connect(one, self.url, self.one, apply=True)
            work = add(one, REQUEST)
            self.assertEqual(work['created_by'], 'Alice')
            work = transition(one, work['id'], work['revision'], 'claim', {'session': 'first'})
            self.assertEqual(work['ownership']['owner'], 'Alice')
        with patch.dict(os.environ, {'DEVTHREAD_TEAM_KEY': self.bob['web_key']}):
            connect(two, self.url, self.one, apply=True)
            with self.assertRaises(Error):
                transition(two, work['id'], work['revision'], 'edit', {'title': 'unauthorized'})
            self.assertEqual(two.store().list()['works'][0]['title'], 'Shared task')
        alice = self.client(self.alice)
        with self.assertRaises(Error):
            alice.request('/api/work?project=' + self.one, {'id':work['id'],'revision':work['revision'], 'title':'not pending'})
        created = alice.request('/api/work?project=' + self.one, REQUEST)
        with patch.dict(os.environ, {'DEVTHREAD_TEAM_KEY': self.bob['web_key']}):
            self.assertEqual(two.store().read(two.store().sync(), created['id'])['created_by'], 'Alice')

    def test_explicit_local_migration_keeps_uuid_and_backup(self):
        project = self.fixture('migrating')
        work = add(project, REQUEST)
        with patch.dict(os.environ, {'DEVTHREAD_TEAM_KEY': self.admin['web_key']}):
            self.assertFalse(connect(project, self.url, self.one)['applied'])
            self.assertTrue(connect(project, self.url, self.one, apply=True)['applied'])
            migrated = project.store().read(project.store().sync(), work['id'])
        self.assertEqual(migrated['revision'], work['revision'])
        self.assertTrue(migrated['shared'])
        self.assertTrue((project.local / 'works' / (work['id'] + '.yaml')).exists())

    def test_relations_history_backup_and_restore(self):
        project = self.fixture('relations')
        first = add(project, REQUEST)
        second = add(project, dict(REQUEST, relations={'depends_on': [first['id']]}))
        with self.assertRaises(Error):
            transition(project, first['id'], first['revision'], 'edit', {'relations': {'depends_on': [second['id']]}})
        first = transition(project, first['id'], first['revision'], 'edit', {'title': 'Updated'})
        with patch.dict(os.environ, {'DEVTHREAD_TEAM_KEY': self.admin['web_key']}):
            connect(project, self.url, self.one, apply=True)
            self.assertEqual(len(project.store().history(first['id'], 10)), 2)
        backup = self.base / 'backup.json'
        self.assertEqual(self.registry.backup(self.one, backup)['count'], 2)
        self.assertFalse(self.registry.restore(self.two, backup)['applied'])
        self.assertTrue(self.registry.restore(self.two, backup, apply=True)['applied'])
        with patch.dict(os.environ, {'DEVTHREAD_TEAM_KEY': self.bob['web_key']}):
            client = self.client(self.bob)
            self.assertEqual(len(client.request('/api/v1/projects/' + self.two + '/history/' + first['id'])), 2)

    def test_admin_switch_between_team_and_git_preserves_fence(self):
        from devthread.core import git
        from devthread.team_migration import switch
        project = self.fixture('switching')
        with patch.dict(os.environ, {'DEVTHREAD_TEAM_KEY': self.admin['web_key']}):
            connect(project, self.url, self.one, apply=True)
            first = add(project, REQUEST)
            first = transition(project, first['id'], 1, 'edit', {'title': 'Edited'})
        repository = self.base / 'shared.git'
        git(self.base, 'init', '--bare', str(repository))
        self.assertFalse(switch(self.registry, self.one, 'git', str(repository))['applied'])
        self.assertTrue(switch(self.registry, self.one, 'git', str(repository), apply=True)['applied'])
        git_project = self.registry.project({'role': 'admin', 'username': 'Admin'}, self.one)
        store = git_project.store()
        self.assertEqual(store.read(store.sync(), first['id'])['revision'], 2)
        self.assertEqual(len(store.history(first['id'], 10)), 2)
        self.assertTrue(switch(self.registry, self.one, 'team', apply=True)['applied'])
        with self.assertRaises(Error):
            store.mutate(first['id'], 2, lambda row: row)
        with patch.dict(os.environ, {'DEVTHREAD_TEAM_KEY': self.admin['web_key']}):
            self.assertEqual(project.store().read(project.store().sync(), first['id'])['title'], 'Edited')

    def test_offline_completion_reconciles_lost_response(self):
        import sys
        from devthread.cli import execute, parser
        from devthread.core import atomic
        project = self.fixture('offline')
        with patch.dict(os.environ, {'DEVTHREAD_TEAM_KEY': self.alice['web_key']}):
            connect(project, self.url, self.one, apply=True)
            config = project.config()
            config['checks'] = [[sys.executable, '-c', 'assert True']]
            atomic(project.config_path, config, as_yaml=True)
            work = add(project, REQUEST)
            work = transition(project, work['id'], 1, 'claim', {'session': 'native'})
            quality(project, work['id'], 'native')
            request = Client.request
            def lost(client, path, payload=None):
                result = request(client, path, payload)
                if path.endswith('/mutate'):
                    raise Error('OFFLINE', 'Response lost')
                return result
            with patch.object(Client, 'request', lost):
                queued = transition(project, work['id'], 2, 'complete',
                                    {'session':'native', 'summary':'Done', 'acceptance_evidence':['Verified']})
            self.assertTrue(queued['queued'])
            args = parser().parse_args(['--project', str(project.root), 'work', 'flush', work['id']])
            self.assertEqual(execute(args)['status'], 'completed')
            self.assertEqual(project.store().read(project.store().sync(), work['id'])['revision'], 3)

    def test_detached_team_backup_moves_to_local(self):
        from devthread.migration import migrate_local
        project = self.fixture('detach')
        with patch.dict(os.environ, {'DEVTHREAD_TEAM_KEY': self.admin['web_key']}):
            connect(project, self.url, self.one, apply=True)
            work = add(project, REQUEST)
            target = self.base / 'detached.json'
            self.registry.backup(self.one, target, detach=True)
            with self.assertRaises(Error):
                project.store().list()
            self.assertFalse(migrate_local(project, backup=target)['applied'])
            self.assertTrue(migrate_local(project, backup=target, apply=True)['applied'])
            self.assertEqual(project.store().read('local', work['id'])['id'], work['id'])
