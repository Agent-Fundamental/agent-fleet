# Agent Fleet

Share working rules and skills across Claude Code, Codex, Kiro and Antigravity.
Use a scoped worker for one read, or hand a ticket to LoopKit for checks and
review. Each agent keeps its own login. No background service is required.

## Install

Use a trusted checkout on macOS or Linux with Git and Python 3.10+.
Install and sign in to the agent CLIs you use separately. Choose a Python
environment with pytest for LoopKit test gates and PyYAML for contract checks.
Put `~/.local/bin` on your PATH.

```sh
git clone https://github.com/Agent-Fundamental/agent-fleet.git
cd agent-fleet
./fleet install --with-tools
./fleet install --with-tools --apply
fleet doctor
```

The first invocation previews the paths and pins. The second creates missing
files. For an existing setup, add `--shared-only` to both commands to install
only the launcher, shared rules and requested tools. Keep this checkout in
place. The launcher uses the interpreter and checkout chosen at install time.

- `fleet install` without `--with-tools` works offline. `fleet deps --apply`
  installs the three revisions in [fleet.lock](fleet.lock) under
  `~/.local/share/agent-fleet`. It selects Python sources and project
  templates. Existing global CLI installations stay separate.
- Review conflicts manually. New files may already have been created when a
  conflict returns a nonzero status. Check paths before undoing an install.
  Remove only the files or links Fleet reported creating.
- Fleet checks the installed source files against the digest in the lockfile.
  If files drift, inspect and move the affected revision aside before reinstalling.
- `fleet status` lists installed tools. `fleet doctor` also checks for missing
  core files, incomplete dependency installs and broken skill links.
  CLI discovery checks PATH only. It never logs in or starts a paid session.

## Share a skill

Put a trusted skill at `~/.config/agent-fleet/skills/<name>/SKILL.md`, with its
supporting files in that directory. Run `fleet skills list`, preview with
`fleet sync`, then run `fleet sync --apply`. Each agent sees the same directory
through a link. Remove a retired skill's links manually. See `fleet agents list`
for the destinations defined in [agents.json](config/agents.json).

Each [entry point](config/entrypoint.md) tells interactive agents to read
[`~/.config/agent-fleet/rules.md`](config/rules.md). For existing setups, merge
the guidance into your own instructions. Keep model preferences, account
settings, private skills, MCP credentials and transcripts outside this repo.

## Choose one execution path

| Need | Command | Boundary |
| --- | --- | --- |
| Trace a caller | `fleet worker code "Trace the parser and cite lines"` | Codex worker profile in its read-only sandbox |
| Summarize many files | `fleet worker research "Summarize docs/ in five bullets"` | Antigravity Medium, JSON output |
| Second opinion | `fleet worker reader "Check the assumptions in README.md"` | Kiro with file reads trusted |
| Review a committed branch | Fetch the trusted remote, then `fleet review origin/main` | Accepts a local base. Read the final verdict. Exit status reports CLI execution only |
| Start a project | `fleet init`, then `fleet init --apply` | [AI Delivery Bible](https://github.com/Agent-Fundamental/ai-delivery-bible) rules, sample contracts and checks in the current directory |
| Resume work | `fleet index`, `fleet search "parser"`, `fleet resume ID` | [chist](https://github.com/Agent-Fundamental/chist) indexes local transcripts on explicit request |
| Run a ticket | `fleet run 'Parse CSV DoD: WHEN invoice IDs repeat SHALL reject the file'` | [LoopKit](https://github.com/Agent-Fundamental/loopkit) owns routing, gate, review, retries and human approval |

Workers receive `[WORKER]` to skip startup reads and nested delegation. The
prefix is an instruction. It cannot change sandbox permissions or remove
context already injected. Inspect provider permissions and inherited MCP
servers. Use isolated workspaces without production credentials.

The installer honors an absolute `CODEX_HOME` for Codex files.
Codex uses [the worker profile](config/worker.config.toml) only for worker
calls. Check that your account supports its model ID. For an existing config,
merge [the 150,000-token compact limit](config/config.toml) above the first
TOML table. Antigravity's [indicators](config/settings.json) display usage.

LoopKit calls Claude directly. Fleet disables delivery even after approval.
Use `--tools` only for trusted tickets in an isolated repo. Generated tests
and explicit gate commands can execute local code even without agent tools.
Inspect the actual gate and diff. A compile check alone cannot establish
the acceptance criteria. Use LoopKit directly for its native delivery workflow.

## Local state

Keep project invariants in contracts and test them. Record decisions in the
project's ratchet. For cross-session work, check `git check-ignore .agents/task.md`
before using local handoff notes. Exclude `.agents/`, `.loopkit_memory/` and
`run_journal.jsonl` locally. Retrieve history only as needed.

Optional tools stay off by default. [The evaluator](eval/fleet_eval.py) reads
a local chist database for aggregate turn, correction and delegation counts.
[The Git hook](hooks/dispatch) checks
staged lines and commit messages for long dashes. Installation leaves your Git
configuration untouched.
