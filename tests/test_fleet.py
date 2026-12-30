import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

import providers

FLEET = Path(__file__).resolve().parents[1] / "fleet"


def cli(home, *args):
    return subprocess.run([sys.executable, "-I", str(FLEET), *args], capture_output=True, text=True,
                          env=dict(os.environ, HOME=str(home), CODEX_HOME=str(home / ".codex")))


def test_install_is_repeatable_and_preserves_changes(tmp_path):
    assert cli(tmp_path, "install").returncode == 0
    assert not list(tmp_path.iterdir())
    assert cli(tmp_path, "install", "--apply").returncode == 0
    assert not cli(tmp_path, "install", "--apply").stdout
    assert cli(tmp_path, "doctor", "--strict").returncode != 0
    config = tmp_path / ".codex/config.toml"
    assert "150000" in config.read_text()
    config.write_text("keep")
    assert cli(tmp_path, "install", "--apply").returncode != 0
    assert config.read_text() == "keep"


def test_no_link_escape(tmp_path):
    (tmp_path / ".codex").symlink_to(tmp_path)
    assert cli(tmp_path, "install", "--apply").returncode != 0
    assert not (tmp_path / "config.toml").exists()


def test_shared_skill(tmp_path):
    src = tmp_path / ".config/agent-fleet/skills/demo"
    src.mkdir(parents=True)
    (src / "SKILL.md").write_text("demo")
    assert cli(tmp_path, "sync", "--apply").returncode == 0
    assert (tmp_path / ".agents/skills/demo").samefile(src)
    assert cli(tmp_path, "sync").stdout == ""


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(providers, "ROOT", tmp_path)
    monkeypatch.setenv("FLEET_RUN", "0" * 32)
    def configure(**kwargs):
        defaults = dict(provider="claude", reviewer=None, fallback=["agy"], calls=4, tokens=None,
                        usd=None, prices={})
        monkeypatch.setenv("FLEET_LIMITS", json.dumps({**defaults, **kwargs}))
    configure()
    return configure


def answer(cmd, **kwargs):
    data = {"result": "code", "total_cost_usd": 0.02, "usage": {"input_tokens": 10, "output_tokens": 3}}
    return subprocess.CompletedProcess(cmd, 0, json.dumps(data), "")


def test_quota_only_fallback(setup, monkeypatch):
    names = []
    def call(cmd, **kwargs):
        names.append(cmd[0])
        if cmd[0] == "claude":
            return subprocess.CompletedProcess(cmd, 1, "", "rate limit reached")
        reply = {"response": "OK", "usage": {"total_tokens": 7}}
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"event": "result", "result": reply}), "")
    monkeypatch.setattr(subprocess, "run", call)
    assert providers.invoke("code", {"prompt": "private-input"}) == "OK"
    assert names == ["claude", "agy"]
    assert "private-input" not in providers.ledger("0" * 32).read_text()


@pytest.mark.parametrize("error", ["invalid login", "invalid ticket: 429", "failed\nrate limit reached"])
def test_no_failover_on_error(setup, monkeypatch, error):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([], 1, "", error))
    with pytest.raises(ValueError, match="claude failed"):
        providers.invoke("code", {"prompt": "task"})


@pytest.mark.parametrize("limits", [{"tokens": 20}, {"usd": 0.03}, {"calls": 1}])
def test_budget_stops_next_result(setup, monkeypatch, limits):
    setup(**limits)
    monkeypatch.setattr(subprocess, "run", answer)
    assert providers.invoke("router", {"prompt": "task"}) == "code"
    with pytest.raises(ValueError, match="budget"):
        providers.invoke("code", {"prompt": "task"})


def test_missing_price_and_usage(setup, monkeypatch):
    setup(provider="agy", usd=1)
    with pytest.raises(ValueError, match="requires a price"):
        providers.invoke("router", {"prompt": "task"})
    setup(provider="kiro", tokens=123)
    with pytest.raises(ValueError, match="unavailable"):
        providers.invoke("code", {"prompt": "task"})
    setup(provider="kiro", usd=1, prices={"kiro": 2})
    with pytest.raises(ValueError, match="unavailable"):
        providers.invoke("code", {"prompt": "task"})


def test_private_inputs_and_structured_quota():
    for name in providers.PROVIDERS:
        argv, data = providers.command(name, "private-input", None, None)
        assert "private-input" in data and not any("private-input" in arg for arg in argv)
    assert providers.quota_error(subprocess.CompletedProcess([], 1, '{"error":{"code":429}}', ""))


def test_failed_and_interrupted_usage(setup, monkeypatch, capsys):
    def fail(cmd, **kwargs):
        data = {"is_error": True, "total_cost_usd": 0.5, "usage": {"total_tokens": 90}}
        return subprocess.CompletedProcess(cmd, 1, json.dumps(data), "")
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()
    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(ValueError, match="failed"):
        providers.invoke("router", {"prompt": "t"})
    monkeypatch.setattr(subprocess, "run", interrupt)
    with pytest.raises(KeyboardInterrupt):
        providers.invoke("code", {"prompt": "t"})
    providers.report("0" * 32)
    usage = json.loads(capsys.readouterr().out)
    assert (usage["calls"], usage["tokens"], usage["usd"], usage["unpriced"]) == (2, 90, 0.5, 1)
    assert [e["status"] for e in usage["events"]] == ["failed", "started"]


def test_expired_bridge_never_starts_a_provider(setup, monkeypatch):
    monkeypatch.setenv("LOOPKIT_CLAUDE_TIMEOUT", "1")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("unexpected call"))
    with pytest.raises(ValueError, match="deadline"):
        providers.invoke("code", {"prompt": "task"})


def test_tools_refuse_budget_and_cross_provider(tmp_path):
    for option in [("--max-calls", "1"), ("--provider", "codex")]:
        result = cli(tmp_path, "run", "--tools", *option, "check")
        assert result.returncode != 0 and "native Claude" in result.stderr


def test_codex_and_auto():
    data = [{"type": "item.completed", "item": {"type": "agent_message", "text": "reply"}},
            {"type": "turn.completed", "usage": {"input_tokens": 13, "output_tokens": 2}}]
    assert providers.parse("codex", "\n".join(map(json.dumps, data))) == ("reply", 15, None)
    assert providers.route("code", dict(provider="auto", fallback=["codex", "agy"])) == ["codex", "agy"]
