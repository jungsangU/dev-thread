#!/usr/bin/env python3
"""Distribution → chosen app installation. No global command or shell profile edits."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import shutil
import tempfile
import venv

MARKER = '# DevThread managed project launcher'


def launcher_bytes(python):
    if os.name == 'nt':
        executable = str(python).replace('%', '%%')
        return ('@echo off\r\nsetlocal DisableDelayedExpansion\r\ncd /d "%~dp0" || exit /b 1\r\n'
                f'"{executable}" -X utf8 -I -m devthread.cli %*\r\nexit /b %errorlevel%\r\n').encode('utf-8')
    return ('#!/bin/sh\n' + MARKER + '\ncd -- "$(dirname -- "$0")" || exit 1\nexec ' +
            shlex.quote(str(python)) + ' -I -m devthread.cli "$@"\n').encode()


def checked(argv, **kwargs):
    result = subprocess.run(argv, **kwargs)
    if result.returncode:
        detail = result.stderr.strip() if isinstance(result.stderr, str) else ''
        raise RuntimeError(detail or ('실패한 단계: ' + str(argv[0])))
    return result


def select_project(source, cache, explicit, action, *, interactive, ask=input):
    if explicit:
        return Path(explicit).expanduser().resolve()
    remembered = cache / 'last-project.json'
    if action == 'update' and remembered.exists():
        previous = Path(json.loads(remembered.read_text())['project'])
        if interactive and ask('기존 앱 경로가 맞나요? [' + str(previous) + '] [Y/n]: ').strip().lower() in ('', 'y', 'yes'):
            return previous.resolve()
    current = Path.cwd().resolve()
    if interactive:
        default = current if current != source else None
        prompt = '설치할 앱 프로젝트 폴더 경로' + (' [' + str(default) + ']' if default else '') + ': '
        answer = ask(prompt).strip().strip('"\'')
        if answer:
            return Path(answer).expanduser().resolve()
        if default:
            return default
    raise RuntimeError('앱 프로젝트 폴더를 지정하세요. 자동화에서는 --project 경로를 사용하세요.')


def install(source, target, cache, agent, share, *, action='install', yes=False, offline=False, ask=input):
    source, target, cache = (Path(p).resolve() for p in (source, target, cache))
    if not target.is_dir() or target == source:
        raise RuntimeError('배포 폴더와 다른 앱 프로젝트 폴더를 지정하세요. 신규 프로젝트는 빈 폴더를 준비하세요.')
    if (target / '.devthread').is_symlink():
        raise RuntimeError('심볼릭 링크인 앱 관리 폴더를 보존합니다.')
    filename = 'devthread.cmd' if os.name == 'nt' else 'devthread'
    runner = target / filename
    record = target / '.devthread/launcher.json'
    if record.is_symlink():
        raise RuntimeError('사용자가 구성한 심볼릭 링크 설치 기록을 보존합니다.')
    installed = record.exists()
    if installed and json.loads(record.read_text()).get('agent') != agent:
        raise RuntimeError('기존 설치의 Agent를 자동 변경하지 않습니다. 설치된 Agent를 사용하세요.')
    if action == 'update' and not installed:
        raise RuntimeError('설치 기록이 없습니다. install을 실행하세요.')
    if runner.exists() or runner.is_symlink():
        if runner.is_symlink() or not installed:
            raise RuntimeError('앱의 기존 devthread 파일을 보존합니다.')
        saved = json.loads(record.read_text())
        if hashlib.sha256(runner.read_bytes()).hexdigest() != saved['launcher_hash']:
            raise RuntimeError('사용자가 수정한 devthread 실행 파일을 보존합니다.')
    files = [source / 'pyproject.toml', *sorted((source / 'src/devthread').glob('*.py')),
             *sorted((source / 'src/devthread/web').glob('*'))]
    fingerprint = hashlib.sha256()
    for path in files:
        fingerprint.update(path.relative_to(source).as_posix().encode())
        fingerprint.update(path.read_bytes())
    environment = cache / ('core-' + fingerprint.hexdigest()[:20]) / 'venv'
    python = environment / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    print('배포 원본: ' + str(source))
    print('적용할 앱 프로젝트: ' + str(target))
    print('앱에 배치: ' + str(target / '.devthread') + ', ' + str(runner))
    print('전용 실행 환경: ' + str(environment))
    print('사용 Agent: ' + agent + ' / Work 자동 공유: ' + ('기존 앱 설정 유지' if installed else ('허용' if share else '미허용')))
    print('셸 설정·PATH·전역 Agent 설정은 변경하지 않습니다.')
    if not yes and ask('위 위치에 설치할까요? [Y/n]: ').strip().lower() not in ('', 'y', 'yes'):
        return {'cancelled': True}
    if not (environment.parent / '.ready').exists():
        wheelhouse = source / 'wheelhouse'
        bundled = offline and wheelhouse.is_dir()
        venv.EnvBuilder(with_pip=True, system_site_packages=offline and not bundled).create(environment)
        command = [str(python), '-m', 'pip', '--disable-pip-version-check', 'install']
        if bundled:
            checked([*command, '--no-index', '--find-links', str(wheelhouse), 'dev-thread'])
        else:
            if offline:
                command += ['--no-index', '--no-deps', '--no-build-isolation']
            checked([*command, str(source)])
        checked([str(python), '-I', '-m', 'devthread.cli', '--version'])
        (environment.parent / '.ready').write_text(fingerprint.hexdigest())
    probe = subprocess.run(['git', '-C', str(target), 'rev-parse', '--show-toplevel'], capture_output=True, text=True)
    if probe.returncode:
        print('Git 저장소가 없는 앱입니다. 작업 내역은 로컬에 자동 저장합니다.')
    elif Path(probe.stdout.strip()).resolve() != target:
        raise RuntimeError('선택한 앱 폴더는 상위 Git 저장소 내부입니다. 실제 프로젝트 루트를 지정하세요.')
    code = ('from devthread.install import init; import json,sys; '
            'r=init(sys.argv[1],"origin",sys.argv[2].split(",") if sys.argv[2] else [],sys.argv[3]=="yes",command=sys.argv[4]); '
            'print(json.dumps(r,ensure_ascii=False))')
    agents = {'both': 'codex,claude', 'none': ''}.get(agent, agent)
    # Keep a durable snapshot of the managed files before the project cutover.
    managed = [runner, record, target / '.devthread/installation.json', target / '.devthread/config.yaml',
               target / '.devthread/agent-guide.md', target / '.devthread/context.yaml',
               target / 'AGENTS.md', target / 'CLAUDE.md',
               target / '.agents/skills/dev-thread/SKILL.md', target / '.claude/skills/dev-thread/SKILL.md']
    cache.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix='project-backup-', dir=cache))
    existing = set()
    for path in managed:
        if path.is_file() and not any(parent.is_symlink() for parent in (path, *path.parents)):
            destination = backup / path.relative_to(target)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
            existing.add(path)
    local = target / '.devthread/local'
    if local.is_dir() and not local.is_symlink():
        shutil.copytree(local, backup / '.devthread/local', symlinks=True)
    try:
        linked = checked([str(python), '-I', '-c', code, str(target), agents, 'yes' if share else 'no', '.\\devthread.cmd' if os.name == 'nt' else './devthread'], capture_output=True, text=True)
        linked_result = json.loads(linked.stdout)
        runner.write_bytes(launcher_bytes(python))
        runner.chmod(0o755)
        record.write_text(json.dumps({'launcher_hash': hashlib.sha256(runner.read_bytes()).hexdigest(),
                                      'environment': str(environment), 'agent': agent, 'filename': filename}, ensure_ascii=False))
    except Exception:
        for path in managed:
            if any(parent.is_symlink() for parent in (path, *path.parents)):
                continue
            if path in existing:
                shutil.copy2(backup / path.relative_to(target), path)
            elif path.is_file():
                path.unlink()
        raise
    if not installed:
        shutil.rmtree(backup)
    else:
        print('업데이트 이전 관리 데이터 백업: ' + str(backup))
    connection = linked_result.get('work_connection', {})
    if connection.get('storage') == 'local':
        print('작업 자동 저장 위치: ' + str(target / connection['path']) + ' (로컬 전용)')
    if share and not connection.get('ready'):
        print('Work 원격 연결 미완료: ' + connection.get('reason', '원격 연결을 확인하세요.'))
        print('직접 개발은 가능하며, 신규 관리 작업은 원격 연결 후 실행할 수 있습니다.')
    # Instructions must name the pinned project command, without depending on PATH.
    cache.mkdir(parents=True, exist_ok=True)
    (cache / 'last-project.json').write_text(json.dumps({'project': str(target)}, ensure_ascii=False))
    if agent == 'none':
        print('완료했습니다. 앱 프로젝트에서 ./devthread monitor --web 또는 ./devthread team --web을 실행하세요.')
    else:
        print('완료했습니다. 앱 프로젝트에서 새 Agent 세션을 열고 시작하세요.')
    if agent in ('codex', 'both'):
        print('Codex에서 입력: $dev-thread init')
    if agent in ('claude', 'both'):
        print('Claude Code에서 입력: /dev-thread init')
    return {'installed': True, 'project': str(target), 'environment': str(environment)}


def main():
    parser = argparse.ArgumentParser(description='DevThread 설치·업데이트: 앱 폴더를 선택해 적용합니다.')
    parser.add_argument('action', choices=['install', 'update'], nargs='?', default='install')
    parser.add_argument('--project')
    parser.add_argument('--agent', choices=['codex', 'claude', 'both', 'none'])
    sharing = parser.add_mutually_exclusive_group()
    sharing.add_argument('--share-work', action='store_true', default=None)
    sharing.add_argument('--no-share-work', action='store_false', dest='share_work')
    parser.add_argument('--yes', action='store_true')
    parser.add_argument('--cache', default=os.environ.get('DEVTHREAD_CACHE', str(Path.home() / '.cache/devthread')))
    parser.add_argument('--offline', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    source, cache = Path(__file__).resolve().parents[1], Path(args.cache).expanduser().resolve()
    interactive = sys.stdin.isatty() and not args.yes
    try:
        target = select_project(source, cache, args.project, args.action, interactive=interactive)
        prior = target / '.devthread/launcher.json'
        saved = json.loads(prior.read_text()) if prior.exists() else {}
        agent = args.agent or saved.get('agent')
        if agent is None:
            if not interactive:
                raise RuntimeError('자동화에서는 --agent를 지정하세요.')
            answer = input('사용할 AI: 1) Codex  2) Claude Code  3) 둘 다  4) Agent 설치 없이 Monitor·Team 사용 [1]: ').strip() or '1'
            agent = {'1': 'codex', '2': 'claude', '3': 'both', '4': 'none'}.get(answer)
            if agent is None:
                raise RuntimeError('1, 2, 3, 4 중 선택하세요.')
        share = args.share_work
        if prior.exists() and share is None:
            # Existing sharing policy is retained by init; this display is informational.
            share = False  # init retains the authoritative existing config; never parse YAML heuristically.
        if share is None:
            if not interactive:
                raise RuntimeError('자동화에서는 --share-work 또는 --no-share-work를 지정하세요.')
            print('Work 내역만 자동 Commit·Push합니다. 소스코드는 자동 공유하지 않습니다.')
            answer = input('Work 자동 공유를 허용할까요? [Y/n]: ').strip().lower()
            if answer not in ('', 'y', 'yes', 'n', 'no'):
                raise RuntimeError('y 또는 n을 입력하세요.')
            share = answer in ('', 'y', 'yes')
        if not interactive and not args.yes:
            raise RuntimeError('자동 설치에는 --yes를 지정하세요.')
        install(source, target, cache, agent, share, action=args.action, yes=args.yes, offline=args.offline)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print('설치를 완료하지 못했습니다: ' + str(exc), file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
