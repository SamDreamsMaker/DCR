"""Measure bytes per token on real DCR tool results, from the agent transcripts.

    python experiment/calibrate.py <transcripts-dir>

For a request that issued exactly one tool call, the tokens added to the context
by its result are: prompt size of the next request - prompt size of this request
- output tokens of this request. That figure also includes the small framing the
client adds around a tool result, so the ratio is slightly conservative.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from common import RUNS, arm_of


def samples(path: Path) -> list[tuple[str, int, int]]:
    order: list[str] = []
    usage: dict[str, dict] = {}
    calls_of: dict[str, list[str]] = {}
    target: dict[str, str] = {}
    size: dict[str, int] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        message = item.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), list):
            continue
        if item.get("type") == "assistant":
            if message["id"] not in usage:
                order.append(message["id"])
            usage[message["id"]] = message.get("usage") or {}
            for block in message["content"]:
                if block.get("type") == "tool_use":
                    calls_of.setdefault(message["id"], []).append(block["id"])
                    target[block["id"]] = json.dumps(block.get("input"), ensure_ascii=False)
        elif item.get("type") == "user":
            for block in message["content"]:
                if block.get("type") == "tool_result" and not block.get("is_error"):
                    content = block.get("content")
                    text = content if isinstance(content, str) else "".join(p.get("text", "") for p in content or [] if isinstance(p, dict))
                    size[block.get("tool_use_id")] = len(text.encode("utf-8"))

    def prompt(message_id: str) -> int:
        u = usage[message_id]
        return u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0)

    out = []
    for current, following in zip(order, order[1:]):
        calls = calls_of.get(current, [])
        if len(calls) != 1 or calls[0] not in size or "ctx.py" not in target[calls[0]]:
            continue
        kind = "catalog" if " catalog" in target[calls[0]] else "resolve"
        added = prompt(following) - prompt(current) - usage[current].get("output_tokens", 0)
        if added > 0:
            out.append((kind, size[calls[0]], added))
    return out


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    agents = json.loads((RUNS / "agents.json").read_text(encoding="utf-8-sig"))
    total_bytes = total_tokens = 0
    for run, agent_id in sorted(agents.items()):
        if arm_of(run) not in "cd":
            continue
        for kind, size, tokens in samples(Path(sys.argv[1]) / f"agent-{agent_id}.jsonl"):
            print(f"{run} {kind:8} {size:6} bytes -> {tokens:5} tokens  ({size / tokens:.2f} bytes/token)")
            if size > 1500:  # small results are dominated by framing
                total_bytes += size
                total_tokens += tokens
    if total_tokens:
        print(f"\npooled (results > 1500 bytes): {total_bytes / total_tokens:.2f} bytes/token")


if __name__ == "__main__":
    main()
