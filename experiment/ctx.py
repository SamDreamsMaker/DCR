"""DCR command given to the agents of arms C and D: fixed root, one metrics log per run.

    python ctx.py <run-id> catalog ["<groups>"]
    python ctx.py <run-id> resolve "<sequence>" [--exclude "<sequence>"]

A run id starting with "x" targets the 270-document corpus. Arm C ("...c-t1-1") is DCR
before the levelled catalog: its `catalog` always returns the flat list of everything.
Arm D ("...d-t1-1") is the levelled catalog: its bare `catalog` always returns the overview.
"""

import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from dcr.__main__ import main  # noqa: E402

if len(sys.argv) < 3 or not re.fullmatch(r"[a-z0-9-]{1,40}", sys.argv[1]):
    sys.exit('usage: python ctx.py <run-id> catalog ["<groups>"] | resolve "<sequence>" [--exclude "<sequence>"]')
if sys.argv[2] not in ("catalog", "resolve"):
    sys.exit("only 'catalog' and 'resolve' are available")

run, arguments = sys.argv[1], sys.argv[2:]
if arguments[0] == "catalog" and run.split("-")[0].endswith("c"):
    arguments = ["catalog", "--all"]
elif arguments == ["catalog"]:
    arguments = ["catalog", "--overview"]  # arm D always starts from the overview, whatever the size of the base
large = run.startswith("x")
os.environ["DCR_LOG"] = str(HERE / ("runs-xl" if large else "runs") / f"{run}.dcr.jsonl")
sys.exit(main(["--root", str(HERE.parent / "examples" / ("nebula-xl" if large else "nebula")), *arguments]))
