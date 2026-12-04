"""Manifest (dcr.json): the single index of files and redirects.

The manifest is the only place where ids, paths, descriptions and redirect
sequences live, so nothing can drift between three copies of the same fact.
There is no hand-maintained version number: content hashes are computed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import time
from dataclasses import dataclass, field, fields
from pathlib import Path

from . import errors as E
from .errors import DcrError, Issue
from .notation import Ref, is_valid_id, parse

MANIFEST_NAME = "dcr.json"
SCHEMA_VERSION = 2
MAX_MANIFEST_BYTES = 1_048_576
MAX_DESCRIPTION_CHARS = 200


@dataclass(frozen=True)
class Limits:
    """Safety limits. Exceeding one is always an explicit error, never a truncation."""

    max_sequence_chars: int = 2000
    max_depth: int = 16  # nested redirect levels
    max_expansions: int = 1000  # references visited in one resolution
    max_files: int = 64  # files loaded in one resolution
    max_file_bytes: int = 131_072  # one file
    # Largest answer of `resolve` and of `catalog`. About 21 000 tokens at the measured
    # 2.3 bytes per token: under Claude Code's default cap on an MCP tool result
    # (25 000 tokens), with a margin.
    max_context_bytes: int = 48_000
    # `catalog` without argument returns the whole catalog while it is at most this
    # size, and the overview above it. Measured on a 20 600-byte catalog (docs/report.md,
    # sections 7 and 8.5): the overview was about neutral in a client with a heavy base
    # context and 27 % cheaper in a light one, at the price of one fact in sixty.
    max_flat_catalog_bytes: int = 12_000


_LIMIT_CEILINGS = {"max_depth": 200}


@dataclass(frozen=True)
class FileEntry:
    id: str
    path: str  # relative to the DCR root, "/" separated
    description: str


@dataclass(frozen=True)
class RedirectEntry:
    id: str
    sequence: str
    refs: tuple[Ref, ...]
    description: str


@dataclass(frozen=True)
class Manifest:
    root: Path
    files: dict[str, FileEntry]
    redirects: dict[str, RedirectEntry]
    limits: Limits
    digest: str  # sha256 of the manifest bytes
    group_descriptions: dict[str, str] = field(default_factory=dict)  # optional, by group name
    sources: tuple[str, ...] = ()  # folders `dcr sync` scans; also the anchor of group names

    def path_of(self, file_id: str) -> Path:
        """Absolute path of a file, guaranteed to sit inside the root (symlinks included)."""
        try:
            root = self.root.resolve()
            target = (root / self.files[file_id].path).resolve()
        except (OSError, RuntimeError) as exc:  # e.g. a loop of links
            reason = getattr(exc, "strerror", None) or type(exc).__name__
            raise DcrError([Issue(E.IO_ERROR, f"file '{file_id}' cannot be reached: {reason}", file_id)]) from None
        if not target.is_relative_to(root):
            raise DcrError(
                [Issue(E.PATH_OUTSIDE_ROOT, f"file '{file_id}' resolves outside the DCR root", file_id)]
            )
        return target


def groups_of(manifest: Manifest) -> dict[str, list[FileEntry]]:
    return group_files(manifest.files, manifest.sources)


def group_files(files: dict[str, FileEntry], sources: tuple[str, ...] = ()) -> dict[str, list[FileEntry]]:
    """Files by group, groups sorted by name.

    A group is the folder of a file: relative to the source folder when the
    manifest declares exactly one, relative to the DCR root otherwise ("." for
    files sitting directly in it). The name depends only on where the file is
    and on `sources`, never on which other files exist, so adding a document
    cannot rename a group. Whitespace, commas and "*" in a folder name become
    "-" so that a group name is always one plain word.
    """
    anchor = sources[0].split("/") if len(sources) == 1 and sources[0] != "." else []
    groups: dict[str, list[FileEntry]] = {}
    for entry in files.values():
        parts = entry.path.split("/")[:-1]
        if anchor and parts[: len(anchor)] == anchor:
            parts = parts[len(anchor):]
        name = re.sub(r"[\s,*]+", "-", "/".join(parts)) or "."
        groups.setdefault(name, []).append(entry)
    return dict(sorted(groups.items()))


class _DuplicateKey(ValueError):
    pass


def _reject_duplicate_keys(pairs):
    out: dict = {}
    for key, value in pairs:
        if key in out:
            raise _DuplicateKey(key)
        out[key] = value
    return out


# What a file name can hold on Linux and an answer cannot: control characters (a line break
# would cut a line of a report in two) and bytes that are not UTF-8, which Python keeps as
# lone surrogates and which nothing can write back as UTF-8. U+2028 and U+2029 are not
# control characters by their category, but they are line breaks, for `str.splitlines`
# among others.
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f" + chr(0x2028) + chr(0x2029) + "]")
LONE_SURROGATE = re.compile(f"[{chr(0xD800)}-{chr(0xDFFF)}]")
_SURROGATE_ESCAPE = re.compile(rb"\\u[dD][89a-fA-F]")
# Every character at which `str.splitlines` cuts. A tab is not one of them.
_LINE_BREAK = re.compile(r"[\n\r\x0b\x0c\x1c-\x1e\x85" + chr(0x2028) + chr(0x2029) + "]")
# The three of them JSON writes as they are: escaped, the value is the same and the line is one.
_JSON_LINE_BREAKS = {code: chr(92) + "u%04x" % code for code in (0x85, 0x2028, 0x2029)}
_CONTROL_IN_PATH = "path contains a control character (a tab, a line break...)"
# Every control character but the tab. In a description, an escape or a backspace would reach
# the terminal as it is with the catalog, and could erase or rewrite what is shown there.
_CONTROL_BUT_TAB = re.compile(r"[\x00-\x08\x0a-\x1f\x7f-\x9f]")


def printable(text: str) -> str:
    """A name or a request as it can be shown on one line: what is not text becomes U+FFFD."""
    return CONTROL.sub(chr(0xFFFD), LONE_SURROGATE.sub(chr(0xFFFD), text))


def json_line(value: object) -> str:
    """A JSON value on one line, for a file or a stream that is read line by line."""
    return json.dumps(value, ensure_ascii=False).translate(_JSON_LINE_BREAKS)


def path_problem(path: str) -> str | None:
    """Lexical confinement check. The on-disk check lives in Manifest.path_of."""
    if "\\" in path or ":" in path or path.startswith("/"):
        return "path must be relative to the DCR root and use '/' separators"
    if any(segment in ("", ".", "..") for segment in path.split("/")):
        return "path must not contain empty, '.' or '..' segments"
    if CONTROL.search(path):
        return _CONTROL_IN_PATH
    return None


def _description_problem(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return "a non-empty 'description' is required (it is what lets an agent choose)"
    if len(value) > MAX_DESCRIPTION_CHARS:
        return f"'description' is longer than {MAX_DESCRIPTION_CHARS} characters"
    if _LINE_BREAK.search(value):
        return "'description' must be a single line"
    if _CONTROL_BUT_TAB.search(value):
        return "'description' must not contain a control character (an escape, a backspace...)"
    return None


def _unknown_keys(entry: dict, allowed: set[str]) -> str | None:
    # A key is written by hand like any value: one that holds a line break must not cut the
    # message in two, and add to a report a line that was never part of it.
    extra = sorted(printable(key) for key in set(entry) - allowed)
    return f"unknown key(s): {', '.join(extra)}" if extra else None


def load_manifest(root: str | Path) -> Manifest:
    """Read and structurally validate dcr.json. Raises DcrError with every issue found."""
    root = Path(root)
    return parse_manifest(root, read_manifest(root))


# Seconds to wait before looking at a file again when Windows refuses to open it: that is its
# answer at the instant another program replaces the file (`sync`, an editor that saves).
# Measured: a refusal lasts one to two milliseconds, twenty-six at most. Elsewhere a
# replacement is one step and a refusal is a real one: it is reported at once.
RETRY_DELAYS: tuple[float, ...] = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05) if os.name == "nt" else ()


class Patience:
    """The second looks one command gives to the files the system refuses to open.

    A refusal that outlasts every wait is a real one, and so are those that follow in the
    same command: they are reported at once. Without this, a folder of documents closed to
    this user would hold a command back a tenth of a second for each of them.
    """

    def __init__(self) -> None:
        self.waits = RETRY_DELAYS

    def __call__(self, look, again: tuple = (PermissionError,)):
        """What `look` returns. While it raises one of `again`, it is run once more after each
        wait; the refusal that outlasts them is raised as it is."""
        waits = list(self.waits)
        while True:
            try:
                return look()
            except again:
                if not waits:
                    self.waits = ()
                    raise
                time.sleep(waits.pop(0))


def patiently(look, again: tuple = (PermissionError,)):
    """One look at one file, with a patience of its own."""
    return Patience()(look, again)


def read_manifest(root: str | Path) -> bytes:
    """The bytes of dcr.json, never more than one over the limit. Raises DcrError when it cannot be read."""
    path = Path(root) / MANIFEST_NAME

    def look() -> bytes:
        # A pipe or a device under this name would be read without end.
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise DcrError([Issue(E.IO_ERROR, f"cannot read {MANIFEST_NAME}: not a regular file")])
        with open(path, "rb") as handle:
            raw = handle.read(MAX_MANIFEST_BYTES + 1)  # one byte more is enough to see that it is too large
        return raw

    try:
        # Not found is looked at again too: at that instant Windows may not even see the file,
        # and every command would say that the project has no index.
        return patiently(look, (FileNotFoundError, PermissionError))
    except FileNotFoundError:
        raise DcrError([Issue(E.IO_ERROR, f"{MANIFEST_NAME} not found in the DCR root")]) from None
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
        raise DcrError([Issue(E.IO_ERROR, f"cannot read {MANIFEST_NAME}: {reason}")]) from None


def parse_manifest(root: str | Path, raw: bytes) -> Manifest:
    """Validate the bytes of a manifest. Used on dcr.json, and on a new one before it is written."""
    root = Path(root)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise DcrError([Issue(E.INVALID_MANIFEST, f"{MANIFEST_NAME} is larger than {MAX_MANIFEST_BYTES} bytes")])
    try:
        doc = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_reject_duplicate_keys)
    except _DuplicateKey as exc:
        raise DcrError([Issue(E.INVALID_MANIFEST, f"duplicate key {exc.args[0]!r} in {MANIFEST_NAME}")]) from None
    except UnicodeDecodeError:
        raise DcrError([Issue(E.INVALID_MANIFEST, f"{MANIFEST_NAME} is not valid UTF-8")]) from None
    except json.JSONDecodeError as exc:
        raise DcrError(
            [Issue(E.INVALID_MANIFEST, f"{MANIFEST_NAME} is not valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}")]
        ) from None
    except RecursionError:
        raise DcrError([Issue(E.INVALID_MANIFEST, f"{MANIFEST_NAME} is not valid JSON: its brackets are nested too deeply")]) from None
    except ValueError:
        # Not a JSONDecodeError: Python refuses to read an integer of several thousand digits.
        raise DcrError([Issue(E.INVALID_MANIFEST, f"{MANIFEST_NAME} is not valid JSON: it holds a number too long to be read")]) from None

    if not isinstance(doc, dict):
        raise DcrError([Issue(E.INVALID_MANIFEST, f"{MANIFEST_NAME} must be a JSON object")])
    # JSON lets half of a character pair through when it is written as an escape. Nothing that
    # holds one can be written as UTF-8: a catalog or an error message showing it would be lost.
    if _SURROGATE_ESCAPE.search(raw):
        try:
            json.dumps(doc, ensure_ascii=False).encode("utf-8")
        except UnicodeEncodeError:
            raise DcrError(
                [Issue(E.INVALID_MANIFEST, f"{MANIFEST_NAME} holds half of a character pair: an escape from U+D800 to U+DFFF that stands alone")]
            ) from None
        except RecursionError:
            raise DcrError([Issue(E.INVALID_MANIFEST, f"{MANIFEST_NAME} is not valid JSON: its brackets are nested too deeply")]) from None

    issues: list[Issue] = []

    def bad(message: str, resource_id: str | None = None, code: str = E.INVALID_MANIFEST) -> None:
        issues.append(Issue(code, message, resource_id))

    problem = _unknown_keys(doc, {"schema_version", "sources", "files", "redirects", "groups", "limits"})
    if problem:
        bad(problem)
    # Folders that `dcr sync` scans for new documents; a single one also anchors group names.
    sources = doc.get("sources", [])
    if not isinstance(sources, list) or any(
        not isinstance(source, str) or (source != "." and (not source or path_problem(source))) for source in sources
    ):
        bad("'sources' must be a list of folders relative to the DCR root")
        sources = []
    if doc.get("schema_version") != SCHEMA_VERSION:
        bad(f"'schema_version' must be {SCHEMA_VERSION}")

    files: dict[str, FileEntry] = {}
    files_raw = doc.get("files")
    if not isinstance(files_raw, dict) or not files_raw:
        bad("'files' must be a non-empty object")
        files_raw = {}
    paths_seen: dict[str, str] = {}
    for file_id, entry in files_raw.items():
        if not is_valid_id(file_id):
            bad(f"invalid file id {file_id!r} (lowercase letters, digits, '-', '_'; 1 to 48 chars)", file_id)
            continue
        if not isinstance(entry, dict):
            bad(f"file '{file_id}' must be an object", file_id)
            continue
        problem = _unknown_keys(entry, {"path", "description"})
        if problem:
            bad(f"file '{file_id}': {problem}", file_id)
        path = entry.get("path")
        if not isinstance(path, str) or not path:
            bad(f"file '{file_id}': a 'path' string is required", file_id)
            continue
        problem = path_problem(path)
        if problem:
            # The confinement code is for a path that could leave the root: a control character cannot.
            code = E.INVALID_MANIFEST if problem == _CONTROL_IN_PATH else E.PATH_OUTSIDE_ROOT
            bad(f"file '{file_id}': {problem}", file_id, code)
            continue
        # Case-insensitive on purpose: NTFS and APFS would map both ids to one file.
        clash = paths_seen.setdefault(path.lower(), file_id)
        if clash != file_id:
            bad(f"files '{clash}' and '{file_id}' point to the same path", file_id)
        problem = _description_problem(entry.get("description"))
        if problem:
            bad(f"file '{file_id}': {problem}", file_id)
            continue
        files[file_id] = FileEntry(file_id, path, entry["description"].strip())

    # Limits come before the redirects: a redirect sequence is checked against the limit in force.
    limits = Limits()
    limits_raw = doc.get("limits", {})
    if not isinstance(limits_raw, dict):
        bad("'limits' must be an object")
    else:
        known = {item.name for item in fields(Limits)}
        problem = _unknown_keys(limits_raw, known)
        if problem:
            bad(f"limits: {problem}")
        overrides = {}
        for name, value in limits_raw.items():
            if name not in known:
                continue
            ceiling = _LIMIT_CEILINGS.get(name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                bad(f"limits.{name} must be a positive integer")
            elif ceiling is not None and value > ceiling:
                bad(f"limits.{name} must be at most {ceiling}")
            else:
                overrides[name] = value
        limits = Limits(**overrides)

    redirects: dict[str, RedirectEntry] = {}
    redirects_raw = doc.get("redirects", {})
    if not isinstance(redirects_raw, dict):
        bad("'redirects' must be an object")
        redirects_raw = {}
    for redirect_id, entry in redirects_raw.items():
        label = f"@{redirect_id}"
        if not is_valid_id(redirect_id):
            bad(f"invalid redirect id {redirect_id!r} (lowercase letters, digits, '-', '_'; 1 to 48 chars)", label)
            continue
        if not isinstance(entry, dict):
            bad(f"redirect {label} must be an object", label)
            continue
        problem = _unknown_keys(entry, {"sequence", "description"})
        if problem:
            bad(f"redirect {label}: {problem}", label)
        try:
            refs = parse(entry.get("sequence"), limits.max_sequence_chars)
        except DcrError as exc:
            bad(f"redirect {label}: {exc.issues[0].message}", label, E.INVALID_RESOURCE)
            continue
        problem = _description_problem(entry.get("description"))
        if problem:
            bad(f"redirect {label}: {problem}", label)
            continue
        redirects[redirect_id] = RedirectEntry(redirect_id, entry["sequence"], refs, entry["description"].strip())

    # Optional one-line description of a group, shown in the catalog overview. A name that
    # matches no folder of documents is not an error here: the base must stay usable when
    # documents move. `validate` reports it as a warning.
    group_descriptions: dict[str, str] = {}
    groups_raw = doc.get("groups", {})
    if not isinstance(groups_raw, dict):
        bad("'groups' must be an object")
    else:
        for name, description in groups_raw.items():
            problem = _description_problem(description)
            if problem:
                bad(f"group '{printable(name)}': {problem}", name)
                continue
            group_descriptions[name] = description.strip()

    if issues:
        raise DcrError(issues)
    return Manifest(root, files, redirects, limits, hashlib.sha256(raw).hexdigest(), group_descriptions, tuple(sources))
