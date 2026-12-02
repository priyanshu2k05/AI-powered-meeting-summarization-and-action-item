# Technical Decisions Log

| ID | Date | Decision | Reason | Alternatives Rejected |
| :--- | :--- | :--- | :--- | :--- |
| D-001 | 2026-12-02 | Use a flat modular layout (`app/`, `src/`, `tests/`, `data/`, `samples/`) with `.gitkeep` placeholders in Phase 0. | Keeps imports simple, responsibilities separated, and easy to explain during a capstone viva; `.gitkeep` ensures git tracks empty folders in Phase 0 without adding application code. | Deeply nested `src/package_name/subpackage/` hierarchy (unnecessary boilerplate for a 2-day project); leaving folders untracked until Phase 1. |
| D-002 | 2026-12-02 | Add `GEMINI.md` at the repository root pointing to `RULES.md`, `CONTEXT.md`, `PROGRESS.md`, and `DECISIONS.md`. | Antigravity automatically discovers and loads `GEMINI.md` at the workspace root, ensuring persistent rule adherence across sessions and context resets. | Relying solely on memory files without a workspace rule entrypoint. |
