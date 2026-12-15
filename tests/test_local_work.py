"""Automatic durable local work without a remote, including non-Git folders."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from devthread.core import Project, LocalStore, Error, add, transition, quality, git, dump, decode
from devthread.install import init

PAYLOAD = {'title': 'Local task', 'requirements': {'purpose': 'Persist work', 'items': ['Save locally'], 'acceptance': ['Verification passes']}}

class LocalWork(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        (self.root / 'source.txt').write_text('local source\n')

    def tearDown(self):
        self.tmp.cleanup()

    def initialize(self, with_git=False, share=True):
        if with_git:
            git(self.root, 'init', '-b', 'main')
            git(self.root, 'config', 'user.name', 'LocalDeveloper')
        result = init(self.root, 'origin', ['codex'], share)
        self.assertEqual(result['work_connection']['storage'], 'local')
        project = Project(self.root)
        config = project.config()
        config['checks'] = [[sys.executable, '-c', "assert open('source.txt').read() == 'local source\\n'"]]
        project.config_path.write_text(dump(config))
        return project

    def claim(self, project):
        work = add(project, PAYLOAD)
        return transition(project, work['id'], 1, 'claim', {'session': 'local-session'})

    def complete(self, project, work):
        return transition(project, work['id'], work['revision'], 'complete', {'session': 'local-session', 'summary': 'Verified local work', 'acceptance_evidence': ['Real local check passed']})

    def test_non_git_full_lifecycle_survives_restart(self):
        project = self.initialize()
        self.assertFalse((self.root / '.git').exists())
        work = self.claim(project)
        self.assertEqual(work['storage'], 'local')
        self.assertFalse(work['shared'])
        self.assertEqual(quality(project, work['id'], 'local-session')['exit_code'], 0)
        completed = self.complete(project, work)
        self.assertEqual(completed['status'], 'completed')
        fresh = Project(self.root)
        self.assertEqual(fresh.store().read(fresh.store().sync(), work['id']), completed)
        saved = self.root / '.devthread/local/works' / (work['id'] + '.yaml')
        self.assertEqual(decode(saved.read_text())['status'], 'completed')
        self.assertEqual(os.stat(saved).st_mode & 0o777, 0o600)
        self.assertEqual((self.root / 'source.txt').read_text(), 'local source\n')

    def test_local_git_without_remote_never_pushes(self):
        project = self.initialize(with_git=True)
        self.assertIsInstance(project.store(), LocalStore)
        with patch('devthread.core.subprocess.run', wraps=subprocess.run) as run:
            work = self.claim(project)
        calls = [call.args[0] for call in run.call_args_list]
        self.assertFalse(any('push' in argv or 'fetch' in argv or 'ls-remote' in argv for argv in calls))
        self.assertEqual(work['ownership']['owner'], 'LocalDeveloper')
        self.assertEqual(git(self.root, 'ls-files', '--others', '--exclude-standard').stdout.decode().count('.devthread/local'), 0)

    def test_new_remote_does_not_hide_or_upload_local_work(self):
        project = self.initialize(with_git=True)
        work = add(project, PAYLOAD)
        git(self.root, 'remote', 'add', 'origin', 'https://example.invalid/no-auto-upload.git')
        fresh = Project(self.root)
        self.assertIsInstance(fresh.store(), LocalStore)
        self.assertEqual(fresh.store().read('local', work['id'])['title'], PAYLOAD['title'])

    def test_shared_project_losing_remote_does_not_fallback(self):
        project = self.initialize(with_git=True)
        config = project.config()
        config.update(work_storage='git', share_work=True)
        project.config_path.write_text(dump(config))
        with self.assertRaises(Error) as caught:
            project.store()
        self.assertEqual(caught.exception.code, 'REMOTE')

    def test_same_work_concurrent_local_claim_one_winner(self):
        project = self.initialize()
        work = add(project, PAYLOAD)
        def take(session):
            try:
                return transition(Project(self.root), work['id'], 1, 'claim', {'session': session})['status']
            except Error as exc:
                return exc.code
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(take, ['one', 'two']))
        self.assertEqual(sorted(outcomes), ['CONFLICT', 'in_progress'])

    def test_failed_local_validation_blocks_completion(self):
        project = self.initialize()
        work = self.claim(project)
        (self.root / 'source.txt').write_text('broken')
        self.assertEqual(quality(project, work['id'], 'local-session')['exit_code'], 1)
        with self.assertRaises(Error) as caught:
            self.complete(project, work)
        self.assertEqual(caught.exception.code, 'QUALITY')
        self.assertEqual(project.store().read('local', work['id'])['status'], 'in_progress')

    def test_local_changes_do_not_invalidate_verification(self):
        project = self.initialize()
        work = self.claim(project)
        quality(project, work['id'], 'local-session')
        add(project, PAYLOAD)  # Management-only file writes do not change source fingerprint.
        self.assertEqual(self.complete(project, work)['status'], 'completed')

    def test_no_git_username_uses_explicit_local_os_identity(self):
        project = self.initialize()
        original = __import__('devthread.core', fromlist=['git']).git
        def configured(cwd, *args, **kwargs):
            if args[:2] == ('config', 'user.name'):
                return subprocess.CompletedProcess(args, 1, b'', b'')
            return original(cwd, *args, **kwargs)
        with patch('devthread.core.git', side_effect=configured), patch('devthread.core.getpass.getuser', return_value='LocalOSUser'):
            work = add(project, PAYLOAD)
        self.assertEqual(work['created_by'], 'LocalOSUser')

    def test_monitor_and_team_use_the_same_local_records(self):
        from devthread.views import work_view
        project = self.initialize()
        work = self.claim(project)
        monitor = work_view(project)
        self.assertEqual(monitor['recorded_work'][0]['id'], work['id'])
        self.assertEqual(monitor['recorded_work'][0]['recorded_session'], 'local-session')
        self.assertEqual(monitor['agent_activity'], 'unknown')
        team = subprocess.run([sys.executable, '-m', 'devthread.cli', '--project', str(self.root),
                               'team', '--json'], capture_output=True, text=True)
        self.assertEqual(team.returncode, 0, team.stderr)
        view = json.loads(team.stdout)['result']
        self.assertEqual(view['storage'], 'local')
        self.assertFalse(view['shared'])
        self.assertEqual(view['recorded_work'][0]['id'], work['id'])
        self.assertEqual(view['counts'], {'in_progress': 1})
        self.assertFalse((self.root / '.git').exists())

    def test_cli_local_registration(self):
        self.initialize()
        run = subprocess.run([sys.executable, '-m', 'devthread.cli', '--project', str(self.root), 'work', 'add', '--stdin'], input=json.dumps(PAYLOAD), capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)['result']['storage'], 'local')
