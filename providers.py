"""Text providers for a single LoopKit run. Never persist prompts or responses."""
import fcntl
import json
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

PROVIDERS = ("claude", "codex", "agy", "kiro")
ROLES = ("router", "derive", "code", "infra", "reviewer")
QUOTA = re.compile(r"(?:error: )?(?:(?:http )?429(?: too many requests)?|rate[ _-]?limit(?:[ _-](?:reached|exceeded))?|insufficient[_ ]quota|quota (?:exceeded|exhausted)|usage limit reached|out of credits)\.?", re.I)
ROOT = Path.home() / ".local/state/agent-fleet"


def setup(args):
    options = dict(provider=args.provider, reviewer=args.reviewer, fallback=args.fallback,
                   calls=args.max_calls, tokens=args.max_tokens, usd=args.max_usd, prices={})
    for entry in args.price:
        provider, sep, price = entry.partition("=")
        if provider not in PROVIDERS or not sep:
            raise ValueError("price must be provider=USD_per_million_tokens")
        options["prices"][provider] = float(price)
    for value in [args.max_calls, args.max_tokens, args.max_usd, *options["prices"].values()]:
        if value is not None and (value <= 0 or not math.isfinite(value)):
            raise ValueError("limits and prices must be positive and finite")
    run = uuid4().hex
    ledger(run).touch(mode=0o600, exist_ok=False)
    os.environ.update(FLEET_LIMITS=json.dumps(options), FLEET_RUN=run)
    print("Fleet run", run, flush=True)
    return run


def route(role, options):
    primary = options["provider"]
    if primary == "auto":
        primary = {"code": "codex", "infra": "codex", "derive": "agy"}.get(role, "claude")
    if role == "reviewer":
        primary = options["reviewer"] or primary
    return list(dict.fromkeys([primary, *options["fallback"]]))


def command(name, prompt, model, remaining):
    if name == "claude":
        cmd = ["claude", "-p", "--output-format", "json", "--tools", "", "--disable-slash-commands",
               "--no-session-persistence", "--strict-mcp-config", "--disallowedTools", "mcp__*",
               "--permission-mode", "dontAsk"]
        if model:
            cmd += ["--model", model]
        if remaining is not None:
            cmd += ["--max-budget-usd", str(remaining)]
        return cmd, prompt
    if name == "codex":
        return ["codex", "exec", "-p", "worker", "--ignore-user-config", "-s", "read-only",
                "--disable", "shell_tool", "--disable", "unified_exec", "--json",
                "--skip-git-repo-check", "--ephemeral", "-"], prompt
    if name == "agy":
        message = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
        return ["agy", "--mode", "plan", "--sandbox", "--model", "gemini-4-neon-medium",
                "--disable-slash-commands", "--input-format", "stream-json",
                "--output-format", "stream-json", "-p", ""], message
    if name == "kiro":
        return ["kiro-cli", "chat", "--no-interactive", "--trust-tools="], prompt
    raise ValueError("unknown provider")


def quota_error(result):
    if not result.stdout.strip() and QUOTA.fullmatch(result.stderr.strip()):
        return True
    try:
        data = json.loads(result.stdout.strip().splitlines()[-1])
        if data.get("event") == "result":
            data = data["result"]
        error = data.get("error", {})
        code = error.get("code") or error.get("type")
        return str(code).lower() in {"429", "rate_limit_exceeded", "insufficient_quota", "rate_limit_error"}
    except (ValueError, KeyError, IndexError, AttributeError):
        return False


def parse(name, raw):
    if name == "kiro":
        return raw.strip(), None, None
    if name == "codex":
        events = [json.loads(line) for line in raw.splitlines() if line]
        messages = [e["item"]["text"] for e in events if e.get("type") == "item.completed"
                    and e.get("item", {}).get("type") == "agent_message"]
        usage = [e.get("usage") for e in events if e.get("type") == "turn.completed"]
        failed = not messages or not usage or any(e.get("type") in ("turn.failed", "error") for e in events)
        tokens = sum(u["input_tokens"] + u["output_tokens"] for u in usage) if usage else None
        return None if failed else messages[-1], tokens, None
    if name == "agy":
        events = [json.loads(line) for line in raw.splitlines() if line.strip()]
        if not events or events[-1].get("event") != "result":
            raise ValueError("missing final result")
        data = events[-1]["result"]
    else:
        data = json.loads(raw)
    failed = data.get("is_error") or data.get("error") or data.get("status") in ("error", "failed")
    usage = data.get("usage") or {}
    tokens = usage.get("total_tokens")
    if tokens is None and "input_tokens" in usage and "output_tokens" in usage:
        tokens = sum(usage.get(k, 0) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                               "cache_read_input_tokens", "thinking_tokens"))
    reply = data.get("result" if name == "claude" else "response")
    return None if failed else reply, tokens, data.get("total_cost_usd")


def ledger(run):
    if not re.fullmatch("[0-9a-f]{32}", run):
        raise ValueError("invalid run id")
    folder = ROOT / "runs"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder / (run + ".jsonl")


def totals(rows):
    return dict(calls=len(rows), tokens=sum(r["tokens"] or 0 for r in rows),
                usd=round(sum(r["usd"] or 0 for r in rows), 9),
                unmetered=sum(r["tokens"] is None for r in rows),
                unpriced=sum(r["usd"] is None for r in rows))


def attempts(stream):
    rows = {}
    for i, line in enumerate(stream):
        entry = json.loads(line)
        rows[entry.get("id", i)] = entry
    return list(rows.values())


def report(run=None):
    paths = [ledger(run)] if run else sorted((ROOT / "runs").glob("*.jsonl"))
    rows = []
    for path in paths:
        if path.is_symlink():
            raise ValueError("symlinked usage log")
        with path.open() as stream:
            rows += attempts(stream)
    print(json.dumps(dict(**totals(rows), **({"events": rows} if run else {}))))


def invoke(role, payload):
    # Leave the bridge time to reap the child and log failures before LoopKit times out.
    deadline = time.monotonic() + int(os.environ.get("LOOPKIT_CLAUDE_TIMEOUT", "180")) - 2
    opts = json.loads(os.environ["FLEET_LIMITS"])
    prompt = "[WORKER] Answer using the supplied text only. No tools, delegation or file access.\n" + payload["prompt"]
    path = ledger(os.environ["FLEET_RUN"])
    fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a+") as stream, TemporaryDirectory(prefix="fleet-text-") as cwd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        stream.seek(0)
        rows = attempts(stream)
        for name in route(role, opts):
            spent = totals(rows)
            for key in ("calls", "tokens", "usd"):
                if opts[key] is not None and spent[key] >= opts[key]:
                    raise ValueError(key + " budget exhausted")
            if opts["tokens"] and (spent["unmetered"] or name == "kiro"):
                raise ValueError("token usage unavailable")
            if opts["usd"] and name == "kiro":
                raise ValueError("Kiro usage unavailable for USD budgets")
            price = opts["prices"].get(name)
            if opts["usd"] and (spent["unpriced"] or (name != "claude" and not price)):
                raise ValueError("USD budget requires a price for this provider")
            remaining = opts["usd"] - spent["usd"] if opts["usd"] else None
            cmd, stdin = command(name, prompt, payload.get("model"), remaining)
            event = dict(role=role, provider=name, tokens=None, usd=None, status="failed", timestamp=int(time.time()))
            timeout = deadline - time.monotonic()
            if timeout <= 0:
                raise ValueError("provider deadline exhausted")
            event["id"] = uuid4().hex
            stream.write(json.dumps(dict(event, status="started")) + "\n")
            stream.flush()
            try:
                result = subprocess.run(cmd, input=stdin, text=True, capture_output=True, cwd=cwd, timeout=timeout)
                if result.returncode and quota_error(result):
                    event["status"] = "quota"
                text, tokens, cost = parse(name, result.stdout)
                if tokens is not None and (type(tokens) is not int or tokens < 0):
                    raise ValueError("invalid usage")
                if cost is None and price and tokens is not None:
                    cost = tokens * price / 1_000_000
                    event["estimated"] = True
                if cost is not None and (type(cost) not in (float, int) or cost < 0 or not math.isfinite(cost)):
                    raise ValueError("invalid cost")
                event.update(tokens=tokens, usd=cost)
                if result.returncode or not isinstance(text, str) or not text.strip():
                    raise ValueError("provider failed")
                event["status"] = "ok"
                if (opts["tokens"] and (tokens is None or spent["tokens"] + tokens > opts["tokens"])) or (
                        remaining is not None and (cost is None or cost > remaining)):
                    event["status"] = "budget"
            except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError, AttributeError):
                pass
            rows.append(event)
            stream.write(json.dumps(event) + "\n")
            stream.flush()
            if event["status"] == "ok":
                return text
            if event["status"] != "quota":
                raise ValueError(name + " " + event["status"])
        raise ValueError("provider quota exhausted")
