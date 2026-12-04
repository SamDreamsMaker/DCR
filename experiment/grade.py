"""Grade every answer in runs/ against the grid written before the runs.

    python experiment/grade.py [--details]

The automatic score is a regex check per fact. Facts flagged "manual" and trap
hits are printed with their context so a human can confirm or overrule them;
overrides go in runs/manual-review.json as {"<run>": {"<fact id>": true|false}}.
"""

from __future__ import annotations

import argparse
import json
import re

from common import HERE, RUNS


def normalise(text: str) -> str:
    for char in "\u00a0\u202f\u2009":
        text = text.replace(char, " ")
    text = text.replace("’", "'").replace("`", "").replace("*", "")
    return re.sub(r"\s+", " ", text.lower())


def snippet(text: str, match: re.Match, width: int = 90) -> str:
    start, end = max(0, match.start() - width), min(len(text), match.end() + width)
    return "…" + text[start:end] + "…"


def grade(run: str, answer: str, grid: dict, overrides: dict) -> dict:
    task = run.split("-")[1]
    text = normalise(answer)
    facts, review = {}, []
    for fact in grid[task]:
        found = all(re.search(pattern, text) for pattern in fact["all"])
        if fact.get("manual"):
            match = re.search(fact["all"][0], text)
            review.append(f"[manual] {fact['id']} auto={found}: " + (snippet(text, match, 160) if match else "(no match)"))
        facts[fact["id"]] = overrides.get(fact["id"], found)
    traps = {}
    for trap in grid.get(f"{task}_traps", []):
        match = re.search(trap["pattern"], text)
        if match:
            review.append(f"[trap] {trap['id']}: {snippet(text, match)}")
        # A trap is "hit" only when a human confirms the answer endorses the wrong thing.
        traps[trap["id"]] = overrides.get(f"trap:{trap['id']}", False)
    return {
        "run": run,
        "score": sum(facts.values()),
        "total": len(facts),
        "missed": [fact_id for fact_id, ok in facts.items() if not ok],
        "traps_hit": [trap_id for trap_id, hit in traps.items() if hit],
        "words": len(answer.split()),
        "review": review,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--details", action="store_true", help="print the excerpts to review by hand")
    args = parser.parse_args()

    grid = json.loads((HERE / "grid.json").read_text(encoding="utf-8-sig"))
    review_file = RUNS / "manual-review.json"
    overrides = json.loads(review_file.read_text(encoding="utf-8-sig")) if review_file.exists() else {}

    results = []
    for path in sorted(RUNS.glob("*.answer.md")):
        run = path.name.removesuffix(".answer.md")
        results.append(grade(run, path.read_text(encoding="utf-8-sig"), grid, overrides.get(run, {})))

    for result in results:
        missed = ", ".join(result["missed"]) or "-"
        traps = f" | TRAPS: {', '.join(result['traps_hit'])}" if result["traps_hit"] else ""
        print(f"{result['run']:10} {result['score']:2}/{result['total']} | {result['words']:4} words | missed: {missed}{traps}")
        if args.details:
            for line in result["review"]:
                print(f"    {line}")
    (RUNS / "grades.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
