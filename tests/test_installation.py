import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from devthread.cli import parser, execute
from devthread.core import git

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('bootstrap', ROOT / 'scripts/install.py')
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)

class Installation(unittest.TestCase):
    def test_project_install_run_update_and_uninstall_without_path(self):
        with tempfile.TemporaryDirectory(prefix='devthread install ') as directory:
            base = Path(directory)
            target, cache = base / '앱 프로젝트', base / 'cache'
            target.mkdir()
            git(target, 'init', '-b', 'main')
            git(target, 'config', 'user.name', 'InstallationTest')
            (target / 'AGENTS.md').write_text('# Existing app rules\n')
            profile = base / '.zshrc'
            profile.write_text('unchanged shell profile\n')
            command = [sys.executable, str(ROOT / 'devthread'), 'install', '--project', str(target), '--cache', str(cache), '--agent', 'codex', '--no-share-work', '--yes', '--offline']
            run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=90)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn(str(target), run.stdout)
            self.assertIn(str(cache), run.stdout)
            self.assertIn('$dev-thread init', run.stdout)
            skill = target / '.agents/skills/dev-thread/SKILL.md'
            self.assertIn('name: dev-thread', skill.read_text())
            self.assertIn('./devthread init', skill.read_text())
            self.assertFalse((target / '.claude/skills/dev-thread').exists())
            env = os.environ.copy()
            env['PATH'] = '/usr/bin:/bin'
            # No activated venv or global executable. The project command pins its interpreter.
            start = subprocess.run([str(target / 'devthread'), 'init'], cwd=base, env=env, capture_output=True, text=True)
            self.assertEqual(start.returncode, 0, start.stderr)
            self.assertTrue(json.loads(start.stdout)['result']['existing'])
            self.assertIn('Core command: `./devthread`', (target / 'AGENTS.md').read_text())
            self.assertIn('`./devthread --help`', (target / '.devthread/agent-guide.md').read_text())
            self.assertTrue((target / 'AGENTS.md').read_text().startswith('# Existing app rules\n'))
            self.assertEqual(profile.read_text(), 'unchanged shell profile\n')
            self.assertEqual(json.loads((cache / 'last-project.json').read_text())['project'], str(target.resolve()))
            plain = base / 'Git 없는 앱'
            plain.mkdir()
            standalone = command.copy()
            standalone[standalone.index('--project') + 1] = str(plain)
            standalone[standalone.index('--no-share-work')] = '--share-work'
            local_install = subprocess.run(standalone, cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertEqual(local_install.returncode, 0, local_install.stdout + local_install.stderr)
            self.assertFalse((plain / '.git').exists())
            payload = {'title': 'Local install test', 'requirements': {'purpose': 'Save', 'items': ['Local'], 'acceptance': ['Saved']}}
            local_add = subprocess.run([str(plain / 'devthread'), 'work', 'add', '--stdin'], cwd=base,
                                       env=env, input=json.dumps(payload), capture_output=True, text=True)
            self.assertEqual(local_add.returncode, 0, local_add.stderr)
            self.assertEqual(json.loads(local_add.stdout)['result']['storage'], 'local')
            # Simulate a pre-skill installation, then verify the standard update adds the skill.
            skill.unlink()
            manifest = target / '.devthread/installation.json'
            legacy = json.loads(manifest.read_text())
            legacy.pop('skills')
            manifest.write_text(json.dumps(legacy))
            command[2] = 'update'
            update = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertEqual(update.returncode, 0, update.stdout + update.stderr)
            self.assertTrue(skill.is_file())
            self.assertEqual((target / 'AGENTS.md').read_text().count('<!-- devthread:start -->'), 1)
            # User-modified launcher is protected even on update.
            launcher = target / 'devthread'
            original = launcher.read_bytes()
            launcher.write_bytes(original + b'# user edit\n')
            failed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn('사용자가 수정한', failed.stderr)
            launcher.write_bytes(original)
            remove = subprocess.run([str(launcher), 'uninstall'], cwd=base, env=env, capture_output=True, text=True)
            self.assertEqual(remove.returncode, 0, remove.stderr)
            self.assertFalse(launcher.exists())
            self.assertFalse(skill.exists())
            self.assertEqual((target / 'AGENTS.md').read_text(), '# Existing app rules\n')

    def test_target_selection_and_remembered_update(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            app = base / 'app'
            app.mkdir()
            with patch.object(bootstrap.Path, 'cwd', return_value=ROOT):
                chosen = bootstrap.select_project(ROOT, base, None, 'install', interactive=True, ask=lambda _: str(app))
            self.assertEqual(chosen, app.resolve())
            (base / 'last-project.json').write_text(json.dumps({'project': str(app)}))
            chosen = bootstrap.select_project(ROOT, base, None, 'update', interactive=True, ask=lambda _: '')
            self.assertEqual(chosen, app.resolve())

    def test_existing_other_project_command_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / 'devthread').write_text('user command')
            with self.assertRaises(RuntimeError):
                bootstrap.install(ROOT, base, base / 'cache', 'codex', False, yes=True)
            self.assertEqual((base / 'devthread').read_text(), 'user command')

    def test_cancel_creates_no_installation(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            target, cache = base / 'app', base / 'cache'
            target.mkdir()
            result = bootstrap.install(ROOT, target, cache, 'codex', False, ask=lambda _: 'n')
            self.assertTrue(result['cancelled'])
            self.assertFalse(cache.exists())
            self.assertFalse((target / '.devthread').exists())

    def test_interactive_init_needs_one_command(self):
        with patch('devthread.cli.sys.stdin.isatty', return_value=True), patch('builtins.input', side_effect=['', '']), patch('devthread.cli.init', return_value={'initialized': True}) as initialize:
            execute(parser().parse_args(['--project', '/tmp/devthread-init-not-present', 'init']))
        initialize.assert_called_once_with('/tmp/devthread-init-not-present', 'origin', ['codex', 'claude'], True)

    def test_noninteractive_init_does_not_assume_sharing_permission(self):
        with patch('devthread.cli.sys.stdin.isatty', return_value=False), patch('devthread.cli.init', return_value={}) as initialize:
            execute(parser().parse_args(['init']))
        self.assertFalse(initialize.call_args.args[-1])

    def test_explicit_direct_init(self):
        with patch('devthread.cli.sys.stdin.isatty', return_value=True), patch('builtins.input') as prompt, patch('devthread.cli.init', return_value={}) as initialize:
            execute(parser().parse_args(['init', '--agent', 'codex', '--no-share-work']))
        prompt.assert_not_called()
        self.assertFalse(initialize.call_args.args[-1])
