# DevThread product development

Read docs/design/README.md, then the current contract and validation status relevant to the request.
Preserve native agent autonomy; Core must not call an LLM or launch agents.
Do not import fixed SDD stages, Spec Kit, a full Source Map, or a mandatory database.
Source commits/pushes/merges are user controlled. Shared Work Record commits are separately authorized during target initialization.
Do not modify the sibling spec-thread project.
Run .venv/bin/python -m unittest discover -s tests -v for Core changes. Native CLI smoke is opt-in and requires actual environment access/authentication; do not label deterministic fixtures as native success.
Keep current contracts and validation status aligned with actual behavior. Historical foundation-review is not a statement of current implementation status.
