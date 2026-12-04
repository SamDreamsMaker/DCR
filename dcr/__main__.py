"""Command line: same contract as the MCP tools, plus authoring commands.

    dcr init [--docs DIR ...] [--no-mcp] [--dry-run]
                                              first dcr.json for this project, and .mcp.json for Claude Code
    dcr sync [--check]                        add new documents, drop missing ones
    dcr validate [--json]                     check the whole base
    dcr catalog [<group> ...] [--all | --overview] [--json]
    dcr resolve "<sequence>" [--exclude "<sequence>"] [--json]
    dcr plan "<sequence>" [--exclude "<sequence>"] [--json]
    dcr mcp                                   serve the tools to Claude Code (stdio)

`python -m dcr ...` is the same command. Every command but `init` finds the
project by itself: --root, else $DCR_ROOT, else the nearest folder holding a
dcr.json, starting from the current directory and going up, else the project
Claude Code opened ($CLAUDE_PROJECT_DIR).

Exit code: 0 success, 1 DCR error, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__, api
from .manifest import MANIFEST_NAME

ROOT_ENV = "DCR_ROOT"


def find_root(explicit: str | None = None) -> str:
    """Folder holding dcr.json: explicit, then $DCR_ROOT, then upwards from here, then the project Claude Code opened.

    The nearest one comes first: run from a project nested in the one Claude Code opened, a
    command must act on the nested one.
    """
    if explicit:
        return explicit
    if os.environ.get(ROOT_ENV):
        return os.environ[ROOT_ENV]
    here = Path.cwd()
    candidates = [Path(os.environ["CLAUDE_PROJECT_DIR"])] if os.environ.get("CLAUDE_PROJECT_DIR") else []
    for folder in (here, *here.parents, *candidates):
        if (folder / MANIFEST_NAME).is_file():
            return str(folder)
    return str(here)


def _emit(outcome: api.Outcome, as_json: bool) -> int:
    text = json.dumps(outcome.data, ensure_ascii=False, indent=2) + "\n" if as_json else outcome.text
    # Bytes, not text: documents are UTF-8 whatever the console code page is,
    # and no "\n" must be rewritten to "\r\n". "replace": an answer is never lost to one
    # character that cannot be written (it becomes "?").
    sys.stdout.buffer.write(text.encode("utf-8", "replace"))
    sys.stdout.buffer.flush()
    return 0 if outcome.ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dcr", description="Deterministic Context Resolver")
    parser.add_argument("--version", action="version", version=f"dcr {__version__}")
    parser.add_argument(
        "--root",
        default=None,
        help=f"project folder (default: ${ROOT_ENV}, else the nearest folder holding {MANIFEST_NAME}, else here)",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, summary: str, sequence: bool = False, json_flag: bool = True):
        sub = commands.add_parser(name, help=summary, description=summary)
        if sequence:
            sub.add_argument("sequence", help='references separated by spaces, e.g. "backend-rules @data"')
            sub.add_argument("--exclude", default=None, help="sequence of files already known, to leave out")
        if json_flag:
            sub.add_argument("--json", action="store_true", help="print the typed JSON contract")
        return sub

    starting = add("init", f"index this project's Markdown documents in a new {MANIFEST_NAME} and declare the server for Claude Code")
    starting.add_argument("--docs", action="append", metavar="DIR", help="folder to index, repeatable (default: docs/ if it exists, else the whole project)")
    starting.add_argument("--no-mcp", action="store_true", help="do not create or edit .mcp.json")
    starting.add_argument("--dry-run", action="store_true", help="show what would be indexed and write nothing")
    updating = add("sync", "add the documents that appeared and drop those that disappeared; hand-written content is kept")
    updating.add_argument("--check", action="store_true", help="report only, and exit with 1 when the index is out of date or could not be checked")
    listing = add("catalog", "what the base contains: whole catalog if small, else an overview; or the given groups")
    listing.add_argument("groups", nargs="*", help="group names to detail")
    listing.add_argument("--all", action="store_true", help="every document with its description, whatever the size")
    listing.add_argument("--overview", action="store_true", help="redirects and document ids by group, whatever the size")
    add("resolve", "assemble the context for a sequence", sequence=True)
    add("plan", "show what a sequence would load, without content", sequence=True)
    add("validate", "check the whole base (references, cycles, paths, sizes)")
    add("mcp", "serve the catalog and resolve tools over MCP (stdio)", json_flag=False)

    args = parser.parse_args(argv)
    if args.command == "init":
        # `init` creates the index where it is run: it must not climb to a parent project.
        return _emit(api.init_project(args.root or os.getcwd(), args.docs, mcp=not args.no_mcp, dry_run=args.dry_run), args.json)
    root = find_root(args.root)
    if args.command == "mcp":
        from .mcp_server import serve

        return serve(root)
    if args.command == "sync":
        return _emit(api.sync_project(root, check=args.check), args.json)
    if args.command == "catalog":
        groups = api.ALL_GROUPS if args.all else " ".join(args.groups)
        return _emit(api.catalog(root, groups, overview=args.overview), args.json)
    if args.command == "resolve":
        return _emit(api.resolve_context(root, args.sequence, args.exclude), args.json)
    if args.command == "plan":
        return _emit(api.plan_context(root, args.sequence, args.exclude), args.json)
    return _emit(api.validate_base(root), args.json)


if __name__ == "__main__":
    sys.exit(main())
