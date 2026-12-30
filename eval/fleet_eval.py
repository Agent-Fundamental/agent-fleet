"""Compare chist sessions by tool. Azure DevOps PR lookups are opt-in."""
import argparse
from contextlib import closing
from datetime import date
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

CORRECTION = re.compile(r"\b(sai|nhầm|không phải|ko phải|chưa đúng|sao lại|revert|wrong|undo|ủa)\b", re.I)
DELEGATE = re.compile(
    r'codex exec|agy --model|kiro-cli chat|invoke_sub_agent|"Task"|subagent|agent-review|'
    r'\[tool_use:(?:Task|Agent|(?:functions\.)?spawn_agent)\]', re.I)
CREATE_PR = re.compile(r"\baz\s+repos\s+pr\s+create\b")
DASH = re.compile(r"[\u2013\u2014]")


def sessions(path, days, org):
    query = """
        SELECT session_id, role, timestamp, content FROM messages
        WHERE session_id IN (SELECT session_id FROM messages WHERE timestamp >= date('now', ?))
        ORDER BY session_id, seq
    """
    part = r'[^/?#\s"<>]+'
    pr_link = re.compile(
        re.escape(org) + rf'/(?:{part}/)?'
        rf'(?:_git/{part}/pullrequest|_apis/git/(?:repositories/{part}/)?pullrequests)'
        r"""/([0-9]+)/?(?=[?#]|[.,!;:]*(?:$|[\s"'<>)\]}]))""", re.I,
    ) if org else None
    rows = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for sid, role, ts, content in db.execute(query, (f"-{days} day",)):
            tool = sid.split("-")[0]
            row = rows.setdefault(sid, dict(
                tool=tool if tool in ("codex", "kiro", "agy") else "claude",
                start=None, turns=0, corrections=0, delegated=False, dash=False,
                worker=False, creating=False, prs={},
            ))
            content = content or ""
            was_creating = row["creating"]
            row["creating"] = False
            if ts and (not row["start"] or ts < row["start"]):
                row["start"] = ts
            if role == "user":
                prompt = content.lstrip()
                if not prompt or prompt.startswith(("<", "# AGENTS.md")):
                    continue
                if not row["turns"]:
                    row["worker"] = prompt.startswith("[WORKER]")
                row["turns"] += 1
                if row["turns"] > 1 and CORRECTION.search(prompt):
                    row["corrections"] += 1
            elif role == "tool_use":
                row["creating"] = bool(pr_link and CREATE_PR.search(content))
                row["delegated"] |= bool(DELEGATE.search(content))
            elif role == "assistant":
                row["dash"] |= bool(DASH.search(content))
            if was_creating and ts and role in ("pr-link", "tool_result"):
                numbers = set(pr_link.findall(content))
                if len(numbers) == 1:
                    row["prs"].setdefault(numbers.pop(), ts)
    return [r for r in rows.values() if r["turns"] and r["start"] and not r["worker"]]


def az(org, *args):
    result = subprocess.run(["az", *args, "--org", org, "-o", "json"], capture_output=True, text=True)
    if result.returncode or not result.stdout:
        print("Azure DevOps lookup failed. PR metrics may be incomplete.", file=sys.stderr)
        return None
    return json.loads(result.stdout)


def outcomes(rows, org, author):
    first = {}
    for row in rows:
        for number, ts in row["prs"].items():
            if number not in first or ts < first[number][0]:
                first[number] = ts, row
    for row in rows:
        row["outcomes"] = []
    for number, (_, row) in first.items():
        pr = az(org, "repos", "pr", "show", "--id", number)
        if not pr or pr["createdBy"]["uniqueName"].casefold() != author.casefold():
            continue
        if pr["creationDate"][:10] < row["start"][:10]:
            continue
        status = pr["status"]
        if status == "completed":
            repo = pr["repository"]
            result = az(org, "devops", "invoke", "--area", "git", "--resource", "pullRequestIterations",
                        "--api-version", "7.1", "--route-parameters", f"project={repo['project']['name']}",
                        f"repositoryId={repo['id']}", f"pullRequestId={number}")
            count = len(result["value"]) if result else 0
            status = "unknown" if not count else ("clean" if count == 1 else "reworked")
        row["outcomes"].append(status)


def pct(count, total):
    return f"{100 * count / total:.0f}%" if total else "-"


def report(rows, label, with_prs):
    print(f"\n## {label}")
    headers = ["tool", "sessions", "turns/session", "correction rate", "delegation", "dash leak"]
    if with_prs:
        headers.extend(["own PRs", "unknown iterations", "clean merge", "merged after rework", "abandoned"])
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
        if with_prs:
            statuses = [s for r in group for s in r["outcomes"]]
            categories = ("clean", "reworked", "abandoned")
            closed = sum(statuses.count(s) for s in categories)
            fields.extend([str(len(statuses)), str(statuses.count("unknown"))])
            fields.extend(pct(statuses.count(s), closed) for s in categories)
        print("| " + " | ".join(fields) + " |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path.home() / ".claude/history.db")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--split", type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--org", help="opt in to PR lookups for https://dev.azure.com/ORG")
    parser.add_argument("--author", help="Azure DevOps uniqueName for your own PRs")
    args = parser.parse_args()
    if args.days < 1 or not args.db.is_file():
        parser.error("pass a positive --days value and an existing chist database with --db")
    if bool(args.org) != bool(args.author) or (
        args.org and not re.fullmatch(r"https://dev\.azure\.com/[a-zA-Z0-9-]+", args.org)
    ):
        parser.error("provide both --org https://dev.azure.com/ORG and --author NAME")
    rows = sessions(args.db, args.days, args.org)
    if args.org:
        outcomes(rows, args.org, args.author)
    if args.split:
        split = args.split.isoformat()
        report([r for r in rows if r["start"] < split], f"before {split}", args.org)
        report([r for r in rows if r["start"] >= split], f"from {split}", args.org)
    else:
        report(rows, f"last {args.days} days", args.org)
