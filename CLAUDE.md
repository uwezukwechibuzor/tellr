# CLAUDE.md

@AGENTS.md

## Claude Code specifics
- Read `AGENTS.md` (imported above) and `docs/ARCHITECTURE.md` before starting any task.
- Current milestone and progress live in `docs/PROGRESS.md`. Read it at the start of a session; update it at the end (what was done, what's next, open issues).
- Before writing integration code, fetch the vendor's current docs (WebFetch) instead of relying on memory.
- Run `make lint test` before declaring a task done; for hot-path changes also `make replay` and `make load N=20`.
- Use a todo list for any task with 3+ steps. Commit after each green sub-task with a conventional commit message (`feat(coach): ...`).
- If a task would require weakening a test, threshold, latency budget or tenant isolation, stop and ask.
- **Milestone gate:** before starting any milestone, confirm the previous milestone's gate passed (`make gate M=<n>` and `docs/gates/M<n>.md` exist and are green). If not, run it and fix failures first. Never start milestone n+1 with a red or missing gate.
