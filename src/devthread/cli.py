"""Small JSON CLI for native agent use and ordinary terminals."""
import argparse
import json
import sys
from pathlib import Path
from .core import Project, Error, add, decode, quality, transition, identifier
from .install import init, uninstall
from . import __version__
from .views import work_view, render
from . import context, parallel
from .migration import migrate
from .activity import publish
from .integration import record


def parser():
    result = argparse.ArgumentParser(prog='devthread', description='Manage Work. Develop Freely.')
    result.add_argument('--version', action='version', version=__version__)
    result.add_argument('--project', default='.')
    subs = result.add_subparsers(dest='command', required=True)
    setup = subs.add_parser('init', help='Configure project-local instructions; never overwrite user settings')
    setup.add_argument('--remote', default='origin')
    setup.add_argument('--agent', choices=['codex', 'claude', 'both'])
    sharing = setup.add_mutually_exclusive_group()
    sharing.add_argument('--share-work', action='store_true', default=None, help='Authorize automatic commits/pushes of Work Records only')
    sharing.add_argument('--no-share-work', action='store_false', dest='share_work')
    subs.add_parser('uninstall')
    subs.add_parser('doctor')
    for name, help_text in [('monitor', 'Show recorded project work'), ('team', 'Show the project work board')]:
        view = subs.add_parser(name, help=help_text)
        view.add_argument('--cached', action='store_true')
        view.add_argument('--json', action='store_true')
        view.add_argument('--web', action='store_true', help='Start the authenticated loopback view')
        view.add_argument('--port', type=int, default=0)
        view.add_argument('--no-open', action='store_true', help='Print the address without opening a browser')
    publishing = subs.add_parser('activity-publish', help='Opt in to publishing observed activity to Team')
    publishing.add_argument('url')
    publishing.add_argument('--watch', action='store_true')
    ctx = subs.add_parser('context').add_subparsers(dest='action', required=True)
    ctx.add_parser('discover')
    ctx.add_parser('show').add_argument('area', choices=context.AREAS, nargs='?')
    save_context = ctx.add_parser('save')
    save_context.add_argument('area', choices=context.AREAS)
    save_context.add_argument('--stdin', action='store_true', required=True)
    work = subs.add_parser('work').add_subparsers(dest='action', required=True)
    work.add_parser('add', help='JSON: title, requirements:{purpose,items:[],acceptance:[]}').add_argument('--stdin', action='store_true', required=True)
    listing = work.add_parser('list')
    listing.add_argument('--cached', action='store_true')
    listing.add_argument('--title')
    migration = work.add_parser('migrate', help='Preview local-to-Git migration, or explicitly apply it')
    migration.add_argument('--remote')
    migration.add_argument('--apply', action='store_true')
    selection = work.add_parser('plan')
    selection.add_argument('ids', nargs='*')
    selection.add_argument('--all-pending', action='store_true')
    history = work.add_parser('history')
    history.add_argument('id')
    history.add_argument('--limit', type=int, default=20, choices=range(1, 101), metavar='1–100')
    for name in ('publish', 'integrate'):
        status = work.add_parser(name)
        status.add_argument('id')
        status.add_argument('--revision', type=int, required=True)
        status.add_argument('--branch', required=True)
    for name in ('show', 'resolve', 'flush'):
        p = work.add_parser(name)
        p.add_argument('id')
    for name in ('claim', 'resume', 'suspend', 'complete', 'cancel', 'return', 'handoff', 'accept', 'edit'):
        p = work.add_parser(name, help='Mutation requires expected revision and JSON input; see .devthread/agent-guide.md')
        p.add_argument('id')
        p.add_argument('--revision', type=int, required=True)
        p.add_argument('--stdin', action='store_true', required=True)
    check = subs.add_parser('quality').add_subparsers(dest='action', required=True).add_parser('run')
    check.add_argument('id')
    check.add_argument('--session', required=True)
    return result


def execute(args):
    if args.command == 'init':
        agent = args.agent
        share = args.share_work
        if sys.stdin.isatty() and not (Path(args.project) / '.devthread/installation.json').exists():
            if agent is None:
                agent = input('사용할 Agent [1 Codex / 2 Claude / 3 둘 다, 기본 3]: ').strip() or '3'
                agent = {'1': 'codex', '2': 'claude', '3': 'both'}.get(agent, agent)
                if agent not in ('codex', 'claude', 'both'):
                    raise Error('INVALID', 'Agent는 1, 2, 3 중 선택하세요')
            if share is None:
                print('Work 내역만 자동 Commit·Push합니다. 소스코드는 자동 공유하지 않습니다.')
                answer = input('Work 자동 공유를 허용할까요? [Y/n]: ').strip().lower()
                if answer not in ('', 'y', 'yes', 'n', 'no'):
                    raise Error('INVALID', 'y 또는 n을 입력하세요')
                share = answer in ('', 'y', 'yes')
        agent = agent or 'both'
        return init(args.project, args.remote, ['codex', 'claude'] if agent == 'both' else [agent], share is True)
    if args.command == 'uninstall':
        return uninstall(args.project)
    project = Project(args.project)
    if args.command in ('monitor', 'team'):
        if args.web:
            from .dashboard import serve
            return serve(project, team=args.command == 'team', port=args.port, open_browser=not args.no_open)
        return work_view(project, team=args.command == 'team', cached=args.cached)
    if args.command == 'activity-publish':
        return publish(project, args.url, watch=args.watch)
    if args.command == 'doctor':
        config = project.config()
        return {'version': __version__, 'python': sys.version.split()[0], 'owner': project.owner(),
                'work_storage': project.storage_mode(config),
                'share_work': config['share_work'], 'monitor': 'work_view', 'team': 'project_work_view',
                'native_hooks': 'UNKNOWN', 'platform': sys.platform}
    if args.command == 'context':
        project.config()
        if args.action == 'discover':
            return context.candidates(project)
        if args.action == 'show':
            return context.inspect(project, args.area)
        return context.save(project, args.area, decode(sys.stdin.read(1024 * 1024 + 1)))
    if args.command == 'quality':
        return quality(project, args.id, args.session)
    if args.action == 'migrate':
        return migrate(project, args.remote, apply=args.apply)
    if args.action == 'plan':
        if bool(args.ids) == args.all_pending:
            raise Error('INVALID', 'Provide work IDs or --all-pending')
        return parallel.plan(project, args.ids, all_pending=args.all_pending)
    if args.action in ('publish', 'integrate'):
        return record(project, args.id, args.revision, args.branch, integrate=args.action == 'integrate')
    store = project.store()
    if args.action == 'history':
        return store.history(args.id, args.limit)
    if args.action == 'list':
        listing = store.list(args.cached)
        if args.title:
            query = args.title.casefold()
            listing['works'] = [row for row in listing['works'] if query in row['title'].casefold()]
        return listing
    if args.action == 'show':
        return store.read(store.sync(), args.id)
    if args.action == 'resolve':
        return store.resolve(args.id)
    if args.action == 'flush':
        identifier(args.id)
        path = project.runtime / 'outbox' / (args.id + '.json')
        if not path.exists():
            raise Error('NOT_FOUND', 'No queued completion')
        queued = json.loads(path.read_text())
        value = transition(project, args.id, queued['revision'], 'complete', queued['payload'], queue_offline=False)
        path.unlink()
        return value
    payload = decode(sys.stdin.read(1024 * 1024 + 1))
    if args.action == 'add':
        return add(project, payload)
    return transition(project, args.id, args.revision, args.action, payload)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        value = execute(args)
        if args.command in ('monitor', 'team') and args.web:
            return 0
        if args.command in ('monitor', 'team') and not args.json:
            print(render(value))
        else:
            print(json.dumps({'ok': True, 'result': value}, ensure_ascii=False))
        return 0
    except KeyboardInterrupt:
        return 130
    except Error as exc:
        print(json.dumps({'ok': False, 'error': exc.code, 'message': exc.message}, ensure_ascii=False), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({'ok': False, 'error': 'INVALID', 'message': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

if __name__ == '__main__':
    sys.exit(main())
