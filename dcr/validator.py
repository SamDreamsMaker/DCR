"""Whole-base integrity check, meant for authors and CI (not for the consuming agent)."""

from __future__ import annotations

import stat
from pathlib import Path

from . import errors as E
from .errors import DcrError, Issue
from .manifest import Manifest, Patience, groups_of, load_manifest, printable
from .notation import FILE
from .resolver import block_overhead, plan, read_file


def file_size(manifest: Manifest, file_id: str) -> int | None:
    """Size on disk, or None when the file cannot be reached or is not a file (a folder, a pipe...)."""
    try:
        info = manifest.path_of(file_id).stat()
    except (DcrError, OSError):
        return None
    return info.st_size if stat.S_ISREG(info.st_mode) else None


def validate(root: str | Path) -> tuple[Manifest | None, list[Issue]]:
    """Return the manifest (when loadable) and every issue found in the base."""
    try:
        manifest = load_manifest(root)
    except DcrError as exc:
        return None, list(exc.issues)

    issues: list[Issue] = []
    limit = manifest.limits.max_context_bytes

    # 1. Every file is reachable, confined, small enough, valid UTF-8, and fits in one answer.
    #    `needed` is what the file costs in an assembled context: its text as `resolve`
    #    returns it, plus its delimiters. The same figure is summed for redirects below.
    needed: dict[str, int] = {}
    patience = Patience()
    for file_id in manifest.files:
        try:
            text = read_file(manifest, file_id, patience)
        except DcrError as exc:
            issues.extend(exc.issues)
            continue
        needed[file_id] = len(text.encode("utf-8")) + block_overhead(file_id)
        if not text.strip():
            issues.append(Issue(E.INVALID_RESOURCE, f"file '{file_id}' is empty", file_id, severity="warning"))
        elif needed[file_id] > limit:
            issues.append(
                Issue(
                    E.MAX_CONTEXT_SIZE_EXCEEDED,
                    f"file '{file_id}' needs {needed[file_id]} bytes on its own (limit {limit}): it can never be "
                    "resolved; split the document or raise limits.max_context_bytes",
                    file_id,
                )
            )

    # 2. Every direct reference of a redirect exists.
    for redirect in manifest.redirects.values():
        label = f"@{redirect.id}"
        for ref in redirect.refs:
            pool = manifest.files if ref.kind == FILE else manifest.redirects
            if ref.id not in pool:
                code = E.UNKNOWN_FILE if ref.kind == FILE else E.UNKNOWN_REDIRECT
                issues.append(Issue(code, f"redirect {label} references unknown {ref.kind} '{ref}'", label))

    # 3. Every redirect expands on its own: no cycle, no depth or size overrun.
    cycles_seen: set[frozenset[str]] = set()
    for redirect_id in manifest.redirects:
        label = f"@{redirect_id}"
        try:
            the_plan = plan(manifest, label)
        except DcrError as exc:
            for issue in exc.issues:
                if issue.code in (E.UNKNOWN_FILE, E.UNKNOWN_REDIRECT):
                    continue  # already reported once in step 2
                if issue.code == E.CIRCULAR_REDIRECT:
                    members = frozenset(issue.details["cycle"])
                    if members in cycles_seen:
                        continue
                    cycles_seen.add(members)
                    issues.append(issue)
                else:
                    issues.append(Issue(issue.code, f"redirect {label}: {issue.message}", label))
            continue
        members = [file_id for file_id in the_plan.files if file_id in needed]
        total = sum(needed[file_id] for file_id in members)
        # A member that is too big on its own is already reported in step 1.
        if total > limit and all(needed[file_id] <= limit for file_id in members):
            issues.append(
                Issue(
                    E.MAX_CONTEXT_SIZE_EXCEEDED,
                    f"redirect {label} expands to {total} bytes (limit {limit}): it can never be resolved on its own",
                    label,
                )
            )

    # 4. A described group that matches no folder: harmless for resolution, but the description is lost.
    known_groups = groups_of(manifest)
    for name in manifest.group_descriptions:
        if name not in known_groups:
            issues.append(
                Issue(
                    E.INVALID_MANIFEST,
                    f"group '{printable(name)}' is described but matches no folder of documents (groups: {', '.join(known_groups)})",
                    name,
                    severity="warning",
                )
            )

    return manifest, issues
