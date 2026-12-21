import json
from pathlib import Path
import sys
import tempfile
import unittest

from devthread.activity import Presence, sanitize
from devthread.core import Error, Project, add, dump, git, quality, transition
from devthread.install import init
from devthread.integration import record
from devthread.migration import migrate

REQUEST = {'title': 'Persist', 'requirements': {'purpose': 'Persistence', 'items': ['Store'],
                                                'acceptance': ['Read saved data']}}


class CompletionContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / 'project'
        self.root.mkdir()
        self.remote = base / 'remote.git'
        git(base, 'init', '--bare', str(self.remote))
        git(self.root, 'init', '-b', 'main')
        git(self.root, 'config', 'user.name', 'Developer')
        git(self.root, 'config', 'user.email', 'dev@example.test')
        git(self.root, 'remote', 'add', 'origin', str(self.remote))
        init(self.root, 'origin', ['codex'], False)
        self.project = Project(self.root)

    def test_migration_preserves_records_history_and_separate_development_index(self):
        original = add(self.project, REQUEST)
        updated = transition(self.project, original['id'], 1, 'edit', {'title': 'Edited'})
        self.assertEqual([row['revision'] for row in self.project.store().history(original['id'], 5)], [2, 1])
        store = self.project.git_store('origin')
        peer = dict(original, id=add(self.project, REQUEST)['id'], title='Already remote')
        path = self.project.local / 'works' / (peer['id'] + '.yaml')
        path.unlink()
        commit = store.work_commit(None, {peer['id']: peer}, 'Other work', peer['id'])
        store.command('push', store.remote, commit + ':refs/heads/devthread/work')
        before = git(self.root, 'status', '--porcelain').stdout
        preview = migrate(self.project, 'origin')
        self.assertEqual(preview['additions'], [original['id']])
        self.assertEqual(self.project.storage_mode(self.project.config()), 'local')
        self.assertTrue(migrate(self.project, 'origin', apply=True)['applied'])
        active = self.project.store()
        self.assertEqual(active.read(active.sync(), original['id'])['revision'], updated['revision'])
        self.assertEqual(active.read(active.sync(), peer['id'])['title'], 'Already remote')
        self.assertEqual([row['revision'] for row in active.history(original['id'], 5)], [2, 1])
        self.assertTrue((self.project.local / 'works' / (original['id'] + '.yaml')).exists())
        self.assertEqual(git(self.root, 'status', '--porcelain').stdout, before)
        self.assertFalse(git(self.root, 'ls-files').stdout)

    def test_migration_conflict_leaves_local_authoritative(self):
        original = add(self.project, REQUEST)
        store = self.project.git_store('origin')
        remote_record = dict(original, title='Remote edit')
        commit = store.work_commit(None, {original['id']: remote_record}, 'Remote edit', original['id'])
        store.command('push', store.remote, commit + ':refs/heads/devthread/work')
        preview = migrate(self.project, 'origin')
        self.assertEqual(preview['conflicts'], [original['id']])
        with self.assertRaises(Error) as raised:
            migrate(self.project, 'origin', apply=True)
        self.assertEqual(raised.exception.code, 'CONFLICT')
        self.assertEqual(self.project.store().read('local', original['id'])['title'], REQUEST['title'])
        self.assertEqual(store.read(store.sync(), original['id'])['title'], 'Remote edit')

    def test_migration_lost_response_fences_local_writes_until_reconciled(self):
        from unittest.mock import patch
        from devthread.core import Store
        original = add(self.project, REQUEST)
        sync = Store.sync
        calls = 0

        def interrupted(store):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise Error('OFFLINE', 'Lost response during remote confirmation')
            return sync(store)

        with patch.object(Store, 'sync', interrupted), self.assertRaises(Error):
            migrate(self.project, 'origin', apply=True)
        self.assertEqual(self.project.store().read('local', original['id'])['id'], original['id'])
        with self.assertRaises(Error) as blocked:
            add(self.project, REQUEST)
        self.assertEqual(blocked.exception.code, 'MIGRATION_PENDING')
        result = migrate(self.project, 'origin', apply=True)
        self.assertEqual(result['already_present'], [original['id']])
        self.assertEqual(self.project.store().read(result['tip'], original['id'])['id'], original['id'])

    def test_publication_and_integration_are_separate_verified_stages(self):
        config = self.project.config()
        config.update(work_storage='git', share_work=True, integration_branch='main',
                      checks=[[sys.executable, '-c', 'assert True']])
        self.project.config_path.write_text(dump(config))
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-m', 'Verified source')
        work = add(self.project, REQUEST)
        work = transition(self.project, work['id'], 1, 'claim', {'session': 'native'})
        self.assertEqual(quality(self.project, work['id'], 'native')['exit_code'], 0)
        work = transition(self.project, work['id'], 2, 'complete',
                          {'session': 'native', 'summary': 'Done', 'acceptance_evidence': ['Observed']})
        self.assertFalse(work['result']['code_published'])
        git(self.root, 'push', 'origin', 'main')
        work = record(self.project, work['id'], 3, 'refs/heads/main')
        self.assertTrue(work['result']['code_published'])
        self.assertFalse(work['result']['integrated'])
        work = record(self.project, work['id'], 4, 'refs/heads/main', integrate=True)
        self.assertTrue(work['result']['integrated'])
        self.assertEqual(work['result']['integration']['verification']['exit_code'], 0)
        self.assertEqual(len(self.project.store().history(work['id'], 5)), 5)

    def test_squashed_commit_requires_matching_change_and_target_checks(self):
        config = self.project.config()
        config.update(work_storage='git', share_work=True, integration_branch='main',
                      checks=[[sys.executable, '-c', 'assert True']])
        self.project.config_path.write_text(dump(config))
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-m', 'Base')
        git(self.root, 'push', 'origin', 'main')
        git(self.root, 'checkout', '-b', 'feature')
        work = add(self.project, REQUEST)
        work = transition(self.project, work['id'], 1, 'claim', {'session': 'native'})
        (self.root / 'feature.txt').write_text('Implemented\n')
        git(self.root, 'add', 'feature.txt')
        git(self.root, 'commit', '-m', 'Change feature')
        quality(self.project, work['id'], 'native')
        work = transition(self.project, work['id'], 2, 'complete',
                          {'session': 'native', 'summary': 'Done', 'acceptance_evidence': ['Observed']})
        git(self.root, 'checkout', 'main')
        git(self.root, 'merge', '--squash', 'feature')
        git(self.root, 'commit', '-m', 'Squashed', '-m', 'DevThread-Work: ' + work['id'])
        git(self.root, 'push', 'origin', 'main')
        work = record(self.project, work['id'], 3, 'refs/heads/main', integrate=True)
        self.assertEqual(work['result']['publication']['linkage']['method'], 'exact_patch')
        self.assertTrue(work['result']['integrated'])

    def test_feature_context_ignores_unrelated_commit(self):
        from devthread import context
        (self.root / 'feature.txt').write_text('Feature')
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-m', 'Base')
        context.save(self.project, 'features/example', {'summary': 'Feature', 'refs': ['feature.txt'], 'paths': []})
        (self.root / 'unrelated.txt').write_text('Unrelated')
        git(self.root, 'add', 'unrelated.txt')
        git(self.root, 'commit', '-m', 'Unrelated')
        current = context.inspect(self.project, 'features/example')['areas']['features/example']
        self.assertTrue(current['head_changed'])
        self.assertEqual(current['freshness'], 'verified')
        (self.root / 'feature.txt').write_text('Changed')
        self.assertEqual(context.inspect(self.project, 'features/example')['areas']['features/example']['freshness'], 'needs_review')
        context.save(self.project, 'features/related', {'summary':'Related', 'refs':['feature.txt'], 'related_features':['features/example']})
        self.assertEqual(context.inspect(self.project, 'features/related')['areas']['features/related']['related_features'], ['features/example'])

    def test_git_detach_fences_other_clients_and_preserves_history(self):
        from devthread.migration import migrate_local
        config = self.project.config()
        config.update(work_storage='git', share_work=True)
        self.project.config_path.write_text(dump(config))
        work = add(self.project, REQUEST)
        work = transition(self.project, work['id'], 1, 'edit', {'title':'Edited'})
        shared = self.project.store()
        self.assertFalse(migrate_local(self.project)['applied'])
        self.assertTrue(migrate_local(self.project, apply=True)['applied'])
        self.assertEqual([row['revision'] for row in self.project.store().history(work['id'], 10)], [2, 1])
        with self.assertRaises(Error):
            shared.mutate(work['id'], 2, lambda row: row)

    def test_rebase_with_multiple_work_trailers(self):
        config = self.project.config()
        config.update(work_storage='git', share_work=True, integration_branch='main',
                      checks=[[sys.executable, '-c', 'assert True']])
        self.project.config_path.write_text(dump(config))
        git(self.root, 'add', '.')
        git(self.root, 'commit', '-m', 'Base')
        git(self.root, 'push', 'origin', 'main')
        git(self.root, 'checkout', '-b', 'feature')
        works = [add(self.project, dict(REQUEST, title=title)) for title in ('One', 'Two')]
        for row in works:
            transition(self.project, row['id'], 1, 'claim', {'session': row['id']})
        (self.root / 'feature.txt').write_text('Shared feature\n')
        git(self.root, 'add', 'feature.txt')
        git(self.root, 'commit', '-m', 'Combined work', '-m', '\n'.join('DevThread-Work: ' + row['id'] for row in works))
        for row in works:
            quality(self.project, row['id'], row['id'])
            transition(self.project, row['id'], 2, 'complete', {'session': row['id'], 'summary':'Done', 'acceptance_evidence':['Observed']})
        git(self.root, 'checkout', 'main')
        (self.root / 'unrelated.txt').write_text('Unrelated\n')
        git(self.root, 'add', 'unrelated.txt')
        git(self.root, 'commit', '-m', 'Main advanced')
        git(self.root, 'checkout', 'feature')
        git(self.root, 'rebase', 'main')
        git(self.root, 'checkout', 'main')
        git(self.root, 'merge', '--ff-only', 'feature')
        git(self.root, 'push', 'origin', 'main')
        for row in works:
            result = record(self.project, row['id'], 3, 'refs/heads/main', integrate=True)
            self.assertEqual(result['result']['publication']['linkage']['method'], 'exact_patch')
            self.assertTrue(result['result']['integrated'])


class TeamActivity(unittest.TestCase):
    def test_minimum_activity_and_expiry(self):
        row = {'agent': 'codex', 'session': 'native', 'activity': 'tool_finished',
               'last_log_write': '2026-12-15T12:00:00Z', 'usage': {'input_tokens': 8, 'sensitive': 81},
               'prompt': '/private/example', 'owner': 'untrusted'}
        presence = Presence()
        presence.update('Authenticated member', [row])
        data = presence.list([])
        serialized = json.dumps(data)
        self.assertEqual(data[0]['usage'], {'input_tokens': 8})
        self.assertEqual(data[0]['member'], 'Authenticated member')
        for value in ('native', '/private/example', 'untrusted', 'sensitive'):
            self.assertNotIn(value, serialized)
        self.assertNotIn('prompt', sanitize([row])[0])
        _, sessions = presence.members['Authenticated member']
        presence.members['Authenticated member'] = (-100, sessions)
        self.assertEqual(presence.list([]), [])

    def test_relay_separates_publisher_and_work_access(self):
        from email.message import Message
        from io import BytesIO
        from types import SimpleNamespace
        from unittest.mock import patch
        from devthread.dashboard import create_server

        publisher = 'publisher-token-for-test-only'
        view = {'recorded_work': [], 'sessions': []}
        with patch.dict('os.environ', {'DEVTHREAD_TEAM_PUBLISHERS': json.dumps({'Member': publisher})}), \
                patch('devthread.dashboard.ThreadingHTTPServer', side_effect=lambda address, handler: handler), \
                patch('devthread.dashboard.work_view', return_value=view):
            handler, admin = create_server(None, team=True)
            request = object.__new__(handler)
            request.server = SimpleNamespace(server_port=48191)
            request.headers = Message()
            request.headers['Host'] = '127.0.0.1:48191'
            request.headers['Content-Type'] = 'application/json'
            body = json.dumps([{'agent': 'codex', 'session': 'session', 'activity': 'started',
                                'last_log_write': '2026-12-15T12:00:00Z'}]).encode()
            request.headers['Content-Length'] = str(len(body))
            request.rfile = BytesIO(body)
            request.path = '/api/activity'
            responses = []
            request.output = lambda status, data, **options: responses.append((status, data))
            request.do_POST()
            self.assertEqual(responses[-1][0], 401)
            request.headers['Authorization'] = 'Bearer ' + publisher
            request.do_POST()
            self.assertEqual(responses[-1][0], 200)
            request.path = '/api/view'
            request.do_GET()
            self.assertEqual(responses[-1][0], 401)
            request.headers.replace_header('Authorization', 'Bearer ' + admin)
            request.do_GET()
            self.assertEqual(responses[-1][1]['sessions'][0]['member'], 'Member')
