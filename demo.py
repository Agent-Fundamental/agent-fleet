"""Exercise all four components in a throwaway home without calling a model."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

FAKE = r'''#!/usr/bin/env python3
import json, sys
prompt = sys.stdin.read()
reply = ("VERDICT: PASS" if "VERDICT:" in prompt else
         "def unique(ids): return len(ids) == len(set(ids))" if "GOAL:" in prompt else "code")
print(json.dumps({"result":reply, "usage":{"input_tokens":30,"output_tokens":10},"total_cost_usd":0.001}))
'''
TICKET = """Implement unique(ids) DoD: WHEN invoice IDs repeat SHALL return False.
Tests: from solution import unique
def test_unique():
    assert unique([1, 2]) and not unique([1, 1])
"""


def main():
    if (Path(sys.executable).parent / "claude").exists():
        raise SystemExit("Use a Python virtual environment without a claude executable for this demo")
    script = Path(__file__).resolve().with_name("fleet")
    with tempfile.TemporaryDirectory(prefix="fleet-demo-") as td:
        home = Path(td).resolve()
        project = home / "invoices"
        project.mkdir()
        fake = home / "claude"
        fake.write_text(FAKE)
        fake.chmod(0o700)
        env = dict(HOME=str(home), CODEX_HOME=str(home / ".codex"), LANG="en_US.UTF-8",
                   PATH=os.pathsep.join((str(home), str(Path(sys.executable).parent), os.environ["PATH"])),
                   LOOPKIT_BRAIN_CWD=str(home / "brain"), LOOPKIT_MAX_TURNS="1")
        def run(*args, ok=True, fetch=False, reply=""):
            child = dict(env)
            if fetch:
                for name in ("GIT_CONFIG_GLOBAL", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE"):
                    if name in os.environ:
                        child[name] = os.environ[name]
            result = subprocess.run(args, env=child, cwd=project, input=reply, capture_output=True, text=True,
                                    timeout=300)
            if (result.returncode == 0) != ok:
                raise RuntimeError((result.stdout + result.stderr)[-1200:])
            return result.stdout

        def fleet(*args, **kw):
            return run(str(home / ".local/bin/fleet"), *args, **kw)

        run(sys.executable, "-I", str(script), "install", "--with-tools", "--apply", fetch=True)
        fleet("doctor", "--strict")
        run("git", "init", "-q")
        fleet("init", "--ci", "--apply")
        assert (project / ".github/workflows/contracts-gate.yml").is_file()
        assert not fleet("init", "--ci", "--apply")
        manifest = project / "invoice.yml"
        try:
            for image, valid in [("latest", False), ("1.26.1", True)]:
                manifest.write_text("image: nginx:" + image + "\n")
                run("git", "add", ".")
                run("git", "-c", "user.name=Demo", "-c", "user.email=demo@example.invalid",
                    "commit", "-qm", "Set image " + image)
                if not valid:
                    fleet("run", TICKET, ok=False)
                output = fleet("run", "--trust-contracts", "--max-calls", "3", TICKET, ok=valid)
                if valid:
                    assert "gate=PASS" in output and "Approve?" in output, output
                    assert "approved (worker=" not in output, output
                else:
                    assert "gate=FAIL" in output and "Approve?" not in output, output
            assert json.loads(fleet("usage"))["calls"] == 5
            approved = fleet("run", "--trust-contracts", "--max-calls", "3",
                             TICKET.replace("invoice IDs", "payment IDs"), reply="yes\n")
            assert "gate=PASS" in approved and "approved (worker=" in approved, approved
            fleet("handoff", "--goal", "Check invoices", "--done", "Tests pass",
                  "--next", "Check delivery", "--run", "latest")
            note = json.loads(fleet("handoff", "--json"))
            assert note["run"].startswith("cli-") and note["next"] == "Check delivery"
            assert not run("git", "status", "--porcelain")
            print("Installed. Rejected a floating image. Passed pytest and contracts with a pinned image.")
            print("Simulated refusal and approval passed. No delivery. Local handoff recovered.")
        finally:
            for line in run("git", "worktree", "list", "--porcelain").splitlines():
                if line.startswith("worktree ") and Path(line[9:]) != project:
                    run("git", "worktree", "remove", "--force", line[9:])


if __name__ == "__main__":
    main()
