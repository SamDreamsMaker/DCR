"""Prepare the experiment: isolated workspaces per arm and the exact prompt of every run.

    python experiment/setup.py [--reps 2]          (set DCR_CORPUS=nebula-xl for the 270-document corpus)

Arm A sees only the documents. Arm B sees the documents plus INDEX.md, generated
from the same descriptions as the DCR catalog, so arms B and C get the same
information about what each document contains.
"""

from __future__ import annotations

import argparse
import shutil

from common import ARMS, CORPUS, RUN_PREFIX, RUNS, TASKS, WORKSPACES, prompt

from dcr import api


def build_index() -> str:
    lines = [
        "# Index de la documentation Nébula Arena",
        "",
        "| Document | Taille (≈ tokens) | Contenu |",
        "|---|---|---|",
    ]
    import json

    manifest = json.loads((CORPUS / "dcr.json").read_text(encoding="utf-8"))
    sizes = {item["id"]: item["est_tokens"] for item in api.catalog(CORPUS, "*").data["files"]}
    for file_id, entry in manifest["files"].items():
        lines.append(f"| {entry['path']} | {sizes[file_id]} | {entry['description']} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=2)
    parser.add_argument("--arms", default="a,b,c,d", help="arms whose prompts are (re)written, e.g. 'd'")
    args = parser.parse_args()

    if WORKSPACES.exists():
        shutil.rmtree(WORKSPACES)
    shutil.copytree(CORPUS / "docs", WORKSPACES / "classic" / "docs")
    shutil.copytree(CORPUS / "docs", WORKSPACES / "index" / "docs")
    (WORKSPACES / "index" / "INDEX.md").write_text(build_index(), encoding="utf-8")

    RUNS.mkdir(exist_ok=True)
    count = 0
    for task in TASKS:
        for arm in [arm for arm in args.arms.split(",") if arm in ARMS]:
            for rep in range(1, args.reps + 1):
                run = f"{RUN_PREFIX}{arm}-{task}-{rep}"
                (RUNS / f"{run}.prompt.txt").write_text(prompt(arm, task, run), encoding="utf-8")
                count += 1
    print(f"workspaces ready in {WORKSPACES}")
    print(f"{count} prompts written in {RUNS}")


if __name__ == "__main__":
    main()
