r"""Run the experiment with real, independent Claude Code sessions (`claude -p`).

    python experiment/run_headless.py --claude "C:\path\to\claude.exe" --check
    python experiment/run_headless.py --claude "C:\path\to\claude.exe" [--model sonnet] [--reps 2]
                                      [--arms a,b,c] [--tasks t1,t2] [--budget 0.75]

This is the stricter version of the protocol: access is enforced by the client
instead of being requested in the prompt.

  arm a / b   only Read, Glob and Grep, confined to the arm's workspace (--restricted)
  arm d       no built-in tool at all; only the two MCP tools of the DCR server, with the
              catalog threshold of the first sessions (24 000 bytes: whole catalog at 270 documents)
  arm e       as d, with the threshold at 12 000 bytes, the current default: on 270 documents
              `catalog` answers with the overview first
  arm f       as e, with a one-line description of each group in the manifest

`--check` starts each configuration and prints the tools the session really
gets (one one-word model call per arm when logged in). Each run writes, in runs/:
<run>.stream.jsonl (full transcript), <run>.answer.md and <run>.metrics.json.
Run names carry an "h" prefix (ha-t1-1, …) so they never overwrite other runs.
Requires a logged-in Claude Code (`claude auth login`).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from common import ARMS, CORPUS, GROUPS_FILE, PROJECT, RUN_PREFIX, RUNS, TASKS, WORKSPACES, prompt

MCP_TOOLS = "mcp__dcr__catalog,mcp__dcr__resolve"

# Each DCR arm: (max_flat_catalog_bytes, group descriptions in the manifest). On the
# 270-document corpus (catalog of 20 640 bytes), 24 000 makes `catalog` answer with the
# whole catalog and 12 000 with the overview.
VARIANTS = {"c": (24_000, False), "d": (24_000, False), "e": (12_000, False), "f": (12_000, True)}


def child_env() -> dict:
    """Environment of a stand-alone session, even when launched from inside another one."""
    drop = ("CLAUDE_CODE_", "CLAUDE_AGENT_SDK_", "CLAUDE_PREVIEW_", "MCP_")
    return {k: v for k, v in os.environ.items() if not k.startswith(drop) and k not in ("CLAUDECODE", "CLAUDE_PID")}


def command(claude: str, arm: str, model: str, budget: float, mcp_config: Path | None) -> tuple[list[str], Path]:
    base = [
        claude, "-p", "--output-format", "stream-json", "--verbose", "--model", model,
        "--restricted", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
        "--permission-prompts", "none", "--max-budget-usd", str(budget),
    ]
    if arm in VARIANTS:  # over MCP these arms all talk to the same server; only the corpus copy differs
        empty = RUNS / "empty-cwd"
        empty.mkdir(parents=True, exist_ok=True)
        return base + ["--tools", "", "--mcp-config", str(mcp_config), "--allowedTools", MCP_TOOLS], empty
    workspace = WORKSPACES / ("classic" if arm == "a" else "index")
    return base + ["--tools", "Read,Glob,Grep"], workspace


def run_session(cmd: list[str], cwd: Path, text: str, timeout: int) -> list[dict]:
    done = subprocess.run(cmd, cwd=cwd, input=text.encode("utf-8"), capture_output=True, env=child_env(), timeout=timeout)
    events = []
    for line in done.stdout.decode("utf-8", errors="replace").splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return events


def metrics_of(run: str, events: list[dict]) -> dict:
    calls, requests = [], {}
    for event in events:
        message = event.get("message") if isinstance(event.get("message"), dict) else {}
        blocks = message.get("content") if isinstance(message.get("content"), list) else []
        if event.get("type") == "assistant":
            usage = message.get("usage") or {}
            requests[message.get("id")] = (
                usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
            )
            calls += [{"id": b["id"], "tool": b["name"], "input": b.get("input"), "bytes": None, "error": False} for b in blocks if b.get("type") == "tool_use"]
        elif event.get("type") == "user":
            for block in blocks:
                if block.get("type") != "tool_result":
                    continue
                content = block.get("content")
                text = content if isinstance(content, str) else "".join(part.get("text", "") for part in content or [] if isinstance(part, dict))
                for call in calls:
                    if call["id"] == block.get("tool_use_id"):
                        call["bytes"], call["error"] = len(text.encode("utf-8")), bool(block.get("is_error"))
    result = next((event for event in reversed(events) if event.get("type") == "result"), {})
    sizes = list(requests.values())
    usage = result.get("usage") or {}
    by_tool: dict[str, int] = {}
    for call in calls:
        by_tool[call["tool"]] = by_tool.get(call["tool"], 0) + 1
    # Same shape as collect.py, so that summarize.py reads both. Totals come from the
    # session's own final report; the per-request sizes only give the context growth.
    return {
        "run": run,
        "is_error": result.get("is_error", True),
        "model": list((result.get("modelUsage") or {}).keys()),
        "api_requests": len(sizes),
        "tool_calls": len(calls),
        "tool_calls_failed": sum(call["error"] for call in calls),
        "tool_calls_by_tool": by_tool,
        "documentation_bytes_received": sum(call["bytes"] or 0 for call in calls if not call["error"]),
        "tokens": {
            "prompt_total": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) + usage.get("cache_read_input_tokens", 0),
            "uncached_input": usage.get("input_tokens", 0),
            "cache_write": usage.get("cache_creation_input_tokens", 0),
            "cache_read": usage.get("cache_read_input_tokens", 0),
            "output": usage.get("output_tokens", 0),
            "context_first_request": sizes[0] if sizes else 0,
            "context_last_request": sizes[-1] if sizes else 0,
            "context_growth": (sizes[-1] - sizes[0]) if sizes else 0,
        },
        "cost_usd": result.get("total_cost_usd"),
        "duration_s": round(result.get("duration_ms", 0) / 1000, 1),
        # The client enforces the tool set here: what it refused is the only possible "violation".
        "access_violations": [str(denial)[:160] for denial in result.get("permission_denials") or []],
        "calls": [{k: call[k] for k in ("tool", "input", "bytes", "error")} for call in calls],
        "answer": result.get("result", ""),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--claude", required=True, help="path to the Claude Code executable")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--reps", type=int, default=2)
    parser.add_argument("--only-rep", type=int, default=None, help="run this repetition only (e.g. a pilot)")
    parser.add_argument("--arms", default="a,b,d")
    parser.add_argument("--tasks", default=",".join(TASKS))
    parser.add_argument("--budget", type=float, default=0.75, help="spending cap per session, in USD")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--check", action="store_true", help="only print the tools each configuration gets")
    args = parser.parse_args()

    if not (WORKSPACES / "index" / "INDEX.md").exists():
        sys.exit("run `python experiment/setup.py` first")
    RUNS.mkdir(exist_ok=True)
    arms = [arm for arm in args.arms.split(",") if arm in ARMS]
    configs: dict[str, Path | None] = {arm: None for arm in arms}

    # Each DCR arm runs the same server on a copy of the corpus whose catalog threshold is
    # written in the manifest. A run therefore does not depend on the engine's default,
    # which has changed since the first sessions (24 000 bytes then, 12 000 now).
    for arm in [arm for arm in arms if arm in VARIANTS]:
        limit, described = VARIANTS[arm]
        name = f"{limit}-groups" if described else str(limit)
        root = WORKSPACES / f"dcr-threshold-{name}"
        configs[arm] = RUNS / f"mcp-config-{name}.json"
        manifest = json.loads((CORPUS / "dcr.json").read_text(encoding="utf-8"))
        manifest["limits"] = {**manifest.get("limits", {}), "max_flat_catalog_bytes": limit}
        if not described:
            manifest.pop("groups", None)
        elif GROUPS_FILE.exists():
            manifest["groups"] = json.loads(GROUPS_FILE.read_text(encoding="utf-8"))
        wanted = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
        target = root / "dcr.json"
        # A copy is reused only while its manifest is the one this run would write: one made
        # from an older corpus would silently measure something else. A runner started in
        # parallel computes the same manifest and leaves the copy alone.
        if not target.exists() or target.read_bytes() != wanted.encode("utf-8"):
            if root.exists():
                shutil.rmtree(root)
            shutil.copytree(CORPUS, root)
            target.write_bytes(wanted.encode("utf-8"))
        # Always rewritten: it names this checkout and this interpreter.
        configs[arm].write_text(
            json.dumps({"mcpServers": {"dcr": {
                "command": sys.executable,
                "args": ["-m", "dcr", "--root", str(root), "mcp"],
                "env": {"PYTHONPATH": str(PROJECT)},
            }}}),
            encoding="utf-8",
        )

    if args.check:
        for arm in arms:
            cmd, cwd = command(args.claude, arm, args.model, args.budget, configs[arm])
            # The init event is emitted before the model is called; the prompt is as small as possible.
            events = run_session(cmd, cwd, "Réponds par le seul mot : OK", 120)
            init = next((event for event in events if event.get("subtype") == "init"), None)
            if init is None:
                print(f"arm {arm}: no init event (is the path to claude right?)")
                continue
            servers = [(server["name"], server["status"]) for server in init.get("mcp_servers", [])]
            print(f"arm {arm}: tools={init.get('tools')} mcp={servers}")
        return

    for task in [task for task in args.tasks.split(",") if task in TASKS]:
        for arm in arms:
            for rep in range(1, args.reps + 1):
                if args.only_rep not in (None, rep):
                    continue
                run = f"h{RUN_PREFIX}{arm}-{task}-{rep}"
                cmd, cwd = command(args.claude, arm, args.model, args.budget, configs[arm])
                text = prompt(arm, task, run, headless=True)
                (RUNS / f"{run}.prompt.txt").write_text(text, encoding="utf-8")
                started = time.time()
                events = run_session(cmd, cwd, text, args.timeout)
                (RUNS / f"{run}.stream.jsonl").write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in events), encoding="utf-8")
                metrics = metrics_of(run, events)
                answer = metrics.pop("answer")
                (RUNS / f"{run}.metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
                if metrics["is_error"]:
                    print(f"{run}: FAILED after {time.time() - started:.0f}s: {answer[:200]}", flush=True)
                    continue
                (RUNS / f"{run}.answer.md").write_text(answer, encoding="utf-8")
                print(f"{run}: requests={metrics['api_requests']} calls={metrics['tool_calls']} "
                      f"ctx_growth={metrics['tokens']['context_growth']} cost=${metrics['cost_usd']}", flush=True)
    print("then: python experiment/grade.py --details")


if __name__ == "__main__":
    main()
