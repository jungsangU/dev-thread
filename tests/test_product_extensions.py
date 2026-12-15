import json
import os
from pathlib import Path
import re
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

    def observe(self, agent, rows, works=(), root=None):
        root = root or self.root
        home = Path(tempfile.mkdtemp(dir=self.root))
        if agent == 'codex':
            directory = home / 'sessions/2026/12/15'
            rows = [{'type': 'session_meta', 'payload': {'id': 'native', 'cwd': str(root)}}, *rows]
        else:
            directory = home / 'projects' / ''.join(c if c.isascii() and c.isalnum() else '-' for c in str(root))
            rows = [dict(row, sessionId='native', cwd=str(root)) for row in rows]
        directory.mkdir(parents=True)
        (directory / 'log.jsonl').write_text('\n'.join(map(json.dumps, rows)))
        with patch.dict(os.environ, {'CODEX_HOME': str(home), 'CLAUDE_CONFIG_DIR': str(home)}):
            result = sessions(root, list(works))
        self.assertEqual(len(result), 1)
        return result[0]

    @staticmethod
    def codex_item(**item):
        return {'type': 'event_msg', 'payload': {'type': 'item_completed', 'item': item}}

    def codex_work(self, verb, work_id, ok=True):
        output = json.dumps({'ok': True, 'result': {'schema_version': 1, 'id': work_id}} if ok
                            else {'ok': False, 'error': 'OWNER'})
        return self.codex_item(type='CommandExecution', command=['zsh', '-lc', f'./devthread work {verb} {work_id} --stdin'],
                               aggregated_output=output)

    def codex_edit(self, path='src/app.py'):
        return self.codex_item(type='FileChange', status='completed', changes={str(self.root / path): {}})

    def test_session_mode_follows_confirmed_claims_and_project_edits(self):
        work = {'id': '01a279d9-678d-7c20-9ffe-7a25866f574a', 'owner': 'Developer', 'recorded_session': 'custom-token'}
        claim, done = self.codex_work('claim', work['id']), self.codex_work('complete', work['id'])
        edit = self.codex_edit()
        check = self.codex_item(type='CommandExecution', aggregated_output='',
                                command=[f"./devthread quality run {work['id']} --session s"])
        unconfirmed = self.codex_item(type='CommandExecution', aggregated_output='',
                                      command=[f"./devthread work claim {work['id']} --stdin | tail -0"])
        for rows, mode in [
            ([edit], 'direct'),
            ([], 'unknown'),
            ([self.codex_edit('.devthread/context.yaml')], 'unknown'),
            ([self.codex_edit('../elsewhere.py')], 'unknown'),
            ([claim, edit], 'managed'),
            ([claim, edit, done], 'managed'),
            ([claim, edit, done, edit], 'mixed'),
            ([claim, check], 'managed'),
            ([self.codex_work('claim', work['id'], ok=False), edit], 'direct'),
            ([unconfirmed, edit], 'unknown'),
        ]:
            with self.subTest(mode=mode, rows=len(rows)):
                observed = self.observe('codex', rows, [work])
                self.assertEqual(observed['mode'], mode)
                self.assertEqual(observed['work_id'], work['id'] if mode in ('managed', 'mixed') else None)
        self.assertEqual(self.observe('codex', [edit])['activity'], 'patch_applied')
        self.assertEqual(self.observe('codex', [check])['activity'], 'check_run')
        recorded = self.observe('codex', [edit], [dict(work, recorded_session='native')])
        self.assertEqual((recorded['mode'], recorded['work_id']), ('managed', work['id']))

    def test_monitor_steps_name_files_and_commands_without_arguments(self):
        from devthread.steps import command_label
        for command, label in [
            ('cd app && API_KEY=hunter2 npm run test:unit -- --token hunter2', 'npm run test:unit'),
            ("curl -H 'Authorization: hunter2; x' https://host/?k=hunter2 | jq .", 'curl, jq'),
            ('echo "a; hunter2 b" && .venv/bin/python3.12 -m unittest discover', 'python -m unittest'),
            ("cat > x.py <<'E'\nhunter2 = 1\nE", 'cat'),
            ("cat > x.py <<'E'\nhunter2 x\nE\nnpm test <<E\nhunter2\nE", 'cat, npm test'),
            ('git commit -m "fix; hunter2" ; git push', 'git commit, git push'),
            ('mytool "unterminated; hunter2', 'mytool'),
            ('', None),
        ]:
            with self.subTest(command=command):
                self.assertEqual(command_label(command), label)
        observed = self.observe('codex', [
            self.codex_edit(), self.codex_edit(), self.codex_edit('../secret-place.py'),
            self.codex_item(type='CommandExecution', command=['zsh', '-lc', 'npm test -- hunter2'], status='failed',
                            parsed_cmd=[{'type': 'unknown', 'cmd': 'hunter2'}], aggregated_output='hunter2'),
            self.codex_item(type='CommandExecution', command=['zsh', '-lc', 'rg hunter2 src'], status='completed',
                            cwd=str(self.root), parsed_cmd=[{'type': 'search', 'query': 'hunter2', 'path': 'src'}]),
        ])
        self.assertEqual([(row['kind'], row['target'], row['state'], row['count']) for row in observed['steps']],
                         [('edit', 'src/app.py', 'done', 2), ('edit', None, 'done', 1),
                          ('test', 'npm test', 'failed', 1), ('search', 'src', 'done', 1)])
        self.assertEqual(observed['edited_files'], [{'path': 'src/app.py', 'edits': 2}])
        for private in ('hunter2', 'secret-place'):
            self.assertNotIn(private, json.dumps(observed))

    def test_claude_steps_show_what_is_running_and_the_current_plan(self):
        def use(call, name, **value):
            return {'type': 'assistant', 'timestamp': '2026-12-15T00:00:00Z', 'message': {'content': [
                {'type': 'tool_use', 'id': call, 'name': name, 'input': value}]}}
        rows = [use('a', 'TaskUpdate', taskId='1', status='in_progress', activeForm='로그인 검증 추가'),
                use('b', 'Bash', command='./run.sh; npm run build --key hunter2 --config app.config.js secret.env', description='배포용 빌드')]
        for name in ('app.config.js', 'run.sh'):
            (self.root / name).write_text('')
        observed = self.observe('claude', rows)
        self.assertEqual(observed['plan'], '로그인 검증 추가')
        self.assertEqual(observed['steps'], [{'kind': 'run', 'target': 'run.sh, npm run build', 'state': 'running',
                                              'at': '2026-12-15T00:00:00Z', 'count': 1, 'note': '배포용 빌드',
                                              'files': ['app.config.js']}])
        for private in ('hunter2', 'secret.env'):
            self.assertNotIn(private, json.dumps(observed))
        rows += [{'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'b', 'is_error': True}]}},
                 use('c', 'TaskUpdate', taskId='1', status='completed')]
        observed = self.observe('claude', rows)
        self.assertEqual((observed['plan'], observed['steps'][0]['state']), (None, 'failed'))

        from devthread.views import work_view
        with patch('devthread.views.sessions', return_value=[dict(observed, usage=None)]):
            self.assertIn('steps', work_view(self.project)['sessions'][0])
            self.assertNotIn('steps', work_view(self.project, team=True)['sessions'][0])

    def test_open_claude_sessions_come_from_live_processes(self):
        import subprocess
        import sys
        from devthread.observation import open_claude_sessions
        registry = self.root / 'registry'
        self.assertIsNone(open_claude_sessions(registry, self.root.resolve()))
        registry.mkdir()
        ended = subprocess.Popen([sys.executable, '-c', ''])
        ended.wait()
        for name, pid, cwd in [('mine', os.getpid(), self.root), ('ended', ended.pid, self.root), ('other', os.getpid(), self.root / 'x')]:
            (registry / f'{name}.json').write_text(json.dumps(
                {'pid': pid, 'sessionId': name, 'cwd': str(cwd), 'status': 'idle', 'updatedAt': 1797340429036, 'name': 'private title'}))
        (registry / 'broken.json').write_text('{')
        self.assertEqual(open_claude_sessions(registry, self.root.resolve()), {'mine': {'status': 'idle', 'seen': 1797340429.036}})
        if sys.platform == 'darwin':  # the number was reused by a later process
            row = json.loads((registry / 'mine.json').read_text())
            (registry / 'mine.json').write_text(json.dumps(dict(row, procStart='Mon Jan  1 00:00:00 2001')))
            self.assertEqual(open_claude_sessions(registry, self.root.resolve()), {})

    def test_truncated_log_does_not_prove_direct_development(self):
        filler = {'type': 'event_msg', 'payload': {'type': 'other', 'text': 'x' * 2000}}
        with patch('devthread.observation.SCAN_BYTES', 1500):
            self.assertEqual(self.observe('codex', [filler, self.codex_edit()])['mode'], 'unknown')

    def test_claude_session_is_observed_in_a_non_ascii_project_path(self):
        root = self.root / '개발 앱'
        root.mkdir()
        rows = [
            {'type': 'assistant', 'message': {'content': [
                {'type': 'tool_use', 'id': 'a', 'name': 'Write', 'input': {'file_path': str(root / 'a.py'), 'content': 'secret'}}]}},
            {'type': 'user', 'message': {'content': [
                {'type': 'tool_result', 'tool_use_id': 'a', 'content': 'written'}]}},
        ]
        observed = self.observe('claude', rows, root=root)
        self.assertEqual((observed['mode'], observed['activity']), ('direct', 'tool_finished'))
        self.assertNotIn('secret', json.dumps(observed))
        rows[1]['message']['content'][0]['is_error'] = True
        self.assertEqual(self.observe('claude', rows, root=root)['mode'], 'unknown')

    def test_published_activity_keeps_mode_without_unlinked_managed_claims(self):
        from devthread.activity import sanitize
        row = {'agent': 'codex', 'session': 's', 'activity': 'started', 'last_log_write': '2026-12-15T00:00:00+00:00'}
        work_id = '01a279d9-678d-7c20-9ffe-7a25866f574a'
        for mode, linked, expected in [('direct', None, 'direct'), ('managed', None, 'unknown'),
                                       ('mixed', work_id, 'mixed'), (None, work_id, 'managed'), ('<b>', None, 'unknown')]:
            self.assertEqual(sanitize([dict(row, mode=mode, work_id=linked)])[0]['mode'], expected)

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
        with patch('devthread.dashboard.ThreadingHTTPServer', side_effect=lambda address, handler: handler):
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

    def test_web_opens_the_complete_address_unless_declined(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from devthread import dashboard
        server = MagicMock(server_port=48191)
        with patch.object(dashboard, 'create_server', return_value=(server, 'key')), \
                patch.object(dashboard, 'has_browser', return_value=True), patch('builtins.print'), \
                patch.object(dashboard, 'webbrowser', SimpleNamespace(open=MagicMock())) as browser:
            dashboard.serve(self.project, open_browser=False)
            browser.open.assert_not_called()
            dashboard.serve(self.project)
            browser.open.assert_called_once_with('http://127.0.0.1:48191/#key')

    def test_idle_browser_connection_does_not_stall_team_web(self):
        import socket
        import threading
        from urllib.request import urlopen
        from devthread.dashboard import create_server
        try:
            server, _ = create_server(self.project, team=True)
        except PermissionError:
            self.skipTest('Loopback binding is not permitted here')
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            with socket.create_connection(server.server_address):
                with urlopen(f'http://127.0.0.1:{server.server_port}/', timeout=3) as response:
                    self.assertEqual(response.status, 200)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_web_serves_only_packaged_page_files(self):
        from types import SimpleNamespace
        from devthread.dashboard import WEB, create_server
        for team, name in ((True, 'team'), (False, 'monitor')):
            with patch('devthread.dashboard.ThreadingHTTPServer', side_effect=lambda address, handler: handler):
                handler, _ = create_server(self.project, team=team)
            request = object.__new__(handler)
            request.server = SimpleNamespace(server_port=48191)
            request.headers = {'Host': '127.0.0.1:48191'}
            responses = []
            request.output = lambda status, value, **options: responses.append((status, value, options))

            def get(path):
                request.path = path
                request.do_GET()
                return responses[-1]

            status, page, _ = get('/')
            self.assertEqual((status, page), (200, (WEB / (name + '.html')).read_bytes()))
            pending = {'/' + name + '.css', '/' + name + '.js', '/common.js', '/theme.css'}
            self.assertTrue(all(path.encode() in page for path in pending))
            for path in sorted(pending):
                status, body, _ = get(path)
                self.assertEqual(status, 200)
                for asset in re.findall(rb'["\'](/[a-z-]+\.(?:webp|png))["\']', body):
                    status, _, options = get(asset.decode())
                    self.assertEqual(status, 200)
                    self.assertTrue(options['content_type'].startswith('image/'))
            for path in ('/../dashboard.py', '/web/team.js', '/team.html', '/%2e%2e/core.py'):
                self.assertEqual(get(path)[0], 404)

    def test_team_web_registers_and_edits_local_work_with_revision_checks(self):
        from email.message import Message
        from io import BytesIO
        from types import SimpleNamespace
        from devthread.dashboard import create_server

        with patch('devthread.dashboard.ThreadingHTTPServer', side_effect=lambda address, handler: handler):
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
