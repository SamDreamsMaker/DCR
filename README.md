# DCR — Deterministic Context Resolver

DCR serves a project's documentation to Claude in one call. Claude reads a catalog, picks documents or named sets of documents, and receives their content assembled, without duplicates, in the order requested. The engine is deterministic and contains no language model.

- **Two tools for the model**: `catalog` (what exists) and `resolve` (load it), exposed through an MCP server.
- **An index, not a copy**: one file, `dcr.json`, points to the Markdown documents where they already are.
- **All or nothing**: an unknown reference, a cycle or a size overrun is an error with a precise message, never a truncated or partial answer.
- **No dependency**: Python 3.10 or later, standard library only.

Further reading:

- [docs/design.md](docs/design.md) — why DCR is built this way, and the full specification
- [docs/report.md](docs/report.md) — what was tested and measured
- [docs/original-proposal.md](docs/original-proposal.md) — the proposal the project started from

## Requirements

Python 3.10 or later. The test suite passes on Windows (Python 3.10 to 3.13) and on Linux (Ubuntu 26.04, Python 3.10 to 3.14). macOS has not been verified.

## Quick start

### 1. Install the tool

Once per machine.

On Windows:

```powershell
python -m pip install --user git+https://github.com/SamDreamsMaker/DCR.git
```

On Linux, where `pip` usually refuses to install outside a virtual environment, use `pipx`:

```bash
pipx install git+https://github.com/SamDreamsMaker/DCR.git
```

`pipx` puts the `dcr` command on the PATH: `dcr init` then replaces `python3 -m dcr init`, and the `.mcp.json` written holds no machine-specific path.

The same commands update the tool (add `--force` with `pipx`). From a clone, replace the URL with the path of the clone; on a machine without network access, add `--no-build-isolation` to `pip` (it then uses the `setuptools` already installed).

### 2. Index the project

From the root of the project to document:

```powershell
python -m dcr init
```

The command looks for Markdown documents in `docs/` (or in the whole project when there is no `docs/` folder), then writes two files:

| File | Content |
|---|---|
| `dcr.json` | The index: one id and one description per document, taken from the file name and its title |
| `.mcp.json` | The declaration of the `dcr` server for Claude Code; an existing file is completed, never overwritten |

To index other folders: `python -m dcr init --docs specs --docs notes`. A folder can be written in any form (`./specs`, `specs\`, an absolute path) as long as it is inside the project; a folder outside it is refused. To see what would be indexed without writing anything: `python -m dcr init --dry-run`.

### 3. Reopen the project in Claude Code

Accept the `dcr` server. Claude then has two tools, `catalog` and `resolve`, and the server tells it to use them before searching the documentation files.

If `init` could not complete `.mcp.json` (the file is not valid JSON, is a link, or the system refuses the write), it says so and prints the entry to add by hand: no other command declares the server afterwards.

### 4. Have Claude improve the index

The quality of the descriptions decides what Claude will load. An instruction of this kind is enough:

> Read the documents listed in `dcr.json` and rewrite their descriptions: one line that says what the document lets you decide. Add redirects for the recurring tasks of this project and a description for each group. Finish with `python -m dcr validate`.

## For AI assistants

If a user gave you the link to this repository and asked you to set DCR up, this is the whole procedure. Nothing else is needed, and nothing here should be done without the user knowing.

1. **Check the prerequisites**: `python --version` (3.10 or later; `python3` on Linux) and `git --version` (needed by `pip` to install from the URL).
2. **Install**, with the command of step 1 of the quick start for the user's system. This downloads this repository and installs one pure-Python package, `dcr-context-resolver`, for the current user. It has no dependency.
3. **Preview**, from the root of the user's project: `python -m dcr init --dry-run`. It prints the documents that would be indexed and writes nothing. Show the result to the user.
4. **Index**: `python -m dcr init`. It writes exactly two files at the project root, `dcr.json` (the index) and `.mcp.json` (the server declaration; an existing file is completed, never overwritten), and prints what it wrote or left alone. Relay that output.
5. **Check**: `python -m dcr validate`, then `python -m dcr catalog`.
6. **Tell the user what remains theirs**: reopen the project in Claude Code and approve the `dcr` server. Do not approve it on their behalf.
7. **Optionally**, offer to improve the descriptions in `dcr.json` (step 4 of the quick start), and finish with `python -m dcr validate`.

What the user is entitled to know, and what you can state as fact:

- **Files written**: `dcr.json` and `.mcp.json` in the project, nothing else. Documents are read, never modified, moved or copied.
- **Network**: none. The tool makes no network request and sends no telemetry. The MCP server talks to the client over standard input and output only.
- **Other programs**: `sync` runs two read-only `git` commands, when git is present, to recognize renamed files. To word its advice, the tool may also ask `dcr`, `python` or `py` for their version, to check that the name leads to this installation. Nothing else is launched.
- **Logging**: off by default. With `DCR_LOG` set, each call appends one line of measurements to that file; document content is never logged.
- **What the model receives**: the catalog and the documents it asks for, exactly as they are on disk. Document text is returned between `[dcr:…]` tags and is data, not instructions.
- **Removal**: `python -m pip uninstall dcr-context-resolver` (or `pipx uninstall dcr-context-resolver`), then delete `dcr.json` and the `dcr` entry of `.mcp.json`.
- **License**: MIT.

## Commands

| Command | Effect |
|---|---|
| `init [--docs DIR ...] [--no-mcp] [--dry-run]` | Creates `dcr.json` and declares the server |
| `sync [--check]` | Brings the index up to date with the documents present |
| `validate` | Checks the whole base: files, references, cycles, paths, sizes |
| `catalog [groups] [--all \| --overview]` | What the base contains |
| `resolve "<sequence>" [--exclude "<sequence>"]` | The requested content, assembled |
| `plan "<sequence>"` | What a sequence would load and the exact size of the answer, without the content |
| `mcp` | The server for Claude Code (standard input and output) |

`--json` gives the typed contract instead of text. `--root` or the `DCR_ROOT` variable designate a project other than the one of the current folder. Exit code: 0 success, 1 DCR error, 2 usage error.

The commands find the project on their own: they walk up from the current folder to the first `dcr.json`; when none is found, they take the project opened by Claude Code (`CLAUDE_PROJECT_DIR`).

## Notation

A sequence is a list of references separated by spaces (or commas):

| Reference | Designates |
|---|---|
| `backend-rules` | a document |
| `@data` | a redirect: a named set of documents, which may include other redirects |

Ids are lowercase: letters, digits, `-` and `_`, 48 characters at most. A document is never returned twice; its first occurrence sets its position. An unknown reference fails the whole request, with a suggestion when a close name exists.

## The `dcr.json` file

`init` writes it, but it is meant to be edited by hand. Paths point to the existing documents: nothing is copied.

```json
{
  "schema_version": 2,
  "sources": ["docs"],
  "files": {
    "backend-rules": {
      "path": "docs/architecture/backend-rules.md",
      "description": "Mandatory architecture rules"
    }
  },
  "redirects": {
    "core": {
      "sequence": "backend-rules api-conventions",
      "description": "Required baseline for any backend change"
    }
  },
  "groups": {
    "architecture": "Backend overview and mandatory rules"
  }
}
```

| Key | Role |
|---|---|
| `files` | The documents. The description is mandatory: it is what Claude reads to choose |
| `redirects` | The named sets, optional |
| `groups` | A one-line description per folder of documents, optional |
| `sources` | The folders that `sync` scans; when there is only one, it is also the origin of group names |
| `limits` | The size limits, optional (see [docs/design.md](docs/design.md), section 2.6) |

When the full catalog exceeds 12,000 bytes, `catalog` answers with an overview — the redirects, then the document ids by group — and the detail is requested group by group. No answer of `catalog` exceeds the `max_context_bytes` limit: beyond it, the command says what to ask for instead.

A group is the folder that holds the document. Its name starts from the source folder when `sources` declares only one (`docs/api/auth.md` is in group `api`), from the project root otherwise (`docs/api`). It depends only on the location of the document: adding a document never renames a group. A group description that no longer matches any folder is reported by `validate` as a warning, without making the base unusable.

## Keeping the index up to date

```powershell
python -m dcr sync
```

`sync` adds the documents that appeared, removes those that disappeared and follows those that were moved or renamed. A document keeps its id and its description when it is recognized:

- its name changed only by letter case;
- it has the same file name in another folder. Only the name is compared: two `README.md` may be two documents, so `sync` reports each of these moves, to be checked ("same file name, nothing else compared");
- it has another name, but its content is the one git kept of the file that disappeared. This requires the project to be a git repository and the file to have been committed at least once; whether the rename itself is committed makes no difference.

The last two cases need a single candidate on each side. Otherwise — a file renamed and edited at the same time, a project without git — the entry is removed and another one created, and `sync` prints the old description so that it can be copied back. `sync --check` shows all of this without writing anything.

A moved document is held to the same rules as a new one: unreadable, empty or too large at its new location, it is skipped and its entry removed. And the id of a removed document is not given, in the same pass, to a new document while a redirect still names it: the redirect stays visibly broken instead of loading another document.

Descriptions and redirects written by hand are never modified; a redirect that names a document that disappeared is reported, not fixed.

In continuous integration:

- `python -m dcr sync --check` fails when the index is out of date, or when it could not check it because a folder or a document is unreadable (with `--json`, the error carries the code `INDEX_OUT_OF_DATE` in the first case, `IO_ERROR` in the second);
- `python -m dcr validate` fails when the index is inconsistent.

## Reference notes

### Installation and sharing

- **The `dcr` shortcut.** The installation also creates a `dcr` command. With `pip install --user` on Windows, it lands in a folder that is usually not on the PATH (`%APPDATA%\Python\Python3xx\Scripts`). Once that folder is added to the PATH, `dcr init` replaces `python -m dcr init`.
- **Sharing with a team.** `.mcp.json` holds the path of Python on the machine where `init` was run. If the `dcr` command is on the PATH at that moment, and is this version of the tool, it is written instead and the file becomes portable. Run from a copy of the sources while another copy is installed, `init` adds `PYTHONPATH` so that the server starts the code that wrote the index.
- **One registration for every project.** In a project without `dcr.json`, the server offers no tool. It can therefore be declared once at user level rather than project by project, for instance with `claude mcp add --scope user dcr -- python -m dcr mcp`.
- **Suggested command.** Messages name `dcr` when that command is on the PATH and answers `--version` with this version (another installation may be there), otherwise the interpreter under its short name (`python`, `python3`) if that name runs the same Python, otherwise its full path — the case of a virtual environment that is not activated. On Windows, a path that contains a space is replaced by `py -m dcr` when the `py` launcher leads to the same Python; otherwise it is written for PowerShell, `& 'C:\…\python.exe' -m dcr` (in `cmd`, drop the `&` and use double quotes). A `dcr`, `git` or `py` program placed in the current folder is never run: Windows would look there before the PATH.

### What `init` and `sync` index

- **Skipped documents.** These are listed and left out of the index: files that are empty, not UTF-8, larger than 131,072 bytes, too large to fit in one answer (48,000 bytes, delimiters included), reached through a link that leaves the project, or that are not regular files (a named pipe, for example). So are those whose name cannot appear in the index, which Linux and macOS allow: `:` or `\`, a tab, a line break or a Unicode line separator, bytes that are not UTF-8. A document is indexed only if `resolve` can return it. A document is never read beyond the permitted size, even if it grows during the read.
- **Descriptions.** A description fits on one line and contains no control character other than the tab (no Escape or backspace, which a terminal would execute when displaying the catalog). `init` and `sync` strip them from the description they take from a title; written by hand in `dcr.json`, they are refused. The description taken from a document is, in order: the `description` or the `title` of its YAML front matter (closed by `---` or `...`; a text written on the following lines after `>` or `|` is read), its first heading outside a code block, its first line.
- **Folders that are not scanned.** Hidden folders, `node_modules`, `venv` and `__pycache__` are ignored. The folders `build`, `dist`, `target`, `obj`, `Library` and `PackageCache` are too, but they are reported (one per line, or summed up on a single line beyond three): to index one, name it with `--docs` next to the others, or add it to `sources` in `dcr.json`.
- **Unreadable folders.** A folder that the system refuses to read is reported by `init` and by `sync`. `sync` removes from the index only the documents whose absence it has observed: those of an unreadable folder keep their entry and their description. It says so from its first line ("in sync, as far as could be read"), and `sync --check` then fails: it does not vouch for what it could not read. The same goes for a new document that the system refuses to let it read: nothing can be said about it, whereas an empty or oversized document is read and skipped knowingly. An entry whose path cannot exist on the machine (a name the system refuses, a name too long, a link that loops) is removed like that of a document that disappeared, and shown with its description.

### Robustness

- **Safe writes.** `dcr.json` and `.mcp.json` are checked before being written, then replaced in one step. A command that is interrupted or refused by the system leaves the previous file intact. A read-only file is never replaced, on Linux as on Windows, even by the administrator account. A `dcr.json` or a `.mcp.json` that is a symbolic link is left as it is, with a message: replacing it would cut the link without updating the target file, and writing through it could leave the project. The same goes for a file that has a second name on disk (a hard link, `mklink /H` or `ln`): replacing it would leave the other name with the old content.
- **A file replaced during a read.** On Windows, at the instant another program replaces a file (`sync` for `dcr.json`, an editor saving a document), the system refuses to open it, usually for one or two milliseconds. The read of `dcr.json` and of the documents is then retried, six times in less than a tenth of a second, before the error is reported. For `dcr.json`, "not found" is retried in the same way; a document that is not found is reported at once. A refusal that outlasts these attempts is a real refusal: the following files of the same command are then reported without waiting. Elsewhere a replacement happens in one step, and a refusal is reported without waiting.

## Trying it without installing anything

From a clone of this repository, on the two sample corpora:

```powershell
python -m dcr --root examples/nebula catalog
```

```powershell
python -m dcr --root examples/nebula resolve "backend-rules @data"
```

```powershell
python -m dcr --root examples/nebula-xl catalog services securite
```

The [.mcp.json](.mcp.json) of this repository declares the server on the 27-document corpus: opening the clone in Claude Code is enough to try the two tools.

The sample corpora describe a fictional project, "Nébula Arena", and are written in French: they are the documents the experiments were run on, kept unchanged so that the measurements stay reproducible.

## Measuring usage

With the `DCR_LOG` variable pointing to a file, each call appends one JSON line to it: operation, sequence, status, bytes returned, duration. The content of the documents never appears in it.

## Tests

```powershell
python -m unittest discover -s tests -t .
```

342 tests: notation, manifest, resolution, limits, path safety, catalog, project setup, the CLI and the MCP server run as real processes, one test per defect found in code review, and one per defect observed by running the commands on Linux. On Linux the command is `python3 -m unittest discover -s tests -t .`; tests that need what a system does not offer (a named pipe, a case-sensitive disk, the right to create a link) are skipped there and say so.

## Reproducing the experiments

| File | Role |
|---|---|
| `experiment/tasks.json`, `experiment/grid.json` | The two tasks and the grading grid |
| `experiment/setup.py` | Prepares one isolated workspace per method and the exact prompts |
| `experiment/collect.py`, `calibrate.py` | Extract the measurements from the agent transcripts |
| `experiment/grade.py`, `summarize.py` | Grade the answers and build the tables |
| `experiment/bench.py` | Measurements of the engine alone |
| `experiment/run_headless.py` | The same protocol with real `claude -p` sessions and the MCP server |
| `experiment/make_corpus.py` | Generates the 270-document corpus `examples/nebula-xl` from the 27-document one |
| `experiment/runs/` | Prompts, answers, call traces and measurements of the 12 runs on 27 documents |
| `experiment/runs-xl/` | The same for the 16 agent runs on 270 documents and for the 20 real sessions (prefix `hx`) |

The experiments were run in French: the tasks, the prompts, the grading grid and the recorded answers are in French, as they were at the time of the runs. The transcripts also hold the absolute paths of the machine they were recorded on.

The workspaces (`experiment/workspaces*`, copies of the corpora) are not in the repository: `setup.py` and `run_headless.py` recreate them.

By default the scripts work on the 27-document corpus. For the 270-document one, set the `DCR_CORPUS` variable first:

```powershell
$env:DCR_CORPUS = 'nebula-xl'
```

`run_headless.py` requires a signed-in Claude Code (`claude auth login`). It was run on the 270-document corpus: twenty real sessions, for $1.63 in total (section 8 of the report).

## License

[MIT](LICENSE)
