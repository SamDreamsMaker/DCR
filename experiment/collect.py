"""Extract objective metrics from agent transcripts (Claude Code JSONL).

    python experiment/collect.py <transcripts-dir>

runs/agents.json maps each run to its agent id; the transcript of agent X is
<transcripts-dir>/agent-X.jsonl. For every run this writes:

  runs/<run>.metrics.json   token usage per request (as reported by the API), tool calls, timing
  runs/<run>.trace.json     the ordered tool calls: tool, target, result size, error flag

Nothing is estimated here: token counts are the provider's usage figures.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from common import RUNS, WORKSPACES, arm_of

DOC_TOOLS = {"Read", "Glob", "Grep"}
SHELL_TOOLS = {"Bash", "PowerShell"}


def _target(name: str, tool_input: dict) -> str:
    for key in ("file_path", "pattern", "command", "path"):
        if key in tool_input:
            extra = f" in {tool_input['path']}" if key == "pattern" and "path" in tool_input else ""
            return str(tool_input[key])[:300] + extra
    return json.dumps(tool_input, ensure_ascii=False)[:300]


def _result_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(block.get("text", "") for block in content if isinstance(block, dict))
    return ""


def parse(path: Path, run: str) -> tuple[dict, list[dict]]:
    requests: dict[str, dict] = {}  # one entry per API response (message id)
    calls: dict[str, dict] = {}
    order: list[str] = []
    stamps: list[datetime] = []

    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "timestamp" in item and item.get("type") in ("user", "assistant"):
            stamps.append(datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00")))
        message = item.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), list):
            continue
        if item.get("type") == "assistant":
            usage = message.get("usage") or {}
            requests[message["id"]] = {
                "input": usage.get("input_tokens", 0),
                "cache_write": usage.get("cache_creation_input_tokens", 0),
                "cache_read": usage.get("cache_read_input_tokens", 0),
                "output": usage.get("output_tokens", 0),
            }
            for block in message["content"]:
                if block.get("type") == "tool_use":
                    calls[block["id"]] = {
                        "tool": block["name"],
                        "target": _target(block["name"], block.get("input") or {}),
                        "result_bytes": None,
                        "error": False,
                    }
                    order.append(block["id"])
        elif item.get("type") == "user":
            for block in message["content"]:
                if block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                    call = calls[block["tool_use_id"]]
                    call["result_bytes"] = len(_result_text(block.get("content")).encode("utf-8"))
                    call["error"] = bool(block.get("is_error"))

    trace = [calls[call_id] for call_id in order]
    prompt_file = f"{run}.prompt.txt"
    answer_file = f"{run}.answer.md"

    def role(call: dict) -> str:
        tool, target = call["tool"], call["target"]
        if tool == "SubagentHandback" or (tool == "Read" and prompt_file in target):
            return "harness"  # reading its instructions, handing the result back
        if tool in ("Write", "Edit") and answer_file in target:
            return "harness"  # writing the answer
        if tool in DOC_TOOLS or tool.startswith("mcp__dcr__"):
            return "docs"
        if tool in SHELL_TOOLS and answer_file not in target:
            return "docs"  # ctx.py for arm C; ls/cat/grep on the documentation otherwise
        return "other"  # e.g. counting the words of the answer

    for call in trace:
        call["role"] = role(call)
    docs = [call for call in trace if call["role"] == "docs"]
    turns = list(requests.values())
    prompt_sizes = [turn["input"] + turn["cache_write"] + turn["cache_read"] for turn in turns]

    by_tool: dict[str, int] = {}
    for call in docs:
        by_tool[call["tool"]] = by_tool.get(call["tool"], 0) + 1

    # Did the agent stay inside the access it was given? Checked on the transcript, not on its word.
    arm = arm_of(run)
    allowed = {"a": f"{WORKSPACES.name}/classic", "b": f"{WORKSPACES.name}/index"}.get(arm, "ctx.py")
    violations = [
        f"{call['tool']} {call['target'][:120]}"
        for call in docs
        if allowed not in call["target"].replace("\\\\", "/").replace("\\", "/")
        or (arm in "cd" and call["tool"] in DOC_TOOLS)
    ]

    metrics = {
        "run": run,
        "api_requests": len(turns),
        "tool_calls": len(docs),  # calls made to reach the documentation
        "tool_calls_failed": sum(call["error"] for call in docs),
        "tool_calls_by_tool": by_tool,
        "other_calls": sum(call["role"] == "other" for call in trace),
        "harness_calls": sum(call["role"] == "harness" for call in trace),
        "access_violations": violations,
        "documentation_bytes_received": sum(call["result_bytes"] or 0 for call in docs if not call["error"]),
        "tokens": {
            "prompt_total": sum(prompt_sizes),
            "uncached_input": sum(turn["input"] for turn in turns),
            "cache_write": sum(turn["cache_write"] for turn in turns),
            "cache_read": sum(turn["cache_read"] for turn in turns),
            "output": sum(turn["output"] for turn in turns),
            "context_first_request": prompt_sizes[0] if prompt_sizes else 0,
            "context_last_request": prompt_sizes[-1] if prompt_sizes else 0,
            # What the work itself added to the context window, baseline excluded.
            "context_growth": (prompt_sizes[-1] - prompt_sizes[0]) if prompt_sizes else 0,
        },
        "duration_s": round((max(stamps) - min(stamps)).total_seconds(), 1) if stamps else None,
    }
    return metrics, trace


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    transcripts = Path(sys.argv[1])
    agents = json.loads((RUNS / "agents.json").read_text(encoding="utf-8-sig"))
    for run, agent_id in sorted(agents.items()):
        source = transcripts / f"agent-{agent_id}.jsonl"
        if not source.exists():
            print(f"{run:10} transcript not found")
            continue
        metrics, trace = parse(source, run)
        (RUNS / f"{run}.metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
        (RUNS / f"{run}.trace.json").write_text(json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8")
        tokens = metrics["tokens"]
        print(
            f"{run:10} requests={metrics['api_requests']:2} calls={metrics['tool_calls']:2} "
            f"failed={metrics['tool_calls_failed']} docs_bytes={metrics['documentation_bytes_received']:6} "
            f"ctx_growth={tokens['context_growth']:6} out={tokens['output']:5} {metrics['duration_s']}s "
            f"{metrics['tool_calls_by_tool']} violations={len(metrics['access_violations'])}"
        )


if __name__ == "__main__":
    main()
