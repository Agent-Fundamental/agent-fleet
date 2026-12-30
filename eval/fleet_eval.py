"""Compare chist sessions by tool. Only aggregate counts leave the local index."""
import argparse
from contextlib import closing
from datetime import date
from pathlib import Path
import re
import sqlite3

CORRECTION = re.compile(r"\b(sai|nhầm|không phải|ko phải|chưa đúng|sao lại|revert|wrong|undo|ủa)\b", re.I)
DELEGATE = re.compile(
    r'codex exec|agy --model|kiro-cli chat|invoke_sub_agent|"Task"|subagent|agent-review|'
    r'\[tool_use:(?:Task|Agent|(?:(?:functions|collaboration)\.)?spawn_agent)\]', re.I)
DASH = re.compile(r"[\u2013\u2014]")


def sessions(path, days):
    query = """
        SELECT session_id, role, timestamp, content FROM messages
        WHERE session_id IN (SELECT session_id FROM messages WHERE timestamp >= date('now', ?))
        ORDER BY session_id, seq
    """
    rows = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for sid, role, ts, content in db.execute(query, (f"-{days} day",)):
            tool = sid.split("-")[0]
            row = rows.setdefault(sid, dict(
                tool=tool if tool in ("codex", "kiro", "agy") else "claude",
                start=None, turns=0, corrections=0, delegated=False, dash=False,
                worker=False,
            ))
            content = content or ""
            if ts and (not row["start"] or ts < row["start"]):
                row["start"] = ts
            if role == "user":
                prompt = content.lstrip()
                if not prompt or prompt.startswith(("<environment_context>", "<system-reminder>", "# AGENTS.md instructions")):
                    continue
                if not row["turns"]:
                    row["worker"] = prompt.startswith("[WORKER]")
                row["turns"] += 1
                if row["turns"] > 1 and CORRECTION.search(prompt):
                    row["corrections"] += 1
            elif role == "tool_use":
                row["delegated"] |= bool(DELEGATE.search(content))
            elif role == "assistant":
                row["dash"] |= bool(DASH.search(content))
    return [r for r in rows.values() if r["turns"] and r["start"] and not r["worker"]]


def pct(count, total):
    return f"{100 * count / total:.0f}%" if total else "-"


def report(rows, label):
    print(f"\n## {label}")
    headers = ["tool", "sessions", "turns/session", "correction rate", "delegation", "dash leak"]
    print("| " + " | ".join(headers) + " |")
    print("|" + "---|" * len(headers))
    for tool in sorted({r["tool"] for r in rows}) + ["ALL"]:
        group = [r for r in rows if tool in ("ALL", r["tool"])]
        n = len(group)
        turns = sum(r["turns"] for r in group)
        fields = [tool, str(n), f"{turns / n:.1f}" if n else "-",
                  pct(sum(r["corrections"] for r in group), turns),
                  pct(sum(r["delegated"] for r in group), n),
                  pct(sum(r["dash"] for r in group), n)]
        print("| " + " | ".join(fields) + " |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path.home() / ".claude/history.db")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--split", type=date.fromisoformat, help="YYYY-MM-DD")
    args = parser.parse_args()
    if args.days < 1 or not args.db.is_file():
        parser.error("pass a positive --days value and an existing chist database with --db")
    rows = sessions(args.db, args.days)
    if args.split:
        split = args.split.isoformat()
        report([r for r in rows if r["start"] < split], f"before {split}")
        report([r for r in rows if r["start"] >= split], f"from {split}")
    else:
        report(rows, f"last {args.days} days")
