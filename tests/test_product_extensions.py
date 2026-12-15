import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from devthread.core import Project, add, git
from devthread.context import candidates, inspect, save
from devthread.install import init
from devthread.observation import sessions
from devthread.parallel import plan


class ProductExtensions(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        (self.root / 'README.md').write_text('Project description')
        git(self.root, 'init', '-b', 'main')
        git(self.root, 'config', 'user.name', 'Developer')
        git(self.root, 'config', 'user.email', 'developer@example.test')
        git(self.root, 'add', 'README.md')
        git(self.root, 'commit', '-m', 'initial project')
        init(self.root, 'origin', ['codex'], False)
        self.project = Project(self.root)

    def test_context_reuses_documents_and_detects_uncommitted_changes(self):
        self.assertIn('README.md', candidates(self.project)['candidate_documents'])
        save(self.project, 'project', {'refs': ['README.md']})
        self.assertTrue(candidates(self.project)['reusable_context'])
        self.assertEqual(inspect(self.project)['areas']['project']['freshness'], 'verified')
        (self.root / 'README.md').write_text('Changed')
        state = inspect(self.project, 'project')['areas']['project']
        self.assertEqual(state['freshness'], 'needs_review')
        self.assertIn('README.md', state['changed_paths'])
        self.assertEqual(inspect(self.project)['areas']['features']['freshness'], 'unknown')

    def test_parallel_preview_leaves_selected_work_pending(self):
        def register(title, paths, dependencies=()):
            return add(self.project, {'title': title, 'requirements': {'purpose': title, 'items': ['Implement'],
                                       'acceptance': ['Verify']}, 'scope': {'paths': paths, 'dependencies': list(dependencies)}})
        one = register('Project', ['src'])
        two = register('Feature', ['src/nested.py'], [one['id']])
        result = plan(self.project, [], all_pending=True)['work']
        self.assertEqual(result[two['id']]['overlaps'][0]['id'], one['id'])
        self.assertEqual(result[two['id']]['unresolved_dependencies'], [one['id']])
        self.assertTrue(all(w['status'] == 'pending' for w in self.project.store().list()['works']))

    def test_observation_keeps_matching_usage_and_excludes_messages(self):
        codex = self.root / 'fixture-codex'
        directory = codex / 'sessions/2026/12/15'
        directory.mkdir(parents=True)
        claude = self.root / 'fixture-claude'
        (directory / 'mine.jsonl').write_text('\n'.join(map(json.dumps, [
            {'type': 'session_meta', 'payload': {'id': 'native-session', 'cwd': str(self.root)}},
            {'type': 'event_msg', 'payload': {'type': 'exec_command_end', 'output': 'secret test output'}},
            {'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {'total_token_usage': {'input_tokens': 8}}}},
        ])))
        (directory / 'other.jsonl').write_text(json.dumps(
            {'type': 'session_meta', 'payload': {'id': 'other', 'cwd': str(self.root / 'different')}}))
        with patch.dict(os.environ, {'CODEX_HOME': str(codex), 'CLAUDE_CONFIG_DIR': str(claude)}):
            result = sessions(self.root, [{'recorded_session': 'native-session', 'id': 'work', 'owner': 'Developer'}])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['usage'], {'input_tokens': 8})
        self.assertEqual(result[0]['work_id'], 'work')
        self.assertNotIn('secret test output', json.dumps(result))

    def test_team_web_requires_token_and_writes_the_shared_work_store(self):
        from email.message import Message
        from io import BytesIO
        from types import SimpleNamespace
        from devthread.dashboard import create_server

        remote = self.root / 'test-remote.git'
        git(self.root, 'init', '--bare', str(remote))
        git(self.root, 'remote', 'add', 'origin', str(remote))
        from devthread.core import dump
        config = self.project.config()
        config.update(work_storage='git', share_work=True)
        self.project.config_path.write_text(dump(config))
        with patch('devthread.dashboard.HTTPServer', side_effect=lambda address, handler: handler):
            handler, token = create_server(self.project, team=True)
        request = object.__new__(handler)
        request.server = SimpleNamespace(server_port=48191)
        request.headers = Message()
        request.headers['Host'] = '127.0.0.1:48191'
        request.path = '/api/work'
        responses = []
        request.output = lambda status, value, **options: responses.append((status, value))
        request.do_POST()
        self.assertEqual(responses[-1][0], 401)
        request.headers['Authorization'] = 'Bearer ' + token
        request.headers['Content-Type'] = 'application/json'
        payload = json.dumps({'title': 'From Team', 'requirements': {
            'purpose': 'Shared testing', 'items': ['Implement'], 'acceptance': ['Verify']}}).encode()
        request.headers['Content-Length'] = str(len(payload))
        request.rfile = BytesIO(payload)
        request.do_POST()
        self.assertEqual(responses[-1][0], 200)
        work_id = responses[-1][1]['id']
        store = self.project.store()
        self.assertEqual(store.read(store.sync(), work_id)['title'], 'From Team')

    def test_team_web_registers_and_edits_local_work_with_revision_checks(self):
        from email.message import Message
        from io import BytesIO
        from types import SimpleNamespace
        from devthread.dashboard import create_server

        with patch('devthread.dashboard.HTTPServer', side_effect=lambda address, handler: handler):
            handler, token = create_server(self.project, team=True)
        request = object.__new__(handler)
        request.server = SimpleNamespace(server_port=48191)
        request.headers = Message()
        request.headers['Host'] = '127.0.0.1:48191'
        request.headers['Authorization'] = 'Bearer ' + token
        responses = []
        request.output = lambda status, value, **options: responses.append((status, value))

        def write(values):
            payload = json.dumps(values).encode()
            request.path = '/api/work'
            del request.headers['Content-Length']
            request.headers['Content-Length'] = str(len(payload))
            request.rfile = BytesIO(payload)
            request.do_POST()
            return responses[-1]

        request.headers['Content-Type'] = 'application/json'
        requirements = {'purpose': 'Local testing', 'items': ['Implement'], 'acceptance': ['Verify']}
        status, created = write({'title': 'From local Team', 'requirements': requirements})
        self.assertEqual(status, 200)
        work_id = created['id']
        edit = {'id': work_id, 'revision': created['revision'], 'title': 'Updated in Team', 'requirements': requirements}
        self.assertEqual(write(edit)[0], 200)
        self.assertEqual(write(dict(edit, title='Stale edit'))[0], 409)

        fresh = Project(self.root)
        store = fresh.store()
        saved = store.read(store.sync(), work_id)
        self.assertEqual(saved['title'], 'Updated in Team')
        self.assertFalse(saved['shared'])
        self.assertTrue((self.root / '.devthread/local/works' / (work_id + '.yaml')).is_file())
        request.path = '/api/view'
        request.do_GET()
        status, view = responses[-1]
        self.assertEqual(status, 200)
        self.assertFalse(view['shared'])
        self.assertEqual(view['recorded_work'][0]['id'], work_id)
