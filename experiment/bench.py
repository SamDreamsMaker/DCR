"""Engine-only measurements (no model involved): resolution time and output sizes.

    python experiment/bench.py
"""

from __future__ import annotations

import statistics
import time

from common import CORPUS

from dcr import api
from dcr.mcp_server import TOOLS
from dcr.resolver import estimate_tokens
import json

SEQUENCES = ["backend-rules", "@core", "@backend-change", "@inventory @backend-change @release @security"]


def main() -> None:
    catalog = api.catalog(CORPUS, "*")
    corpus_bytes = sum(item["bytes"] for item in catalog.data["files"])
    print(f"corpus: {len(catalog.data['files'])} files, {corpus_bytes} bytes (~{estimate_tokens(corpus_bytes)} tokens)")
    for label, outcome in (("catalog overview", api.catalog(CORPUS, overview=True)), ("full catalog", catalog)):
        size = len(outcome.text.encode("utf-8"))
        print(f"{label}: {size} bytes (~{estimate_tokens(size)} tokens)")
    size = len(json.dumps(TOOLS, ensure_ascii=False).encode("utf-8"))
    print(f"MCP tool definitions: {size} bytes (~{estimate_tokens(size)} tokens, sent with every request)")
    print()
    print("sequence | files | bytes | duplicates removed | median ms (200 cold resolutions, manifest reloaded each time)")
    for sequence in SEQUENCES:
        timings = []
        for _ in range(200):
            started = time.perf_counter()
            outcome = api.resolve_context(CORPUS, sequence)
            timings.append((time.perf_counter() - started) * 1000)
        stats = outcome.data["statistics"]
        print(f"{sequence} | {stats['files_loaded']} | {stats['bytes_returned']} | {stats['duplicates_removed']} | {statistics.median(timings):.2f}")


if __name__ == "__main__":
    main()
