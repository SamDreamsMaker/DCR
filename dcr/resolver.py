"""Deterministic resolution: expand, deduplicate, load, assemble.

Same sequence + same resources on disk => byte-identical result. The output
carries no timestamp and no timing, so a repeated call is also identical for
the model's prompt cache. Files are opaque data: never interpreted, never
summarised, never executed.
"""

from __future__ import annotations

import difflib
import hashlib
import os
import stat
from dataclasses import dataclass

from . import errors as E
from .errors import DcrError, Issue
from .manifest import Manifest, Patience
from .notation import FILE, REDIRECT, Ref, canonical, parse

# Estimate only. Calibrated on real tool results (French Markdown, Claude Sonnet 5.5,
# 2.19 to 2.35 bytes per token over 11 samples; see experiment/calibrate.py). Other
# models and languages differ: exact counts come from the provider's usage data.
BYTES_PER_TOKEN_ESTIMATE = 2.3


def estimate_tokens(byte_count: int) -> int:
    return int(-(-byte_count // BYTES_PER_TOKEN_ESTIMATE))


def block_overhead(file_id: str) -> int:
    """Bytes the delimiters add around one document in the assembled context."""
    return len(f"[dcr:00000000 file={file_id}]\n[/dcr:00000000]\n")


@dataclass(frozen=True)
class Plan:
    """What a resolution would load, computed without reading any file content."""

    sequence: str  # canonical form of the request
    exclude: str | None
    files: tuple[str, ...]  # unique ids, in first-occurrence order, exclusions removed
    omitted: tuple[str, ...]  # requested but excluded by the caller
    redirects: tuple[str, ...]  # expanded redirects, in first-expansion order
    duplicates_removed: int  # references skipped because already included
    references_expanded: int


@dataclass(frozen=True)
class ResolvedFile:
    id: str
    bytes: int
    sha256: str
    est_tokens: int


@dataclass(frozen=True)
class Resolution:
    plan: Plan
    files: tuple[ResolvedFile, ...]
    context: str
    content_hash: str
    boundary: str
    bytes_returned: int
    est_tokens: int


def _suggestions(manifest: Manifest, ref: Ref) -> tuple[str, ...]:
    """Deterministic hints for an unknown reference. Never applied automatically."""
    same, other = (manifest.files, manifest.redirects) if ref.kind == FILE else (manifest.redirects, manifest.files)
    prefix, other_prefix = ("", "@") if ref.kind == FILE else ("@", "")
    out = []
    if ref.id in other:
        out.append(other_prefix + ref.id)
    out += [prefix + match for match in difflib.get_close_matches(ref.id, sorted(same), n=3, cutoff=0.75)]
    return tuple(out)


def _expand(manifest: Manifest, refs, issues: list[Issue], where: str = ""):
    """Depth-first, left-to-right expansion.

    Unknown references are collected in `issues` so the caller gets all of them
    in one round trip. Cycles and limit overruns abort immediately.
    """
    limits = manifest.limits
    order: list[str] = []
    seen: set[str] = set()
    expanded: list[str] = []
    done: set[str] = set()
    stack: list[str] = []
    duplicates = 0
    visited = 0
    prefix = f"{where}: " if where else ""

    def walk(current, depth: int) -> None:
        nonlocal duplicates, visited
        for ref in current:
            visited += 1
            if visited > limits.max_expansions:
                raise DcrError(
                    [Issue(E.MAX_EXPANSIONS_EXCEEDED, f"{prefix}more than {limits.max_expansions} references to expand")]
                )
            if ref.kind == FILE:
                if ref.id not in manifest.files:
                    issues.append(
                        Issue(E.UNKNOWN_FILE, f"{prefix}unknown file '{ref.id}'", ref.id, _suggestions(manifest, ref))
                    )
                elif ref.id in seen:
                    duplicates += 1
                else:
                    seen.add(ref.id)
                    order.append(ref.id)
                continue
            label = f"@{ref.id}"
            if ref.id not in manifest.redirects:
                issues.append(
                    Issue(E.UNKNOWN_REDIRECT, f"{prefix}unknown redirect '{label}'", label, _suggestions(manifest, ref))
                )
                continue
            if ref.id in stack:
                cycle = stack[stack.index(ref.id):] + [ref.id]
                path = " -> ".join(f"@{item}" for item in cycle)
                raise DcrError(
                    [Issue(E.CIRCULAR_REDIRECT, f"{prefix}circular redirect: {path}", label, details={"cycle": cycle})]
                )
            if ref.id in done:
                # Already fully expanded: with global deduplication it cannot add anything.
                duplicates += 1
                continue
            if depth >= limits.max_depth:
                raise DcrError(
                    [Issue(E.MAX_DEPTH_EXCEEDED, f"{prefix}redirect nesting deeper than {limits.max_depth} at '{label}'", label)]
                )
            stack.append(ref.id)
            expanded.append(ref.id)
            walk(manifest.redirects[ref.id].refs, depth + 1)
            stack.pop()
            done.add(ref.id)

    walk(refs, 0)
    return order, expanded, duplicates, visited


def plan(manifest: Manifest, sequence: str, exclude: str | None = None) -> Plan:
    limits = manifest.limits
    refs = parse(sequence, limits.max_sequence_chars)
    exclude_refs = None
    if isinstance(exclude, str) and not exclude.strip(" ,"):
        exclude = None  # an empty optional argument means "no exclusion"
    if exclude is not None:
        try:
            exclude_refs = parse(exclude, limits.max_sequence_chars)
        except DcrError as exc:
            raise DcrError([Issue(E.INVALID_SEQUENCE, f"exclude: {exc.issues[0].message}")]) from None

    issues: list[Issue] = []
    order, expanded, duplicates, visited = _expand(manifest, refs, issues)
    excluded: set[str] = set()
    if exclude_refs is not None:
        excluded = set(_expand(manifest, exclude_refs, issues, where="exclude")[0])
    if issues:
        raise DcrError(issues)

    files = tuple(file_id for file_id in order if file_id not in excluded)
    omitted = tuple(file_id for file_id in order if file_id in excluded)
    if len(files) > limits.max_files:
        raise DcrError(
            [Issue(E.MAX_FILES_EXCEEDED, f"{len(files)} files to load (limit {limits.max_files}); split the request")]
        )
    return Plan(
        sequence=canonical(refs),
        exclude=canonical(exclude_refs) if exclude_refs is not None else None,
        files=files,
        omitted=omitted,
        redirects=tuple(expanded),
        duplicates_removed=duplicates,
        references_expanded=visited,
    )


BOM = chr(0xFEFF)  # written as a code point: the character itself is invisible in an editor


def normalise(text: str) -> str:
    """Transport normalisation only: BOM dropped, line endings to LF, one trailing newline.

    The wording is never touched.
    """
    if text.startswith(BOM):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text and not text.endswith("\n"):
        text += "\n"
    return text


def read_file(manifest: Manifest, file_id: str, patience: Patience | None = None) -> str:
    """Read one context file as text: strict UTF-8, then `normalise`.

    A command that reads several files gives them one `patience`, so that files it really
    may not open do not each cost it every wait.
    """
    path = manifest.path_of(file_id)
    limit = manifest.limits.max_file_bytes

    def look() -> bytes:
        # Linux lets a pipe, a socket or a device carry any name: opening one would wait forever.
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise DcrError([Issue(E.IO_ERROR, f"file '{file_id}' cannot be read: not a regular file", file_id)])
        with open(path, "rb") as handle:
            raw = handle.read(limit + 1)
        return raw

    try:
        # A document that is not found is reported at once: looked at again, every document
        # that really left would hold `validate` back.
        raw = (patience or Patience())(look)
    except FileNotFoundError:
        raise DcrError([Issue(E.IO_ERROR, f"file '{file_id}' is missing on disk", file_id)]) from None
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
        raise DcrError([Issue(E.IO_ERROR, f"file '{file_id}' cannot be read: {reason}", file_id)]) from None
    if len(raw) > limit:
        raise DcrError([Issue(E.MAX_FILE_SIZE_EXCEEDED, f"file '{file_id}' is larger than {limit} bytes", file_id)])
    try:
        return normalise(raw.decode("utf-8"))
    except UnicodeDecodeError:
        raise DcrError([Issue(E.INVALID_RESOURCE, f"file '{file_id}' is not valid UTF-8", file_id)]) from None


def _delimiter_tag(content_hash: str) -> str:
    return content_hash[:8]


def resolve(manifest: Manifest, sequence: str, exclude: str | None = None) -> Resolution:
    """All-or-nothing: either the complete context or a DcrError, never a partial result."""
    the_plan = plan(manifest, sequence, exclude)

    issues: list[Issue] = []
    loaded: list[tuple[str, str, int, str]] = []
    patience = Patience()
    for file_id in the_plan.files:
        try:
            text = read_file(manifest, file_id, patience)
        except DcrError as exc:
            issues.extend(exc.issues)
            continue
        data = text.encode("utf-8")
        loaded.append((file_id, text, len(data), hashlib.sha256(data).hexdigest()))
    if issues:
        raise DcrError(issues)

    content_hash = hashlib.sha256(
        "\n".join(f"{file_id} {digest}" for file_id, _, _, digest in loaded).encode("utf-8")
    ).hexdigest()
    # The delimiter tag is derived from the content, so it is stable for a given
    # result yet cannot be forged by a document: any file that happens to contain
    # it is rejected below instead of being allowed to fake a block boundary.
    boundary = _delimiter_tag(content_hash)
    marker = f"dcr:{boundary}"
    for file_id, text, _, _ in loaded:
        if marker in text:
            raise DcrError(
                [Issue(E.INVALID_RESOURCE, f"file '{file_id}' contains the delimiter tag of this resolution", file_id)]
            )

    context = "".join(f"[{marker} file={file_id}]\n{text}[/{marker}]\n" for file_id, text, _, _ in loaded)
    size = len(context.encode("utf-8"))
    limit = manifest.limits.max_context_bytes
    if size > limit:
        sizes = {file_id: length for file_id, _, length, _ in loaded}
        alone = {file_id: length + block_overhead(file_id) for file_id, length in sizes.items()}
        too_big = [file_id for file_id, needed in alone.items() if needed > limit]
        if too_big:
            # Asking for less cannot help: say which document is the problem.
            raise DcrError(
                Issue(
                    E.MAX_CONTEXT_SIZE_EXCEEDED,
                    f"file '{file_id}' needs {alone[file_id]} bytes on its own (limit {limit}): it can never be "
                    "resolved; split the document or raise limits.max_context_bytes",
                    file_id,
                    details={"bytes": alone[file_id], "limit": limit},
                )
                for file_id in too_big
            )
        breakdown = ", ".join(f"{file_id}={length}" for file_id, length in sizes.items())
        raise DcrError(
            [
                Issue(
                    E.MAX_CONTEXT_SIZE_EXCEEDED,
                    f"assembled context is {size} bytes (limit {limit}); split the request. Bytes per file: {breakdown}",
                    details={"bytes": size, "limit": limit, "files": sizes},
                )
            ]
        )

    return Resolution(
        plan=the_plan,
        files=tuple(ResolvedFile(file_id, length, digest, estimate_tokens(length)) for file_id, _, length, digest in loaded),
        context=context,
        content_hash=content_hash,
        boundary=boundary,
        bytes_returned=size,
        est_tokens=estimate_tokens(size),
    )
