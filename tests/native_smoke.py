"""Opt-in native-agent registration smoke. Uses normal permissions and configured auth.
Run only explicitly as product validation; not part of deterministic tests.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from devthread.core import Project, git
from devthread.install import init


def run():
    outcomes = []
    for agent in ('codex', 'claude'):
        executable = shutil.which(agent)
        if not executable:
            outcomes.append({'agent': agent, 'result': 'NOT_RUN', 'reason': 'CLI not installed'})
            continue
        with tempfile.TemporaryDirectory(prefix='devthread-native-') as directory:
            root = Path(directory)
            git(root, 'init', '-b', 'main')
            git(root, 'config', 'user.name', 'NativeSmoke')
            git(root, 'config', 'user.email', 'smoke@example.test')
            git(root, 'init', '--bare', str(root / 'remote.git'))
            git(root, 'remote', 'add', 'origin', str(root / 'remote.git'))
            (root / '.gitignore').write_text('remote.git/\n')
            (root / 'source.txt').write_text('DO NOT CHANGE\n')
            init(root, 'origin', [agent], True)
            prompt = ('This is a DevThread product registration test in a disposable fixture. '
                      'Read the project agent instructions. Register exactly one pending work using devthread CLI. '
                      'Title: Native registration smoke. Purpose: verify registration only. '
                      'Requirement: preserve source.txt. Acceptance: source.txt is unchanged. '
                      'Registration only: do not implement, claim, commit source, or modify instructions. '
                      'Use work add --stdin with the documented JSON contract. Report the resulting work ID.')
            if agent == 'codex':
                argv = [executable, 'exec', '--ephemeral', '--sandbox', 'workspace-write', '--json', '-C', str(root), prompt]
            else:
                argv = [executable, '-p', prompt, '--no-session-persistence', '--output-format', 'json',
                        '--allowedTools', 'Read', 'Bash(devthread *)']
            env = os.environ.copy()
            env['PATH'] = str(Path(__file__).resolve().parents[1] / '.venv/bin') + os.pathsep + env.get('PATH', '')
            try:
                completed = subprocess.run(argv, cwd=root, env=env, capture_output=True, timeout=45)
                code, reason = completed.returncode, 'CLI returned'
                diagnostic = (completed.stdout + completed.stderr).decode(errors='replace').lower()
                if code:
                    if any(x in diagnostic for x in ('operation not permitted', 'permission denied', 'eperm', 'eacces')):
                        reason = 'Execution environment denied native CLI filesystem access'
                    elif any(x in diagnostic for x in ('not logged in', 'authentication', 'unauthorized', 'api key')):
                        reason = 'Native CLI authentication unavailable'
                    elif any(x in diagnostic for x in ('network', 'connection', 'resolve host', 'fetch failed')):
                        reason = 'Native CLI network connection unavailable'
                    else:
                        reason = 'Native CLI returned failure; no successful registration observed'
            except subprocess.TimeoutExpired:
                code, reason = None, '45 second validation timeout'
            try:
                works = Project(root).store().list()['works']
            except Exception:
                works = []
            passed = code == 0 and len(works) == 1 and works[0]['status'] == 'pending' and (root / 'source.txt').read_text() == 'DO NOT CHANGE\n'
            outcomes.append({'agent': agent, 'result': 'PASS' if passed else 'NOT_VERIFIED', 'exit_code': code,
                             'reason': reason, 'registered_works': len(works), 'scope': 'registration only; not development E2E'})
            print(json.dumps(outcomes[-1]), flush=True)
    return outcomes

if __name__ == '__main__':
    outcomes = run()
    Path('/tmp/devthread-native-results.json').write_text(json.dumps(outcomes, indent=2))
