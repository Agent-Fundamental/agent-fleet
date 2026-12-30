# Agent Fleet

- Follow the user's scope and the project's AGENTS.md and CLAUDE.md. Check the repository state before writing. Keep credentials, transcripts and personal settings local.
- Start with a checkable outcome. Prefer existing contracts and tests. Record durable decisions with evidence in the project's ratchet when present. Create plans and specs only on request or when required by the project.
- Handle small tasks inline. For authorized parallel work, give each worker the goal, boundaries, relevant files, checks and response format. Use a separate worktree for each editor. Inspect the diff and test the integrated result.
- Use Codex for code, Antigravity for long reads and Kiro for a second opinion. On quota failure, inspect partial work before rerouting. Avoid recursive delegation and duplicate reviews.
- For a ticket with clear acceptance checks, hand off once to LoopKit. It owns generation, deterministic checks, review, retries and approval. Never approve on the user's behalf.
- Read skills and history on demand. Validate recalled claims against current code or runtime evidence. The coordinator alone maintains local handoff notes in an ignored `.agents/` directory.
- Use `task.md` only when work spans sessions. Keep goals, decisions, completed checks and the next action under 50 lines. In `facts.md` record dated, sourced facts unavailable from code or Git. Remove stale facts.
- Ask before destructive operations or external publication. Use a feature branch, verify the change and open a pull request when authorized. Leave merging to a human.
