"""Recent session steps for the local Monitor, reduced to project paths and command names.

Arguments, output, search text and conversation never become part of a step, because a
command line can carry credentials. The exceptions are files that exist in the project and the
one-line plan or command description the agent wrote for display. Paths outside the project
are not named.
"""
from collections import deque
from datetime import datetime
from pathlib import Path
import os
import re
import unicodedata

STEPS = 12
FILES = 20
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", re.S)
HEREDOC = re.compile(r'<<-?\s*([\'"]?)(\w+)\1(?=[^\w])(?P<rest>[^\n]*)\n.*?\n\s*\2(?=\s|$)', re.S)
ASSIGNMENT = re.compile(r'^\w+=')
PROGRAM = re.compile(r'^[A-Za-z][\w.+-]{0,39}$')
WORD = re.compile(r'^[a-z][a-z0-9:_-]{0,29}$')
# Shell plumbing says nothing about what the session is doing.
QUIET = frozenset('cd echo printf export set source sleep true false for do done if then else fi while test exit wait '
                  'head tail sort uniq wc tr cut tee xargs pwd'.split())
SUBCOMMANDS = frozenset('git npm pnpm yarn bun npx uv pip pip3 cargo go docker make gh kubectl terraform poetry dotnet '
                        'gradle mvn'.split())
SCRIPTS = frozenset({'run', 'exec', 'compose'})
TESTS = re.compile(r'^(?:(?:pytest|vitest|jest|tox|ctest|rspec|phpunit)\b|\w+ (?:run )?test\b|python -m (?:unittest|pytest))')
TOOLS = {'Read': 'read', 'NotebookRead': 'read', 'Grep': 'search', 'Glob': 'search', 'WebFetch': 'web', 'WebSearch': 'web',
         'Edit': 'edit', 'Write': 'edit', 'MultiEdit': 'edit', 'NotebookEdit': 'edit', 'Task': 'agent', 'Agent': 'agent',
         'AskUserQuestion': 'ask', 'ExitPlanMode': 'ask'}


def relative(value, root):
    """Project-relative path, or None if the value is missing or outside the project."""
    if not isinstance(value, str) or not value or '\0' in value:
        return None
    base = Path(unicodedata.normalize('NFC', str(root)))
    path = Path(os.path.normpath(base / unicodedata.normalize('NFC', value)))
    return path.relative_to(base).as_posix()[:240] if path.is_relative_to(base) and path != base else None


def command_segments(command):
    """Words of each simple command, without here-documents and quoted text."""
    text = HEREDOC.sub(' ', command).split('<<')[0]
    text = QUOTED.sub(' _ ', text[:4000])
    return [segment.split() for segment in re.split(r'&&|\|\|?|;|\n', re.split(r'[\'"]', text)[0])]


def command_files(command, root, cwd):
    """Up to two existing project files named by the command."""
    found = []
    arguments = (word for words in command_segments(command)
                 for word in [word for word in words if not ASSIGNMENT.match(word)][1:])
    for word in (word for word in arguments if '.' in word or '/' in word):
        path = relative(os.path.join(cwd, word), root)
        try:
            if path and path not in found and (root / path).is_file():
                found.append(path)
        except OSError:
            continue
    return found[:2]


def runs_checks(command):
    return (command_label(command) or '').find('devthread quality run') >= 0


def command_label(command):
    """Program and known subcommand names of a shell command, without its other arguments."""
    labels = []
    for words in command_segments(command):
        while words and ASSIGNMENT.match(words[0]):
            words.pop(0)
        if not words:
            continue
        program, rest = words[0].rsplit('/', 1)[-1], words[1:]
        if not PROGRAM.match(program) or program in QUIET:
            continue
        if re.match(r'python[\d.]*$', program):
            program = 'python'
            if len(rest) > 1 and rest[0] == '-m' and PROGRAM.match(rest[1]):
                program += ' -m ' + rest[1]
        elif program == 'devthread':
            program = ' '.join([program] + [word for word in rest[:2] if WORD.match(word)])
        elif program in SUBCOMMANDS and rest and WORD.match(rest[0]):
            program += ' ' + rest[0]
            if rest[0] in SCRIPTS and len(rest) > 1 and WORD.match(rest[1]):
                program += ' ' + rest[1]
        if program not in labels:
            labels.append(program)
    return ', '.join(labels[:3]) or None


def moment(value):
    try:
        return value if datetime.fromisoformat(value).utcoffset() is not None else None
    except (TypeError, ValueError):
        return None


class Steps:
    """Collect the last steps of one session; formatting is deferred until they are known to be shown."""

    def __init__(self, root):
        self.root, self.rows, self.files, self.plan = root, deque(maxlen=STEPS * 3), {}, {}

    def add(self, kind, target=None, *, state='done', at=None, note=None):
        note = ' '.join(note.split())[:160] if isinstance(note, str) else None
        row = {'kind': kind, 'target': target, 'state': state, 'at': at, 'note': note or None}
        self.rows.append(row)
        return row

    def edited(self, path):
        path = relative(path, self.root)
        if path:
            # Re-inserting keeps the most recently edited files last.
            self.files[path] = self.files.pop(path, 0) + 1

    def settle(self):
        """Nothing is still running once the session has moved on."""
        for row in self.rows:
            if row['state'] == 'running':
                row['state'] = 'done'

    def claude(self, name, value, at):
        if name == 'TaskUpdate':
            task = str(value.get('taskId'))
            if value.get('status') == 'in_progress' and isinstance(value.get('activeForm'), str):
                self.plan[task] = value['activeForm']
            elif value.get('status'):
                self.plan.pop(task, None)
        elif name == 'TodoWrite' and isinstance(value.get('todos'), list):
            self.plan = {index: row['activeForm'] for index, row in enumerate(value['todos']) if isinstance(row, dict)
                         and row.get('status') == 'in_progress' and isinstance(row.get('activeForm'), str)}
        if name in ('TaskUpdate', 'TodoWrite', 'TaskCreate', 'TaskList', 'TaskGet', 'ToolSearch'):
            return None
        if name == 'Bash':
            return self.add('run', (str(value.get('command') or ''), str(self.root)), state='running', at=at,
                            note=value.get('description'))
        kind = TOOLS.get(name, 'tool')
        target = value.get('file_path') or value.get('notebook_path') or value.get('path')
        if kind == 'tool':
            target = name if isinstance(name, str) and re.match(r'^[\w-]{1,80}$', name) else None
        elif kind in ('read', 'search', 'edit'):
            target = relative(target, self.root)
        else:
            target = None
        return self.add(kind, target, state='running', at=at)

    def codex(self, item, at):
        kind, state = item.get('type'), 'failed' if item.get('status') in ('failed', 'declined') else 'done'
        if kind == 'FileChange' and isinstance(item.get('changes'), dict):
            for path in item['changes']:
                if state == 'done':
                    self.edited(path)
                self.add('edit', relative(path, self.root), state=state, at=at)
        elif kind == 'CommandExecution' and isinstance(item.get('command'), list):
            parsed = item.get('parsed_cmd')
            parsed = [row for row in parsed if isinstance(row, dict)] if isinstance(parsed, list) else []
            looks = {'read': 'read', 'search': 'search', 'list_files': 'search'}
            cwd = item.get('cwd') if isinstance(item.get('cwd'), str) else str(self.root)
            if parsed and all(row.get('type') in looks for row in parsed):
                for row in parsed:
                    path = row.get('path')
                    path = os.path.join(cwd, path) if isinstance(path, str) and path else None
                    self.add(looks[row['type']], relative(path, self.root), at=at)
            else:
                self.add('run', (str(item['command'][-1]) if item['command'] else '', cwd), state=state, at=at)
        elif kind == 'McpToolCall':
            tool = item.get('tool')
            self.add('tool', tool if isinstance(tool, str) and re.match(r'^[\w./-]{1,80}$', tool) else None, state=state, at=at)
        elif kind == 'ImageView':
            self.add('read', relative(item.get('path'), self.root), at=at)

    def result(self):
        steps = []
        for row in self.rows:
            row = dict(row, at=moment(row['at']), files=[])
            if isinstance(row['target'], tuple):
                command, cwd = row['target']
                row.update(target=command_label(command), files=command_files(command, self.root, cwd))
                if runs_checks(command):
                    row['kind'] = 'check'
                elif any(TESTS.match(label) for label in (row['target'] or '').split(', ')):
                    row['kind'] = 'test'
            last = steps[-1] if steps else None
            if last and all(last[key] == row[key] for key in ('kind', 'target', 'state', 'note', 'files')):
                last.update(at=row['at'], count=last['count'] + 1)
            else:
                steps.append(dict(row, count=1))
        plan = next(reversed(self.plan.values()), None) if self.plan else None
        return {'steps': steps[-STEPS:], 'plan': ' '.join(plan.split())[:160] if plan else None,
                'edited_files': [{'path': path, 'edits': count} for path, count in reversed(self.files.items())][:FILES],
                'edited_count': len(self.files)}
