# DevThread product development

Read docs/design/README.md, then the current contract and validation status relevant to the request.
Preserve native agent autonomy; Core must not call an LLM or launch agents.
Do not import fixed SDD stages, Spec Kit, a full Source Map, or a mandatory database.
Source commits/pushes/merges are user controlled. Shared Work Record commits are separately authorized during target initialization.
Do not modify the sibling spec-thread project.
Run .venv/bin/python -m unittest discover -s tests -v for Core changes. Native CLI smoke is opt-in and requires actual environment access/authentication; do not label deterministic fixtures as native success.
Keep current contracts and validation status aligned with actual behavior. Historical foundation-review is not a statement of current implementation status.

Preserve the SpecThread installation experience: run `python3 devthread install` in the downloaded distribution, ask for the app project path and show all destinations, then start a native agent chat in the selected app with `$dev-thread init` for Codex or `/dev-thread init` for Claude Code. The project executable is used internally by the skill. Updates use `python3 devthread update` with remembered path confirmation. Do not replace project installation with a fixed global install. Keep virtualenv, pip, PATH, and long executable paths out of mandatory user setup. Never edit shell profiles for installation. Preserve existing app code and agent settings.

Automatically save Work Records locally when Git sharing is unavailable or disabled, including non-Git folders. Use the same selected Work Store for Team reads and writes. Mark local records unshared, preserve the selected backend, and never silently downgrade a shared project on network failure or upload existing local work when a remote is added.

Implement and validate against the complete user instruction (sections 1–29 plus approved revisions). Phases are sequencing. Track all outstanding implementation and validation in docs/design/coverage.md.
