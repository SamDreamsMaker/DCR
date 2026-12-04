"""Operations shared by the CLI and the MCP server.

Each operation returns an Outcome with two renderings of the same result:
`text`, compact, for a model or a terminal (documents are returned raw, not
JSON-escaped), and `data`, the typed JSON contract.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import errors as E
from . import project
from .errors import DcrError, Issue
from .manifest import Patience, groups_of, json_line, load_manifest, printable
from .resolver import block_overhead, estimate_tokens, plan, read_file, resolve
from .validator import file_size, validate

LOG_ENV = "DCR_LOG"


@dataclass(frozen=True)
class Outcome:
    ok: bool
    text: str
    data: dict


def _failure(issues) -> Outcome:
    issues = list(issues)
    text = "".join(f"dcr error | {issue.to_text()}\n" for issue in issues)
    return Outcome(False, text, {"status": "error", "errors": [issue.to_dict() for issue in issues]})


def _log(op: str, started: float, outcome: Outcome, **fields) -> None:
    """Append one metrics record (never any document content) when DCR_LOG is set."""
    target = os.environ.get(LOG_ENV)
    if not target:
        return
    record = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "op": op,
        "status": outcome.data["status"],
        "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        "bytes_returned": _size(outcome),
        **fields,
    }
    if not outcome.ok:
        record["codes"] = [error["code"] for error in outcome.data["errors"]]
    else:
        stats = outcome.data.get("statistics")
        if stats:
            record["files_loaded"] = stats.get("files_loaded")
            record["duplicates_removed"] = stats.get("duplicates_removed")
    try:
        with open(target, "a", encoding="utf-8", errors="replace") as handle:
            handle.write(json_line(record) + "\n")  # a request may hold a line break that JSON does not escape
    except OSError:
        pass  # metrics must never break a resolution


def _run(op: str, body, **fields) -> Outcome:
    started = time.perf_counter()
    try:
        outcome = body()
    except DcrError as exc:
        outcome = _failure(exc.issues)
    except OSError as exc:
        # Access denied, disk full, a path the system refuses: an answer for the caller, not a crash.
        where = f" on '{printable(Path(str(exc.filename)).name)}'" if exc.filename else ""
        outcome = _failure([Issue(E.IO_ERROR, f"system error{where}: {exc.strerror or type(exc).__name__}")])
    _log(op, started, outcome, **fields)
    return outcome


def _size(outcome: Outcome) -> int:
    """Bytes of the answer as it is written out (see `_emit`: what cannot be written becomes "?")."""
    return len(outcome.text.encode("utf-8", "replace"))


def _too_big(what: str, size: int, limit: int, advice: str, **details) -> DcrError:
    return DcrError(
        [
            Issue(
                E.MAX_CONTEXT_SIZE_EXCEEDED,
                f"{what} is {size} bytes (limit {limit}); {advice}",
                details={"bytes": size, "limit": limit, **details},
            )
        ]
    )


ALL_GROUPS = "*"


def _file_item(entry, sizes: dict) -> tuple[dict, str]:
    size = sizes[entry.id]
    tokens = estimate_tokens(size) if size is not None else None
    shown = f"~{tokens}" if tokens is not None else "UNREADABLE"
    item = {"id": entry.id, "description": entry.description, "bytes": size, "est_tokens": tokens}
    return item, f"  {entry.id} {shown} - {entry.description}"


def _redirect_items(manifest, sizes: dict) -> tuple[list[dict], list[str]]:
    items, lines = [], []
    for entry in manifest.redirects.values():
        item = {"id": entry.id, "description": entry.description, "sequence": entry.sequence}
        try:
            members = plan(manifest, f"@{entry.id}").files
        except DcrError as exc:
            item["invalid"] = exc.codes
            lines.append(f"  @{entry.id} INVALID ({', '.join(exc.codes)}) = {entry.sequence} - {entry.description}")
        else:
            tokens = estimate_tokens(sum(sizes[file_id] or 0 for file_id in members))
            item["files"] = list(members)
            item["est_tokens"] = tokens
            lines.append(f"  @{entry.id} ~{tokens} = {entry.sequence} - {entry.description}")
        items.append(item)
    return items, lines


def catalog(root: str | Path, groups: str | None = None, overview: bool = False) -> Outcome:
    """Describe what the base contains.

    The full catalog lists every document (id, estimated size, description) and
    every redirect; it costs about 32 tokens per entry. The overview lists the
    redirects, then only the ids of the documents by group; descriptions are
    then asked group by group.

    No `groups`: the full catalog while it is small (limit max_flat_catalog_bytes),
    the overview above that or when `overview` is set.
    `groups` = group names: the documents of those groups, with descriptions.
    `groups` = "*": the full catalog.

    Like `resolve`, no answer is larger than max_context_bytes: an oversized
    one is an explicit error saying what to ask instead, never a truncation.
    """

    def body() -> Outcome:
        manifest = load_manifest(root)
        limit = manifest.limits.max_context_bytes
        sizes = {file_id: file_size(manifest, file_id) for file_id in manifest.files}
        by_group = groups_of(manifest)
        # A name that is not text is shown back in a form an answer can carry.
        wanted = list(dict.fromkeys(printable(name) for name in re.split(r"[\s,]+", groups or "") if name))

        def full() -> Outcome:
            files, lines = [], [f"dcr catalog | {len(manifest.files)} files | {len(manifest.redirects)} redirects", "files:"]
            for entry in manifest.files.values():
                item, line = _file_item(entry, sizes)
                files.append(item)
                lines.append(line)
            redirects, redirect_lines = _redirect_items(manifest, sizes)
            if redirect_lines:
                lines += ["redirects:", *redirect_lines]
            return Outcome(True, "\n".join(lines) + "\n", {"status": "success", "files": files, "redirects": redirects})

        def summary(with_ids: bool) -> Outcome:
            lines = [f"dcr catalog | {len(manifest.files)} files in {len(by_group)} groups | {len(manifest.redirects)} redirects"]
            redirects, redirect_lines = _redirect_items(manifest, sizes)
            if redirect_lines:
                lines += ["redirects:", *redirect_lines]
            shown = "ids only; descriptions" if with_ids else "names only; ids and descriptions"
            lines.append(f'groups ({shown}: catalog "<group> <group>"):')
            data_groups = []
            for name, entries in by_group.items():
                ids = [entry.id for entry in entries]
                described = manifest.group_descriptions.get(name)
                item = {"name": name, **({"description": described} if described else {})}
                data_groups.append({**item, "files": ids} if with_ids else {**item, "files_total": len(ids)})
                label = f"{name} ({len(ids)})" + (f" - {described}" if described else "")
                lines.append(f"  {label}: {' '.join(ids)}" if with_ids else f"  {label}")
            data = {"status": "success", "files_total": len(manifest.files), "redirects": redirects, "groups": data_groups}
            return Outcome(True, "\n".join(lines) + "\n", data)

        if ALL_GROUPS in wanted:
            everything = full()
            if _size(everything) > limit:
                raise _too_big(
                    "the full catalog", _size(everything), limit,
                    "call catalog without argument for the overview, then ask for the groups you need",
                )
            return everything
        if not wanted and not overview:
            everything = full()
            if _size(everything) <= min(manifest.limits.max_flat_catalog_bytes, limit):
                return everything

        if not wanted:
            # The ids are dropped before giving up: a very large base still gets its map.
            result = summary(with_ids=True)
            if _size(result) > limit:
                result = summary(with_ids=False)
            if _size(result) > limit:
                raise _too_big(
                    "the catalog overview", _size(result), limit,
                    "too many groups and redirects for one answer: raise limits.max_context_bytes or merge folders",
                )
            return result

        unknown = [name for name in wanted if name not in by_group]
        if unknown:
            raise DcrError(
                Issue(
                    E.UNKNOWN_GROUP,
                    f"unknown group '{name}'",
                    name,
                    tuple(difflib.get_close_matches(name, list(by_group), n=3, cutoff=0.6)),
                )
                for name in unknown
            )
        data_groups, lines, total, per_group = [], [], 0, {}
        for name in wanted:
            described = manifest.group_descriptions.get(name)
            block = [f"{name} - {described}:" if described else f"{name}:"]
            files = []
            for entry in by_group[name]:
                item, line = _file_item(entry, sizes)
                files.append(item)
                block.append(line)
            total += len(files)
            lines += block
            per_group[name] = len(("\n".join(block) + "\n").encode("utf-8"))
            data_groups.append({"name": name, **({"description": described} if described else {}), "files": files})
        header = f"dcr catalog | {len(wanted)} groups | {total} files"
        result = Outcome(True, "\n".join([header, *lines]) + "\n", {"status": "success", "groups": data_groups})
        if _size(result) > limit:
            if len(wanted) > 1:
                breakdown = ", ".join(f"{name}={size}" for name, size in per_group.items())
                advice = f"ask for fewer groups at a time. Bytes per group: {breakdown}"
            else:
                advice = f"group '{wanted[0]}' cannot be listed in one answer: split the folder or raise limits.max_context_bytes"
            raise _too_big("the catalog of these groups", _size(result), limit, advice, groups=per_group)
        return result

    return _run("catalog", body, groups=groups, overview=overview)


def _plan_data(the_plan) -> dict:
    return {
        "input_sequence": the_plan.sequence,
        "exclude": the_plan.exclude,
        "omitted_files": list(the_plan.omitted),
        "resolved_redirects": list(the_plan.redirects),
    }


def resolve_context(root: str | Path, sequence: str, exclude: str | None = None) -> Outcome:
    """Resolve a sequence into one assembled context."""

    def body() -> Outcome:
        result = resolve(load_manifest(root), sequence, exclude)
        the_plan = result.plan
        header = (
            f"dcr ok | {len(result.files)} files | ~{result.est_tokens} tok | "
            f"{result.bytes_returned} bytes | hash {result.content_hash[:12]}"
        )
        if the_plan.omitted:
            header += f" | omitted (excluded): {' '.join(the_plan.omitted)}"
        data = {
            "status": "success",
            **_plan_data(the_plan),
            "resolved_files": [
                {"id": item.id, "bytes": item.bytes, "sha256": item.sha256, "est_tokens": item.est_tokens}
                for item in result.files
            ],
            "context": result.context,
            "boundary": result.boundary,
            "content_hash": f"sha256:{result.content_hash}",
            "statistics": {
                "files_loaded": len(result.files),
                "redirects_expanded": len(the_plan.redirects),
                "references_expanded": the_plan.references_expanded,
                "duplicates_removed": the_plan.duplicates_removed,
                "files_omitted": len(the_plan.omitted),
                "bytes_returned": result.bytes_returned,
                "est_tokens": result.est_tokens,
            },
        }
        return Outcome(True, f"{header}\n{result.context}", data)

    return _run("resolve", body, sequence=sequence, exclude=exclude)


def plan_context(root: str | Path, sequence: str, exclude: str | None = None) -> Outcome:
    """Show what a resolution would load, without returning any content.

    The sizes are those `resolve` would return, delimiters included: the files
    are read to measure them, so the total is the real one and not an estimate
    from the sizes on disk (which ignore delimiters and line-ending changes).
    """

    def body() -> Outcome:
        manifest = load_manifest(root)
        limit = manifest.limits.max_context_bytes
        the_plan = plan(manifest, sequence, exclude)
        files, lines = [], []
        total = 0
        patience = Patience()
        for file_id in the_plan.files:
            try:
                size = len(read_file(manifest, file_id, patience).encode("utf-8"))
            except DcrError as exc:
                files.append({"id": file_id, "bytes": None, "est_tokens": None, "unreadable": exc.codes})
                lines.append(f"  {file_id} UNREADABLE ({', '.join(exc.codes)})")
                continue
            files.append({"id": file_id, "bytes": size, "est_tokens": estimate_tokens(size)})
            lines.append(f"  {file_id} ~{estimate_tokens(size)}")
            total += size + block_overhead(file_id)
        lines.insert(0, f"dcr plan | {len(files)} files | ~{estimate_tokens(total)} tok | {total} bytes")
        if the_plan.omitted:
            lines.append(f"omitted (excluded): {' '.join(the_plan.omitted)}")
        if the_plan.redirects:
            lines.append(f"redirects expanded: {' '.join('@' + item for item in the_plan.redirects)}")
        lines.append(f"duplicates removed: {the_plan.duplicates_removed}")
        if total > limit:
            lines.append(f"over the limit of {limit} bytes: resolve would refuse this request; split it")
        data = {
            "status": "success",
            **_plan_data(the_plan),
            "files": files,
            "statistics": {
                "files_to_load": len(files),
                "redirects_expanded": len(the_plan.redirects),
                "references_expanded": the_plan.references_expanded,
                "duplicates_removed": the_plan.duplicates_removed,
                "files_omitted": len(the_plan.omitted),
                "bytes": total,
                "limit": limit,
                "over_limit": total > limit,
                "est_tokens": estimate_tokens(total),
            },
        }
        return Outcome(True, "\n".join(lines) + "\n", data)

    return _run("plan", body, sequence=sequence, exclude=exclude)


def validate_base(root: str | Path) -> Outcome:
    """Check the whole base. Fails when at least one error (not warning) is found."""

    def body() -> Outcome:
        manifest, issues = validate(root)
        errors = [issue for issue in issues if issue.severity == "error"]
        warnings = [issue for issue in issues if issue.severity != "error"]
        lines = [f"dcr {'error' if issue.severity == 'error' else 'warning'} | {issue.to_text()}" for issue in issues]
        counts = f"{len(manifest.files)} files | {len(manifest.redirects)} redirects | " if manifest else ""
        verdict = "invalid" if errors else "valid"
        lines.append(f"dcr validate | {verdict} | {counts}{len(errors)} errors | {len(warnings)} warnings")
        data: dict = {"status": "error" if errors else "success", "warnings": [issue.to_dict() for issue in warnings]}
        if errors:
            data["errors"] = [issue.to_dict() for issue in errors]
        return Outcome(not errors, "\n".join(lines) + "\n", data)

    return _run("validate", body)


def _not_scanned(folders: list[str], how: str) -> list[str]:
    """Folders left out because of their name: one line each, or a single line when there are many."""
    if len(folders) <= 3:
        return [f"  not scanned: {folder} (this name usually means build output; {how})" for folder in folders]
    counts: dict[str, int] = {}
    for folder in folders:
        name = folder.rsplit("/", 1)[-1]
        counts[name] = counts.get(name, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    names = ", ".join(f"{name} ({count})" if count > 1 else name for name, count in ranked)
    return [
        f"  not scanned: {len(folders)} folders named {names}, such as {folders[0]} "
        f"(these names usually mean build output; {how}; --json lists them all)"
    ]


def init_project(root: str | Path, sources: list[str] | None = None, mcp: bool = True, dry_run: bool = False) -> Outcome:
    """First dcr.json of a project, plus the server declaration for Claude Code."""

    def body() -> Outcome:
        report = project.init(root, sources, mcp, dry_run)
        if dry_run:
            head = f"dcr init (dry run, nothing written) | {report['indexed']} documents would be indexed from {', '.join(report['sources'])}"
        else:
            head = f"dcr init | {report['indexed']} documents indexed from {', '.join(report['sources'])}"
        lines = [f"{head} | {len(report['skipped'])} skipped | {project.MCP_CONFIG}: {report['mcp']}"]
        lines += [f"  skipped {item['path']} ({item['reason']})" for item in report["skipped"]]
        lines += _not_scanned(report["ignored_folders"], "index such a folder by naming it with --docs, next to the others")
        if dry_run:
            return Outcome(True, "\n".join(lines) + "\n", {"status": "success", **report})
        command = project.command_name()
        approve = "reopen the project in Claude Code and approve the 'dcr' server"
        steps = []
        if report["mcp"] in (project.DECLARED, project.ALREADY_DECLARED):
            steps.append(approve)
        elif mcp:
            # Nothing declares the server afterwards: `init` is refused once the index exists.
            entry = json.dumps({project.SERVER_NAME: project.server_entry()})[1:-1]
            steps.append(f'declare the server by hand: add {entry} under "mcpServers" in {project.MCP_CONFIG}, then {approve}')
        steps += [
            "ask Claude to improve the descriptions in dcr.json and to add redirects for recurring tasks",
            f"run `{command} validate` after an edit, `{command} sync` when documents are added, moved or removed",
        ]
        lines += ["next:", *(f"  {number}. {step}" for number, step in enumerate(steps, 1))]
        return Outcome(True, "\n".join(lines) + "\n", {"status": "success", **report})

    return _run("init", body)


def sync_project(root: str | Path, check: bool = False) -> Outcome:
    """Bring dcr.json in line with the documents on disk. With `check`, fail instead of writing."""

    def body() -> Outcome:
        report = project.sync(root, check)
        # What could not be read may hold anything: a check cannot answer "in sync" for it.
        unchecked = check and report["in_sync"] and not report["verified"]
        if unchecked:
            head = "dcr sync | cannot be checked: what is listed below could not be read"
        elif report["in_sync"]:
            head = "dcr sync | in sync" if report["verified"] else "dcr sync | in sync, as far as could be read"
        else:
            state = "dcr.json updated" if report["written"] else "out of date, nothing written"
            head = (
                f"dcr sync | {len(report['added'])} added | {len(report['removed'])} removed | "
                f"{len(report['moved'])} moved | {state}"
            )
        lines = [head]
        lines += [f"  added {doc_id}" for doc_id in report["added"]]
        lines += [f"  removed {item['id']} ({item['path']} - {item['description']})" for item in report["removed_entries"]]
        by_name = " (same file name, nothing else compared: check that it is the same document)"
        lines += [
            f"  moved {item['id']}: {item['from']} -> {item['to']}{by_name if item['id'] in report['moved_by_name'] else ''}"
            for item in report["moved"]
        ]
        lines += [f"  skipped {item['path']} ({item['reason']})" for item in report["skipped"]]
        lines += _not_scanned(report["ignored_folders"], 'index such a folder by adding it to "sources" in dcr.json')
        if report["broken_redirects"]:
            lines.append(f"  redirects naming a removed document, to fix by hand: {' '.join(report['broken_redirects'])}")
        ok = (report["in_sync"] or report["written"]) and not unchecked
        if ok:
            return Outcome(True, "\n".join(lines) + "\n", {"status": "success", **report})
        # An answer that says "error" always says which one, with its code.
        if unchecked:
            error = Issue(E.IO_ERROR, "the index cannot be checked: a folder or a document could not be read")
        else:
            counts = f"{len(report['added'])} to add, {len(report['removed'])} to remove, {len(report['moved'])} moved"
            error = Issue(E.INDEX_OUT_OF_DATE, f"the index is out of date ({counts}): run `{project.command_name()} sync`")
        return Outcome(False, "\n".join(lines) + "\n", {"status": "error", **report, "errors": [error.to_dict()]})

    return _run("sync", body)


__all__ = [
    "Outcome", "Issue", "catalog", "resolve_context", "plan_context", "validate_base", "init_project", "sync_project",
]
