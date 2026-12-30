# Agent Fleet

Share working rules and skills across Claude Code, Codex, Kiro and Antigravity.
Use a scoped worker for one read, or hand a ticket to LoopKit for checks and
review. Each agent keeps its own login. No background service is required.

## Install

Use a trusted checkout on macOS or Linux with Git and either uv or Python
3.10+ with venv. Install at least one provider CLI. Sign in separately.
Put `~/.local/bin` on your PATH and keep the checkout in place.

```sh
git clone https://github.com/Agent-Fundamental/agent-fleet.git
cd agent-fleet
./bootstrap
fleet doctor --strict
```

The installer prepares a virtual environment with pytest and PyYAML, installs
the three pinned tools and checks the result. Use `./bootstrap --shared-only`
to skip provider configurations. A launcher for a different checkout or
Python environment is preserved as a conflict. Inspect and move it aside
before switching installations. Strict checks include the Python
dependencies, all three pinned tools and at least one provider on PATH.
To preview and install using your own Python environment instead, run

```sh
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

## Run a checked ticket

Run `python demo.py` with pytest and PyYAML installed to try the four tools
in a temporary home. It fetches pinned sources, uses a simulated provider,
rejects a floating image tag, passes a pinned image and pytest, simulates
both refusal and approval without delivery and reads back a local handoff.

In a trusted Git repository, `fleet init --ci --apply` adds sample contracts,
the evaluator and a GitHub workflow. Review and commit them before use.

```sh
fleet run --provider codex --reviewer agy --trust-contracts --max-calls 6 \
  --max-tokens 100000 'Implement unique(ids) DoD: WHEN invoice IDs repeat SHALL return False'
fleet usage
fleet handoff --goal 'Check duplicates' --done 'Ran ticket' --next 'Review diff' --run latest
fleet handoff --json
```

Text roles default to Claude. With `--provider auto`, Claude routes and
reviews, Codex implements code and infra, and Antigravity derives tests.
Select `claude`, `codex`, `agy` or `kiro` explicitly for all roles or override
the reviewer. Each `--fallback NAME` authorizes sending the same prompt to
another provider on a recognized quota error code or exact CLI diagnostic.
Other failures stop the run. Fleet sends ticket prompts through stdin.
Use a current CLI supporting the worker flags and Antigravity stream JSON.

The default cap is 12 calls including retries. Optional token and USD limits
are checked between calls and on receiving results. A single request can
overshoot. For providers without reported cost, supply a blended rate such
as `--price codex=2` in USD per million tokens when using `--max-usd`.
Missing usage blocks the corresponding limit, including Kiro token budgets.
`fleet usage RUN_ID` shows each attempt. Totals count known values and
separately report unpriced or unmetered calls. The ledger excludes prompts
and replies. Direct worker and review commands run outside this ledger.

Use an isolated account or container with no sensitive data. Text roles
use temporary working directories. Claude tools and Codex shell commands
are disabled. Antigravity plan mode and Kiro tool permissions can still
allow local reads. Generated tests and gate
commands can execute code. Inspect the evaluator before allowing
`--trust-contracts`. Native Claude `--tools` also trusts contracts and
disables Fleet routing and budgets. Inspect the gate and diff before approval.
Fleet always disables delivery. Use LoopKit directly for its delivery workflow.

## Local state

Keep project invariants in contracts and test them. Record decisions in the
project's ratchet. Fleet keeps the LoopKit journal and memory by project path
under `~/.local/state/agent-fleet/projects/` and usage under `runs/` beside it.
The handoff command uses chist to write an ignored `.agents/task.md` in
the repository. Add `--session ID` to point to an existing local session.
Keep sensitive details out of notes and retrieve history only as needed.

Optional tools stay off by default. [The evaluator](eval/fleet_eval.py) reads
a local chist database for aggregate turn, correction and delegation counts.
[The Git hook](hooks/dispatch) checks
staged lines and commit messages for long dashes. Installation leaves your Git
configuration untouched.
