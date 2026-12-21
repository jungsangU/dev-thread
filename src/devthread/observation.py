"""Project-scoped, read-only observation of native session logs.

Only metadata, numeric counters and the reduced steps of steps.py leave this module. No message,
command argument, environment value or transcript path is returned.
"""
from datetime import datetime, timezone
from itertools import islice
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import time
import unicodedata

from .steps import Steps, runs_checks

MAX_LOGS = 48
HEADER_BYTES = 256 * 1024
SCAN_BYTES = 8 * 1024 * 1024
CACHE = {}

UUID = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
STARTS = frozenset({'claim', 'resume', 'accept'})
WORK_COMMAND = re.compile(r'\bwork\s+(claim|resume|accept|suspend|complete|cancel|return|handoff)\b'
                          r'(?:\s+[\'"]?(' + UUID + r')\b)?')
WORK_RESULT = re.compile(r'"result":\s*\{[^{}]*?"id":\s*"(' + UUID + ')"')
EDIT_TOOLS = frozenset({'Edit', 'Write', 'MultiEdit', 'NotebookEdit'})


def read_row(line):
    try:
        value = json.loads(line)
        return value if isinstance(value, dict) else {}
    except (ValueError, UnicodeError, RecursionError):
        return {}


def matches_root(value, root):
    return (isinstance(value, str) and Path(value).is_absolute()
            and composed(Path(value).resolve()) == composed(root))


def composed(path):
    return unicodedata.normalize('NFC', str(path))


def project_edit(value, root):
    """Whether an edited path is project content rather than DevThread or Git management data."""
    if not isinstance(value, str) or not value:
        return False
    base = Path(composed(root))
    path = Path(os.path.normpath(base / composed(value)))
    return path.is_relative_to(base) and path.relative_to(base).parts[:1] not in ((), ('.devthread',), ('.git',))


def work_events(command, output):
    """Work transitions confirmed by the Core's own JSON response; 'uncertain' if it was not recorded."""
    if 'devthread' not in command:
        return []
    found = WORK_COMMAND.findall(command)
    if not found:
        return []
    accepted = re.search(r'"ok":\s*true', output)
    if re.search(r'"ok":\s*false', output) and not accepted:
        return []
    results = set(WORK_RESULT.findall(output))
    events = []
    for verb, work_id in found:
        work_id = work_id or (next(iter(results)) if len(results) == 1 else None)
        confirmed = accepted and work_id and (work_id in results or len(found) == 1 and not results)
        events.append(('start' if verb in STARTS else 'end', work_id) if confirmed else ('uncertain', work_id))
    return events


def classify(events, complete, known):
    """Return (mode, work id) from confirmed claims and project file edits, in log order.

    An edit is direct only if the log proves that no work was claimed at that point.
    """
    active, certain = [], complete
    managed, direct, latest = False, False, None
    for kind, work_id in events:
        if kind == 'edit':
            direct = direct or (certain and not active)
        elif work_id is not None and work_id not in known:
            continue  # another project's work, or text that merely resembles a command
        elif kind == 'uncertain':
            certain = False
        else:
            managed, latest = True, work_id
            active = [value for value in active if value != work_id]
            if kind == 'start':
                active.append(work_id)
    mode = 'mixed' if managed and direct else 'managed' if managed else 'direct' if direct else 'unknown'
    return mode, active[-1] if active else latest


def numbers(value, fields):
    if not isinstance(value, dict):
        return {}
    return {key: value[key] for key in fields if type(value.get(key)) is int and value[key] >= 0}


def scan_rows(stream):
    """Return bounded rows and whether they cover the session from its beginning."""
    size = stream.seek(0, 2)
    stream.seek(max(0, size - SCAN_BYTES))
    if size > SCAN_BYTES:
        stream.readline(SCAN_BYTES)
    return map(read_row, stream.read(SCAN_BYTES).splitlines()), size <= SCAN_BYTES


def codex_summary(stream, root):
    header = read_row(stream.readline(HEADER_BYTES))
    meta = header.get('payload')
    if header.get('type') != 'session_meta' or not isinstance(meta, dict) or not matches_root(meta.get('cwd'), root):
        return None
    sid = meta.get('id')
    activities = {'task_started': 'started', 'task_complete': 'completed', 'turn_aborted': 'aborted',
                  'exec_command_begin': 'tool_started', 'exec_command_end': 'tool_finished',
                  'apply_patch_completed': 'patch_applied', 'error': 'error'}
    # Codex 0.172 records finished work as items instead of the per-tool events above.
    items = {'CommandExecution': 'tool_finished', 'McpToolCall': 'tool_finished',
             'FileChange': 'patch_applied', 'AgentMessage': 'responded'}
    activity, usage, events, steps = None, {}, [], Steps(root)
    rows, complete = scan_rows(stream)
    for row in rows:
        payload = row.get('payload')
        if not isinstance(payload, dict):
            continue
        event = payload.get('type')
        if row.get('type') == 'response_item' and event in ('custom_tool_call', 'function_call'):
            activity = 'tool_started'
            if str(payload.get('name')).startswith('request_user_input'):
                steps.add('ask', state='running', at=row.get('timestamp'))
        if row.get('type') != 'event_msg' or not isinstance(event, str):
            continue
        activity = activities.get(event, activity)
        info, item = payload.get('info'), payload.get('item')
        if event == 'token_count' and isinstance(info, dict):
            usage = numbers(info.get('total_token_usage'),
                            ('input_tokens', 'cached_input_tokens', 'output_tokens', 'total_tokens')) or usage
        if event in ('task_started', 'task_complete', 'turn_aborted'):
            steps.settle()
        if event == 'item_completed' and isinstance(item, dict) and isinstance(item.get('type'), str):
            if item['type'] in ('UserMessage', 'CommandExecution', 'FileChange'):
                steps.settle()
            steps.codex(item, row.get('timestamp'))
            activity = items.get(item['type'], activity)
            if item['type'] == 'CommandExecution' and isinstance(item.get('command'), list):
                command = ' '.join(map(str, item['command']))
                activity = 'check_run' if item['command'] and runs_checks(str(item['command'][-1])) else activity
                events += work_events(command, str(item.get('aggregated_output') or ''))
            elif item['type'] == 'FileChange' and item.get('status') == 'completed' and isinstance(item.get('changes'), dict):
                if any(project_edit(path, root) for path in item['changes']):
                    events.append(('edit', None))
    return sid, activity, usage, 'session_total', [sid, meta.get('session_id')], events, complete, steps.result()


def claude_summary(stream, root):
    headers = [read_row(stream.readline(HEADER_BYTES)) for _ in range(16)]
    identity = next((row['sessionId'] for row in headers if isinstance(row.get('sessionId'), str)
                     and matches_root(row.get('cwd'), root)), None)
    if identity is None:
        return None
    latest_usage, activity, events, calls, steps = {}, None, [], {}, Steps(root)
    rows, complete = scan_rows(stream)
    for row in rows:
        if row.get('sessionId') != identity or row.get('type') not in ('assistant', 'user'):
            continue
        message = row.get('message')
        if not isinstance(message, dict):
            continue
        content = message.get('content')
        blocks = [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []
        if row['type'] == 'assistant':
            activity = 'responded'
            usage = numbers(message.get('usage'),
                            ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens', 'output_tokens'))
            if usage:
                latest_usage = usage
            for block in blocks:
                if block.get('type') == 'tool_use':
                    activity = 'tool_started'
                    if isinstance(block.get('id'), str) and isinstance(block.get('input'), dict):
                        if block.get('name') == 'Bash' and runs_checks(str(block['input'].get('command') or '')):
                            activity = 'check_run'
                        step = steps.claude(block.get('name'), block['input'], row.get('timestamp'))
                        calls[block['id']] = block.get('name'), block['input'], step
            if message.get('stop_reason') == 'end_turn':
                activity = 'completed'
            continue
        if not any(block.get('type') == 'tool_result' for block in blocks):
            steps.settle()  # a new request, or an interruption of the previous one
        activity = 'input_observed'
        for block in blocks:
            if block.get('type') != 'tool_result':
                continue
            activity = 'tool_finished'
            call_id = block.get('tool_use_id')
            name, value, step = calls.pop(call_id, (None, {}, None)) if isinstance(call_id, str) else (None, {}, None)
            if step:
                step['state'] = 'failed' if block.get('is_error') else 'done'
                if step['kind'] == 'edit' and step['state'] == 'done':
                    steps.edited(value.get('file_path') or value.get('notebook_path'))
            if name == 'Bash':
                events += work_events(str(value.get('command') or ''), result_text(block.get('content')))
            elif isinstance(name, str) and name in EDIT_TOOLS and not block.get('is_error'):
                if project_edit(value.get('file_path') or value.get('notebook_path'), root):
                    events.append(('edit', None))
    return identity, activity, latest_usage, 'last_observed_message', [identity], events, complete, steps.result()


def result_text(content):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ''
    return '\n'.join(block['text'] for block in content
                     if isinstance(block, dict) and isinstance(block.get('text'), str))


def summarize(path, parse, root):
    """Parse a log again only after it changes; the web view polls every few seconds."""
    state = path.stat()
    key, version = (path, root), (state.st_mtime_ns, state.st_size)
    cached = CACHE.get(key)
    if cached is None or cached[0] != version:
        with path.open('rb') as stream:
            cached = version, parse(stream, root)
        if len(CACHE) >= 256:
            CACHE.clear()
        CACHE[key] = cached
    return cached[1]


def candidates(base, pattern):
    # Bound enumeration as well as the number of transcript bodies read.
    paths = []
    for path in islice(base.glob(pattern), 512):
        try:
            if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(base.resolve()):
                paths.append((path.stat().st_mtime, path))
        except OSError:
            continue
    return sorted(paths, reverse=True)[:MAX_LOGS]


def same_process(pid, started):
    """Whether the process that wrote the entry is still running, rather than one reusing its number."""
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value == 259)
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except PermissionError:
        pass
    except (OSError, OverflowError):
        return False
    if sys.platform != 'darwin' or not isinstance(started, str):
        return True
    try:
        shown = subprocess.run(['/bin/ps', '-o', 'lstart=', '-p', str(pid)], capture_output=True, text=True, timeout=2,
                               env={'TZ': 'UTC', 'LC_ALL': 'C'}).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return shown.split() == started.split()


def open_claude_sessions(base, root):
    """Open Claude Code sessions of this project by id, or None if this version keeps no such registry."""
    if not base.is_dir():
        return None
    found = {}
    for path in islice(base.glob('*.json'), 256):
        try:
            row = read_row(path.read_bytes()[:HEADER_BYTES])
        except OSError:
            continue
        pid, sid = row.get('pid'), row.get('sessionId')
        if type(pid) is int and pid > 0 and isinstance(sid, str) and matches_root(row.get('cwd'), root) \
                and same_process(pid, row.get('procStart')):
            stamp = row.get('updatedAt') if type(row.get('updatedAt')) is int else row.get('startedAt')
            found[sid] = {'status': row['status'] if row.get('status') in ('busy', 'idle') else None,
                          'seen': stamp / 1000 if type(stamp) is int and 0 < stamp < 1e14 else time.time()}
    return found


def sessions(root, works):
    codex = Path(os.environ.get('CODEX_HOME', Path.home() / '.codex')) / 'sessions'
    claude_home = Path(os.environ.get('CLAUDE_CONFIG_DIR', Path.home() / '.claude'))
    claude = claude_home / 'projects'
    opened = open_claude_sessions(claude_home / 'sessions', root)
    # Claude names the log directory after the working path, replacing everything but ASCII alphanumerics.
    project_dir = re.sub('[^A-Za-z0-9]', '-', composed(root))
    work_by_session = {row['recorded_session']: row for row in works if row.get('recorded_session')}
    work_by_id = {row['id']: row for row in works}
    result = {}
    for agent, base, pattern, parse in [
        ('codex', codex, '*/*/*/*.jsonl', codex_summary),
        ('claude', claude / project_dir, '*.jsonl', claude_summary),
    ]:
        for modified, path in candidates(base, pattern):
            try:
                summary = summarize(path, parse, root)
            except (ValueError, OSError, RuntimeError):
                continue
            if summary is None:
                continue
            sid, activity, usage, basis, aliases, events, complete, detail = summary
            if not isinstance(sid, str) or not sid or (agent, sid) in result:
                continue
            work = next((work_by_session[alias] for alias in aliases
                         if isinstance(alias, str) and alias in work_by_session), None)
            mode, traced = classify(events, complete, work_by_id)
            if work and mode in ('direct', 'unknown'):
                # The recorded session is proof of a claim even if its command is not visible in the log.
                mode = 'managed'
            work = work or work_by_id.get(traced)
            connection, live = 'unknown', None
            if agent == 'claude' and opened is not None:
                if sid in opened:
                    connection, live = 'open', opened[sid]['status']
                elif activity == 'completed' or time.time() - modified > 90:
                    connection = 'closed'  # an unregistered session that is still writing stays unknown
            result[agent, sid] = {
                'agent': agent, 'session': sid, 'last_log_write': datetime.fromtimestamp(modified, timezone.utc).isoformat(),
                'activity': activity or 'unknown', 'connection': connection, 'live_status': live,
                'work_id': work['id'] if work else None, 'owner': work['owner'] if work else None,
                'mode': mode,
                'usage': usage or None, 'usage_basis': basis if usage else None, 'cost': None,
                **detail,
            }
    for sid, entry in (opened or {}).items():
        if ('claude', sid) not in result:  # opened, but nothing has been asked yet
            result['claude', sid] = {
                'agent': 'claude', 'session': sid, 'activity': 'unknown', 'connection': 'open', 'live_status': entry['status'],
                'last_log_write': datetime.fromtimestamp(entry['seen'], timezone.utc).isoformat(),
                'work_id': None, 'owner': None, 'mode': 'unknown', 'usage': None, 'usage_basis': None, 'cost': None,
                **Steps(root).result(),
            }
    return list(result.values())
