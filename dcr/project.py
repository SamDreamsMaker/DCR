"""Putting DCR to work in a project: `init` writes a first dcr.json, `sync` keeps it up to date.

Both are deterministic and never call a model. `init` gives every document an
id derived from its file name and a description taken from its title; a person
(or Claude, on request) then improves the descriptions and adds redirects.
`sync` adds the documents that appeared, drops those that disappeared, follows
those that were moved or renamed, and leaves everything written by hand untouched.

Neither ever leaves a broken index behind: the new manifest is validated in
memory first, then written through a temporary file.
"""

from __future__ import annotations

import contextlib
import errno
import functools
import importlib.metadata
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

from . import __version__
from . import errors as E
from .errors import DcrError, Issue
from .manifest import (
    CONTROL, LONE_SURROGATE, MANIFEST_NAME, MAX_DESCRIPTION_CHARS, MAX_MANIFEST_BYTES, SCHEMA_VERSION, FileEntry,
    Limits, Manifest, Patience, parse_manifest, path_problem, patiently, printable, read_manifest,
)
from .notation import FILE, MAX_ID_CHARS
from .resolver import BOM, block_overhead, normalise

MCP_CONFIG = ".mcp.json"
SERVER_NAME = "dcr"
WINDOWS = os.name == "nt"
# What `register_server` answers when the project's .mcp.json names the server.
DECLARED = "server declared"
ALREADY_DECLARED = "already declares the server"
EXTENSIONS = (".md", ".markdown")
# Folders that are not walked. Hidden folders and those that only ever hold dependencies or
# caches are skipped silently. The others usually hold build output, but a folder named
# "build" may well be documentation: each one met is reported, and can be indexed by naming
# it as a source.
SILENTLY_IGNORED_DIRS = {"node_modules", "venv", "__pycache__"}
REPORTED_IGNORED_DIRS = {"dist", "build", "target", "obj", "Library", "PackageCache"}
IGNORED_DIRS = SILENTLY_IGNORED_DIRS | REPORTED_IGNORED_DIRS

# Closing hashes only count after a blank: the title "C#" keeps its own.
_HEADING = re.compile(r"^#{1,6}\s+(.+?)(?:\s+#+)?\s*$")
_FRONT_MATTER_KEY = re.compile(r"^(description|title)\s*:\s*(.+?)\s*$", re.IGNORECASE)
# What YAML writes after a key when the text follows on indented lines: `>`, `|`, `>-`, `|2+`...
_BLOCK_SCALAR = re.compile(r"[>|][+-]?\d?[+-]?")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def _reason(exc: BaseException) -> str:
    return getattr(exc, "strerror", None) or type(exc).__name__


def _name_problem(path: str) -> str | None:
    """Why a path found on disk cannot go in the index, if it cannot.

    Linux allows almost anything in a file name, macOS nearly as much; a path of the index
    is text, on one line, that Windows can hold too.
    """
    if LONE_SURROGATE.search(path):
        return "its name is not valid UTF-8"
    if CONTROL.search(path):
        return "its name contains a control character (a tab, a line break...)"
    if path_problem(path):
        return "its name contains ':' or a backslash, which a path of the index cannot hold"
    return None


def normalise_sources(root: Path, sources: list[str]) -> list[str]:
    """Source folders as typed (`.\\docs`, an absolute path...) turned into paths relative to the root."""
    try:
        base = root.resolve()
    except (OSError, RuntimeError) as exc:
        raise DcrError([Issue(E.IO_ERROR, f"the project folder cannot be reached: {_reason(exc)}")]) from None
    out: list[str] = []
    for source in sources:
        try:
            target = (root / source.replace("\\", "/")).resolve()
        except (OSError, RuntimeError, ValueError) as exc:  # ValueError: a NUL character in the name
            raise DcrError([Issue(E.IO_ERROR, f"source folder '{printable(source)}' cannot be reached: {_reason(exc)}")]) from None
        if not target.is_relative_to(base):
            raise DcrError([Issue(E.PATH_OUTSIDE_ROOT, f"source folder '{printable(source)}' is outside the project")])
        relative = target.relative_to(base).as_posix()
        problem = _name_problem(relative) if relative != "." else None
        if problem:
            raise DcrError([Issue(E.INVALID_RESOURCE, f"source folder '{printable(source)}' cannot be indexed: {problem}")])
        if relative not in out:
            out.append(relative)
    return out


def find_documents(root: Path, sources: list[str]) -> tuple[list[str], list[str], list[dict]]:
    """Documents under the source folders, the folders left out because of their name, and
    the folders that could not be read, each with the reason.

    All paths are relative to root, "/" separated.
    """
    found: set[str] = set()
    ignored: set[str] = set()
    closed: dict[str, str] = {}

    def unreadable(exc: OSError) -> None:
        # Left to itself, os.walk skips such a folder in silence: its documents would look deleted.
        try:
            folder = Path(str(exc.filename)).relative_to(root).as_posix()
        except ValueError:
            folder = Path(str(exc.filename)).name
        closed[printable(folder)] = f"this folder cannot be read: {_reason(exc)}"

    for source in sources:
        base = root if source == "." else root / source
        if not base.is_dir():
            raise DcrError([Issue(E.IO_ERROR, f"source folder '{source}' does not exist")])
        for folder, subfolders, files in os.walk(base, onerror=unreadable):
            here = Path(folder)
            ignored.update((here / name).relative_to(root).as_posix() for name in subfolders if name in REPORTED_IGNORED_DIRS)
            subfolders[:] = sorted(name for name in subfolders if not name.startswith(".") and name not in IGNORED_DIRS)
            for name in files:
                if name.lower().endswith(EXTENSIONS):
                    found.add((here / name).relative_to(root).as_posix())
    # A folder named as a source was walked on its own: it is not "left out".
    unread = [{"path": folder, "reason": reason} for folder, reason in sorted(closed.items())]
    return sorted(found), sorted(printable(folder) for folder in ignored - set(sources)), unread


def _usable(paths: list[str]) -> tuple[list[str], list[dict]]:
    """Paths the manifest can hold, and the others with the reason.

    One file with a name the index cannot hold is set aside: it must not make the whole
    command fail. Its name is reported in a form that can be printed.
    """
    kept: list[str] = []
    aside: list[dict] = []
    for path in paths:
        problem = _name_problem(path)
        if problem:
            aside.append({"path": printable(path), "reason": problem})
        else:
            kept.append(path)
    return kept, aside


def _set_aside(skipped: list[dict]) -> str:
    """The end of a message that says no document can be indexed: the first ones set aside, with the reason.

    "Nothing found" and "everything found was set aside" call for different actions.
    """
    if not skipped:
        return ""
    why = "; ".join(f"{item['path']} ({item['reason']})" for item in skipped[:3])
    more = f"; and {len(skipped) - 3} more" if len(skipped) > 3 else ""
    return f" - set aside: {why}{more}"


def slug(text: str) -> str:
    """Lowercase ASCII id: accents dropped, anything else than letters and digits becomes '-'."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:MAX_ID_CHARS].strip("-")


def make_id(path: str, taken: set[str]) -> str:
    """Shortest free id: file name, then with its parent folders, then numbered."""
    parts = Path(path).with_suffix("").parts
    for depth in range(1, len(parts) + 1):
        candidate = slug("-".join(parts[-depth:])) or "doc"
        if candidate not in taken:
            return candidate
    number = 2
    base = (slug(parts[-1]) or "doc")[: MAX_ID_CHARS - 4]
    while f"{base}-{number}" in taken:
        number += 1
    return f"{base}-{number}"


def describe(text: str, fallback: str) -> str:
    """One-line description of a document: front-matter description or title, else its first heading."""
    lines = text.lstrip(BOM).splitlines()
    chosen = ""
    if lines and lines[0].strip() == "---":
        found: dict[str, str] = {}
        for index, line in enumerate(lines[1:], 1):
            if line.strip() in ("---", "..."):
                # Closed: this was front matter. Without its end, a first line `---` is only a
                # rule, and a later line "Title: ..." is text of the document.
                chosen = found.get("description") or found.get("title") or ""
                lines = lines[index + 1:]
                break
            match = _FRONT_MATTER_KEY.match(line)
            if match:
                value = match[2].strip("\"'")
                if _BLOCK_SCALAR.fullmatch(value):
                    # The text is on the indented lines that follow, not this sign.
                    block = []
                    for more in lines[index + 1:]:
                        if more.strip() and not more[:1].isspace():
                            break
                        block.append(more.strip())
                    value = " ".join(part for part in block if part)
                found.setdefault(match[1].lower(), value)
    if not chosen:
        fence = ""
        for line in lines:
            mark = _FENCE.match(line)
            if mark:
                # Inside a block of code, "# install" is a comment of a shell, not a title.
                if not fence:
                    fence = mark[1]
                elif mark[1][0] == fence[0] and len(mark[1]) >= len(fence):
                    fence = ""
                continue
            if fence:
                continue
            match = _HEADING.match(line.strip())
            if match:
                chosen = match[1]
                break
    if not chosen:
        chosen = next((line.strip(" >-*#\t") for line in lines if line.strip(" >-*#\t")), "")
    def one_line(value: str) -> str:
        # Blanks of every kind become one space. What is left of the control characters (an
        # escape, a backspace) is dropped: the manifest refuses it, and a terminal would obey it.
        return re.sub(r" +", " ", CONTROL.sub("", re.sub(r"\s+", " ", value))).strip()

    # The fallback is a file name: it gets the same care, and a description is never empty.
    chosen = one_line(chosen.replace("`", "").replace("*", "")) or one_line(fallback) or "document"
    return chosen if len(chosen) <= MAX_DESCRIPTION_CHARS else chosen[: MAX_DESCRIPTION_CHARS - 1].rstrip() + "…"


# Windows error numbers for a name the system cannot hold (123, 161) and for a link that leads nowhere (1921).
_NO_SUCH_NAME = (123, 161, 1921)


def _no_document_there(exc: OSError) -> bool:
    """Whether the system says that no document is there, rather than that it does not let us look.

    Not found is the plain case. A name this system cannot hold and a link that only leads
    back to itself are the same: no document can be behind them.
    """
    if isinstance(exc, (FileNotFoundError, NotADirectoryError)):
        return True
    return exc.errno in (errno.ENAMETOOLONG, errno.ELOOP) or getattr(exc, "winerror", None) in _NO_SUCH_NAME


def _read(root: Path, path: str, limits: Limits, patience: Patience) -> tuple[str | None, str | None, bool]:
    """Text of a document as `resolve` would return it, or the reason why it cannot be indexed.

    The last value is True when the system did not let us read the document. Nothing can be
    said of such a document, while one that is empty or too large is known not to belong in
    the index: `sync --check` must not answer "in sync" for the first.
    """
    target = root / path
    limit = limits.max_file_bytes

    def look() -> bytes:
        # One byte more than the limit is enough to see that the document is too large: a file
        # that grows while it is read is never read to its end.
        with open(target, "rb") as handle:
            return handle.read(limit + 1)

    try:
        # Same confinement as Manifest.path_of: a link must not make the index read outside the project.
        if not target.resolve().is_relative_to(root.resolve()):
            return None, "outside the project (reached through a link)", False
        if not stat.S_ISREG(os.stat(target).st_mode):
            # A pipe, a socket, a device: reading one could wait forever.
            return None, "not a regular file", False
        raw = patience(look)
    except RuntimeError as exc:  # a loop of links, as Python reports it before 3.13
        return None, _reason(exc), False
    except OSError as exc:
        return None, _reason(exc), not _no_document_there(exc)
    if len(raw) > limit:
        return None, f"larger than {limit} bytes", False
    try:
        text = normalise(raw.decode("utf-8"))
    except UnicodeDecodeError:
        return None, "not valid UTF-8", False
    return (text, None, False) if text.strip() else (None, "empty", False)


def _entries(read, paths: list[str], taken: set[str], limits: Limits, taken_paths: set[str]) -> tuple[dict[str, dict], list[dict], list[str]]:
    """Index entries for new documents, the documents set aside with the reason, and among
    these the paths the system did not let us read.

    `read` gives what `_read` gives for a path. `taken_paths` holds the lowercased paths
    already indexed. A document is only indexed when `resolve` can return it: the checks
    are the ones `validate` makes.
    """
    added: dict[str, dict] = {}
    skipped: list[dict] = []
    refused: list[str] = []
    for path in paths:
        if path.lower() in taken_paths:
            # Two names that differ only by case are one file on NTFS and APFS: the manifest refuses them.
            skipped.append({"path": path, "reason": "same path as another document except for case"})
            continue
        text, reason, unseen = read(path)
        if text is None:
            skipped.append({"path": path, "reason": reason})
            if unseen:
                refused.append(path)
            continue
        doc_id = make_id(path, taken)
        needed = len(text.encode("utf-8")) + block_overhead(doc_id)
        if needed > limits.max_context_bytes:
            reason = f"needs {needed} bytes once resolved (limit {limits.max_context_bytes}): split it or raise limits.max_context_bytes"
            skipped.append({"path": path, "reason": reason})
            continue
        taken.add(doc_id)
        taken_paths.add(path.lower())
        added[doc_id] = {"path": path, "description": describe(text, Path(path).stem)}
    return added, skipped, refused


def _atomic_write(path: Path, text: str) -> None:
    """Replace a file in one step, so that a failure never leaves it empty or truncated."""
    if os.path.islink(path):
        # Replacing the link by a file would leave the file it points to as it was, without a
        # word; writing through the link could write outside the project.
        raise DcrError([Issue(E.IO_ERROR, f"{path.name} is a link and is left as it is: replace the link by the file it points to")])
    try:
        info = os.stat(path)
    except OSError:
        current = os.umask(0)
        os.umask(current)
        mode = 0o666 & ~current
    else:
        mode = stat.S_IMODE(info.st_mode)
        if info.st_nlink > 1:
            # The same file under two names: replacing this one would leave the other with the
            # old content, without a word, and the two would no longer be one file.
            raise DcrError(
                [
                    Issue(
                        E.IO_ERROR,
                        f"{path.name} has another name on this disk (a hard link) and is left as it is: replacing it "
                        "would leave the other name with the old content; give this folder a copy of its own",
                    )
                ]
            )
        if not mode & 0o222 or not os.access(path, os.W_OK):
            # Replacing a file needs rights on its folder, not on the file: without this check a
            # read-only index would be rewritten on Linux and macOS, and left alone on Windows.
            # A file nobody may write is read-only for the administrator too, who may write anywhere.
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(path))
    try:
        handle, temp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    except OSError as exc:
        raise type(exc)(exc.errno, exc.strerror, str(path)) from None  # name the file asked for, not the temporary one
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, mode)
        for attempt in range(5):
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                # On Windows the server may be reading the file at this instant.
                if attempt == 4:
                    raise
                time.sleep(0.05)
    except BaseException:
        with contextlib.suppress(OSError):
            os.chmod(temp, 0o600)  # a read-only copy cannot be deleted on Windows
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


def _manifest_text(document: dict) -> str:
    ordered = {key: document[key] for key in ("schema_version", "sources", "files", "redirects", "groups", "limits") if key in document}
    ordered.update({key: value for key, value in document.items() if key not in ordered})
    return json.dumps(ordered, ensure_ascii=False, indent=2) + "\n"


def _write_manifest(root: Path, document: dict) -> None:
    """Write dcr.json, but only a manifest that loads: it is validated in memory first."""
    text = _manifest_text(document)
    parse_manifest(root, text.encode("utf-8"))
    _atomic_write(root / MANIFEST_NAME, text)


def _as_typed(path: str) -> str:
    """A path to a program, in a form two spellings of the same one share: its folder followed
    through links, its own name left alone.

    The interpreter of a virtual environment is often a link to the system one: followed to
    the end, the two would look the same, and they do not see the same packages.
    """
    folder, name = os.path.split(os.path.abspath(path))
    return os.path.normcase(os.path.join(os.path.realpath(folder), name))


def _which(name: str) -> str | None:
    """Where typing this name leads, the current folder left out.

    Windows looks in the current folder before the PATH: a `dcr.cmd` or a `git.bat` that came
    with a project would be found there, and run. A program of this folder is never one
    this tool starts.
    """
    found = shutil.which(name)
    if found is None:
        return None
    try:
        here = os.path.normcase(os.path.realpath(os.getcwd()))
        if os.path.normcase(os.path.realpath(os.path.dirname(os.path.abspath(found)))) == here:
            return None
    except OSError:
        return None
    return found


def _answer(command: list[str]) -> str | None:
    """What a program prints when it is run, or None when it cannot be run or fails."""
    try:
        # No input to wait for, and nothing written on our own output: the server speaks there.
        done = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL, timeout=10)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return done.stdout.decode("utf-8", "replace").strip() if done.returncode == 0 else None


@functools.lru_cache(maxsize=None)
def _is_this_tool(found: str) -> bool:
    """Whether a program named `dcr` is this very version of the tool.

    Another one may be on the PATH: installed for another Python, or left by an older
    version. Named in .mcp.json or in an advice, it would serve this project with rules that
    are not those the index was written with. The program is asked, once: its place on the
    disk does not tell (a copy made by an installer is still this tool).
    """
    return _answer([found, "--version"]) == f"dcr {__version__}"


def _dcr_on_path() -> bool:
    """Whether typing `dcr` starts this very tool."""
    found = _which("dcr")
    return found is not None and _is_this_tool(found)


@functools.lru_cache(maxsize=None)
def _py_starts(executable: str) -> bool:
    """Whether `py`, the launcher Python installs on Windows, starts this interpreter when typed alone."""
    launcher = _which("py")
    if launcher is None:
        return False
    answer = _answer([launcher, "-c", "import sys; print(sys.executable)"])
    return answer is not None and _as_typed(answer) == _as_typed(executable)


def command_name() -> str:
    """The way to call this tool that works on this machine, for messages shown to a person."""
    if _dcr_on_path():
        return "dcr"
    executable = sys.executable or ""
    # The interpreter under its own name: "python" on Windows, "python3" on most Linux systems.
    name = re.split(r"[\\/]", executable)[-1]
    name = name[:-4] if name.lower().endswith(".exe") else name
    if not name:
        return "python -m dcr"
    found = _which(name)
    if found is not None and _as_typed(found) == _as_typed(executable):
        return f"{name} -m dcr"
    # Typed in a terminal, that name starts nothing, or another Python that may not have this
    # tool: the whole path is the only command that is sure to work.
    if not WINDOWS:
        return f"{shlex.quote(executable)} -m dcr"
    if re.fullmatch(r"[\w.:\\/~-]+", executable):
        return f"{executable} -m dcr"
    if _py_starts(executable):
        return "py -m dcr"  # short, and the same in every terminal
    # A path with a space. PowerShell, the terminal Windows opens, takes a quoted path for a
    # text and refuses what follows: `&` makes it a command. (cmd wants it without the `&`,
    # and with double quotes.)
    quoted = executable.replace("'", "''")
    return f"& '{quoted}' -m dcr"


def server_entry() -> dict:
    """How Claude Code starts the server: the `dcr` command when the PATH leads to this tool, else this interpreter."""
    if _dcr_on_path():
        return {"command": "dcr", "args": ["mcp"]}
    entry: dict = {"command": sys.executable, "args": ["-m", "dcr", "mcp"]}
    here = Path(__file__).resolve().parent
    try:
        installed = Path(str(importlib.metadata.distribution("dcr-context-resolver").locate_file("dcr"))).resolve()
    except (importlib.metadata.PackageNotFoundError, OSError):
        installed = None
    if installed != here:
        # Running from a source checkout: not installed, or installed as another copy that may
        # be an older version. Point the interpreter at the code that wrote the index.
        entry["env"] = {"PYTHONPATH": str(here.parent)}
    return entry


def _json_text(value: object) -> str | None:
    """A value as the text of a JSON file, or None when that text cannot be written: it holds
    half of a character pair, or brackets nested deeper than Python follows."""
    try:
        text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
        text.encode("utf-8")
    except (UnicodeEncodeError, RecursionError):
        return None
    return text


def register_server(root: Path) -> str:
    """Declare the server in the project's .mcp.json, without touching what is already there."""
    path = root / MCP_CONFIG
    config: dict = {}
    if path.is_symlink():
        return "left alone (a link: declare the server in the file it points to)"  # see `_atomic_write`
    if path.exists():
        if not path.is_file():
            return "left alone (not a regular file)"  # a pipe under this name would be read without end
        if path.stat().st_nlink > 1:
            # See `_atomic_write`: the same file under another name would keep the old content.
            return "left alone (a hard link, the same file under another name: declare the server by hand)"

        def look() -> bytes:
            # Never more than an index may hold: an enormous file is not read to its end.
            with open(path, "rb") as handle:
                return handle.read(MAX_MANIFEST_BYTES + 1)

        raw = patiently(look)  # Claude Code may be replacing the file at this instant
        if len(raw) > MAX_MANIFEST_BYTES:
            return f"left alone (larger than {MAX_MANIFEST_BYTES} bytes)"
        try:
            config = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, RecursionError):  # not UTF-8, not JSON, nested too deeply, a number too long to be read
            return "left alone (not valid JSON)"
        if not isinstance(config, dict) or not isinstance(config.get("mcpServers", {}), dict):
            return "left alone (unexpected content)"
        if SERVER_NAME in config.get("mcpServers", {}):
            return ALREADY_DECLARED
    entry = server_entry()
    if _json_text(entry) is None:
        # Possible on Linux: Python, or this tool, sits under a folder whose name is not UTF-8.
        return "not written (the path of this tool is not valid UTF-8: declare the server by hand)"
    config.setdefault("mcpServers", {})[SERVER_NAME] = entry
    text = _json_text(config)
    if text is None:
        # The entry is sound: what cannot be written was in the file already there.
        return "left alone (it cannot be written back: half of a character pair, or brackets nested too deeply)"
    _atomic_write(path, text)
    return DECLARED


def init(root: str | Path, sources: list[str] | None = None, mcp: bool = True, dry_run: bool = False) -> dict:
    """Create dcr.json from the documents found, and declare the server for Claude Code.

    With `dry_run`, report what would be indexed and write nothing at all.
    """
    root = Path(root)
    if (root / MANIFEST_NAME).exists():
        raise DcrError([Issue(E.INVALID_MANIFEST, f"{MANIFEST_NAME} already exists here; run `{command_name()} sync` to update it")])
    if not sources:
        sources = ["docs"] if (root / "docs").is_dir() else ["."]
    sources = normalise_sources(root, sources)
    paths, ignored, unread = find_documents(root, sources)
    paths, unusable = _usable(paths)
    limits, patience = Limits(), Patience()
    files, skipped, _ = _entries(lambda path: _read(root, path, limits, patience), paths, set(), limits, set())
    skipped = unread + unusable + skipped
    if not files:
        raise DcrError([Issue(E.IO_ERROR, f"no usable Markdown document under: {', '.join(sources)}{_set_aside(skipped)}")])
    report = {"sources": sources, "indexed": len(files), "skipped": skipped, "ignored_folders": ignored, "dry_run": dry_run}
    if dry_run:
        return {**report, "mcp": "not written"}
    _write_manifest(root, {"schema_version": SCHEMA_VERSION, "sources": sources, "files": files, "redirects": {}})
    if not mcp:
        return {**report, "mcp": "not requested"}
    try:
        return {**report, "mcp": register_server(root)}
    except OSError as exc:
        # The index is written and valid: do not fail the whole command for the declaration.
        return {**report, "mcp": f"not written ({_reason(exc)})"}


def _last_committed(root: Path, path: str) -> str | None:
    """What a file contained when git last saw it, or None when git cannot tell.

    Once a file has left the disk, nothing else remembers its content: this is the only
    way to recognise a renamed document. Without git, outside a repository, or for a file
    that was never committed, the answer is None and the document counts as removed.
    Only two read-only commands are run.
    """
    git = _which("git")
    if git is None:
        return None

    def run(*args: str) -> bytes | None:
        try:
            done = subprocess.run([git, "--literal-pathspecs", "-C", str(root), *args], capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout if done.returncode == 0 else None

    # The last commit that touched the path is the one that removed it when the removal is
    # committed (the content is then in its parent), the one that last changed it otherwise.
    commit = (run("log", "-1", "--format=%H", "--", path) or b"").decode("ascii", "replace").strip()
    if not commit:
        return None
    for revision in (commit, commit + "^"):
        blob = run("cat-file", "blob", f"{revision}:./{path}")
        if blob is not None:
            try:
                return normalise(blob.decode("utf-8"))
            except UnicodeDecodeError:
                return None
    return None


def _is_gone(root: Path, path: str) -> tuple[bool | None, str]:
    """Whether a document has left the disk; None, with the system's reason, when it does not let us look.

    "Cannot look" is not "gone": a folder closed for a moment must not cost its documents
    their entries, and the descriptions written by hand with them. A name this system
    cannot hold and a link that only leads back to itself are another matter: no document
    can be behind them, and "cannot look" would keep their entries for ever.
    """
    try:
        info = os.stat(root / path)
    except OSError as exc:
        return (True, "") if _no_document_there(exc) else (None, _reason(exc))
    return not stat.S_ISREG(info.st_mode), ""


def _changes(root: Path, manifest: Manifest, found: list[str], read) -> tuple[dict[str, str], list[FileEntry], list[str], list[tuple[FileEntry, str]], set[str]]:
    """Compare the index with the documents on disk. `read` gives what `_read` gives for a path.

    Returns the documents that changed place (id -> new path), the entries whose document
    is gone, the paths that are not indexed yet, and the entries whose document cannot be
    looked at, each with the reason (they are left as they are), and the ids of the moves
    that rest on the file name alone. An entry is kept, with its id and its description,
    only when the document is recognised:

    1. same path except for case: one and the same file on NTFS and APFS;
    2. same file name in another folder, one candidate on each side (the only rule that can
       be wrong: two README.md may be two documents, so the report says which moves it made);
    3. another name, but exactly the content git last saw under the old one, again with
       one candidate on each side.

    Anything else is a removal and an addition: a wrong guess would put the description of
    one document on another.
    """
    entries = list(manifest.files.values())
    on_disk = set(found)
    known = {entry.path for entry in entries}
    by_lower = {entry.path.lower(): entry for entry in entries}

    # 1. On a disk that ignores case the old path still "exists": compare without case.
    moved: dict[str, str] = {}
    fresh: list[str] = []
    for path in found:
        if path in known:
            continue
        entry = by_lower.get(path.lower())
        if entry is not None and entry.path not in on_disk and entry.id not in moved:
            moved[entry.id] = path
        else:
            fresh.append(path)
    state = {entry.id: _is_gone(root, entry.path) for entry in entries if entry.id not in moved}
    gone = [entry for entry in entries if entry.id in state and state[entry.id][0] is True]
    unknown = [(entry, state[entry.id][1]) for entry in entries if entry.id in state and state[entry.id][0] is None]

    def pair(gone_by_key: dict, fresh_by_key: dict) -> None:
        """Keep the pairs that are alone on both sides under the same key."""
        nonlocal gone, fresh
        for key, lost in gone_by_key.items():
            candidates = fresh_by_key.get(key, [])
            if len(lost) == 1 and len(candidates) == 1:
                moved[lost[0].id] = candidates[0]
        gone = [entry for entry in gone if entry.id not in moved]
        fresh = [path for path in fresh if path not in moved.values()]

    def by_key(items: list, key) -> dict:
        grouped: dict = {}
        for item in items:
            if key(item) is not None:
                grouped.setdefault(key(item), []).append(item)
        return grouped

    # 2. Same file name elsewhere. Nothing but the name says it is the same document: these
    # are told apart, so that the report can ask for a look.
    certain = set(moved)
    pair(by_key(gone, lambda entry: Path(entry.path).name.lower()), by_key(fresh, lambda path: Path(path).name.lower()))
    by_name = set(moved) - certain

    # 3. Same content under another name. Git is only asked when both sides have leftovers.
    if gone and fresh:
        before = {entry.id: _last_committed(root, entry.path) for entry in gone}
        now = {path: read(path)[0] for path in fresh}
        pair(by_key(gone, lambda entry: before[entry.id] or None), by_key(fresh, lambda path: now[path]))

    return moved, gone, fresh, unknown, by_name


def sync(root: str | Path, check: bool = False) -> dict:
    """Bring dcr.json in line with the documents on disk. With `check`, only report.

    A document that appeared is added, one that disappeared is dropped, and one that was
    moved or renamed keeps its entry when it can be recognised (see `_changes`).
    """
    root = Path(root)
    raw = read_manifest(root)
    manifest = parse_manifest(root, raw)  # refuses to touch a manifest that is not valid
    # The very bytes that were just checked: read a second time, the file could be another one.
    document = json.loads(raw.decode("utf-8-sig"))
    sources = scanned = list(manifest.sources)
    if not sources:
        # A hand-written manifest: follow the folders its documents already come from. One that
        # left with all its documents is not scanned: their entries are simply found gone.
        sources = sorted({entry.path.split("/")[0] if "/" in entry.path else "." for entry in manifest.files.values()})
        scanned = [source for source in sources if source == "." or (root / source).is_dir()]

    found, ignored, unread = find_documents(root, scanned)
    found, unusable = _usable(found)
    patience = Patience()
    texts: dict[str, tuple] = {}

    def read(path: str) -> tuple:
        # Once: a new document may be looked at to recognise a renamed one, then to index it.
        if path not in texts:
            texts[path] = _read(root, path, manifest.limits, patience)
        return texts[path]

    moved, gone, fresh, unknown, by_name = _changes(root, manifest, found, read)

    # A document that changed place is held to what a new one is: it must be readable, of a
    # size `resolve` can return, and its path must not be another entry's except for case.
    # Otherwise the index written here would be refused by `validate`, or by this very command.
    left = {entry.id for entry in gone}
    paths = {entry.path.lower() for entry in manifest.files.values() if entry.id not in moved and entry.id not in left}
    set_aside: list[dict] = []
    unseen_moves: list[str] = []
    for doc_id, path in sorted(moved.items()):
        unseen = False
        if path.lower() in paths:
            reason = "same path as another document except for case"
        else:
            text, reason, unseen = read(path)
            if text is not None:
                needed = len(text.encode("utf-8")) + block_overhead(doc_id)
                if needed > manifest.limits.max_context_bytes:
                    reason = f"needs {needed} bytes once resolved (limit {manifest.limits.max_context_bytes}): split it or raise limits.max_context_bytes"
        if reason is None:
            paths.add(path.lower())
            continue
        del moved[doc_id]
        set_aside.append({"path": path, "reason": reason})
        if unseen:
            # Nothing can be said of it: the entry is kept as it is, and the check cannot answer.
            unseen_moves.append(path)
            paths.add(manifest.files[doc_id].path.lower())
        else:
            gone.append(manifest.files[doc_id])
    removed = sorted(entry.id for entry in gone)
    # An entry whose document cannot be looked at is kept, and said so unless its folder already is.
    under = tuple(item["path"] + "/" for item in unread if item["path"] != ".")
    whole = any(item["path"] == "." for item in unread)
    unread = unread + [
        {"path": entry.path, "reason": f"this document cannot be reached ({reason}): its entry is kept as it is"}
        for entry, reason in unknown
        if not whole and not entry.path.startswith(under)
    ]

    kept_paths = {entry.path.lower() for entry in manifest.files.values() if entry.id not in removed and entry.id not in moved}
    kept_paths.update(path.lower() for path in moved.values())
    # The id of a removed document that a redirect names is not given to a new one: the
    # redirect would load the new document without a word, and `validate` would agree.
    named = {ref.id for redirect in manifest.redirects.values() for ref in redirect.refs if ref.kind == FILE}
    taken = set(manifest.files) - (set(removed) - named)
    added, skipped, refused = _entries(read, fresh, taken, manifest.limits, kept_paths)
    skipped, refused = set_aside + skipped, unseen_moves + refused

    # A redirect that names a dropped document is reported, never rewritten: the author decides.
    broken = sorted(
        f"@{redirect.id}" for redirect in manifest.redirects.values()
        if any(ref.kind == FILE and ref.id in removed for ref in redirect.refs)
    )
    changed = bool(added or removed or moved)
    if changed and not check:
        for doc_id in removed:
            del document["files"][doc_id]
        for doc_id, path in moved.items():
            document["files"][doc_id]["path"] = path
        document["files"].update(added)
        if not document["files"]:
            aside = unread + unusable + skipped
            what = "none of those found can be indexed" if aside else "none was found"
            raise DcrError(
                [
                    Issue(
                        E.IO_ERROR,
                        f"every indexed document is gone and {what} under: {', '.join(sources)}; put the documents "
                        f"back, or delete {MANIFEST_NAME} and run `{command_name()} init` again{_set_aside(aside)}",
                    )
                ]
            )
        _write_manifest(root, document)
    return {
        "added": sorted(added),
        "removed": removed,
        # What is dropped is shown in full: a description written by hand can be copied back.
        "removed_entries": [
            {"id": doc_id, "path": manifest.files[doc_id].path, "description": manifest.files[doc_id].description}
            for doc_id in removed
        ],
        "moved": [{"id": doc_id, "from": manifest.files[doc_id].path, "to": path} for doc_id, path in sorted(moved.items())],
        # Moves that rest on the file name alone: the only ones that may join two documents.
        "moved_by_name": sorted(doc_id for doc_id in by_name if doc_id in moved),
        "skipped": unread + unusable + skipped,
        "ignored_folders": ignored,
        "broken_redirects": broken,
        "in_sync": not changed,
        # False when a folder or a document could not be looked at or read: "in sync" then only holds for the rest.
        "verified": not unread and not refused,
        "written": changed and not check,
    }
