"""Project-scoped, read-only observation of native session logs.

Only metadata and numeric counters leave this module. No message, tool argument,
environment value or transcript path is returned.
"""
from datetime import datetime, timezone
from itertools import islice
from pathlib import Path
import json
import os

MAX_LOGS = 48
TAIL_BYTES = 256 * 1024


def read_row(line):
    try:
        value = json.loads(line)
        return value if isinstance(value, dict) else {}
    except (ValueError, UnicodeError, RecursionError):
        return {}


def matches_root(value, root):
    return isinstance(value, str) and Path(value).is_absolute() and Path(value).resolve() == root


def numbers(value, fields):
    if not isinstance(value, dict):
        return {}
    return {key: value[key] for key in fields if type(value.get(key)) is int and value[key] >= 0}


def tail_rows(stream):
    size = stream.seek(0, 2)
    stream.seek(max(0, size - TAIL_BYTES))
    if size > TAIL_BYTES:
        stream.readline(TAIL_BYTES)
    return map(read_row, stream.read(TAIL_BYTES).splitlines())


def codex_summary(stream, root):
    header = read_row(stream.readline(TAIL_BYTES))
    meta = header.get('payload')
    if header.get('type') != 'session_meta' or not isinstance(meta, dict) or not matches_root(meta.get('cwd'), root):
        return None
    sid = meta.get('id')
    events = {'task_started': 'started', 'task_complete': 'completed', 'turn_aborted': 'aborted',
              'exec_command_begin': 'tool_started', 'exec_command_end': 'tool_finished',
              'apply_patch_completed': 'patch_applied', 'error': 'error'}
    activity, usage = None, {}
    for row in tail_rows(stream):
        payload = row.get('payload')
        if row.get('type') != 'event_msg' or not isinstance(payload, dict):
            continue
        event = payload.get('type')
        if isinstance(event, str) and event in events:
            activity = events[event]
        info = payload.get('info')
        if event == 'token_count' and isinstance(info, dict):
            usage = numbers(info.get('total_token_usage'),
                            ('input_tokens', 'cached_input_tokens', 'output_tokens', 'total_tokens')) or usage
    return sid, activity, usage, 'session_total', [sid, meta.get('session_id')]


def claude_summary(stream, root):
    headers = [read_row(stream.readline(TAIL_BYTES)) for _ in range(16)]
    identity = next((row['sessionId'] for row in headers if isinstance(row.get('sessionId'), str)
                     and matches_root(row.get('cwd'), root)), None)
    if identity is None:
        return None
    latest_usage, activity = {}, None
    for row in tail_rows(stream):
        if row.get('sessionId') != identity:
            continue
        message = row.get('message')
        if not isinstance(message, dict):
            continue
        if row.get('type') == 'assistant':
            activity = 'responded'
            usage = numbers(message.get('usage'),
                            ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens', 'output_tokens'))
            if usage:
                latest_usage = usage
        elif row.get('type') == 'user':
            activity = 'input_observed'
    return identity, activity, latest_usage, 'last_observed_message', [identity]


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


def sessions(root, works):
    codex = Path(os.environ.get('CODEX_HOME', Path.home() / '.codex')) / 'sessions'
    claude = Path(os.environ.get('CLAUDE_CONFIG_DIR', Path.home() / '.claude')) / 'projects'
    # Claude organizes logs in a directory named after the encoded working path.
    project_dir = ''.join(char if char.isalnum() else '-' for char in str(root))
    work_by_session = {row['recorded_session']: row for row in works if row.get('recorded_session')}
    result = {}
    for agent, base, pattern, parse in [
        ('codex', codex, '*/*/*/*.jsonl', codex_summary),
        ('claude', claude / project_dir, '*.jsonl', claude_summary),
    ]:
        for modified, path in candidates(base, pattern):
            try:
                with path.open('rb') as stream:
                    summary = parse(stream, root)
            except (ValueError, OSError, RuntimeError):
                continue
            if summary is None:
                continue
            sid, activity, usage, basis, aliases = summary
            if not isinstance(sid, str) or not sid or (agent, sid) in result:
                continue
            work = next((work_by_session[alias] for alias in aliases
                         if isinstance(alias, str) and alias in work_by_session), None)
            result[agent, sid] = {
                'agent': agent, 'session': sid, 'last_log_write': datetime.fromtimestamp(modified, timezone.utc).isoformat(),
                'activity': activity or 'unknown', 'connection': 'unknown',
                'work_id': work['id'] if work else None, 'owner': work['owner'] if work else None,
                'mode': 'managed' if work else 'unknown',
                'usage': usage or None, 'usage_basis': basis if usage else None, 'cost': None,
            }
    return list(result.values())
