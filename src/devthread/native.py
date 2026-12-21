"""Install the project-scoped DevThread entry point in native agent skill directories."""
from .core import Error, atomic
import hashlib
from . import __version__

SKILL_DIRS = {'AGENTS.md': '.agents', 'CLAUDE.md': '.claude'}
SKILL = """---
name: dev-thread
description: Initialize DevThread and manage project Work Records. Use for explicit init, work registration, status, managed execution, resume, Monitor, or Team requests.
---

# DevThread

Core version: {version}.

Use the current application project root and its installed `{command}` executable.
Keep ordinary direct development requests direct. Activate managed work when the user asks for it.

- For `init`, run `{command} init` and report the actual storage mode. Run `{command} context discover` and reuse existing context via `context show`. In a brownfield project, read the relevant existing docs and entry points with a bounded discovery pass. Save reviewed areas with `context save AREA --stdin` using summary, refs, paths and confirmed related_features for feature-to-feature links. Leave unsupported areas unknown. In greenfield, record only established facts. Do not start a task or generate work records during init.
- For task registration, translate the user's intent into a Work Record and save it through the Core. For follow-up tasks use a new UUID, include confirmed relations (depends_on, fixes, extends, supersedes, related_to). Registration ends when a record has been saved.
- For work status, read the current records and report the requested items, their state and scope. Use context show features/NAME for a specific feature and context save features/NAME to update its evidence. Use work list --title for title filters, work show for UUID details, and work history for revisions.
- For managed execution or resume, follow the project guide at `.devthread/agent-guide.md`. Read the latest revision, check dependencies and overlap with active work, then obtain the claim or resume result before changing code. Ask only when selection or actual previous-session state cannot be determined.
- For multiple or all pending tasks, run `{command} work plan ID ...` or `{command} work plan --all-pending`. Check the affected component and API contracts in the source, not only declared paths. Sequence overlapping or uncertain work, use native parallelism for independently reviewed work where available, and claim each execution unit just before it starts. Recheck expanded scope and verify every Work Record separately.
- Before managed work or an explicit context refresh, inspect context freshness and read only relevant areas. For changed API, feature, architecture or rules, confirm the effect against code before saving affected areas. For brownfield discovery, inspect actual feature entry points, component connections, data flows, integrations, manifests and checks. Report gaps as unknown.
- Verify work independently before completing. If publication or integration is requested, record the verified Git commit with work publish or run target-branch checks with work integrate. Only report the stage the Core verified.
- For explicit migration requests, preview work migrate, team-connect, or work migrate-local. Apply with --apply only when authorized. For Git/Team server cutover the administrator uses team-admin switch. Resolve UUID conflicts before transferring records.
- For Monitor or Team, open the respective web dashboard via `{command} monitor --web` or `{command} team --web` when the user requests the screen. Use CLI JSON for status questions. Report recorded status as such.
- Run command and JSON steps yourself. Show the user decisions, results and actionable errors in natural language.
"""


def skill_paths(project, entries):
    for entry in entries:
        directory = SKILL_DIRS.get(entry['path'])
        if directory:
            yield project.root / directory / 'skills/dev-thread/SKILL.md'


def sync_skills(project, manifest, *, apply=True):
    """Validate all skill destinations before updating any of them."""
    old = manifest.get('skills', {})
    content = SKILL.format(command=manifest['command'], version=__version__).encode()
    digest = hashlib.sha256(content).hexdigest()
    pending = []
    for path in skill_paths(project, manifest['files']):
        relative = path.relative_to(project.root).as_posix()
        if any(parent.is_symlink() for parent in (path, *path.parents) if parent.is_relative_to(project.root)):
            raise Error('PATH', 'Skill symlink preserved: ' + relative)
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() not in (old.get(relative), digest):
            raise Error('CONFIG', 'Existing skill preserved: ' + relative)
        pending.append((path, relative))
    if apply:
        for path, _ in pending:
            if not path.exists() or path.read_bytes() != content:
                atomic(path, content.decode(), raw=True)
        manifest['skills'] = {relative: digest for _, relative in pending}


def remove_skills(project, manifest):
    preserved = []
    for path in skill_paths(project, manifest['files']):
        relative = path.relative_to(project.root).as_posix()
        expected = manifest.get('skills', {}).get(relative)
        if not expected:
            continue
        if any(parent.is_symlink() for parent in (path, *path.parents) if parent.is_relative_to(project.root)):
            preserved.append(relative)
        elif path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() == expected:
                path.unlink()
            else:
                preserved.append(relative)
    return preserved
