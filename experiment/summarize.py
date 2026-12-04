"""Build the comparison tables from runs/*.metrics.json and runs/grades.json.

    python experiment/summarize.py [--headless]     (Markdown on stdout, also saved in the runs folder)

Agent runs and real `claude -p` sessions (--headless) are never mixed: their
baseline context differs by an order of magnitude.

With two runs per cell, both values are shown rather than a mean that would
suggest more precision than there is.
"""

from __future__ import annotations

import json
import sys

from common import ARMS, RUNS, TASKS, arm_of


def load(headless: bool) -> dict[str, dict]:
    """Runs of one kind: agent runs, or real `claude -p` sessions (names starting with "h")."""
    grades = {item["run"]: item for item in json.loads((RUNS / "grades.json").read_text(encoding="utf-8"))}
    runs = {}
    for path in sorted(RUNS.glob("*.metrics.json")):
        metrics = json.loads(path.read_text(encoding="utf-8"))
        run = metrics["run"]
        if run in grades and run.startswith("h") == headless:
            runs[run] = {**metrics, "grade": grades[run]}
    return runs


def cell(values: list) -> str:
    return " / ".join(str(value) for value in values) if values else "-"


def main() -> None:
    headless = "--headless" in sys.argv[1:]
    runs = load(headless)
    rows = [
        ("Appels d'outils vers la documentation", lambda r: r["tool_calls"]),
        ("dont appels en échec", lambda r: r["tool_calls_failed"]),
        ("Requêtes au modèle (allers-retours)", lambda r: r["api_requests"]),
        ("Octets de documentation reçus", lambda r: r["documentation_bytes_received"]),
        ("Tokens ajoutés au contexte par le travail", lambda r: r["tokens"]["context_growth"]),
        ("Tokens de sortie", lambda r: r["tokens"]["output"]),
        ("Tokens d'entrée cumulés (toutes requêtes)", lambda r: r["tokens"]["prompt_total"]),
        ("Durée (s)", lambda r: r["duration_s"]),
        ("Coût rapporté par la session ($)", lambda r: round(r["cost_usd"], 4) if r.get("cost_usd") is not None else "-"),
        ("Faits restitués (sur 15)", lambda r: r["grade"]["score"]),
        ("Pièges déclenchés", lambda r: len(r["grade"]["traps_hit"])),
        ("Accès hors périmètre", lambda r: len(r["access_violations"])),
    ]
    out = []
    for task in TASKS:
        out += [f"### Tâche {task.upper()}", "", "| Mesure | " + " | ".join(ARMS.values()) + " |", "|---|" + "---|" * len(ARMS)]
        for label, getter in rows:
            cells = []
            for arm in ARMS:
                selected = [runs[name] for name in sorted(runs) if arm_of(name) == arm and name.split("-")[1] == task]
                cells.append(cell([getter(run) for run in selected]))
            out.append(f"| {label} | " + " | ".join(cells) + " |")
        out.append("")

    out += ["### Données brutes par exécution", "", "| Run | Appels doc | Échecs | Requêtes | Octets doc | Ctx + | Sortie | Entrée cumulée | Durée s | Faits | Manqués |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, run in sorted(runs.items()):
        tokens = run["tokens"]
        out.append(
            f"| {name} | {run['tool_calls']} | {run['tool_calls_failed']} | {run['api_requests']} | "
            f"{run['documentation_bytes_received']} | {tokens['context_growth']} | {tokens['output']} | "
            f"{tokens['prompt_total']} | {run['duration_s']} | {run['grade']['score']}/{run['grade']['total']} | "
            f"{', '.join(run['grade']['missed']) or '-'} |"
        )
    text = "\n".join(out) + "\n"
    (RUNS / ("summary-headless.md" if headless else "summary.md")).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
