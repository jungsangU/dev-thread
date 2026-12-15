import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from devthread.core import Project, Store, Error, add, transition, quality, git, decode, dump, uuid7, identifier
from devthread.install import init, uninstall

class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.remote = self.base / 'remote.git'
        subprocess.run(['git', 'init', '--bare', str(self.remote)], check=True, capture_output=True)
        self.a = self.base / 'a'
        self.a.mkdir()
        git(self.a, 'init', '-b', 'main')
        git(self.a, 'config', 'user.name', 'Alice')
        git(self.a, 'config', 'user.email', 'alice@example.test')
        git(self.a, 'remote', 'add', 'origin', str(self.remote))
        (self.a / 'source.py').write_text('VALUE = 1\n')
        (self.a / '.gitignore').write_text('__pycache__/\n')
        git(self.a, 'add', '.')
        git(self.a, 'commit', '-m', 'fixture')
        git(self.a, 'push', 'origin', 'main')
        self.b = self.base / 'b'
        subprocess.run(['git', 'clone', '-b', 'main', str(self.remote), str(self.b)], check=True, capture_output=True)
        git(self.b, 'config', 'user.name', 'Bob')
        git(self.b, 'config', 'user.email', 'bob@example.test')
        for root in (self.a, self.b):
            init(root, 'origin', ['codex', 'claude'], True)
            p = Project(root)
            config = p.config()
            config['checks'] = [[sys.executable, '-c', 'import source; assert source.VALUE == 1']]
            p.config_path.write_text(dump(config))
        self.pa, self.pb = Project(self.a), Project(self.b)

    def tearDown(self):
        self.tmp.cleanup()

    def new(self, project=None):
        return add(project or self.pa, {'title': 'Fix source', 'requirements': {'purpose': 'Correct behavior', 'items': ['Preserve value'], 'acceptance': ['Value equals one']}})

    def claim(self, work=None, project=None, session='session-a'):
        work = work or self.new(project)
        return transition(project or self.pa, work['id'], work['revision'], 'claim', {'session': session})

    def complete(self, work):
        return transition(self.pa, work['id'], work['revision'], 'complete', {'session': 'session-a', 'summary': 'Implemented', 'acceptance_evidence': ['Actual assertion passed']})

    def error(self, code, function, *args, **kwargs):
        with self.assertRaises(Error) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_team_view_reads_shared_work_from_second_clone(self):
        from devthread.views import work_view
        work = self.claim(self.new())
        board = work_view(self.pb, team=True)
        self.assertEqual(board['recorded_work'][0]['id'], work['id'])
        self.assertEqual(board['counts'], {'in_progress': 1})
        self.assertEqual(board['agent_activity'], 'unknown')

    def test_register_only_and_other_clone(self):
        before = (self.a / 'source.py').read_bytes()
        work = self.new()
        self.assertEqual(work['status'], 'pending')
        self.assertNotIn('ownership', work)
        self.assertEqual(self.pb.store().read(self.pb.store().sync(), work['id'])['title'], 'Fix source')
        self.assertEqual(before, (self.a / 'source.py').read_bytes())

    def test_uuid_schema_duplicate_input(self):
        values = {uuid7() for _ in range(1000)}
        self.assertEqual(len(values), 1000)
        for value in values: identifier(value)
        self.error('INVALID', decode, 'a: 1\na: 2')
        self.error('INVALID', identifier, '../x')
        self.error('INVALID', add, self.pa, {'title': 'empty'})

    def test_git_index_worktree_config_preserved(self):
        (self.a / 'source.py').write_text('VALUE = 2\n')
        git(self.a, 'add', 'source.py')
        (self.a / 'source.py').write_text('VALUE = 3\n')
        (self.a / 'untracked').write_text('keep')
        def state():
            return [git(self.a, *args).stdout for args in [('status', '--porcelain', '-uall'), ('diff',), ('diff', '--cached'), ('config', '--local', '--list'), ('symbolic-ref', 'HEAD')]]
        before = state()
        self.claim()
        self.assertEqual(before, state())
        self.assertFalse((self.a / 'works').exists())

    def test_same_work_race_one_winner(self):
        work = self.new()
        def take(project):
            try: return self.claim(work, project)['ownership']['owner']
            except Error as exc: return exc.code
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(take, (self.pa, self.pb)))
        self.assertEqual(sum(v in ('Alice', 'Bob') for v in outcomes), 1, outcomes)
        self.assertIn('CONFLICT', outcomes)

    def test_independent_work_race_both_survive(self):
        one, two = self.new(), self.new(self.pb)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda args: self.claim(*args), [(one, self.pa), (two, self.pb)]))
        self.assertEqual(len(results), 2)
        self.assertEqual(len(self.pa.store().list()['works']), 2)

    def test_owner_and_session_fencing(self):
        work = self.claim()
        self.error('OWNER', transition, self.pb, work['id'], work['revision'], 'resume', {'session': 'b', 'previous_stopped': True})
        self.error('SESSION', transition, self.pa, work['id'], work['revision'], 'resume', {'session': 'new'})
        self.error('SESSION', transition, self.pa, work['id'], work['revision'], 'suspend', {'session': 'other', 'reason': 'pause'})
        resumed = transition(self.pa, work['id'], work['revision'], 'resume', {'session': 'new', 'previous_stopped': True})
        self.assertNotEqual(work['execution']['id'], resumed['execution']['id'])

    def test_suspend_and_no_code_return(self):
        work = self.claim()
        work = transition(self.pa, work['id'], work['revision'], 'suspend', {'session': 'session-a', 'reason': 'pause'})
        self.assertEqual(work['status'], 'suspended')
        work = transition(self.pa, work['id'], work['revision'], 'return', {'previous_stopped': True, 'no_code': True})
        self.assertEqual(work['status'], 'pending')
        self.assertNotIn('ownership', work)

    def test_return_changed_code_denied(self):
        work = self.claim()
        (self.a / 'source.py').write_text('VALUE = 9\n')
        self.error('UNSHARED_CODE', transition, self.pa, work['id'], work['revision'], 'return', {'previous_stopped': True, 'no_code': True})

    def test_quality_complete_terminal_immutable(self):
        work = self.claim()
        self.error('QUALITY', self.complete, work)
        self.assertEqual(quality(self.pa, work['id'], 'session-a')['exit_code'], 0)
        done = self.complete(work)
        self.assertEqual(done['status'], 'completed')
        self.assertFalse(done['result']['code_published'])
        self.assertFalse(done['result']['integrated'])
        self.error('STATE', transition, self.pa, done['id'], done['revision'], 'cancel', {'reason': 'no'})

    def test_failed_check_blocks_complete(self):
        work = self.claim()
        (self.a / 'source.py').write_text('VALUE = 9\n')
        self.assertEqual(quality(self.pa, work['id'], 'session-a')['exit_code'], 1)
        self.error('QUALITY', self.complete, work)

    def test_stale_check_blocks_complete(self):
        work = self.claim()
        quality(self.pa, work['id'], 'session-a')
        (self.a / 'untracked').write_text('new input')
        self.error('QUALITY', self.complete, work)

    def test_missing_checks_denied(self):
        work = self.claim()
        value = self.pa.config()
        value['checks'] = []
        self.pa.config_path.write_text(dump(value))
        self.error('QUALITY', quality, self.pa, work['id'], 'session-a')

    def test_offline_claim_denied_cached_list(self):
        work = self.new()
        self.remote.rename(self.base / 'disconnected.git')
        self.error('OFFLINE', self.claim, work)
        self.assertTrue(self.pa.store().list(cached=True)['cached'])

    def test_push_rejection_never_starts(self):
        work = self.new()
        hook = self.remote / 'hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)
        self.error('CONFLICT', self.claim, work)
        self.assertEqual(self.pb.store().read(self.pb.store().sync(), work['id'])['status'], 'pending')

    def test_lost_push_ack(self):
        work = self.new()
        original = Store.command
        def command(store, *args, **kwargs):
            result = original(store, *args, **kwargs)
            return subprocess.CompletedProcess(args, 1, b'', b'lost ack') if args[0] == 'push' else result
        with patch.object(Store, 'command', command):
            self.assertEqual(self.claim(work)['status'], 'in_progress')

    def test_unknown_push_resolves(self):
        work = self.new()
        original = Store.sync
        calls = [0]
        def sync(store):
            calls[0] += 1
            if calls[0] > 1: raise Error('OFFLINE', 'lost')
            return original(store)
        with patch.object(Store, 'sync', sync):
            self.error('UNRESOLVED', self.claim, work)
        self.assertEqual(self.pa.store().resolve(work['id'])['state'], 'accepted')

    def test_offline_complete_flush(self):
        work = self.claim()
        quality(self.pa, work['id'], 'session-a')
        moved = self.base / 'disconnected.git'
        self.remote.rename(moved)
        self.assertFalse(self.complete(work)['shared'])
        moved.rename(self.remote)
        from devthread.cli import main
        self.assertEqual(main(['--project', str(self.a), 'work', 'flush', work['id']]), 0)
        self.assertEqual(self.pa.store().read(self.pa.store().sync(), work['id'])['status'], 'completed')

    def test_existing_settings_uninstall(self):
        uninstall(self.a)
        (self.a / 'AGENTS.md').write_text('# Existing instructions\n')
        (self.a / '.devthread/config.yaml').unlink()
        init(self.a, 'origin', ['codex'], True)
        with (self.a / 'AGENTS.md').open('a') as stream: stream.write('User-added rule\n')
        self.assertTrue(uninstall(self.a)['uninstalled'])
        self.assertEqual((self.a / 'AGENTS.md').read_text(), '# Existing instructions\nUser-added rule\n')

    def test_modified_block_preserved(self):
        path = self.a / 'AGENTS.md'
        path.write_text(path.read_text().replace('Use existing project rules', 'User modified'))
        self.assertIn('AGENTS.md', uninstall(self.a)['preserved_instructions'])

    def test_existing_init_reuses(self):
        before = self.pa.config_path.read_bytes()
        self.assertTrue(init(self.a, 'origin', ['codex'], True)['existing'])
        self.assertEqual(before, self.pa.config_path.read_bytes())

    def test_no_terminal_output_shared(self):
        work = self.claim()
        quality(self.pa, work['id'], 'session-a')
        data = json.dumps(self.complete(work)['result']['verification'])
        for value in ('stdout', 'stderr', str(self.a)): self.assertNotIn(value, data)

if __name__ == '__main__': unittest.main()

class Extended(Integration):
    # This subclass defines only additional tests; inherited tests are excluded by load_tests below.
    def test_requirements_edit_invalidates_prior_checks(self):
        work = self.claim()
        quality(self.pa, work['id'], 'session-a')
        work = transition(self.pa, work['id'], work['revision'], 'edit', {'requirements': {'purpose': 'Changed', 'items': ['changed'], 'acceptance': ['different criterion']}})
        self.error('QUALITY', self.complete, work)
        self.assertTrue(work['needs_review'])

    def test_handoff_requires_published_code_and_recipient_checkout(self):
        # User-controlled source publication in an isolated fixture, never product source.
        for root in (self.a, self.b):
            git(root, 'add', '.')
            git(root, 'commit', '-m', 'fixture instructions')
        work = self.claim()
        git(self.a, 'push', 'origin', 'main')
        commit = git(self.a, 'rev-parse', 'HEAD').stdout.decode().strip()
        work = transition(self.pa, work['id'], work['revision'], 'handoff', {'previous_stopped': True, 'commit': commit, 'ref': 'refs/heads/main', 'remaining': 'Verify implementation', 'to': 'Bob'})
        self.error('UNSHARED_CODE', transition, self.pb, work['id'], work['revision'], 'accept', {'session': 'bob-session'})
        git(self.b, 'fetch', 'origin', 'main')
        git(self.b, 'checkout', '--detach', commit)
        accepted = transition(self.pb, work['id'], work['revision'], 'accept', {'session': 'bob-session'})
        self.assertEqual(accepted['ownership']['owner'], 'Bob')

    def test_uncommitted_handoff_denied(self):
        work = self.claim()
        self.error('UNSHARED_CODE', transition, self.pa, work['id'], work['revision'], 'handoff', {'previous_stopped': True, 'commit': 'fake', 'ref': 'refs/heads/main', 'remaining': 'more', 'to': 'Bob'})

    def test_non_boolean_resume_confirmation_denied(self):
        work = self.claim()
        self.error('SESSION', transition, self.pa, work['id'], work['revision'], 'resume', {'session': 'new', 'previous_stopped': 'false'})

    def test_deleted_shared_branch_detected(self):
        self.new()
        git(self.a, 'push', 'origin', ':devthread/work')
        self.error('HISTORY_CHANGED', self.pa.store().sync)

    def test_check_time_mutation_invalidates_result(self):
        work = self.claim()
        config = self.pa.config()
        config['checks'] = [[sys.executable, '-c', "open('source.py','a').write('# mutation')"]]
        self.pa.config_path.write_text(dump(config))
        result = quality(self.pa, work['id'], 'session-a')
        self.assertNotEqual(result['before'], result['after'])
        self.error('QUALITY', self.complete, work)

    def test_direct_initialization_without_sharing(self):
        uninstall(self.a)
        self.pa.config_path.unlink()
        init(self.a, 'origin', ['codex'], False)
        self.assertFalse(self.pa.config()['share_work'])
        self.assertEqual(self.pa.store().list()['storage'], 'local')
        self.assertEqual(self.new()['storage'], 'local')
        self.assertTrue((self.a / 'source.py').exists())

    def test_empty_greenfield_git(self):
        empty = self.base / 'greenfield'
        empty.mkdir()
        git(empty, 'init', '-b', 'main')
        git(empty, 'config', 'user.name', 'NewDeveloper')
        init(empty, 'origin', ['codex'], False)
        self.assertTrue((empty / '.devthread/config.yaml').exists())

    def test_cli_registration_stdin(self):
        payload = {'title': 'CLI task', 'requirements': {'purpose': 'CLI', 'items': ['Register'], 'acceptance': ['No code modified']}}
        run = subprocess.run([sys.executable, '-m', 'devthread.cli', '--project', str(self.a), 'work', 'add', '--stdin'], input=json.dumps(payload), text=True, capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)['result']['status'], 'pending')

    def test_no_code_return_after_resume_still_detects_implementation(self):
        work = self.claim()
        (self.a / 'source.py').write_text('VALUE = 9\n')
        work = transition(self.pa, work['id'], work['revision'], 'resume', {'previous_stopped': True, 'session': 'new'})
        self.error('UNSHARED_CODE', transition, self.pa, work['id'], work['revision'], 'return', {'previous_stopped': True, 'no_code': True})


def load_tests(loader, tests, pattern):
    suite = loader.loadTestsFromTestCase(Integration)
    suite.addTests(Extended(name) for name in Extended.__dict__ if name.startswith('test_'))
    return suite
